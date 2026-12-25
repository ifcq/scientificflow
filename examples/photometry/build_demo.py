"""Create the synthetic Photometry import example from the repository root."""
from pathlib import Path

from scientificflow.project_manager import ProjectManager

PREFIX = "scientificflow.photometry."


def build_demo():
    manager = ProjectManager()
    manager.name = "Photometry · CSV import"
    board = manager._board()
    board.name = "M01 · Synthetic recording"

    def place(kind, x, y, **parameters):
        node = board.place(PREFIX + kind, x, y)
        for name, value in parameters.items():
            board.graph.set_parameter(node, name, value)
        return node

    recording = place("file_reference", 40, 100, path="examples/photometry/recording.csv")
    event_file = place("file_reference", 40, 800, path="examples/photometry/events.csv")
    signal = place("csv_to_wave", 460, 50, signal_column="signal",
                   sampling_rate_column="sampling_rate", subject_id="M01",
                   channel="470nm", unit="mV", name="Calcium signal")
    control = place("csv_to_wave", 950, 50, signal_column="control",
                    sampling_rate_column="sampling_rate", subject_id="M01",
                    channel="405nm", unit="mV", name="Reference signal")
    events = place("csv_to_events", 460, 800, name="Reward", subject_id="M01")
    for source, target in ((recording, signal), (recording, control), (event_file, events)):
        board.connect(source, "result", target, "file")
    report = board.graph.run_all()
    if report.outcome != "completed":
        raise RuntimeError(report.error)
    return manager


if __name__ == "__main__":
    manager = build_demo()
    manager.save_file(Path("examples/photometry/Photometry-import.sfproject"), overwrite=True)
