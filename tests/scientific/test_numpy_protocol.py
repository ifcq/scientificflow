"""Explicit optional scientific suite; requires the locked NumPy extra."""
import unittest

import numpy as np

from scientificflow.function_library import FunctionLibrary
from scientificflow.graph_runtime import Graph, invoke_node
from scientificflow.object_system import TypeDeclarationError, ValueTypeError


class NumPyProtocolTests(unittest.TestCase):
    def test_registered_arrays_are_read_only_detached_and_preserve_metadata(self):
        library = FunctionLibrary()
        with self.assertRaises(TypeDeclarationError):
            library.types.resolve(np.ndarray)
        library.types.register_numpy()
        calls = []

        @library.node(outputs=("array", "count"))
        def f(data: np.ndarray) -> tuple[np.ndarray, int]:
            calls.append(data.shape)
            with self.assertRaises(ValueError):
                data[0, 0] = 99
            return data, int(data.size)

        definition = library.definition_for(f)
        self.assertEqual(definition.inputs[0].type.id, "numpy.ndarray")
        source = np.array([[1, 2]], dtype=np.int16)
        result = invoke_node(definition.instantiate("array"), {"data": source})
        np.testing.assert_array_equal(result["array"], source)
        self.assertEqual(result["array"].dtype, source.dtype)
        self.assertEqual(result["array"].shape, source.shape)
        self.assertFalse(result["array"].flags.writeable)
        self.assertFalse(np.shares_memory(source, result["array"]))
        self.assertEqual(result["count"], 2)
        self.assertEqual(calls, [(1, 2)])
        source[0, 0] = 7
        self.assertEqual(result["array"][0, 0], 1)
        with self.assertRaises(ValueTypeError):
            invoke_node(definition.instantiate("bad"), {"data": np.array([object()], dtype=object)})
        self.assertEqual(calls, [(1, 2)])

    def test_array_content_dtype_shape_and_readonly_graph_results(self):
        library = FunctionLibrary()
        spec = library.types.register_numpy()
        calls = []
        source = [np.array([1, 2], dtype=np.int16)]

        @library.node()
        def make() -> np.ndarray:
            calls.append("make")
            return source[0]

        @library.node()
        def count(data: np.ndarray) -> int:
            calls.append("count")
            self.assertFalse(data.flags.writeable)
            return int(data.size)

        graph = Graph()
        graph.add_node("s", library.definition_for(make))
        graph.add_node("n", library.definition_for(count))
        graph.connect("s", "result", "n", "data")
        self.assertEqual(graph.run_all().executed, ("s", "n"))
        calls.clear()
        source[0] = source[0].copy()
        graph.run_node("s")
        self.assertFalse(graph.state("n").dirty)
        self.assertEqual(calls, ["make"])
        for changed in (np.array([1, 2], dtype=np.int32),
                        np.array([[1, 2]], dtype=np.int32),
                        np.array([[1, 9]], dtype=np.int32)):
            source[0] = changed
            graph.run_node("s")
            self.assertTrue(graph.state("n").dirty)
            self.assertEqual(graph.last_result("n"), {"result": 2})
            self.assertEqual(graph.run_all().executed, ("n",))
        saved = graph.last_result("s")["result"]
        self.assertFalse(saved.flags.writeable)
        source[0][0, 0] = 99
        self.assertEqual(graph.last_result("s")["result"][0, 0], 1)
        saved.setflags(write=True)
        saved[0, 0] = 555
        self.assertEqual(graph.last_result("s")["result"][0, 0], 1)
        # Same array bits (including NaN) must have stable fingerprints.
        a = np.array([np.nan, -0.0], dtype=np.float64)
        self.assertEqual(spec.fingerprint(a), spec.fingerprint(a.copy()))

    def test_structured_dtype_field_names_and_padding(self):
        spec = FunctionLibrary().types.register_numpy()
        first = np.zeros(2, dtype=np.dtype([("a", "i1"), ("b", "<i4")], align=True))
        first["a"], first["b"] = [1, 2], [3, 4]
        self.assertEqual(spec.fingerprint(first), spec.fingerprint(first.copy()))
        renamed = np.zeros(2, dtype=np.dtype([("x", "i1"), ("b", "<i4")], align=True))
        renamed["x"], renamed["b"] = [1, 2], [3, 4]
        self.assertNotEqual(spec.fingerprint(first), spec.fingerprint(renamed))
