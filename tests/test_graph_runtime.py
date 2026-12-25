"""Session 04 regression: real analysis calls, explicit graphs and old results."""
from dataclasses import dataclass
import os
import subprocess
import sys
from threading import Event, Thread
import unittest

from scientificflow.function_library import Fixed, FunctionLibrary
from scientificflow.graph_runtime import Graph, GraphBusyError, GraphValidationError
from scientificflow.object_system import FileObject, Group, TypeRegistry, ValueTypeError


@dataclass
class Samples:
    values: list[int]


class CustomValue:
    def __init__(self, value):
        self.value = value


class DAGTests(unittest.TestCase):
    def setUp(self):
        self.lib = FunctionLibrary()
        self.graph = Graph()
        self.calls = []

    def add(self, node_id, function):
        return self.graph.add_node(node_id, self.lib.definition_for(function))

    def value(self, node_id, port="result"):
        return self.graph.last_result(node_id)[port]

    def dirty(self):
        return {node for node, state in self.graph.states().items() if state.dirty}

    def chain(self):
        @self.lib.node()
        def a(left: int = 2, right: int = 3) -> int:
            self.calls.append("A")
            return left + right

        @self.lib.node()
        def b(x: int, factor: int = 3) -> int:
            self.calls.append("B")
            return x * factor

        @self.lib.node()
        def c(x: int, factor: int = 2) -> int:
            self.calls.append("C")
            return x * factor

        @self.lib.node()
        def d(x: int) -> int:
            self.calls.append("D")
            return 4 * x

        for node, function in zip("ABCD", (a, b, c, d)):
            self.add(node, function)
        for src, dst in (("A", "B"), ("B", "C"), ("B", "D")):
            self.graph.connect(src, "result", dst, "x")
        self.assertEqual(self.calls, [])

    def test_branch_manual_run_and_old_results(self):
        self.chain()
        self.assertEqual(self.graph.plan_node("C").order, ("A", "B", "C"))
        report = self.graph.run_all()
        self.assertEqual(report.executed, ("A", "B", "C", "D"))
        self.assertEqual(self.calls, ["A", "B", "C", "D"])
        self.assertEqual([self.value(n) for n in "ABCD"], [5, 15, 30, 60])
        self.assertEqual(self.dirty(), set())
        self.calls.clear()
        self.graph.set_parameter("A", "left", 4)
        self.assertEqual(self.dirty(), set("ABCD"))
        self.assertEqual([self.value(n) for n in "ABCD"], [5, 15, 30, 60])
        self.assertEqual(self.calls, [])
        self.assertEqual(self.graph.run_node("A").executed, ("A",))
        self.assertEqual(self.dirty(), set("BCD"))
        self.assertEqual(self.graph.run_node("C").executed, ("B", "C"))
        self.assertEqual(self.calls, ["A", "B", "C"])
        self.assertEqual([self.value(n) for n in "ABCD"], [7, 21, 42, 60])
        self.assertEqual(self.dirty(), {"D"})
        self.assertEqual(self.graph.run_all().executed, ("D",))
        self.assertEqual(self.value("D"), 84)
        self.assertEqual(self.graph.run_all().executed, ())
        self.calls.clear()
        self.graph.set_parameter("C", "factor", 5)
        self.assertEqual(self.dirty(), {"C"})
        self.assertEqual(self.graph.run_node("C").executed, ("C",))
        self.assertEqual(self.value("C"), 105)
        self.assertEqual(self.calls, ["C"])

    def test_target_prepares_stale_ancestors_and_ignores_unrelated_invalid_node(self):
        self.chain()
        self.graph.run_all()
        self.calls.clear()
        self.graph.set_parameter("A", "right", 9)
        self.graph.add_node("incomplete", self.graph.definition("B"))
        self.assertEqual(self.graph.state("incomplete").missing_inputs, ("x",))
        report = self.graph.run_node("C")
        self.assertEqual(report.executed, ("A", "B", "C"))
        self.assertEqual(self.calls, ["A", "B", "C"])
        self.assertEqual(self.value("C"), 66)
        self.assertEqual(self.value("D"), 60)
        self.assertTrue(self.graph.state("D").dirty)
        self.assertIsNone(self.graph.last_result("incomplete"))

    def test_same_content_same_semantics_and_changed_parameters_equal_output(self):
        self.chain()
        self.graph.run_all()
        self.calls.clear()
        self.graph.set_parameter("A", "left", 2)
        self.assertEqual(self.dirty(), set())
        self.assertEqual(self.graph.run_node("A").executed, ("A",))
        self.assertEqual(self.dirty(), set())
        self.graph.set_parameter("A", "left", 1)
        self.graph.set_parameter("A", "right", 4)
        self.assertEqual(self.dirty(), set("ABCD"))
        self.graph.run_node("A")
        self.assertEqual(self.value("A"), 5)
        self.assertEqual(self.dirty(), set("BCD"))
        self.graph.run_node("C")
        self.assertEqual(self.value("C"), 30)
        self.assertEqual(self.dirty(), {"D"})
        self.assertEqual(self.calls, ["A", "A", "B", "C"])

    def test_restore_prior_pending_values_without_execution_restores_freshness(self):
        self.chain()
        self.graph.run_all()
        self.calls.clear()
        self.graph.set_parameter("A", "left", 99)
        self.assertEqual(self.dirty(), set("ABCD"))
        self.graph.set_parameter("A", "left", 2)
        self.assertEqual(self.dirty(), set())
        self.assertEqual(self.calls, [])

    def test_stable_topology_diamond_named_ports_and_fanout(self):
        @self.lib.node()
        def origin(value: int = 2) -> int:
            self.calls.append("origin")
            return value

        @self.lib.node()
        def left(x: int) -> int:
            self.calls.append("left")
            return x

        @self.lib.node()
        def right(x: int) -> int:
            self.calls.append("right")
            return x + 1

        @self.lib.node()
        def digits(tens: int, ones: int) -> int:
            self.calls.append("digits")
            return tens * 10 + ones

        for node, function in (("join", digits), ("z-left", left),
                               ("a-right", right), ("origin", origin)):
            self.add(node, function)
        # Reverse link input order deliberately, with non-lexical insertion IDs.
        self.graph.connect("a-right", "result", "join", "ones")
        self.graph.connect("z-left", "result", "join", "tens")
        self.graph.connect("origin", "result", "a-right", "x")
        self.graph.connect("origin", "result", "z-left", "x")
        expected = ("origin", "z-left", "a-right", "join")
        self.assertEqual(self.graph.plan_node("join").order, expected)
        self.assertEqual(self.graph.run_node("join").executed, expected)
        self.assertEqual(self.value("join"), 23)
        self.assertEqual(self.calls, ["origin", "left", "right", "digits"])
        report = self.graph.run_node("join")
        self.assertEqual(report.executed, ("join",))
        self.assertEqual(report.skipped, expected[:-1])

    def test_validation_rejects_cycles_types_occupied_ports_and_missing_inputs(self):
        @self.lib.node(inputs={"fixed": Fixed()})
        def a(x: int = 1, fixed: int = 0) -> int:
            self.calls.append("a")
            return x + fixed

        @self.lib.node()
        def b(x: int, y: int) -> int:
            self.calls.append("b")
            return x + y

        @self.lib.node()
        def boolean() -> bool:
            self.calls.append("boolean")
            return True

        self.add("a", a)
        self.add("b", b)
        self.add("bool", boolean)
        self.add("other", a)
        first = self.graph.connect("a", "result", "b", "x")
        self.assertEqual(self.graph.connect("a", "result", "b", "x"), first)
        for args in [
            ("b", "result", "a", "x"),
            ("a", "result", "a", "x"),
            ("bool", "result", "b", "y"),
            ("other", "result", "b", "x"),
            ("a", "result", "other", "fixed"),
            ("a", "bad", "b", "y"),
            ("missing", "result", "b", "y"),
        ]:
            with self.subTest(args=args), self.assertRaises(GraphValidationError):
                self.graph.connect(*args)
        self.assertEqual(self.graph.connections, (first,))
        with self.assertRaises(GraphValidationError):
            self.add("a", a)
        with self.assertRaisesRegex(GraphValidationError, "b.y"):
            self.graph.run_node("b")
        with self.assertRaisesRegex(GraphValidationError, "b.y"):
            self.graph.run_all()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.graph.state("b").missing_inputs, ("y",))
        self.graph.connect("a", "result", "b", "y")
        self.assertEqual(self.graph.run_node("b").executed, ("a", "b"))
        self.assertEqual(self.value("b"), 2)
        self.graph.remove_node("a")
        self.assertEqual(self.graph.connections, ())
        self.assertEqual(self.graph.state("b").missing_inputs, ("x", "y"))
        self.assertEqual(self.value("b"), 2)
        self.assertTrue(self.graph.state("b").dirty)

    def test_connected_configurable_uses_only_link_then_restores_constant(self):
        @self.lib.node()
        def source(value: int = 7) -> int:
            self.calls.append("source")
            return value

        @self.lib.node()
        def scale(factor: int = 3) -> int:
            self.calls.append("scale")
            return factor * 2

        self.add("source", source)
        self.add("scale", scale)
        self.graph.set_parameter("scale", "factor", 5)
        self.graph.run_node("scale")
        self.assertEqual(self.value("scale"), 10)
        self.calls.clear()
        self.graph.connect("source", "result", "scale", "factor")
        self.assertFalse(self.graph.parameter_editable("scale", "factor"))
        self.assertEqual(self.graph.parameter_value("scale", "factor"), 5)
        with self.assertRaises(GraphValidationError):
            self.graph.set_parameter("scale", "factor", 99)
        self.assertEqual(self.calls, [])
        self.graph.run_node("scale")
        self.assertEqual(self.value("scale"), 14)
        self.graph.disconnect("scale", "factor")
        self.assertTrue(self.graph.parameter_editable("scale", "factor"))
        self.assertEqual(self.graph.parameter_value("scale", "factor"), 5)
        self.assertEqual(self.value("scale"), 14)
        self.assertTrue(self.graph.state("scale").dirty)
        self.graph.run_node("scale")
        self.assertEqual(self.value("scale"), 10)

    def test_same_semantic_rewire_and_different_semantic_rewire(self):
        self.chain()
        self.graph.run_all()
        self.graph.add_node("equivalent", self.graph.definition("A"))
        self.graph.add_node("different", self.graph.definition("A"))
        self.graph.set_parameter("different", "left", 1)
        self.graph.set_parameter("different", "right", 4)
        self.graph.run_node("equivalent")
        self.graph.run_node("different")
        self.calls.clear()
        self.graph.disconnect("B", "x")
        self.graph.connect("equivalent", "result", "B", "x")
        self.assertFalse(self.graph.state("B").dirty)
        self.graph.disconnect("B", "x")
        self.graph.connect("different", "result", "B", "x")
        self.assertTrue(self.graph.state("B").dirty)
        self.assertTrue(self.graph.state("C").dirty)
        self.assertEqual(self.calls, [])
        self.graph.run_node("C")
        self.assertEqual(self.calls, ["B", "C"])
        self.assertEqual(self.value("C"), 30)

    def test_definition_version_change_same_value_retains_old_result(self):
        self.chain()
        self.graph.run_all()
        self.calls.clear()
        old = self.graph.definition("A")
        newlib = FunctionLibrary()

        @newlib.node(id=old.id, version="2")
        def revised(left: int = 2, right: int = 3) -> int:
            self.calls.append("A2")
            return right + left

        self.graph.replace_definition("A", newlib.definition_for(revised))
        self.assertEqual(self.dirty(), set("ABCD"))
        self.assertEqual(self.value("A"), 5)
        self.assertEqual(self.calls, [])
        self.graph.run_node("A")
        self.assertEqual(self.value("A"), 5)
        self.assertEqual(self.dirty(), set("BCD"))
        self.assertEqual(self.calls, ["A2"])

    def test_fixed_value_definition_change_and_invalid_version_swap(self):
        @self.lib.node(id="test.fixed", version="1", inputs={"factor": Fixed()})
        def first(value: int = 0, factor: int = 2) -> int:
            self.calls.append(("first", factor))
            return value * factor

        @self.lib.node()
        def sink(x: int) -> int:
            self.calls.append("sink")
            return x

        self.add("source", first)
        self.add("sink", sink)
        self.graph.connect("source", "result", "sink", "x")
        self.graph.run_all()
        self.calls.clear()
        newlib = FunctionLibrary()

        @newlib.node(id="test.fixed", version="2", inputs={"factor": Fixed()})
        def revised(value: int = 0, factor: int = 3) -> int:
            self.calls.append(("revised", factor))
            return value * factor

        badlib = FunctionLibrary()

        @badlib.node(id="test.fixed", version="3")
        def incompatible(value: int = 0, factor: int = 3) -> int:
            return value * factor

        with self.assertRaises(GraphValidationError):
            self.graph.replace_definition("source", badlib.definition_for(incompatible))
        self.assertEqual(self.dirty(), set())
        self.graph.replace_definition("source", newlib.definition_for(revised))
        self.assertEqual(self.dirty(), {"source", "sink"})
        self.assertFalse(self.graph.parameter_editable("source", "factor"))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.graph.run_node("source").executed, ("source",))
        self.assertEqual(self.calls, [("revised", 3)])
        self.assertEqual(self.value("source"), 0)
        self.assertEqual(self.dirty(), {"sink"})

    def test_output_content_change_only_affects_relevant_port(self):
        value = ["a"]

        @self.lib.node(outputs=("number", "text"))
        def source() -> tuple[int, str]:
            return 3, value[0]

        @self.lib.node()
        def number(x: int) -> int:
            self.calls.append("number")
            return x

        @self.lib.node()
        def text(x: str) -> str:
            self.calls.append("text")
            return x

        for node, fn in (("s", source), ("n", number), ("t", text)):
            self.add(node, fn)
        self.graph.connect("s", "number", "n", "x")
        self.graph.connect("s", "text", "t", "x")
        self.graph.run_all()
        self.calls.clear()
        value[0] = "b"
        self.graph.run_node("s")
        self.assertEqual(self.dirty(), {"t"})
        self.assertEqual(self.value("t"), "a")
        self.graph.run_all()
        self.assertEqual(self.calls, ["text"])

    def test_failure_multi_output_atomic_stop_plan_and_recovery(self):
        fail = [None]

        @self.lib.node()
        def a(value: int = 2) -> int:
            self.calls.append("A")
            return value

        @self.lib.node(outputs=("number", "text"))
        def b(x: int) -> tuple[int, str]:
            self.calls.append("B")
            if fail[0] == "type":
                return x, False
            if fail[0] == "raise":
                raise ArithmeticError("bad experiment")
            return x, str(x)

        @self.lib.node()
        def c(x: int) -> int:
            self.calls.append("C")
            return x + 1

        for node, fn in (("A", a), ("B", b), ("C", c)):
            self.add(node, fn)
        self.graph.connect("A", "result", "B", "x")
        self.graph.connect("B", "number", "C", "x")
        self.graph.run_all()
        self.calls.clear()
        old = self.graph.last_result("B")
        self.graph.set_parameter("A", "value", 8)
        fail[0] = "type"
        report = self.graph.run_node("C")
        self.assertEqual(report.outcome, "failed")
        self.assertEqual(report.failed_node, "B")
        self.assertEqual(report.executed, ("A",))
        self.assertIn("ValueTypeError", report.error)
        self.assertEqual(self.calls, ["A", "B"])
        self.assertEqual(self.value("A"), 8)
        self.assertEqual(self.graph.last_result("B"), old)
        self.assertEqual(self.value("C"), 3)
        self.assertTrue(self.graph.state("B").has_result)
        self.assertTrue(self.graph.state("B").dirty)
        self.assertIsNotNone(self.graph.state("B").error)
        fail[0] = "raise"
        report = self.graph.run_node("C")
        self.assertEqual(report.executed, ())
        self.assertIn("ArithmeticError", report.error)
        self.assertEqual(self.graph.last_result("B"), old)
        fail[0] = None
        self.assertEqual(self.graph.run_node("C").executed, ("B", "C"))
        self.assertEqual(self.graph.last_result("B"), {"number": 8, "text": "8"})
        self.assertEqual(self.value("C"), 9)
        self.assertEqual(self.dirty(), set())
        self.assertIsNone(self.graph.state("B").error)

    def test_same_semantics_after_failure_retries_but_does_not_reinvalidate(self):
        self.chain()
        self.graph.run_all()
        self.calls.clear()
        # Independent explicit result re-run with same content leaves all clean.
        self.graph.run_node("A")
        self.assertEqual(self.dirty(), set())

        flag = [False]
        @self.lib.node()
        def source() -> int:
            if flag[0]:
                raise RuntimeError("once failed")
            return 5
        @self.lib.node()
        def sink(x: int) -> int:
            return x + 1
        self.add("source", source)
        self.add("sink", sink)
        self.graph.connect("source", "result", "sink", "x")
        self.graph.run_node("sink")
        flag[0] = True
        self.assertEqual(self.graph.run_node("source").outcome, "failed")
        self.assertTrue(self.graph.state("sink").dirty)
        flag[0] = False
        self.assertEqual(self.graph.run_all().executed, ("source",))
        self.assertFalse(self.graph.state("sink").dirty)

    def test_none_and_branch_inputs_and_results_are_detached(self):
        @self.lib.node()
        def source(values: list[int] = [1]) -> list[int]:
            return values

        @self.lib.node()
        def edit(x: list[int]) -> list[int]:
            x.append(9)
            return x

        @self.lib.node()
        def check(x: list[int]) -> None:
            self.assertEqual(x, [1])
            self.calls.append("check")

        for node, fn in (("s", source), ("e", edit), ("n", check)):
            self.add(node, fn)
        self.graph.connect("s", "result", "e", "x")
        self.graph.connect("s", "result", "n", "x")
        self.assertIsNone(self.graph.last_result("n"))
        self.assertFalse(self.graph.state("n").has_result)
        self.graph.run_all()
        self.assertEqual(self.value("s"), [1])
        self.assertEqual(self.value("e"), [1, 9])
        self.assertEqual(self.graph.last_result("n"), {"result": None})
        self.assertTrue(self.graph.state("n").has_result)
        self.value("s").append(99)
        self.assertEqual(self.value("s"), [1])

    def test_board_and_instance_independence(self):
        self.chain()
        other = Graph()
        other.add_node("A", self.graph.definition("A"))
        self.graph.set_parameter("A", "left", 10)
        self.graph.run_node("A")
        self.assertEqual(self.value("A"), 13)
        self.assertEqual(other.parameter_value("A", "left"), 2)
        self.assertIsNone(other.last_result("A"))
        other.run_all()
        self.assertEqual(other.last_result("A"), {"result": 5})
        self.assertEqual(self.value("A"), 13)

    def test_run_in_worker_snapshot_and_parameter_structure_lock(self):
        entered, release = Event(), Event()
        block = [True]
        reports = []

        @self.lib.node()
        def a(value: int = 2) -> int:
            self.calls.append(("A", value))
            if block[0]:
                entered.set()
                if not release.wait(5):
                    raise TimeoutError("test worker")
            return value

        @self.lib.node()
        def b(x: int, factor: int = 3) -> int:
            self.calls.append(("B", factor))
            return x * factor

        self.add("A", a)
        self.add("B", b)
        self.graph.connect("A", "result", "B", "x")
        worker = Thread(target=lambda: reports.append(self.graph.run_node("B")), daemon=True)
        worker.start()
        try:
            self.assertTrue(entered.wait(3))
            self.assertTrue(self.graph.active)
            self.assertTrue(self.graph.state("A").running)
            with self.assertRaises(GraphBusyError):
                self.graph.run_all()
            with self.assertRaises(GraphBusyError):
                self.graph.disconnect("B", "x")
            with self.assertRaises(GraphBusyError):
                self.graph.remove_node("B")
            with self.assertRaises(GraphBusyError):
                self.graph.set_parameter("A", "value", 4)
            with self.assertRaises(GraphBusyError):
                self.graph.set_parameter("B", "factor", 5)
            self.assertFalse(self.graph.parameter_editable("A", "value"))
            self.assertEqual(self.calls, [("A", 2)])
        finally:
            release.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(reports[0].outcome, "completed")
        self.assertEqual(self.calls, [("A", 2), ("B", 3)])
        self.assertEqual(self.value("B"), 6)
        self.assertEqual(self.dirty(), set())
        self.graph.set_parameter("A", "value", 4)
        self.graph.set_parameter("B", "factor", 5)
        self.assertEqual(self.dirty(), {"A", "B"})
        block[0] = False
        self.graph.run_node("B")
        self.assertEqual(self.value("B"), 20)
        self.assertEqual(self.dirty(), set())

    def test_stop_blocks_late_commit_and_preserves_prior_successful_nodes(self):
        entered, release = Event(), Event()
        block = [False]
        reports = []

        @self.lib.node()
        def a(value: int = 2) -> int:
            self.calls.append("A")
            return value

        @self.lib.node()
        def b(x: int) -> int:
            self.calls.append("B")
            if block[0]:
                entered.set()
                if not release.wait(5):
                    raise TimeoutError("test worker")
            return x * 2

        @self.lib.node()
        def c(x: int) -> int:
            self.calls.append("C")
            return x + 1

        for node, fn in (("A", a), ("B", b), ("C", c)):
            self.add(node, fn)
        self.graph.connect("A", "result", "B", "x")
        self.graph.connect("B", "result", "C", "x")
        self.graph.run_all()
        self.calls.clear()
        self.graph.set_parameter("A", "value", 6)
        block[0] = True
        worker = Thread(target=lambda: reports.append(self.graph.run_node("C")), daemon=True)
        worker.start()
        try:
            self.assertTrue(entered.wait(3))
            self.assertTrue(self.graph.request_stop())
            self.assertTrue(self.graph.stop_requested)
            self.assertTrue(worker.is_alive())  # no claim that Python was killed
            with self.assertRaises(GraphBusyError):
                self.graph.set_parameter("A", "value", 99)
            self.assertEqual(self.value("A"), 6)
            self.assertEqual(self.value("B"), 4)
        finally:
            release.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(reports[0].outcome, "cancelled")
        self.assertEqual(reports[0].executed, ("A",))
        self.assertEqual(reports[0].cancelled_node, "B")
        self.assertEqual(self.calls, ["A", "B"])
        self.assertEqual(self.value("B"), 4)
        self.assertEqual(self.value("C"), 5)
        self.assertTrue(self.graph.state("B").cancelled)
        self.assertFalse(self.graph.active)
        self.assertFalse(self.graph.request_stop())
        block[0] = False
        self.assertEqual(self.graph.run_node("C").executed, ("B", "C"))
        self.assertFalse(self.graph.state("B").cancelled)
        self.assertEqual(self.value("C"), 13)


class FingerprintTests(unittest.TestCase):
    def test_dataclass_content_and_trusted_custom_adapter(self):
        library = FunctionLibrary()
        spec = library.types.register(Samples, "test.Samples")
        self.assertEqual(spec.fingerprint(Samples([1, 2])), spec.fingerprint(Samples([1, 2])))
        self.assertNotEqual(spec.fingerprint(Samples([1, 2])), spec.fingerprint(Samples([2, 1])))
        custom = library.types.register(CustomValue, "test.CustomValue",
                                        fingerprinter=lambda v: str(v.value).encode("ascii"))
        self.assertEqual(custom.fingerprint(CustomValue(7)), custom.fingerprint(CustomValue(7)))
        self.assertNotEqual(custom.fingerprint(CustomValue(7)), custom.fingerprint(CustomValue(8)))

        @library.node()
        def f(value: Samples = Samples([1])) -> CustomValue:
            return CustomValue(sum(value.values))

        graph = Graph()
        graph.add_node("f", library.definition_for(f))
        self.assertEqual(graph.run_all().outcome, "completed")
        graph.set_parameter("f", "value", Samples([1]))
        self.assertFalse(graph.state("f").dirty)
        self.assertEqual(graph.last_result("f")["result"].value, 1)

    def test_unknown_custom_fingerprint_fails_without_partial_commit(self):
        library = FunctionLibrary()
        library.types.register(CustomValue, "test.CustomValue")

        @library.node(outputs=("first", "second"))
        def f() -> tuple[int, CustomValue]:
            return 2, CustomValue(1)

        graph = Graph()
        graph.add_node("f", library.definition_for(f))
        report = graph.run_all()
        self.assertEqual(report.outcome, "failed")
        self.assertIn("fingerprint", report.error)
        self.assertIsNone(graph.last_result("f"))

    def test_stable_typed_content_across_processes(self):
        code = """
from scientificflow.object_system import TypeRegistry, Group, FileObject
t = TypeRegistry()
s = t.resolve(tuple[Group[int], FileObject, float, str, list[bool]])
v = (Group("int", (2, -400, 3)), FileObject("abc.csv"), -0.0, "abc", [True, False])
print(s.fingerprint(v).hex())
"""
        digests = []
        for seed in ("7", "99"):
            result = subprocess.run([sys.executable, "-B", "-c", code],
                                    env=dict(os.environ, PYTHONHASHSEED=seed),
                                    capture_output=True, text=True, check=True)
            digests.append(result.stdout)
        self.assertEqual(digests[0], digests[1])
        t = TypeRegistry()
        self.assertNotEqual(t.resolve(float).fingerprint(0.0), t.resolve(float).fingerprint(-0.0))
        self.assertNotEqual(t.resolve(int).fingerprint(1), t.resolve(bool).fingerprint(True))
        self.assertNotEqual(t.resolve(Group[int]).fingerprint(Group("int", ())),
                            t.resolve(Group[float]).fingerprint(Group("float", ())))


if __name__ == "__main__":
    unittest.main()
