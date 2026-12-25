"""Generate FP04 transient detection and morphology comparison boards."""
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
    manager.name = "Photometry · Calcium transients"
    board = manager._board()
    board.name = "01 · Compare spontaneous transient detectors"
    spec = TypeRegistry().register_wave()
    time = np.arange(3000)/50.
    raw = np.random.default_rng(42).normal(0,.04,time.size)
    for center, sign in ((10,1),(20,-1),(31,1),(42,-1),(51,1)):
        raw += sign*3*np.maximum(0,1-np.abs(time-center)/.6)
    wave = Wave.uniform(raw,50.,unit="z-score",name="Synthetic calcium activity",subject_id="synthetic")
    source = board.import_object(dumps_object(spec,wave),0,0)["created"]

    def place(kind, x, y, connections, **parameters):
        node = board.place(PREFIX+kind,x,y)
        for port,(origin,output) in connections.items():
            board.connect(origin,output,node,port)
        for name,value in parameters.items():
            board.graph.set_parameter(node,name,value)
        return node

    for kind,y,parameters in (("detect_mad",0,{"second_multiplier":8.}),
                               ("detect_prominence",480,{"min_prominence":1.}),
                               ("detect_sd",960,{"baseline_start_s":0.,"baseline_end_s":5.,"k":8.})):
        detector = place(kind,350,y,{"wave":(source,"result")},direction="both",**parameters)
        place("transient_frequency",750,y,{"wave":(source,"result"),"peaks":(detector,"peaks"),
                                           "excluded":(detector,"excluded")},direction="both")
        place("transient_morphology",1100,y,{"wave":(source,"result"),"peaks":(detector,"peaks")})
        if kind == "detect_mad":
            place("transient_intervals",1450,y,{"wave":(source,"result"),"peaks":(detector,"peaks")})

    board = manager._board(manager.command("new_board",{"name":"02 · Known triangular and exponential peaks"})["view"]["board"]["id"])
    t=np.arange(401)/20.
    shapes=3*np.maximum(0,1-np.abs(t-3)) - 3*np.maximum(0,1-np.abs(t-7))
    shapes+=np.where((t>=10)&(t<=11),t-10,0)
    shapes+=np.where((t>11)&(t<=14),np.exp(-2*(t-11)),0)
    wave=Wave.uniform(shapes,20.,unit="z-score",name="Synthetic known shapes",subject_id="synthetic")
    source=board.import_object(dumps_object(spec,wave),0,0)["created"]
    detector=place("detect_prominence",350,0,{"wave":(source,"result")},
                   direction="both",min_prominence=.5,boundary_level=float(np.exp(-6)))
    place("transient_morphology",750,0,{"wave":(source,"result"),"peaks":(detector,"peaks")})
    place("transient_intervals",750,500,{"wave":(source,"result"),"peaks":(detector,"peaks")},separate_directions=False)
    for item in manager.catalog()["boards"]:
        report=manager._board(item["id"]).graph.run_all()
        if report.outcome!="completed":
            raise RuntimeError(report.error)
    return manager


if __name__ == "__main__":
    build_demo().save_file(ROOT/"Photometry-transients.sfproject",overwrite=True)
