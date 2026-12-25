"""Create a desktop-ready Python demo with explicit runs and saved results.

From the repository root: python -m examples.python_workflows demo.sfproject
"""
import argparse
from pathlib import Path

from scientificflow.project_manager import ProjectManager


def build_demo() -> ProjectManager:
    project = ProjectManager()
    project.name = "Python workflows"
    ids = {d.name: d.id for d in project.functions.definitions}
    if "Create Wave" not in ids:
        raise RuntimeError("This demo needs NumPy. Install requirements-experiments.lock.")
    board = project._board()
    board.name = "01 · Branches"

    def place(label, column, row=0, **parameters):
        node = board.place(ids[label], 40 + 310 * column, 90 + 440 * row)
        for key, value in parameters.items():
            board.set_parameter(node, key, value)
        return node

    def wire(source, target, input_name, output="result"):
        board.connect(source, output, target, input_name)

    def next_board(name):
        return project._board(project.command("new_board", {"name": name})["view"]["board"]["id"])

    # 2 -> 5 -> 20. The second branch shares the offset and computes 5 + 2.
    a = place("Integer Input", 0, 0.5)
    b = place("Offset", 1, 0.5)
    c = place("Scale", 2)
    d = place("Add", 2, 1)
    wire(a, b, "value")
    wire(b, c, "value")
    wire(b, d, "left")
    wire(a, d, "right")

    board = next_board("02 · Groups")
    a = place("Constant · int", 0, value="9")
    b = place("Constant · int", 0, 1, value="3")
    group = board.place_group("create", "int", 2, 350, 290)
    sort = board.place_group("sort", "int", 0, 660, 290)
    unpack = board.place_group("unpack", "int", 2, 970, 290)
    diff = place("Subtract", 4, 0.5)
    wire(a, group, "item_1")
    wire(b, group, "item_2")
    wire(group, sort, "group")
    wire(sort, unpack, "group")
    wire(unpack, diff, "left", "item_2")
    wire(unpack, diff, "right", "item_1")

    board = next_board("03 · Wave")
    series = place("Float list", 0, value="[0.0, 0.5, 1.0, 0.5, 0.0, -0.5, -1.0, -0.5, 0.0]")
    array = place("Float array", 1)
    wave = place("Create Wave", 2, sampling_rate="8.0", unit="mV", name="Synthetic")
    cut = place("Slice Wave", 3, start="2", stop="7")
    wire(series, array, "values")
    wire(array, wave, "signal")
    wire(wave, cut, "wave")

    board = next_board("04 · Retry")
    numerator = place("Integer Input", 0, value="12")
    divisor = place("Constant · int", 0, 1, value="4")
    ratio = place("Divide · int", 1, 0.5)
    wire(numerator, ratio, "left")
    wire(divisor, ratio, "right")

    # Placing and linking did not run any functions. Only this loop computes.
    for item in project.catalog()["boards"]:
        current = project._board(item["id"])
        report = current.graph.run_all()
        if report.outcome != "completed":
            raise RuntimeError(report.error)
    return project


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    path = parser.parse_args().output
    if path.suffix.lower() != ".sfproject":
        parser.error("Use a .sfproject destination")
    if path.exists():
        parser.error("Choose a new file, the demo never replaces an existing project")
    build_demo().save_file(path)
    print(path.resolve())
