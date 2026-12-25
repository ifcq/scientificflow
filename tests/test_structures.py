"""Session 12. Real registered calls in the board, scheduler and persistence paths."""
import io
import json
from pathlib import Path
from threading import Event
import time
import unittest
import zipfile

from scientificflow.function_library import FunctionLibrary
from scientificflow.graph_runtime import GraphBusyError, GraphValidationError
from scientificflow.object_system import Group
from scientificflow.project_manager import ProjectFormatError, ProjectManager


def step(i, fn, **inputs):
    return dict(id=f"s{i}", function=fn, inputs=inputs)


def branch(steps, *outputs):
    return dict(steps=steps, outputs=list(outputs))


def frame(kind, *branches):
    return dict(kind=kind, branches=list(branches))


def loop(fn="bump"):
    return frame("range", branch([step(1, fn, x="index")], "s1.result"))


class StructureTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.fail_at = None
        self.slow = None
        self.entered = Event()
        self.release = Event()
        lib = self.lib = FunctionLibrary()

        @lib.node(id="numbers")
        def numbers() -> Group[int]:
            self.calls.append("numbers")
            return Group("int", (3, 1, 3, -1))

        @lib.node(id="choose")
        def choose(flag: bool = True) -> bool:
            self.calls.append("choose")
            return flag

        @lib.node(id="bump")
        def bump(x: int) -> int:
            self.calls.append(x)
            if x == self.fail_at:
                raise ValueError("inner failure")
            if x == self.slow:
                self.entered.set()
                self.release.wait(6)
            return x + 1

        @lib.node(id="pair", outputs=("value", "label"))
        def pair(x: int, index: int, factor: int = 2) -> tuple[int, str]:
            self.calls.append((x, index))
            return x * factor, str(index)

        @lib.node(id="effect", effect="Record a synthetic call")
        def effect(x: int) -> int:
            self.calls.append(("approved", x))
            return x

        @lib.node(id="literal")
        def literal(x: int = 4) -> int:
            self.calls.append(("literal", x))
            return x

        @lib.node(id="total")
        def total(group: Group[int]) -> int:
            self.calls.append("total")
            return sum(group.members)

        self.p = ProjectManager(lib)
        self.board = self.p._board()
        self.g = self.board.graph
        self.addCleanup(self.p.wait_all)
        self.addCleanup(self.release.set)
        self.addCleanup(self.p.stop_all)

    def place(self, spec):
        return self.p.board_command("place_structure", dict(spec=spec, x=120, y=90))["created"]

    def wait_phase(self, phase):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            state = self.g.execution_progress()
            if state.phase == phase:
                return state
            time.sleep(.005)
        self.fail_phase(phase)

    def fail_phase(self, phase):
        raise AssertionError(f"expected {phase}, got {self.board.view()['report']}")

    def each(self):
        return self.place(frame("each", branch([
            step(1, "bump", x="item"),
            step(2, "pair", x="s1.result", index="index", factor="port")],
            "s2.value", "s2.label", "s1.result")))

    def test_foreach_order_fanout_multitype_and_cache(self):
        src = self.board.place("numbers", 0, 0)
        node = self.each()
        self.board.connect(src, "result", node, "group")
        self.assertEqual(self.calls, [])
        self.assertEqual(self.g.run_all().executed, (src, node))
        self.assertEqual(self.calls, ["numbers", 3, (4, 0), 1, (2, 1), 3, (4, 2), -1, (0, 3)])
        self.assertEqual(self.g.last_result(node), {
            "result": Group("int", (8, 4, 8, 0)), "result_2": Group("str", ("0", "1", "2", "3")),
            "result_3": Group("int", (4, 2, 4, 0))})
        self.assertFalse(self.g.run_all().executed)
        self.board.set_parameter(node, "s2_factor", "3")
        self.assertTrue(self.g.state(node).dirty)
        self.assertEqual(self.g.run_all().executed, (node,))
        self.assertEqual(self.g.last_result(node)["result"].members, (12, 6, 12, 0))

    def test_empty_group_and_zero_count_produce_typed_empty_outputs(self):
        node = self.each()
        empty = self.board.place_group("create", "int", 0, 0, 0)
        self.board.connect(empty, "result", node, "group")
        count = self.place(loop())
        self.board.set_parameter(count, "count", "0")
        self.assertEqual(self.g.run_all().outcome, "completed")
        self.assertEqual(self.g.last_result(node)["result_2"], Group("str", ()))
        self.assertEqual(self.g.last_result(count)["result"], Group("int", ()))
        self.board.set_parameter(count, "count", "-1")
        self.assertEqual(self.g.run_node(count).outcome, "failed")
        self.assertEqual(self.g.last_result(count)["result"], Group("int", ()))
        self.assertEqual(self.calls, [])

    def test_failure_does_not_publish_prefix_or_run_downstream(self):
        node = self.place(loop())
        total = self.board.place("total", 500, 0)
        self.board.connect(node, "result", total, "group")
        self.g.run_all()
        self.calls.clear()
        self.board.set_parameter(node, "count", "5")
        self.fail_at = 2
        report = self.g.run_all()
        self.assertEqual(report.outcome, "failed")
        self.assertIn("3/5", report.error)
        self.assertEqual(self.calls, [0, 1, 2])
        self.assertEqual(self.g.last_result(node)["result"], Group("int", (1, 2, 3)))
        self.assertEqual(self.g.last_result(total)["result"], 6)
        self.assertTrue(self.g.state(total).dirty)
        self.fail_at = None
        self.assertEqual(self.g.run_all().executed, (node, total))
        self.assertEqual(self.g.last_result(total)["result"], 15)

    def test_stop_during_a_real_call_keeps_result_and_plan_lock(self):
        node = self.place(loop())
        self.g.run_all()
        self.calls.clear()
        self.slow = 1
        self.board.run(node)
        self.assertTrue(self.entered.wait(3))
        self.assertIn("2/3", self.g.execution_progress().body_call)
        self.board.stop()
        with self.assertRaises(GraphBusyError):
            self.board.edit_structure(node, loop())
        self.release.set()
        self.board.wait(4)
        self.assertTrue(self.g.state(node).cancelled)
        self.assertEqual(self.g.last_result(node)["result"].members, (1, 2, 3))
        self.assertEqual(self.calls, [0, 1])

    def test_step_pauses_between_body_calls_without_publishing(self):
        node = self.place(loop())
        self.board.step([node])
        first = self.wait_phase("paused")
        self.assertEqual(self.calls, [0])
        self.assertIsNone(self.g.last_result(node))
        self.board.continue_step(first.pause_id)
        second = self.wait_phase("paused")
        self.assertNotEqual(first.pause_id, second.pause_id)
        self.assertEqual(self.calls, [0, 1])
        self.board.resume()
        self.board.wait(4)
        self.assertEqual(self.calls, [0, 1, 2])
        self.assertEqual(self.g.last_result(node)["result"].members, (1, 2, 3))

    def test_each_real_effect_needs_its_own_approval(self):
        node = self.place(loop("effect"))
        self.board.run(node)
        for i in range(2):
            request = self.wait_phase("awaiting_authorization").authorization
            self.assertEqual(request.inputs[0][-1], str(i))
            self.assertIn(f"{i+1}/3", request.name)
            self.assertEqual(len(self.calls), i)
            self.board.authorize_effect(request.id, node)
            end = time.monotonic() + 3
            while time.monotonic() < end and len(self.calls) <= i:
                time.sleep(.005)
        self.wait_phase("awaiting_authorization")
        self.board.stop()
        self.board.wait(3)
        self.assertEqual(self.calls, [("approved", 0), ("approved", 1)])
        self.assertIsNone(self.g.last_result(node))

    def test_if_only_selected_branch_and_no_inactive_grant(self):
        spec = frame("if", branch([step(1, "literal", x="port")], "s1.result"),
                     branch([step(2, "literal", x="port"), step(3, "effect", x="s2.result")], "s3.result"))
        node = self.place(spec)
        self.assertEqual(self.g.run_all().outcome, "completed")
        self.assertEqual(self.calls, [("literal", 4)])
        self.board.set_parameter(node, "s2_x", "9")
        self.assertFalse(self.g.state(node).dirty)
        self.board.set_parameter(node, "condition", "false")
        self.board.run(node)
        pending = self.wait_phase("awaiting_authorization").authorization
        self.assertIn("Else", pending.name)
        self.assertEqual(self.g.last_result(node)["result"], 4)
        self.board.authorize_effect(pending.id, node)
        self.board.wait(4)
        self.assertEqual(self.g.last_result(node)["result"], 9)
        self.assertEqual(self.calls, [("literal", 4), ("literal", 9), ("approved", 9)])

    def test_linked_boolean_resolved_before_branch_specific_validation(self):
        source = self.board.place("choose", 0, 0)
        node = self.place(frame("if", branch([step(1, "literal", x="port")], "s1.result"),
                                branch([step(2, "bump", x="port")], "s2.result")))
        self.board.connect(source, "result", node, "condition")
        self.assertEqual(self.g.run_all().outcome, "completed")
        self.assertEqual(self.calls, ["choose", ("literal", 4)])
        self.board.set_parameter(source, "flag", "false")
        self.assertEqual(self.g.run_all().outcome, "failed")
        self.assertEqual(self.g.last_result(node)["result"], 4)
        self.assertEqual(self.calls[-1], "choose")
        self.board.set_parameter(source, "flag", "true")
        self.assertEqual(self.g.run_all().outcome, "completed")

    def test_inactive_exclusive_upstream_never_runs_or_invalidates_a_frame(self):
        optional = self.board.place("literal", 0, 0)
        node = self.place(frame("if", branch([step(1, "literal", x="port")], "s1.result"),
                                branch([step(2, "bump", x="port")], "s2.result")))
        self.board.connect(optional, "result", node, "s2_x")
        self.assertEqual(self.g.run_node(node).executed, (node,))
        self.assertIsNone(self.g.last_result(optional))
        self.assertFalse(self.g.state(node).dirty)
        self.assertEqual(self.g.run_all().executed, ())
        self.board.set_parameter(optional, "x", "8")
        self.assertFalse(self.g.state(node).dirty)
        self.board.set_parameter(node, "condition", "false")
        self.assertEqual(self.g.run_all().executed, (optional, node))
        self.assertEqual(self.g.last_result(node), {"result": 9})
        self.assertEqual(self.calls, [("literal", 4), ("literal", 8), 8])

    def test_dynamic_choice_routes_before_branch_only_dependency(self):
        # An unbound upstream on the unused branch predates the condition.
        upstream = self.board.place("bump", 0, 0)
        flag = self.board.place("choose", 50, 0)
        node = self.place(frame("if", branch([step(1, "literal", x="port")], "s1.result"),
                                branch([step(2, "bump", x="port")], "s2.result")))
        self.board.connect(upstream, "result", node, "s2_x")
        self.board.connect(flag, "result", node, "condition")
        self.assertEqual(self.g.run_node(node).executed, (flag, node))
        self.board.set_parameter(flag, "flag", "false")
        self.assertEqual(self.g.run_all().outcome, "failed")
        self.assertEqual(self.g.last_result(node), {"result": 4})
        src = self.board.place("literal", 0, 100)
        self.board.connect(src, "result", upstream, "x")
        self.assertEqual(self.g.run_all().executed, (src, upstream, node))
        self.assertEqual(self.g.last_result(node), {"result": 6})
        self.board.set_parameter(flag, "flag", "true")
        self.board.set_parameter(src, "x", "22")
        self.assertEqual(self.g.run_all().executed, (flag, node))
        self.assertEqual(self.g.last_result(node), {"result": 4})
        # An explicit target remains eligible even when its consumer is inactive.
        self.assertEqual(self.g.run_selected((node, upstream)).executed, (src, upstream, node))

    def test_branch_only_producer_with_another_consumer_still_runs(self):
        source = self.board.place("literal", 0, 0)
        other = self.board.place("bump", 0, 0)
        self.board.connect(source, "result", other, "x")
        node = self.place(frame("if", branch([step(1, "literal", x="port")], "s1.result"),
                                branch([step(2, "bump", x="port")], "s2.result")))
        self.board.connect(source, "result", node, "s2_x")
        self.assertEqual(self.g.run_all().executed, (source, other, node))
        self.assertEqual(self.calls, [("literal", 4), 4, ("literal", 4)])

    def test_invalid_types_forward_links_and_recursive_frames_rejected(self):
        good = branch([step(1, "literal", x="port")], "s1.result")
        bad = [
            frame("if", good, branch([step(2, "choose", flag="port")], "s2.result")),
            frame("range", branch([step(1, "bump", x="s1.result")], "s1.result")),
            frame("range", branch([step(1, "choose", flag="index")], "s1.result")),
            frame("range", branch([step(1, "scientificflow.structure.range")], "s1.result")),
            frame("each", good), frame("while", good), frame("if", good, good),
            frame("range", branch([step(1, "literal")], "s1.result")),
        ]
        for spec in bad:
            with self.assertRaises(GraphValidationError):
                self.place(spec)
        self.assertEqual(self.g.node_ids, ())
        self.assertFalse(self.calls)

    def test_edit_atomic_and_copy_independent(self):
        node = self.place(loop())
        self.board.set_parameter(node, "count", "2")
        self.g.run_all()
        self.p.command("copy_nodes", {"nodes": [node]})
        clone, = self.p.command("paste_nodes", {"x": 400, "y": 0})["created_nodes"]
        self.board.edit_structure(node, frame("range", branch([
            step(1, "bump", x="index"), step(2, "bump", x="s1.result")], "s2.result")))
        self.assertEqual(self.g.parameter_value(node, "count"), 2)
        self.assertTrue(self.g.state(node).dirty)
        self.assertFalse(self.g.state(clone).dirty)
        before = self.p.view()
        with self.assertRaises(GraphValidationError):
            self.board.edit_structure(node, frame("range", branch([
                step(1, "pair", x="index", index="index", factor="port")], "s1.label")))
        self.assertEqual(before, self.p.view())
        self.assertEqual(self.g.run_all().executed, (node,))
        self.assertEqual(self.g.last_result(node)["result"].members, (2, 3))

    def test_project_snapshot_template_missing_library_and_rebinding(self):
        src = self.board.place("numbers", 0, 0)
        node = self.each()
        self.board.connect(src, "result", node, "group")
        self.g.run_all()
        self.calls.clear()
        saved = self.p.export_project()
        other = ProjectManager(FunctionLibrary())
        other.open_project(saved)
        g = other._board().graph
        self.assertEqual(g.last_result(node)["result_2"].members, ("0","1","2","3"))
        self.assertTrue(other.view()["nodes"][1]["structure"]["missing"])
        self.assertEqual(g.bind_loaded({d.id:d for d in self.lib.definitions}), 2)
        self.assertEqual(g.run_all().executed, ())
        for kind in ("snapshot","template"):
            target = ProjectManager(self.lib)
            target.import_flow(self.p.export_flow([node], kind), kind, 0, 0)
            body = target.view()["nodes"][0]
            if kind == "snapshot":
                self.assertEqual(target._board().graph.run_all().executed, ())
            else:
                self.assertIsNone(body["results"])
                self.assertIn("group", body["state"]["missing_inputs"])
        self.assertFalse(self.calls)

    def test_malformed_saved_graph_never_replaces_current_board(self):
        node = self.place(loop())
        self.g.run_all()
        data = self.p.export_project()
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w") as dst:
            manifest = json.loads(src.read("project.json"))
            frame = manifest["boards"][0]["nodes"][0]["structure"]
            frame["spec"]["branches"][0]["steps"][0]["inputs"]["x"] = "s1.result"
            dst.writestr("project.json", json.dumps(manifest))
            for member in src.namelist()[1:]:
                dst.writestr(member, src.read(member))
        with self.assertRaises(ProjectFormatError):
            self.p.open_project(out.getvalue())
        self.assertEqual(self.g.last_result(node)["result"].members, (1, 2, 3))

    def test_external_python_node_inside_loop(self):
        manager = ProjectManager()
        board = manager._board()
        manager.load_python(Path(__file__).resolve().parents[1] / "examples/python_nodes.py",
                            board.id, manager.catalog()["id"])
        spec = frame("range", branch([step(1, "example.linear", value="port", gain="port", offset="port")],
                                     "s1.result"))
        node = board.place_structure(spec, 0, 0)
        board.set_parameter(node, "count", "2")
        self.assertEqual(board.graph.run_all().outcome, "completed")
        self.assertEqual(board.graph.last_result(node)["result"], Group("float", (7., 7.)))
        manager.open_project(manager.export_project())
        self.assertEqual(manager._board().graph.run_all().executed, ())

    def test_if_skips_exclusive_effect_and_updates_selected_marker(self):
        side = self.board.place("effect", 0, 0)
        seed = self.board.place("literal", 0, 10)
        self.board.connect(seed, "result", side, "x")
        node = self.place(frame("if", branch([step(1, "literal", x="port")], "s1.result"),
                                branch([step(2, "bump", x="port")], "s2.result")))
        self.board.connect(side, "result", node, "s2_x")
        self.assertEqual(self.board.view()["nodes"][-1]["structure"]["selected"], 0)
        self.board.run(None)
        self.board.wait(2)
        self.assertFalse(self.board.active)
        self.assertEqual(self.calls, [("literal", 4)])
        self.assertEqual(self.g.last_result(node)["result"], 4)
        self.board.set_parameter(node, "condition", "false")
        self.assertEqual(self.board.view()["nodes"][-1]["structure"]["selected"], 1)
        self.board.run(node)
        request = self.wait_phase("awaiting_authorization").authorization
        self.assertEqual(request.node_id, side)
        self.board.stop()
        self.board.wait(2)
        self.assertEqual(self.g.last_result(node)["result"], 4)
        self.assertNotIn(("approved", 4), self.calls)

    def test_late_multi_output_type_error_preserves_all_columns(self):
        @self.lib.node(id="two", outputs=("number", "text"))
        def two(index: int) -> tuple[int, str]:
            self.calls.append(index)
            return index, str(index) if index != 3 else 99

        node = self.place(frame("range", branch([step(1, "two", index="index")],
                                              "s1.number", "s1.text")))
        self.assertEqual(self.g.run_all().outcome, "completed")
        original = self.g.last_result(node)
        self.calls.clear()
        self.board.set_parameter(node, "count", "6")
        self.assertEqual(self.g.run_all().outcome, "failed")
        self.assertEqual(self.calls, [0, 1, 2, 3])
        self.assertEqual(self.g.last_result(node), original)
        self.assertTrue(self.g.state(node).dirty)

    def test_real_desktop_example_reopens_clean(self):
        p = ProjectManager()
        p.open_file(Path(__file__).resolve().parents[1] / "examples/Control-frames.sfproject")
        graph = p._board().graph
        self.assertEqual(graph.run_all().executed, ())
        self.assertEqual(graph.last_result("n1")["result"].members, (3, 4, 5))
        self.assertEqual(graph.last_result("n2")["result"].members, (6, 7, 8))
        self.assertEqual(graph.last_result("n3")["result"], 0)
        p._board().set_parameter("n3", "condition", "true")
        self.assertEqual(graph.run_all().executed, ("n3",))
        self.assertEqual(graph.last_result("n3")["result"], 2)
