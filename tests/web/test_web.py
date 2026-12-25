"""FastAPI ASGI integration tests (no extra HTTP client dependency).

Requests pass through the actual FastAPI routing, middleware, JSON decoder,
static resource server and Graph Editor. Browser acceptance is separate.
"""
import asyncio
import io
import json
from pathlib import Path
import re
import time
import unittest
import zipfile
from importlib.util import find_spec

from scientificflow.function_library import FunctionLibrary
from scientificflow.graph_editor import BoardEditor
from scientificflow.object_system import ExecutionReceipt, Group, TypeRegistry
from scientificflow.result_objects import dumps_object, loads_object
from scientificflow.web import DIST, create_app, MAX_COMMAND_BYTES

PORT = 8765
HOST = f"127.0.0.1:{PORT}"
ORIGIN = f"http://{HOST}"


async def request(app, method, path, headers=None, body=b""):
    messages = []
    first = True
    path, _, query = path.partition("?")
    scope = {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1", "method": method, "scheme": "http",
        "path": path, "raw_path": path.encode("ascii"), "query_string": query.encode("ascii"),
        "root_path": "", "server": ("127.0.0.1", PORT), "client": ("127.0.0.1", 12345),
        "headers": [(k.lower().encode("ascii"), v.encode("utf-8"))
                    for k, v in {"Host": HOST, **(headers or {})}.items()],
    }

    async def receive():
        nonlocal first
        if first:
            first = False
            return {"type": "http.request", "body": body, "more_body": False}
        # Remain connected while the application streams its response.
        await asyncio.Event().wait()

    async def send(message):
        messages.append(message)

    await asyncio.wait_for(app(scope, receive, send), 5)
    start = next(message for message in messages if message["type"] == "http.response.start")
    response = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return start["status"], dict(start["headers"]), response


class WebTests(unittest.TestCase):
    def setUp(self):
        self.lib = FunctionLibrary()
        self.calls = []

        @self.lib.node(id="source")
        def source(value: int = 2) -> int:
            self.calls.append("source")
            return value

        @self.lib.node(id="offset")
        def offset(value: int, amount: int = 3) -> int:
            self.calls.append("offset")
            return value + amount

        @self.lib.node(id="scale")
        def scale(value: int, factor: int = 4) -> int:
            self.calls.append("scale")
            return value * factor

        @self.lib.node(id="text")
        def text(value: str = "hello") -> str:
            self.calls.append("text")
            return value

        self.editor = BoardEditor(self.lib)
        self.app = create_app(self.editor, port=PORT)
        status, _, content = self.req("GET", "/")
        self.assertEqual(status, 200, "Build frontend with npm run build before web tests")
        self.html = content.decode()
        match = re.search(r'<meta name="sf-token" content="([^"]+)"', self.html)
        self.assertIsNotNone(match)
        self.token = match.group(1)
        self.api_headers = {"X-ScientificFlow-Token": self.token}

    def tearDown(self):
        self.editor.stop()
        self.editor.wait(5)

    def wait_phase(self, phase):
        deadline = time.monotonic()+4
        while time.monotonic() < deadline:
            status, _, body = self.req("GET", "/api/state", self.api_headers)
            self.assertEqual(status,200)
            view=json.loads(body)
            if view["execution"]["phase"]==phase:
                return view
            time.sleep(.01)
        self.fail(f"did not reach {phase}")

    def test_actual_step_lock_resume_and_selected_commands(self):
        a=self.command("place",{"definition_id":"source","x":0,"y":0})["created"]
        b=self.command("place",{"definition_id":"offset","x":300,"y":0})["created"]
        c=self.command("place",{"definition_id":"scale","x":600,"y":0})["created"]
        self.command("connect",{"source_node":a,"source_port":"result","target_node":b,"target_port":"value"})
        self.command("connect",{"source_node":b,"source_port":"result","target_node":c,"target_port":"value"})
        self.command("start_step",{"targets":[c]})
        v=self.wait_phase("paused")
        self.assertEqual(v["execution"]["executed"],[a]); self.assertEqual(v["execution"]["next_node"],b)
        self.assertFalse(v["nodes"][0]["parameters"][0]["editable"])
        self.command("parameter",{"node_id":a,"name":"value","text":"99"},expected=409)
        self.command("disconnect",{"target_node":b,"target_port":"value"},expected=409)
        self.command("move",{"node_id":a,"x":45,"y":0},expected=409)
        self.command("start_step",{"targets":[a]},expected=409)
        self.assertEqual(self.req("GET", f"/api/result/{a}/result/download", self.api_headers)[0], 409)
        self.command("continue_step",{"pause_id":v["execution"]["pause_id"]})
        v=self.wait_phase("paused"); self.assertEqual(v["execution"]["executed"],[a,b])
        self.command("resume",{}); self.editor.wait(5)
        v=self.wait_phase("idle"); self.assertEqual(v["report"]["executed"],[a,b,c])
        self.assertEqual(v["nodes"][2]["results"]["result"],"20")
        self.assertTrue(v["nodes"][0]["parameters"][0]["editable"])
        self.command("run_selected",{"targets":[b,c]}); self.editor.wait(5)
        self.assertEqual(self.wait_phase("idle")["report"]["executed"],[b,c])
        self.command("run_selected",{"targets":[b,b]},expected=400)

    def test_step_replay_cannot_start_or_advance_another_plan(self):
        a = self.place("source", 0)
        b = self.place("offset", 200)
        c = self.place("scale", 400)
        self.place("text", 600)
        self.connect(a, b, "value")
        self.connect(b, c, "value")
        self.command("start_step", {"targets":[c]})
        first = self.wait_phase("paused")["execution"]
        key = first["poll_key"]
        status, _, body = self.req("GET", "/api/state?since="+key, self.api_headers)
        self.assertEqual((status, body), (204, b""))
        for action, payload in (("move_nodes", {"nodes":[a,b], "dx":1,"dy":1}),
                                ("remove_nodes", {"nodes":[a,b]})):
            self.command(action, payload, 409)
        old = {"pause_id": first["pause_id"]}
        self.command("continue_step", old)
        second = self.wait_phase("paused")["execution"]
        self.assertNotEqual(first["pause_id"], second["pause_id"])
        self.assertEqual(self.req("GET", "/api/state?since="+key, self.api_headers)[0], 200)
        self.command("continue_step", old, 400)
        self.command("continue_step", {"pause_id":second["pause_id"]})
        self.editor.wait(5)
        self.command("continue_step", {"pause_id":second["pause_id"]}, 400)
        self.command("step", {"targets":[]}, 400)
        self.assertEqual(self.calls, ["source","offset","scale"])
        self.command("start_step", {"targets":[c]})
        self.editor.wait(5)
        self.assertEqual(self.calls, ["source","offset","scale","scale"])
        self.command("start_step", {"targets":[]})
        self.editor.wait(5)
        self.assertEqual(self.calls[-1], "text")

    def test_old_preview_cannot_export_or_copy_new_value(self):
        a = self.place("source", 0)
        self.command("run", {"target":a})
        self.editor.wait(5)
        path = f"/api/result/{a}/result"
        key = json.loads(self.req("GET", path+"/preview", self.api_headers)[2])["result_key"]
        self.assertEqual(key, self.state()["nodes"][0]["result_keys"]["result"])
        self.command("parameter", {"node_id":a,"name":"value","text":"7"})
        self.command("run", {"target":a})
        self.editor.wait(5)
        payload = {"node_id":a,"port":"result","result_key":key,"x":0,"y":1}
        self.command("copy_result", payload, 400)
        self.assertEqual(self.req("GET", path+"/download?result_key="+key, self.api_headers)[0], 400)
        latest = self.state()["nodes"][0]["result_keys"]["result"]
        self.assertNotEqual(latest, key)
        data = self.req("GET", path+"/download?result_key="+latest, self.api_headers)[2]
        self.assertEqual(loads_object(data)[1], 7)
        self.command("copy_result", {**payload,"result_key":latest})
        self.assertEqual(self.state()["nodes"][-1]["results"], {"result":"7"})
        self.assertEqual(self.calls, ["source","source"])

    def test_actual_effect_approval_token_and_cancel(self):
        @self.lib.node(id="effect",effect="Synthetic memory-only operation")
        def effect(value:int=3)->ExecutionReceipt:
            self.calls.append("effect")
            return ExecutionReceipt(f"value {value}")
        a=self.command("place",{"definition_id":"effect","x":0,"y":0})["created"]
        self.command("run",{"target":a})
        v=self.wait_phase("awaiting_authorization")
        req=v["execution"]["authorization"]
        self.assertEqual(req["inputs"],[["value","int","3"]]); self.assertEqual(self.calls,[])
        self.command("authorize_effect",{"request_id":"incorrect","node_id":a},expected=400)
        self.command("stop",{}); self.editor.wait(5)
        self.assertEqual(self.calls,[])
        self.command("run",{"target":a}); req2=self.wait_phase("awaiting_authorization")["execution"]["authorization"]
        self.command("authorize_effect",{"request_id":req["id"],"node_id":a},expected=400)
        self.command("authorize_effect",{"request_id":req2["id"],"node_id":a}); self.editor.wait(5)
        self.assertEqual(self.calls,["effect"])
        self.assertEqual(self.wait_phase("idle")["nodes"][0]["results"]["result"],"Receipt · value 3")
        self.command("authorize_effect",{"request_id":req2["id"],"node_id":a},expected=400)

    def req(self, method, path, headers=None, body=b""):
        return asyncio.run(request(self.app, method, path, headers, body))

    def command(self, action, payload, expected=200):
        status, _, content = self.req("POST", f"/api/command/{action}", {
            **self.api_headers, "Origin": ORIGIN, "Content-Type": "application/json",
        }, json.dumps(payload).encode())
        self.assertEqual(status, expected, content)
        return json.loads(content)

    def state(self):
        status, _, content = self.req("GET", "/api/state", self.api_headers)
        self.assertEqual(status, 200, content)
        return json.loads(content)

    def place(self, definition, x):
        return self.command("place", {"definition_id": definition, "x": x, "y": 80})["created"]

    def connect(self, source, target, port, expected=200):
        return self.command("connect", {"source_node": source, "source_port": "result",
                                         "target_node": target, "target_port": port}, expected)

    def test_project_scoped_copy_save_open_and_stale_epoch(self):
        a = self.place("source", 50)
        b = self.place("offset", 300)
        self.connect(a, b, "value")
        self.command("run", {"target": b})
        self.editor.wait(5)
        self.assertEqual(self.calls, ["source", "offset"])

        self.command("parameter", {"node_id": a, "name": "value", "text": "7"})
        old = self.state()
        epoch = old["project"]["id"]
        headers = {**self.api_headers, "Origin": ORIGIN, "Content-Type": "application/json"}
        binary = {**headers, "Content-Type": "application/octet-stream"}

        def project(action, payload, board="board-1"):
            status, _, raw = self.req("POST", f"/api/project/command/{action}?board={board}&project={epoch}",
                                      headers, json.dumps(payload).encode())
            self.assertEqual(status, 200, raw)
            return json.loads(raw)

        self.assertEqual(project("copy_nodes", {"nodes": [a,b]})["view"]["project"]["clipboard_count"], 2)
        other = project("new_board", {"name": "Second"})["view"]
        self.assertEqual(other["nodes"], [])
        self.assertEqual(other["board"]["id"], "board-2")
        paste = project("paste_nodes", {"x": 10, "y": 20}, "board-2")
        ca, cb = paste["created_nodes"]
        self.assertEqual(paste["view"]["connections"][0]["source_node"], ca)
        self.assertEqual(paste["view"]["connections"][0]["target_node"], cb)
        self.assertEqual(self.state()["nodes"], old["nodes"])
        self.assertEqual(self.req("GET", f"/api/result/{cb}/result/preview?board=board-2&project={epoch}", self.api_headers)[0], 200)
        status, out_headers, data = self.req("GET", f"/api/project/download?project={epoch}", self.api_headers)
        self.assertEqual(status, 200)
        self.assertIn(b".sfproject", out_headers[b"content-disposition"])
        self.assertEqual(self.req("GET", f"/api/project/download?project={epoch}")[0], 403)
        self.assertEqual(self.req("POST", f"/api/project/open?project={epoch}", binary, b"bad")[0], 400)
        self.assertEqual(self.state()["project"]["id"], epoch)
        status, _, raw = self.req("POST", f"/api/project/open?project={epoch}", binary, data)
        self.assertEqual(status, 200, raw)
        reopened = json.loads(raw)["view"]
        new_epoch = reopened["project"]["id"]
        self.assertNotEqual(new_epoch, epoch)
        self.assertEqual(reopened["nodes"], old["nodes"])
        status, _, raw = self.req("GET", f"/api/state?board=board-2&project={new_epoch}", self.api_headers)
        self.assertEqual(status, 200)
        saved = json.loads(raw)
        self.assertEqual(saved["nodes"][-1]["results"], {"result": "5"})
        self.assertTrue(saved["nodes"][-1]["state"]["dirty"])
        self.assertEqual(saved["project"]["clipboard_count"], 0)
        self.assertEqual(self.req("POST", f"/api/command/move?board=board-2&project={epoch}", headers,
                                  json.dumps({"node_id": ca,"x":0,"y":0}).encode())[0], 400)
        self.assertEqual(self.calls, ["source", "offset"])

    def test_group_factory_and_parameter_inner_scope_commands(self):
        a=self.place("source",0)
        group=self.command("place_group",{"operation":"create","element":"int","count":2,"x":100,"y":0})["created"]
        self.command("connect",{"source_node":a,"source_port":"result","target_node":group,"target_port":"item_2"})
        self.command("connect",{"source_node":a,"source_port":"result","target_node":group,"target_port":"item_1"})
        length=self.command("place_group",{"operation":"length","element":"int","count":0,"x":200,"y":0})["created"]
        self.command("connect",{"source_node":group,"source_port":"result","target_node":length,"target_port":"group"})
        self.assertEqual(self.calls,[])
        self.command("run",{"target":length})
        self.editor.wait(5)
        self.assertEqual(self.state()["nodes"][-1]["results"],{"result":"2"})
        self.assertEqual(self.calls,["source"])
        status,_,raw=self.req("GET",f"/api/result/{group}/result/preview",self.api_headers)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(raw)["count"],2)
        self.command("set_expanded",{"node_id":a,"expanded":True})
        node=self.state()["nodes"][0]
        self.assertTrue(node["expanded"])
        self.assertEqual(node["subgraph"]["controls"],{"value":"const:value"})
        self.assertFalse(node["state"]["dirty"])
        self.command("set_expanded",{"node_id":a,"expanded":False})
        self.assertEqual(self.calls,["source"])
        self.command("place_group",{"operation":"unpack","element":"int","count":0,"x":0,"y":0},400)
        self.command("set_expanded",{"node_id":group,"expanded":True},400)

    def test_bootstrap_and_built_assets_are_local_and_bounded(self):
        status, headers, content = self.req("GET", "/", {})
        self.assertEqual(status, 200)
        self.assertIn(b"frame-ancestors 'none'", headers[b"content-security-policy"])
        self.assertEqual(headers[b"cache-control"], b"no-store")
        assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', self.html)
        self.assertGreaterEqual(len(assets), 2)
        for path in assets:
            status, _, bundle = self.req("GET", path)
            self.assertEqual(status, 200)
            self.assertGreater(len(bundle), 100)
        status, _, content = self.req("GET", "/api/bootstrap", self.api_headers)
        self.assertEqual(status, 200)
        data = json.loads(content)
        self.assertEqual({d["id"] for d in data["library"]}, {"source", "offset", "scale", "text"})
        self.assertEqual(data["view"]["nodes"], [])
        self.assertEqual(self.calls, [])

    def test_actual_three_node_commands_old_results_and_validation(self):
        a, b, c = self.place("source", 50), self.place("offset", 300), self.place("scale", 550)
        self.connect(a, b, "value")
        self.connect(b, c, "value")
        self.assertEqual(self.calls, [])
        self.assertIsNone(self.state()["nodes"][-1]["results"])
        self.command("run", {"target": c})
        self.editor.wait(5)
        self.assertEqual(self.calls, ["source", "offset", "scale"])
        self.assertEqual(self.state()["nodes"][-1]["results"], {"result": "20"})
        self.command("parameter", {"node_id": a, "name": "value", "text": "7"})
        self.assertEqual(self.calls, ["source", "offset", "scale"])
        old = self.state()["nodes"][-1]
        self.assertTrue(old["state"]["dirty"])
        self.assertEqual(old["results"], {"result": "20"})
        self.command("run", {"target": c})
        self.editor.wait(5)
        self.assertEqual(self.state()["nodes"][-1]["results"], {"result": "40"})
        text = self.place("text", 50)
        before = self.state()["connections"]
        self.assertIn("incompatible", self.connect(text, b, "amount", 400)["detail"])
        self.assertIn("cycle", self.connect(c, a, "value", 400)["detail"])
        self.assertEqual(self.state()["connections"], before)
        self.command("move", {"node_id": c, "x": 650, "y": 200})
        self.assertEqual(self.calls, ["source", "offset", "scale"] * 2)
        self.assertFalse(self.state()["nodes"][2]["state"]["dirty"])

    def test_host_origin_session_token_and_command_limits(self):
        for headers in ({}, {"X-ScientificFlow-Token": "bad"},
                        {**self.api_headers, "Host": "unexpected.local"},
                        {**self.api_headers, "Origin": "https://foreign.example"}):
            with self.subTest(headers=headers):
                status, _, _ = self.req("GET", "/api/state", headers)
                self.assertEqual(status, 403)
        status, _, _ = self.req("POST", "/api/command/stop", {
            **self.api_headers, "Content-Type": "application/json",
        }, b"{}")
        self.assertEqual(status, 403)
        base = {**self.api_headers, "Origin": ORIGIN}
        status, _, _ = self.req("POST", "/api/command/stop", base, b"{}")
        self.assertEqual(status, 415)
        base["Content-Type"] = "application/json"
        for body in (b"NaN", b'{"target":null,"target":"bad"}', b"[]", b"not json"):
            status, _, _ = self.req("POST", "/api/command/run", base, body)
            self.assertEqual(status, 400)
        status, _, _ = self.req("POST", "/api/command/stop", base, b"x" * (MAX_COMMAND_BYTES + 1))
        self.assertEqual(status, 413)
        self.command("eval", {"code": "1+2"}, expected=400)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.state()["nodes"], [])

    def test_result_inspect_copy_download_import_and_downstream(self):
        node = self.place("source", 50)
        endpoint = f"/api/result/{node}/result"
        status, _, _ = self.req("GET", endpoint + "/preview", self.api_headers)
        self.assertEqual(status, 400)
        self.command("copy_result", {"node_id": node, "port": "result", "x": 80, "y": 80}, 400)
        self.assertEqual(self.calls, [])
        self.command("run", {"target": node})
        self.editor.wait(5)
        self.command("parameter", {"node_id": node, "name": "value", "text": "7"})
        status, _, raw = self.req("GET", endpoint + "/preview", self.api_headers)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["text"], "2")
        self.assertTrue(json.loads(raw)["old"])
        copied = self.command("copy_result", {"node_id": node, "port": "result", "x": 80, "y": 80})["created"]
        status, headers, data = self.req("GET", endpoint + "/download", self.api_headers)
        self.assertEqual(status, 200)
        self.assertIn(b"attachment", headers[b"content-disposition"])
        self.assertEqual(loads_object(data)[1], 2)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(set(json.loads(archive.read("object.json"))), {"format", "version", "type", "data"})
        self.command("remove", {"node_id": node})
        status, _, raw = self.req("POST", "/api/object/import?x=100&y=160", {
            **self.api_headers, "Origin": ORIGIN, "Content-Type": "application/octet-stream",
        }, data)
        self.assertEqual(status, 200, raw)
        imported = json.loads(raw)["created"]
        self.assertEqual(self.calls, ["source"])
        self.assertEqual([(n["id"], n["results"], n["source"]) for n in self.state()["nodes"]],
                         [(copied, {"result": "2"}, True), (imported, {"result": "2"}, True)])
        target = self.place("offset", 500)
        self.connect(imported, target, "value")
        self.assertEqual(self.calls, ["source"])
        self.command("run", {"target": target})
        self.editor.wait(5)
        self.assertEqual(self.calls, ["source", "offset"])
        self.assertEqual(self.state()["nodes"][-1]["results"], {"result": "5"})
        self.assertEqual(self.state()["report"]["skipped"], [imported])

    def test_object_import_guards_and_nested_preview(self):
        data = dumps_object(TypeRegistry().resolve(Group[list[int]]),
                            Group("list[int]", ([1, 2], [3])))
        url = "/api/object/import?x=0&y=0"
        headers = {**self.api_headers, "Origin": ORIGIN, "Content-Type": "application/octet-stream"}
        for forbidden in ({}, self.api_headers, {**headers, "Origin": "https://foreign.example"}):
            self.assertEqual(self.req("POST", url, forbidden, data)[0], 403)
        self.assertEqual(self.req("POST", url, {**headers, "Content-Type": "application/json"}, data)[0], 415)
        self.assertEqual(self.req("POST", url, {**headers, "Content-Length": str(64*1024*1024+1)}, b"")[0], 400)
        self.assertEqual(self.req("POST", url, headers, b"bad")[0], 400)
        self.assertEqual(self.state()["nodes"], [])
        status, _, raw = self.req("POST", url, headers, data)
        self.assertEqual(status, 200, raw)
        node = json.loads(raw)["created"]
        preview = f"/api/result/{node}/result/preview"
        self.assertEqual(self.req("GET", preview, {})[0], 403)
        status, _, raw = self.req("GET", preview + "?path=1.0", self.api_headers)
        self.assertEqual(status, 200, raw)
        self.assertEqual(json.loads(raw)["text"], "3")
        self.assertEqual(self.req("GET", preview + "?path=1.9", self.api_headers)[0], 400)
        self.assertEqual(self.req("GET", preview + "?path=-1", self.api_headers)[0], 400)
        self.assertEqual(self.req("GET", preview + "?offset=-1", self.api_headers)[0], 400)
        self.assertEqual(self.calls, [])

    @unittest.skipUnless(find_spec("numpy"), "optional scientific NumPy environment")
    def test_actual_numpy_object_upload_preview_and_download(self):
        import numpy as np
        types = TypeRegistry()
        spec = types.register_numpy()
        value = np.arange(200_000, dtype=np.float32).reshape(400, 500)
        data = dumps_object(spec, value)
        status, _, raw = self.req("POST", "/api/object/import?x=0&y=0", {
            **self.api_headers, "Origin": ORIGIN, "Content-Type": "application/octet-stream",
        }, data)
        self.assertEqual(status, 200, raw)
        self.assertLess(len(raw), 2000)
        node = json.loads(raw)["created"]
        endpoint = f"/api/result/{node}/result"
        status, _, raw = self.req("GET", endpoint + "/preview", self.api_headers)
        self.assertEqual(status, 200, raw)
        self.assertLess(len(raw), 2000)
        view = json.loads(raw)
        self.assertEqual(view["shape"], [400, 500])
        self.assertEqual(view["rows"][1][0], "500.0")
        self.assertTrue(view["truncated"])
        status, _, raw = self.req("GET", endpoint + "/download", self.api_headers)
        self.assertEqual(status, 200)
        self.assertEqual(spec.fingerprint(loads_object(raw)[1]), spec.fingerprint(value))
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
