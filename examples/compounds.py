"""Build the Session 11 two-board example without overwriting an existing file."""
from pathlib import Path

from scientificflow.project_manager import ProjectManager


def generate(folder: Path):
    project = ProjectManager()
    project.command("rename_project", {"name": "Compound examples"})
    project.command("rename_board", {"name": "01 · Offset and scale"})
    project.command("new_board", {"name": "02 · Nested"})
    for board_id in ("board-1", "board-2"):
        board = project._board(board_id)
        a, b, c, d = (board.place("scientificflow.function_library." + name, x, 100)
                      for x, name in enumerate(("integer_input", "offset", "scale", "add")))
        for node, x, y in [(a, 30, 150), (b, 360, 150), (c, 675, 150), (d, 1030, 150)]:
            board.move(node, x, y)
        board.connect(a, "result", b, "value")
        board.connect(b, "result", c, "value")
        board.connect(b, "result", d, "left")
        board.connect(a, "result", d, "right")
        board.graph.run_all()
        group = board.group_nodes([b, c], "Offset and scale")
        if board_id == "board-2":
            board.group_nodes([a, group], "Transform with input")
        assert board.graph.last_result(c) == {"result": 20}
        assert board.graph.last_result(d) == {"result": 7}
        assert not board.graph.run_all().executed
    destination = folder / "Compound-demo.sfproject"
    project.save_file(destination)
    restored = ProjectManager()
    restored.open_file(destination)
    for board_id in ("board-1", "board-2"):
        board = restored._board(board_id)
        report = board.graph.run_all()
        assert not report.executed and len(report.skipped) == 4
        print(board.id, len(board.graph.compounds), "compound(s)", "executed", report.executed,
              "skipped", report.skipped, "outputs", board.view()["compounds"][0]["results"])


if __name__ == "__main__":
    generate(Path(__file__).parent)
