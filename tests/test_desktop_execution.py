"""End-to-end control checks against the same Python pipe as the acceptance EXE."""
import json
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor


class DesktopExecutionTests(unittest.TestCase):
    def setUp(self):
        self.reader = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.reader.shutdown)
        self.engine = subprocess.Popen(
            [sys.executable, "-E", "-s", "-B", "-u", "-m", "tests.session09_desktop"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self.addCleanup(self.close_engine)
        self.serial = 0
        initial = self.call(None, "bootstrap")
        self.project = initial["view"]["project"]["id"]
        self.assertEqual([b["name"] for b in initial["view"]["project"]["boards"]],
                         ["Step", "Slow call", "Approval"])

    def close_engine(self):
        try:
            self.engine.stdin.close()
            self.assertEqual(self.engine.wait(timeout=15), 0)
        finally:
            if self.engine.poll() is None:
                self.engine.kill()
                self.engine.wait()
            self.engine.stdout.close()
            self.engine.stderr.close()

    def call(self, board, op, **args):
        self.serial += 1
        scope = {"project": self.project, "board": f"board-{board}"} if board else None
        request = dict(id=self.serial, op=op, args=args, scope=scope)
        self.engine.stdin.write(json.dumps(dict(request=request, grant=None)).encode() + b"\n")
        self.engine.stdin.flush()
        line = self.reader.submit(self.engine.stdout.readline).result(timeout=10)
        reply = json.loads(line)
        self.assertEqual(reply["id"], self.serial)
        if "error" in reply:
            raise ValueError(reply["error"])
        return reply["value"]

    def command(self, board, action, **payload):
        return self.call(board, "command", action=action, payload=payload)["view"]

    def wait_for(self, board, phase):
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            view = self.call(board, "state", since=None)
            if view["execution"]["phase"] == phase:
                if phase != "running" or view["nodes"][0]["state"]["running"]:
                    return view
            time.sleep(.01)
        self.fail(f"did not reach {phase}, last state {view['execution']}")

    def test_pause_then_stop_preserves_last_outputs_and_cross_board_lock(self):
        self.command(2, "parameter", node_id="n1", name="seconds", text="1.0")
        self.command(2, "run", target=None)
        self.wait_for(2, "running")
        self.command(2, "pause")
        paused = self.wait_for(2, "paused")
        self.assertEqual(paused["execution"]["executed"], ["n1"])
        self.assertIsNone(paused["nodes"][1]["results"])
        self.command(2, "resume")
        old = self.wait_for(2, "idle")
        self.assertEqual([n["results"]["result"] for n in old["nodes"]], ["2", "5"])
        self.command(2, "parameter", node_id="n1", name="value", text="7")
        self.command(2, "run", target=None)
        self.wait_for(2, "running")
        self.assertEqual(self.command(2, "stop")["execution"]["phase"], "stopping")
        other = self.call(1, "state", since=None)
        self.assertTrue(other["project"]["active"])
        with self.assertRaisesRegex(ValueError, "active project"):
            self.command(1, "run", target=None)
        with self.assertRaisesRegex(ValueError, "active project"):
            self.command(2, "parameter", node_id="n1", name="value", text="9")
        stopped = self.wait_for(2, "idle")
        self.assertFalse(stopped["project"]["active"])
        self.assertTrue(stopped["nodes"][0]["state"]["cancelled"])
        self.assertEqual(stopped["report"]["executed"], [])
        self.assertEqual([n["results"]["result"] for n in stopped["nodes"]], ["2", "5"])

    def test_approval_is_one_use_and_shutdown_wakes_waiter(self):
        def request():
            self.command(3, "run", target="n1")
            pending = self.wait_for(3, "awaiting_authorization")
            auth = pending["execution"]["authorization"]
            self.assertEqual(auth["inputs"], [["value", "int", "2"]])
            return auth["id"]

        denied = request()
        self.command(3, "stop")
        self.assertIsNone(self.wait_for(3, "idle")["nodes"][0]["results"])
        ticket = request()
        self.assertNotEqual(ticket, denied)
        with self.assertRaisesRegex(ValueError, "matching pending authorization"):
            self.command(3, "authorize_effect", node_id="n1", request_id=denied)
        self.command(3, "authorize_effect", node_id="n1", request_id=ticket)
        done = self.wait_for(3, "idle")
        self.assertEqual(done["report"]["executed"], ["n1"])
        self.assertIn("synthetic receipt: 2", done["nodes"][0]["results"]["result"])
        self.assertNotEqual(request(), ticket)
        with self.assertRaisesRegex(ValueError, "matching pending authorization"):
            self.command(3, "authorize_effect", node_id="n1", request_id=ticket)
        # Closing the transport must unblock the pending plan without approval.
        self.engine.stdin.close()
        self.assertEqual(self.engine.wait(timeout=5), 0)
