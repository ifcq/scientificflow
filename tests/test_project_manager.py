"""Real current-state project persistence and full-node clipboard."""
from dataclasses import dataclass
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import unittest
import zipfile

from scientificflow.function_library import Fixed, FunctionLibrary
from scientificflow.graph_runtime import GraphBusyError, GraphValidationError
from scientificflow.project_manager import ProjectFormatError, ProjectManager


def rewrite(data, edit, extra=None):
    result = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(result, "w") as dst:
        manifest = json.loads(src.read("project.json"))
        edit(manifest)
        dst.writestr("project.json", json.dumps(manifest))
        for name in src.namelist():
            if name != "project.json":
                dst.writestr(name, src.read(name))
        if extra:
            dst.writestr(*extra)
    return result.getvalue()


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.lib = FunctionLibrary()
        self.calls = []

        @self.lib.node(id="source")
        def source(value: int = 2) -> int:
            self.calls.append("source")
            if value < 0:
                raise ValueError("injected failure")
            return value

        @self.lib.node(id="offset", inputs={"bias": Fixed()})
        def offset(value: int, amount: int = 3, bias: int = 1) -> int:
            self.calls.append("offset")
            return value + amount + bias

        @self.lib.node(id="nullable")
        def nullable() -> None:
            self.calls.append("nullable")
            return None

        @self.lib.node(id="list")
        def make_list(value: int = 2) -> list[int]:
            self.calls.append("list")
            return [value, 8]

        self.manager = ProjectManager(self.lib)

    def board(self, id="board-1"):
        return self.manager._board(id)

    def chain(self):
        board = self.board()
        a = board.place("source", 10, 20)
        b = board.place("offset", 100, 150)
        board.connect(a, "result", b, "value")
        board.graph.run_all()
        return a, b

    def test_all_boards_roundtrip_current_stale_none_failed_without_calls(self):
        a, b = self.chain()
        self.board().graph.set_parameter(a, "value", 9)
        self.manager.command("rename_project", {"name": "Study 01"})
        self.manager.command("rename_board", {"name": "Mouse A"})
        self.manager.command("new_board", {"name": "Mouse B"})
        other = self.board("board-2")
        n = other.place("source", -50, 19)
        none = other.place("nullable", 100, 80)
        never = other.place("source", 200, 10)
        other.graph.run_node(n)
        other.graph.run_node(none)
        source = other.copy_result(n, "result", 300, 10)
        other.graph.set_parameter(n, "value", -1)
        other.graph.run_node(n)
        self.calls.clear()
        before = self.manager.view("board-1")
        data = self.manager.export_project()
        self.assertEqual(self.calls, [])
        epoch = self.manager.catalog()["id"]
        result = self.manager.open_project(data)
        self.assertEqual(self.calls, [])
        self.assertNotEqual(epoch, result["view"]["project"]["id"])
        self.assertEqual(result["view"]["project"]["name"], "Study 01")
        self.assertEqual([b["name"] for b in result["view"]["project"]["boards"]], ["Mouse A", "Mouse B"])
        new = self.board()
        self.assertEqual(new.graph.last_result(a), {"result": 2})
        self.assertEqual(new.graph.last_result(b), {"result": 6})
        self.assertEqual(new.graph.parameter_value(a, "value"), 9)
        self.assertTrue(new.graph.state(a).dirty)
        self.assertTrue(new.graph.state(b).dirty)
        self.assertEqual(new.view()["connections"], before["connections"])
        self.assertEqual([(n["x"], n["y"]) for n in new.view()["nodes"]], [(10,20),(100,150)])
        restored = self.board("board-2")
        self.assertEqual(restored.graph.last_result(n), {"result": 2})
        self.assertIn("injected failure", restored.graph.state(n).error)
        self.assertIsNone(restored.graph.last_result(never))
        self.assertEqual(restored.graph.last_result(none), {"result": None})
        self.assertEqual(restored.graph.last_result(source), {"result": 2})
        self.assertTrue(restored.graph.run_node(source).skipped)
        self.assertFalse(restored.graph.state(none).dirty)
        with self.assertRaises(GraphValidationError):
            self.manager.board_command("move", {"node_id": a, "x": 0, "y": 0}, "board-1", epoch)

    def test_copy_internal_links_and_latest_success_independent(self):
        a, b = self.chain()
        self.calls.clear()
        self.manager.command("copy_nodes", {"nodes": [a, b]})
        self.board().graph.set_parameter(a, "value", 7)
        self.manager.command("new_board", {"name": "Copy"})
        response = self.manager.command("paste_nodes", {"x": 20, "y": 30}, "board-2")
        ca, cb = response["created_nodes"]
        self.assertTrue({ca, cb}.isdisjoint({a, b}))
        target = self.board("board-2")
        self.assertEqual(target.graph.connections[0].source_node, ca)
        self.assertEqual(target.graph.connections[0].target_node, cb)
        self.assertEqual(target.graph.last_result(cb), {"result": 6})
        self.assertFalse(target.graph.state(cb).dirty)
        self.assertEqual(target.graph.run_all().executed, ())
        target.graph.set_parameter(ca, "value", 10)
        self.assertEqual(self.board().graph.parameter_value(a, "value"), 7)
        self.assertTrue(target.graph.state(cb).dirty)
        self.assertEqual(self.calls, [])
        self.assertEqual(target.graph.run_node(cb).executed, (ca, cb))
        self.assertEqual(target.graph.last_result(cb), {"result": 14})
        self.assertEqual(self.board().graph.last_result(b), {"result": 6})

    def test_partial_copy_retains_old_result_marks_missing_external_input(self):
        a, b = self.chain()
        self.manager.command("copy_nodes", {"nodes": [b]})
        self.calls.clear()
        result = self.manager.command("paste_nodes", {"x": 400, "y": 200})
        copied = result["created_nodes"][0]
        state = self.board().graph.state(copied)
        self.assertTrue(state.dirty)
        self.assertEqual(state.missing_inputs, ("value",))
        self.assertEqual(self.board().graph.last_result(copied), {"result": 6})
        with self.assertRaises(GraphValidationError):
            self.board().graph.run_node(copied)
        self.assertEqual(self.calls, [])

    def test_detached_clipboard_data_source_and_list(self):
        board = self.board()
        a = board.place("list", 10, 20)
        board.graph.run_node(a)
        source = board.copy_result(a, "result", 40, 50)
        self.manager.command("copy_nodes", {"nodes": [a, source]})
        self.manager.command("new_board", {"name": "Lists"})
        ca, cs = self.manager.command("paste_nodes", {"x": 0, "y": 0}, "board-2")["created_nodes"]
        other = self.board("board-2")
        copy = other.graph.last_result(cs)["result"]
        copy[0] = 999
        self.assertEqual(other.graph.last_result(cs)["result"], [2,8])
        self.assertEqual(board.graph.last_result(source)["result"], [2,8])
        self.assertEqual(other.graph.run_node(cs).skipped, (cs,))
        restored = self.manager.open_project(self.manager.export_project())
        self.assertEqual(self.board("board-2").graph.last_result(ca)["result"], [2,8])
        self.assertTrue(self.board("board-2").view()["nodes"][1]["source"])
        self.assertEqual(restored["view"]["project"]["clipboard_count"], 0)

    def test_missing_definition_and_version_mismatch_are_read_only_results(self):
        a, b = self.chain()
        data = self.manager.export_project()
        isolated = FunctionLibrary()
        count = []

        @isolated.node(id="source", version="2")
        def changed(value: int = 2) -> int:
            count.append("changed")
            return value * 100

        manager = ProjectManager(isolated)
        manager.open_project(data)
        board = manager._board()
        self.assertEqual(board.graph.preview_result(b, "result")["text"], "6")
        self.assertTrue(all(n["unavailable"] for n in board.view()["nodes"]))
        self.assertTrue(board.graph.state(a).dirty)
        with self.assertRaisesRegex(GraphValidationError, "unavailable"):
            board.graph.run_node(b)
        self.assertEqual(count, [])
        copy = board.copy_result(b, "result", 300, 10)
        self.assertEqual(board.graph.last_result(copy), {"result": 6})
        self.assertEqual(board.graph.run_node(copy).executed, ())
        # A missing definition remains saveable, and the exact registered
        # definition is recovered when it is available again.
        recovered = ProjectManager(self.lib)
        recovered.open_project(manager.export_project())
        self.assertFalse(recovered._board().graph.state(b).dirty)

    def test_fresh_process_restore_exits_without_any_producer_calls(self):
        a, b = self.chain()
        self.board().graph.set_parameter(a, "value", 9)
        data = self.manager.export_project()
        program = """import sys
from scientificflow.function_library import FunctionLibrary, Fixed
from scientificflow.project_manager import ProjectManager
lib=FunctionLibrary()
calls=[]
@lib.node(id='source')
def source(value:int=2)->int:
    calls.append('source'); return value
@lib.node(id='offset',inputs={'bias':Fixed()})
def offset(value:int, amount:int=3, bias:int=1)->int:
    calls.append('offset'); return value+amount+bias
p=ProjectManager(lib);p.open_project(sys.stdin.buffer.read())
b=p._board()
assert calls==[]
assert b.graph.last_result('n2')=={'result':6}
assert b.graph.state('n2').dirty
print('fresh process restored stale 6, calls=0')
"""
        child = subprocess.run([sys.executable, "-B", "-c", program], input=data,
                               capture_output=True, timeout=10)
        self.assertEqual(child.returncode, 0, child.stderr.decode(errors="replace"))
        self.assertIn(b"calls=0", child.stdout)

    def test_bad_open_is_atomic_and_zip_validation(self):
        a, b = self.chain()
        data = self.manager.export_project()
        epoch = self.manager.catalog()["id"]
        before = self.manager.view()
        bad = [
            b"not a project",
            rewrite(data, lambda m: m.update(version=99)),
            rewrite(data, lambda m: m.update(code="evil()")),
            rewrite(data, lambda m: None, ("../outside", b"evil")),
            rewrite(data, lambda m: m["boards"][0]["nodes"][0].update(position=[1e99, 0])),
            rewrite(data, lambda m: m["boards"][0]["nodes"].append(m["boards"][0]["nodes"][0])),
            rewrite(data, lambda m: m["boards"][0]["links"].append({
                "source_node": b, "source_port": "result", "target_node": a, "target_port": "value"})),
            rewrite(data, lambda m: m["boards"][0]["nodes"][1]["last"]["outputs"].update(result=0)),
        ]
        for package in bad:
            with self.subTest(size=len(package)), self.assertRaises(ProjectFormatError):
                self.manager.open_project(package)
            self.assertEqual(self.manager.view(), before)
            self.assertEqual(self.manager.catalog()["id"], epoch)

    def test_atomic_disk_save_requires_explicit_overwrite_and_failure_preserves_previous(self):
        self.chain()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "study.sfproject"
            self.manager.save_file(path)
            good = path.read_bytes()
            self.manager.command("rename_project", {"name": "Renamed"})
            with self.assertRaises(FileExistsError):
                self.manager.save_file(path)
            self.assertEqual(path.read_bytes(), good)
            self.manager.save_file(path, overwrite=True)
            changed = path.read_bytes()
            self.assertNotEqual(changed, good)
            restored = ProjectManager(self.lib)
            self.calls.clear()
            restored.open_file(path)
            self.assertEqual(restored.catalog()["name"], "Renamed")
            self.assertEqual(restored._board().graph.last_result("n2"), {"result": 6})
            self.assertEqual(self.calls, [])
            @dataclass
            class Custom:
                value: int
            self.lib.types.register(Custom, "example.Custom")
            @self.lib.node(id="custom")
            def custom() -> Custom:
                return Custom(1)
            node = self.board().place("custom", 0, 0)
            self.board().graph.run_node(node)
            with self.assertRaises(ProjectFormatError):
                self.manager.save_file(path, overwrite=True)
            self.assertEqual(path.read_bytes(), changed)
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_active_project_rejects_other_run_save_and_open(self):
        entered, release = Event(), Event()
        @self.lib.node(id="slow")
        def slow() -> int:
            entered.set()
            release.wait(5)
            return 3
        self.manager.command("new_board", {"name": "Other"})
        node = self.board().place("slow", 0, 0)
        self.board("board-2").place("source", 0, 0)
        data = self.manager.export_project()
        self.manager.board_command("run", {"target": node})
        try:
            self.assertTrue(entered.wait(3))
            self.assertTrue(self.manager.view("board-2")["project"]["active"])
            with self.assertRaises(GraphBusyError):
                self.manager.board_command("run", {"target": None}, "board-2")
            with self.assertRaises(GraphBusyError):
                self.manager.export_project()
            with self.assertRaises(GraphBusyError):
                self.manager.open_project(data)
        finally:
            release.set()
            self.manager.wait_all()
        self.assertEqual(self.board().graph.last_result(node), {"result": 3})


if __name__ == "__main__":
    unittest.main()
