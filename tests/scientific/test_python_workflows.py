"""Run every standard desktop Python definition and the four-board example."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from examples.python_workflows import build_demo
from scientificflow.project_manager import ProjectManager
from scientificflow.standard_nodes import GROUP_OPERATIONS


class PythonWorkflowTests(unittest.TestCase):
    def test_isolated_python_array_transform_does_not_mutate_source(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "transform.py"
            path.write_text("""import numpy as np
from scientificflow.function_library import node
@node(id="sample.transform", outputs=("scaled","mean"))
def transform(values:np.ndarray, factor:float=2.) -> tuple[np.ndarray,float]:
    scaled = values.copy()
    scaled *= factor
    return scaled, float(np.mean(scaled))
""", encoding="utf8")
            manager = ProjectManager()
            board = manager._board()
            manager.load_python(path, board.id, manager.catalog()["id"])
            source = board.place(next(d.id for d in manager.functions.definitions if d.name == "Float list"), 0, 0)
            array = board.place(next(d.id for d in manager.functions.definitions if d.name == "Float array"), 300, 0)
            user = board.place("sample.transform", 600, 0)
            board.connect(source, "result", array, "values")
            board.connect(array, "result", user, "values")
            board.run(user)
            board.wait(20)
            self.assertEqual(board.view()["report"]["outcome"], "completed")
            np.testing.assert_array_equal(board.graph.last_result(array)["result"], [0,1,2,3])
            result = board.graph.last_result(user)
            self.assertEqual(result["mean"], 3.)
            np.testing.assert_array_equal(result["scaled"], [0,2,4,6])
            manager.open_project(manager.export_project())
            self.assertEqual(manager._board().graph.run_all().executed, ())

    def test_saved_example_is_reusable_and_branch_edits_are_local(self):
        manager = ProjectManager()
        manager.open_file(Path(__file__).resolve().parents[2] / "examples" / "Python-workflows.sfproject")
        self.assertEqual(len(manager.catalog()["boards"]), 4)
        for item in manager.catalog()["boards"]:
            board = manager._board(item["id"])
            self.assertIsNone(board.view()["report"])
            self.assertEqual(board.graph.run_all().executed, ())
        branch = manager._board().graph
        self.assertEqual([branch.last_result(n)["result"] for n in branch.node_ids], [2, 5, 20, 7])
        branch.set_parameter("n1", "value", 7)
        self.assertEqual(branch.run_node("n3").executed, ("n1", "n2", "n3"))
        self.assertEqual(branch.last_result("n3"), {"result": 40})
        self.assertEqual(branch.last_result("n4"), {"result": 7})
        self.assertTrue(branch.state("n4").dirty)
        self.assertEqual(branch.run_all().executed, ("n4",))
        self.assertEqual(branch.last_result("n4"), {"result": 17})
        group = manager._board("board-2").graph
        self.assertEqual(group.last_result("n5"), {"item_1": 3, "item_2": 9})
        self.assertEqual(group.last_result("n6"), {"result": 6})
        wave = manager._board("board-3").graph.last_result("n4")["result"]
        np.testing.assert_array_equal(wave.signal, [1, .5, 0, -.5, -1])
        np.testing.assert_array_equal(wave.time, [.25, .375, .5, .625, .75])
        self.assertEqual(wave.unit, "mV")

    def test_python_failure_save_reopen_and_retry(self):
        manager = build_demo()
        graph = manager._board("board-4").graph
        graph.set_parameter("n2", "value", 0)
        report = graph.run_all()
        self.assertEqual(report.outcome, "failed")
        self.assertIn("ZeroDivisionError", report.error)
        manager.open_project(manager.export_project())
        graph = manager._board("board-4").graph
        self.assertEqual(graph.last_result("n3"), {"result": 3.0})
        self.assertTrue(graph.state("n3").dirty)
        graph.set_parameter("n2", "value", 2)
        self.assertEqual(graph.run_all().executed, ("n2", "n3"))
        self.assertEqual(graph.last_result("n3"), {"result": 6.0})
        self.assertFalse(graph.state("n3").dirty)

    def test_standard_and_import_library_round_trip(self):
        manager = ProjectManager()
        board = manager._board()
        # Processing, events, statistics and TDMS import have dedicated graph/numerical regressions.
        tdms_ids = {"scientificflow.photometry.qianaoxingke_single_to_wave",
                    "scientificflow.photometry.qianaoxingke_triple_to_wave"}
        ids = {d.name: d.id for d in manager.functions.definitions
               if d.category not in ("Photometry/Processing", "Photometry/Events", "Photometry/Statistics", "Photometry/Quality", "Photometry/Robust fitting", "Photometry/Normalization", "Photometry/Transients", "Photometry/Trial response")
               and d.id not in tdms_ids}
        nodes = {}
        expected = {}

        def place(label, inputs=None, value=None, count=0):
            if label in GROUP_OPERATIONS:
                n = board.place_group(label, "int", count, len(nodes)*300, 0)
            else:
                n = board.place(ids[label], len(nodes)*300, 0)
            nodes[label] = n
            for port, source in (inputs or {}).items():
                board.connect(nodes[source], "result", n, port)
            if value is not None:
                expected[n] = value
            return n

        place("Integer Input", value=2)
        place("Text Input", value="hello")
        place("Constant · bool", value=False)
        place("Constant · text", value="")
        board.set_parameter(place("Constant · int", value=4), "value", "4")
        board.set_parameter(place("Constant · float", value=2.0), "value", "2.0")
        ints = dict(left="Constant · int", right="Integer Input")
        for label, value in [("Add", 6), ("Subtract", 2), ("Divide · int", 2.0), ("Compare · int", False)]:
            place(label, ints, value)
        place("Multiply", dict(value="Integer Input", factor="Constant · int"), 8)
        place("Offset", dict(value="Integer Input"), 5)
        place("Scale", dict(value="Offset"), 20)
        floats = dict(left="Divide · int", right="Constant · float")
        for op, value in [("Add", 4.), ("Subtract", 0.), ("Multiply", 4.), ("Divide", 1.)]:
            place(op + " · float", floats, value)
        place("Integer list", value=[1, 2, 3])
        place("Float list", value=[0., 1., 2., 3.])
        place("Integer array", dict(values="Integer list"))
        place("Float array", dict(values="Float list"))
        place("Create Wave", dict(signal="Float array"))
        place("Wave from time", dict(signal="Float array", time="Float array"))
        place("Slice Wave", dict(wave="Wave from time"))
        place("create", dict(item_1="Constant · int", item_2="Integer Input"), count=2)
        place("append", dict(group="create", item="Integer Input"))
        place("merge", dict(group="append", other="create"))
        place("get", dict(group="merge"), 4)
        place("length", dict(group="merge"), 5)
        board.set_parameter(place("select", dict(group="merge")), "indices", "[0,1]")
        place("sort", dict(group="select"))
        place("unpack", dict(group="sort"), count=2)

        sample = Path(__file__).resolve().parents[2] / "examples/photometry/recording.csv"
        board.set_parameter(place("File reference"), "path", str(sample))
        board.set_parameter(place("CSV to Wave", dict(file="File reference")), "signal_column", "signal")
        place("CSV to Events", dict(file="File reference"))
        place("Create Wave (preserve missing)", dict(signal="Float array"))
        masked = place("CSV to Wave (preserve missing)", dict(file="File reference"))
        board.set_parameter(masked, "signal_column", "signal")
        regular = place("CSV to regular-grid Wave", dict(file="File reference"))
        board.set_parameter(regular, "signal_column", "signal")
        board.set_parameter(regular, "sampling_rate_column", "sampling_rate")

        self.assertEqual(set(nodes), set(ids) | set(GROUP_OPERATIONS))
        self.assertTrue(all(not n["state"]["has_result"] for n in board.view()["nodes"]))
        manager.board_command("run", {"target": None})
        board.wait(10)
        self.assertEqual(board.view()["report"]["outcome"], "completed")
        self.assertEqual(len(board.view()["report"]["executed"]), len(nodes))
        manager.open_project(manager.export_project())
        graph = manager._board().graph
        self.assertEqual(graph.run_all().executed, ())
        for n, value in expected.items():
            self.assertEqual(graph.last_result(n), {"result": value}, n)
        self.assertEqual(graph.last_result(nodes["unpack"]), {"item_1": 2, "item_2": 4})
        self.assertEqual(graph.last_result(nodes["CSV to Wave"])["result"].signal[3], 104.5)
        self.assertEqual(graph.last_result(nodes["CSV to Events"])["result"].time.size, 11)
        self.assertEqual(graph.last_result(regular)["wave"].signal[3], 104.5)
        np.testing.assert_array_equal(graph.last_result(nodes["Integer array"])["result"], [1, 2, 3])
        for name in ("Create Wave", "Wave from time", "Slice Wave"):
            np.testing.assert_array_equal(graph.last_result(nodes[name])["result"].signal, [0, 1, 2, 3])
