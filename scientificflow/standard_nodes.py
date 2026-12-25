"""Typed collection factories and basic registered nodes (no global variables)."""
from __future__ import annotations

import operator
from typing import TYPE_CHECKING

from scientificflow.object_system import Group, TypeSpec, TypeDeclarationError
if TYPE_CHECKING:
    from scientificflow.function_library import FunctionDefinition, FunctionLibrary

GROUP_OPERATIONS = {
    "create": "Create Group", "append": "Append", "merge": "Merge", "get": "Get Item",
    "select": "Select", "unpack": "Unpack", "length": "Length", "sort": "Sort",
}
GROUP_PREFIX = "scientificflow.group:"


def group_definition(functions: FunctionLibrary, operation: str, element: str, count: int = 0) -> FunctionDefinition:
    """Special typed fixed-interface node instantiated with explicit arity."""
    from scientificflow.function_library import FunctionDefinition, Parameter, Port
    if type(operation) is not str or operation not in GROUP_OPERATIONS or type(count) is not int:
        raise ValueError("unknown Group operation or invalid arity")
    if operation == "create":
        valid = 0 <= count <= 32
    elif operation == "unpack":
        valid = 1 <= count <= 32
    else:
        valid = count == 0
    if not valid:
        raise ValueError("Group arity is limited to 0–32 members (Unpack 1–32), chosen before placement")
    item = functions.types.registered_type(element)
    group = TypeSpec("group", Group, (item,))
    integer = functions.types.resolve(int)
    identifier = f"{GROUP_PREFIX}{operation}:{item.id}:{count}"
    name = f"{GROUP_OPERATIONS[operation]} · {item.id}"
    result = (Port("result", group),)
    required = lambda name, spec: Parameter(name, spec, "required")
    parameters = (required("group", group),)
    split = False

    if operation == "create":
        parameters = tuple(required(f"item_{i+1}", item) for i in range(count))
        def execute(**inputs):
            return Group(item.id, tuple(inputs[f"item_{i+1}"] for i in range(count)))
    elif operation == "append":
        parameters += (required("item", item),)
        def execute(group, item):
            return Group(group.element_type, (*group.members, item))
    elif operation == "merge":
        parameters += (required("other", group),)
        def execute(group, other):
            return Group(group.element_type, group.members + other.members)
    elif operation == "get":
        parameters += (Parameter("index", integer, "configurable", _default=0),)
        result = (Port("result", item),)
        def execute(group, index):
            if not 0 <= index < len(group.members):
                raise ValueError("Group index is out of range (zero-based)")
            return group.members[index]
    elif operation == "select":
        parameters += (Parameter("indices", functions.types.resolve(list[int]), "configurable", _default=[]),)
        def execute(group, indices):
            if any(not 0 <= i < len(group.members) for i in indices):
                raise ValueError("Group selection index is out of range (zero-based)")
            return Group(group.element_type, tuple(group.members[i] for i in indices))
    elif operation == "unpack":
        result = tuple(Port(f"item_{i+1}", item) for i in range(count))
        split = count > 1
        def execute(group):
            if len(group.members) != count:
                raise ValueError(f"Unpack expects exactly {count} members")
            return group.members if split else group.members[0]
    elif operation == "length":
        result = (Port("result", integer),)
        def execute(group):
            return len(group.members)
    else:
        if item.id not in ("int", "float", "str", "bool"):
            raise ValueError("Sort requires an orderable scalar type")
        parameters += (Parameter("descending", functions.types.resolve(bool), "configurable", _default=False),)
        def execute(group, descending):
            import math
            if item.id == "float" and any(math.isnan(v) for v in group.members):
                raise ValueError("Sort does not accept NaN")
            return Group(group.element_type, tuple(sorted(group.members, reverse=descending)))
    return FunctionDefinition(identifier, "1", name, "Group", execute, parameters, result, split)


def resolve_group_definition(functions: FunctionLibrary, definition_id: str) -> FunctionDefinition:
    try:
        operation, element, arity = definition_id[len(GROUP_PREFIX):].split(":")
        if not arity.isascii() or not arity.isdecimal() or len(arity) > 2:
            raise ValueError("invalid Group arity")
        definition = group_definition(functions, operation, element, int(arity))
        if definition.id != definition_id:
            raise ValueError("noncanonical Group definition")
        return definition
    except (ValueError, TypeError, TypeDeclarationError) as exc:
        raise KeyError(definition_id) from exc


def register_basic_nodes(functions: FunctionLibrary):
    node = functions.node

    @node(name="Constant · float", category="Constants")
    def float_constant(value: float = 0.0) -> float:
        return value

    @node(name="Constant · bool", category="Constants")
    def bool_constant(value: bool = False) -> bool:
        return value

    @node(name="Constant · int", category="Constants")
    def int_constant(value: int = 0) -> int:
        return value

    @node(name="Constant · text", category="Constants")
    def str_constant(value: str = "") -> str:
        return value

    @node(name="Integer list", category="Constants")
    def int_list(value: list[int] = [1, 2, 3]) -> list[int]:
        return list(value)

    @node(name="Float list", category="Constants")
    def float_list(value: list[float] = [0.0, 1.0, 2.0, 3.0]) -> list[float]:
        return list(value)

    @node(name="Subtract", category="Math")
    def subtract(left: int, right: int) -> int:
        return left - right

    @node(name="Divide · int", category="Math")
    def divide(left: int, right: int) -> float:
        return left / right

    @node(name="Compare · int", category="Math")
    def compare(left: int, right: int, operation: str = "eq") -> bool:
        comparisons = {"eq": operator.eq, "ne": operator.ne, "lt": operator.lt,
                       "le": operator.le, "gt": operator.gt, "ge": operator.ge}
        if operation not in comparisons:
            raise ValueError("operation must be eq/ne/lt/le/gt/ge")
        return comparisons[operation](left, right)

    @node(name="Add · float", category="Math")
    def add_float(left: float, right: float) -> float:
        return left + right

    @node(name="Subtract · float", category="Math")
    def subtract_float(left: float, right: float) -> float:
        return left - right

    @node(name="Multiply · float", category="Math")
    def multiply_float(left: float, right: float) -> float:
        return left * right

    @node(name="Divide · float", category="Math")
    def divide_float(left: float, right: float) -> float:
        return left / right

    try:
        register_scientific_nodes(functions)
    except ModuleNotFoundError as exc:
        if exc.name != "numpy":
            raise


def register_scientific_nodes(functions: FunctionLibrary):
    import numpy as np
    from scientificflow.wave import Wave
    functions.types.register_wave()
    globals()["np"] = np
    globals()["Wave"] = Wave
    node = functions.node

    @node(name="Float array", category="Scientific")
    def float_array(values: list[float]) -> np.ndarray:
        return np.asarray(values, dtype=np.float64)

    @node(name="Integer array", category="Scientific")
    def integer_array(values: list[int]) -> np.ndarray:
        return np.asarray(values, dtype=np.int64)

    @node(name="Create Wave", category="Scientific")
    def create_wave(signal: np.ndarray, sampling_rate: float = 1.0, start: float = 0.0,
                    unit: str = "", name: str = "") -> Wave:
        return Wave.uniform(signal, sampling_rate, start, unit=unit, name=name)

    @node(name="Wave from time", category="Scientific")
    def wave_from_time(signal: np.ndarray, time: np.ndarray, sampling_rate: float = 1.0,
                       unit: str = "") -> Wave:
        return Wave(signal, time, sampling_rate, unit=unit)

    @node(name="Create Wave (preserve missing)", category="Scientific")
    def create_masked_wave(signal: np.ndarray, sampling_rate: float = 1.0, start: float = 0.0,
                           unit: str = "", name: str = "") -> Wave:
        return Wave.uniform(signal, sampling_rate, start, unit=unit, name=name,
                            valid_mask=np.isfinite(signal))

    @node(name="Slice Wave", category="Scientific")
    def slice_wave(wave: Wave, start: int = 0, stop: int = -1) -> Wave:
        return wave.sliced(start, stop)
