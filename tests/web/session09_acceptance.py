"""Opt-in local UI fixture for Session 09; no actual IO or external effects.

Run on a separate port with ``python -B -m tests.web.session09_acceptance
--port 8770``. Never register these fixture functions in production startup.
"""
from time import sleep

from scientificflow.function_library import library
from scientificflow.object_system import ExecutionReceipt


def create_manager(examples):
    from scientificflow.project_manager import ProjectManager

    @library.node(id="acceptance.wait", name="Acceptance · wait", category="Acceptance")
    def wait(value: int = 2, seconds: float = 5.0) -> int:
        if not 0 <= seconds <= 10:
            raise ValueError("synthetic wait must be 0–10 seconds")
        sleep(seconds)
        return value

    @library.node(id="acceptance.receipt", name="Acceptance · receipt", category="Acceptance",
                  effect="Synthetic test: return a receipt in memory only. No files, network or external changes.")
    def receipt(value: int = 2) -> ExecutionReceipt:
        return ExecutionReceipt(f"synthetic receipt: {value}")

    manager = ProjectManager()
    if examples:
        board = manager._board()
        board.name = "Step"
        a, b, c = [board.place("scientificflow.function_library." + name, 32 + i*265, 75)
                   for i, name in enumerate(("integer_input", "offset", "scale"))]
        board.connect(a, "result", b, "value")
        board.connect(b, "result", c, "value")
        manager.command("new_board", {"name": "Slow call"})
        slow = manager._board("board-2")
        source = slow.place("acceptance.wait", 32, 75)
        slow.set_parameter(source, "seconds", "10")
        slow.connect(source, "result", slow.place("scientificflow.function_library.offset", 320, 75), "value")
        manager.command("new_board", {"name": "Approval"})
        manager._board("board-3").place("acceptance.receipt", 32, 75)
    return manager


def main():
    import argparse
    import uvicorn
    from scientificflow.web import HOST, create_app

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--examples", action="store_true", help="Add three unexecuted synthetic boards")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be between 1024 and 65535")
    manager = create_manager(args.examples)
    uvicorn.run(create_app(project_manager=manager, port=args.port), host=HOST, port=args.port,
                proxy_headers=False, server_header=False, access_log=False)


if __name__ == "__main__":
    main()
