"""Load after examples/python_nodes.py to test explicit instance updates."""
from scientificflow.function_library import node


@node(id="example.linear", version="2", name="Linear transform", category="My Python")
def linear(value: float = 2.0, gain: float = 3.0, offset: float = 1.0) -> float:
    result = value * gain + offset
    print(f"v2: {value} × {gain} + {offset} = {result}")
    return result
