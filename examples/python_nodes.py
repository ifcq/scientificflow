"""Load with Functions > Load .py. All calculations run only on explicit Run."""
from scientificflow.function_library import node


@node(id="example.linear", version="1", name="Linear transform", category="My Python")
def linear(value: float = 2.0, gain: float = 3.0, offset: float = 1.0) -> float:
    result = value * gain + offset
    print(f"{value} × {gain} + {offset} = {result}")
    return result


@node(id="example.range", version="1", name="Signal range", category="My Python",
      outputs=("minimum", "maximum"))
def signal_range(values: list[float]) -> tuple[float, float]:
    if not values:
        raise ValueError("Connect a nonempty Float list")
    return min(values), max(values)
