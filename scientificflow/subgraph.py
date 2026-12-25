"""Shared internal topology and boundary mapping for automatic wrapping.

Automatic wrappers and authored compounds share typed boundary endpoints.
Controls resolve directly to the leaf wrapper’s Constant.
The existing Graph remains the only execution scheduler.
"""
from __future__ import annotations

from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from types import MappingProxyType
from typing import Mapping, TYPE_CHECKING

if TYPE_CHECKING:
    from scientificflow.function_library import Constant, FunctionDefinition
    from scientificflow.object_system import TypeSpec


@dataclass(frozen=True, slots=True)
class Endpoint:
    node: str
    port: str


@dataclass(frozen=True, slots=True)
class InternalLink:
    source: Endpoint
    target: Endpoint


@dataclass(frozen=True, slots=True)
class Member:
    id: str
    function: FunctionDefinition | None = None
    constant: Constant | None = None
    wrapper: Subgraph | None = None

    def inputs(self):
        return {} if self.function is None else {p.id: p.type for p in self.function.inputs}

    def outputs(self):
        if self.constant is not None:
            return {"value": self.constant.type}
        return {p.id: p.type for p in self.function.outputs}


class Subgraph:
    """Scoped member/edge/boundary interface, not another parameter store."""

    def __init__(self, members: tuple[Member, ...], links: tuple[InternalLink, ...],
                 inputs: Mapping[str, Endpoint], outputs: Mapping[str, Endpoint],
                 controls: Mapping[str, str | Endpoint]):
        nodes = {m.id: m for m in members}
        if len(nodes) != len(members) or not nodes:
            raise ValueError("internal member IDs must be unique")
        if any((m.function is None) == (m.constant is None) for m in members):
            raise ValueError("member must contain one function or Constant")
        incoming = {}
        parents = {m.id: set() for m in members}
        for link in links:
            if link.target in incoming:
                raise ValueError("internal input already connected")
            src = nodes[link.source.node].outputs()[link.source.port]
            dst = nodes[link.target.node].inputs()[link.target.port]
            if not dst.accepts(src):
                raise ValueError("incompatible internal ports")
            incoming[link.target] = link.source
            parents[link.target.node].add(link.source.node)
        try:
            tuple(TopologicalSorter(parents).static_order())
        except CycleError as exc:
            raise ValueError("internal data dependency cycle") from exc
        if len(set(inputs.values())) != len(inputs):
            raise ValueError("boundary inputs must have distinct targets")
        for endpoint in inputs.values():
            nodes[endpoint.node].inputs()[endpoint.port]
        for endpoint in outputs.values():
            nodes[endpoint.node].outputs()[endpoint.port]
        for member_id in controls.values():
            if isinstance(member_id, Endpoint):
                wrapper = nodes[member_id.node].wrapper
                if wrapper is None or wrapper.local_constant(member_id.port) is None:
                    raise ValueError("control must point to a wrapped Constant")
            elif nodes[member_id].constant is None:
                raise ValueError("control must point to a real Constant")
        self.members = MappingProxyType(nodes)
        self.links = links
        self.inputs = MappingProxyType(dict(inputs))
        self.outputs = MappingProxyType(dict(outputs))
        self.controls = MappingProxyType(dict(controls))
        self._incoming = MappingProxyType(incoming)

    @classmethod
    def wrap(cls, definition: FunctionDefinition, constants: Mapping[str, Constant]) -> Subgraph:
        expected = {p.name for p in definition.parameters if p.kind == "configurable"}
        if set(constants) != expected:
            raise ValueError("wrapper constants must match configurable arguments")
        members = [Member("raw", function=definition)]
        links, controls = [], {}
        for p in definition.parameters:
            if p.kind == "configurable":
                c = constants[p.name]
                if c.type != p.type or c.id != f"const:{p.name}":
                    raise ValueError("invalid wrapper Constant")
                members.append(Member(c.id, constant=c))
                controls[p.name] = c.id
                links.append(InternalLink(Endpoint(c.id, "value"), Endpoint("raw", p.name)))
        return cls(tuple(members), tuple(links),
                   {p.id: Endpoint("raw", p.id) for p in definition.inputs},
                   {p.id: Endpoint("raw", p.id) for p in definition.outputs}, controls)

    @property
    def constants(self):
        return MappingProxyType({name: (self.members[member.node].wrapper.local_constant(member.port)
                                       if isinstance(member, Endpoint) else self.members[member].constant)
                                 for name, member in self.controls.items()})

    def local_constant(self, port_id: str):
        """Follow the actual internal fallback edge, not a parameter dictionary."""
        target = self.inputs[port_id]
        if self.members[target.node].wrapper is not None:
            return self.members[target.node].wrapper.local_constant(target.port)
        source = self._incoming.get(target)
        return None if source is None else self.members[source.node].constant

    def raw_bind(self, supplied: Mapping[str, object]) -> dict[str, object]:
        """Resolve the single-raw-function wrapper; no invocation happens here."""
        from scientificflow.function_library import BindingError
        if any(name not in self.inputs for name in supplied):
            raise BindingError("unknown or Fixed input")
        external = {self.inputs[name]: value for name, value in supplied.items()}
        raw = self.members["raw"].function
        bound = {}
        for p in raw.parameters:
            if p.kind == "fixed":
                bound[p.name] = p.default_value()
                continue
            target = Endpoint("raw", p.name)
            if target in external:
                bound[p.name] = p.type.snapshot(external[target], f"input {p.name}")
            else:
                source = self._incoming.get(target)
                constant = None if source is None else self.members[source.node].constant
                if constant is None:
                    raise BindingError(f"missing Required input {p.name!r}")
                bound[p.name] = constant.value
        return bound

    def describe(self, connected: set[str]) -> dict:
        """Bounded internal graph read model, referring to the same stable IDs."""
        external_targets = {self.inputs[name] for name in connected}
        return {
            "members": [{"id": m.id, "kind": "constant" if m.constant is not None else "function",
                         "name": m.constant.id if m.constant is not None else m.function.name}
                        for m in self.members.values()],
            "links": [{"source": l.source.node, "source_port": l.source.port,
                       "target": l.target.node, "target_port": l.target.port,
                       "active": l.target not in external_targets} for l in self.links],
            "inputs": [{"id": name, "node": end.node, "port": end.port,
                        "external": name in connected} for name, end in self.inputs.items()],
            "outputs": [{"id": name, "node": end.node, "port": end.port}
                        for name, end in self.outputs.items()],
            "controls": dict(self.controls),
        }
