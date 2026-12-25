"""Generate a self-contained FP05 example illustrating trial versus mean metrics."""
from pathlib import Path

import numpy as np

from scientificflow.object_system import TypeRegistry
from scientificflow.peth import PeriEventTrials
from scientificflow.project_manager import ProjectManager
from scientificflow.result_objects import dumps_object

ROOT=Path(__file__).resolve().parent
PREFIX="scientificflow.photometry."


def build_demo():
    manager=ProjectManager()
    manager.name="Photometry · Trial response metrics"
    spec=TypeRegistry().register_peth()[0]
    time=np.arange(-20,41,dtype=float)/10.
    trial_data=np.stack([3*np.exp(-((time-.6)/.25)**2),
                         3*np.exp(-((time-1.8)/.25)**2),
                         2*np.exp(-((time-.9)/.3)**2)-3*np.exp(-((time-2)/.4)**2),
                         -2*np.exp(-((time-1.5)/.3)**2)])
    # Add one explicitly missing sample to the final trial inside the response
    # window, demonstrating row retention in the exported ResponseRecords.
    with_missing=trial_data.copy()
    with_missing[-1,35]=np.nan
    events=np.array([30.,60.,90.,120.])
    board=manager._board()
    board.name="01 · Trial versus averaged responses"

    def place(kind,x,y,connections=None,**parameters):
        node=board.place(PREFIX+kind,x,y)
        for target,(origin,output) in (connections or {}).items():
            board.connect(origin,output,node,target)
        for name,value in parameters.items():
            board.graph.set_parameter(node,name,value)
        return node

    def load(values,corrected):
        trials=PeriEventTrials(time,values,events,events,10.,unit="z-score",
                               name="Synthetic response",subject_id="M01",
                               event_name="Cue",baseline_corrected=corrected)
        return board.import_object(dumps_object(spec,trials),0,0)["created"]

    raw=load(trial_data,True)
    for kind,y in (("trial_auc",0),("trial_peak",350),("trial_signed_area",700)):
        place(kind,350,y,{"trials":(raw,"result")})
    summary=place("individual_peth",350,1100,{"trials":(raw,"result")})
    place("peth_window_metrics",750,1100,{"summary":(summary,"result")})
    place("individual_signed_area",750,1450,{"summary":(summary,"result")})

    board=manager._board(manager.command("new_board",{"name":"02 · Baseline and incomplete trials"})["view"]["board"]["id"])
    raw=load(with_missing+np.arange(4.)[:,None],False)
    for kind,y in (("trial_auc",0),("trial_peak",350),("trial_signed_area",700)):
        place(kind,350,y,{"trials":(raw,"result")},baseline_mode="subtract_mean",
              start_s=.05,end_s=2.95)
    for item in manager.catalog()["boards"]:
        report=manager._board(item["id"]).graph.run_all()
        if report.outcome!="completed":
            raise RuntimeError(report.error)
    return manager


if __name__=="__main__":
    build_demo().save_file(ROOT/"Photometry-trials.sfproject",overwrite=True)
