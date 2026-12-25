"""Session 09 desktop bridge, file grants and graph editing."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from scientificflow.desktop import dispatch
from scientificflow.graph_runtime import GraphBusyError, GraphValidationError
from scientificflow.project_manager import ProjectManager


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.manager = ProjectManager()
        self.board = self.manager._board()
        self.scope = {"project": self.manager.catalog()["id"], "board": self.board.id}
        self.a, self.b, self.c = [
            self.board.place("scientificflow.function_library." + name, i*250, 0)
            for i, name in enumerate(("integer_input", "offset", "scale"))
        ]
        self.board.connect(self.a, "result", self.b, "value")
        self.board.connect(self.b, "result", self.c, "value")
        self.links = self.board.view()["connections"]
        self.addCleanup(self.manager.wait_all)
        self.addCleanup(self.manager.stop_all)

    def call(self, op, args, grant=None):
        return dispatch(self.manager, {"id": 1, "op": op, "args": args, "scope": self.scope}, grant)

    def edit(self, action, **payload):
        return self.call("project", {"action": action, "payload": payload})

    def test_cut_and_repeat_paste_across_boards(self):
        self.board.graph.run_all()
        self.edit("cut_nodes", nodes=[self.a, self.b])
        self.assertEqual(self.board.graph.node_ids, (self.c,))
        self.assertEqual(self.board.graph.connections, ())
        self.assertTrue(self.board.graph.state(self.c).dirty)
        self.assertEqual(self.board.graph.last_result(self.c), {"result": 20})
        first, second = self.edit("paste_nodes", x=10, y=30)["created_nodes"]
        self.assertNotIn(first, (self.a, self.b))
        self.assertEqual(self.board.graph.last_result(second), {"result": 5})
        self.board.set_parameter(first, "value", "17")
        self.edit("new_board", name="第二块画板")
        self.scope["board"] = "board-2"
        result = self.edit("paste_nodes", x=40, y=-10)
        x, y = result["created_nodes"]
        self.assertEqual([(n["x"], n["y"]) for n in result["view"]["nodes"]], [(40,-10),(290,-10)])
        self.assertEqual(result["view"]["connections"], [dict(self.links[0], source_node=x, target_node=y)])
        other = self.manager._board("board-2")
        self.assertEqual(other.graph.parameter_value(x, "value"), 2)
        self.assertEqual(other.graph.last_result(y), {"result": 5})
        self.assertEqual(other.graph.run_all().executed, ())

    def test_invalid_cut_preserves_selection_and_previous_clipboard(self):
        self.edit("copy_nodes", nodes=[self.c])
        before = self.manager.view()
        for nodes in ([], [self.a, self.a], [self.b, "n999"]):
            with self.assertRaises(GraphValidationError):
                self.edit("cut_nodes", nodes=nodes)
            self.assertEqual(self.manager.view(), before)
        self.assertEqual(len(self.edit("paste_nodes", x=0, y=20)["created_nodes"]), 1)

    def test_disconnect_is_atomic_and_retains_results(self):
        self.board.graph.run_all()
        one, two = self.links
        for links in ([], [one, one], [one, {}], [one, dict(two, source_node=self.a)]):
            with self.assertRaises(GraphValidationError):
                self.board.disconnect_many(links)
            self.assertEqual(self.board.view()["connections"], self.links)
        self.call("command", {"action": "disconnect_many", "payload": {"links": self.links}})
        self.assertEqual(self.board.graph.connections, ())
        self.assertEqual(self.board.graph.last_result(self.c), {"result": 20})
        self.assertTrue(self.board.graph.state(self.b).dirty)

    def test_step_blocks_cut_and_disconnect(self):
        self.board.step([self.c])
        with self.assertRaises(GraphBusyError):
            self.edit("cut_nodes", nodes=[self.a])
        with self.assertRaises(GraphBusyError):
            self.manager.board_command("disconnect_many", {"links": self.links})
        self.assertEqual(self.board.view()["connections"], self.links)
        self.assertEqual(self.manager.catalog()["clipboard_count"], 0)

    def test_paused_project_allows_inspection_but_no_export_dialog_write(self):
        self.board.graph.run_all()
        key = self.board.view()["nodes"][0]["result_keys"]["result"]
        self.edit("new_board", name="Other")
        other = self.manager._board("board-2")
        x = other.place("scientificflow.function_library.integer_input", 0, 0)
        y = other.place("scientificflow.function_library.scale", 300, 0)
        other.connect(x, "result", y, "value")
        other.step([y])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "result.sfobj"
            args = {"node": self.a, "port": "result", "key": key}
            grant = {"path": str(path), "overwrite": False}
            self.assertEqual(self.call("preview", dict(node=self.a, port="result", path=[], offset=0))["text"], "2")
            with self.assertRaises(GraphBusyError):
                self.call("export", args, grant)
            self.assertFalse(path.exists())
            other.stop()
            other.wait(4)
            self.call("export", args, grant)
            self.assertTrue(path.exists())

    def test_native_file_round_trip_and_stale_scope(self):
        self.board.graph.run_all()
        with TemporaryDirectory() as folder:
            project = {"path": str(Path(folder) / "项目.sfproject"), "overwrite": False}
            obj = {"path": str(Path(folder) / "结果.sfobj"), "overwrite": False}
            self.assertEqual(self.call("save", {}, project), "项目.sfproject")
            with self.assertRaises(FileExistsError):
                self.call("save", {}, project)
            key = self.board.view()["nodes"][2]["result_keys"]["result"]
            self.call("export", {"node": self.c, "port": "result", "key": key}, obj)
            source = self.call("import", {"x": 50, "y": 100}, obj)["created"]
            self.assertEqual(self.board.graph.last_result(source), {"result": 20})
            self.assertEqual(len(self.call("open", {}, project)["view"]["nodes"]), 3)
            self.assertIsNone(self.manager.view()["report"])
            self.assertEqual(self.manager._board().graph.last_result(self.c), {"result": 20})
            with self.assertRaises(GraphValidationError):
                self.edit("cut_nodes", nodes=[self.a])

    def test_invalid_grants_and_page_paths_are_rejected(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.sfproject"
            grant = {"path": str(path), "overwrite": False}
            for op, args, token in (("save", grant, None), ("save", grant, grant),
                                    ("export", {}, grant), ("state", {"since": None}, grant),
                                    ("save", {}, dict(grant, path="relative.sfproject")),
                                    ("unknown", {}, None)):
                with self.assertRaises(ValueError):
                    self.call(op, args, token)
            self.assertFalse(path.exists())

    def test_real_pipe_survives_bad_request_and_exits_at_eof(self):
        with subprocess.Popen([sys.executable, "-E", "-s", "-B", "-u", "-m", "scientificflow.desktop"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
            try:
                def frame(i, op, args, scope=None):
                    request = dict(id=i, op=op, args=args, scope=scope)
                    return (json.dumps(dict(request=request, grant=None), ensure_ascii=False) + "\n").encode()
                process.stdin.write(frame(1, "bootstrap", {}))
                process.stdin.flush()
                view = json.loads(process.stdout.readline())["value"]["view"]
                scope = {"board": view["board"]["id"], "project": view["project"]["id"]}
                frames = frame(2, "unknown", {}, scope) + frame(3, "project", {
                    "action": "rename_board", "payload": {"name": "测试画板"}}, scope)
                stdout, stderr = process.communicate(frames, timeout=15)
                self.assertEqual(process.returncode, 0, stderr)
                error, reply = map(json.loads, stdout.splitlines())
                self.assertIn("error", error)
                self.assertEqual(reply["id"], 3)
                self.assertEqual(reply["value"]["view"]["board"]["name"], "测试画板")
            finally:
                if process.poll() is None:
                    process.kill()
