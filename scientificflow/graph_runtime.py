"""Single-board DAG, explicit execution and latest-success state.

The synchronous run methods are intended for a caller-owned worker thread when
used with a UI. No editing or inspection operation calls analysis functions.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from graphlib import CycleError, TopologicalSorter
from heapq import heappop, heappush
from threading import Condition, RLock, Thread
from time import perf_counter
from secrets import token_hex
from types import MappingProxyType
from typing import TypeVar

from scientificflow.structure import Structure
from scientificflow.compound import Compound, endpoint, validate as validate_compounds
from scientificflow.function_library import FunctionDefinition, NodeInstance, Port
from scientificflow.object_system import FileObject, TypeSpec, ValueTypeError, brief_value, digest_parts, text_bytes
from scientificflow.result_objects import write_object, preview_value

T = TypeVar("T")


def invoke_once(function: Callable[..., T], /, **inputs: object) -> T:
    """Invoke the supplied trusted callable once with named arguments."""
    return function(**inputs)


def invoke_node(instance: NodeInstance, inputs: Mapping[str, object]) -> dict[str, object]:
    """Bind/validate all inputs, call once, and return all validated outputs.

    Does not publish partial results or maintain execution state; Graph owns
    the commit boundary.
    """
    definition = instance.definition
    if definition.effect is not None:
        raise GraphValidationError("declared side effects require an authorized Graph execution")
    kwargs = instance.bind(inputs)
    return _invoke_bound(definition, kwargs, stored=False)


def _invoke_bound(definition: FunctionDefinition, kwargs: dict, log=None, *, stored=True) -> dict[str, object]:
    if definition.runtime_key and log is not None:
        result = definition.function.execute(kwargs, log)
    else:
        result = invoke_once(definition.function, **kwargs)
    if definition.split_output:
        if type(result) is not tuple or len(result) != len(definition.outputs):
            raise ValueTypeError(f"{definition.id}: expected tuple of {len(definition.outputs)} outputs")
        values = result
    else:
        values = (result,)
    return {
        port.id: port.type.snapshot(value, f"output {port.id}", stored=stored)
        for port, value in zip(definition.outputs, values)
    }


class GraphValidationError(ValueError):
    """Invalid graph edit or incomplete execution plan."""


class GraphBusyError(RuntimeError):
    """A run is active; structural edits or overlapping runs are not allowed."""


@dataclass(frozen=True, slots=True)
class Connection:
    source_node: str
    source_port: str
    target_node: str
    target_port: str


@dataclass(frozen=True, slots=True)
class ExecutionPlan:
    # Candidate order. Clean nodes are evaluated again after ancestors commit.
    order: tuple[str, ...]
    target: str | None
    targets: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class EffectRequest:
    id: str
    node_id: str
    name: str
    effect: str
    inputs: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True, slots=True)
class ExecutionProgress:
    phase: str
    executed: tuple[str, ...]
    skipped: tuple[str, ...]
    next_node: str | None
    authorization: EffectRequest | None
    pause_id: str | None
    poll_key: str | None
    body_call: str | None = None


@dataclass(frozen=True, slots=True)
class NodeState:
    has_result: bool
    dirty: bool
    running: bool
    error: str | None
    cancelled: bool
    missing_inputs: tuple[str, ...]
    upstream_dirty: bool


@dataclass(frozen=True, slots=True)
class RunReport:
    plan: ExecutionPlan
    outcome: str
    executed: tuple[str, ...]
    skipped: tuple[str, ...]
    failed_node: str | None = None
    error: str | None = None
    cancelled_node: str | None = None


@dataclass(frozen=True, slots=True)
class NodeView:
    """Bounded, detached read model for any Graph Editor implementation."""
    id: str
    definition: FunctionDefinition
    state: NodeState
    # For each Constant: summary, optional lossless scalar editor text, editable.
    parameters: dict[str, tuple[str, str | None, bool]]
    summaries: dict[str, str] | None
    result_keys: dict[str, str]
    source: bool = False
    unavailable: str | None = None
    subgraph: dict | None = None


@dataclass(frozen=True, slots=True)
class GraphView:
    nodes: tuple[NodeView, ...]
    connections: tuple[Connection, ...]
    active: bool
    stop_requested: bool
    execution: ExecutionProgress


@dataclass(frozen=True, slots=True)
class _Success:
    # Only the most recent successful outputs and compact semantic signatures.
    outputs: dict[str, object]
    signature: bytes
    port_tokens: dict[str, bytes]


@dataclass(slots=True)
class _Entry:
    instance: NodeInstance
    definition_key: bytes
    last: _Success | None = None
    error: str | None = None
    cancelled: bool = False
    source: bool = False
    unavailable: str | None = None
    external: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class NodeRecord:
    """Detached current instance state, not a history or execution plan.

    The definition is a trusted in-memory reference or a non-executable
    placeholder reconstructed from a validated project manifest.
    """
    id: str
    definition: FunctionDefinition
    constants: dict[str, object]
    outputs: dict[str, object] | None
    signature: bytes | None
    error: str | None
    cancelled: bool
    source: bool
    unavailable: str | None
    external: tuple[str, ...] = ()


def _source_guard():
    raise GraphValidationError("data sources are stored values, not executable functions")


def _definition_key(definition: FunctionDefinition) -> bytes:
    """Version and computational interface only; no display labels or layout."""
    parameters = []
    for p in definition.parameters:
        fixed = p.type.fingerprint(p._default) if p.kind == "fixed" else b""
        parameters.append(digest_parts(text_bytes(p.name), text_bytes(p.type.id),
                                       text_bytes(p.kind), fixed))
    outputs = [digest_parts(text_bytes(p.id), text_bytes(p.type.id)) for p in definition.outputs]
    parts = (b"definition", text_bytes(definition.id), text_bytes(definition.version),
                        digest_parts(*parameters), digest_parts(*outputs),
                        b"split" if definition.split_output else b"single")
    # Preserve signatures of existing pure definitions across project versions.
    if definition.effect is not None:
        parts += (b"effect", text_bytes(definition.effect))
    return digest_parts(*parts)


def same_computational_definition(left: FunctionDefinition, right: FunctionDefinition) -> bool:
    """Exact version and computational interface (including fixed values)."""
    return (tuple((p.name, p.type, p.kind) for p in left.parameters)
            == tuple((p.name, p.type, p.kind) for p in right.parameters)
            and left.outputs == right.outputs
            and _definition_key(left) == _definition_key(right))


class Graph:
    """Owns instances and links of one DAG, independent of other boards.

    All structure and configuration edits go through this API. Only run_node
    and run_all call registered functions.
    """

    def __init__(self) -> None:
        self.compounds: dict[str, Compound] = {}
        self._entries: dict[str, _Entry] = {}
        self._links: dict[tuple[str, str], Connection] = {}
        self._lock = RLock()
        self._condition = Condition(self._lock)
        self._active = False
        self._running_node: str | None = None
        self._stop_requested = False
        self._pause_requested = False
        self._paused = False
        self._step_budget: int | None = None
        self._authorization: EffectRequest | None = None
        self._authorized = False
        self._executed: list[str] = []
        self._skipped: list[str] = []
        self._next_node: str | None = None
        self._plan_id: str | None = None
        self._pause_id: str | None = None
        self._run_log: list[dict] = []
        self._body_call: str | None = None

    def fork_for_edit(self) -> Graph:
        """Stage idle edits without copying immutable successful arrays or running nodes."""
        with self._lock:
            self._assert_idle()
            staged = Graph()
            staged.compounds = self.compounds.copy()
            staged._links = self._links.copy()
            staged._run_log = self.run_log()
            for key, entry in self._entries.items():
                old = entry.instance
                constants = {name: c._for_run() for name, c in old.constants.items()}
                instance = NodeInstance(old.id, old.definition, MappingProxyType(constants))
                staged._entries[key] = replace(entry, instance=instance)
            return staged

    def run_log(self):
        with self._lock:
            return [row.copy() for row in self._run_log]

    def _record(self, node, status, started=None, detail=""):
        with self._lock:
            self._run_log.append(dict(node=node, status=status,
                                      ms=None if started is None else round((perf_counter()-started)*1000, 2),
                                      detail=detail[-4096:]))
            del self._run_log[:-100]

    def bind_loaded(self, definitions):
        """Resolve only unavailable instances matching their saved contracts."""
        with self._lock:
            self._assert_idle()
            count = 0
            for entry in self._entries.values():
                old = entry.instance
                frame = old.definition.function
                if isinstance(frame, Structure):
                    resolved = frame.rebind(definitions, same_computational_definition)
                    if resolved != frame:
                        definition = replace(old.definition, function=resolved)
                        entry.instance = NodeInstance(old.id, definition, old.constants)
                        count += 1
                    continue
                new = definitions.get(old.definition.id)
                if entry.unavailable and new and same_computational_definition(old.definition, new):
                    entry.instance = NodeInstance(old.id, new, old.constants)
                    entry.unavailable = None
                    count += 1
            return count

    @property
    def node_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._entries)

    @property
    def connections(self) -> tuple[Connection, ...]:
        with self._lock:
            return tuple(self._links.values())

    @property
    def active(self) -> bool:
        with self._lock:
            return self._active

    @property
    def active_plan_id(self) -> str | None:
        """Transient identity for read-only tabs while project editing is locked."""
        with self._lock:
            return self._plan_id if self._active else None

    @property
    def stop_requested(self) -> bool:
        with self._lock:
            return self._stop_requested

    def _assert_idle(self) -> None:
        if self._active:
            raise GraphBusyError("execution is active")

    def _entry(self, node_id: str) -> _Entry:
        try:
            return self._entries[node_id]
        except KeyError as exc:
            raise GraphValidationError(f"unknown node: {node_id!r}") from exc

    def add_node(self, node_id: str, definition: FunctionDefinition) -> str:
        with self._lock:
            self._assert_idle()
            if node_id in self._entries:
                raise GraphValidationError(f"duplicate node ID: {node_id!r}")
            instance = definition.instantiate(node_id)
            # Reject unsupported configuration values before changing the graph.
            for constant in instance.constants.values():
                constant.fingerprint()
            self._entries[node_id] = _Entry(instance, _definition_key(definition))
            return node_id

    def add_source(self, node_id: str, spec: TypeSpec, value: object) -> str:
        """Publish an independent, immutable data-only source immediately."""
        with self._lock:
            self._assert_idle()
            if node_id in self._entries:
                raise GraphValidationError(f"duplicate node ID: {node_id!r}")
            detached = spec.snapshot(value, stored=True)
            definition = FunctionDefinition(
                "scientificflow.data_source", "1", "Data source", "Data",
                _source_guard, (), (Port("result", spec),), False,
            )
            instance = definition.instantiate(node_id)
            key = _definition_key(definition)
            signature = self._signature(instance, key)
            token = digest_parts(b"data-source", spec.fingerprint(detached))
            self._entries[node_id] = _Entry(
                instance, key, _Success({"result": detached}, signature, {"result": token}),
                source=True,
            )
            return node_id

    def capture(self, node_ids: tuple[str, ...] | None = None
                ) -> tuple[tuple[NodeRecord, ...], tuple[Connection, ...]]:
        """Detach selected current state and internal links without execution."""
        return self._capture(node_ids, detach=True)

    def _capture(self, node_ids, *, detach):
        # Internal read-only writers and private staging graphs may pin outputs.
        # Clipboard and public capture always detach before exposing the data.
        with self._lock:
            self._assert_idle()
            if node_ids is not None and (not node_ids or len(set(node_ids)) != len(node_ids)):
                raise GraphValidationError("selection must contain unique node IDs")
            selected = set(self._entries if node_ids is None else node_ids)
            if not selected <= self._entries.keys():
                raise GraphValidationError("selection contains an unknown node")
            records = []
            for node_id, entry in self._entries.items():
                if node_id not in selected:
                    continue
                records.append(NodeRecord(
                    node_id, entry.instance.definition,
                    {name: value.value if detach else value._value
                     for name, value in entry.instance.constants.items()},
                    (self.last_result(node_id) if detach else
                     entry.last.outputs if entry.last else None),
                    None if entry.last is None else entry.last.signature,
                    entry.error, entry.cancelled, entry.source, entry.unavailable, entry.external,
                ))
            links = tuple(link for link in self._links.values()
                          if link.source_node in selected and link.target_node in selected)
            return tuple(records), links

    def set_compounds(self, groups):
        with self._lock:
            self._assert_idle()
            candidate = {g.id: g for g in groups}
            if len(candidate) != len(groups):
                raise GraphValidationError("duplicate compound ID")
            try:
                validate_compounds(candidate, self._entries, self._links)
            except (ValueError, KeyError, TypeError) as exc:
                raise GraphValidationError(str(exc)) from exc
            self._topological_order(self._links, candidate)
            self.compounds = candidate

    def _sync_boundaries(self):
        self.compounds = {k: g.sync(self._entries, self._links) for k, g in self.compounds.items()}

    def append_records(self, records: tuple[NodeRecord, ...], links: tuple[Connection, ...],
                       compounds: tuple[Compound, ...] = ()) -> None:
        """Validate and publish a detached batch atomically, with no invocation.

        The staging graph shares existing immutable entries only until commit;
        it never edits their constants, results or connections.
        """
        with self._lock:
            self._assert_idle()
            staging = Graph()
            staging._entries = dict(self._entries)
            staging._links = dict(self._links)
            created = set()
            for record in records:
                definition = record.definition
                if record.id in staging._entries:
                    raise GraphValidationError("duplicate restored node ID")
                created.add(record.id)
                if record.source:
                    if record.external:
                        raise GraphValidationError("a data source cannot have open inputs")
                    if (record.unavailable is not None or definition.inputs
                            or definition.parameters or len(definition.outputs) != 1
                            or definition.outputs[0].id != "result" or record.outputs is None
                            or set(record.outputs) != {"result"} or record.constants
                            or record.error is not None or record.cancelled
                            or type(record.signature) is not bytes or len(record.signature) != 32):
                        raise GraphValidationError("invalid restored data source")
                    staging.add_source(record.id, definition.outputs[0].type, record.outputs["result"])
                    continue
                staging.add_node(record.id, definition)
                entry = staging._entries[record.id]
                entry.unavailable = record.unavailable
                if (len(set(record.external)) != len(record.external)
                        or not set(record.external) <= entry.instance.constants.keys()):
                    raise GraphValidationError("invalid external input declaration")
                if set(record.constants) != set(entry.instance.constants):
                    raise GraphValidationError("restored Constant names do not match definition")
                for name, value in record.constants.items():
                    staging.set_parameter(record.id, name, value)
                # Loading a saved Constant is not consent to replace a missing driver.
                entry.external = record.external
                if record.outputs is not None:
                    if (type(record.signature) is not bytes or len(record.signature) != 32
                            or set(record.outputs) != {p.id for p in definition.outputs}):
                        raise GraphValidationError("invalid successful output record")
                    outputs = {p.id: p.type.snapshot(record.outputs[p.id], stored=True) for p in definition.outputs}
                    tokens = {p.id: digest_parts(record.signature, text_bytes(p.id),
                                                 p.type.fingerprint(outputs[p.id]))
                              for p in definition.outputs}
                    entry.last = _Success(outputs, record.signature, tokens)
                elif record.signature is not None:
                    raise GraphValidationError("a missing result cannot have a success signature")
                entry.error = record.error
                entry.cancelled = record.cancelled
            seen = set()
            for link in links:
                key = (link.target_node, link.target_port)
                if key in seen or link.source_node not in created or link.target_node not in created:
                    raise GraphValidationError("invalid restored internal links")
                seen.add(key)
                if link.target_port in staging._entries[link.target_node].external:
                    raise GraphValidationError("an open input cannot also be connected")
                staging._validate_ports(link)
                staging._links[key] = link
            # All restored endpoints belong to this batch. Check for cycles
            # once on the fully staged candidate, before changing the live DAG.
            staging.set_compounds((*self.compounds.values(), *compounds))
            self._entries, self._links = staging._entries, staging._links
            self.compounds = staging.compounds

    def _stored_output(self, node_id: str, port_id: str, expected: str | None = None) -> tuple[TypeSpec, object]:
        if group := self.compounds.get(node_id):
            result = group.published(self._entries).get(port_id)
            if result is None:
                raise GraphValidationError("no complete compound result yet")
            if expected is not None and result[0].hex() != expected:
                raise GraphValidationError("Result changed. Refresh before copying or exporting.")
            p = endpoint(port_id)
            return self._port(self.definition(p.node).outputs, p.port, "output").type, result[1]
        entry = self._entry(node_id)
        port = self._port(entry.instance.definition.outputs, port_id, "output")
        if entry.last is None:
            raise GraphValidationError("no successful result yet")
        if expected is not None and entry.last.port_tokens[port_id].hex() != expected:
            raise GraphValidationError("Result changed. Refresh before copying or exporting.")
        return port.type, entry.last.outputs[port_id]

    def copy_output(self, node_id: str, port_id: str, new_id: str, expected: str | None = None) -> str:
        """Copy exactly one last-success output, independent of its producer."""
        with self._lock:
            self._assert_idle()
            spec, value = self._stored_output(node_id, port_id, expected)
            return self.add_source(new_id, spec, value)

    def preview_result(self, node_id: str, port_id: str, path=(), offset=0) -> dict:
        with self._lock:
            spec, value = self._stored_output(node_id, port_id)
            data = preview_value(spec, value, path, offset)
            if group := self.compounds.get(node_id):
                states = self.states()
                return {**data, "old": group.held is not None or any(states[n].dirty for n in group.members),
                        "source": False, "result_key": group.published(self._entries)[port_id][0].hex()}
            state = self.states()[node_id]
            entry = self._entry(node_id)
            return {**data, "old": state.dirty, "source": entry.source,
                    "result_key": entry.last.port_tokens[port_id].hex()}

    def export_result(self, node_id: str, port_id: str, expected: str | None = None) -> bytes:
        import io
        output = io.BytesIO()
        self.write_result(output, node_id, port_id, expected)
        return output.getvalue()

    def write_result(self, output, node_id, port_id, expected=None):
        # Stored values are detached and never mutated by Graph; a local
        # reference pins this successful result even if a later run commits.
        with self._lock:
            spec, value = self._stored_output(node_id, port_id, expected)
        write_object(output, spec, value)

    def remove_node(self, node_id: str) -> None:
        self.remove_nodes((node_id,))

    def remove_nodes(self, node_ids: tuple[str, ...]) -> None:
        with self._lock:
            self._assert_idle()
            removed = set(node_ids)
            if not removed or len(removed) != len(node_ids) or not removed <= self._entries.keys():
                raise GraphValidationError("select unique existing nodes")
            groups = [replace(g, members=g.members - removed) for g in self.compounds.values()
                      if not g.members <= removed]
            if any(len(g.members) < 2 for g in groups) or len({g.members for g in groups}) != len(groups):
                raise GraphValidationError("ungroup first to avoid losing a compound boundary")
            self._links = {key: link for key, link in self._links.items()
                           if link.source_node not in removed and link.target_node not in removed}
            for node_id in removed:
                del self._entries[node_id]
            self.compounds = {g.id: g for g in groups}
            self._sync_boundaries()

    def definition(self, node_id: str) -> FunctionDefinition:
        with self._lock:
            return self._entry(node_id).instance.definition

    def edit_structure(self, node_id, definition):
        """Replace the local DAG only when links and prior outputs map losslessly."""
        with self._lock:
            self._assert_idle()
            entry = self._entry(node_id)
            old = entry.instance
            if (not isinstance(old.definition.function, Structure)
                    or not isinstance(definition.function, Structure) or old.definition.id != definition.id):
                raise GraphValidationError("select a structure of the same kind")
            if any(node_id in g.members for g in self.compounds.values()):
                raise GraphValidationError("ungroup before changing a structure interface")
            if old.definition.outputs != definition.outputs and (entry.last is not None or
                    any(link.source_node == node_id for link in self._links.values())):
                raise GraphValidationError("output types or count changed; place a new structure to preserve results and links")
            ports = {p.id: p.type for p in definition.inputs}
            for port in old.definition.inputs:
                if ((node_id, port.id) in self._links or port.id in entry.external) and ports.get(port.id) != port.type:
                    raise GraphValidationError(f"disconnect or resolve {port.id} first")
            constants = dict(definition.instantiate(node_id).constants)
            for name, value in old.constants.items():
                if name in constants and constants[name].type == value.type:
                    constants[name] = value
            for value in constants.values():
                value.fingerprint()
            candidate = NodeInstance(node_id, definition, constants)
            entry.definition_key = _definition_key(definition)
            entry.instance = candidate
            entry.error = None
            entry.cancelled = False

    def replace_definition(self, node_id: str, definition: FunctionDefinition) -> None:
        """Explicit update only. Never guess how to migrate incompatible ports."""
        with self._lock:
            self._assert_idle()
            entry = self._entry(node_id)
            if entry.source:
                raise GraphValidationError("data source definition is immutable")
            old = entry.instance.definition
            if definition is old:
                return
            if old.id != definition.id or old.version == definition.version:
                raise GraphValidationError("replacement requires the same definition ID and a different version")
            old_params = tuple((p.name, p.kind, p.type) for p in old.parameters)
            new_params = tuple((p.name, p.kind, p.type) for p in definition.parameters)
            if (old_params != new_params or old.outputs != definition.outputs
                    or old.split_output != definition.split_output):
                raise GraphValidationError("replacement must retain the same computational port interface")
            key = _definition_key(definition)
            entry.instance = NodeInstance(node_id, definition, entry.instance.constants)
            entry.definition_key = key
            entry.unavailable = None
            entry.error = None
            entry.cancelled = False

    @staticmethod
    def _port(ports: tuple[Port, ...], port_id: str, direction: str) -> Port:
        for port in ports:
            if port.id == port_id:
                return port
        raise GraphValidationError(f"unknown {direction} port: {port_id!r}")

    def _validate_ports(self, link: Connection) -> None:
        source = self._port(self._entry(link.source_node).instance.definition.outputs,
                            link.source_port, "output")
        target = self._port(self._entry(link.target_node).instance.definition.inputs,
                            link.target_port, "input")
        if not target.type.accepts(source.type):
            raise GraphValidationError(f"incompatible ports: {source.type.id} -> {target.type.id}")

    def connect(self, source_node: str, source_port: str,
                target_node: str, target_port: str) -> Connection:
        with self._lock:
            self._assert_idle()
            key = (target_node, target_port)
            link = Connection(source_node, source_port, target_node, target_port)
            self._validate_ports(link)
            if self._links.get(key) == link:
                return link
            if key in self._links:
                raise GraphValidationError(f"input already connected: {target_node}.{target_port}")
            candidate = dict(self._links)
            candidate[key] = link
            self._topological_order(candidate)  # validate before committing
            self._links = candidate
            entry = self._entries[target_node]
            entry.external = tuple(p for p in entry.external if p != target_port)
            self._sync_boundaries()
            return link

    def disconnect_many(self, links: tuple[Connection, ...]) -> None:
        """Disconnect exactly the displayed edges or leave the graph unchanged."""
        with self._lock:
            self._assert_idle()
            targets = {(link.target_node, link.target_port) for link in links}
            if not links or len(targets) != len(links) or any(
                self._links.get((l.target_node, l.target_port)) != l for l in links
            ):
                raise GraphValidationError("selection contains missing, changed or duplicate links")
            for target in targets:
                del self._links[target]
            self._sync_boundaries()

    def disconnect(self, target_node: str, target_port: str) -> bool:
        with self._lock:
            self._assert_idle()
            self._port(self._entry(target_node).instance.definition.inputs, target_port, "input")
            removed = self._links.pop((target_node, target_port), None) is not None
            self._sync_boundaries()
            return removed

    def parameter_value(self, node_id: str, name: str) -> object:
        with self._lock:
            constant = self._entry(node_id).instance.constants.get(name)
            if constant is None:
                raise GraphValidationError(f"not a Configurable parameter: {node_id}.{name}")
            return constant.value

    def parameter_editable(self, node_id: str, name: str) -> bool:
        with self._lock:
            entry = self._entry(node_id)
            return (not self._active and name in entry.instance.constants
                    and (node_id, name) not in self._links)

    def set_parameter(self, node_id: str, name: str, value: object) -> None:
        with self._lock:
            self._assert_idle()
            if not self.parameter_editable(node_id, name):
                raise GraphValidationError(f"not an editable local Constant: {node_id}.{name}")
            self._entry(node_id).instance.constants[name].set(value, require_fingerprint=True)
            entry = self._entries[node_id]
            entry.external = tuple(p for p in entry.external if p != name)

    def use_local(self, node_id: str, name: str) -> None:
        """Explicitly opt back into the retained Constant on a flow boundary."""
        with self._lock:
            self._assert_idle()
            entry = self._entry(node_id)
            if name not in entry.external:
                raise GraphValidationError("this input is not awaiting an external value")
            entry.external = tuple(p for p in entry.external if p != name)

    def _predecessors(self, links: Mapping[tuple[str, str], Connection], groups=None) -> dict[str, set[str]]:
        result = {node: set() for node in self._entries}
        for link in links.values():
            result[link.target_node].add(link.source_node)
        # A consumer outside a boundary waits for the whole internal DAG.
        # This also rejects feedback introduced by contracting a non-convex selection.
        for group in (self.compounds if groups is None else groups).values():
            for link in links.values():
                if link.source_node in group.members and link.target_node not in group.members:
                    result[link.target_node].update(group.members)
        return result

    def _topological_order(self, links: Mapping[tuple[str, str], Connection], groups=None) -> tuple[str, ...]:
        sorter = TopologicalSorter(self._predecessors(links, groups))
        try:
            sorter.prepare()
        except CycleError as exc:
            raise GraphValidationError("connection would create a data dependency cycle") from exc
        rank = {node: i for i, node in enumerate(self._entries)}
        ready = []
        order = []
        # Always prefer the earliest-created currently ready node; edge insertion
        # order and node ID spelling never determine scheduling.
        while sorter.is_active():
            for node in sorter.get_ready():
                heappush(ready, (rank[node], node))
            _, node = heappop(ready)
            order.append(node)
            sorter.done(node)
        return tuple(order)

    def _inactive_inputs(self, instance, *, planning=False):
        frame = instance.definition.function
        if not isinstance(frame, Structure) or frame.kind != "if":
            return set()
        link = self._links.get((instance.id, "condition"))
        if link is None:
            return frame.inactive(instance.constants["condition"].value)
        if planning:
            # The upstream boolean may change during this plan. Validate the
            # selected arm as soon as its actual condition is available.
            return frame.branches[0].ports() | frame.branches[1].ports()
        last = self._entries[link.source_node].last
        return frame.inactive(last.outputs[link.source_port] if last else None)

    def _missing(self, instance: NodeInstance, *, planning=False) -> tuple[str, ...]:
        inactive = self._inactive_inputs(instance, planning=planning)
        missing = tuple(p.id for p in instance.definition.required_inputs
                        if (instance.id, p.id) not in self._links) + self._entries[instance.id].external
        return tuple(name for name in missing if name not in inactive)

    def _active_links(self, unresolved=()):
        """Keep the complete DAG for cycle checks, filter only for demand and status."""
        inactive = {}
        for node, entry in self._entries.items():
            body = entry.instance.definition.function
            if isinstance(body, Structure) and body.kind == "if":
                inactive[node] = self._inactive_inputs(entry.instance, planning=node in unresolved)
        if not inactive:
            return self._links
        return {key: link for key, link in self._links.items()
                if link.target_port not in inactive.get(link.target_node, ())}

    def _demand(self, order, targets, unresolved):
        # Run All starts from sinks in the original graph. Removing an unused
        # edge must never turn its branch-only producer into a new sink.
        active = self._active_links(unresolved)
        if active is self._links:
            return set(order)
        required = set()
        roots = targets or set(order).difference(l.source_node for l in self._links.values())
        pending = list(roots)
        parents = self._predecessors(active)
        while pending:
            node = pending.pop()
            if node not in required:
                required.add(node)
                pending.extend(parents[node])
        return required

    def _conditions(self, order):
        return {n: self._links[n, "condition"].source_node for n in order
                if (n, "condition") in self._links
                and isinstance(self._entries[n].instance.definition.function, Structure)}

    def _routed_order(self, plan):
        """Filter a frozen candidate plan, reconsidering demand after each selector.

        The selector can be newer than its branch inputs in creation order.
        Restart the ordered scan after it commits, never executing a node twice.
        """
        unresolved = self._conditions(plan.order)
        done = set()
        while True:
            required = self._demand(plan.order, plan.targets, unresolved)
            for node in plan.order:
                if node in done or node not in required:
                    continue
                yield node
                done.add(node)
                if node in unresolved.values():
                    unresolved = {n: src for n, src in unresolved.items() if src != node}
                    break
            else:
                return

    def _rebase_snapshot(self, original: dict[str, NodeState]) -> None:
        """Only for a detached selection whose current inputs became data sources.

        Recompute signatures in dependency order without invoking functions.
        Never certify an old output against a newer boundary value.
        """
        with self._lock:
            self._assert_idle()
            # Only newly created boundary sources have IDs absent from the
            # original graph. Unrelated branches keep their original signatures.
            affected = set(self._entries).difference(original)
            predecessors = self._predecessors(self._links)
            for node in self._topological_order(self._links):
                if affected.isdisjoint(predecessors[node]):
                    continue
                affected.add(node)
                entry = self._entries[node]
                last = entry.last
                if entry.source or last is None:
                    continue
                if original[node].dirty:
                    signature = digest_parts(b"stale-snapshot", last.signature)
                else:
                    signature = self._signature(entry.instance, entry.definition_key)
                tokens = {p.id: digest_parts(signature, text_bytes(p.id),
                                              p.type.fingerprint(last.outputs[p.id]))
                          for p in entry.instance.definition.outputs}
                entry.last = _Success(last.outputs, signature, tokens)

    def _plan(self, targets: tuple[str, ...]) -> ExecutionPlan:
        order = self._topological_order(self._links)
        if any(n in self.compounds for n in targets):
            expanded = set()
            for target in targets:
                if group := self.compounds.get(target):
                    # Explicitly run each terminal, reusing clean ancestors.
                    parents = {l.source_node for l in self._links.values() if l.target_node in group.members}
                    expanded.update(group.members - parents)
                else:
                    expanded.add(target)
            targets = tuple(expanded)
        if targets:
            if len(set(targets)) != len(targets):
                raise GraphValidationError("selection must contain unique node IDs")
            for target in targets:
                self._entry(target)
            predecessors = self._predecessors(self._links)
            needed, pending = set(), list(targets)
            while pending:
                node = pending.pop()
                if node not in needed:
                    needed.add(node)
                    pending.extend(predecessors[node])
            order = tuple(node for node in order if node in needed)
        required = self._demand(order, targets, self._conditions(order))
        missing = [(node, p) for node in order if node in required
                   for p in self._missing(self._entries[node].instance, planning=True)]
        if missing:
            raise GraphValidationError("missing Required inputs: " +
                                       ", ".join(f"{node}.{port}" for node, port in missing))
        unavailable = [(node, self._entries[node].unavailable) for node in order
                       if node in required and self._entries[node].unavailable is not None]
        if unavailable:
            raise GraphValidationError("unavailable function definition: " +
                                       "; ".join(f"{node}: {reason}" for node, reason in unavailable))
        ordered_targets = tuple(node for node in order if node in targets)
        return ExecutionPlan(order, ordered_targets[0] if len(ordered_targets) == 1 else None, ordered_targets)

    def plan_node(self, target: str) -> ExecutionPlan:
        with self._lock:
            return self._plan((target,))

    def plan_selected(self, targets: tuple[str, ...]) -> ExecutionPlan:
        with self._lock:
            if not targets:
                raise GraphValidationError("select at least one target node")
            return self._plan(tuple(targets))

    def plan_all(self) -> ExecutionPlan:
        with self._lock:
            return self._plan(())

    def _signature(self, instance: NodeInstance, definition_key: bytes) -> bytes:
        pieces = []
        inactive = self._inactive_inputs(instance)
        if isinstance(instance.definition.function, Structure):
            for step in instance.definition.function.steps():
                if step.definition.runtime_key or step.unavailable:
                    pieces.append(digest_parts(text_bytes(step.id), step.definition.runtime_key,
                                               b"missing" if step.unavailable else b"loaded"))
        if instance.definition.runtime_key:
            pieces.append(digest_parts(b"python-runtime", instance.definition.runtime_key))
        for port in instance.definition.inputs:
            if port.id in inactive:
                continue
            link = self._links.get((instance.id, port.id))
            if link is None:
                constant = instance.subgraph.local_constant(port.id)
                assert constant is not None
                content = digest_parts(b"local", constant.fingerprint())
            else:
                record = self._entries[link.source_node].last
                assert record is not None
                # Semantics, not instance IDs: equivalent rewiring is not a
                # computational change. The token includes selected port content.
                content = digest_parts(b"linked", record.port_tokens[link.source_port])
            pieces.append(digest_parts(text_bytes(port.id), content))
        return digest_parts(b"call", definition_key, *pieces)

    @staticmethod
    def _needs_run(entry: _Entry, signature: bytes) -> bool:
        return (entry.last is None or entry.error is not None or entry.cancelled
                or entry.last.signature != signature)

    def states(self) -> dict[str, NodeState]:
        with self._lock:
            result = {}
            predecessors = self._predecessors(self._active_links())
            for node_id in self._topological_order(self._links):
                entry = self._entries[node_id]
                missing = self._missing(entry.instance)
                upstream_dirty = any(result[node].dirty for node in predecessors[node_id])
                dirty = (entry.unavailable is not None or bool(missing) or upstream_dirty
                         or self._needs_run(entry, self._signature(entry.instance, entry.definition_key)))
                result[node_id] = NodeState(
                    entry.last is not None, dirty, self._running_node == node_id,
                    entry.error, entry.cancelled, missing, upstream_dirty,
                )
            return result

    def state(self, node_id: str) -> NodeState:
        with self._lock:
            self._entry(node_id)
            return self.states()[node_id]

    def last_result(self, node_id: str) -> dict[str, object] | None:
        """Read detached outputs even when stale or failed; None means never run."""
        with self._lock:
            entry = self._entry(node_id)
            if entry.last is None:
                return None
            return {p.id: p.type.snapshot(entry.last.outputs[p.id])
                    for p in entry.instance.definition.outputs}

    def view(self) -> GraphView:
        """Consistent, bounded snapshot; does not copy/serialize raw arrays."""
        with self._lock:
            states = self.states()
            nodes = []
            for node_id, entry in self._entries.items():
                definition = entry.instance.definition
                params = {
                    name: (*constant.describe(), (node_id, name) not in self._links)
                    for name, constant in entry.instance.constants.items()
                }
                summaries = (None if entry.last is None else
                             {p.id: brief_value(p.type, entry.last.outputs[p.id])
                              for p in definition.outputs})
                inner = entry.instance.subgraph.describe({p.id for p in definition.inputs
                                                          if (node_id, p.id) in self._links}) if params else None
                keys = {} if entry.last is None else {p: token.hex() for p, token in entry.last.port_tokens.items()}
                nodes.append(NodeView(node_id, definition, states[node_id], params, summaries, keys,
                                      entry.source, entry.unavailable, inner))
            return GraphView(tuple(nodes), tuple(self._links.values()), self._active,
                             self._stop_requested, self.execution_progress())

    def execution_progress(self) -> ExecutionProgress:
        with self._lock:
            phase = ("idle" if not self._active else "stopping" if self._stop_requested else
                     "awaiting_authorization" if self._authorization is not None else
                     "paused" if self._paused else "pausing" if self._pause_requested else "running")
            # Ephemeral control identifiers never participate in computation or persistence.
            poll_key = None
            if self._active:
                poll_key = (f"{self._plan_id}:{phase}:{len(self._executed)}:{len(self._skipped)}:"
                            f"{self._next_node}:{self._running_node}:{self._pause_id}:{self._body_call}")
            return ExecutionProgress(phase, tuple(self._executed), tuple(self._skipped),
                                     self._next_node, self._authorization, self._pause_id, poll_key, self._body_call)

    def request_stop(self) -> bool:
        """Cooperative stop. An already-running Python function may continue."""
        with self._lock:
            if not self._active:
                return False
            self._stop_requested = True
            self._condition.notify_all()
            return True

    def request_pause(self) -> None:
        with self._lock:
            if not self._active or self._stop_requested or self._authorization is not None:
                raise GraphBusyError("no running plan can be paused")
            self._pause_requested = True

    def resume(self, *, single_step: bool = False, pause_id: str | None = None) -> None:
        with self._lock:
            if single_step and (not pause_id or self._pause_id != pause_id):
                raise GraphValidationError("this step is no longer pending")
            if (not self._active or self._stop_requested or self._authorization is not None
                    or (single_step and not self._paused)
                    or (not self._paused and not self._pause_requested)):
                raise GraphBusyError("no paused plan to continue")
            self._step_budget = 1 if single_step else None
            self._pause_id = None
            self._pause_requested = False
            self._paused = False
            self._condition.notify_all()

    def authorize_effect(self, request_id: str, node_id: str) -> None:
        """One exact pending call; cannot authorize a future or replayed effect."""
        with self._lock:
            request = self._authorization
            if (not self._active or self._stop_requested or request is None
                    or request.id != request_id or request.node_id != node_id or self._authorized):
                raise GraphValidationError("no matching pending authorization")
            self._authorized = True
            self._authorization = None
            self._condition.notify_all()

    def run_node(self, target: str) -> RunReport:
        with self._lock:
            plan, snapshots = self._begin((target,))
        return self._execute(plan, snapshots, interactive=False)

    def run_all(self) -> RunReport:
        with self._lock:
            plan, snapshots = self._begin(())
        return self._execute(plan, snapshots, interactive=False)

    def run_selected(self, targets: tuple[str, ...]) -> RunReport:
        with self._lock:
            if not targets:
                raise GraphValidationError("select at least one target node")
            plan, snapshots = self._begin(tuple(targets))
        return self._execute(plan, snapshots, interactive=False)

    def start_run(self, target: str | None, on_complete: Callable[[RunReport], None], *,
                  targets: tuple[str, ...] | None = None, step: bool = False) -> Thread:
        """Reserve the plan synchronously, then execute on one background thread.

        A command accepted by the UI has already pinned its inputs. Polling and
        read-only viewing can proceed; all editing is blocked until completion.
        """
        with self._lock:
            if target is not None and targets is not None:
                raise GraphValidationError("choose either a single target or selected targets")
            selected = targets if targets is not None else () if target is None else (target,)
            plan, snapshots = self._begin(selected, step=step)
            worker = Thread(target=lambda: on_complete(self._execute(plan, snapshots, interactive=True)),
                            name="scientificflow-run", daemon=False)
            try:
                worker.start()
            except BaseException:
                self._active = False
                self._stop_requested = False
                raise
            return worker

    def _begin(self, targets: tuple[str, ...], *, step: bool = False) -> tuple[ExecutionPlan, dict[str, NodeInstance]]:
        self._assert_idle()
        plan = self._plan(targets)
        snapshots = {}
        for node_id in plan.order:
            instance = self._entries[node_id].instance
            # Transient run snapshot, not a second editable parameter system.
            constants = {name: c._for_run() for name, c in instance.constants.items()}
            snapshots[node_id] = NodeInstance(node_id, instance.definition, MappingProxyType(constants))
        self._active = True
        self._plan_id = token_hex(12)
        self._pause_id = None
        self._stop_requested = False
        self._pause_requested = self._paused = False
        self._step_budget = 1 if step else None
        self._authorization = None
        self._authorized = False
        self._executed = []
        self._skipped = []
        self._run_log.clear()
        self._next_node = None
        return plan, snapshots

    def _wait_for_permission_to_advance(self) -> bool:
        """Called under the plan lock. A pending stop takes priority over pause."""
        while not self._stop_requested and (self._pause_requested or self._step_budget == 0):
            if not self._paused:
                self._pause_id = token_hex(12)
            self._paused = True
            self._condition.wait()
        self._paused = False
        return not self._stop_requested

    def _call_leaf(self, node_id, definition, kwargs, interactive, where=None):
        """The same pause, step, cancellation and single-use grant for every actual call."""
        with self._lock:
            self._body_call = where
            if not self._wait_for_permission_to_advance():
                raise GraphValidationError("stopped")
            if definition.effect is not None:
                if not interactive:
                    raise GraphValidationError("declared side effect requires background execution and explicit authorization")

                def summarize(p):
                    value = kwargs[p.name]
                    text = value.path if type(value) is FileObject else value if type(value) is str else brief_value(p.type, value)
                    return p.name, p.type.id, text[:4096].encode("utf-8", "backslashreplace").decode() + ("… (truncated)" if len(text) > 4096 else "")

                self._authorization = EffectRequest(token_hex(16), node_id, where or definition.name,
                                                    definition.effect, tuple(summarize(p) for p in definition.parameters))
                self._authorized = False
                while not self._authorized and not self._stop_requested:
                    self._condition.wait()
                self._authorization = None
                self._authorized = False
                if not self._wait_for_permission_to_advance():
                    raise GraphValidationError("stopped")
            self._running_node = node_id
        started = perf_counter()
        try:
            outputs = _invoke_bound(definition, kwargs, lambda msg: self._record(node_id, "output", detail=msg))
        finally:
            with self._lock:
                if where:
                    self._running_node = None
        with self._lock:
            if self._stop_requested:
                raise GraphValidationError("stopped")
            if self._step_budget is not None:
                self._step_budget -= 1
            if where:
                self._record(node_id, "body", started, where)
        return outputs, started

    def _publish_ready(self, remaining, touched):
        # Internal results commit per call. At a boundary publish all ports
        # together, only once all of its members are current.
        ready = [g for g in self.compounds.values() if g.id in touched and g.held is not None
                 and g.members.isdisjoint(remaining)]
        if ready:
            states = self.states()
            for group in ready:
                if not any(states[n].dirty for n in group.members):
                    self.compounds[group.id] = replace(group, held=None)
                touched.remove(group.id)

    def _execute(self, plan: ExecutionPlan, snapshots: dict[str, NodeInstance], *, interactive: bool) -> RunReport:
        executed, skipped = self._executed, self._skipped
        remaining, touched = set(plan.order), set()
        try:
            for node_id in self._routed_order(plan):
                with self._lock:
                    self._publish_ready(remaining, touched)
                    if self._stop_requested:
                        return RunReport(plan, "cancelled", tuple(executed), tuple(skipped))
                    remaining.remove(node_id)
                    for group in self.compounds.values():
                        if node_id in group.members:
                            touched.add(group.id)
                    entry = self._entries[node_id]
                    instance = snapshots[node_id]
                    missing = self._missing(instance)
                    if missing or entry.unavailable:
                        entry.error = entry.unavailable or "missing selected branch inputs: " + ", ".join(missing)
                        self._record(node_id, "failed", detail=entry.error)
                        return RunReport(plan, "failed", tuple(executed), tuple(skipped),
                                         failed_node=node_id, error=entry.error)
                    signature = self._signature(instance, entry.definition_key)
                    if entry.source or (node_id not in plan.targets and not self._needs_run(entry, signature)):
                        skipped.append(node_id)
                        self._record(node_id, "skipped")
                        continue
                    self._next_node = node_id
                    # Skip valid ancestors without spending a step. Pause only
                    # when another actual invocation is ready, not after completion.
                    if not self._wait_for_permission_to_advance():
                        return RunReport(plan, "cancelled", tuple(executed), tuple(skipped))
                    inputs = {}
                    inactive = self._inactive_inputs(instance)
                    for port in instance.definition.inputs:
                        if port.id in inactive:
                            continue
                        link = self._links.get((node_id, port.id))
                        if link is not None:
                            source = self._entries[link.source_node].last
                            assert source is not None
                            inputs[port.id] = source.outputs[link.source_port]
                started = None
                try:
                    definition = instance.definition
                    frame = definition.function
                    if isinstance(frame, Structure):
                        args = {p.id: inputs[p.id] if p.id in inputs else instance.constants[p.id].value
                                for p in definition.inputs if p.id not in inactive}

                        def call(leaf, bound, where):
                            return self._call_leaf(node_id, leaf, bound, interactive, where)[0]

                        started = perf_counter()
                        outputs = frame.evaluate(args, definition.outputs, call)
                        for port in definition.outputs:
                            port.type.validate(outputs[port.id], port.id)
                        del args
                    else:
                        outputs, started = self._call_leaf(node_id, definition, instance.bind(inputs), interactive)
                    tokens = {
                        p.id: digest_parts(signature, text_bytes(p.id), p.type.fingerprint(outputs[p.id]))
                        for p in instance.definition.outputs
                    }
                    success = _Success(outputs, signature, tokens)
                    error = None
                except BaseException as exc:
                    # A trusted script may call sys.exit(). Only contain interpreter
                    # exits on our background worker, never on a synchronous caller.
                    if not interactive and not isinstance(exc, Exception):
                        raise
                    success = None
                    try:
                        detail = str(exc)
                    except Exception:
                        detail = "(exception message unavailable)"
                    error = f"{type(exc).__name__}: {detail}".encode("utf-8", "backslashreplace").decode()
                with self._lock:
                    self._running_node = self._body_call = None
                    # The stop request and atomic commit share this lock.
                    if self._stop_requested:
                        entry.cancelled = True
                        self._record(node_id, "cancelled", started)
                        return RunReport(plan, "cancelled", tuple(executed), tuple(skipped),
                                         cancelled_node=node_id)
                    if error is not None:
                        entry.error = error
                        self._record(node_id, "failed", started, error)
                        return RunReport(plan, "failed", tuple(executed), tuple(skipped),
                                         failed_node=node_id, error=error)
                    assert success is not None
                    # Keep only publications that would change. Skipping or
                    # replaying an identical call does not duplicate old results.
                    for group in self.compounds.values():
                        if group.held is None and node_id in group.members and any(
                            f"{node_id}.{port}" in group.outputs and
                            (entry.last is None or entry.last.port_tokens[port] != token)
                            for port, token in success.port_tokens.items()
                        ):
                            self.compounds[group.id] = replace(group, held=group.published(self._entries))
                    entry.last = success
                    entry.error = None
                    entry.cancelled = False
                    executed.append(node_id)
                    self._record(node_id, "completed", started)
            with self._lock:
                for node in plan.order:
                    if node in remaining:
                        skipped.append(node)
                        self._record(node, "skipped", detail="Inactive branch")
                remaining.clear()
                self._publish_ready(remaining, touched)
            return RunReport(plan, "completed", tuple(executed), tuple(skipped))
        finally:
            with self._lock:
                self._running_node = self._body_call = None
                self._stop_requested = False
                self._active = False
                self._paused = self._pause_requested = False
                self._pause_id = self._plan_id = None
                self._authorization = None
                self._authorized = False
                self._next_node = None
                self._step_budget = None
                self._condition.notify_all()
