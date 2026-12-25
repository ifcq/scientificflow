"""Real trusted Python file registration, process boundaries and cache safety."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from scientificflow.graph_runtime import GraphBusyError
from scientificflow.project_manager import ProjectManager
from scientificflow.python_worker import discover


class PythonNodeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "本地.py"
        self.m = ProjectManager()
        self.b = self.m._board()
        self.addCleanup(self.m.wait_all)
        self.addCleanup(self.m.stop_all)

    def write(self, source):
        self.path.write_text("from scientificflow.function_library import node\n" + source, encoding="utf8")

    def load(self, manager=None):
        m = manager or self.m
        return m.load_python(self.path, "board-1", m.catalog()["id"])

    def test_real_desktop_pipe_grant_and_session_scope(self):
        sample = Path(__file__).resolve().parents[1] / "examples" / "python_nodes.py"
        with subprocess.Popen([sys.executable, "-E", "-s", "-B", "-u", "-m", "scientificflow.desktop"],
                              env=dict(os.environ,LOCALAPPDATA=str(self.path.parent)),
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
            try:
                scope = None
                def send(op, args, grant=None):
                    req = dict(id=1, op=op, args=args, scope=scope)
                    proc.stdin.write(json.dumps(dict(request=req, grant=grant)).encode() + b"\n")
                    proc.stdin.flush()
                    return json.loads(proc.stdout.readline())
                view = send("bootstrap", {})["value"]["view"]
                scope = dict(board="board-1", project=view["project"]["id"])
                self.assertIn("error", send("load_python", {"path": str(sample)}))
                grant = dict(path=str(sample), overwrite=False)
                self.assertIn("error", send("load_python", {"path": str(sample)}, grant))
                response = send("load_python", {}, grant)["value"]
                self.assertEqual(response["loaded"], ["example.linear", "example.range"])
                self.assertEqual(response["view"]["nodes"], [])
                payload = dict(definition_id="example.linear", x=50, y=0)
                node = send("command", dict(action="place", payload=payload))["value"]["created"]
                send("command", dict(action="run", payload=dict(target=node)))
                for _ in range(300):
                    view = send("state", dict(since=None))["value"]
                    if not view["active"]:
                        break
                    time.sleep(.05)
                self.assertEqual(view["nodes"][0]["results"], {"result": "7.0"})
                self.assertEqual(view["report"]["executed"], [node])
                self.assertIn("×", view["run_log"][0]["detail"])
                self.assertEqual(view["run_log"][-1]["status"], "completed")
                self.assertGreater(view["run_log"][-1]["ms"], 0)
                proc.stdin.close()
                self.assertEqual(proc.wait(timeout=10), 0)
            finally:
                if proc.poll() is None:
                    proc.kill()

    def test_isolation_crash_keeps_results_and_retry(self):
        self.write("""
import os
count = 0
@node(id='demo.entry')
def count_once(value: int = 2) -> int:
    global count
    count += 1
    if value == 0:
        os._exit(23)
    print('ok')
    return count * value
""")
        self.load()
        with self.assertRaises(KeyError):
            ProjectManager().functions.get("demo.entry")
        node = self.b.place("demo.entry", 20, 30)
        g = self.b.graph
        for _ in range(2):
            self.assertEqual(g.run_node(node).executed, (node,))
            self.assertEqual(g.last_result(node)["result"], 2)
        g.set_parameter(node, "value", 0)
        self.b.run(None)
        self.b.wait(15)
        self.assertFalse(self.b.active)
        self.assertIn("23", g.state(node).error)
        self.assertEqual(g.last_result(node)["result"], 2)
        self.assertEqual(g.run_log()[-1]["status"], "failed")
        g.set_parameter(node, "value", 3)
        self.assertEqual(g.run_all().executed, (node,))
        self.assertEqual(g.last_result(node)["result"], 3)
        self.assertEqual([e["status"] for e in g.run_log()], ["output", "completed"])

    def test_source_or_environment_change_marks_old_result_stale(self):
        self.write("@node(id='demo.input')\ndef f(n:int=3)->int:\n    return n+1\n")
        self.load()
        n = self.b.place("demo.input", 0, 0)
        z = self.b.place("scientificflow.function_library.offset", 300, 0)
        self.b.connect(n, "result", z, "value")
        self.b.graph.run_all()
        data = self.m.export_project()
        self.assertNotIn(b"return n+1", data)
        other = ProjectManager()
        other.open_project(data)
        self.assertTrue(other.view()["nodes"][0]["unavailable"])
        self.assertEqual(other._board().graph.last_result(n), {"result": 4})
        self.assertEqual(self.load(other)["resolved"], 1)
        self.assertEqual(other._board().graph.run_all().executed, ())
        self.write("@node(id='demo.input')\ndef f(n:int=3)->int:\n    return n+2\n")
        self.b.graph.run_node(n)
        self.assertEqual(self.b.graph.last_result(n), {"result": 4})  # session snapshot
        new = ProjectManager()
        self.load(new)
        new.open_project(data)
        g = new._board().graph
        self.assertTrue(g.state(n).dirty)
        self.assertTrue(g.state(z).dirty)
        self.assertEqual(g.run_all().executed, (n,z))
        self.assertEqual(g.last_result(z), {"result": 8})
        defs, _, _ = discover(self.path)
        from dataclasses import replace
        changed = replace(defs[0], runtime_key=b"simulated-other-environment")
        changed_manager = ProjectManager(ProjectManager().functions.extended([changed]))
        changed_manager.open_project(new.export_project())
        self.assertTrue(changed_manager._board().graph.state(z).dirty)

    def test_registration_is_atomic_and_blocked_during_execution(self):
        self.write("@node(id='demo.x')\ndef f(n:int=1)->int: return n\n@node()\ndef bad(x): return x\n")
        with self.assertRaisesRegex(RuntimeError, "annotation"):
            self.load()
        with self.assertRaises(KeyError):
            self.m.functions.get("demo.x")
        x = self.b.place("scientificflow.function_library.integer_input", 0, 0)
        y = self.b.place("scientificflow.function_library.offset", 300, 0)
        self.b.connect(x, "result", y, "value")
        self.b.step([y])
        with patch("scientificflow.python_worker.discover") as runner:
            with self.assertRaises(GraphBusyError):
                self.load()
            runner.assert_not_called()

    def test_stop_during_child_wait_discards_late_result(self):
        self.write("""
import time
@node(id="slow")
def slow(n:int=3)->int:
    if n == 7:
        time.sleep(.75)
    return n
""")
        self.load()
        n = self.b.place("slow", 0, 0)
        self.assertEqual(self.b.graph.run_all().executed, (n,))
        self.b.graph.set_parameter(n, "n", 7)
        self.b.run(n)
        for _ in range(300):
            if self.b.graph.state(n).running:
                break
            time.sleep(.01)
        self.assertTrue(self.b.stop())
        self.assertTrue(self.b.active)
        self.b.wait(15)
        self.assertEqual(self.b.view()["report"]["outcome"], "cancelled")
        self.assertEqual(self.b.graph.last_result(n), {"result": 3})
        self.assertEqual(self.b.graph.run_log()[-1]["status"], "cancelled")

    def test_changed_environment_aborts_before_analysis(self):
        from dataclasses import replace
        self.write("@node(id='demo.env')\ndef f()->int:\n    raise ValueError('unexpected invocation')\n")
        definitions, _, _ = discover(self.path)
        call = replace(definitions[0].function, environment="changed")
        with self.assertRaisesRegex(RuntimeError, "environment changed"):
            call()

    def test_effect_needs_approval_and_bad_output_is_atomic(self):
        self.write("""
@node(id="demo.effect", outputs=("a","b"), effect="Synthetic only")
def pair(n:int=4)->tuple[int,int]:
    print("hello")
    return n, n+1 if n>0 else 'invalid'
""")
        self.load()
        n = self.b.place("demo.effect", 0, 0)
        for value in [4, 0]:
            self.b.graph.set_parameter(n, "n", value)
            self.b.run(n)
            for _ in range(200):
                auth = self.b.graph.execution_progress().authorization
                if auth:
                    break
                time.sleep(.01)
            self.assertIsNotNone(auth)
            self.assertFalse(self.b.graph.run_log())
            self.b.authorize_effect(auth.id, n)
            self.b.wait(15)
            self.assertEqual(self.b.graph.last_result(n), {"a":4, "b":5})
        self.assertEqual(self.b.view()["report"]["outcome"], "failed")
        self.assertIn("output b", self.b.graph.state(n).error)
