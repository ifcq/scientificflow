"""Generate independent synthetic animal PETH objects and a group-only workflow."""
from pathlib import Path

import numpy as np

from scientificflow.object_system import TypeRegistry
from scientificflow.peth import PeriEventTrials
from scientificflow.photometry_events import individual_peth
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object

ROOT = Path(__file__).resolve().parent
PREFIX = "scientificflow.photometry."


def build_demo():
    manager = ProjectManager()
    manager.name = "Photometry · Animal-level statistics (synthetic)"
    board = manager._board()
    board.name = "Group PETH and window metrics"
    spec = TypeRegistry().register_peth()[1]
    time = np.arange(-40, 61, dtype=np.float64)/20
    sources = []
    for i, (count, amplitude, peak) in enumerate(((3, 1.5, .6), (8, 2.4, 1.0), (15, 3.2, 1.4)), 1):
        subject = f"M{i:02}"
        events = np.arange(count, dtype=np.float64)*10+10
        response = amplitude*np.exp(-((time-peak)/.45)**2)
        trials = response[None, :] + np.linspace(-.3, .3, count)[:, None]*np.cos(time)[None, :]
        value = individual_peth(PeriEventTrials(
            time, trials, events, events, 20., unit="z-score", name="Z-score",
            subject_id=subject, channel="470nm", event_name="Synthetic reward"))
        blob = dumps_object(spec, value)
        (ROOT/f"{subject}-PETH.sfobj").write_bytes(blob)
        sources.append(board.import_object(blob, 0, (i-1)*230)["created"])
    collection = board.place_group("create", "mean_sem", len(sources), 350, 180)
    for i, source in enumerate(sources, 1):
        board.connect(source, "result", collection, f"item_{i}")
    group = board.place(PREFIX+"group_mean_sem", 680, 180)
    board.connect(collection, "result", group, "individuals")
    curve_metrics = board.place(PREFIX+"peth_window_metrics", 1030, 0)
    animal_metrics = board.place(PREFIX+"animal_window_metrics", 1030, 400)
    for node in (curve_metrics, animal_metrics):
        board.connect(group, "result", node, "summary")
    report = board.graph.run_all()
    if report.outcome != "completed":
        raise RuntimeError(report.error)
    return manager


if __name__ == "__main__":
    build_demo().save_file(ROOT/"Photometry-group.sfproject", overwrite=True)
