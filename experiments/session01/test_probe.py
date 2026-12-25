"""Executable acceptance evidence for Session 01 (synthetic data only)."""
from dataclasses import replace
from graphlib import CycleError
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
import subprocess
import sys
import unittest

import numpy as np

from probe import (
    ForEach, Graph, Stop, Stopped, Subgraph, Wave, content,
    load_wave, registry, save_wave, wrap,
)


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        node, self.defs = registry()
        @node()
        def add(left: int, right: int) -> int:
            self.calls.append("add")
            return left + right
        @node(factor="Configurable", bias="Fixed")
        def multiply(x: int, factor: int = 3, bias: int = 0) -> int:
            self.calls.append("multiply")
            return x * factor + bias
        self.node = node
        self.add = add
        self.mul = multiply

    def branch(self):
        g = Graph()
        g.constant("left", 2)
        g.constant("right", 3)
        g.operation("A", self.defs["add"])
        for id, factor in [("B", 3), ("C", 2), ("D", 4)]:
            sub = wrap(self.defs["multiply"])
            sub.edit("factor", factor)
            g.operation(id, sub)
        g.link("right", "A", "right")  # reversed wiring order
        g.link("left", "A", "left")
        g.link("A", "B", "x")
        g.link("B", "C", "x")
        g.link("B", "D", "x")
        g.run("C")
        g.run("D")
        return g

    def test_registration_three_categories(self):
        spec = self.defs["multiply"]
        self.assertEqual({k: a.kind for k, a in spec.args.items()},
                         {"x": "Required", "factor": "Configurable", "bias": "Fixed"})
        self.assertEqual(spec.ports, {"x": int, "factor": int})
        self.assertEqual(spec.args["bias"].default, 0)
        self.assertEqual(self.mul(2), 6)  # still an ordinary Python function
        self.assertEqual(self.defs["add"].ports, {"left": int, "right": int})
        with self.assertRaises(ValueError):
            @self.node(a="Fixed")
            def invalid(a: int) -> int:
                return a
        with self.assertRaises(TypeError):
            @self.node()
            def untyped(a) -> int:
                return a
        with self.assertRaises(ValueError):
            @self.node()
            def add(a: int) -> int:
                return a

    def test_manual_target_and_branch_retention(self):
        g = self.branch()
        self.assertEqual([g.nodes[n].last.value for n in "ABCD"], [5, 15, 30, 60])
        before = self.calls.copy()
        g.edit("left", 4)
        self.assertEqual(self.calls, before)
        self.assertTrue(all(g.dirty(n) for n in "ABCD"))
        self.assertEqual([g.nodes[n].last.value for n in "ABCD"], [5, 15, 30, 60])
        self.assertEqual(g.run("A"), ["left", "A"])
        self.assertEqual(self.calls[len(before):], ["add"])
        self.assertEqual([g.nodes[n].last.value for n in "ABCD"], [7, 15, 30, 60])
        self.assertEqual(g.run("C"), ["B", "C"])
        self.assertEqual(self.calls[len(before):], ["add", "multiply", "multiply"])
        self.assertEqual([g.nodes[n].last.value for n in "ABCD"], [7, 21, 42, 60])
        self.assertTrue(g.dirty("D"))
        self.assertFalse(g.dirty("C"))
        print("  branch: edit=0 calls; Run A -> left,A; Run C -> B,C; D=60 stale")

    def test_target_prepares_stale_ancestors(self):
        g = self.branch()
        g.edit("left", 10)
        self.assertEqual(g.run("C"), ["left", "A", "B", "C"])
        self.assertEqual(g.nodes["C"].last.value, 78)
        self.assertEqual(g.nodes["D"].last.value, 60)
        self.assertTrue(g.dirty("D"))

    def test_equal_result_different_semantics_and_version(self):
        g = self.branch()
        token = g.nodes["A"].last.token
        self.assertEqual(g.run("A"), ["A"])
        self.assertEqual(g.nodes["A"].last.token, token)
        self.assertFalse(any(g.dirty(n) for n in "ABCD"))
        # Same sum, different inputs => actual computation signature changed.
        g.edit("left", 1)
        g.edit("right", 4)
        g.run("A")
        self.assertEqual(g.nodes["A"].last.value, 5)
        self.assertNotEqual(g.nodes["A"].last.token, token)
        self.assertTrue(all(g.dirty(n) for n in "BCD"))
        g.run("C")
        g.run("D")
        token = g.nodes["A"].last.token
        g.nodes["A"].op = replace(g.nodes["A"].op, version="2")
        g.run("A")
        self.assertEqual(g.nodes["A"].last.value, 5)
        self.assertNotEqual(g.nodes["A"].last.token, token)
        self.assertTrue(g.dirty("C"))

    def test_same_output_changed_config_constant(self):
        g = Graph()
        g.constant("zero", 0)
        sub = wrap(self.defs["multiply"])
        g.operation("M", sub)
        g.operation("downstream", wrap(self.defs["multiply"]))
        g.link("zero", "M", "x")
        g.link("M", "downstream", "x")
        g.run("downstream")
        token = g.nodes["M"].last.token
        before = len(self.calls)
        sub.edit("factor", 9)
        self.assertEqual(len(self.calls), before)
        self.assertTrue(g.dirty("downstream"))
        g.run("M")
        self.assertEqual(g.nodes["M"].last.value, 0)
        self.assertNotEqual(g.nodes["M"].last.token, token)
        self.assertTrue(g.dirty("downstream"))

    def test_validation_cycle_missing_input_wrong_type(self):
        g = Graph()
        g.operation("a", self.defs["add"])
        g.operation("b", self.defs["add"])
        g.constant("str", "no")
        with self.assertRaises(TypeError):
            g.link("str", "a", "left")
        g.link("a", "b", "left")
        with self.assertRaises(CycleError):
            g.link("b", "a", "left")
        self.assertEqual(g.nodes["a"].links, {})
        with self.assertRaises(ValueError):
            g.run("a")
        self.assertEqual(self.calls, [])
        self.assertIsNone(g.nodes["a"].last)

    def test_named_ports_and_deterministic_topology(self):
        @self.node()
        def digits(tens: int, ones: int) -> int:
            return 10 * tens + ones
        g = Graph()
        g.constant("first", 2)
        g.constant("second", 3)
        g.operation("digits", self.defs["digits"])
        g.link("second", "digits", "ones")
        g.link("first", "digits", "tens")  # reverse order, noncommutative result
        self.assertEqual(g.run("digits"), ["first", "second", "digits"])
        self.assertEqual(g.nodes["digits"].last.value, 23)
        self.assertEqual(g.order("digits"), ("first", "second", "digits"))
        self.assertEqual(g.order("digits"), g.order("digits"))

    def test_automatic_wrap_and_authored_compound_share_subgraph(self):
        wrapper = wrap(self.defs["multiply"])
        other = wrap(self.defs["multiply"])
        self.assertTrue(wrapper.folded)
        self.assertEqual(wrapper.ports, {"x": int})
        self.assertNotIn("bias", wrapper.controls)
        self.assertNotIn("bias", wrapper.graph.nodes["raw"].ports)
        inner_const, raw, port = wrapper.controls["factor"]
        self.assertEqual(wrapper.graph.nodes[raw].links[port], inner_const)

        # Author a different compound, containing the automatic wrapper and Add.
        inside = Graph()
        inside.boundary("x", int)
        inside.constant("offset", 1)
        inside.operation("wrapped_multiply", wrapper)
        inside.operation("sum", self.defs["add"])
        inside.link("x", "wrapped_multiply", "x")
        inside.link("wrapped_multiply", "sum", "left")
        inside.link("offset", "sum", "right")
        compound = Subgraph(inside, {"x": "x"}, "sum",
                            {"offset": ("offset", "sum", "right")})
        self.assertIs(type(compound), type(wrapper))
        outer = Graph()
        outer.constant("x", 2)
        outer.operation("compound", compound)
        outer.link("x", "compound", "x")
        outer.run("compound")
        self.assertEqual(outer.nodes["compound"].last.value, 7)
        before = len(self.calls)
        wrapper.folded = False
        compound.folded = False
        self.assertFalse(outer.dirty("compound"))
        wrapper.edit("factor", 4)
        self.assertEqual(wrapper.graph.nodes[inner_const].pending, 4)
        wrapper.graph.edit(inner_const, 5)  # expanded edit is the same storage
        compound.edit("offset", 2)
        self.assertEqual(inside.nodes["offset"].pending, 2)
        self.assertEqual(other.graph.nodes[inner_const].pending, 3)
        self.assertEqual(len(self.calls), before)
        self.assertTrue(outer.dirty("compound"))
        self.assertEqual(outer.nodes["compound"].last.value, 7)
        outer.run("compound")
        self.assertEqual(outer.nodes["compound"].last.value, 12)
        print("  one Subgraph type: folded control/internal Constant -> nested compound = 12")

    def test_connection_driven_parameter_and_restore(self):
        sub = wrap(self.defs["multiply"])
        g = Graph()
        g.constant("x", 2)
        g.constant("external", 7)
        g.operation("m", sub)
        g.link("x", "m", "x")
        g.run("m")
        before = len(self.calls)
        sub.expose("factor")
        g.link("external", "m", "factor")
        self.assertFalse(sub.active("factor"))
        with self.assertRaises(ValueError):
            sub.edit("factor", 10)
        self.assertEqual(len(self.calls), before)
        g.run("m")
        self.assertEqual(g.nodes["m"].last.value, 14)
        del g.nodes["m"].links["factor"]
        sub.restore("factor")
        self.assertTrue(sub.active("factor"))
        g.run("m")
        self.assertEqual(g.nodes["m"].last.value, 6)
        sub.expose("factor")
        g.link("external", "m", "factor")
        g.run("m")
        self.assertEqual(g.nodes["m"].last.value, 14)

    def test_failed_output_preserves_previous_and_none_is_result(self):
        @self.node()
        def guarded(x: int) -> int:
            self.calls.append("guarded")
            if x < 0:
                raise ValueError("synthetic failure")
            if x == 0:
                return "wrong"
            return x
        @self.node()
        def returns_none(x: int) -> type(None):
            return None
        g = Graph()
        g.constant("x", 2)
        g.operation("guarded", self.defs["guarded"])
        g.operation("none", self.defs["returns_none"])
        g.link("x", "guarded", "x")
        g.link("x", "none", "x")
        self.assertIsNone(g.nodes["none"].last)
        g.run("none")
        self.assertIsNone(g.nodes["none"].last.value)
        g.run("guarded")
        saved = g.nodes["guarded"].last
        for value, error in [(0, TypeError), (-1, ValueError)]:
            g.edit("x", value)
            with self.assertRaises(error):
                g.run("guarded")
            self.assertIs(g.nodes["guarded"].last, saved)
            self.assertIsNotNone(g.nodes["guarded"].error)

    def test_stop_while_noninterruptible_callback_runs(self):
        entered, released = Event(), Event()
        blocking = [False]
        @self.node()
        def slow(x: int) -> int:
            if blocking[0]:
                entered.set()
                if not released.wait(5):
                    raise TimeoutError("test synchronization")
            return x + 1
        g = Graph()
        g.constant("x", 1)
        g.operation("slow", self.defs["slow"])
        g.operation("after", wrap(self.defs["multiply"]))
        g.link("x", "slow", "x")
        g.link("slow", "after", "x")
        g.run("after")
        prior = (g.nodes["slow"].last, g.nodes["after"].last)
        g.edit("x", 5)
        blocking[0] = True
        token, errors = Stop(), []
        def run():
            try:
                g.run("after", token)
            except Exception as e:
                errors.append(e)
        thread = Thread(target=run)
        thread.start()
        try:
            self.assertTrue(entered.wait(5))
            token.request()
            self.assertTrue(thread.is_alive())  # not pretending the callback was killed
        finally:
            released.set()
            thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], Stopped)
        self.assertIs(g.nodes["slow"].last, prior[0])
        self.assertIs(g.nodes["after"].last, prior[1])
        self.assertEqual(g.nodes["x"].last.value, 5)  # earlier commits not rolled back
        print("  stop: callback stayed alive until release; late result blocked; downstream not run")

    def test_foreach_reuses_subgraph_order_and_atomic_group(self):
        @self.node()
        def guarded(x: int) -> int:
            self.calls.append(x)
            if x < 0:
                raise ValueError("iteration failed")
            return x * 2
        body = Graph()
        body.boundary("x", int)
        body.operation("guarded", self.defs["guarded"])
        body.link("x", "guarded", "x")
        g = Graph()
        g.constant("items", (3, 1, 2))
        loop = ForEach(Subgraph(body, {"x": "x"}, "guarded"))
        g.operation("loop", loop)
        g.link("items", "loop", "group")
        g.run("loop")
        self.assertEqual(g.nodes["loop"].last.value, (6, 2, 4))
        self.assertEqual(self.calls, [3, 1, 2])
        good = g.nodes["loop"].last
        g.edit("items", (7, -1, 9))
        with self.assertRaises(ValueError):
            g.run("loop")
        self.assertIs(g.nodes["loop"].last, good)
        self.assertEqual(self.calls, [3, 1, 2, 7, -1])
        g.edit("items", ())
        g.run("loop")
        self.assertEqual(g.nodes["loop"].last.value, ())

    def test_wave_data_only_restore_then_compute_in_new_process(self):
        @self.node()
        def make_wave(x: int) -> Wave:
            self.calls.append("producer")
            return Wave(np.array([x, x + 2], dtype=np.float64),
                        np.array([0.0, 0.1]), 10.0, "mV")
        g = Graph()
        g.constant("x", 2)
        g.operation("producer", self.defs["make_wave"])
        g.link("x", "producer", "x")
        g.run("producer")
        self.assertEqual(self.calls, ["producer"])
        with TemporaryDirectory() as directory:
            path = Path(directory) / "wave.npz"
            save_wave(path, g.nodes["producer"].last.value)
            with np.load(path, allow_pickle=False) as fields:
                self.assertEqual(set(fields.files),
                    {"format_version", "type", "signal", "time", "rate", "unit"})
            restored = load_wave(path)
            self.assertEqual(content(restored), content(g.nodes["producer"].last.value))
            self.assertFalse(restored.signal.flags.writeable)
            self.assertFalse(np.shares_memory(restored.signal, g.nodes["producer"].last.value.signal))
            self.assertEqual(self.calls, ["producer"])
            # New interpreter imports only the probe and defines a NEW downstream node.
            # It cannot import the original producer (a local test function).
            code = """
import sys
from probe import Graph, Wave, load_wave, registry
g = Graph()
g.source("imported", load_wave(sys.argv[1]))
assert not g.dirty("imported")
node, defs = registry()
calls = []
@node()
def mean(w: Wave) -> float:
    calls.append("mean")
    return float(w.signal.mean())
assert list(defs) == ["mean"] and not calls
g.operation("mean", defs["mean"])
g.link("imported", "mean", "w")
assert g.run("mean") == ["mean"]
assert g.nodes["mean"].last.value == 3.0
assert calls == ["mean"]
print("fresh process: imported source ready, mean=3.0, producer not registered")
"""
            completed = subprocess.run([sys.executable, "-B", "-c", code, str(path)],
                cwd=Path(__file__).parent, capture_output=True, text=True, check=True)
            print(" ", completed.stdout.strip())

    def test_scientific_group_through_same_subgraph(self):
        @self.node()
        def mean(w: Wave) -> float:
            self.calls.append(w.unit)
            return float(w.signal.mean())
        time = np.array([0.0, 0.1])
        wave1 = Wave(np.array([1.0, 3.0]), time, 10.0, "mV")
        wave2 = Wave(np.array([5.0, 7.0]), time, 10.0, "mV")
        body = Graph()
        body.boundary("w", Wave)
        body.operation("mean", self.defs["mean"])
        body.link("w", "mean", "w")
        g = Graph()
        g.constant("waves", (wave2, wave1))
        g.operation("each", ForEach(Subgraph(body, {"w": "w"}, "mean")))
        g.link("waves", "each", "group")
        g.run("each")
        self.assertEqual(g.nodes["each"].last.value, (6.0, 2.0))
        prior = g.nodes["each"].last
        g.edit("waves", (wave1, 1))
        with self.assertRaises(TypeError):
            g.run("each")
        self.assertIs(g.nodes["each"].last, prior)

    def test_stop_inside_loop_does_not_publish_partial_collection(self):
        token = Stop()
        should_stop = [False]
        @self.node()
        def work(x: int) -> int:
            self.calls.append(x)
            if should_stop[0] and x == 2:
                token.request()
            return x * 10
        body = Graph()
        body.boundary("x", int)
        body.operation("work", self.defs["work"])
        body.link("x", "work", "x")
        g = Graph()
        g.constant("items", (4, 5))
        g.operation("each", ForEach(Subgraph(body, {"x": "x"}, "work")))
        g.link("items", "each", "group")
        g.run("each")
        prior = g.nodes["each"].last
        should_stop[0] = True
        g.edit("items", (1, 2, 3))
        with self.assertRaises(Stopped):
            g.run("each", token)
        self.assertIs(g.nodes["each"].last, prior)
        self.assertEqual(self.calls, [4, 5, 1, 2])

    def test_read_only_array_branch_and_content_signature(self):
        @self.node()
        def mutate(a: np.ndarray) -> np.ndarray:
            a[0] = 100  # a normal accidental in-place write must fail
            return a
        @self.node()
        def doubled(a: np.ndarray) -> np.ndarray:
            return a * 2
        g = Graph()
        g.source("source", np.array([1, 2], dtype=np.int32))
        g.operation("mutate", self.defs["mutate"])
        g.operation("doubled", self.defs["doubled"])
        g.link("source", "mutate", "a")
        g.link("source", "doubled", "a")
        with self.assertRaises(ValueError):
            g.run("mutate")
        g.run("doubled")
        np.testing.assert_array_equal(g.nodes["source"].last.value, [1, 2])
        np.testing.assert_array_equal(g.nodes["doubled"].last.value, [2, 4])
        self.assertNotEqual(content(np.array([1], dtype=np.int32)),
                            content(np.array([1], dtype=np.int64)))
        self.assertNotEqual(content(np.array([1])), content(np.array([[1]])))


if __name__ == "__main__":
    unittest.main(verbosity=2)
