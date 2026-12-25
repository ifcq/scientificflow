"""Manual, independent-board project persistence and full-node clipboard.

A project is a streaming ZIP_STORED package of project.json and the standard
data-only .sfobj packages. No source code, dynamic imports, paths or pickle
are interpreted during restore. The live project changes only after validation.
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import tempfile
from threading import RLock
import zipfile

from scientificflow.function_library import (FunctionDefinition, FunctionLibrary, Parameter, Port,
                                              RegistrationError, library, validate_definition_metadata)
from scientificflow.graph_editor import BoardCapture, BoardEditor, _position
from scientificflow.graph_runtime import (Connection, GraphBusyError, GraphValidationError,
                                          NodeRecord, same_computational_definition)
from scientificflow.result_objects import (ObjectFormatError, write_object, read_object,
                                           resolve_type_descriptor, type_descriptor)
from scientificflow.object_system import ValueTypeError
from scientificflow.structure import PREFIX, Structure, build_structure
from scientificflow.compound import Compound, endpoint
from scientificflow.flow import FORMATS, INPUT_ID, capture_selection, flow_input

FORMAT = "scientificflow.project"
VERSION = 6
MAX_MANIFEST_BYTES = 4 * 1024 * 1024
MAX_OBJECTS = 4096
MAX_BOARDS = 64
MAX_NODES = 1024
MAX_LINKS = 4096


class ProjectFormatError(ValueError):
    """Invalid, unsupported or oversized project package."""


def _fields(value, keys):
    if type(value) is not dict or set(value) != set(keys.split()):
        raise ProjectFormatError("unexpected project manifest fields")
    return value


def _text(value, limit=512, *, empty=False):
    if (type(value) is not str or len(value) > limit or (not empty and not value.strip())
            or (not empty and any(ord(c) < 32 for c in value))):
        raise ProjectFormatError("invalid project text field")
    try:
        value.encode("utf-8")
    except UnicodeError as exc:
        raise ProjectFormatError("invalid Unicode in project field") from exc
    return value


def _id(value, pattern):
    if type(value) is not str or not re.fullmatch(pattern, value):
        raise ProjectFormatError("invalid project or node ID")
    return value


def _port_id(value):
    if not _text(value, 128).isidentifier():
        raise ProjectFormatError("invalid named port")
    return value


def _list(value, limit):
    if type(value) is not list or len(value) > limit:
        raise ProjectFormatError("invalid or oversized project list")
    return value


def _flag(value):
    if type(value) is not bool:
        raise ProjectFormatError("invalid project flag")
    return value


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProjectFormatError("duplicate manifest field")
        result[key] = value
    return result


def _nonfinite(value):
    raise ProjectFormatError("nonfinite number in project manifest")


def _unavailable_guard(**kwargs):
    raise GraphValidationError("stored definition is not executable")


def dumps_project(name: str, boards: tuple[BoardCapture, ...], *, kind=None, pins=()) -> bytes:
    output = io.BytesIO()
    write_project(output, name, boards, kind=kind, pins=pins)
    return output.getvalue()


def write_project(output, name, boards, *, kind=None, pins=()):
    """Stream every board and its latest successful values."""
    blobs = []

    def value_ref(spec, value):
        if len(blobs) >= MAX_OBJECTS:
            raise ProjectFormatError("too many project objects")
        reference = len(blobs)
        blobs.append((spec, value))
        return reference

    def encode_definition(definition, constants=None):
        validate_definition_metadata(definition)
        parameters = []
        for p in definition.parameters:
            value = None
            if p.kind == "configurable":
                value = value_ref(p.type, constants[p.name] if constants is not None else p._default)
            elif p.kind == "fixed":
                value = value_ref(p.type, p._default)
            parameters.append({"name": p.name, "type": type_descriptor(p.type),
                               "kind": p.kind, "unit": p.unit, "value": value})
        outputs = [{"id": p.id, "type": type_descriptor(p.type)} for p in definition.outputs]
        return dict(id=definition.id, version=definition.version, name=definition.name,
                    category=definition.category, parameters=parameters, outputs=outputs,
                    split=definition.split_output, effect=definition.effect)

    def encode_node(node: NodeRecord, position, expanded):
        definition = node.definition
        _id(node.id, r"n[1-9][0-9]{0,8}")
        if node.error is not None:
            _text(node.error, MAX_MANIFEST_BYTES, empty=True)
        contract = encode_definition(definition, node.constants)
        body = definition.function
        structure = {}
        if isinstance(body, Structure):
            structure["structure"] = dict(spec=body.spec(),
                contracts={step.id: encode_definition(step.definition) for step in body.steps()})
        last = None
        if node.outputs is not None:
            last = {"signature": node.signature.hex(),
                    "outputs": {p.id: value_ref(p.type, node.outputs[p.id]) for p in definition.outputs}}
        return {"id": node.id, "position": list(position), "source": node.source, "expanded": expanded,
                **({"external": list(node.external)} if node.external else {}),
                "definition": contract, **structure,
                "last": last, "error": node.error, "cancelled": node.cancelled}

    def encode_group(g, nodes):
        held = None
        if g.held is not None:
            held = {}
            for key, (token, value) in g.held.items():
                p = endpoint(key)
                spec = next(o.type for o in nodes[p.node].definition.outputs if o.id == p.port)
                held[key] = {"token": token.hex(), "value": value_ref(spec, value)}
        return dict(id=g.id, name=g.name, members=sorted(g.members), inputs=g.inputs,
                    outputs=g.outputs, expanded=g.expanded, held=held)

    def boundaries(board):
        nodes = {n.id: n for n in board.nodes}
        return [encode_group(g, nodes) for g in board.compounds]

    if not 1 <= len(boards) <= MAX_BOARDS:
        raise ProjectFormatError("invalid board count")
    if sum(len(b.nodes) for b in boards) > MAX_NODES or sum(len(b.links) for b in boards) > MAX_LINKS:
        raise ProjectFormatError("project exceeds node/link limits")
    try:
        manifest = {"format": FORMAT if kind is None else FORMATS[kind],
                    "version": (VERSION if any(isinstance(n.definition.function, Structure)
                                               for b in boards for n in b.nodes)
                                else 5 if any(b.compounds for b in boards) else 4),
                    "name": _text(name, 120),
                    "boards": [{"id": _id(b.id, r"board-[1-9][0-9]{0,8}"), "name": _text(b.name, 120),
                                **({"compounds": boundaries(b)} if b.compounds else {}),
                                "nodes": [encode_node(n, b.positions[n.id], n.id in b.expanded) for n in b.nodes],
                                "links": [{"source_node": l.source_node, "source_port": l.source_port,
                                           "target_node": l.target_node, "target_port": l.target_port}
                                          for l in b.links]} for b in boards]}
        if kind is not None:
            manifest["pins"] = list(pins)
        raw = json.dumps(manifest, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    except (ObjectFormatError, RegistrationError) as exc:
        raise ProjectFormatError(str(exc)) from exc
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ProjectFormatError("project manifest or package exceeds limit")
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr(zipfile.ZipInfo("project.json"), raw)
        for index, (spec, value) in enumerate(blobs):
            with tempfile.SpooledTemporaryFile(max_size=1024*1024) as blob:
                try:
                    write_object(blob, spec, value)
                except (ObjectFormatError, ValueTypeError) as exc:
                    raise ProjectFormatError(f"cannot save {spec.id}: {exc}") from exc
                info = zipfile.ZipInfo(f"objects/{index}.sfobj")
                info.file_size = blob.tell()
                blob.seek(0)
                with archive.open(info, "w") as member:
                    shutil.copyfileobj(blob, member, 1024*1024)


def loads_project(data: bytes, functions: FunctionLibrary = library) -> tuple[str, tuple[BoardEditor, ...]]:
    name, boards, _ = _decode(data, functions, None)
    return name, boards


def _decode(data, functions, kind):
    """Restore a complete candidate. Registered functions are NOT invoked."""
    stream = io.BytesIO(data) if type(data) is bytes else data
    if not callable(getattr(stream, "read", None)) or not callable(getattr(stream, "seek", None)):
        raise ProjectFormatError("expected a seekable binary project stream")
    try:
        with zipfile.ZipFile(stream) as archive:
            infos = archive.infolist()
            names = [i.filename for i in infos]
            if (not 1 <= len(infos) <= MAX_OBJECTS + 1 or len(set(names)) != len(names)
                    or set(names) != {"project.json", *(f"objects/{i}.sfobj" for i in range(len(infos)-1))}
                    or any(i.orig_filename != i.filename or i.compress_type != zipfile.ZIP_STORED
                           or i.flag_bits & 1 or i.file_size != i.compress_size for i in infos)):
                raise ProjectFormatError("invalid project archive members")
            if archive.getinfo("project.json").file_size > MAX_MANIFEST_BYTES:
                raise ProjectFormatError("project manifest exceeds limit")
            manifest = _fields(json.loads(archive.read("project.json").decode("utf-8"),
                                         object_pairs_hook=_unique, parse_constant=_nonfinite),
                               "format version name boards" + (" pins" if kind else ""))
            expected = FORMAT if kind is None else FORMATS[kind]
            versions = (1, 2, 3, 4, 5, VERSION) if kind is None else (4, 5, VERSION)
            if manifest["format"] != expected or type(manifest["version"]) is not int or manifest["version"] not in versions:
                raise ProjectFormatError("unsupported project format or version")
            version = manifest["version"]
            name = _text(manifest["name"], 120)
            used = set()

            def read_value(spec, index):
                if type(index) is not int or not 0 <= index < len(infos)-1 or index in used:
                    raise ProjectFormatError("invalid or duplicate project object reference")
                member = f"objects/{index}.sfobj"
                with archive.open(member) as entry, tempfile.SpooledTemporaryFile(max_size=1024*1024) as blob:
                    shutil.copyfileobj(entry, blob, 1024*1024)
                    blob.seek(0)
                    actual, value = read_object(blob, stored=True)
                if actual != spec:
                    raise ProjectFormatError("stored object type does not match declared port")
                used.add(index)
                return value

            def decode_definition(contract):
                d = _fields(contract, "id version name category parameters outputs split" + (" effect" if version >= 3 else ""))
                params, constants = [], {}
                param_names = set()
                for raw_p in _list(d["parameters"], MAX_OBJECTS):
                    p = _fields(raw_p, "name type kind unit value")
                    pid, spec = _port_id(p["name"]), resolve_type_descriptor(p["type"])
                    if pid in param_names or p["kind"] not in ("required", "configurable", "fixed"):
                        raise ProjectFormatError("invalid parameter declaration")
                    param_names.add(pid)
                    unit = None if p["unit"] is None else _text(p["unit"], 120, empty=True)
                    if p["kind"] == "required":
                        if p["value"] is not None:
                            raise ProjectFormatError("required parameter cannot have saved local value")
                        params.append(Parameter(pid, spec, "required", unit))
                    else:
                        value = read_value(spec, p["value"])
                        params.append(Parameter(pid, spec, p["kind"], unit, value))
                        if p["kind"] == "configurable":
                            constants[pid] = value
                ports = []
                for raw_p in _list(d["outputs"], MAX_OBJECTS):
                    p = _fields(raw_p, "id type")
                    ports.append(Port(_port_id(p["id"]), resolve_type_descriptor(p["type"])))
                split = _flag(d["split"])
                if (not ports or len({p.id for p in ports}) != len(ports)
                        or split != (len(ports) > 1)):
                    raise ProjectFormatError("invalid output declaration")
                stored = FunctionDefinition(d["id"], d["version"], d["name"], d["category"],
                                            _unavailable_guard, tuple(params), tuple(ports), split, d.get("effect"))
                validate_definition_metadata(stored)
                return stored, constants

            def resolve(stored):
                try:
                    registered = functions.get(stored.id)
                except KeyError:
                    registered = None
                if registered is not None and same_computational_definition(stored, registered):
                    return registered, None
                else:
                    return stored, f"{stored.id} v{stored.version} is not registered with the saved interface"

            def decode_node(raw):
                extra = " external" if version >= 4 and type(raw) is dict and "external" in raw else ""
                if version >= 6 and type(raw) is dict and "structure" in raw:
                    extra += " structure"
                n = _fields(raw, "id position source definition last error cancelled" + (" expanded" if version >= 2 else "") + extra)
                external = tuple(_port_id(p) for p in _list(n.get("external", []), MAX_OBJECTS))
                if kind == "template" and (n["source"] or n["last"] is not None or n["error"] is not None or n["cancelled"]):
                    raise ProjectFormatError("a template cannot carry results or execution status")
                node_id = _id(n["id"], r"n[1-9][0-9]{0,8}")
                if type(n["position"]) is not list or len(n["position"]) != 2:
                    raise ProjectFormatError("invalid node position")
                position = _position(*n["position"])
                source = _flag(n["source"])
                stored, constants = decode_definition(n["definition"])
                unavailable = None
                definition = stored
                ports = stored.outputs
                if "structure" in n:
                    if source:
                        raise ProjectFormatError("a data source cannot be a structure")
                    frame = _fields(n["structure"], "spec contracts")
                    contracts = frame["contracts"]
                    if type(contracts) is not dict or not 1 <= len(contracts) <= 256:
                        raise ProjectFormatError("invalid structure contracts")
                    steps = {k: resolve(decode_definition(v)[0]) for k, v in contracts.items()}
                    definition = build_structure(functions, frame["spec"], contracts=steps)
                    if not same_computational_definition(stored, definition):
                        raise ProjectFormatError("inconsistent structure contract")
                elif stored.id.startswith(PREFIX):
                    raise ProjectFormatError("missing structure body")
                elif source:
                    if (stored.id != "scientificflow.data_source" or stored.version != "1"
                            or stored.parameters or stored.effect is not None or len(ports) != 1 or ports[0].id != "result"):
                        raise ProjectFormatError("invalid data source definition")
                elif stored.id == INPUT_ID:
                    definition = flow_input(ports[0].type)
                    if not same_computational_definition(stored, definition):
                        raise ProjectFormatError("invalid flow input")
                else:
                    definition, unavailable = resolve(stored)
                last, signature = None, None
                if n["last"] is not None:
                    state = _fields(n["last"], "signature outputs")
                    signature = bytes.fromhex(_id(state["signature"], r"[0-9a-f]{64}"))
                    refs = state["outputs"]
                    if type(refs) is not dict or set(refs) != {p.id for p in ports}:
                        raise ProjectFormatError("invalid latest-success ports")
                    last = {p.id: read_value(p.type, refs[p.id]) for p in ports}
                error = None if n["error"] is None else _text(n["error"], MAX_MANIFEST_BYTES, empty=True)
                cancelled = _flag(n["cancelled"])
                return NodeRecord(node_id, definition, constants, last, signature,
                                  error, cancelled, source, unavailable, external), position, _flag(n.get("expanded", False))

            def decode_group(raw, records):
                g = _fields(raw, "id name members inputs outputs expanded held")
                members = [_id(n, r"n[1-9][0-9]{0,8}") for n in _list(g["members"], MAX_NODES)]
                if len(set(members)) != len(members):
                    raise ProjectFormatError("duplicate compound member")
                inputs, outputs = (tuple(_text(k, 160) for k in _list(g[field], MAX_LINKS))
                                   for field in ("inputs", "outputs"))
                held = g["held"]
                if held is not None:
                    if kind == "template" or type(held) is not dict or (held and set(held) != set(outputs)):
                        raise ProjectFormatError("invalid compound publication")
                    for key, item in held.items():
                        _fields(item, "token value")
                        p = endpoint(key)
                        ports = {o.id: o.type for o in records[p.node].definition.outputs}
                        token = bytes.fromhex(_id(item["token"], r"[0-9a-f]{64}"))
                        held[key] = (token, read_value(ports[p.port], item["value"]))
                return Compound(_id(g["id"], r"c[1-9][0-9]{0,8}"), _text(g["name"], 80),
                                frozenset(members), inputs, outputs, _flag(g["expanded"]), held)

            boards, board_ids = [], set()
            node_count = link_count = 0
            for raw_b in _list(manifest["boards"], MAX_BOARDS):
                extra = " compounds" if version >= 5 and type(raw_b) is dict and "compounds" in raw_b else ""
                b = _fields(raw_b, "id name nodes links" + extra)
                board_id = _id(b["id"], r"board-[1-9][0-9]{0,8}")
                if board_id in board_ids:
                    raise ProjectFormatError("duplicate board ID")
                board_ids.add(board_id)
                positions, nodes, links, expanded = {}, [], [], set()
                for raw_n in _list(b["nodes"], MAX_NODES):
                    node_count += 1
                    if node_count > MAX_NODES:
                        raise ProjectFormatError("too many project nodes")
                    node, position, is_expanded = decode_node(raw_n)
                    if node.id in positions:
                        raise ProjectFormatError("duplicate node ID")
                    nodes.append(node)
                    positions[node.id] = position
                    if is_expanded:
                        expanded.add(node.id)
                for raw_link in _list(b["links"], MAX_LINKS):
                    link_count += 1
                    if link_count > MAX_LINKS:
                        raise ProjectFormatError("too many project links")
                    l = _fields(raw_link, "source_node source_port target_node target_port")
                    links.append(Connection(_id(l["source_node"], r"n[1-9][0-9]{0,8}"),
                                            _port_id(l["source_port"]),
                                            _id(l["target_node"], r"n[1-9][0-9]{0,8}"),
                                            _port_id(l["target_port"])))
                records = {n.id: n for n in nodes}
                groups = tuple(decode_group(g, records) for g in _list(b.get("compounds", []), MAX_NODES))
                capture = BoardCapture(board_id, _text(b["name"], 120), tuple(nodes), tuple(links),
                                       positions, frozenset(expanded), groups)
                boards.append(BoardEditor.restore(capture, functions))
            if not boards or len(used) != len(infos)-1:
                raise ProjectFormatError("empty project or unreferenced object member")
            pins = tuple(_id(p, r"n[1-9][0-9]{0,8}") for p in _list(manifest.get("pins", []), MAX_NODES))
            if kind:
                if len(boards) != 1 or not nodes or len(nodes) <= len(pins):
                    raise ProjectFormatError("expected one nonempty selection")
                sources = {n.id for n in nodes if n.source}
                drivers = {edge.source_node for edge in links}
                if len(set(pins)) != len(pins) or not set(pins) <= sources & drivers:
                    raise ProjectFormatError("invalid snapshot input reference")
            return name, tuple(boards), pins
    except ProjectFormatError:
        raise
    except (ObjectFormatError, ValueTypeError, GraphValidationError, ValueError, TypeError,
            KeyError, OSError, RuntimeError, EOFError, OverflowError, RecursionError,
            SyntaxError, zipfile.BadZipFile) as exc:
        raise ProjectFormatError(f"invalid project: {exc}") from exc


class ProjectManager:
    """One live project, independent boards, one detached in-session clipboard."""

    def __init__(self, functions: FunctionLibrary = library, *, initial: BoardEditor | None = None,
                 template_dir: Path | None = None, node_dir: Path | None = None):
        self._template_dir = template_dir
        self.functions = functions
        self.name = "Untitled project"
        self._lock = RLock()
        first = initial if initial is not None else BoardEditor(functions)
        self._boards = {first.id: first}
        self._next_board = 2
        self._epoch = secrets.token_hex(12)
        self._clipboard: BoardCapture | None = None
        self.disk = None
        if node_dir is not None:
            from scientificflow.node_library import NodeLibrary
            self.disk = NodeLibrary(node_dir, functions)
            self.disk.refresh(self)

    def _check_epoch(self, epoch):
        if epoch is not None and epoch != self._epoch:
            raise GraphValidationError("project changed; refresh before applying edits")

    def _board(self, board_id=None, epoch=None):
        self._check_epoch(epoch)
        if board_id is None:
            return next(iter(self._boards.values()))
        try:
            return self._boards[board_id]
        except KeyError as exc:
            raise GraphValidationError("unknown board") from exc

    def _idle(self):
        if any(b.active for b in self._boards.values()):
            raise GraphBusyError("finish or stop the active project run first")

    def _template_path(self, name):
        if self._template_dir is None:
            raise GraphValidationError("compound library requires a desktop session")
        if not re.fullmatch(r"[\w -]{1,60}", _text(name, 60)) or name.strip() != name:
            raise GraphValidationError("use 1–60 letters, digits, spaces, hyphens or underscores")
        return self._template_dir / ("compound-" + name + ".sftemplate")

    def _templates(self):
        if self._template_dir is None:
            return None
        return sorted(p.stem[9:] for p in self._template_dir.glob("compound-*.sftemplate")
                      if p.is_file() and re.fullmatch(r"[\w -]{1,60}", p.stem[9:]))

    def catalog(self):
        with self._lock:
            boards = [{"id": b.id, "name": b.name, "active": b.active} for b in self._boards.values()]
            return {"id": self._epoch, "name": self.name, "boards": boards, "templates": self._templates(),
                    "active": any(b["active"] for b in boards),
                    "clipboard_count": 0 if self._clipboard is None else len(self._clipboard.nodes)}

    def view(self, board_id=None, epoch=None, *, since=None):
        with self._lock:
            board = self._board(board_id, epoch)
            # An inactive tab cannot change until the other board finishes.
            other_key = None
            if not board.active:
                for other in self._boards.values():
                    plan = other.graph.active_plan_id
                    if plan:
                        other_key = f"locked:{board.id}:{plan}"
                        break
            if since and (other_key or board.graph.execution_progress().poll_key) == since:
                return None
            view = board.view()
            view["project"] = self.catalog()
            if view["project"]["active"]:
                if other_key:
                    view["execution"]["poll_key"] = other_key
                for node in view["nodes"] + view["compounds"]:
                    for parameter in node["parameters"]:
                        parameter["editable"] = False
            return view

    def bootstrap(self):
        with self._lock:
            from scientificflow.standard_nodes import GROUP_OPERATIONS
            return {"library": self._board().functions_view(), "view": self.view(),
                    **({"files": self.disk.describe()} if self.disk else {}),
                    "group_options": {"operations": GROUP_OPERATIONS,
                                      "elements": self.functions.types.group_elements()}}

    def load_python(self, path, board_id, epoch, *, reviewed=None):
        from scientificflow.python_worker import discover
        with self._lock:
            board = self._board(board_id, epoch)
            self._idle()
            additions, log, env = discover(path, reviewed=reviewed)
            extended = self.functions.extended(additions)
            if self.disk:
                managed = {key for e in self.disk.entries for key in e.get("ids", [])}
                if any(d.id in managed for d in additions):
                    raise ValueError("Update the managed Python file in the node library instead")
                self.disk.base = self.disk.base.extended(additions)
            resolved = self.publish_functions(extended, additions)
            by_id = {d.id: d for d in additions}
            return {"library": board.functions_view(), "view": self.view(board_id),
                    "loaded": list(by_id), "resolved": resolved, "log": log, "environment": env}

    def publish_functions(self, functions, additions):
        by_id = {d.id: d for d in additions}
        resolved = sum(b.graph.bind_loaded(by_id) for b in self._boards.values()) if by_id else 0
        self.functions = functions
        for board in self._boards.values():
            board.functions = functions
        return resolved

    def library_view(self, board_id):
        return dict(files=self.disk.describe(), library=self._board(board_id).functions_view(),
                    view=self.view(board_id))

    def library_command(self, action, args, board_id, epoch, *, install=None, imported=None):
        with self._lock:
            board = self._board(board_id, epoch)
            self._idle()
            disk = self.disk
            if not disk:
                raise ValueError("File library requires the desktop application")
            if action in ("poll", "refresh"):
                disk.refresh(self, force=action == "refresh")
                if action == "poll" and args["version"] == disk.version:
                    return None
                return self.library_view(board_id)
            disk.refresh(self)
            if args.get("version") != disk.version:
                raise ValueError("Library changed. Refresh and check the files first.")
            if action == "review":
                return disk.review(args["path"])
            if action == "place":
                path = disk.path(args["path"])
                if path.suffix.lower() != ".sfnode":
                    raise ValueError("Choose a .sfnode compound")
                with path.open("rb") as f:
                    return self.import_flow(f, "template", args["x"], args["y"],
                                            board_id=board_id, library_item=True)
            if action == "install" and install is not None:
                extra = disk.approve(self, args["path"], None, install=install)
            elif action == "import" and imported is not None:
                from scientificflow.python_worker import MAX_SCRIPT, read_bounded
                dest = disk.target(args["path"] + "/" + imported.name, ".py")
                self.write_file(dest, read_bounded(imported, MAX_SCRIPT))
                extra = {}
            else:
                extra = disk.change(self, board, action, args)
            disk.refresh(self, force=True)
            return dict(**self.library_view(board_id), **extra)

    def stage_edit(self, board_id, epoch, apply):
        """Publish one validated edit batch. Keep the previous board for UI undo."""
        with self._lock:
            self._idle()
            before = self._board(board_id, epoch)
            staged = before.fork_for_edit()
            created = apply(staged)
            others = [b for b in self._boards.values() if b is not before]
            if (sum(len(b.graph.node_ids) for b in others + [staged]) > MAX_NODES
                    or sum(len(b.graph.connections) for b in others + [staged]) > MAX_LINKS):
                raise GraphValidationError("project node or connection limit exceeded")
            view = staged.view()
            view["project"] = self.catalog()
            self._boards[board_id] = staged
            return before, created, view

    def undo_edit(self, before, epoch):
        with self._lock:
            self._idle()
            current = self._board(before.id, epoch)
            before._next_id = max(before._next_id, current._next_id)
            self._boards[before.id] = before
            return self.view(before.id, epoch)

    def board_command(self, action, payload, board_id=None, epoch=None):
        with self._lock:
            board = self._board(board_id, epoch)
            if action not in ("stop", "pause", "resume", "authorize_effect", "continue_step"):
                self._idle()
            result = board.command(action, payload)
            result["view"]["project"] = self.catalog()
            return result

    def inspect(self, board_id, epoch, node_id, port, indices, offset):
        with self._lock:
            return self._board(board_id, epoch).graph.preview_result(node_id, port, indices, offset)

    def export_object(self, board_id, epoch, node_id, port, result_key=None):
        output = io.BytesIO()
        self.write_object(output, board_id, epoch, node_id, port, result_key)
        return output.getvalue()

    def write_object(self, output, board_id, epoch, node_id, port, result_key=None):
        with self._lock:
            self._idle()
            graph = self._board(board_id, epoch).graph
            graph.write_result(output, node_id, port, result_key)

    def import_object(self, data, x, y, board_id=None, epoch=None):
        with self._lock:
            self._idle()
            result = self._board(board_id, epoch).import_object(data, x, y)
            result["view"]["project"] = self.catalog()
            return result

    def command(self, action, payload, board_id=None, epoch=None):
        with self._lock:
            self._idle()
            board = self._board(board_id, epoch)
            created = ()
            if action == "new_board":
                _fields(payload, "name")
                if len(self._boards) >= MAX_BOARDS:
                    raise GraphValidationError("board limit reached")
                name = _text(payload["name"], 120)
                new_id = f"board-{self._next_board}"
                self._next_board += 1
                board = BoardEditor(self.functions, board_id=new_id, name=name)
                self._boards[board.id] = board
            elif action == "rename_board":
                _fields(payload, "name")
                board.name = _text(payload["name"], 120)
            elif action == "rename_project":
                _fields(payload, "name")
                self.name = _text(payload["name"], 120)
            elif action in ("copy_nodes", "cut_nodes", "copy_snapshot"):
                _fields(payload, "nodes")
                ids = tuple(_id(n, r"[nc][1-9][0-9]{0,8}") for n in _list(payload["nodes"], MAX_NODES))
                captured = (capture_selection(board, ids, "snapshot", True)[0]
                            if action == "copy_snapshot" else board.capture(ids))
                if action == "cut_nodes":
                    board.remove_nodes(list(ids))
                self._clipboard = captured
            elif action == "paste_nodes":
                _fields(payload, "x y")
                if self._clipboard is None:
                    raise GraphValidationError("clipboard is empty")
                created = board.paste(self._clipboard, payload["x"], payload["y"])
            elif action == "save_compound":
                _fields(payload, "node name")
                path = self._template_path(payload["name"])
                group = board._group(_id(payload["node"], r"c[1-9][0-9]{0,8}"))
                path.parent.mkdir(parents=True, exist_ok=True)
                self.save_flow_file(path, [group.id], "template", board_id=board.id)
            elif action == "place_compound":
                _fields(payload, "name x y")
                path = self._template_path(payload["name"])
                with path.open("rb") as stream:
                    return self.import_flow(stream, "template", payload["x"], payload["y"],
                                            board_id=board.id, library_item=True)
            elif action == "update_instance":
                _fields(payload, "node previous version")
                node = _id(payload["node"], r"n[1-9][0-9]{0,8}")
                old = board.graph.definition(node)
                try:
                    new = self.functions.get(old.id)
                except KeyError:
                    raise GraphValidationError("load the new function definition first") from None
                if (old.version != payload["previous"] or new.version != payload["version"]
                        or old.version == new.version):
                    raise GraphValidationError("definition changed, review the available versions again")
                board.graph.replace_definition(node, new)
            else:
                raise GraphValidationError("unknown project command")
            return {"view": self.view(board.id), "created_nodes": list(created)}

    def export_flow(self, nodes, kind, **options) -> bytes:
        output = io.BytesIO()
        self.write_flow(output, nodes, kind, **options)
        return output.getvalue()

    def save_flow_file(self, path, nodes, kind, *, overwrite=False, **options):
        self.write_atomic(path, lambda output: self.write_flow(output, nodes, kind, **options),
                          overwrite=overwrite)

    def write_flow(self, output, nodes, kind, *, include_inputs=None, board_id=None, epoch=None):
        with self._lock:
            self._idle()
            board = self._board(board_id, epoch)
            ids = tuple(_id(n, r"[nc][1-9][0-9]{0,8}") for n in _list(nodes, MAX_NODES))
            if include_inputs is None:
                include_inputs = kind == "snapshot"
            capture, pins = capture_selection(board, ids, kind, include_inputs, detach=False)
            write_project(output, "Selection", (capture,), kind=kind, pins=pins)

    def import_flow(self, data, kind, x, y, *, include_inputs=True, board_id=None, epoch=None, library_item=False):
        with self._lock:
            self._idle()
            board = self._board(board_id, epoch)
            if type(kind) is not str or kind not in FORMATS or type(include_inputs) is not bool:
                raise ProjectFormatError("invalid flow options")
            _, (candidate,), pins = _decode(data, self.functions, kind)
            if library_item:
                root = next((g for g in candidate.graph.compounds.values()
                             if g.members == set(candidate.graph.node_ids)), None)
                if root is None:
                    raise ProjectFormatError("library template must contain one compound")
                candidate.set_expanded(root.id, False)
            if pins and not include_inputs:
                ids = tuple(n for n in candidate.graph.node_ids if n not in pins)
                capture, _ = capture_selection(candidate, ids, "snapshot", False)
            else:
                # Candidate is private and paste makes the detached copy.
                capture = candidate._capture(None, detach=False)
            if (sum(len(b.graph.node_ids) for b in self._boards.values()) + len(capture.nodes) > MAX_NODES
                    or sum(len(b.graph.connections) for b in self._boards.values()) + len(capture.links) > MAX_LINKS):
                raise ProjectFormatError("import would exceed project node/link limits")
            created = board.paste(capture, x, y)
            return {"view": self.view(board.id), "created_nodes": list(created)}

    def export_project(self, epoch=None) -> bytes:
        output = io.BytesIO()
        self.write_project(output, epoch)
        return output.getvalue()

    def write_project(self, output, epoch=None):
        with self._lock:
            self._check_epoch(epoch)
            self._idle()
            write_project(output, self.name, tuple(b._capture(None, detach=False) for b in self._boards.values()))

    def open_project(self, data, epoch=None):
        with self._lock:
            self._check_epoch(epoch)
            self._idle()
            name, boards = loads_project(data, self.functions)
            # Entire candidate validated before replacing any live state.
            self.name = name
            self._boards = {b.id: b for b in boards}
            self._next_board = max(int(b.id.split("-")[1]) for b in boards) + 1
            self._clipboard = None
            self._epoch = secrets.token_hex(12)
            return {"view": self.view()}

    def save_file(self, path: Path, *, overwrite: bool = False, epoch=None):
        """Explicit Python file API: stage in same directory, then publish.

        Web never receives a server filesystem path; the browser chooses its
        download. Overwriting via this Python API must be explicitly requested.
        """
        self.write_atomic(path, lambda output: self.write_project(output, epoch), overwrite=overwrite)

    @staticmethod
    def write_file(path: Path, data: bytes, *, overwrite: bool = False):
        ProjectManager.write_atomic(path, lambda file: file.write(data), overwrite=overwrite)

    @staticmethod
    def write_atomic(path, writer, *, overwrite=False):
        """Publish a complete staged file atomically."""
        path = Path(path)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".sfproject-", delete=False) as file:
                temporary = Path(file.name)
                writer(file)
                file.flush()
                os.fsync(file.fileno())
            if overwrite:
                os.replace(temporary, path)
            elif os.name == "nt":
                # Windows rename is no-clobber; unlike a hard link this also
                # works on supported Windows filesystems without link rights.
                os.rename(temporary, path)
            else:
                os.link(temporary, path)  # atomic publication, fails if destination exists
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def open_file(self, path: Path, *, epoch=None):
        with Path(path).open("rb") as file:
            return self.open_project(file, epoch)

    def stop_all(self):
        with self._lock:
            for board in self._boards.values():
                board.stop()

    def wait_all(self):
        with self._lock:
            boards = tuple(self._boards.values())
        for board in boards:
            board.wait()
