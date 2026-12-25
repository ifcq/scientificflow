"""Data-only rendering payload, registered preview and real Python subprocess."""
import base64
from dataclasses import dataclass
from pathlib import Path
import unittest

from scientificflow.display_data import DisplayData, MAX_DISPLAY_BYTES, MAX_DISPLAY_IMAGE_BYTES
from scientificflow.function_library import FunctionLibrary
from scientificflow.graph_runtime import Graph
from scientificflow.object_system import Group, TypeRegistry
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object, loads_object, preview_value


ROOT = Path(__file__).resolve().parents[1]


class DisplayDataTests(unittest.TestCase):
    def setUp(self):
        self.types = TypeRegistry()
        self.spec = self.types.resolve(DisplayData)

    def test_json_detached_roundtrip_and_fingerprint(self):
        payload = {"name": "统计", "values": [1, 2.5, None, True], "text": "<script>example</script>"}
        value = DisplayData(payload, renderer="example.summary")
        original = value.data
        payload["values"].append(4)
        value.data["name"] = "changed"
        self.assertEqual(value.data, original)
        spec, copied = loads_object(dumps_object(self.spec, value))
        self.assertEqual(spec, self.spec)
        self.assertEqual(value, copied)
        self.assertEqual(spec.fingerprint(copied), self.spec.fingerprint(value))
        self.assertNotEqual(spec.fingerprint(value), spec.fingerprint(DisplayData(original)))
        preview = preview_value(spec, copied)
        self.assertEqual(preview["data"], original)
        self.assertEqual(preview["type"], "display")
        self.assertEqual(preview["renderer"], "example.summary")
        self.assertEqual(preview["kind"], "display")

    def test_invalid_json_and_renderer_rejected(self):
        nested = None
        for _ in range(22):
            nested = [nested]
        cyclic = []
        cyclic.append(cyclic)
        for invalid in ({1:"value"}, float("nan"), float("inf"), 2**53, object(),
                        {"x": (1,2)}, "x"*MAX_DISPLAY_BYTES, nested, cyclic, [0]*20001):
            with self.subTest(kind=type(invalid)), self.assertRaises(ValueError):
                DisplayData(invalid)
        for invalid in ("", "../unsafe", "https://example.org", "a"*81):
            with self.assertRaises(ValueError):
                DisplayData({}, renderer=invalid)

    def test_images_and_group_persistence(self):
        raw = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a/2QAAAAASUVORK5CYII=")
        image = DisplayData.image(raw)
        self.assertEqual(image.data["mime"], "image/png")
        self.assertTrue(base64.b64decode(image.data["base64"]).startswith(b"\x89PNG\r\n\x1a\n"))
        spec, result = loads_object(dumps_object(self.spec, image))
        self.assertEqual(preview_value(spec,result)["renderer"],"image")
        group = Group("display", (DisplayData({"n":1}), image))
        group_type = self.types.resolve(Group[DisplayData])
        spec, result = loads_object(dumps_object(group_type,group))
        self.assertEqual(preview_value(spec,result)["kind"],"members")
        self.assertEqual(preview_value(spec,result,(1,))["data"],image.data)
        for mime, raw in (("image/svg+xml", b"<svg/>"),("image/png", b"invalid"),
                          ("image/png", b"\x89PNG\r\n\x1a\n"+b"x"*MAX_DISPLAY_IMAGE_BYTES)):
            with self.assertRaises(ValueError):
                DisplayData.image(raw,mime)
        with self.assertRaises(ValueError):
            DisplayData({"mime":"image/png","base64":"https://example.org"},renderer="image")

    def test_registered_preview_uses_copy_and_preserves_result_on_failure(self):
        @dataclass
        class Measurement:
            values: list[int]

        lib = FunctionLibrary()
        calls = []
        should_fail = False
        def describe(value):
            value.values.append(7)
            if should_fail:
                raise ValueError("preview failure")
            return DisplayData({"values":value.values},renderer="example.summary")

        lib.types.register(Measurement, "example.measurement", preview=describe)
        @lib.node(id="measure")
        def measure() -> Measurement:
            calls.append("run")
            return Measurement([1,2])
        graph = Graph()
        graph.add_node("n1",lib.get("measure"))
        graph.run_all()
        before = graph.last_result("n1")
        preview = graph.preview_result("n1","result")
        self.assertEqual(preview["data"],{"values":[1,2,7]})
        self.assertEqual(preview["type"],"example.measurement")
        self.assertEqual(graph.last_result("n1"),before)
        should_fail = True
        self.assertEqual(graph.preview_result("n1","result")["kind"],"unknown")
        self.assertEqual(graph.last_result("n1"),before)
        self.assertEqual(calls,["run"])
        self.assertEqual(graph.run_all().executed,())

    def test_real_python_registration_and_project_result_restore_without_script(self):
        script = ROOT/"examples"/"display_nodes.py"
        manager = ProjectManager()
        loaded = manager.load_python(script,"board-1",manager.catalog()["id"])
        board = manager._board()
        for definition in loaded["loaded"]:
            board.place(definition,0,0)
        self.assertEqual(len(board.graph.run_all().executed),3)
        data = manager.export_project()
        restored = ProjectManager()
        restored.open_project(data)
        new_board = restored._board()
        for node in board.graph.node_ids:
            self.assertEqual(board.graph.preview_result(node,"result")["data"],
                             new_board.graph.preview_result(node,"result")["data"])
            self.assertTrue(new_board.view()["nodes"][int(node[1:])-1]["unavailable"])
        # A separate imported result is fully usable without its generating script.
        blob = board.graph.export_result("n1","result")
        result = restored.import_object(blob,20,20)
        preview = restored._board().graph.preview_result(result["created"],"result")
        self.assertEqual(preview["renderer"],"example.summary")
