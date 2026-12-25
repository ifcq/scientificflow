"""Desktop node files. Inventory scans never import Python or deserialize code."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat

from scientificflow.python_worker import (MAX_SCRIPT, environment_key, read_bounded,
                                          package_digest, register_script, restore_definitions)

ROOTS = ("UserNodes", "Libraries")
BUILTIN = Path(__file__).with_name("Builtin")


def check_entry(path):
    """Reject links, junctions and other reparse points, including leaf files."""
    try:
        s = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(s.st_mode) or getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Library paths cannot traverse links or junctions")
    return s


def parts(name):
    if not isinstance(name, str) or len(name) > 210:
        raise ValueError("Expected a relative library path of at most 210 characters")
    fields = name.split("/")
    if fields[0] not in ROOTS or any(
            not part or part == "__pycache__" or part.startswith(".") or part.endswith((".", " ")) or part != part.strip()
            or re.search(r'[\x00-\x1f\\:*?"<>|]', part) or os.path.isreserved(part)
            for part in fields):
        raise ValueError("Use a path under UserNodes/ or Libraries/ with ordinary Windows names")
    return fields


def signature(rows):
    return sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


class NodeLibrary:
    def __init__(self, root, functions):
        self.root = Path(root)
        self.cache = self.root.parent / "NodeContracts"
        self.base = functions
        self.stamp = self.env = None
        self.entries = []
        self.builtin = {}
        for index in sorted(BUILTIN.rglob("nodes.json")):
            for key in json.loads(index.read_text(encoding="utf8")):
                self.builtin[key] = index.parent.relative_to(BUILTIN.parent).as_posix()
        check_entry(self.root)
        for name in ROOTS:
            self.path(name).mkdir(exist_ok=True, parents=True)

    def path(self, name):
        dest = self.root
        check_entry(dest)
        for field in parts(name):
            dest /= field
            check_entry(dest)
        return dest

    def target(self, name, extension=None):
        dest = self.path(name)
        if dest.parent == self.root or not dest.parent.is_dir():
            raise ValueError("Create the parent folder first")
        if extension and dest.suffix.lower() != extension:
            raise ValueError("Expected a new " + extension + " file")
        if dest.exists():
            raise FileExistsError("Name already exists in this folder")
        return dest

    def inventory(self):
        rows = []
        errors = []

        def visit(name):
            try:
                path = self.root.joinpath(*parts(name))
                s = check_entry(path)
                if s is None:
                    return
                if stat.S_ISDIR(s.st_mode):
                    rows.append((name, "folder", 0, 0, 0))
                    for child in sorted(path.iterdir(), key=lambda p: p.name.casefold()):
                        if not child.name.startswith(".") and child.name != "__pycache__":
                            visit(name + "/" + child.name)
                elif stat.S_ISREG(s.st_mode) and path.suffix.lower() in (".py", ".sfnode"):
                    rows.append((name, "python" if path.suffix.lower() == ".py" else "compound",
                                 s.st_size, s.st_mtime_ns, s.st_ino))
            except (OSError, ValueError):
                errors.append(name)
        check_entry(self.root)
        for name in ROOTS:
            visit(name)
        return rows, errors

    def contract(self, source):
        if self.env is None:
            self.env = environment_key()
        check_entry(self.cache)
        key = sha256(source + bytes.fromhex(self.env)).hexdigest()
        path = self.cache / (key + ".contract")
        check_entry(path)
        return path

    def saved(self, source):
        path = self.contract(source)
        if not path.is_file():
            return []
        with path.open("rb") as data:
            header = data.readline(4097)
            if len(header) > 4096 or not header.endswith(b"\n"):
                raise ValueError("Invalid registration cache header")
            meta = json.loads(header)
            if (package_digest(data) != meta["digest"] or meta.get("script") != sha256(source).hexdigest()
                    or meta.get("environment") != self.env):
                raise ValueError("Registration cache damaged. Review the script again.")
            return restore_definitions(source, meta["module"], data, self.env)

    def refresh(self, manager, force=False):
        rows, skipped = self.inventory()
        stamp = signature([rows, skipped])
        if not force and stamp == self.stamp:
            return False
        entries, candidates = [], {}
        for name, kind, *_ in rows:
            item = dict(path=name, kind=kind)
            entries.append(item)
            if kind == "python":
                try:
                    source = read_bounded(self.path(name), MAX_SCRIPT)
                    item["digest"] = sha256(source).hexdigest()
                    candidates[name] = self.saved(source)
                except Exception as exc:
                    item["error"] = str(exc)[:240]
        counts = Counter(d.id for defs in candidates.values() for d in defs)
        reserved = {d.id for d in self.base.definitions}
        active = []
        for item in entries:
            definitions = candidates.get(item["path"], [])
            conflicts = [d.id for d in definitions if counts[d.id] > 1 or d.id in reserved]
            if conflicts:
                item["error"] = "Duplicate definition: " + ", ".join(conflicts)
            elif definitions:
                item["ids"] = [d.id for d in definitions]
                active.extend(definitions)
        manager.publish_functions(self.base.extended(active), active)
        self.entries, self.stamp, self.skipped = entries, stamp, skipped
        self.version = signature([stamp, entries])
        return True

    def describe(self):
        return dict(version=self.version, entries=self.entries,
                    builtin=self.builtin, skipped=len(self.skipped))

    def review(self, name):
        path = self.path(name)
        if path.suffix.lower() != ".py":
            raise ValueError("Choose a pending Python file")
        data = read_bounded(path, MAX_SCRIPT)
        source = data.decode("utf-8-sig")
        if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e\u2066-\u2069]", source):
            raise ValueError("Remove hidden controls before review")
        from io import BytesIO
        from tokenize import detect_encoding
        if detect_encoding(BytesIO(data).readline)[0] not in ("utf-8", "utf-8-sig"):
            raise ValueError("Use UTF-8 for managed Python files")
        return dict(source=source, digest=sha256(data).hexdigest())

    def approve(self, manager, name, digest, *, install=None):
        if install is None:
            path = self.path(name)
            reviewed = self.review(name)
            raw = read_bounded(path, MAX_SCRIPT)
            if reviewed["digest"] != digest or sha256(raw).hexdigest() != digest:
                raise ValueError("File changed. Review the latest source first.")
        else:
            path = self.target(name, ".py")
            raw = install
        with register_script(path, raw) as (raw, module, data, env, log):
            definitions = restore_definitions(raw, module, data, env)
            existing = {d.id for d in manager.functions.definitions}
            for d in definitions:
                if d.id in existing:
                    raise ValueError(f"Duplicate definition {d.id}. Move the previous file out of the library first.")
                for board in manager._boards.values():
                    for key in board.graph.node_ids:
                        old = board.graph.definition(key)
                        if old.id == d.id and old.runtime_key and old.runtime_key != d.runtime_key and old.version == d.version:
                            raise ValueError(f"Change the version for {d.id} before updating this implementation")
            self.env = env
            contract = self.contract(raw)
            contract.parent.mkdir(exist_ok=True)
            header = json.dumps(dict(module=module, digest=package_digest(data),
                                     script=sha256(raw).hexdigest(), environment=env)).encode()
            if install is not None:
                manager.write_file(path, raw)
            elif read_bounded(path, MAX_SCRIPT) != raw:
                raise ValueError("File changed during registration. Review again.")
            def write_contract(output):
                output.write(header + b"\n")
                shutil.copyfileobj(data, output, 1024*1024)

            manager.write_atomic(contract, write_contract, overwrite=True)
            return dict(loaded=[d.id for d in definitions], log=log, environment=env)

    def relocate(self, name, target):
        src = self.path(name)
        if name in ROOTS or not any(e["path"] == name for e in self.entries):
            raise ValueError("Choose a managed file or subfolder")
        if src.is_dir():
            known = {e["path"] for e in self.entries}
            def inaccessible(error):
                raise error

            for folder, dirs, files in os.walk(src, onerror=inaccessible):
                for leaf in dirs + files:
                    child = Path(folder) / leaf
                    check_entry(child)
                    if child.relative_to(self.root).as_posix() not in known:
                        raise ValueError("Folder contains unmanaged items. Move them in Explorer first.")
        if target:
            dst = self.target(target, None if src.is_dir() else src.suffix.lower())
            if dst.is_relative_to(src):
                raise ValueError("Cannot move a folder into itself")
        else:
            archive = self.root.parent / "ArchivedNodes"
            check_entry(archive)
            dst = archive / secrets.token_hex(8) / src.name
            dst.parent.mkdir(parents=True)
        src.rename(dst)  # Windows refuses an existing destination.

    def change(self, manager, board, op, args):
        name = args["path"]
        if op == "mkdir":
            self.target(name).mkdir()
        elif op == "move":
            if not args.get("target"):
                raise ValueError("Specify a new relative path")
            self.relocate(name, args["target"])
        elif op == "archive":
            self.relocate(name, None)
        elif op == "approve":
            return self.approve(manager, name, args["digest"])
        elif op == "save_compound":
            path = self.target(name, ".sfnode")
            group = board._group(args["node"])
            manager.save_flow_file(path, [group.id], "template", board_id=board.id)
        else:
            raise ValueError("Unknown library operation")
        return {}
