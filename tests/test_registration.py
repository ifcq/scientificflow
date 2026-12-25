"""Session 03 contract, using real calls and small detached data values."""
from dataclasses import dataclass
import unittest
from typing import Any

from scientificflow.function_library import (
    BindingError, Configurable, Fixed, FunctionLibrary, RegistrationError, Required,
)
from scientificflow.graph_runtime import invoke_node
from scientificflow.object_system import (
    FileObject, Group, TypeDeclarationError, TypeRegistry, ValueTypeError,
)


@dataclass
class Measurement:
    samples: list[int]


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        self.lib = FunctionLibrary()
        self.calls = []

    def test_three_parameter_kinds_and_independent_instances(self):
        @self.lib.node(name="Scale", category="Math", id="test.scale", version="2",
                       inputs={"x": Required(), "factor": Configurable(unit="ratio"),
                               "bias": Fixed()})
        def scale(x: int, factor: int = 3, bias: int = 1) -> int:
            self.calls.append((x, factor, bias))
            return x * factor + bias

        definition = self.lib.get("test.scale")
        self.assertIs(definition.function, scale)
        self.assertEqual(definition.version, "2")
        self.assertEqual([(p.id, p.type.id) for p in definition.inputs],
                         [("x", "int"), ("factor", "int")])
        self.assertEqual([p.id for p in definition.required_inputs], ["x"])
        self.assertEqual([(p.name, p.kind) for p in definition.parameters],
                         [("x", "required"), ("factor", "configurable"), ("bias", "fixed")])
        self.assertEqual(definition.parameters[1].unit, "ratio")
        self.assertEqual(definition.parameters[2].default_value(), 1)
        a, b = definition.instantiate("a"), definition.instantiate("b")
        self.assertIs(a.definition, b.definition)
        self.assertNotEqual(a.id, b.id)
        self.assertEqual(a.constants["factor"].id, "const:factor")
        self.assertEqual(a.constants["factor"].id, b.constants["factor"].id)
        self.assertNotIn("bias", a.constants)
        a.constants["factor"].set(5)
        self.assertEqual(b.constants["factor"].value, 3)
        self.assertEqual(definition.parameters[1].default_value(), 3)
        with self.assertRaises(ValueTypeError):
            a.constants["factor"].set("bad")
        self.assertEqual(a.constants["factor"].value, 5)
        self.assertEqual(self.calls, [])
        self.assertEqual(invoke_node(a, {"x": 2}), {"result": 11})
        self.assertEqual(invoke_node(b, {"x": 2}), {"result": 7})
        # The raw input may be supplied by an upstream port, without overwriting
        # the actual local Constant. Link/UI management is a later session.
        self.assertEqual(invoke_node(a, {"factor": 7, "x": 2}), {"result": 15})
        self.assertEqual(a.constants["factor"].value, 5)
        self.assertEqual(self.calls, [(2, 5, 1), (2, 3, 1), (2, 7, 1)])

    def test_inferred_and_explicit_defaults_and_keyword_only(self):
        @self.lib.node(inputs={"required": Required(), "fixed": Fixed(4),
                               "config": Configurable(2)})
        def f(config: int, fixed: int, *, required: int = 1, auto: str = "ok") -> str:
            self.calls.append((config, fixed, required, auto))
            return auto

        definition = self.lib.definition_for(f)
        self.assertEqual([p.kind for p in definition.parameters],
                         ["configurable", "fixed", "required", "configurable"])
        node = definition.instantiate("n")
        with self.assertRaisesRegex(BindingError, "missing Required.*required"):
            invoke_node(node, {})
        self.assertEqual(self.calls, [])
        self.assertEqual(invoke_node(node, {"required": 3}), {"result": "ok"})
        self.assertEqual(self.calls, [(2, 4, 3, "ok")])

    def test_invalid_bindings_do_not_call(self):
        @self.lib.node(inputs={"bias": Fixed()})
        def f(a: int, b: float, bias: int = 1) -> float:
            self.calls.append(True)
            return a + b + bias

        node = self.lib.definition_for(f).instantiate("n")
        for supplied, error in [
            ({"a": 2}, BindingError),
            ({"a": 2, "b": 1.0, "bias": 9}, BindingError),
            ({"a": 2, "b": 1.0, "typo": 9}, BindingError),
            ({"a": True, "b": 1.0}, ValueTypeError),
            ({"a": 2, "b": 1}, ValueTypeError),
        ]:
            with self.subTest(supplied=supplied), self.assertRaises(error):
                invoke_node(node, supplied)
        self.assertEqual(self.calls, [])
        self.assertEqual(invoke_node(node, {"b": 1.5, "a": 2}), {"result": 4.5})
        self.assertEqual(self.calls, [True])

    def test_fixed_named_multi_output_and_no_implicit_tuple_split(self):
        @self.lib.node(outputs=("digits", "text"))
        def digits(tens: int, ones: int) -> tuple[int, str]:
            self.calls.append((tens, ones))
            return tens * 10 + ones, str(ones)

        @self.lib.node()
        def pair(x: int) -> tuple[int, str]:
            return x, str(x)

        @self.lib.node(outputs=("pair",))
        def renamed(x: int) -> tuple[int, str]:
            return x, str(x)

        definition = self.lib.definition_for(digits)
        self.assertEqual([(p.id, p.type.id) for p in definition.outputs],
                         [("digits", "int"), ("text", "str")])
        self.assertEqual(invoke_node(definition.instantiate("n"), {"ones": 3, "tens": 2}),
                         {"digits": 23, "text": "3"})
        self.assertEqual(self.calls, [(2, 3)])
        for fn, name in [(pair, "result"), (renamed, "pair")]:
            d = self.lib.definition_for(fn)
            self.assertEqual(d.outputs[0].type.id, "tuple[int,str]")
            self.assertEqual(invoke_node(d.instantiate("p"), {"x": 4}), {name: (4, "4")})

    def test_all_outputs_must_validate_before_return(self):
        @self.lib.node(outputs=("first", "second"))
        def f(x: int) -> tuple[int, str]:
            self.calls.append(x)
            if x == 1:
                return 2, "ok"
            if x == 2:
                return 2, False
            return (2,)

        node = self.lib.definition_for(f).instantiate("n")
        result = invoke_node(node, {"x": 1})
        self.assertEqual(result, {"first": 2, "second": "ok"})
        for x in (2, 3):
            with self.assertRaises(ValueTypeError):
                invoke_node(node, {"x": x})
            self.assertEqual(result, {"first": 2, "second": "ok"})
        self.assertEqual(self.calls, [1, 2, 3])

    def test_none_is_a_real_return_and_optional_is_explicit(self):
        @self.lib.node()
        def none(x: int | None = None) -> None:
            self.calls.append(x)

        node = self.lib.definition_for(none).instantiate("n")
        self.assertEqual(self.calls, [])
        self.assertEqual(invoke_node(node, {}), {"result": None})
        self.assertEqual(invoke_node(node, {"x": 4}), {"result": None})
        self.assertEqual(self.calls, [None, 4])

    def test_group_file_and_scalar_ports_through_registration(self):
        @self.lib.node()
        def f(file: FileObject, group: Group[int], enabled: bool) -> list[str]:
            self.calls.append((file.path, group.members, enabled))
            return [str(value) for value in group.members] if enabled else []

        d = self.lib.definition_for(f)
        self.assertEqual([p.type.id for p in d.inputs], ["file", "group[int]", "bool"])
        self.assertEqual(d.outputs[0].type.id, "list[str]")
        n = d.instantiate("n")
        file = FileObject("fake.csv")
        with self.assertRaises(ValueTypeError):
            invoke_node(n, {"file": file, "group": Group("int", (1, "x")), "enabled": True})
        self.assertEqual(self.calls, [])
        self.assertEqual(invoke_node(n, {"file": file, "group": Group("int", (3, 1)), "enabled": True}),
                         {"result": ["3", "1"]})
        self.assertEqual(self.calls, [("fake.csv", (3, 1), True)])

    def test_registered_failure_is_not_retried(self):
        @self.lib.node()
        def f() -> int:
            self.calls.append("called")
            raise RuntimeError("synthetic")

        with self.assertRaisesRegex(RuntimeError, "synthetic"):
            invoke_node(self.lib.definition_for(f).instantiate("n"), {})
        self.assertEqual(self.calls, ["called"])

    def test_custom_structured_output_and_value_detachment(self):
        self.lib.types.register(Measurement, "test.Measurement")
        default = [1]

        @self.lib.node(inputs={"fixed": Fixed([3]), "values": Configurable(default)})
        def f(values: list[int], fixed: list[int]) -> Measurement:
            values.append(2)
            fixed.append(4)
            self.calls.append((values, fixed))
            return Measurement(values + fixed)

        default.append(99)
        d = self.lib.definition_for(f)
        self.assertEqual(d.outputs[0].type.id, "test.Measurement")
        first, second = d.instantiate("a"), d.instantiate("b")
        self.assertEqual(first.constants["values"].value, [1])
        read = first.constants["values"].value
        read.append(100)
        given = [5]
        out = invoke_node(first, {"values": given})["result"]
        self.assertEqual(out.samples, [5, 2, 3, 4])
        self.assertEqual(given, [5])
        self.assertEqual(first.constants["values"].value, [1])
        self.assertEqual(invoke_node(second, {})["result"].samples, [1, 2, 3, 4])
        self.assertEqual(d.parameters[1].default_value(), [3])
        out.samples.append(100)
        self.assertEqual(self.calls[0], ([5, 2], [3, 4]))

    def test_unregistered_function_and_duplicate_definition_rejected(self):
        def ordinary(x: int) -> int:
            return x

        with self.assertRaises(KeyError):
            self.lib.definition_for(ordinary)
        self.assertIs(self.lib.node(id="same")(ordinary), ordinary)
        def other() -> None:
            return None
        with self.assertRaisesRegex(RegistrationError, "duplicate"):
            self.lib.node(id="same")(other)
        with self.assertRaisesRegex(RegistrationError, "duplicate"):
            self.lib.node(id="different")(ordinary)
        self.assertEqual(len(self.lib.definitions), 1)

    def test_bad_annotations_and_signatures(self):
        def missing(x): return x
        def missing_return(x: int): return x
        def any_value(x: Any) -> int: return 0
        def bare_list(x: list) -> int: return 0
        def custom(x: Measurement) -> int: return 0
        def variadic(*x: int) -> int: return 0
        def kwargs(**x: int) -> int: return 0
        def positional(x: int, /) -> int: return 0
        def variable_tuple(x: tuple[int, ...]) -> int: return 0
        def bad_union(x: int | str) -> int: return 0
        def unresolved(x: "NonexistentScientificType") -> int: return 0
        async def coroutine(x: int) -> int: return 0
        def generator(x: int) -> int: yield x

        for fn in (missing, missing_return, any_value, bare_list, custom, variadic,
                   kwargs, positional, variable_tuple, bad_union, unresolved,
                   coroutine, generator):
            with self.subTest(function=fn.__name__), self.assertRaises(RegistrationError):
                self.lib.node()(fn)
        self.assertEqual(self.lib.definitions, ())

    def test_invalid_declarations_and_outputs(self):
        def f(x: int) -> int: return x
        def wrong_default(x: int = "wrong") -> int: return x
        def pair() -> tuple[int, int]: return 1, 2

        cases = [
            (f, {"inputs": {"missing": Required()}}),
            (f, {"inputs": {"x": Fixed()}}),
            (f, {"inputs": {"x": Configurable()}}),
            (f, {"inputs": {"x": Configurable(True)}}),
            (f, {"inputs": {"x": Fixed("bad")}}),
            (f, {"inputs": {"x": "fixed"}}),
            (wrong_default, {}),
            (f, {"outputs": ("a", "b")}),
            (pair, {"outputs": ("a", "a")}),
            (pair, {"outputs": ("a", "b", "c")}),
            (pair, {"outputs": ("",)}),
            (pair, {"outputs": ()}),
            (pair, {"outputs": "a"}),
            (f, {"version": ""}),
        ]
        for fn, metadata in cases:
            with self.subTest(fn=fn.__name__, metadata=metadata), self.assertRaises(RegistrationError):
                self.lib.node(**metadata)(fn)
        self.assertEqual(self.lib.definitions, ())


class ObjectProtocolTests(unittest.TestCase):
    def setUp(self):
        self.types = TypeRegistry()

    def test_compatibility_is_directional_and_strict(self):
        integer, boolean = self.types.resolve(int), self.types.resolve(bool)
        floating, optional = self.types.resolve(float), self.types.resolve(int | None)
        self.assertTrue(integer.accepts(integer))
        self.assertTrue(optional.accepts(integer))
        self.assertTrue(optional.accepts(self.types.resolve(None)))
        self.assertFalse(integer.accepts(optional))
        self.assertFalse(integer.accepts(boolean))
        self.assertFalse(floating.accepts(integer))
        self.assertFalse(self.types.resolve(list[float]).accepts(self.types.resolve(list[int])))

    def test_group_and_file_value_protocol(self):
        spec = self.types.resolve(Group[Group[int]])
        self.assertEqual(spec.id, "group[group[int]]")
        group = Group("group[int]", (Group("int", (3, 1, 2)), Group("int", ())))
        self.assertEqual(spec.snapshot(group), group)
        inner = self.types.resolve(Group[int])
        for bad in (Group("float", ()), Group("int", (1, True)), Group("int", [1])):
            with self.assertRaises(ValueTypeError):
                inner.validate(bad)
        file = FileObject("not-opened.csv")
        self.assertEqual(self.types.resolve(FileObject).snapshot(file), file)
        with self.assertRaises(ValueTypeError):
            self.types.resolve(FileObject).validate("not-opened.csv")

    def test_duplicate_types_and_unknown_annotation(self):
        self.types.register(Measurement, "test.measurement")
        for cls, identifier in ((Measurement, "other"), (dict, "test.measurement"),
                                (dict, "list"), (dict, "bad[id]")):
            with self.assertRaises(TypeDeclarationError):
                self.types.register(cls, identifier)
        with self.assertRaises(TypeDeclarationError):
            self.types.resolve(dict[str, int])


if __name__ == "__main__":
    unittest.main()
