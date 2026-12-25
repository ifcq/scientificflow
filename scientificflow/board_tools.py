"""Desktop-only MCP adapter. Only the normal desktop command loop edits the project."""
from __future__ import annotations

from io import BytesIO
import math
from pathlib import Path
import re
import secrets
import time
import tokenize
import unicodedata

from scientificflow import mcp_server as ipc


def batch(board, edits):
    if type(edits) is not list or not 1 <= len(edits) <= 40:
        raise ValueError("Expected 1–40 edits")
    created = {}
    for index, item in enumerate(edits, 1):
        if type(item) is not dict or type(item.get("action")) is not str:
            raise ValueError(f"Invalid edit {index}")
        action = item["action"]
        if action not in ipc.ACTIONS or set(item) != {"action", *ipc.ACTIONS[action].split()}:
            raise ValueError(f"Unsupported operation or fields at edit {index}")
        payload = dict(item)
        del payload["action"]
        if action == "place":
            alias = payload.pop("alias")
            if type(alias) is not str or not re.fullmatch(r"\$[a-zA-Z]\w{0,39}", alias) or alias in created:
                raise ValueError("Use a unique place alias such as $a")
        for key in ("source_node", "target_node", "node_id"):
            if key in payload:
                payload[key] = created.get(payload[key], payload[key])
        result = board.apply_command(action, payload)
        if action == "place":
            created[alias] = result
    return created


def describe(node):
    d, state = node["definition"], node["state"]
    controls = {}
    for p in node["parameters"]:
        control = dict(type=p["type"], connected=p["connected"], editable=p["editable"])
        if p["control"] in ("bool", "int", "float"):
            control["text"] = p["value"]
        controls[p["name"]] = control
    return dict(id=node["id"], name=d["name"], definition_id=d["id"], version=d["version"],
                x=node["x"], y=node["y"], inputs=d["inputs"], outputs=d["outputs"],
                parameters=controls, has_result=state["has_result"],
                dirty=state["dirty"], failed=bool(state["error"]), unavailable=bool(node["unavailable"]))


def page(rows, offset):
    if type(offset) is not int or not 0 <= offset <= len(rows):
        raise ValueError("Invalid page offset")
    end = min(len(rows), offset + 20)
    return rows[offset:end], end if end < len(rows) else None


def reviewable(source):
    if type(source) is not str or not source.strip() or len(source.encode()) > 65536:
        raise ValueError("Expected 1–65536 bytes of UTF-8 Python source")
    if any(unicodedata.category(c) in ("Cf", "Cc") and c not in "\t\r\n" for c in source):
        raise ValueError("Remove hidden controls from the script")
    raw = source.encode("utf-8")
    if tokenize.detect_encoding(BytesIO(raw).readline)[0] != "utf-8":
        raise ValueError("Scripts must use UTF-8")
    # Compile only to check syntax. Never import or evaluate a proposal here.
    compile(raw, "<proposal>", "exec", dont_inherit=True)
    return source


class BoardLink:
    """A short-lived mailbox in the current Windows profile, bound to one tab."""

    def __init__(self, manager, scope, *, allow_library=False):
        self.allow_library = allow_library and manager.disk is not None
        self.manager = manager
        self.scope = scope
        self.board, self.project = scope["board"], scope["project"]
        manager.view(self.board, self.project)
        self.session = secrets.token_hex(6)
        self.folder = ipc.root() / self.session
        self.folder.mkdir(parents=True)
        self.heartbeat = self.folder / "live"
        self.heartbeat.touch()
        self.next_touch = time.monotonic() + 3
        self.proposal = None
        self.invalidate()

    def invalidate(self):
        self.revision = self.session + "." + secrets.token_hex(8)
        self.before = None

    def close(self):
        self.heartbeat.unlink(missing_ok=True)
        for file in self.folder.iterdir():
            if re.fullmatch(r"[0-9a-f]{32}\.(in|out|tmp)", file.name):
                try:
                    file.unlink()
                except OSError:
                    pass
        try:
            self.folder.rmdir()
        except OSError:
            pass

    def status(self):
        return dict(session=self.session, revision=self.revision, undo=self.before is not None)

    def sync(self):
        # A dialog, drag or tab transition can interrupt a poll after commit.
        return dict(changed=False, proposal=self.proposal,
                    view=self.manager.view(self.board, self.project), **self.status())

    def undo(self, revision):
        if self.before is None or revision != self.revision:
            raise ValueError("This edit can no longer be undone")
        view = self.manager.undo_edit(self.before, self.project)
        self.invalidate()
        return dict(view=view, **self.status())

    def install(self, token):
        p = self.proposal
        if not self.allow_library or not p or p["token"] != token or "path" not in p:
            raise ValueError("Missing library proposal")
        result = self.manager.library_command("install", p, self.board, self.project,
                                              install=p["source"].encode())
        self.proposal = None
        self.invalidate()
        return dict(**result, **self.status())

    def review(self, token, grant):
        if not self.proposal or self.proposal["token"] != token:
            raise ValueError("This proposal is no longer pending")
        if grant is None:
            self.proposal = None
            self.revision = self.session + "." + secrets.token_hex(8)
            return
        if "path" in self.proposal:
            raise ValueError("Use the reviewed library destination")
        if type(grant) is not dict or set(grant) != {"path", "overwrite"} or grant["overwrite"] is not False:
            raise ValueError("Choose a new Python file")
        path = Path(grant["path"])
        if not path.is_absolute() or path.suffix.lower() != ".py":
            raise ValueError("Choose a new .py file")
        source = self.proposal["source"].encode()
        with self.manager._lock:
            self.manager._idle()
            self.manager._board(self.board, self.project)
            self.manager.write_file(path, source)
            try:
                loaded = self.manager.load_python(path, self.board, self.project, reviewed=source)
            except Exception as exc:
                raise ValueError(f"Saved {path.name}, registration failed: {exc}") from exc
            self.proposal = None
            self.invalidate()
            return dict(**loaded, **self.status())

    def poll(self, blocked):
        if time.monotonic() >= self.next_touch:
            self.heartbeat.touch()
            self.next_touch = time.monotonic() + 3
            # A disconnected client may never collect its reply.
            for reply in self.folder.glob("*.out"):
                if re.fullmatch("[a-f0-9]{32}", reply.stem):
                    try:
                        if time.time() - reply.stat().st_mtime > 30:
                            reply.unlink()
                    except OSError:
                        pass
        for request in self.folder.glob("*.in"):
            if not re.fullmatch("[a-f0-9]{32}", request.stem):
                continue
            try:
                data = ipc.read(request)
                request.unlink()  # Claim once, including rejected requests.
            except OSError:
                continue
            except (ValueError, RecursionError):
                request.unlink(missing_ok=True)
                continue
            event = None
            try:
                deadline = data["deadline"]
                if not math.isfinite(deadline) or not 0 < deadline - time.monotonic() <= ipc.TIMEOUT:
                    continue
                reply, event = self.call(data["name"], data["arguments"], blocked)
            except Exception as exc:
                reply = dict(error=str(exc)[:1000] or "Invalid request")
            try:
                ipc.publish(request.with_suffix(".out"), reply)
            except ValueError:
                ipc.publish(request.with_suffix(".out"), dict(error="Response too large. Narrow the search."))
            except OSError:
                pass  # The desktop must still see any committed edit.
            return event
        return None

    def call(self, name, args, blocked=False):
        spec = next((t["inputSchema"] for t in ipc.TOOLS if t["name"] == name), None)
        if (not spec or type(args) is not dict or not set(spec["required"]) <= args.keys()
                or not args.keys() <= spec["properties"].keys()):
            raise ValueError("Unknown tool or invalid arguments")
        if name == "read_board":
            if args.get("session", self.session) != self.session:
                raise ValueError("Wrong session")
            view = self.manager.view(self.board, self.project)
            nodes, offset = page(view["nodes"], args.get("offset", 0))
            ids = {n["id"] for n in nodes}
            groups = [dict(id=g["id"], name=g["definition"]["name"], members=g["compound"]["members"],
                           expanded=g["expanded"]) for g in view["compounds"]
                      if ids.intersection(g["compound"]["members"])]
            return dict(**self.status(), board=view["board"], compounds=groups, library_enabled=self.allow_library,
                        locked=blocked or view["project"]["active"],
                        nodes=list(map(describe, nodes)), next_offset=offset,
                        connections=[c for c in view["connections"] if c["target_node"] in ids],
                        proposal_pending=self.proposal is not None), None
        if args["revision"] != self.revision:
            raise ValueError("Board changed. Call read_board and recheck before editing.")
        if name in ("list_library", "manage_library") or "path" in args:
            if not self.allow_library:
                raise ValueError("Share again with Manage node library enabled")
        if name == "list_library":
            disk = self.manager.disk
            rows, offset = page(disk.entries, args.get("offset", 0))
            public = [{k:v for k,v in row.items() if k in ("kind","path","ids")} |
                      {"needs_review":row["kind"]=="python" and not row.get("ids"),
                       "invalid":bool(row.get("error"))} for row in rows]
            return dict(entries=public, version=disk.version, next_offset=offset), None
        if name == "list_functions":
            if type(args.get("query", "")) is not str:
                raise ValueError("Search query must be text")
            query = args.get("query", "").casefold()
            library = self.manager._board(self.board, self.project).functions_view()
            matches = [dict(id=d["id"], name=d["name"], version=d["version"], inputs=d["inputs"],
                            outputs=d["outputs"], configurable=[p["name"] for p in d["parameters"]
                            if p["kind"] == "configurable"], effect=bool(d["effect"]))
                       for d in library if any(query in d[k].casefold() for k in ("id", "name", "category"))]
            items, offset = page(matches, args.get("offset", 0))
            return dict(functions=items, next_offset=offset), None
        if blocked or self.proposal:
            raise ValueError("Finish or discard the pending desktop edit or review first.")
        self.manager._idle()
        if name == "manage_library":
            action = args["action"]
            extra = {"mkdir": set(), "move": {"target"}, "archive": set(),
                     "save_compound": {"node"}, "place": {"x", "y"}}
            if action not in extra or set(args) != {"revision", "action", "path", "version"} | extra[action]:
                raise ValueError("Invalid library action or fields")
            try:
                result = self.manager.library_command(action, args, self.board, self.project)
            except OSError:
                raise ValueError("File not accessible or name already in use") from None
            self.invalidate()
            created = result.pop("created_nodes", [])
            return dict(**self.status(), version=self.manager.disk.version,
                        action=action, path=args["path"], created_nodes=created), dict(
                changed=action=="place", count=1, operation=action, **result, **self.status())
        if name == "propose_python":
            proposal = dict(source=reviewable(args["source"]), token=secrets.token_hex(16))
            if "path" in args:
                self.manager.disk.target(args["path"], ".py")
                proposal.update(path=args["path"], version=self.manager.disk.version)
            self.proposal = proposal
            self.revision = self.session + "." + secrets.token_hex(8)
            return dict(status="Awaiting user review in ScientificFlow. No code executed."), dict(
                changed=False, proposal=self.proposal, **self.status())
        if name != "edit_board":
            raise ValueError("Unsupported tool")
        before, created, view = self.manager.stage_edit(
            self.board, self.project, lambda board: batch(board, args["edits"]))
        self.invalidate()
        self.before = before
        count = len(args["edits"])
        return dict(created=created, applied=count, **self.status()), dict(
            changed=True, view=view, count=count, **self.status())
