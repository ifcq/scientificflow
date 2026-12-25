"""Opt-in desktop sharing, graph semantics and a real MCP subprocess."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scientificflow import mcp_server as ipc
from scientificflow.desktop import DesktopSession
from scientificflow.graph_runtime import GraphBusyError
from scientificflow.project_manager import ProjectManager


def place(name, alias, x=0):
    return dict(action="place", definition_id="scientificflow.function_library."+name,
                alias=alias, x=x, y=100)


def connect(a, b):
    return dict(action="connect", source_node=a, source_port="result", target_node=b, target_port="value")


def parameter(node, value):
    return dict(action="parameter", node_id=node, name="value", text=value)


CHAIN = [place("integer_input", "$a"), place("offset", "$b", 320), place("scale", "$c", 640),
         connect("$a", "$b"), connect("$b", "$c")]
SCRIPT = '''from scientificflow.function_library import node
@node(id="test.proposed", version="1", name="加倍", category="Custom")
def double(value: int = 9) -> int:
    return value * 2
'''


class BoardTools(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": temp.name}))
        self.manager = ProjectManager()
        self.desktop = DesktopSession(self.manager)
        self.addCleanup(self.desktop.close)
        self.addCleanup(self.manager.wait_all)
        self.addCleanup(self.manager.stop_all)
        self.scope = dict(board="board-1", project=self.manager.catalog()["id"])

    def ui(self, op, grant=None, **args):
        return self.desktop.handle(dict(op=op, id=1, scope=self.scope, args=args), grant)

    def start(self):
        self.ui("link_start")
        self.link = self.desktop.link
        return self.link.revision

    def edit(self, edits, **kwargs):
        return self.link.call("edit_board", dict(revision=self.link.revision, edits=edits), **kwargs)

    def test_atomic_edit_aliases_retained_results_and_one_undo(self):
        self.start()
        reply, event = self.edit(CHAIN)
        self.assertEqual(reply["created"], {"$a": "n1", "$b": "n2", "$c": "n3"})
        self.assertTrue(all(n["results"] is None for n in event["view"]["nodes"]))
        self.ui("command", action="run", payload=dict(target=None))
        self.manager.wait_all()
        self.assertIsNone(self.link.before)
        reply, event = self.edit([parameter("n1", "7"), dict(action="move", node_id="n2", x=1, y=2)])
        old = event["view"]["nodes"][-1]
        self.assertTrue(old["state"]["dirty"])
        self.assertEqual(old["results"]["result"], "20")
        restored = self.ui("link_undo", revision=reply["revision"])["view"]
        self.assertFalse(restored["nodes"][-1]["state"]["dirty"])
        self.assertEqual(restored["nodes"][1]["x"], 320)
        with self.assertRaises(ValueError):
            self.ui("link_undo", revision=reply["revision"])

    def test_invalid_batch_never_mutates_live_constants_or_consumes_id(self):
        self.start()
        self.edit(CHAIN)
        original = self.manager.view()
        for bad in (connect("n3", "n2"), connect("n3", "n1"), place("offset", "$d"),
                    dict(action="run", target=None), dict(action="authorize_effect"),
                    dict(action="load_python", path="example.py"), dict(action="save"),
                    dict(action="remove", node_id="n2", grant=True)):
            with self.assertRaises(ValueError):
                self.edit([parameter("n1", "6"), place("offset", "$d"), bad])
            self.assertEqual(self.manager.view(), original)
        reply, _ = self.edit([place("integer_input", "$n")])
        self.assertEqual(reply["created"]["$n"], "n4")

    def test_stale_revision_after_local_change_and_undo(self):
        old = self.start()
        self.ui("command", action="place", payload=dict(definition_id=CHAIN[0]["definition_id"], x=0, y=0))
        with self.assertRaisesRegex(ValueError, "changed"):
            self.link.call("edit_board", dict(revision=old, edits=CHAIN))
        revision = self.edit([dict(action="remove", node_id="n1")])[0]["revision"]
        self.ui("link_undo", revision=revision)
        with self.assertRaises(ValueError):
            self.link.call("edit_board", dict(revision=revision, edits=[parameter("n1","9")]))

    def test_reject_when_drafting_or_paused(self):
        self.start()
        self.edit(CHAIN)
        with self.assertRaises(ValueError):
            self.edit([parameter("n1", "8")], blocked=True)
        self.ui("command", action="start_step", payload=dict(targets=["n3"]))
        with self.assertRaises(GraphBusyError):
            self.edit([parameter("n1", "8")])
        self.assertTrue(self.link.call("read_board", {})[0]["locked"])
        with self.assertRaises(GraphBusyError):
            self.link.call("propose_python", dict(revision=self.link.revision, source=SCRIPT))

    def test_read_redacts_data_strings_logs_and_file_metadata(self):
        self.start()
        self.edit([place("text_input","$s"), parameter("$s","private-test-string")])
        self.ui("command", action="run", payload=dict(target=None))
        self.manager.wait_all()
        summary, _ = self.link.call("read_board", {})
        self.assertTrue(summary["nodes"][0]["has_result"])
        for key in ("private-test-string", "results", "run_log", "result_keys", "authorization", "templates"):
            self.assertNotIn(key, json.dumps(summary))

    def test_closed_switch_and_multiple_windows(self):
        self.assertEqual(ipc.sessions(), [])
        self.start()
        second = DesktopSession(ProjectManager())
        self.addCleanup(second.close)
        second.handle(dict(id=1, op="link_start", args={}, scope=dict(
            project=second.manager.catalog()["id"], board="board-1")), None)
        with self.assertRaisesRegex(ValueError, "Multiple"):
            ipc.exchange("read_board", {})
        self.ui("project", action="new_board", payload=dict(name="Other"))
        self.assertIsNone(self.desktop.link)
        self.start()
        self.scope = dict(self.scope, board="board-2")
        self.ui("state", since=None)
        self.assertIsNone(self.desktop.link)
        second.close()
        with self.assertRaisesRegex(ValueError, "Enable Codex"):
            ipc.exchange("read_board", {})

    def test_expired_commands_discarded_and_no_replay(self):
        self.start()
        path = self.link.folder / ("f"*32 + ".in")
        data = dict(name="edit_board", arguments=dict(revision=self.link.revision, edits=CHAIN))
        ipc.publish(path, dict(data, deadline=time.monotonic()-0.01))
        self.assertIsNone(self.link.poll(False))
        self.assertEqual(self.manager.view()["nodes"], [])
        ipc.publish(path, dict(data, deadline=time.monotonic()+1))
        self.assertTrue(self.link.poll(False)["changed"])
        self.assertIsNone(self.link.poll(False))
        self.assertEqual(len(self.manager.view()["nodes"]), 3)

    def test_queued_run_cannot_execute_an_unseen_external_edit(self):
        revision = self.start()
        ipc.publish(self.link.folder / ("a"*32 + ".in"), dict(
            name="edit_board", arguments=dict(revision=revision, edits=CHAIN),
            deadline=time.monotonic()+2))
        event = self.ui("link_poll", blocked=False, revision=revision)
        with self.assertRaisesRegex(ValueError, "Review"):
            self.ui("command", action="run", payload=dict(target=None))
        self.assertTrue(all(n["results"] is None for n in self.manager.view()["nodes"]))
        synced = self.ui("link_poll", blocked=False, revision=revision)
        self.assertEqual(synced["view"], event["view"])
        self.desktop.handle(dict(id=3, op="command", scope=self.scope, seen=event["revision"],
                                 args=dict(action="run", payload=dict(target=None))), None)
        self.manager.wait_all()
        self.assertEqual(self.manager.view()["nodes"][-1]["results"], {"result":"20"})

    def test_proposal_is_inert_reject_and_replay(self):
        revision = self.start()
        marker = self.root / "unwanted"
        source = f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
        _, event = self.link.call("propose_python", dict(revision=revision, source=source))
        token = event["proposal"]["token"]
        with self.assertRaises(ValueError):
            self.ui("link_load",token=token)
        with self.assertRaises(ValueError):
            self.edit(CHAIN)
        self.ui("link_reject", token=token)
        with self.assertRaises(ValueError):
            self.ui("link_load",dict(path=str(self.root / "new.py"), overwrite=False),token=token)
        self.assertFalse(marker.exists())

    def test_proposal_save_exact_bytes_no_overwrite_and_run_after_approval(self):
        revision = self.start()
        _, event = self.link.call("propose_python", dict(revision=revision, source=SCRIPT))
        token = event["proposal"]["token"]
        existing = self.root / "existing.py"
        existing.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            self.ui("link_load",dict(path=str(existing),overwrite=False),token=token)
        self.assertEqual(existing.read_bytes(), b"keep")
        target = self.root / "approved.py"
        loaded = self.ui("link_load",dict(path=str(target),overwrite=False),token=token)
        self.assertEqual(loaded["loaded"], ["test.proposed"])
        self.assertEqual(target.read_bytes(), SCRIPT.encode())
        self.assertNotEqual(self.link.revision, revision)
        _, event = self.edit([dict(place("x","$a"),definition_id="test.proposed")])
        self.assertIsNone(event["view"]["nodes"][0]["results"])
        self.ui("command", action="run", payload=dict(target=None))
        self.manager.wait_all()
        self.assertEqual(self.manager.view()["nodes"][0]["results"], {"result":"18"})

    def test_mcp_protocol_and_real_stdio_desktop_round_trip(self):
        self.start()
        proc = subprocess.Popen([sys.executable, "-I", "-B", ipc.__file__], cwd=self.root,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        with proc, ThreadPoolExecutor(1) as pool:
            def send(method, params, id=1):
                msg = dict(jsonrpc="2.0",method=method,params=params)
                if id is not None:
                    msg.update(id=id)
                proc.stdin.write(json.dumps(msg).encode()+b"\n")
                proc.stdin.flush()
                if id is not None:
                    return json.loads(pool.submit(proc.stdout.readline).result(5))

            self.assertEqual(send("initialize",dict(protocolVersion="2025-06-18"))["result"]["protocolVersion"],
                             "2025-06-18")
            send("notifications/initialized", {}, None)
            self.assertEqual(len(send("tools/list", {})["result"]["tools"]),6)
            self.assertIn("error",send("tools/call",dict(name="save")))
            with ThreadPoolExecutor(1) as client:
                future = client.submit(send, "tools/call", dict(name="edit_board",
                                       arguments=dict(revision=self.link.revision,edits=CHAIN)), "abc")
                deadline = time.monotonic()+4
                event = None
                while not event and time.monotonic()<deadline:
                    event = self.ui("link_poll", blocked=False, revision=self.link.revision)
                    time.sleep(0.01)
                self.assertTrue(event["changed"])
                reply = future.result(timeout=5)
                self.assertEqual(reply["id"],"abc")
                self.assertFalse(reply["result"]["isError"])

    def test_malformed_stdio_and_notifications(self):
        output = io.BytesIO()
        ipc.serve(io.BytesIO(b'bad\n{}\n{"jsonrpc":"2.0","method":"ping","id":0}\n'), output)
        rows = list(map(json.loads, output.getvalue().splitlines()))
        self.assertEqual([r["error"]["code"] for r in rows[:2]],[-32700,-32600])
        self.assertEqual(rows[-1]["result"], {})
