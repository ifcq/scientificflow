"""Generate an executed synthetic FP02 comparison with no external input file."""
from pathlib import Path

import numpy as np

from scientificflow.object_system import TypeRegistry
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object
from scientificflow.wave import Wave

ROOT = Path(__file__).resolve().parent
PREFIX = "scientificflow.photometry."


def build_demo():
    manager = ProjectManager()
    manager.name = "Photometry · Robust reference and bleaching"
    spec = TypeRegistry().register_wave()
    board = manager._board()
    board.name = "01 · OLS, Tukey and Huber"
    rng = np.random.default_rng(42)
    time = np.arange(3001)/10.
    reference = 12.+np.sin(2*np.pi*time/17)+.2*np.sin(2*np.pi*time/3)
    signal = 3.+2.*reference+rng.normal(0,.05,time.size)
    for center in (30, 70, 120, 190, 252):
        signal += 8*np.exp(-((time-center)/.6)**2)

    def imported(values, name, channel, y):
        wave = Wave.uniform(values, 10., unit="mV", name=name, channel=channel, subject_id="synthetic")
        return board.import_object(dumps_object(spec, wave), 0, y)["created"]

    def place(kind, x, y, **connections):
        node = board.place(PREFIX+kind, x, y)
        for port, (source, output) in connections.items():
            board.connect(source, output, node, port)
        return node

    target = imported(signal, "Synthetic sensor", "470", 0)
    control = imported(reference, "Synthetic reference", "405", 350)
    for kind, y in (("fit_reference", 0), ("fit_reference_tukey", 500), ("fit_reference_huber", 1000)):
        fit = place(kind, 350, y, signal=(target,"result"), reference=(control,"result"))
        place("delta_f", 700, y, signal=(target,"result"), baseline=(fit,"fitted"))
        place("delta_f_over_f", 1000, y, signal=(target,"result"), baseline=(fit,"fitted"))
        place("residual_diagnostics", 1320, y, wave=(target,"result"), baseline=(fit,"fitted"))

    board = manager._board(manager.command("new_board", {"name": "02 · Single and double exponential"})["view"]["board"]["id"])
    raw = imported(5+2*np.exp(-time/5)+np.exp(-time/60), "Synthetic double exponential", "470", 0)
    for kind, y in (("fit_bleaching", 0), ("fit_double_bleaching", 500)):
        fit = place(kind, 350, y, wave=(raw,"result"))
        place("delta_f", 700, y, signal=(raw,"result"), baseline=(fit,"baseline"))
        place("residual_diagnostics", 1020, y, wave=(raw,"result"), baseline=(fit,"baseline"))
    for entry in manager.catalog()["boards"]:
        report = manager._board(entry["id"]).graph.run_all()
        if report.outcome != "completed":
            raise RuntimeError(report.error)
    return manager


if __name__ == "__main__":
    manager = build_demo()
    manager.save_file(ROOT/"Photometry-robust.sfproject", overwrite=True)
