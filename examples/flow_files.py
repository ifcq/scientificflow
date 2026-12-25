"""Generate a Session 10 example pair without modifying the input project."""
from pathlib import Path

from scientificflow.project_manager import ProjectManager


def generate(folder: Path):
    project = ProjectManager()
    project.open_file(Path(__file__).with_name("Python-workflows.sfproject"))
    # The first board is Integer Input -> Offset -> Scale with a separate Add branch.
    for kind, suffix in [("template", "sftemplate"), ("snapshot", "sfsnapshot")]:
        data = project.export_flow(["n2", "n3"], kind)
        path = folder / ("Offset-Scale." + suffix)
        project.write_file(path, data)
        print(path.resolve())


if __name__ == "__main__":
    generate(Path(__file__).parent)
