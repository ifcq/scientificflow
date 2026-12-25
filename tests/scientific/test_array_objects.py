"""Real NumPy array result data-only codec and execution integration."""
import io
import json
import unittest
import zipfile

import numpy as np

from scientificflow.function_library import FunctionLibrary
from scientificflow.graph_editor import BoardEditor
from scientificflow.object_system import Group, TypeRegistry
from scientificflow.result_objects import (
    FORMAT, VERSION, ObjectFormatError, dumps_object, loads_object, preview_value,
)


def array_package(raw):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("object.json", json.dumps({
            "format": FORMAT, "version": VERSION, "type": ["numpy.ndarray"], "data": 0,
        }))
        archive.writestr("arrays/0.npy", raw)
    return output.getvalue()


class ArrayObjectTests(unittest.TestCase):
    def setUp(self):
        self.types = TypeRegistry()
        self.spec = self.types.register_numpy()

    def test_dtype_shape_contents_and_readonly_roundtrip(self):
        values = [
            np.arange(30, dtype=">i4").reshape(5, 6)[:, ::2],
            np.array([-0., np.nan, np.inf], dtype=np.float64),
            np.asfortranarray(np.arange(20).reshape(5, 4)),
            np.empty((0, 3), dtype=np.float32), np.array(42),
            np.array(["你好", "x"], dtype="U4"),
            np.array([1 + 2j, 3 - 4j]),
            np.arange(4).astype("datetime64[ns]"),
            np.arange(20, dtype=np.int64)[::-2],
        ]
        for value in values:
            with self.subTest(dtype=value.dtype, shape=value.shape):
                data = dumps_object(self.spec, value)
                spec, restored = loads_object(data)
                self.assertEqual(spec, self.spec)
                self.assertEqual(restored.dtype, value.dtype)
                self.assertEqual(restored.shape, value.shape)
                self.assertEqual(spec.fingerprint(restored), self.spec.fingerprint(value))
                self.assertFalse(restored.flags.writeable)
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    self.assertEqual(archive.namelist(), ["object.json", "arrays/0.npy"])
                    standard = io.BytesIO()
                    np.save(standard, value, allow_pickle=False)
                    self.assertEqual(archive.read("arrays/0.npy"), standard.getvalue())
                    # Independently readable by standard NumPy.
                    np.testing.assert_array_equal(np.load(io.BytesIO(archive.read("arrays/0.npy")),
                                                         allow_pickle=False), value)

    def test_nested_group_and_bounded_preview(self):
        spec = self.types.resolve(Group[np.ndarray])
        large = np.arange(200_000).reshape(400, 500)
        value = Group("numpy.ndarray", (large, np.arange(4)))
        restored_spec, restored = loads_object(dumps_object(spec, value))
        self.assertEqual(spec.fingerprint(value), restored_spec.fingerprint(restored))
        preview = preview_value(restored_spec, restored, (0,))
        self.assertEqual(preview["shape"], [400, 500])
        self.assertEqual(len(preview["rows"]), 8)
        self.assertEqual(len(preview["rows"][0]), 8)
        self.assertEqual(preview["rows"][1][0], "500")
        self.assertTrue(preview["truncated"])
        self.assertLess(len(json.dumps(preview)), 2000)

    def test_unsafe_npy_headers_and_truncated_payload_rejected(self):
        buf = io.BytesIO()
        np.save(buf, np.array([{"untrusted": "pickle"}], dtype=object), allow_pickle=True)
        with self.assertRaises(ObjectFormatError):
            loads_object(array_package(buf.getvalue()))
        buf = io.BytesIO()
        np.lib.format.write_array_header_1_0(buf, {"descr": "<f8", "fortran_order": False,
                                                 "shape": (2**40,)})
        with self.assertRaises(ObjectFormatError):
            loads_object(array_package(buf.getvalue()))
        buf = io.BytesIO()
        np.save(buf, np.arange(8), allow_pickle=False)
        for raw in (buf.getvalue()[:-1], buf.getvalue() + b"extra", b"broken"):
            with self.assertRaises(ObjectFormatError):
                loads_object(array_package(raw))
        with self.assertRaises(ObjectFormatError):
            dumps_object(self.spec, np.array([(1, 2.)], dtype=[("a", "i4"), ("b", "f8")]))

    def test_imported_array_downstream_without_producer(self):
        calls = []
        lib = FunctionLibrary(self.types)

        @lib.node(id="producer")
        def producer() -> np.ndarray:
            calls.append("producer")
            return np.arange(20).reshape(4, 5)

        board = BoardEditor(lib)
        node = board.place("producer", 0, 0)
        board.graph.run_node(node)
        board.graph.preview_result(node, "result")
        copy = board.copy_result(node, "result", 10, 10)
        data = board.graph.export_result(copy, "result")
        self.assertEqual(calls, ["producer"])

        isolated = FunctionLibrary()
        isolated.types.register_numpy()

        @isolated.node(id="sum")
        def sum_array(array: np.ndarray) -> int:
            calls.append("sum")
            # Even forcibly enabling writes changes only this detached input.
            array.setflags(write=True)
            result = int(array.sum())
            array[0, 0] = 9999
            return result

        editor = BoardEditor(isolated)
        restored = editor.import_object(data, 0, 0)["created"]
        target = editor.place("sum", 50, 50)
        editor.connect(restored, "result", target, "array")
        self.assertEqual(calls, ["producer"])
        self.assertLess(len(json.dumps(editor.view())), 3000)
        self.assertEqual(editor.graph.run_node(target).executed, (target,))
        self.assertEqual(editor.graph.last_result(target), {"result": 190})
        self.assertEqual(editor.graph.last_result(restored)["result"][0, 0], 0)
        self.assertEqual(calls, ["producer", "sum"])


if __name__ == "__main__":
    unittest.main()
