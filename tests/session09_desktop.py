"""Synthetic desktop boards only for desktop/Build.ps1 -Acceptance."""
from pathlib import Path

from scientificflow.desktop import main
from tests.web.session09_acceptance import create_manager


if __name__ == "__main__":
    manager = create_manager(examples=True)
    # Only this explicitly selected test fixture preloads the repository sample.
    sample = Path(__file__).resolve().parents[1] / "examples" / "python_nodes.py"
    manager.load_python(sample, "board-1", manager.catalog()["id"])
    main(manager)
