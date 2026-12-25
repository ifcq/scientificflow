"""Regression cases from the Session 09 review, using real registered nodes."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scientificflow.function_library import Configurable, FunctionLibrary, RegistrationError, library
from scientificflow.graph_editor import BoardEditor
from scientificflow.graph_runtime import GraphValidationError
from scientificflow.project_manager import ProjectFormatError, ProjectManager


class ReviewTests(unittest.TestCase):
    def test_definition_contract_rejected_before_registration(self):
        def example(value: int = 7) -> int:
            return value
        for options in (dict(name="Mean\nAmplitude"), dict(version="v"*121),
                        dict(category="x"*513), dict(id="bad\0id"), dict(name="\ud800"),
                        dict(outputs=("x"*129,)), dict(inputs={"value": Configurable(unit="s"*121)})):
            lib = FunctionLibrary()
            with self.subTest(options=options), self.assertRaises(RegistrationError):
                lib.node(**options)(example)
            self.assertEqual(lib.definitions, ())

    def test_invalid_metadata_cannot_overwrite_existing_file(self):
        lib = FunctionLibrary()
        @lib.node(id="demo", name="Mean amplitude")
        def example() -> int:
            return 7
        board = BoardEditor(lib)
        manager = ProjectManager(lib, initial=board)
        node = board.place("demo", 0, 0)
        board.graph.run_node(node)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "review.sfproject"
            manager.save_file(path)
            previous = path.read_bytes()
            board.graph.replace_definition(node, replace(lib.get("demo"), version="2", name="Mean\nAmplitude"))
            with self.assertRaises(ProjectFormatError):
                manager.save_file(path, overwrite=True)
            self.assertEqual(path.read_bytes(), previous)
            for functions in (lib, FunctionLibrary()):
                other = ProjectManager(functions)
                other.open_file(path)
                self.assertEqual(other._board().graph.last_result(node), {"result": 7})

    def test_worker_exit_preserves_old_value_and_retries(self):
        lib = FunctionLibrary()
        calls = []
        @lib.node(id="main")
        def source() -> int:
            calls.append("main")
            if calls.count("main") == 2:
                raise SystemExit(1)
            return 100
        @lib.node(id="after")
        def after(value: int) -> int:
            calls.append("after")
            return value
        board = BoardEditor(lib)
        a = board.place("main", 0, 0)
        b = board.place("after", 1, 0)
        board.connect(a, "result", b, "value")
        board.run(None)
        board.wait(5)
        board.run_selected([a,b])
        board.wait(5)
        view = board.view()
        self.assertFalse(view["active"])
        self.assertEqual(view["report"]["outcome"], "failed")
        self.assertIn("SystemExit", board.graph.state(a).error)
        self.assertTrue(board.graph.state(b).upstream_dirty)
        self.assertEqual(board.graph.last_result(a), {"result": 100})
        board.run(None)
        board.wait(5)
        self.assertEqual(calls, ["main","after","main","main"])
        self.assertFalse(board.graph.state(b).dirty)

    def test_synchronous_exit_keeps_python_semantics(self):
        lib = FunctionLibrary()
        @lib.node(id="exit")
        def exit_node() -> int:
            raise SystemExit(2)
        board = BoardEditor(lib)
        board.place("exit", 0, 0)
        with self.assertRaises(SystemExit):
            board.graph.run_all()
        self.assertFalse(board.active)

    def test_exponential_list_can_be_edited_again_after_restore(self):
        manager = ProjectManager()
        board = manager._board()
        node = board.place(next(d.id for d in library.definitions if d.name == "Float list"), 0, 0)
        board.set_parameter(node, "value", "[" + ",".join(["1e10"] * 400) + "]")
        manager.open_project(manager.export_project())
        param = manager.view()["nodes"][0]["parameters"][0]
        self.assertTrue(param["editable"])
        board = manager._board()
        board.set_parameter(node, "value", param["value"])
        self.assertEqual(board.graph.parameter_value(node, "value"), [1e10] * 400)
        board.set_parameter(node, "value", "[1.5]")
        self.assertEqual(board.graph.parameter_value(node, "value"), [1.5])
        self.assertIsNone(board.graph.last_result(node))

    def test_existing_oversized_list_can_be_replaced(self):
        board = BoardEditor()
        node = board.place(next(d.id for d in library.definitions if d.name == "Float list"), 0, 0)
        board.graph.set_parameter(node, "value", [0.0] * 513)
        param = board.view()["nodes"][0]["parameters"][0]
        self.assertIsNone(param["value"])
        self.assertTrue(param["editable"])
        board.set_parameter(node, "value", "[3.25]")
        self.assertEqual(board.graph.parameter_value(node, "value"), [3.25])

    def test_batch_edits_are_atomic_and_keep_remaining_results(self):
        board = BoardEditor()
        a = board.place("scientificflow.function_library.integer_input", 0, 0)
        b = board.place("scientificflow.function_library.offset", 250, 0)
        c = board.place("scientificflow.function_library.scale", 500, 0)
        board.connect(a, "result", b, "value")
        board.connect(b, "result", c, "value")
        board.graph.run_all()
        before = board.view()
        for ids in ([a,"unknown"], [a,a], []):
            with self.assertRaises(GraphValidationError):
                board.command("remove_nodes", {"nodes": ids})
        with self.assertRaises(GraphValidationError):
            board.command("move_nodes", {"nodes": [a,b], "dx": 10_000_000, "dy": 1})
        self.assertEqual(board.view(), before)
        board.command("move_nodes", {"nodes": [a,b], "dx": 20, "dy": -10})
        self.assertEqual([(n["x"],n["y"]) for n in board.view()["nodes"]], [(20,-10),(270,-10),(500,0)])
        self.assertEqual(board.graph.run_all().executed, ())
        board.command("remove_nodes", {"nodes": [a,b]})
        self.assertEqual(board.graph.connections, ())
        self.assertEqual(board.graph.node_ids, (c,))
        self.assertTrue(board.graph.state(c).dirty)
        self.assertEqual(board.graph.last_result(c), {"result": 20})

