"""Session 11 integration through Graph, editor, project, flow and library."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest
import zipfile

from scientificflow.function_library import FunctionLibrary
from scientificflow.graph_runtime import GraphBusyError, GraphValidationError
from scientificflow.project_manager import ProjectManager, ProjectFormatError


class CompoundTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        lib = self.lib = FunctionLibrary()
        self.calls = []
        self.fail = False
        self.entered = threading.Event()
        self.release = threading.Event()
        self.release.set()

        @lib.node(id="number")
        def number(value: int = 2) -> int:
            self.calls.append("number")
            return value

        @lib.node(id="add")
        def add(value: int, amount: int = 3) -> int:
            self.calls.append("add")
            return value + amount

        @lib.node(id="scale")
        def scale(value: int, factor: int = 4) -> int:
            self.calls.append("scale")
            self.entered.set()
            self.release.wait(5)
            if self.fail:
                raise RuntimeError("scale failed")
            return value * factor

        self.p = ProjectManager(lib, template_dir=self.folder)
        self.board = self.p._board()
        self.graph = self.board.graph
        self.a, self.b, self.c, self.d = [self.board.place(f, x * 300, 50)
                                         for x, f in enumerate(("number", "add", "scale", "add"))]
        for src, dst in ((self.a, self.b), (self.b, self.c), (self.b, self.d)):
            self.board.connect(src, "result", dst, "value")
        self.graph.run_all()
        self.calls.clear()
        self.id = self.p.board_command("group_nodes", dict(nodes=[self.b, self.c], name="Transform"))["created"]
        self.addCleanup(self.p.wait_all)
        self.addCleanup(self.release.set)
        self.addCleanup(self.p.stop_all)

    def test_roundtrip_structure_does_not_execute_or_invalidate(self):
        before = self.graph.connections
        g = self.p.view()["compounds"][0]
        self.assertFalse(g["expanded"])
        self.assertEqual(g["results"], {"n2.result": "5", "n3.result": "20"})
        self.board.set_expanded(self.id, True)
        self.board.move_nodes([self.id], 20, 40)
        self.assertEqual(self.p.view()["nodes"][1]["x"], 320)
        self.assertEqual(self.graph.run_all().executed, ())
        self.board.ungroup(self.id)
        self.assertEqual(self.graph.connections, before)
        self.assertEqual(self.graph.run_all().executed, ())
        self.assertEqual(self.calls, [])

    def test_controls_are_the_actual_constants_and_links_override_them(self):
        group = self.graph.compounds[self.id]
        interface = group.interface(self.graph._entries, self.graph._links)
        self.assertIs(interface.constants["n2.amount"], self.graph._entries[self.b].instance.constants["amount"])
        self.board.set_parameter(self.id, "n2.amount", "7")
        self.assertEqual(self.graph.parameter_value(self.b, "amount"), 7)
        self.board.set_expanded(self.id, True)
        self.board.set_parameter(self.b, "amount", "8")
        self.assertEqual(self.p.view()["compounds"][0]["parameters"][0]["value"], "8")
        self.board.connect(self.a, "result", self.id, "n2.amount")
        self.assertFalse(self.p.view()["compounds"][0]["parameters"][0]["editable"])
        with self.assertRaises(GraphValidationError):
            self.board.set_parameter(self.id, "n2.amount", "9")
        self.board.disconnect(self.id, "n2.amount")
        self.assertEqual(self.graph.parameter_value(self.b, "amount"), 8)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.graph.run_node(self.id).executed, (self.b, self.c))
        self.assertEqual(self.graph.preview_result(self.id, "n3.result")["text"], "40")
        self.assertEqual(self.graph.last_result(self.d)["result"], 8)

    def test_exposure_checks_and_external_port_rebinding(self):
        args = dict(node_id=self.id, name="Adjusted", inputs=["n2.value"], outputs=["n2.result"])
        self.p.board_command("configure_compound", args)
        self.assertEqual(self.p.view()["compounds"][0]["parameters"], [])
        for patch in (dict(inputs=[]), dict(inputs=["n2.value", "n3.value"]),
                      dict(outputs=["n3.result"]), dict(outputs=["n2.unknown"])):
            with self.assertRaises(GraphValidationError):
                self.p.board_command("configure_compound", {**args, **patch})
        self.board.disconnect(self.d, "value")
        self.board.connect(self.id, "n2.result", self.d, "value")
        self.assertEqual(self.graph.run_all().executed, ())
        self.assertFalse(self.calls)

    def test_nested_copy_project_and_snapshots(self):
        outer = self.board.group_nodes([self.a, self.id], "Outer")
        self.board.set_expanded(outer, True)
        self.p.open_project(self.p.export_project())
        self.assertTrue(self.p.view()["compounds"][1]["expanded"])
        self.p.command("copy_nodes", {"nodes": [outer]})
        self.p.command("new_board", {"name": "Copy"})
        self.p.command("paste_nodes", dict(x=0, y=0), "board-2")
        other = self.p._board("board-2")
        self.assertEqual(len(other.graph.compounds), 2)
        self.assertEqual(other.graph.run_all().executed, ())
        group = other.view()["compounds"][0]
        other.set_parameter(group["id"], group["parameters"][0]["name"], "12")
        self.assertEqual(self.p._board().graph.parameter_value(self.b, "amount"), 3)
        for kind in ("template", "snapshot"):
            data = self.p.export_flow([self.id], kind)
            target = ProjectManager(self.lib)
            target.import_flow(data, kind, 0, 0)
            node, = target.view()["compounds"]
            if kind == "snapshot":
                self.assertEqual(target._board().graph.run_all().executed, ())
            else:
                self.assertIsNone(node["results"])
                self.assertTrue(node["state"]["missing_inputs"])
        self.assertFalse(self.calls)

    def test_library_placement_independent_across_sessions(self):
        self.p.command("save_compound", {"node": self.id, "name": "变换 1"})
        self.board.set_parameter(self.b, "amount", "100")
        new = ProjectManager(self.lib, template_dir=self.folder)
        self.assertEqual(new.catalog()["templates"], ["变换 1"])
        for x in (0, 400):
            new.command("place_compound", dict(name="变换 1", x=x, y=0))
        first, second = new.view()["compounds"]
        self.assertFalse(first["expanded"])
        self.assertIsNone(first["results"])
        new._board().set_parameter(first["id"], first["parameters"][0]["name"], "6")
        self.assertEqual(new.view()["compounds"][1]["parameters"][0]["value"], "3")
        for name in ("../invalid", "a/b", " "):
            with self.assertRaises(ValueError):
                new.command("place_compound", dict(name=name, x=0, y=0))
        with self.assertRaises(FileExistsError):
            self.p.command("save_compound", {"node": self.id, "name": "变换 1"})
        self.assertFalse(self.calls)

    def test_failure_keeps_whole_publication_and_blocks_outside_consumers(self):
        self.board.set_parameter(self.b, "amount", "10")
        self.fail = True
        self.assertEqual(self.graph.run_node(self.d).outcome, "failed")
        self.assertEqual(self.calls, ["add", "scale"])
        self.assertEqual(self.graph.last_result(self.b)["result"], 12)
        self.assertEqual(self.graph.last_result(self.d)["result"], 8)
        self.assertEqual(self.graph.preview_result(self.id, "n2.result")["text"], "5")
        self.p.open_project(self.p.export_project())
        self.assertEqual(self.p.view()["compounds"][0]["results"], {"n2.result": "5", "n3.result": "20"})
        data = self.p.export_flow([self.id], "snapshot")
        missing = ProjectManager(FunctionLibrary())
        missing.import_flow(data, "snapshot", 0, 0)
        node, = missing.view()["compounds"]
        self.assertTrue(node["unavailable"])
        self.assertEqual(list(node["results"].values()), ["5", "20"])
        self.fail = False
        graph = self.p._board().graph
        self.assertEqual(graph.run_all().executed, (self.c, self.d))
        self.assertEqual(graph.preview_result(self.id, "n2.result")["text"], "12")
        self.assertEqual(graph.last_result(self.d)["result"], 15)

    def test_cancel_does_not_expose_partial_results_or_allow_edits(self):
        self.entered.clear()
        self.release.clear()
        self.board.set_parameter(self.b, "amount", "13")
        self.board.run(self.id)
        self.assertTrue(self.entered.wait(2))
        try:
            self.assertEqual(self.p.view()["compounds"][0]["results"]["n2.result"], "5")
            self.board.stop()
            for action, args in [("ungroup", dict(node_id=self.id)),
                                 ("group_nodes", dict(nodes=[self.a, self.id], name="Outer"))]:
                with self.assertRaises(GraphBusyError):
                    self.p.board_command(action, args)
        finally:
            self.release.set()
            self.board.wait(3)
        self.assertEqual(self.graph.preview_result(self.id, "n2.result")["text"], "5")
        self.assertEqual(self.graph.last_result(self.b)["result"], 15)

    def test_downstream_snapshot_never_pins_an_unpublished_intermediate(self):
        self.board.set_parameter(self.b, "amount", "12")
        self.fail = True
        self.assertEqual(self.graph.run_all().outcome, "failed")
        data = self.p.export_flow([self.d], "snapshot")
        other = ProjectManager(self.lib)
        node, = other.import_flow(data, "snapshot", 0, 0)["created_nodes"]
        graph = other._board().graph
        self.assertEqual(graph.state(node).missing_inputs, ("value",))
        self.assertEqual(graph.last_result(node)["result"], 8)

    def test_new_internal_wiring_and_self_link_rejection(self):
        self.board.add_members(self.id, [self.a])
        self.board.disconnect(self.c, "value")
        self.board.configure_compound(self.id, "Chain",
                                      ["n1.value", "n2.amount", "n3.factor", "n3.value"],
                                      ["n2.result", "n3.result"])
        with self.assertRaises(GraphValidationError):
            self.board.connect(self.id, "n2.result", self.id, "n3.value")
        self.board.connect(self.b, "result", self.c, "value")
        self.assertNotIn("n3.value", self.graph.compounds[self.id].inputs)
        self.assertEqual(self.graph.run_all().executed, ())
        self.assertFalse(self.calls)

    def test_template_with_an_inner_data_source_exposes_an_inlet(self):
        source = self.board.copy_result(self.a, "result", 15, 30)
        self.board.disconnect(self.b, "value")
        self.board.connect(source, "result", self.b, "value")
        self.board.add_members(self.id, [source])
        data = self.p.export_flow([self.id], "template")
        target = ProjectManager(self.lib)
        target.import_flow(data, "template", 0, 0)
        group, = target.view()["compounds"]
        key, = group["state"]["missing_inputs"]
        self.assertIn(key, group["compound"]["inputs"])
        self.assertIsNone(group["results"])
        self.assertFalse(self.calls)

    def test_recursion_and_cross_boundary_cycles_rejected_atomically(self):
        before = self.p.view()
        for nodes in ([self.id], [self.b], [self.c, self.d]):
            with self.assertRaises(GraphValidationError):
                self.board.add_members(self.id, nodes)
        with self.assertRaises(GraphValidationError):
            self.board.group_nodes([self.a, self.c], "Partial")
        with self.assertRaises(GraphValidationError):
            self.board.connect(self.d, "result", self.c, "factor")
        self.assertEqual(self.p.view(), before)
        self.board.ungroup(self.id)
        with self.assertRaises(GraphValidationError):
            self.board.group_nodes([self.a, self.c], "Cycle")
        self.assertFalse(self.graph.compounds)
        self.assertFalse(self.calls)

    def test_bad_member_in_file_does_not_replace_live_project(self):
        before = self.p.view()
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(self.p.export_project())) as src, zipfile.ZipFile(out, "w") as dst:
            data = json.loads(src.read("project.json"))
            data["boards"][0]["compounds"][0]["members"][0] = self.id
            dst.writestr("project.json", json.dumps(data))
            for member in src.namelist()[1:]:
                dst.writestr(member, src.read(member))
        with self.assertRaises(ProjectFormatError):
            self.p.open_project(out.getvalue())
        self.assertEqual(self.p.view(), before)

    def test_folded_effect_uses_real_leaf_authorization_and_project_lock(self):
        @self.lib.node(id="record", effect="Record an in-memory test call")
        def record(value: int) -> int:
            self.calls.append("record")
            return value

        node = self.board.place("record", 1000, 200)
        self.board.connect(self.c, "result", node, "value")
        outer = self.board.group_nodes([self.id, node], "Publish")
        self.p.command("new_board", {"name": "Other"})
        self.board.run(outer)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            pending = self.graph.execution_progress().authorization
            if pending:
                break
            time.sleep(0.01)
        self.assertIsNotNone(pending)
        self.assertEqual(pending.node_id, node)
        self.assertFalse(self.calls)
        with self.assertRaises(GraphBusyError):
            self.p.command("save_compound", {"node": outer, "name": "Copy"})
        with self.assertRaises(GraphBusyError):
            self.p.board_command("place", {"definition_id": "number", "x": 0, "y": 0}, "board-2")
        self.board.authorize_effect(pending.id, node)
        self.board.wait(5)
        self.assertEqual(self.calls, ["record"])
        self.assertEqual(self.graph.preview_result(outer, f"{node}.result")["text"], "20")
