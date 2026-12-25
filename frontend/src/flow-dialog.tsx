import { useLayoutEffect, useRef, useState } from "react";
import type { Definition, EditorNode } from "./types";

export type FlowAction = "snapshot" | "template" | "import";

export function FlowDialog({initial, count, cancel, submit}:{
  initial:FlowAction; count:number; cancel:()=>void;
  submit:(kind:FlowAction, includeInputs:boolean)=>void;
}) {
  const [kind, setKind] = useState(initial);
  const [include, setInclude] = useState(true);
  const dialog = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => el.close();
  }, []);
  const importing = kind === "import";
  return <dialog className="project-dialog flow-dialog" ref={dialog} aria-labelledby="flow-title"
    onKeyDown={e=>e.stopPropagation()} onCancel={cancel}>
    <h3 id="flow-title">{importing ? "Import flow" : "Save selection"}</h3>
    {importing ? <p>Add a template or snapshot to this board. Existing nodes stay in place. No functions will run.</p> : <>
      <p>{count} selected · applied parameters, layout and internal links</p>
      <fieldset>
        <legend>File type</legend>
        <label><input type="radio" name="kind" checked={kind==="snapshot"} onChange={()=>setKind("snapshot")}/>
          <span><strong>Snapshot</strong> · .sfsnapshot<small>Retain the latest results, including stale values.</small></span></label>
        <label><input type="radio" name="kind" checked={kind==="template"} onChange={()=>setKind("template")}/>
          <span><strong>Template</strong> · .sftemplate<small>Omit all results. Data sources become typed inputs.</small></span></label>
      </fieldset>
    </>}
    {kind!=="template" && <label><input type="checkbox" checked={include} onChange={e=>setInclude(e.target.checked)}/>
      <span>{importing ? "Use input data saved in snapshots" : "Include current external inputs"}
        <small>{include ? "Each available external output becomes an independent data source." :
          "Leave incoming ports open. Saved results may be stale."}</small></span></label>}
    <p className="muted">Reconnect missing inputs before running. Files never load Python scripts.</p>
    <div className="dialog-actions">
      <button className="button" onClick={cancel}>Cancel</button>
      <button className="button primary" onClick={()=>submit(kind, kind!=="template" && include)}>
        {importing ? "Choose file…" : "Save file…"}
      </button>
    </div>
  </dialog>;
}

export function DefinitionUpdate({node, latest, disabled, update}:{
  node:EditorNode; latest?:Definition; disabled:boolean; update:()=>void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const old = node.definition;
  if (!latest || latest.id !== old.id || latest.version===old.version || node.source) return null;
  const compatible = old.parameters.length===latest.parameters.length &&
    old.parameters.every((p,i)=>p.name===latest.parameters[i].name && p.type===latest.parameters[i].type &&
      p.kind===latest.parameters[i].kind) &&
    old.outputs.length===latest.outputs.length &&
    old.outputs.every((p,i)=>p.id===latest.outputs[i].id && p.type===latest.outputs[i].type);
  return <div className="version-update">
    <strong>Library v{latest.version}</strong>
    {compatible ? <button className="small-button" disabled={disabled} onClick={()=>dialog.current?.showModal()}>Update instance…</button> :
      <p>Port or parameter contracts differ. Place a new node to reconnect manually.</p>}
    <dialog className="project-dialog flow-dialog" ref={dialog} aria-labelledby="version-title" onKeyDown={e=>e.stopPropagation()}>
      <h3 id="version-title">Update {node.id} to v{latest.version}?</h3>
      <p>{old.name} · v{old.version} → {latest.name} · v{latest.version}</p>
      <p>Keep this instance’s links and local parameters. Its previous output stays visible as stale until you run it. Other instances keep their definitions.</p>
      <p>New external operation: {latest.effect || "None declared"}</p>
      <div className="dialog-actions">
        <button className="button" onClick={()=>dialog.current?.close()}>Cancel</button>
        <button className="button primary" disabled={disabled} onClick={()=>{dialog.current?.close(); update();}}>Update instance</button>
      </div>
    </dialog>
  </div>;
}
