"""Authored boundaries over existing graph entries. No nested scheduler or cloned parameters."""
from __future__ import annotations

from dataclasses import dataclass, replace
import re

from scientificflow.object_system import brief_value
from scientificflow.subgraph import Endpoint, InternalLink, Member, Subgraph


def address(node, port):
    return f"{node}.{port}"


def endpoint(key):
    node, port = key.split(".", 1)
    return Endpoint(node, port)


@dataclass(frozen=True, slots=True)
class Compound:
    id: str
    name: str
    members: frozenset[str]  # flattened leaf IDs; strict containment defines nesting
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    expanded: bool = False
    # Only needed while internal successes differ from the last whole publication.
    held: dict[str, tuple[bytes, object]] | None = None

    def remap(self, new_id, mapping):
        def key(k):
            p = endpoint(k)
            return address(mapping[p.node], p.port)
        return replace(self, id=new_id, members=frozenset(mapping[n] for n in self.members),
                       inputs=tuple(map(key, self.inputs)), outputs=tuple(map(key, self.outputs)),
                       held=None if self.held is None else {key(k): v for k, v in self.held.items()})

    def published(self, entries):
        if self.held is not None:
            return self.held
        result = {}
        for key in self.outputs:
            p = endpoint(key)
            last = entries[p.node].last
            if last is None:
                return {}
            result[key] = (last.port_tokens[p.port], last.outputs[p.port])
        return result

    def choices(self, entries, links):
        internal, forced_in, used, forced_out = set(), set(), set(), set()
        for edge in links.values():
            source = address(edge.source_node, edge.source_port)
            target = address(edge.target_node, edge.target_port)
            if edge.target_node in self.members:
                if edge.source_node in self.members:
                    internal.add(target)
                    used.add(source)
                else:
                    forced_in.add(target)
            elif edge.source_node in self.members:
                forced_out.add(source)
        inputs, outputs = {}, {}
        for node in sorted(self.members, key=lambda n: int(n[1:])):
            entry = entries[node]
            instance = entry.instance
            for port in instance.definition.inputs:
                key = address(node, port.id)
                if key in internal:
                    continue
                local = instance.subgraph.local_constant(port.id)
                inputs[key] = dict(type=port.type.id, control=local is not None,
                                   required=local is None or key in forced_in or port.id in entry.external)
            for port in instance.definition.outputs:
                key = address(node, port.id)
                outputs[key] = dict(type=port.type.id, required=key in forced_out, terminal=key not in used)
        return inputs, outputs

    def sync(self, entries, links, *, initial=False):
        """Preserve explicit choices, always showing crossing links and required inputs."""
        ins, outs = self.choices(entries, links)
        inputs = tuple(k for k, v in ins.items() if initial or v["required"] or k in self.inputs)
        outputs = tuple(k for k, v in outs.items()
                        if v["required"] or (v["terminal"] if initial else k in self.outputs))
        if not outputs:
            outputs = tuple(k for k, v in outs.items() if v["terminal"])
        held = self.held
        if held is not None and set(outputs) != set(self.outputs):
            held = {k: held[k] for k in outputs} if set(outputs) <= held.keys() else {}
        return replace(self, inputs=inputs, outputs=outputs, held=held)

    def interface(self, entries, links):
        members = tuple(Member(n, function=entries[n].instance.definition,
                               wrapper=entries[n].instance.subgraph) for n in sorted(self.members))
        wires = tuple(InternalLink(Endpoint(l.source_node, l.source_port), Endpoint(l.target_node, l.target_port))
                      for l in links.values() if l.source_node in self.members and l.target_node in self.members)
        inputs = {k: endpoint(k) for k in self.inputs}
        controls = {k: p for k, p in inputs.items() if p.port in entries[p.node].instance.constants}
        return Subgraph(members, wires, inputs, {k: endpoint(k) for k in self.outputs}, controls)

    def describe(self, entries, links, nodes):
        ins, outs = self.choices(entries, links)
        controls, parameters = [], []
        for key in self.inputs:
            p = endpoint(key)
            local = next((v for v in nodes[p.node]["parameters"] if v["name"] == p.port), None)
            if local:
                controls.append(dict(local, name=key))
            parameters.append(dict(name=key, type=ins[key]["type"], unit=local and local["unit"],
                                   kind="configurable" if local else "required"))
        children = [nodes[n] for n in sorted(self.members)]
        states = [n["state"] for n in children]
        published = self.published(entries)
        summaries = {}
        for key, (_, value) in published.items():
            p = endpoint(key)
            port = next(o for o in entries[p.node].instance.definition.outputs if o.id == p.port)
            summaries[key] = brief_value(port.type, value)
        missing = [address(n["id"], k) for n in children for k in n["state"]["missing_inputs"]]
        effects = [n["definition"]["effect"] for n in children if n["definition"]["effect"]]
        return dict(id=self.id, x=min(n["x"] for n in children), y=min(n["y"] for n in children),
                    compound=dict(members=sorted(self.members), inputs=ins, outputs=outs),
                    expanded=self.expanded, subgraph=None, source=False,
                    unavailable=next((n["unavailable"] for n in children if n["unavailable"]), None),
                    definition=dict(id=self.id, name=self.name, category="Compound", version="1",
                                    parameters=parameters, effect=" · ".join(effects) or None,
                                    inputs=[dict(id=k, type=ins[k]["type"]) for k in self.inputs],
                                    outputs=[dict(id=k, type=outs[k]["type"]) for k in self.outputs]),
                    parameters=controls, results=summaries or None,
                    result_keys={k: token.hex() for k, (token, _) in published.items()},
                    state=dict(has_result=bool(published), dirty=any(s["dirty"] for s in states) or self.held is not None,
                               running=any(s["running"] for s in states), missing_inputs=missing,
                               error=next((s["error"] for s in states if s["error"]), None),
                               cancelled=any(s["cancelled"] for s in states),
                               upstream_dirty=any(s["upstream_dirty"] for s in states)))


def validate(groups, entries, links):
    if len(groups) > 1024:
        raise ValueError("too many compounds")
    seen = []
    for group in groups.values():
        if (not re.fullmatch(r"c[1-9][0-9]{0,8}", group.id) or type(group.expanded) is not bool
                or not group.name.strip() or len(group.name) > 80 or any(ord(c) < 32 for c in group.name)):
            raise ValueError("invalid compound ID, name or display state")
        members = group.members
        if len(members) < 2 or not members <= entries.keys():
            raise ValueError("a compound requires at least two existing leaf nodes, never recursive references")
        for other in seen:
            if not members.isdisjoint(other) and not (members < other or other < members):
                raise ValueError("recursive, duplicate or partially overlapping compounds are not allowed")
        seen.append(members)
        ins, outs = group.choices(entries, links)
        for keys, options in ((group.inputs, ins), (group.outputs, outs)):
            if (len(set(keys)) != len(keys) or not set(keys) <= options.keys()
                    or any(v["required"] and k not in keys for k, v in options.items())):
                raise ValueError("invalid boundary or missing required connection")
        if not group.outputs or (group.held and set(group.held) != set(group.outputs)):
            raise ValueError("choose at least one output and preserve complete publications")
        group.interface(entries, links)
    if any(sum(n in g for g in seen) > 24 for n in entries):
        raise ValueError("compound nesting exceeds 24 levels")
