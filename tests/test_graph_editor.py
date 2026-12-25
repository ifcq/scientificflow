"""Transport-independent Session 05 editor commands and worker integration."""
import json
from threading import Event
import unittest

from scientificflow.function_library import Fixed, FunctionLibrary
from scientificflow.graph_editor import BoardEditor
from scientificflow.graph_runtime import GraphBusyError, GraphValidationError


class BoardEditorTests(unittest.TestCase):
    def setUp(self):
        self.lib = FunctionLibrary()
        self.calls = []

        @self.lib.node(id="source", name="Integer Input", category="Basic")
        def source(value: int = 2) -> int:
            self.calls.append("source")
            return value

        @self.lib.node(id="offset", name="Offset", category="Math")
        def offset(value: int, amount: int = 3) -> int:
            self.calls.append("offset")
            return value + amount

        @self.lib.node(id="scale", name="Scale", category="Math", inputs={"bias": Fixed()})
        def scale(value: int, factor: int = 4, bias: int = 0) -> int:
            self.calls.append("scale")
            return value * factor + bias

        @self.lib.node(id="text", name="Text Input", category="Basic")
        def text(value: str = "hello") -> str:
            self.calls.append("text")
            return value

        self.editor = BoardEditor(self.lib)

    def node(self, node_id):
        return next(n for n in self.editor.view()["nodes"] if n["id"] == node_id)

    def place_chain(self):
        a = self.editor.place("source", 50, 80)
        b = self.editor.place("offset", 300, 80)
        c = self.editor.place("scale", 550, 80)
        self.editor.connect(a, "result", b, "value")
        self.editor.connect(b, "result", c, "value")
        return a, b, c

    def test_real_three_node_graph_with_parameter_and_layout_edits(self):
        a, b, c = self.place_chain()
        self.editor.move(b, 330, 120)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.node(b)["x"], 330)
        self.assertIsNone(self.node(c)["results"])
        self.editor.run(c)
        self.editor.wait(5)
        self.assertEqual(self.calls, ["source", "offset", "scale"])
        self.assertEqual(self.node(c)["results"], {"result": "20"})
        self.assertFalse(self.node(c)["state"]["dirty"])
        self.assertEqual(self.editor.view()["report"]["executed"], (a, b, c))
        self.editor.set_parameter(a, "value", "7")
        self.assertEqual(self.calls, ["source", "offset", "scale"])
        self.assertTrue(self.node(c)["state"]["dirty"])
        self.assertEqual(self.node(c)["results"], {"result": "20"})
        self.editor.run(c)
        self.editor.wait(5)
        self.assertEqual(self.node(c)["results"], {"result": "40"})
        self.assertEqual(self.calls, ["source", "offset", "scale"] * 2)
        # Serialization reflects results only, no analysis objects or functions.
        json.dumps(self.editor.view(), allow_nan=False)

    def test_invalid_edges_and_connected_parameter_policy(self):
        a, b, c = self.place_chain()
        t = self.editor.place("text", 50, 300)
        before = self.editor.view()["connections"]
        with self.assertRaisesRegex(GraphValidationError, "incompatible"):
            self.editor.connect(t, "result", b, "amount")
        with self.assertRaisesRegex(GraphValidationError, "cycle"):
            self.editor.connect(c, "result", a, "value")
        self.assertEqual(self.editor.view()["connections"], before)
        self.editor.connect(a, "result", b, "amount")
        param = next(p for p in self.node(b)["parameters"] if p["name"] == "amount")
        self.assertFalse(param["editable"])
        self.assertTrue(param["connected"])
        with self.assertRaises(GraphValidationError):
            self.editor.set_parameter(b, "amount", "5")
        self.editor.disconnect(b, "amount")
        param = next(p for p in self.node(b)["parameters"] if p["name"] == "amount")
        self.assertEqual(param["value"], "3")
        self.assertTrue(param["editable"])
        self.assertEqual(self.calls, [])

    def test_metadata_scalar_strictness_and_atomic_structure(self):
        definitions = {d["id"]: d for d in self.editor.functions_view()}
        self.assertEqual([p["id"] for p in definitions["scale"]["inputs"]], ["value", "factor"])
        self.assertEqual(definitions["scale"]["parameters"][-1]["kind"], "fixed")
        with self.assertRaises(GraphValidationError):
            self.editor.place("source", float("nan"), 80)
        with self.assertRaises(GraphValidationError):
            self.editor.place("unregistered", 0, 0)
        a = self.editor.place("source", 0, 0)
        for value in ("2.5", True, "not a number"):
            with self.assertRaises(GraphValidationError):
                self.editor.set_parameter(a, "value", value)
        self.assertEqual(self.node(a)["parameters"][0]["value"], "2")
        self.editor.set_parameter(a, "value", "9007199254740993")
        self.editor.run(a)
        self.editor.wait(5)
        self.assertEqual(self.node(a)["results"]["result"], "9007199254740993")
        self.editor.remove(a)
        self.assertEqual(self.editor.view()["nodes"], [])

    def test_incomplete_plan_is_not_executed_and_none_is_real_result(self):
        a = self.editor.place("source", 0, 0)
        b = self.editor.place("offset", 200, 0)
        with self.assertRaisesRegex(GraphValidationError, "missing Required"):
            self.editor.run(None)
        self.assertEqual(self.calls, [])

        @self.lib.node(id="none")
        def none() -> None:
            self.calls.append("none")
            return None

        n = self.editor.place("none", 0, 200)
        self.assertIsNone(self.node(n)["results"])
        self.editor.run(n)
        self.editor.wait(5)
        self.assertEqual(self.node(n)["results"], {"result": "None"})
        self.assertTrue(self.node(n)["state"]["has_result"])
        self.assertIsNone(self.node(a)["results"])
        self.assertIsNone(self.node(b)["results"])

    def test_async_start_pins_parameters_stop_and_poll_while_running(self):
        entered, release = Event(), Event()

        @self.lib.node(id="slow")
        def slow(value: int = 3) -> int:
            entered.set()
            if not release.wait(5):
                raise TimeoutError()
            self.calls.append(("slow", value))
            return value

        a = self.editor.place("slow", 0, 0)
        self.editor.run(a)
        try:
            self.assertTrue(entered.wait(3))
            self.assertTrue(self.editor.view()["active"])
            self.assertTrue(self.node(a)["state"]["running"])
            with self.assertRaises(GraphBusyError):
                self.editor.place("source", 300, 0)
            with self.assertRaises(GraphBusyError):
                self.editor.run(a)
            with self.assertRaises(GraphBusyError):
                self.editor.set_parameter(a, "value", "9")
            self.assertFalse(self.node(a)["parameters"][0]["editable"])
            self.assertTrue(self.editor.stop())
            self.assertTrue(self.editor.view()["stop_requested"])
        finally:
            release.set()
            self.editor.wait(5)
        self.assertEqual(self.calls, [("slow", 3)])
        self.assertIsNone(self.node(a)["results"])
        self.assertEqual(self.editor.view()["report"]["outcome"], "cancelled")
        self.editor.set_parameter(a, "value", "9")
        self.editor.run(a)
        self.editor.wait(5)
        self.assertEqual(self.node(a)["results"], {"result": "9"})

    def test_json_command_whitelist_and_typed_controls(self):
        a = self.editor.command("place", {"definition_id": "source", "x": 0, "y": 0})
        node_id = a["created"]
        self.assertEqual(a["view"]["nodes"][0]["id"], node_id)
        for action, payload in (
            ("eval", {"code": "1+2"}),
            ("run", {}),
            ("run", {"target": False}),
            ("remove", {"node_id": [node_id]}),
            ("move", {"node_id": node_id, "x": 0, "y": 0, "extra": True}),
        ):
            with self.subTest(action=action), self.assertRaises(GraphValidationError):
                self.editor.command(action, payload)
        self.assertEqual(self.calls, [])
        self.editor.command("parameter", {"node_id": node_id, "name": "value", "text": "12"})
        self.editor.command("run", {"target": node_id})
        self.editor.wait(5)
        self.assertEqual(self.node(node_id)["results"], {"result": "12"})
        self.assertEqual(self.calls, ["source"])

    def test_polling_does_not_copy_custom_data_or_call_repr(self):
        copies = []

        class Data:
            def __init__(self, value):
                self.value = value

            def __repr__(self):
                raise AssertionError("custom repr must not be called for a UI summary")

        def copier(value):
            copies.append(value.value)
            return Data(value.value)

        self.lib.types.register(Data, "test.Data", copier=copier,
                                fingerprinter=lambda d: str(d.value).encode("ascii"))

        @self.lib.node(id="custom")
        def custom() -> Data:
            self.calls.append("custom")
            return Data(4)

        a = self.editor.place("custom", 0, 0)
        self.editor.run(a)
        self.editor.wait(5)
        before = list(copies)
        for _ in range(4):
            self.assertEqual(self.node(a)["results"], {"result": "test.Data"})
        self.assertEqual(copies, before)
        self.assertEqual(self.calls, ["custom"])


if __name__ == "__main__":
    unittest.main()
