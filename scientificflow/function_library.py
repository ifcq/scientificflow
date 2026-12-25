"""Explicit function registration, named ports, and independent instances."""
from __future__ import annotations

import inspect
import json
from copy import copy
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Callable, Mapping, get_type_hints

from scientificflow.object_system import (
    TypeDeclarationError, TypeRegistry, TypeSpec, brief_value, scalar_text,
)
from scientificflow.subgraph import Subgraph


class RegistrationError(ValueError):
    """A function cannot be registered with the declared node contract."""


class BindingError(ValueError):
    """An input port is missing or not part of this function."""


_MISSING = object()
LIST_TEXT_LIMIT = 16_384  # 512 finite binary64 numbers in round-trippable decimal form.


def validate_definition_metadata(definition: FunctionDefinition) -> None:
    """The registration and project boundaries must accept the same metadata."""
    def field_text(label, text, limit=512, *, unit=False):
        if (type(text) is not str or len(text) > limit
                or (not unit and (not text.strip() or any(ord(c) < 32 for c in text)))):
            raise RegistrationError(f"invalid {label} (maximum {limit} characters)")
        try:
            text.encode("utf-8")
        except UnicodeError as exc:
            raise RegistrationError(f"invalid Unicode in {label}") from exc

    for label in ("id", "name", "category"):
        field_text(label, getattr(definition, label))
    field_text("version", definition.version, 120)
    if definition.effect is not None:
        field_text("effect", definition.effect)
    for param in definition.parameters:
        if param.unit is not None:
            field_text("unit", param.unit, 120, unit=True)
    for port in [p.name for p in definition.parameters] + [p.id for p in definition.outputs]:
        field_text("port", port, 128)
        if not port.isidentifier():
            raise RegistrationError("invalid named port")


@dataclass(frozen=True, slots=True)
class Required:
    """A mandatory named input, even if Python supplies a default."""


@dataclass(frozen=True, slots=True)
class Configurable:
    default: object = _MISSING
    unit: str | None = None


@dataclass(frozen=True, slots=True)
class Fixed:
    value: object = _MISSING


@dataclass(frozen=True, slots=True)
class Port:
    # IDs are stable names within the input or output direction of a node.
    id: str
    type: TypeSpec


@dataclass(frozen=True, slots=True)
class Parameter:
    name: str
    type: TypeSpec
    kind: str
    unit: str | None = None
    _default: object = field(default=_MISSING, repr=False, compare=False)

    def default_value(self) -> object:
        if self._default is _MISSING:
            raise BindingError(f"{self.name}: Required has no local value")
        return self.type.snapshot(self._default, self.name)

    def default_summary(self) -> str:
        """Read-only summary without copying a large fixed data object."""
        if self._default is _MISSING:
            raise BindingError(f"{self.name}: Required has no local value")
        return brief_value(self.type, self._default)


@dataclass(frozen=True, slots=True, eq=False)
class FunctionDefinition:
    id: str
    version: str
    name: str
    category: str
    function: Callable = field(repr=False)
    parameters: tuple[Parameter, ...]
    outputs: tuple[Port, ...]
    split_output: bool
    # Trusted declaration: a human must authorize this call before invocation.
    # None denotes an ordinary pure analysis function.
    effect: str | None = None
    # Explicitly loaded Python adapters pin source and environment for this session.
    runtime_key: bytes = b""

    @property
    def inputs(self) -> tuple[Port, ...]:
        """Raw function ports: Required and Configurable, never Fixed."""
        return tuple(Port(p.name, p.type) for p in self.parameters if p.kind != "fixed")

    @property
    def required_inputs(self) -> tuple[Port, ...]:
        return tuple(Port(p.name, p.type) for p in self.parameters if p.kind == "required")

    def instantiate(self, node_id: str) -> NodeInstance:
        """Create configuration independently without calling the function."""
        if not isinstance(node_id, str) or not node_id.strip():
            raise ValueError("node_id must be a nonempty stable ID")
        constants = {
            p.name: Constant(f"const:{p.name}", p.type, p._default)
            for p in self.parameters if p.kind == "configurable"
        }
        return NodeInstance(node_id, self, MappingProxyType(constants))


class Constant:
    """One actual editable value record, scoped to its owning instance.

    The Subgraph owns this record and its connection to the raw function.
    There is no second editable parameter dictionary.
    """

    def __init__(self, constant_id: str, type_spec: TypeSpec, value: object) -> None:
        self._id = constant_id
        self._type = type_spec
        self.set(value)

    @property
    def id(self) -> str:
        return self._id

    @property
    def type(self) -> TypeSpec:
        return self._type

    @property
    def value(self) -> object:
        return self.type.snapshot(self._value)

    def set(self, value: object, *, require_fingerprint: bool = False) -> None:
        detached = self.type.snapshot(value, self.id, stored=True)
        content = self.type.fingerprint(detached) if require_fingerprint else None
        self._value, self._fingerprint = detached, content

    def fingerprint(self) -> bytes:
        if self._fingerprint is None:
            self._fingerprint = self.type.fingerprint(self._value)
        return self._fingerprint

    def describe(self) -> tuple[str, str | None]:
        """Bounded summary and optional text editor value, not the raw object."""
        if self.type.id in ("list[int]", "list[float]") and len(self._value) <= 512:
            try:
                text = json.dumps(self._value, allow_nan=False, separators=(",", ":"))
                return brief_value(self.type, self._value), text if len(text) <= LIST_TEXT_LIMIT else None
            except (ValueError, OverflowError):
                pass
        return brief_value(self.type, self._value), scalar_text(self._value)

    def _for_run(self) -> Constant:
        """Pin the current detached value; set() replaces rather than mutates it.

        The worker still receives a type-checked detached value via .value.
        This avoids copying large configured arrays merely to build a plan.
        """
        return copy(self)


@dataclass(frozen=True, slots=True, eq=False, init=False)
class NodeInstance:
    id: str
    definition: FunctionDefinition
    subgraph: Subgraph = field(repr=False)

    def __init__(self, id: str, definition: FunctionDefinition, constants: Mapping[str, Constant]):
        object.__setattr__(self, "id", id)
        object.__setattr__(self, "definition", definition)
        object.__setattr__(self, "subgraph", Subgraph.wrap(definition, constants))

    @property
    def constants(self) -> Mapping[str, Constant]:
        return self.subgraph.constants

    def bind(self, inputs: Mapping[str, object]) -> dict[str, object]:
        """Prepare named raw arguments; Fixed values cannot be overridden.

        Supplied Configurable ports take precedence over local constants. Actual
        boundary links and control enable/disable are the later shared-subgraph
        operation, not a duplicate parameter store.
        """
        return self.subgraph.raw_bind(inputs)


class FunctionLibrary:
    """Registry of immutable definition metadata, not analysis results."""

    def __init__(self, types: TypeRegistry | None = None) -> None:
        self.types = types if types is not None else TypeRegistry()
        self._definitions: dict[str, FunctionDefinition] = {}
        self._functions: dict[Callable, FunctionDefinition] = {}

    @property
    def definitions(self) -> tuple[FunctionDefinition, ...]:
        return tuple(self._definitions.values())

    def get(self, definition_id: str) -> FunctionDefinition:
        if definition_id.startswith("scientificflow.group:"):
            from scientificflow.standard_nodes import resolve_group_definition
            return resolve_group_definition(self, definition_id)
        return self._definitions[definition_id]

    def definition_for(self, function: Callable) -> FunctionDefinition:
        return self._functions[function]

    def extended(self, additions) -> FunctionLibrary:
        """Session-local definitions. Never change the process-wide default library."""
        result = FunctionLibrary(self.types)
        result._definitions = self._definitions.copy()
        result._functions = self._functions.copy()
        for definition in additions:
            validate_definition_metadata(definition)
            old = result._definitions.get(definition.id)
            if old is not None:
                if not (old.runtime_key and definition.runtime_key and old.version != definition.version):
                    raise RegistrationError(f"{definition.id} is already loaded. Use a different version for an update.")
                del result._functions[old.function]
            result._definitions[definition.id] = result._functions[definition.function] = definition
        return result

    def node(
        self, *, name: str | None = None, category: str = "Custom",
        inputs: Mapping[str, Required | Configurable | Fixed] | None = None,
        outputs: tuple[str, ...] | None = None, id: str | None = None,
        version: str = "1", effect: str | None = None,
    ):
        """Register on decoration; return the original callable unchanged."""
        def decorate(function):
            definition = self._build(function, name, category, inputs, outputs, id, version, effect)
            validate_definition_metadata(definition)
            if definition.id in self._definitions or function in self._functions:
                raise RegistrationError(f"duplicate function registration: {definition.id}")
            self._definitions[definition.id] = self._functions[function] = definition
            return function
        return decorate

    def _build(self, function, name, category, inputs, outputs, id, version, effect):
        if (not inspect.isfunction(function) or inspect.iscoroutinefunction(function)
                or inspect.isgeneratorfunction(function) or inspect.isasyncgenfunction(function)):
            raise RegistrationError("register a synchronous, non-generator Python function")
        definition_id = id if id is not None else f"{function.__module__}.{function.__qualname__}"
        name = function.__name__ if name is None else name
        signature = inspect.signature(function, follow_wrapped=False)
        try:
            hints = get_type_hints(function, include_extras=True)
        except Exception as exc:
            raise RegistrationError(f"{definition_id}: cannot resolve annotations: {exc}") from exc
        if inputs is not None and not isinstance(inputs, Mapping):
            raise RegistrationError("inputs must map parameter names to declarations")
        declarations = dict(inputs or {})
        unknown = set(declarations) - set(signature.parameters)
        if unknown:
            raise RegistrationError(f"{definition_id}: unknown parameter declaration(s): {unknown}")
        parameters = []
        for p in signature.parameters.values():
            if p.kind not in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY):
                raise RegistrationError(f"{definition_id}.{p.name}: unsupported signature kind {p.kind}")
            try:
                spec = self.types.resolve(hints[p.name])
            except (KeyError, TypeDeclarationError) as exc:
                raise RegistrationError(f"{definition_id}.{p.name}: missing or unsupported annotation: {exc}") from exc
            default = _MISSING if p.default is p.empty else p.default
            declaration = declarations.get(p.name, Required() if default is _MISSING else Configurable())
            if isinstance(declaration, Required):
                parameters.append(Parameter(p.name, spec, "required"))
                continue
            if isinstance(declaration, Configurable):
                kind, explicit, unit = "configurable", declaration.default, declaration.unit
                if unit is not None and not isinstance(unit, str):
                    raise RegistrationError(f"{p.name}: unit must be a string")
            elif isinstance(declaration, Fixed):
                kind, explicit, unit = "fixed", declaration.value, None
            else:
                raise RegistrationError(f"{p.name}: invalid parameter declaration")
            value = default if explicit is _MISSING else explicit
            if value is _MISSING:
                raise RegistrationError(f"{p.name}: {kind} requires a value")
            try:
                value = spec.snapshot(value, p.name, stored=True)
            except Exception as exc:
                raise RegistrationError(f"{p.name}: invalid {kind} value: {exc}") from exc
            parameters.append(Parameter(p.name, spec, kind, unit, value))
        try:
            result_type = self.types.resolve(hints["return"])
        except (KeyError, TypeDeclarationError) as exc:
            raise RegistrationError(f"{definition_id}: missing or unsupported return annotation: {exc}") from exc
        names = ("result",) if outputs is None else outputs
        if (type(names) is not tuple or not names
                or any(not isinstance(n, str) or not n.isidentifier() for n in names)
                or len(set(names)) != len(names)):
            raise RegistrationError("outputs must be a nonempty tuple of unique port names")
        split = len(names) > 1
        if split and (result_type.name != "tuple" or len(names) != len(result_type.args)):
            raise RegistrationError("multiple outputs require a fixed tuple return annotation of matching length")
        specs = result_type.args if split else (result_type,)
        return FunctionDefinition(definition_id, version, name, category, function,
                                  tuple(parameters), tuple(Port(n, t) for n, t in zip(names, specs)), split, effect)


library = FunctionLibrary()
node = library.node


@node(name="Add", category="Math")
def add(left: int, right: int) -> int:
    return left + right


@node(name="Multiply", category="Math")
def multiply(value: int, factor: int) -> int:
    return value * factor


# Minimal ordinary registered functions for constructing a real Session 05
# three-node workflow. Special Constant/Group nodes remain Session 08 work.
@node(name="Integer Input", category="Basic")
def integer_input(value: int = 2) -> int:
    return value


@node(name="Text Input", category="Basic")
def text_input(value: str = "hello") -> str:
    return value


@node(name="Offset", category="Math")
def offset(value: int, amount: int = 3) -> int:
    return value + amount


@node(name="Scale", category="Math")
def scale(value: int, factor: int = 4) -> int:
    return value * factor


# Built-in standard nodes; explicit registration, same FunctionLibrary.
from scientificflow.standard_nodes import register_basic_nodes
register_basic_nodes(library)

# The default desktop catalog composes the independent professional library.
from scientificflow.photometry import register_photometry_nodes
try:
    register_photometry_nodes(library)
except ModuleNotFoundError as exc:
    if exc.name != "numpy":
        raise
