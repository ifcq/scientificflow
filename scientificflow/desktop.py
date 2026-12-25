"""Private, line-framed desktop transport. No network or web server imports.

The native host separates the page request from paths chosen in Windows
dialogs. Only the host can supply a file grant. A worker runs analysis as
usual, so a pending effect, step or pause never blocks the command reader.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import MAX_DEPTH


def fields(data, names):
    if type(data) is not dict or set(data) != set(names.split()):
        raise ValueError("unexpected desktop request fields")


def text(value):
    if type(value) is not str or not value:
        raise ValueError("expected nonempty text")
    return value


def dispatch(manager: ProjectManager, request: dict, grant=None):
    fields(request, "id op scope args")
    if type(request["id"]) is not int:
        raise ValueError("invalid request id")
    op, scope, args = text(request["op"]), request["scope"], request["args"]
    files = {"save": ".sfproject", "open": ".sfproject", "load_python": ".py",
             "export": ".sfobj", "import": ".sfobj"}
    files.update(save_template=".sftemplate", save_snapshot=".sfsnapshot",
                 import_flow=(".sftemplate", ".sfsnapshot"))
    if op in files:
        fields(grant, "path overwrite")
        path = Path(text(grant["path"]))
        overwrite = grant["overwrite"]
        allowed = files[op] if isinstance(files[op], tuple) else (files[op],)
        if (not path.is_absolute() or path.suffix.lower() not in allowed
                or type(overwrite) is not bool):
            raise ValueError("choose a local " + " or ".join(allowed) + " file")
    elif grant is not None:
        raise ValueError("unexpected file grant")
    if op == "bootstrap":
        fields(args, "")
        if scope is not None:
            raise ValueError("unexpected project")
        return manager.bootstrap()
    fields(scope, "project board")
    board, project = text(scope["board"]), text(scope["project"])
    if op in ("save_template", "save_snapshot"):
        fields(args, "nodes include_inputs")
        if type(args["include_inputs"]) is not bool:
            raise ValueError("specify whether to include external values")
        manager.save_flow_file(path, args["nodes"], op.removeprefix("save_"), overwrite=overwrite,
                               include_inputs=args["include_inputs"], board_id=board, epoch=project)
        return path.name
    if op == "import_flow":
        fields(args, "x y include_inputs")
        kind = "snapshot" if path.suffix.lower() == ".sfsnapshot" else "template"
        with path.open("rb") as stream:
            return manager.import_flow(stream, kind, args["x"], args["y"],
                                       include_inputs=args["include_inputs"], board_id=board, epoch=project)
    if op == "load_python":
        fields(args, "")
        return manager.load_python(path, board, project)
    if op == "state":
        fields(args, "since")
        since = args["since"]
        return manager.view(board, project, since=None if since is None else text(since))
    if op in ("command", "project"):
        fields(args, "action payload")
        command = manager.command if op == "project" else manager.board_command
        return command(text(args["action"]), args["payload"], board, project)
    if op == "preview":
        fields(args, "node port path offset")
        indices = args["path"]
        if type(indices) is not list or len(indices) > MAX_DEPTH:
            raise ValueError("invalid result path")
        return manager.inspect(board, project, text(args["node"]), text(args["port"]),
                               tuple(indices), args["offset"])
    if op == "open":
        fields(args, "")
        return manager.open_file(path, epoch=project)
    if op == "save":
        fields(args, "")
        manager.save_file(path, overwrite=overwrite, epoch=project)
        return path.name
    if op == "import":
        fields(args, "x y")
        with path.open("rb") as stream:
            return manager.import_object(stream, args["x"], args["y"], board, project)
    if op == "export":
        fields(args, "node port key")
        manager.write_atomic(path, lambda output: manager.write_object(
            output, board, project, text(args["node"]), text(args["port"]), text(args["key"])), overwrite=overwrite)
        return path.name
    raise ValueError("unknown desktop operation")


class DesktopSession:
    """Keep incoming tool requests serialized with desktop actions and file grants."""

    def __init__(self, manager):
        self.manager = manager
        self.link = None
        self.pending_edit = None

    def close(self):
        self.pending_edit = None
        if self.link:
            link, self.link = self.link, None
            try:
                link.close()
            except OSError:
                # Lost mailbox access must not interrupt tab changes or shutdown.
                pass

    def handle(self, request, grant):
        seen = None
        if type(request) is dict and "seen" in request:
            request = request.copy()
            seen = request.pop("seen")
        fields(request, "id op scope args")
        op, scope, args = request["op"], request["scope"], request["args"]
        if type(request["id"]) is not int:
            raise ValueError("invalid request id")
        if op in ("library", "library_import", "library_trust"):
            fields(scope, "project board")
            fields(args, "action payload")
            action, payload = text(args["action"]), args["payload"]
            imported = None
            if action == "import":
                fields(grant, "path overwrite")
                imported = Path(text(grant["path"]))
                if op != "library_import" or not imported.is_absolute() or imported.suffix.lower() != ".py":
                    raise ValueError("Choose a Python file")
            elif action == "approve":
                if op != "library_trust" or grant != {"trusted": True}:
                    raise ValueError("Review and trust the file in ScientificFlow first")
            elif op != "library" or grant is not None:
                raise ValueError("Unexpected library grant")
            if self.pending_edit and self.pending_edit != seen and action not in ("poll", "refresh"):
                raise ValueError("Review the latest Codex change first")
            result = self.manager.library_command(action, payload, text(scope["board"]),
                                                  text(scope["project"]), imported=imported)
            if self.link and result and action != "review":
                self.link.invalidate()
                self.pending_edit = None
            return result
        if text(op).startswith("link_"):
            fields(scope, "project board")
            text(scope["project"])
            text(scope["board"])
            if grant is not None and op not in ("link_load", "link_install"):
                raise ValueError("unexpected file grant")
            if op == "link_start":
                from scientificflow.board_tools import BoardLink
                if args != {}:
                    fields(args, "library")
                self.close()
                self.link = BoardLink(self.manager, scope, allow_library=args.get("library") is True)
                return self.link.status()
            if self.link is None or self.link.scope != scope:
                raise ValueError("Codex sharing ended. Reconnect on this board.")
            if op == "link_stop":
                fields(args, "")
                self.close()
                return None
            if op == "link_poll":
                fields(args, "blocked revision")
                if type(args["blocked"]) is not bool:
                    raise ValueError("invalid link state")
                if args["revision"] != self.link.revision:
                    return self.link.sync()
                if self.pending_edit == args["revision"]:
                    self.pending_edit = None
                event = self.link.poll(args["blocked"])
                if event and (event["changed"] or event.get("proposal")):
                    self.pending_edit = event["revision"]
                return event
            if op == "link_undo":
                fields(args, "revision")
                result = self.link.undo(args["revision"])
                self.pending_edit = None
                return result
            if op == "link_install":
                fields(args, "token")
                if grant != {"trusted": True}:
                    raise ValueError("Missing native trust confirmation")
                result = self.link.install(text(args["token"]))
                self.pending_edit = None
                return result
            if op in ("link_load", "link_reject"):
                fields(args, "token")
                if op == "link_load" and not grant:
                    raise ValueError("missing native file grant")
                result = self.link.review(text(args["token"]), grant)
                self.pending_edit = None
                return result
            raise ValueError("unknown link operation")
        # A local click may have been sent while an external edit was still
        # crossing the pipe. Never run/save/overwrite an unseen configuration.
        if self.pending_edit and op not in ("bootstrap", "state", "preview"):
            if self.pending_edit != seen:
                raise ValueError("Codex just changed this board. Review the change and retry.")
            self.pending_edit = None
        value = dispatch(self.manager, request, grant)
        if self.link:
            if (op in ("open", "bootstrap") or (op == "state" and self.link.scope != scope)
                    or (op == "project" and args["action"] == "new_board")):
                self.close()
            elif op in ("command", "project", "load_python", "import", "import_flow"):
                self.link.invalidate()
        return value


def serve(reader, writer, manager=None):
    if manager is None:
        local = Path(os.environ.get("LOCALAPPDATA") or Path.home())
        manager = ProjectManager(template_dir=local / "ScientificFlow" / "Compounds",
                                 node_dir=local / "ScientificFlow" / "Nodes")
    session = DesktopSession(manager)
    try:
        for line in reader:
            identifier = None
            try:
                envelope = json.loads(line)
                fields(envelope, "request grant")
                request = envelope["request"]
                identifier = request.get("id") if type(request) is dict else None
                value = session.handle(request, envelope["grant"])
                reply = json.dumps({"id": identifier, "value": value}, separators=(",", ":"), allow_nan=False)
            except Exception as exc:
                reply = json.dumps({"id": identifier, "error": str(exc) or type(exc).__name__})
            writer.write(reply.encode("ascii") + b"\n")
            writer.flush()
    finally:
        session.close()
        manager.stop_all()
        manager.wait_all()


def main(manager=None):
    # Reserve the protocol pipe even when a registered function prints.
    with os.fdopen(os.dup(sys.stdout.fileno()), "wb") as writer:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        sys.stdout = sys.stderr
        serve(sys.stdin.buffer, writer, manager)


if __name__ == "__main__":
    main()
