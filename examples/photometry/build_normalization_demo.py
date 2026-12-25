"""Generate two FP03 example boards using synthetic independent objects."""
from pathlib import Path

import numpy as np

from scientificflow.events import EventSeries
from scientificflow.object_system import TypeRegistry
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object
from scientificflow.wave import Wave

ROOT = Path(__file__).resolve().parent
PREFIX = "scientificflow.photometry."


def build_demo():
    manager = ProjectManager()
    manager.name = "Photometry · Dynamic baseline and trial Z-score"
    types = TypeRegistry()
    wave_type = types.register_wave()
    event_type = types.register_events()
    time = np.arange(2401)/20.
    baseline = 100 + .025*time + 1.5*np.sin(2*np.pi*time/80)
    signal = baseline + np.random.default_rng(42).normal(0,.15,time.size)
    for center in (30.,60.,90.):
        signal += 6*np.exp(-((time-center-.5)/.6)**2)
    wave = Wave.uniform(signal, 20., unit="mV", name="Synthetic sensor", channel="470", subject_id="synthetic")
    board = manager._board()
    board.name = "01 · Rolling normalization"

    def place(kind, x, y, connections, **parameters):
        node = board.place(PREFIX+kind, x, y)
        for port, (source, output) in connections.items():
            board.connect(source, output, node, port)
        for name, value in parameters.items():
            board.graph.set_parameter(node,name,value)
        return node

    raw = board.import_object(dumps_object(wave_type,wave),0,0)["created"]
    place("rolling_zscore",350,0,{"wave":(raw,"result")})
    place("rolling_mad_zscore",350,400,{"wave":(raw,"result")})
    for kind,y in (("median_baseline",800),("percentile_baseline",1100)):
        b = place(kind,350,y,{"wave":(raw,"result")})
        place("delta_f_over_f",750,y,{"signal":(raw,"result"),"baseline":(b,"result")})

    board = manager._board(manager.command("new_board",{"name":"02 · Trial baseline Z-score"})["view"]["board"]["id"])
    raw = board.import_object(dumps_object(wave_type,wave),0,0)["created"]
    events = EventSeries([30.,60.,90.],name="Synthetic cue",subject_id="synthetic")
    cue = board.import_object(dumps_object(event_type,events),0,350)["created"]
    aligned = place("align_events",350,0,{"wave":(raw,"result"),"events":(cue,"result")},
                    before_s=3.,after_s=5.)
    normalized = place("trial_zscore",700,0,{"trials":(aligned,"trials")})
    place("individual_peth",1050,0,{"trials":(normalized,"trials")})
    place("peth_heatmap",1050,350,{"trials":(normalized,"trials")})
    for entry in manager.catalog()["boards"]:
        report = manager._board(entry["id"]).graph.run_all()
        if report.outcome != "completed":
            raise RuntimeError(report.error)
    return manager


if __name__ == "__main__":
    build_demo().save_file(ROOT/"Photometry-normalization.sfproject",overwrite=True)
