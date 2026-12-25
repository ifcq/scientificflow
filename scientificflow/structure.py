"""Typed local DAGs for For Each, For Range and If/Else.

A frame has one outer graph entry. Inner definitions and bindings are immutable.
Only Graph invokes leaves, grants permissions and publishes the whole result.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import re

from scientificflow.function_library import FunctionDefinition, Parameter, Port, validate_definition_metadata
from scientificflow.object_system import Group, TypeSpec, digest_parts, text_bytes

TITLES = {"each": "For Each", "range": "For Range", "if": "If / Else"}
PREFIX = "scientificflow.structure."


@dataclass(frozen=True, slots=True)
class Step:
    id: str
    definition: FunctionDefinition
    inputs: tuple[tuple[str, str], ...]
    unavailable: str | None = None

    def spec(self):
        return dict(id=self.id, function=self.definition.id, inputs=dict(self.inputs))


@dataclass(frozen=True, slots=True)
class Branch:
    steps: tuple[Step, ...]
    outputs: tuple[str, ...]

    def ports(self):
        return {f"{s.id}_{name}" for s in self.steps for name, ref in s.inputs if ref == "port"}


@dataclass(frozen=True, slots=True)
class Structure:
    kind: str
    branches: tuple[Branch, ...]

    def spec(self):
        return dict(kind=self.kind, branches=[dict(steps=[s.spec() for s in b.steps],
                                                  outputs=list(b.outputs)) for b in self.branches])

    def steps(self):
        return (step for branch in self.branches for step in branch.steps)

    def inactive(self, condition):
        if self.kind != "if" or condition is None:
            return set()
        return self.branches[1 if condition else 0].ports()

    def rebind(self, definitions, compatible):
        def resolve(step):
            new = definitions.get(step.definition.id)
            if step.unavailable and new and compatible(step.definition, new):
                return replace(step, definition=new, unavailable=None)
            return step
        return replace(self, branches=tuple(replace(b, steps=tuple(map(resolve, b.steps))) for b in self.branches))

    def evaluate(self, args, ports, call):
        """Iterate in input order. Only output columns survive each iteration."""
        conditional = self.kind == "if"
        choice = 1 if conditional and not args["condition"] else 0
        branch = self.branches[choice]
        if self.kind == "each":
            items = args["group"].members
        elif self.kind == "range":
            count = args["count"]
            if count < 0:
                raise ValueError("For Range count must be nonnegative")
            items = range(count)
        else:
            items = (None,)
        columns = [[] for _ in ports]
        if len(items):
            for step in branch.steps:
                if step.unavailable:
                    raise ValueError(f"{step.id}: {step.unavailable}")
        for index, item in enumerate(items):
            label = ("Else" if choice else "If") if conditional else f"{index + 1}/{len(items)}"
            values = {"item": item, "index": index}
            for step in branch.steps:
                supplied = {name: args[f"{step.id}_{name}"] if source == "port" else values[source]
                            for name, source in step.inputs}
                # Every non-Fixed parameter has an explicit binding, including
                # constants owned by the outer instance. Isolate each recipient.
                kwargs = {p.name: p.default_value() if p.kind == "fixed"
                          else p.type.snapshot(supplied[p.name], p.name) for p in step.definition.parameters}
                where = f"{TITLES[self.kind]} · {label} · {step.id} {step.definition.name}"
                try:
                    result = call(step.definition, kwargs, where)
                except Exception as exc:
                    raise ValueError(f"{where}: {exc}") from exc
                values.update((f"{step.id}.{name}", v) for name, v in result.items())
            for column, ref in zip(columns, branch.outputs):
                column.append(values[ref])
        return {p.id: col[0] if conditional else Group(p.type.args[0].id, tuple(col))
                for p, col in zip(ports, columns)}


def _fields(obj, fields):
    if type(obj) is not dict or set(obj) != set(fields.split()):
        raise ValueError(f"expected structure fields {fields}")


def build_structure(functions, spec, *, contracts=None, previous=None):
    """Validate one finite local DAG per branch, before publishing any edit.

    References must point backward in the user-defined topological order.
    No Python expressions, code strings or dynamic module lookups are accepted.
    """
    from scientificflow.graph_runtime import _definition_key
    _fields(spec, "kind branches")
    kind, bodies = spec["kind"], spec["branches"]
    if type(kind) is not str or kind not in TITLES:
        raise ValueError("unknown control structure")
    if type(bodies) is not list or len(bodies) != (2 if kind == "if" else 1):
        raise ValueError("If / Else needs two branches, a loop needs one body")
    integer = functions.types.resolve(int)
    seen, parameters, branches = set(), [], []
    previous_steps = {s.id: s for s in previous.steps()} if previous else {}
    if kind == "if":
        parameters.append(Parameter("condition", functions.types.resolve(bool), "configurable", _default=True))
    elif kind == "range":
        parameters.append(Parameter("count", integer, "configurable", _default=3))
    item_type = None
    output_types = None
    semantic = [text_bytes(kind)]
    for body in bodies:
        _fields(body, "steps outputs")
        if type(body["steps"]) is not list or not 1 <= len(body["steps"]) <= 128:
            raise ValueError("each branch needs 1–128 ordinary nodes")
        sources = {} if kind == "if" else {"index": integer}
        steps = []
        for raw in body["steps"]:
            _fields(raw, "id function inputs")
            key, fn, bindings = raw["id"], raw["function"], raw["inputs"]
            if type(key) is not str or not re.fullmatch(r"s[1-9][0-9]{0,7}", key) or key in seen:
                raise ValueError("step IDs must be unique s-number identifiers")
            seen.add(key)
            if type(fn) is not str or not fn or fn.startswith(PREFIX):
                raise ValueError("use an ordinary function inside a structure")
            unavailable = None
            if contracts is not None:
                definition, unavailable = contracts[key]
                if definition.id != fn:
                    raise ValueError("stored step and function ID disagree")
            elif key in previous_steps and previous_steps[key].definition.id == fn:
                old = previous_steps[key]
                definition, unavailable = old.definition, old.unavailable
            else:
                try:
                    definition = functions.get(fn)
                except KeyError as exc:
                    raise ValueError(f"unknown body function {fn}") from exc
            if isinstance(definition.function, Structure):
                raise ValueError("nested control structures are unsupported")
            if type(bindings) is not dict or set(bindings) != {p.id for p in definition.inputs}:
                raise ValueError(f"{key}: bind exactly the ordinary input ports")
            links = []
            for p in definition.parameters:
                if p.kind == "fixed":
                    continue
                ref = bindings[p.name]
                if type(ref) is not str:
                    raise ValueError("invalid input binding")
                if ref == "port":
                    parameters.append(replace(p, name=f"{key}_{p.name}"))
                elif ref == "item" and kind == "each":
                    if item_type is None:
                        item_type = p.type
                    if p.type != item_type:
                        raise ValueError("all For Each item ports must have the same type")
                elif ref not in sources or not p.type.accepts(sources[ref]):
                    raise ValueError(f"{key}.{p.name}: expected {p.type.id} from an earlier compatible port")
                links.append((p.name, ref))
            steps.append(Step(key, definition, tuple(links), unavailable))
            sources.update((f"{key}.{p.id}", p.type) for p in definition.outputs)
            semantic.append(digest_parts(text_bytes(key), _definition_key(definition),
                                         *(digest_parts(text_bytes(k), text_bytes(v)) for k, v in links)))
        refs = body["outputs"]
        if (type(refs) is not list or not 1 <= len(refs) <= 128 or
                any(type(r) is not str or r not in sources or "." not in r for r in refs)
                or len(set(refs)) != len(refs)):
            raise ValueError("select 1–128 distinct output ports of this branch")
        types = tuple(sources[r] for r in refs)
        if output_types is not None and types != output_types:
            raise ValueError("If and Else must return matching types in the same order")
        output_types = types
        semantic.append(digest_parts(b"outputs", *map(text_bytes, refs)))
        branches.append(Branch(tuple(steps), tuple(refs)))
    if contracts is not None and set(contracts) != seen:
        raise ValueError("unknown stored step")
    if kind == "each":
        if item_type is None:
            raise ValueError("bind an input to the current Group item")
        parameters.insert(0, Parameter("group", TypeSpec("group", Group, (item_type,)), "required"))
    outputs = tuple(Port("result" if i == 0 else f"result_{i+1}",
                         t if kind == "if" else TypeSpec("group", Group, (t,)))
                    for i, t in enumerate(output_types))
    structure = Structure(kind, tuple(branches))
    effect = "Body calls require individual approval" if any(s.definition.effect for s in structure.steps()) else None
    definition = FunctionDefinition(PREFIX+kind, digest_parts(*semantic).hex(), TITLES[kind],
                                    "Control flow", structure, tuple(parameters), outputs, len(outputs)>1, effect)
    validate_definition_metadata(definition)
    return definition
