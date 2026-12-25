"""Generate a synthetic 20 Hz recording and two Session 17 preprocessing boards.

Run from the repository root with python -m examples.photometry.build_processing_demo.
"""
import csv
from pathlib import Path

import numpy as np

from scientificflow.project_manager import ProjectManager

ROOT = Path("examples/photometry")
PREFIX = "scientificflow.photometry."


def write_recording():
    time = np.arange(1200, dtype=np.float64) / 20.
    reference = 25 + 10*np.exp(-time/25) + .15*np.sin(2*np.pi*.5*time)
    signal = 12 + 1.8*reference + .08*np.sin(2*np.pi*8*time)
    for center in (12., 27., 43.):
        signal += 2.5*np.exp(-((time-center)/.6)**2)
    with (ROOT/"processing.csv").open("w", newline="", encoding="utf8") as file:
        writer = csv.writer(file)
        writer.writerow(("timestamps", "signal", "control", "sampling_rate"))
        for i, (t, s, c) in enumerate(zip(time, signal, reference)):
            writer.writerow((f"{t:.8f}", f"{s:.12g}", f"{c:.12g}", 20 if i == 0 else ""))


def build_demo():
    manager = ProjectManager()
    manager.name = "Photometry · Signal processing"
    board = manager._board()
    board.name = "01 · Reference correction"

    def place(kind, x, y, **parameters):
        node = board.place(PREFIX+kind, x, y)
        for name, value in parameters.items():
            board.graph.set_parameter(node, name, value)
        return node

    def link(source, target, parameter, port="result"):
        board.connect(source, port, target, parameter)

    def load_channel(file, column, channel, y):
        node = place("csv_to_wave", 350, y, signal_column=column,
                     sampling_rate_column="sampling_rate", subject_id="M01",
                     channel=channel, unit="mV")
        link(file, node, "file")
        return node

    file = place("file_reference", 0, 100, path=(ROOT/"processing.csv").as_posix())
    raw = load_channel(file, "signal", "470nm", 0)
    reference = load_channel(file, "control", "405nm", 500)
    trimmed = place("trim_start", 800, 0, seconds=1.)
    reference_trimmed = place("trim_start", 800, 500, seconds=1.)
    link(raw, trimmed, "wave")
    link(reference, reference_trimmed, "wave")
    signal = place("moving_average", 1100, 0, window_samples=5)
    control = place("moving_average", 1100, 500, window_samples=5)
    link(trimmed, signal, "wave")
    link(reference_trimmed, control, "wave")
    fit = place("fit_reference", 1450, 500)
    link(signal, fit, "signal")
    link(control, fit, "reference")
    dff = place("delta_f_over_f", 1800, 50)
    link(signal, dff, "signal")
    link(fit, dff, "baseline", "fitted")
    for kind, y, parameters in (("zscore", 0, {}),
                               ("baseline_zscore", 300, {"start_s": 1., "end_s": 10.}),
                               ("modified_zscore", 600, {})):
        stage = place(kind, 2150, y, **parameters)
        link(dff, stage, "wave")
    filtered = place("lowpass", 1100, 980, cutoff_hz=2., order=4)
    sampled = place("downsample", 1450, 980, factor=2)
    link(trimmed, filtered, "wave")
    link(filtered, sampled, "wave")

    board = manager._board(manager.command("new_board", {"name": "02 · Without reference"})["view"]["board"]["id"])
    file = place("file_reference", 0, 100, path=(ROOT/"processing.csv").as_posix())
    raw = load_channel(file, "signal", "470nm", 0)
    trimmed = place("trim_start", 800, 0, seconds=1.)
    link(raw, trimmed, "wave")
    fit = place("fit_bleaching", 1120, 350, savgol_window=31)
    link(trimmed, fit, "wave")
    dff = place("delta_f_over_f", 1450, 0)
    link(trimmed, dff, "signal")
    link(fit, dff, "baseline", "baseline")
    z = place("zscore", 1780, 0)
    link(dff, z, "wave")

    for item in manager.catalog()["boards"]:
        result = manager._board(item["id"]).graph.run_all()
        if result.outcome != "completed":
            raise RuntimeError(result.error)
    return manager


if __name__ == "__main__":
    write_recording()
    project = build_demo()
    project.save_file(ROOT/"Photometry-processing.sfproject", overwrite=True)
