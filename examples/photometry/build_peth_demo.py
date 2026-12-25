"""Generate a synthetic TTL trace and two Session 18 peri-event boards."""
import csv
from pathlib import Path

from scientificflow.project_manager import ProjectManager

ROOT = Path("examples/photometry")
PREFIX = "scientificflow.photometry."


def write_ttl():
    pulses = (240, 540, 860, 1196)
    with (ROOT/"ttl.csv").open("w", newline="", encoding="utf8") as file:
        writer = csv.writer(file)
        writer.writerow(("timestamps","ttl","sampling_rate"))
        for i in range(1200):
            writer.writerow((f"{i/20:.8f}", int(any(start <= i < start+2 for start in pulses)), 20 if i == 0 else ""))


def build_demo():
    manager = ProjectManager()
    manager.name = "Photometry · Event-aligned responses"
    board = manager._board()
    board.name = "01 · Complete trials"

    def place(kind, x, y, **parameters):
        node = board.place(PREFIX+kind, x, y)
        for key,value in parameters.items():
            board.graph.set_parameter(node,key,value)
        return node

    def link(source,target,param,port="result"):
        board.connect(source,port,target,param)

    file = place("file_reference",0,80,path=(ROOT/"processing.csv").as_posix())
    def channel(column, label, y):
        raw = place("csv_to_wave",350,y,signal_column=column,
                    sampling_rate_column="sampling_rate",subject_id="M01",channel=label,unit="mV")
        link(file,raw,"file")
        trimmed=place("trim_start",750,y,seconds=1.)
        link(raw,trimmed,"wave")
        smoothed=place("moving_average",1050,y,window_samples=5)
        link(trimmed,smoothed,"wave")
        return smoothed

    signal=channel("signal","470nm",0)
    control=channel("control","405nm",500)
    fit=place("fit_reference",1380,500)
    link(signal,fit,"signal")
    link(control,fit,"reference")
    dff=place("delta_f_over_f",1700,0)
    link(signal,dff,"signal")
    link(fit,dff,"baseline","fitted")
    z=place("zscore",2010,0)
    link(dff,z,"wave")

    ttl_file=place("file_reference",0,1100,path=(ROOT/"ttl.csv").as_posix())
    ttl=place("csv_to_wave",350,1100,signal_column="ttl",sampling_rate_column="sampling_rate",
              subject_id="M01",channel="TTL",unit="V")
    link(ttl_file,ttl,"file")
    events=place("extract_ttl",750,1100,name="Synthetic stimulus")
    link(ttl,events,"wave")
    align=place("align_events",2320,400,before_s=2.,after_s=3.)
    link(z,align,"wave")
    link(events,align,"events")
    corrected=place("baseline_trials",2660,400,start_s=-1.5,end_s=-.5)
    link(align,corrected,"trials","trials")
    mean=place("individual_peth",3020,200)
    heatmap=place("peth_heatmap",3020,550)
    link(corrected,mean,"trials","trials")
    link(corrected,heatmap,"trials","trials")
    report=board.graph.run_all()
    if report.outcome!="completed":
        raise RuntimeError(report.error)
    signal_blob=board.graph.export_result(z,"result")
    event_blob=board.graph.export_result(events,"result")

    board=manager._board(manager.command("new_board",{"name":"02 · NaN-padded boundary"})["view"]["board"]["id"])
    z=board.import_object(signal_blob,0,0)["created"]
    events=board.import_object(event_blob,0,450)["created"]
    align=place("align_events",350,150,before_s=2.,after_s=3.,boundary_policy="pad")
    link(z,align,"wave")
    link(events,align,"events")
    corrected=place("baseline_trials",700,150,start_s=-1.5,end_s=-.5)
    link(align,corrected,"trials","trials")
    mean=place("individual_peth",1040,0)
    heatmap=place("peth_heatmap",1040,400)
    link(corrected,mean,"trials","trials")
    link(corrected,heatmap,"trials","trials")
    report=board.graph.run_all()
    if report.outcome!="completed":
        raise RuntimeError(report.error)
    return manager


if __name__ == "__main__":
    write_ttl()
    build_demo().save_file(ROOT/"Photometry-PETH.sfproject",overwrite=True)
