"""Explicit DAG smoke workflow; nothing computes at import time."""
from scientificflow.function_library import FunctionLibrary, add, library, multiply
from scientificflow.graph_runtime import Graph


_demo_library = FunctionLibrary()


@_demo_library.node(name="Demo integer input")
def demo_input(value: int = 0) -> int:
    """An ordinary demo-only source function (not the future Constant node)."""
    return value


def run_demo() -> dict[str, int]:
    """Exercise real Python calls across the library/runtime boundary."""
    graph = Graph()
    source = _demo_library.definition_for(demo_input)
    for node, value in (("left", 2), ("right", 3), ("factor", 4)):
        graph.add_node(node, source)
        graph.set_parameter(node, "value", value)
    graph.add_node("add", library.definition_for(add))
    graph.add_node("multiply", library.definition_for(multiply))
    graph.connect("left", "result", "add", "left")
    graph.connect("right", "result", "add", "right")
    graph.connect("add", "result", "multiply", "value")
    graph.connect("factor", "result", "multiply", "factor")
    report = graph.run_node("multiply")
    if report.outcome != "completed":
        raise RuntimeError(report.error or report.outcome)
    return {node: graph.last_result(node)["result"] for node in ("add", "multiply")}
