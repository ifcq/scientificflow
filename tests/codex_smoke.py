"""Optional local smoke test with the installed Codex CLI. No model turn or desktop user data."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Thread
from queue import Queue
import time
from tempfile import TemporaryDirectory




def main():
    temp = TemporaryDirectory()
    # The application mailbox remains reachable by Codex, but all node files are disposable.
    fixture = ("from scientificflow.desktop import main,ProjectManager,Path,sys;"
               "main(ProjectManager(node_dir=Path(sys.argv[1])/'Nodes'))")
    desktop = subprocess.Popen([sys.executable, "-E", "-s", "-B", "-u", "-c", fixture, temp.name],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    scope = None

    def ui(op, grant=None, **args):
        request = dict(id=1, op=op, scope=scope, args=args)
        desktop.stdin.write(json.dumps(dict(request=request, grant=grant)).encode() + b"\n")
        desktop.stdin.flush()
        line = desktop.stdout.readline()
        reply = json.loads(line)
        if "error" in reply:
            raise RuntimeError(reply["error"])
        result = reply["value"]
        if op == "link_poll" and result and result["changed"]:
            # Native host uses this exact prefix for the unsaved-changes indicator.
            assert line.startswith(b'{"id":1,"value":{"changed":true,')
        return result
    messages = Queue()
    process = subprocess.Popen([shutil.which("codex"), "app-server", "--stdio"],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def pump():
        for line in process.stdout:
            messages.put(json.loads(line))
        messages.put(None)

    Thread(target=pump, daemon=True).start()
    serial = 0

    def rpc(method, params, notify=False):
        nonlocal serial
        serial += 1
        message = dict(method=method, params=params)
        if not notify:
            message["id"] = serial
        process.stdin.write(json.dumps(message).encode() + b"\n")
        process.stdin.flush()
        if notify:
            return
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            data = messages.get(timeout=max(0.1, deadline-time.monotonic()))
            if not data:
                raise RuntimeError("Codex exited")
            if data.get("id") == serial:
                if "error" in data:
                    raise RuntimeError(data["error"])
                return data["result"]
        raise TimeoutError(method)

    try:
        rpc("initialize", dict(clientInfo=dict(name="sf_smoke", version="1.0"),
                               capabilities=dict(experimentalApi=True)))
        rpc("initialized", {}, True)
        thread = rpc("thread/start", dict(cwd=str(Path.cwd()), ephemeral=True))["thread"]["id"]
        servers = rpc("mcpServerStatus/list", dict(serverName="scientificflow", threadId=thread))["data"]
        tools = next(d["tools"] for d in servers if d["name"] == "scientificflow")
        print("Codex discovered", sorted(tools), flush=True)
        assert set(tools) == {"read_board", "list_functions", "edit_board", "propose_python",
                              "list_library", "manage_library"}
        initial_view = ui("bootstrap")["view"]
        scope = dict(board=initial_view["board"]["id"], project=initial_view["project"]["id"])
        status = ui("link_start", library=True)
        events = []

        def call(tool, **args):
            # The same desktop pump as the React client, against an isolated empty project.
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(rpc, "mcpServer/tool/call", dict(
                    server="scientificflow", threadId=thread, tool=tool, arguments=args))
                while not pending.done():
                    event = ui("link_poll", revision=status["revision"], blocked=False)
                    if event:
                        events.append(event)
                        status["revision"] = event["revision"]
                    time.sleep(0.2)
                result = pending.result()
            if result.get("isError"):
                raise RuntimeError(result["content"][0]["text"])
            return json.loads(result["content"][0]["text"])

        initial = call("read_board", session=status["session"])
        revision = initial["revision"]
        assert initial["nodes"] == []
        print("read_board: empty synthetic board")
        library = call("list_functions", revision=revision, query="scientificflow.function_library.")
        ids = {f["name"]: f["id"] for f in library["functions"]}
        print("list_functions:", sorted(ids))
        edits = [dict(action="place", definition_id=ids[name], alias=alias, x=i*320, y=90)
                 for i, (alias, name) in enumerate(zip(("$a", "$b", "$c"), ("Integer Input", "Offset", "Scale")))]
        edits += [dict(action="connect", source_node=a, source_port="result", target_node=b, target_port="value")
                  for a, b in (("$a", "$b"), ("$b", "$c"))]
        edits.append(dict(action="parameter", node_id="$b", name="amount", text="5"))
        reply = call("edit_board", revision=revision, edits=edits)
        assert len(events) == 1 and events[0]["changed"]
        view = events[0]["view"]
        assert len(view["connections"]) == 2 and all(n["results"] is None for n in view["nodes"])
        print("edit_board:", reply["applied"], "edits, 3 nodes, 2 links, no automatic execution")
        revision = reply["revision"]
        files = call("list_library", revision=revision)
        print("list_library:", [e["path"] for e in files["entries"]])
        for path in ("UserNodes/Signal", "UserNodes/Signal/Filters"):
            op = call("manage_library", revision=revision, version=files["version"], action="mkdir", path=path)
            revision = op["revision"]
            files = call("list_library", revision=revision)
            assert (Path(temp.name)/"Nodes"/path).is_dir()
            assert events[-1]["files"]["entries"] == [
                {k:v for k,v in e.items() if k in ("kind","path")} for e in files["entries"]]
        print("manage_library: nested folders on disk and in desktop response")
        proposed = call("propose_python", revision=revision, path="UserNodes/Signal/Filters/Linear.py",
                        source=Path("examples/linear_v2.py").read_text(encoding="utf-8"))
        assert "proposal" in events[-1]
        print("propose_python:", proposed["status"])
        ui("link_reject", token=events[-1]["proposal"]["token"])
        assert not list(Path(temp.name).rglob("*.py"))
        current = ui("command", action="run", payload=dict(target=None))["view"]
        deadline = time.monotonic() + 5
        while current["active"] and time.monotonic() < deadline:
            time.sleep(.05)
            current = ui("state", since=None)
        values = [n["results"]["result"] for n in current["nodes"]]
        print("Explicit desktop run:", values)
        assert list(map(int, values)) == [2, 7, 28]
        revision = call("read_board", session=status["session"])["revision"]
        path = "UserNodes/Signal/Filters/Linear.py"
        call("propose_python", revision=revision, path=path,
             source=Path("examples/linear_v2.py").read_text(encoding="utf-8"))
        # Simulated trusted native response for the fixed local sample in this disposable fixture only.
        loaded = ui("link_install", grant=dict(trusted=True), token=events[-1]["proposal"]["token"])
        assert loaded["loaded"] == ["example.linear"]
        revision = loaded["revision"]
        files = call("list_library", revision=revision)
        assert any(e.get("ids") == ["example.linear"] for e in files["entries"])
        print("Synthetic desktop grant: registered example.linear in temporary library")
        moved = call("manage_library", revision=revision, version=files["version"],
                     action="move", path=path, target="Libraries/Linear.py")
        assert (Path(temp.name)/"Nodes/Libraries/Linear.py").is_file()
        archived = call("manage_library", revision=moved["revision"], version=moved["version"],
                        action="archive", path="Libraries/Linear.py")
        assert list((Path(temp.name)/"ArchivedNodes").rglob("Linear.py"))
        assert call("list_functions", revision=archived["revision"], query="example.linear")["functions"] == []
        print("manage_library: move and archive confirmed on disk and in function catalog")
    finally:
        desktop.stdin.close()
        desktop.wait(timeout=5)
        desktop.stdout.close()
        temp.cleanup()
        process.stdin.close()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=5)
        process.stdout.close()


if __name__ == "__main__":
    main()
