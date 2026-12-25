"""Session 10 selection boundary. All data stays in the existing graph model."""
from dataclasses import replace

from scientificflow.function_library import FunctionDefinition, Parameter, Port
from scientificflow.graph_editor import BoardCapture, BoardEditor, _position
from scientificflow.graph_runtime import Connection, Graph, GraphValidationError

FORMATS = {"template": "scientificflow.template", "snapshot": "scientificflow.snapshot"}
INPUT_ID = "scientificflow.flow_input"


def _identity(value):
    return value


def flow_input(spec):
    """A selected data source in a result-free template needs a typed inlet."""
    return FunctionDefinition(INPUT_ID, "1", "External input", "Flow", _identity,
                              (Parameter("value", spec, "required"),),
                              (Port("result", spec),), False)


def capture_selection(board: BoardEditor, ids: tuple[str, ...], kind: str, include_inputs: bool, *, detach=True):
    if (type(kind) is not str or kind not in FORMATS or type(include_inputs) is not bool
            or (kind == "template" and include_inputs)):
        raise GraphValidationError("choose a template or a snapshot with optional input data")
    with board._lock, board.graph._lock:
        board._assert_idle()
        # Don't even copy potentially large results for a result-free template.
        ids = board.leaves(ids)
        capture = board._capture(ids, detach=detach and kind == "snapshot")
        selected = set(ids)
        positions = dict(capture.positions)
        links = list(capture.links)
        states = board.graph.states() if include_inputs else {}
        blocked = [g.members for g in board.graph.compounds.values()
                   if include_inputs and (g.held is not None or any(states[n].dirty for n in g.members))]
        pinned = Graph()
        by_port = {}
        disconnected = {}
        left = min(x for x, _ in positions.values())
        top = min(y for _, y in positions.values())
        occupied = set(board.graph.node_ids)
        serial = 1
        for edge in board.graph.connections:
            if edge.target_node not in selected or edge.source_node in selected:
                continue
            # An old value is inspectable, but never a verified current input.
            if (not include_inputs or states[edge.source_node].dirty or
                    any(edge.source_node in members and edge.target_node not in members for members in blocked)):
                disconnected.setdefault(edge.target_node, []).append(edge.target_port)
                continue
            key = edge.source_node, edge.source_port
            if key not in by_port:
                while f"n{serial}" in occupied:
                    serial += 1
                source = f"n{serial}"
                occupied.add(source)
                spec, value = board.graph._stored_output(*key)
                pinned.add_source(source, spec, value)
                positions[source] = _position(left - 330, top + len(by_port) * 310)
                by_port[key] = source
            links.append(Connection(by_port[key], "result", edge.target_node, edge.target_port))

        records = []
        for n in capture.nodes:
            if kind == "template":
                definition = flow_input(n.definition.outputs[0].type) if n.source else n.definition
                n = replace(n, definition=definition, source=False, outputs=None, signature=None,
                            cancelled=False, error=None)
            # Preserve configurable Constants, but require explicit opt-in to
            # reuse one if its original external driver was left outside.
            external = set(n.external)
            external.update(name for name in disconnected.get(n.id, ()) if name in n.constants)
            records.append(replace(n, external=tuple(sorted(external))))
        if by_port:
            # append_records detaches each value. The two private graphs are
            # discarded here, so another copy of their arrays isn't needed.
            records.extend(pinned._capture(None, detach=False)[0])
            staged = Graph()
            staged.append_records(tuple(records), tuple(links))
            staged._rebase_snapshot(states)
            records, links = staged._capture(None, detach=False)
        groups = capture.compounds
        if groups:
            # Omitting external drivers or converting a selected Data source to
            # an inlet can create newly required inputs on several boundaries.
            candidate = staged if by_port else Graph()
            if not by_port:
                candidate.append_records(tuple(records), tuple(links))
            groups = tuple((replace(g, held=None) if kind == "template" else g)
                           .sync(candidate._entries, candidate._links) for g in groups)
        return (BoardCapture("board-1", "Selection", tuple(records), tuple(links), positions, capture.expanded, groups),
                tuple(by_port.values()))
