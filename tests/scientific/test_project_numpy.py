import unittest
import numpy as np

from scientificflow.function_library import FunctionLibrary
from scientificflow.project_manager import ProjectManager


class NumPyProjectTests(unittest.TestCase):
    def test_snapshot_array_crosses_boundary_without_producer(self):
        lib = FunctionLibrary()
        lib.types.register_numpy()
        calls = []

        @lib.node(id="array")
        def array() -> np.ndarray:
            calls.append("array")
            return np.arange(12, dtype=np.float64).reshape(3, 4)

        @lib.node(id="double")
        def double(samples: np.ndarray) -> np.ndarray:
            calls.append("double")
            return samples * 2

        project = ProjectManager(lib)
        board = project._board()
        a = board.place("array", 0, 0)
        b = board.place("double", 350, 0)
        board.connect(a, "result", b, "samples")
        board.graph.run_all()
        package = project.export_flow([b], "snapshot")
        reader = ProjectManager(FunctionLibrary())
        result, pin = reader.import_flow(package, "snapshot", 0, 0)["created_nodes"]
        graph = reader._board().graph
        self.assertEqual(graph.preview_result(result, "result")["shape"], [3, 4])
        detached = graph.last_result(pin)["result"]
        detached.setflags(write=True)
        detached.fill(-1)
        expected = np.arange(12).reshape(3, 4)
        np.testing.assert_array_equal(graph.last_result(pin)["result"], expected)
        np.testing.assert_array_equal(graph.last_result(result)["result"], expected * 2)
        self.assertEqual(calls, ["array", "double"])

    def test_restore_array_with_missing_producer_and_detached_copy(self):
        lib = FunctionLibrary()
        lib.types.register_numpy()
        calls = []

        @lib.node(id="array")
        def array(scale: int = 2) -> np.ndarray:
            calls.append("array")
            return np.arange(24, dtype=np.int32).reshape(4, 6) * scale

        p = ProjectManager(lib)
        board = p._board()
        node = board.place("array", 3, 4)
        board.graph.run_node(node)
        obj = board.copy_result(node, "result", 5, 6)
        board.set_parameter(node, "scale", "7")
        p.command("copy_nodes", {"nodes": [node, obj]})
        p.command("new_board", {"name": "Array copy"})
        copy, source = p.command("paste_nodes", {"x": 10, "y": 20}, "board-2")["created_nodes"]
        self.assertEqual(calls, ["array"])
        data = p.export_project()
        restored = ProjectManager(FunctionLibrary())
        restored.open_project(data)
        view = restored._board("board-2").view()
        self.assertTrue(view["nodes"][0]["unavailable"])
        self.assertFalse(view["nodes"][1]["unavailable"])
        g = restored._board("board-2").graph
        self.assertTrue(g.state(copy).dirty)
        self.assertFalse(g.state(source).dirty)
        preview = g.preview_result(copy, "result")
        self.assertEqual(preview["shape"], [4, 6])
        self.assertEqual(preview["rows"][1][0], "12")
        value = g.last_result(source)["result"]
        value.setflags(write=True)
        value[0, 0] = -999
        np.testing.assert_array_equal(g.last_result(copy)["result"], np.arange(24,dtype=np.int32).reshape(4,6)*2)
        self.assertEqual(g.last_result(source)["result"][0, 0], 0)
        self.assertEqual(calls, ["array"])


if __name__ == "__main__":
    unittest.main()
