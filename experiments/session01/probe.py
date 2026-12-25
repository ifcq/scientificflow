"""Session 01 feasibility experiment only; not the production runtime/API."""
from dataclasses import dataclass, field
from graphlib import TopologicalSorter
from hashlib import sha256
from inspect import Parameter, signature
from threading import Event, Lock
import json

import numpy as np


@dataclass(frozen=True)
class Wave:
    """Small synthetic-data fixture, not the final Wave protocol."""
    signal: np.ndarray
    time: np.ndarray
    rate: float
    unit: str


def content(value):
    """Deterministic, typed comparison key for the experiment's limited values."""
    if isinstance(value, np.ndarray):
        if value.dtype.hasobject:
            raise TypeError("object arrays not supported")
        return ("array", value.dtype.str, value.shape,
                sha256(value.tobytes(order="C")).hexdigest())
    if isinstance(value, Wave):
        return ("Wave", content(value.signal), content(value.time), value.rate, value.unit)
    if isinstance(value, tuple):
        return ("tuple", tuple(content(v) for v in value))
    if value is None or type(value) in (bool, int, float, str):
        return (type(value).__name__, value)
    raise TypeError(f"unsupported probe value: {type(value)}")


def digest(key):
    return sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()


def frozen(value):
    if isinstance(value, np.ndarray):
        result = value.copy()
        result.flags.writeable = False
        return result
    if isinstance(value, Wave):
        return Wave(frozen(value.signal), frozen(value.time), value.rate, value.unit)
    if isinstance(value, tuple):
        return tuple(frozen(v) for v in value)
    content(value)
    return value


def check(value, expected):
    if type(value) is not expected:
        raise TypeError(f"expected {expected.__name__}, got {type(value).__name__}")


@dataclass(frozen=True)
class Arg:
    kind: str
    type: type
    default: object = Parameter.empty


@dataclass(frozen=True)
class Spec:
    fn: object
    version: str
    args: dict
    output: type

    @property
    def ports(self):
        return {k: a.type for k, a in self.args.items() if a.kind != "Fixed"}

    def key(self):
        return ("fn", self.fn.__name__, self.version,
                tuple((k, a.kind, a.type.__name__,
                       None if a.default is Parameter.empty else content(a.default))
                      for k, a in self.args.items()))

    def invoke(self, inputs, tokens, stop):
        fixed = {k: a.default for k, a in self.args.items() if a.kind == "Fixed"}
        return self.fn(**inputs, **fixed)


def registry():
    """Explicit decorator registration; test-only supported types/signatures."""
    definitions = {}

    def node(*, version="1", **kinds):
        def register(fn):
            if fn.__name__ in definitions:
                raise ValueError("duplicate function")
            sig = signature(fn)
            if set(kinds) - set(sig.parameters):
                raise ValueError("unknown parameter")
            supported = (int, float, str, bool, tuple, np.ndarray, Wave, type(None))
            args = {}
            for name, p in sig.parameters.items():
                if p.kind not in (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY):
                    raise TypeError("unsupported parameter form")
                if p.annotation not in supported:
                    raise TypeError("missing/unsupported annotation")
                kind = kinds.get(name, "Required" if p.default is Parameter.empty
                                 else "Configurable")
                if kind not in ("Required", "Configurable", "Fixed"):
                    raise ValueError("unknown parameter category")
                if kind != "Required":
                    if p.default is Parameter.empty:
                        raise ValueError("default required")
                    check(p.default, p.annotation)
                args[name] = Arg(kind, p.annotation, p.default)
            if sig.return_annotation not in supported:
                raise TypeError("missing/unsupported return annotation")
            definitions[fn.__name__] = Spec(fn, version, args, sig.return_annotation)
            return fn  # remains an ordinary Python function
        return register

    return node, definitions


class Stopped(Exception):
    pass


class Stop:
    """Serialize stop request with publication; not a thread-kill mechanism."""
    def __init__(self):
        self.event = Event()
        self.lock = Lock()

    def request(self):
        with self.lock:
            self.event.set()

    def check(self):
        if self.event.is_set():
            raise Stopped("stop requested; no late result committed")

    def commit(self, node, result):
        with self.lock:
            self.check()
            node.last, node.error = result, None


@dataclass(frozen=True)
class Result:
    value: object
    signature: tuple
    token: str


def result_of(value, sig):
    return Result(frozen(value), sig, digest((sig, content(value))))


@dataclass
class Node:
    kind: str
    output: type
    op: object = None
    pending: object = None
    links: dict = field(default_factory=dict)  # named input -> source node ID
    last: Result | None = None
    error: str | None = None

    @property
    def ports(self):
        return self.op.ports if self.op is not None else {}

    def key(self):
        if self.kind == "constant":
            return ("constant", content(self.pending))
        if self.kind == "source":
            return ("source", self.last.token)
        if self.kind == "boundary":
            return ("boundary", self.output.__name__)
        return self.op.key()


class Graph:
    def __init__(self):
        self.nodes = {}  # insertion order is the creation order

    def add(self, id, node):
        if id in self.nodes:
            raise ValueError("duplicate node")
        self.nodes[id] = node
        return node

    def constant(self, id, value):
        return self.add(id, Node("constant", type(value), pending=frozen(value)))

    def source(self, id, value):
        return self.add(id, Node("source", type(value),
                                 last=result_of(value, ("data",))))

    def boundary(self, id, type_):
        return self.add(id, Node("boundary", type_))

    def operation(self, id, op):
        return self.add(id, Node("operation", op.output, op=op))

    def edit(self, id, value):
        n = self.nodes[id]
        if n.kind != "constant":
            raise ValueError("only constants are editable")
        check(value, n.output)
        n.pending = frozen(value)  # no invocation; last untouched

    def order(self, target=None):
        order = tuple(TopologicalSorter(
            {id: tuple(n.links.values()) for id, n in self.nodes.items()}
        ).static_order())
        if target is None:
            return order
        required = set()
        def visit(id):
            if id not in required:
                required.add(id)
                for src in self.nodes[id].links.values():
                    visit(src)
        visit(target)
        return tuple(id for id in order if id in required)

    def link(self, src, dst, port):
        n = self.nodes[dst]
        if port not in n.ports or self.nodes[src].output is not n.ports[port]:
            raise TypeError("invalid named port or incompatible type")
        old = n.links.copy()
        n.links[port] = src
        try:
            self.order()
        except Exception:
            n.links = old
            raise

    def signature(self, id):
        n = self.nodes[id]
        return (n.key(), tuple((p, s, self.nodes[s].last.token if self.nodes[s].last else None)
                               for p, s in sorted(n.links.items())))

    def dirty(self, id):
        n = self.nodes[id]
        if n.kind in ("source", "boundary"):
            return n.last is None
        return (n.last is None or n.error is not None
                or set(n.links) != set(n.ports)
                or any(self.dirty(s) for s in n.links.values())
                or n.last.signature != self.signature(id))

    def run(self, target, stop=None):
        stop = stop or Stop()
        executed = []
        for id in self.order(target):
            stop.check()
            n = self.nodes[id]
            if n.kind in ("source", "boundary"):
                if n.last is None:
                    raise ValueError("missing boundary data")
                continue
            if id != target and not self.dirty(id):
                continue
            try:
                if set(n.links) != set(n.ports):
                    raise ValueError("missing required input")
                sig = self.signature(id)
                if n.kind == "constant":
                    value = n.pending
                else:
                    values = {p: self.nodes[s].last.value for p, s in n.links.items()}
                    for p, v in values.items():
                        check(v, n.ports[p])
                    tokens = {p: self.nodes[s].last.token for p, s in n.links.items()}
                    value = n.op.invoke(values, tokens, stop)
                check(value, n.output)
                stop.commit(n, result_of(value, sig))
                executed.append(id)
            except Exception as exc:
                n.error = type(exc).__name__ + ": " + str(exc)
                raise
        return executed


@dataclass
class Subgraph:
    """One shared abstraction: parameter wrapping AND authored compounds."""
    graph: Graph
    inputs: dict  # external input name -> internal boundary node ID
    outlet: str  # single output only in this probe
    controls: dict = field(default_factory=dict)  # name -> (Constant ID, consumer ID, port)
    folded: bool = True

    @property
    def ports(self):
        return {p: self.graph.nodes[id].output for p, id in self.inputs.items()}

    @property
    def output(self):
        return self.graph.nodes[self.outlet].output

    def key(self):
        # Only the reachable inner graph; never layout/fold or runtime boundary values.
        return ("subgraph", tuple(sorted(self.inputs.items())), self.outlet,
                tuple((id, self.graph.nodes[id].key(),
                       tuple(sorted(self.graph.nodes[id].links.items())))
                      for id in self.graph.order(self.outlet)))

    def active(self, name):
        const, consumer, port = self.controls[name]
        return self.graph.nodes[consumer].links.get(port) == const

    def edit(self, name, value):
        if not self.active(name):
            raise ValueError("control is connection-driven")
        self.graph.edit(self.controls[name][0], value)

    def expose(self, name):
        const, consumer, port = self.controls[name]
        boundary = "external:" + name
        self.graph.boundary(boundary, self.graph.nodes[const].output)
        self.inputs[name] = boundary
        self.graph.link(boundary, consumer, port)

    def restore(self, name):
        const, consumer, port = self.controls[name]
        self.graph.link(const, consumer, port)
        boundary = self.inputs.pop(name)  # editor first disconnects the outer link
        del self.graph.nodes[boundary]

    def invoke(self, values, tokens, stop):
        for name, id in self.inputs.items():
            n = self.graph.nodes[id]
            check(values[name], n.output)
            n.last = result_of(values[name], ("boundary", tokens[name]))
        self.graph.run(self.outlet, stop)
        return self.graph.nodes[self.outlet].last.value


def wrap(spec):
    graph = Graph()
    graph.operation("raw", spec)
    inputs, controls = {}, {}
    for name, arg in spec.args.items():
        if arg.kind == "Required":
            id = "in:" + name
            graph.boundary(id, arg.type)
            inputs[name] = id
        elif arg.kind == "Configurable":
            id = "const:" + name
            graph.constant(id, arg.default)
            controls[name] = (id, "raw", name)
        else:
            continue
        graph.link(id, "raw", name)
    return Subgraph(graph, inputs, "raw", controls)


@dataclass
class ForEach:
    body: Subgraph
    ports = {"group": tuple}
    output = tuple

    def key(self):
        return ("foreach", self.body.key())

    def invoke(self, values, tokens, stop):
        name, = self.body.inputs  # one boundary in this probe
        collected = []
        for i, value in enumerate(values["group"]):
            stop.check()
            check(value, self.body.ports[name])
            collected.append(self.body.invoke({name: value},
                {name: digest((tokens["group"], i))}, stop))
        # No partial Group published if any iteration fails or is stopped.
        return tuple(collected)


def save_wave(path, wave):
    """Data-only NPZ; no source node, function, parameters or runtime tokens."""
    np.savez(path, format_version=1, type="Wave", signal=wave.signal,
             time=wave.time, rate=wave.rate, unit=wave.unit)


def load_wave(path):
    with np.load(path, allow_pickle=False) as fields:
        if fields["format_version"].item() != 1 or fields["type"].item() != "Wave":
            raise ValueError("unknown probe data format")
        return frozen(Wave(fields["signal"], fields["time"],
                           float(fields["rate"].item()), str(fields["unit"].item())))
