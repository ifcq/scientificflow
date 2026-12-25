"""Presentation-neutral single-board adapter for the Python Graph.

It owns layout only. Analysis state, parameters, links, and execution all
remain authoritative in Graph. The ProjectManager owns independent editors.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import json
import math
import re
from threading import RLock, Thread

from scientificflow.structure import Structure, build_structure
from scientificflow.compound import Compound, endpoint
from scientificflow.function_library import LIST_TEXT_LIMIT, FunctionDefinition, FunctionLibrary, library
from scientificflow.graph_runtime import (Connection, Graph, GraphBusyError, GraphValidationError,
                                          NodeRecord, RunReport)
from scientificflow.result_objects import read_object


def _metadata(definition: FunctionDefinition) -> dict:
    return {
        "id": definition.id,
        "version": definition.version,
        "name": definition.name,
        "category": definition.category,
        "effect": definition.effect,
        "isolated": bool(definition.runtime_key),
        "parameters": [
            {"name": p.name, "type": p.type.id, "kind": p.kind, "unit": p.unit,
             **({"fixed_summary": p.default_summary()} if p.kind == "fixed" else {})}
            for p in definition.parameters
        ],
        "inputs": [{"id": p.id, "type": p.type.id} for p in definition.inputs],
        "outputs": [{"id": p.id, "type": p.type.id} for p in definition.outputs],
    }


def _parse_scalar(type_id: str, text: str) -> object:
    limit = LIST_TEXT_LIMIT if type_id in ("list[int]", "list[float]") else 4096
    if type(text) is not str or len(text) > limit:
        raise GraphValidationError(f"parameter editor expects text of at most {limit} characters")
    if type_id == "str":
        return text
    if type_id == "int":
        if re.fullmatch(r"[+-]?[0-9]+", text.strip()):
            try:
                return int(text)
            except ValueError:
                pass
        raise GraphValidationError("expected an integer")
    if type_id == "float":
        try:
            value = float(text)
        except ValueError as exc:
            raise GraphValidationError("expected a floating point number") from exc
        if not math.isfinite(value) and text.strip().lower() not in ("nan", "inf", "+inf", "-inf"):
            raise GraphValidationError("floating point overflow; specify inf/nan explicitly if intended")
        return value
    if type_id == "bool" and text in ("true", "false"):
        return text == "true"
    if type_id in ("list[int]", "list[float]"):
        try:
            value = json.loads(text)
        except (ValueError, RecursionError) as exc:
            raise GraphValidationError("expected a JSON numeric list") from exc
        expected = int if type_id == "list[int]" else float
        if (type(value) is not list or len(value) > 512
                or any(type(item) is not expected for item in value)
                or (expected is float and any(not math.isfinite(item) for item in value))):
            raise GraphValidationError(f"expected at most 512 {expected.__name__} values (float values use decimal points)")
        return value
    raise GraphValidationError(f"unsupported scalar editor value for {type_id}")


def _position(x: object, y: object) -> tuple[float, float]:
    if any(type(v) not in (int, float) or not -10_000_000 <= v <= 10_000_000
           for v in (x, y)):
        raise GraphValidationError("node position must contain finite coordinates within the canvas range")
    return float(x), float(y)


@dataclass(frozen=True, slots=True)
class BoardCapture:
    id: str
    name: str
    nodes: tuple[NodeRecord, ...]
    links: tuple[Connection, ...]
    positions: dict[str, tuple[float, float]]
    expanded: frozenset[str] = frozenset()
    compounds: tuple[Compound, ...] = ()


class BoardEditor:
    """Independent in-memory board and exactly one execution worker."""

    def __init__(self, functions: FunctionLibrary = library, *, board_id: str = "board-1",
                 name: str = "Untitled board") -> None:
        self.graph = Graph()
        self.functions = functions
        self.id = board_id
        self.name = name
        self._positions: dict[str, tuple[float, float]] = {}
        self._expanded: set[str] = set()
        self._next_id = 1
        self._next_group = 1
        self._lock = RLock()
        self._worker: Thread | None = None
        self._report: RunReport | None = None
        self._plan: tuple[str, ...] = ()

    def fork_for_edit(self) -> BoardEditor:
        with self._lock:
            self._assert_idle()
            staged = BoardEditor(self.functions, board_id=self.id, name=self.name)
            staged.graph = self.graph.fork_for_edit()
            staged._positions = self._positions.copy()
            staged._expanded = self._expanded.copy()
            staged._next_id, staged._next_group = self._next_id, self._next_group
            staged._report, staged._plan = self._report, self._plan
            return staged

    def functions_view(self) -> list[dict]:
        return [_metadata(d) for d in sorted(self.functions.definitions,
                                             key=lambda d: (d.category, d.name, d.id))]

    def view(self) -> dict:
        """JSON-safe bounded view of the authoritative server board."""
        with self._lock, self.graph._lock:
            view = self.graph.view()
            active = view.active or bool(self._worker and self._worker.is_alive())
            states = {n.id: n.state for n in view.nodes}
            nodes = []
            for n in view.nodes:
                parameters = []
                for p in n.definition.parameters:
                    if p.kind != "configurable":
                        continue
                    summary, text, local = n.parameters[p.name]
                    control = p.type.id if p.type.id in ("int", "float", "bool", "str", "list[int]", "list[float]") else None
                    parameters.append({
                        "name": p.name, "type": p.type.id, "unit": p.unit,
                        "summary": summary, "value": text if control else None,
                        "control": control, "connected": not local,
                        "editable": not active and local and control is not None and (
                            text is not None or control in ("list[int]", "list[float]")),
                    })
                x, y = self._positions[n.id]
                body = n.definition.function
                frame = None
                if isinstance(body, Structure):
                    frame = dict(spec=body.spec(), definitions={s.id: _metadata(s.definition) for s in body.steps()},
                                 missing={s.id: s.unavailable for s in body.steps() if s.unavailable})
                    if body.kind == "if":
                        link = self.graph._links.get((n.id, "condition"))
                        if link is None:
                            choice = self.graph.parameter_value(n.id, "condition")
                        elif states[link.source_node].dirty:
                            choice = None
                        else:
                            _, choice = self.graph._stored_output(link.source_node, link.source_port)
                        frame["selected"] = None if choice is None else (0 if choice else 1)
                nodes.append({
                    "id": n.id, "definition": _metadata(n.definition), "x": x, "y": y,
                    "parameters": parameters, "state": asdict(n.state),
                    "results": n.summaries, "result_keys": n.result_keys,
                    "source": n.source, "unavailable": n.unavailable,
                    "subgraph": n.subgraph, "expanded": n.id in self._expanded,
                    **({"structure": frame} if frame else {}),
                })
            index = {n["id"]: n for n in nodes}
            return {
                "compounds": [g.describe(self.graph._entries, self.graph._links, index)
                              for g in self.graph.compounds.values()],
                "board": {"id": self.id, "name": self.name},
                "nodes": nodes, "connections": [asdict(link) for link in view.connections],
                "active": active,
                "stop_requested": view.stop_requested,
                "execution": asdict(view.execution), "run_log": self.graph.run_log(),
                "plan": list(self._plan), "report": asdict(self._report) if self._report else None,
            }

    @property
    def active(self) -> bool:
        with self._lock:
            return self.graph.active or bool(self._worker and self._worker.is_alive())

    def _assert_idle(self) -> None:
        if self.active:
            raise GraphBusyError("execution is active; the board is locked")

    def leaves(self, ids):
        groups = self.graph.compounds
        if not ids or len(set(ids)) != len(ids):
            raise GraphValidationError("select unique nodes")
        leaves = set()
        for node in ids:
            members = groups[node].members if node in groups else {node}
            if not leaves.isdisjoint(members):
                raise GraphValidationError("select the compound or its members, not both")
            leaves.update(members)
        if not leaves <= self._positions.keys():
            raise GraphValidationError("unknown selection")
        return tuple(n for n in self._positions if n in leaves)

    def _group(self, group):
        if group not in self.graph.compounds:
            raise GraphValidationError("unknown compound")
        return self.graph.compounds[group]

    def _resolve(self, node, key, *, output=False):
        if node not in self.graph.compounds:
            return node, key
        g = self._group(node)
        if key not in (g.outputs if output else g.inputs):
            raise GraphValidationError("port is not exposed on this compound")
        p = endpoint(key)
        return p.node, p.port

    def group_nodes(self, nodes, name):
        with self._lock, self.graph._lock:
            self._assert_idle()
            if len(nodes) < 2:
                raise GraphValidationError("choose at least two nodes to group")
            members = frozenset(self.leaves(nodes))
            group = Compound(f"c{self._next_group}", name, members, (), ())
            group = group.sync(self.graph._entries, self.graph._links, initial=True)
            self.graph.set_compounds((*self.graph.compounds.values(), group))
            self._next_group += 1
            return group.id

    def _replace_group(self, group):
        self.graph.set_compounds(tuple(group if g.id == group.id else g for g in self.graph.compounds.values()))

    def configure_compound(self, node_id, name, inputs, outputs):
        with self._lock:
            group = self._group(node_id)
            if group.held is not None and set(group.outputs) != set(outputs):
                raise GraphValidationError("complete the interrupted compound before changing its outputs")
            self._replace_group(replace(group, name=name, inputs=tuple(inputs), outputs=tuple(outputs)))

    def add_members(self, node_id, nodes):
        with self._lock:
            group = self._group(node_id)
            members = frozenset(self.leaves(nodes))
            if not group.members.isdisjoint(members):
                raise GraphValidationError("recursive reference or duplicate compound member")
            updated = replace(group, members=group.members | members)
            self._replace_group(updated.sync(self.graph._entries, self.graph._links))

    def ungroup(self, node_id):
        with self._lock:
            self._group(node_id)
            self.graph.set_compounds(tuple(g for g in self.graph.compounds.values() if g.id != node_id))

    def capture(self, node_ids: tuple[str, ...] | None = None) -> BoardCapture:
        return self._capture(node_ids, detach=True)

    def _capture(self, node_ids, *, detach):
        with self._lock:
            if self.active:
                raise GraphBusyError("execution is active")
            if node_ids is not None:
                node_ids = self.leaves(node_ids)
            records, links = self.graph._capture(node_ids, detach=detach)
            selected = {r.id for r in records}
            groups = []
            for g in self.graph.compounds.values():
                if g.members <= selected:
                    if detach and g.held:
                        held = {}
                        for key, (token, value) in g.held.items():
                            spec, _ = self.graph._stored_output(g.id, key)
                            held[key] = (token, spec.snapshot(value))
                        g = replace(g, held=held)
                    groups.append(g)
            return BoardCapture(self.id, self.name, records, links,
                                {record.id: self._positions[record.id] for record in records},
                                frozenset(record.id for record in records if record.id in self._expanded), tuple(groups))

    @classmethod
    def restore(cls, capture: BoardCapture, functions: FunctionLibrary = library) -> BoardEditor:
        board = cls(functions, board_id=capture.id, name=capture.name)
        positions = {node.id: _position(*capture.positions[node.id]) for node in capture.nodes}
        board.graph.append_records(capture.nodes, capture.links, capture.compounds)
        board._next_group = max((int(g.id[1:]) for g in capture.compounds), default=0) + 1
        board._positions = positions
        if not capture.expanded <= positions.keys():
            raise GraphValidationError("unknown expanded node")
        for node_id in capture.expanded:
            board.set_expanded(node_id, True)
        board._next_id = max((int(n.id[1:]) for n in capture.nodes), default=0) + 1
        return board

    def paste(self, capture: BoardCapture, x: float, y: float) -> tuple[str, ...]:
        with self._lock:
            if self.active:
                raise GraphBusyError("execution is active")
            x, y = _position(x, y)
            if not capture.nodes:
                raise GraphValidationError("clipboard is empty")
            anchor_x = min(p[0] for p in capture.positions.values())
            anchor_y = min(p[1] for p in capture.positions.values())
            occupied = set(self.graph.node_ids) | {n.id for n in capture.nodes}
            mapping, positions = {}, {}
            next_id = self._next_id
            for node in capture.nodes:
                while f"n{next_id}" in occupied:
                    next_id += 1
                created = f"n{next_id}"
                next_id += 1
                mapping[node.id] = created
                px, py = capture.positions[node.id]
                positions[created] = _position(x + px - anchor_x, y + py - anchor_y)
            records = tuple(replace(node, id=mapping[node.id]) for node in capture.nodes)
            links = tuple(Connection(mapping[link.source_node], link.source_port,
                                     mapping[link.target_node], link.target_port)
                          for link in capture.links)
            groups = tuple(g.remap(f"c{self._next_group + i}", mapping) for i, g in enumerate(capture.compounds))
            self.graph.append_records(records, links, groups)
            self._next_group += len(groups)
            self._positions.update(positions)
            self._expanded.update(mapping[id] for id in capture.expanded)
            self._next_id = next_id
            return tuple(mapping.values())

    def place(self, definition_id: str, x: float, y: float) -> str:
        with self._lock:
            self._assert_idle()
            position = _position(x, y)
            try:
                definition = self.functions.get(definition_id)
            except KeyError as exc:
                raise GraphValidationError("unknown registered function") from exc
            node_id = f"n{self._next_id}"
            self.graph.add_node(node_id, definition)
            self._positions[node_id] = position
            self._next_id += 1
            return node_id

    def _structure(self, spec, previous=None):
        try:
            return build_structure(self.functions, spec, previous=previous)
        except (ValueError, KeyError, TypeError) as exc:
            raise GraphValidationError(str(exc)) from exc

    def place_structure(self, spec, x, y):
        with self._lock:
            self._assert_idle()
            position = _position(x, y)
            definition = self._structure(spec)
            node_id = f"n{self._next_id}"
            self.graph.add_node(node_id, definition)
            self._positions[node_id] = position
            self._next_id += 1
            return node_id

    def edit_structure(self, node_id, spec):
        with self._lock:
            self._assert_idle()
            old = self.graph.definition(node_id).function
            if not isinstance(old, Structure):
                raise GraphValidationError("select a control frame")
            self.graph.edit_structure(node_id, self._structure(spec, old))
            self._expanded.discard(node_id)

    def place_group(self, operation: str, element: str, count: int, x: float, y: float) -> str:
        from scientificflow.standard_nodes import group_definition
        try:
            definition = group_definition(self.functions, operation, element, count)
        except (ValueError, TypeError) as exc:
            raise GraphValidationError(str(exc)) from exc
        return self.place(definition.id, x, y)

    def set_expanded(self, node_id: str, expanded: bool) -> None:
        with self._lock:
            self._assert_idle()
            if type(expanded) is not bool:
                raise GraphValidationError("expanded must be boolean")
            if node_id in self.graph.compounds:
                self._replace_group(replace(self._group(node_id), expanded=expanded))
                return
            definition = self.graph.definition(node_id)
            if not any(p.kind == "configurable" for p in definition.parameters):
                raise GraphValidationError("node has no parameter subgraph to expand")
            if expanded:
                self._expanded.add(node_id)
            else:
                self._expanded.discard(node_id)

    def move(self, node_id: str, x: float, y: float) -> None:
        with self._lock:
            self._assert_idle()
            self.graph.definition(node_id)  # verify node identity
            self._positions[node_id] = _position(x, y)

    def move_nodes(self, nodes: list[str], dx: float, dy: float) -> None:
        with self._lock:
            self._assert_idle()
            nodes = self.leaves(nodes)
            if any(type(delta) not in (int, float) or not -2e7 <= delta <= 2e7 for delta in (dx,dy)):
                raise GraphValidationError("invalid movement")
            positions = {n: _position(self._positions[n][0]+dx, self._positions[n][1]+dy) for n in nodes}
            self._positions.update(positions)

    def copy_result(self, node_id: str, port: str, x: float, y: float,
                    result_key: str | None = None) -> str:
        with self._lock:
            self._assert_idle()
            position = _position(x, y)
            created = f"n{self._next_id}"
            self.graph.copy_output(node_id, port, created, result_key)
            self._positions[created] = position
            self._next_id += 1
            return created

    def import_object(self, data: bytes, x: float, y: float) -> dict:
        with self._lock:
            position = _position(x, y)
            self._assert_idle()
            from io import BytesIO
            spec, value = read_object(BytesIO(data) if type(data) is bytes else data, stored=True)
            created = f"n{self._next_id}"
            self.graph.add_source(created, spec, value)
            self._positions[created] = position
            self._next_id += 1
            return {"created": created, "view": self.view()}

    def remove(self, node_id: str) -> None:
        self.remove_nodes([node_id])

    def remove_nodes(self, nodes: list[str]) -> None:
        with self._lock:
            self._assert_idle()
            nodes = self.leaves(nodes)
            self.graph.remove_nodes(nodes)
            for node_id in nodes:
                del self._positions[node_id]
                self._expanded.discard(node_id)

    def connect(self, source_node: str, source_port: str,
                target_node: str, target_port: str) -> None:
        with self._lock:
            self._assert_idle()
            if source_node == target_node and source_node in self.graph.compounds:
                raise GraphValidationError("a compound cannot connect to itself; expand to edit internal links")
            self.graph.connect(*self._resolve(source_node, source_port, output=True),
                               *self._resolve(target_node, target_port))

    def disconnect_many(self, links: list[dict]) -> None:
        fields = {"source_node", "source_port", "target_node", "target_port"}
        with self._lock:
            self._assert_idle()
            if (type(links) is not list or not 1 <= len(links) <= 4096 or any(
                type(link) is not dict or set(link) != fields or
                any(type(v) is not str or not v for v in link.values()) for link in links
            )):
                raise GraphValidationError("expected a selection of named links")
            self.graph.disconnect_many(tuple(Connection(**link) for link in links))

    def disconnect(self, target_node: str, target_port: str) -> None:
        with self._lock:
            self._assert_idle()
            self.graph.disconnect(*self._resolve(target_node, target_port))

    def set_parameter(self, node_id: str, name: str, text: str) -> None:
        with self._lock:
            self._assert_idle()
            node_id, name = self._resolve(node_id, name)
            definition = self.graph.definition(node_id)
            for parameter in definition.parameters:
                if parameter.name == name and parameter.kind == "configurable":
                    self.graph.set_parameter(node_id, name, _parse_scalar(parameter.type.id, text))
                    return
            raise GraphValidationError(f"not a Configurable parameter: {node_id}.{name}")

    def run(self, target: str | None) -> None:
        self._start(() if target is None else (target,))

    def run_selected(self, targets: list[str]) -> None:
        if not targets:
            raise GraphValidationError("select at least one target node")
        self._start(tuple(targets))

    def step(self, targets: list[str]) -> None:
        with self._lock:
            if self.active:
                raise GraphValidationError("a paused plan keeps its original targets")
            self._start(tuple(targets), step=True)

    def continue_step(self, pause_id: str) -> None:
        with self._lock:
            self.graph.resume(single_step=True, pause_id=pause_id)

    def pause(self) -> None:
        with self._lock:
            self.graph.request_pause()

    def resume(self) -> None:
        with self._lock:
            self.graph.resume()

    def authorize_effect(self, request_id: str, node_id: str) -> None:
        with self._lock:
            self.graph.authorize_effect(request_id, node_id)

    def _start(self, targets: tuple[str, ...], *, step: bool = False) -> None:
        with self._lock:
            self._assert_idle()
            plan = self.graph.plan_selected(targets) if targets else self.graph.plan_all()

            def completed(report: RunReport) -> None:
                with self._lock:
                    self._report = report

            self._worker = self.graph.start_run(None, completed, targets=targets, step=step)
            self._report = None
            self._plan = plan.order

    def stop(self) -> bool:
        with self._lock:
            return self.graph.request_stop()

    def command(self, action: str, payload: dict) -> dict:
        with self._lock:
            result = self.apply_command(action, payload)
            response = {"view": self.view()}
            if action in ("place", "place_group", "place_structure", "copy_result", "group_nodes"):
                response["created"] = result
            if action == "stop":
                response["stop_accepted"] = result
            return response

    def apply_command(self, action: str, payload: dict):
        """Explicit JSON command boundary, independent of HTTP implementation.

        The transport will authenticate requests before entering this method.
        Only the listed operations/fields are accepted; no callable name
        lookup, analysis code, file access, or implicit execution is exposed.
        """
        actions = {
            "group_nodes": (self.group_nodes, ("nodes", "name")),
            "ungroup": (self.ungroup, ("node_id",)),
            "configure_compound": (self.configure_compound, ("node_id", "name", "inputs", "outputs")),
            "add_members": (self.add_members, ("node_id", "nodes")),
            "place": (self.place, ("definition_id", "x", "y")),
            "place_structure": (self.place_structure, ("spec", "x", "y")),
            "edit_structure": (self.edit_structure, ("node_id", "spec")),
            "place_group": (self.place_group, ("operation", "element", "count", "x", "y")),
            "set_expanded": (self.set_expanded, ("node_id", "expanded")),
            "copy_result": (self.copy_result, ("node_id", "port", "x", "y")),
            "move": (self.move, ("node_id", "x", "y")),
            "move_nodes": (self.move_nodes, ("nodes", "dx", "dy")),
            "remove": (self.remove, ("node_id",)),
            "remove_nodes": (self.remove_nodes, ("nodes",)),
            "connect": (self.connect, ("source_node", "source_port", "target_node", "target_port")),
            "disconnect": (self.disconnect, ("target_node", "target_port")),
            "disconnect_many": (self.disconnect_many, ("links",)),
            "parameter": (self.set_parameter, ("node_id", "name", "text")),
            "use_local": (self.graph.use_local, ("node_id", "name")),
            "run": (self.run, ("target",)),
            "run_selected": (self.run_selected, ("targets",)),
            "start_step": (self.step, ("targets",)),
            "continue_step": (self.continue_step, ("pause_id",)),
            "pause": (self.pause, ()),
            "resume": (self.resume, ()),
            "authorize_effect": (self.authorize_effect, ("request_id", "node_id")),
            "stop": (self.stop, ()),
        }
        if type(action) is not str or action not in actions:
            raise GraphValidationError("unknown editor command")
        method, fields = actions[action]
        if action == "copy_result" and type(payload) is dict and "result_key" in payload:
            fields += ("result_key",)
        if type(payload) is not dict or set(payload) != set(fields):
            raise GraphValidationError(f"invalid fields for {action}")
        for field in fields:
            value = payload[field]
            if field in ("x", "y", "dx", "dy", "count", "expanded", "links", "spec") or (field == "target" and value is None):
                continue
            if field in ("targets", "nodes", "inputs", "outputs"):
                if (type(value) is not list or len(value) > 1024
                        or any(type(item) is not str or not item for item in value)
                        or len(set(value)) != len(value)):
                    raise GraphValidationError("targets must be a list of unique node IDs")
                continue
            if type(value) is not str or (field != "text" and not value):
                raise GraphValidationError(f"{field} must be text")
        with self._lock:
            if action not in ("stop", "pause", "resume", "authorize_effect", "continue_step"):
                self._assert_idle()
            return method(**payload)

    def wait(self, timeout: float | None = None) -> None:
        """For orderly shutdown or tests; UI commands do not wait for execution."""
        with self._lock:
            worker = self._worker
        if worker:
            worker.join(timeout)
