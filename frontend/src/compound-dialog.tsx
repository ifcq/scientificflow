import { useLayoutEffect, useRef, useState } from "react";
import type { EditorNode } from "./types";

export type CompoundMode = "create" | "edit" | "library";

export function CompoundDialog({mode, node, leaves, cancel, submit, folders}:{
  folders?:string[]; mode: CompoundMode; node?: EditorNode; leaves: EditorNode[]; cancel:()=>void;
  submit:(name:string, inputs:string[], outputs:string[])=>void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(()=>{
    const dialog = ref.current!;
    dialog.showModal();
    return ()=>dialog.close();
  },[]);
  const library = mode==="library", editing = mode==="edit";
  const [folder,setFolder] = useState("UserNodes");
  const [name,setName] = useState(node?.definition.name ?? "Compound");
  const [inputs,setInputs] = useState(node?.definition.inputs.map(p=>p.id) ?? []);
  const [outputs,setOutputs] = useState(node?.definition.outputs.map(p=>p.id) ?? []);
  const title = library ? "Save to library" : editing ? "Edit compound" : "Create compound";
  return <dialog className="project-dialog flow-dialog compound-dialog" ref={ref}
    aria-labelledby="compound-title" onKeyDown={e=>e.stopPropagation()} onCancel={cancel}>
    <form onSubmit={e=>{e.preventDefault(); submit(library && folders ? folder+'/'+name.trim()+'.sfnode' : name.trim(),inputs,outputs);}}>
      <h3 id="compound-title">{title}</h3>
      <label className="compound-name">Name<input required autoFocus value={name}
        onFocus={e=>e.target.select()} onChange={e=>setName(e.target.value)} maxLength={library?60:80}/></label>
      {library && folders ? <>
        <label className="dialog-label">Folder<select value={folder} onChange={e=>setFolder(e.target.value)}>
          {folders.map(f=><option key={f}>{f}</option>)}</select></label>
        <p>Save an independent .sfnode template without results.</p>
      </> : library ? <p>Save an independent, result-free template in My compounds. Use a new name with letters, numbers, spaces, hyphens or underscores.</p> :
      editing && node?.compound ? <>
        <p>Expose ports on the folded card. Linked and required ports stay visible. Parameters edit the same internal constants.</p>
        {(["inputs","outputs"] as const).map(kind=>{
          const picks = kind==="inputs" ? inputs : outputs;
          const change = kind==="inputs" ? setInputs : setOutputs;
          return <fieldset key={kind}><legend>{kind==="inputs"?"Inputs & parameters":"Outputs"}</legend>
            {Object.entries(node.compound![kind]).map(([key,p])=>{
              const id = key.split(".")[0];
              return <label key={key}>
                <input type="checkbox" disabled={p.required} checked={picks.includes(key)}
                  onChange={e=>change(e.target.checked ? [...picks,key] : picks.filter(k=>k!==key))}/>
                <span>{leaves.find(n=>n.id===id)?.definition.name} · {key}
                  <small>{p.type}{p.control ? " · Parameter" : ""}{p.required ? " · Required" : ""}</small></span>
              </label>;
            })}
          </fieldset>;
        })}
        {!outputs.length && <p role="alert">Choose at least one output.</p>}
      </> : <p>Keep the selected nodes, wires and results together. Expand the card to edit its members. No functions will run.</p>}
      <div className="dialog-actions">
        <button type="button" className="button" onClick={cancel}>Cancel</button>
        <button className="button primary" disabled={!name.trim() || (editing && !outputs.length)}>
          {editing ? "Apply changes" : title}
        </button>
      </div>
    </form>
  </dialog>;
}
