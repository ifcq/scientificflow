"""Independent result inspection, copying, safe data-only round trip."""
from dataclasses import dataclass
import io
import json
import struct
import subprocess
import sys
import unittest
import zipfile

from scientificflow.function_library import FunctionLibrary
from scientificflow.graph_editor import BoardEditor
from scientificflow.graph_runtime import Graph, GraphValidationError
from scientificflow.object_system import FileObject, Group, TypeRegistry
from scientificflow.result_objects import (
    FORMAT, VERSION, ObjectFormatError, dumps_object, loads_object, preview_value,
)


def package(manifest, *, members=(), compression=zipfile.ZIP_STORED):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=compression) as z:
        z.writestr("object.json", manifest if isinstance(manifest, str) else json.dumps(manifest))
        for name, data in members:
            z.writestr(name, data)
    return out.getvalue()


class ResultObjectTests(unittest.TestCase):
    def setUp(self):
        self.types = TypeRegistry()

    def test_scalar_and_nested_roundtrip_exact_content(self):
        nan = struct.unpack(">d", bytes.fromhex("7ff8000000000042"))[0]
        cases = [
            (int, -(2 ** 30_000)), (float, -0.0), (float, nan),
            (float, float("inf")), (bool, True), (str, "你好\n<not HTML>\ud800"),
            (type(None), None), (int | None, None), (int | None, 12),
            (FileObject, FileObject("nonexistent/never-read.csv")),
            (list[int], []), (Group[int], Group("int", ())),
            (tuple[Group[list[int]], str, float | None],
             (Group("list[int]", ([1, 2], [], [3])), "text", None)),
        ]
        for annotation, value in cases:
            with self.subTest(type=str(annotation)):
                spec = self.types.resolve(annotation)
                data = dumps_object(spec, value)
                restored, result = loads_object(data)
                self.assertEqual(spec, restored)
                self.assertEqual(spec.fingerprint(value), restored.fingerprint(result))
                self.assertEqual(dumps_object(restored, result), data)
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    self.assertEqual(archive.namelist(), ["object.json"])
                    self.assertEqual(archive.getinfo("object.json").date_time, (1980, 1, 1, 0, 0, 0))
                    self.assertEqual(set(json.loads(archive.read("object.json"))),
                                     {"format", "version", "type", "data"})

    def test_bounded_member_navigation_and_unknown_no_repr(self):
        spec = self.types.resolve(Group[list[int]])
        group = Group("list[int]", tuple([i] for i in range(75)))
        data = preview_value(spec, group)
        self.assertEqual(data["count"], 75)
        self.assertEqual(len(data["members"]), 32)
        self.assertEqual(preview_value(spec, group, offset=64)["members"][-1]["index"], 74)
        self.assertEqual(preview_value(spec, group, (74, 0))["text"], "74")
        with self.assertRaises(ObjectFormatError):
            preview_value(spec, group, (75,))
        text = preview_value(self.types.resolve(str), "x" * 10000)
        self.assertTrue(text["truncated"])
        self.assertEqual(text["length"], 10000)
        self.assertLessEqual(len(text["text"]), 2049)

        @dataclass
        class Unknown:
            data: int
            def __repr__(self):
                raise AssertionError("arbitrary repr must not be called")

        custom = self.types.register(Unknown, "custom.Unknown")
        self.assertEqual(preview_value(custom, Unknown(1))["kind"], "unknown")
        with self.assertRaises(ObjectFormatError):
            dumps_object(custom, Unknown(1))

    def test_reject_malformed_or_nonstandard_archives(self):
        good = {"format": FORMAT, "version": VERSION, "type": ["int"], "data": "0x1"}
        bad = [
            b"not an archive", package({**good, "producer": "algorithm"}),
            package({**good, "version": True}), package({**good, "data": 1}),
            package({**good, "type": ["evil.module.Class"]}),
            package({**good, "type": ["list"], "data": []}),
            package(good, members=[("../outside.txt", b"do not write")]),
            package(good, members=[("arrays/0.npy", b"orphan")]),
            package(good, compression=zipfile.ZIP_DEFLATED),
            package('{"format":"x","format":"y"}'),
            package({**good, "type": ["tuple", ["int"]], "data": []}),
        ]
        for data in bad:
            with self.subTest(length=len(data)), self.assertRaises(ObjectFormatError):
                loads_object(data)
        valid = dumps_object(self.types.resolve(int), 3)
        with self.assertRaises(ObjectFormatError):
            loads_object(valid[:-8])

    def test_latest_success_none_and_copy_restore_zero_calls(self):
        lib = FunctionLibrary()
        calls = []

        @lib.node(id="original", outputs=("items", "maybe"))
        def original(value: int = 3) -> tuple[list[int], None]:
            calls.append(value)
            if value < 0:
                raise ValueError("failure")
            return [value], None

        graph = Graph()
        graph.add_node("original", lib.get("original"))
        self.assertIsNone(graph.last_result("original"))
        with self.assertRaises(GraphValidationError):
            graph.preview_result("original", "maybe")
        with self.assertRaises(GraphValidationError):
            graph.copy_output("original", "items", "invalid")
        graph.run_node("original")
        self.assertEqual(graph.preview_result("original", "maybe")["text"], "None")
        graph.set_parameter("original", "value", -1)
        self.assertTrue(graph.preview_result("original", "items")["old"])
        graph.run_node("original")
        self.assertEqual(calls, [3, -1])
        self.assertEqual(graph.preview_result("original", "items", (0,))["text"], "3")
        graph.copy_output("original", "items", "copy")
        graph.copy_output("original", "maybe", "copy-none")
        encoded = graph.export_result("original", "items")
        with zipfile.ZipFile(io.BytesIO(encoded)) as archive:
            self.assertNotIn(b"original", archive.read("object.json"))
        graph.remove_node("original")
        self.assertEqual(graph.run_node("copy").skipped, ("copy",))
        self.assertEqual(graph.run_all().executed, ())
        self.assertEqual(graph.last_result("copy-none"), {"result": None})
        self.assertEqual(calls, [3, -1])
        new_editor = BoardEditor(FunctionLibrary())  # original unavailable
        imported = new_editor.import_object(encoded, 10, 30)["created"]
        self.assertEqual(new_editor.graph.last_result(imported), {"result": [3]})
        self.assertTrue(new_editor.view()["nodes"][0]["source"])
        self.assertFalse(new_editor.graph.state(imported).dirty)
        self.assertEqual(calls, [3, -1])

    def test_source_branches_are_independent_and_only_explicit_run_calls(self):
        lib = FunctionLibrary()
        calls = []

        @lib.node(id="mutating")
        def mutating(items: list[int]) -> int:
            calls.append("mutating")
            items[0] = 900
            return items[0]

        @lib.node(id="reader")
        def reader(items: list[int]) -> int:
            calls.append("reader")
            return items[0]

        graph = Graph()
        spec = lib.types.resolve(list[int])
        original = [1, 2]
        graph.add_source("source", spec, original)
        original[0] = 5
        graph.copy_output("source", "result", "copy")
        graph.add_node("branch1", lib.get("mutating"))
        graph.add_node("branch2", lib.get("reader"))
        graph.connect("source", "result", "branch1", "items")
        graph.connect("copy", "result", "branch2", "items")
        graph.last_result("source")["result"][0] = 8
        self.assertEqual(calls, [])
        report = graph.run_all()
        self.assertEqual(report.executed, ("branch1", "branch2"))
        self.assertEqual(report.skipped, ("source", "copy"))
        self.assertEqual(graph.last_result("branch2"), {"result": 1})
        self.assertEqual(graph.last_result("source"), {"result": [1, 2]})
        self.assertEqual(graph.last_result("copy"), {"result": [1, 2]})
        self.assertEqual(calls, ["mutating", "reader"])
        with self.assertRaises(GraphValidationError):
            graph.replace_definition("source", lib.get("reader"))

    def test_bad_import_is_atomic(self):
        editor = BoardEditor(FunctionLibrary())
        with self.assertRaises(ObjectFormatError):
            editor.import_object(b"bad", 10, 20)
        self.assertEqual(editor.view()["nodes"], [])
        data = dumps_object(self.types.resolve(str), "hello")
        with self.assertRaises(GraphValidationError):
            editor.import_object(data, float("nan"), 20)
        self.assertEqual(editor.import_object(data, 0, 0)["created"], "n1")

    def test_restore_in_fresh_process_with_no_original_function(self):
        calls = []
        lib = FunctionLibrary()

        @lib.node(id="never_in_child")
        def producer() -> list[int]:
            calls.append("producer")
            return [5, 2, 8]

        graph = Graph()
        graph.add_node("original", lib.get("never_in_child"))
        graph.run_node("original")
        data = graph.export_result("original", "result")
        child = subprocess.run(
            [sys.executable, "-B", "-c",
             """import sys
from scientificflow.function_library import FunctionLibrary
from scientificflow.graph_editor import BoardEditor
lib = FunctionLibrary()
assert not lib.definitions
board = BoardEditor(lib)
source = board.import_object(sys.stdin.buffer.read(), 0, 0)["created"]
assert board.graph.last_result(source) == {"result": [5, 2, 8]}
assert not board.graph.state(source).dirty
assert not board.graph.run_all().executed
calls = []
@lib.node(id="consumer")
def consumer(value: list[int]) -> int:
    calls.append("consumer")
    return sum(value)
target = board.place("consumer", 20, 20)
board.connect(source, "result", target, "value")
assert not calls
board.graph.run_node(target)
assert calls == ["consumer"]
assert board.graph.last_result(target) == {"result": 15}
print("fresh process: no producer registered, consumer=15")
"""],
            input=data, capture_output=True, timeout=10,
        )
        self.assertEqual(child.returncode, 0, child.stderr.decode(errors="replace"))
        self.assertIn(b"fresh process: no producer registered, consumer=15", child.stdout)
        self.assertEqual(calls, ["producer"])


if __name__ == "__main__":
    unittest.main()
