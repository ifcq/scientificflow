import { useLayoutEffect, useRef, useState } from "react";
import type { BodyStep, BodyBranch, Definition, EditorNode, StructureKind, StructureSpec } from "./types";

export const titles = {each:"For Each", range:"For Range", if:"If / Else"};
export type StructureRequest = {kind:StructureKind; position?:{x:number;y:number}; node?:EditorNode; append?:Definition; branch?:number};
type Output = {ref:string; type:string};

function makeStep(id:string, fn:Definition, kind:StructureKind, prior:Output[]):BodyStep {
  const inputs:Record<string,string> = {};
  for (const [index,p] of fn.inputs.entries()) {
    const upstream = [...prior].reverse().find(o=>o.type===p.type);
    const local = fn.parameters.some(v=>v.name===p.id && v.kind==="configurable");
    inputs[p.id] = index===0 && upstream ? upstream.ref :
      index===0 && kind==="each" ? "item" :
      index===0 && kind==="range" && p.type==="int" ? "index" :
      !local && kind!=="if" && p.type==="int" ? "index" : "port";
  }
  return {id,function:fn.id,inputs};
}

export function initialSpec(kind:StructureKind, library:Definition[]):StructureSpec {
  const find = (name:string)=>library.find(d=>d.name===name) ?? library[0];
  const arm = (id:string,fn:Definition):BodyBranch=>({
    steps:[makeStep(id,fn,kind,[])], outputs:fn.outputs.map(o=>id+"."+o.id),
  });
  return {kind,branches:kind==="if" ? [arm("s1",find("Integer Input")),arm("s2",find("Constant · int"))]
    : [arm("s1",find("Offset"))]};
}

export function StructureDialog({request,library,cancel,submit}:{
  request:StructureRequest; library:Definition[]; cancel:()=>void;
  submit:(spec:StructureSpec)=>Promise<string|null>;
}) {
  const {kind,node} = request;
  const pinned=node?.structure?.definitions;
  function definition(step:BodyStep) {
    return pinned?.[step.id]?.id===step.function ? pinned[step.id] : library.find(f=>f.id===step.function)!;
  }
  function ports(steps:BodyStep[]) {
    return steps.flatMap(s=>definition(s).outputs.map(p=>({ref:s.id+"."+p.id,type:p.type})));
  }
  function append(spec:StructureSpec, index:number, fn:Definition) {
    const id = "s"+(1+Math.max(0,...spec.branches.flatMap(b=>b.steps.map(s=>Number(s.id.slice(1))))));
    const branches=spec.branches.map((b,i)=>{
      if(i!==index) return b;
      const step=makeStep(id,fn,kind,ports(b.steps));
      return {steps:[...b.steps,step],outputs:ports([step]).map(o=>o.ref)};
    });
    return {...spec,branches};
  }
  const [spec,setSpec]=useState(()=>{
    const initial=node?.structure?.spec ?? initialSpec(kind,library);
    return request.append ? append(initial,request.branch ?? 0,request.append) : initial;
  });
  const [error,setError]=useState("");
  const [saving,setSaving]=useState(false);
  const dialog=useRef<HTMLDialogElement>(null);
  useLayoutEffect(()=>{
    const el=dialog.current!;
    el.showModal();
    return ()=>el.close();
  },[]);
  function update(i:number, next:BodyBranch) {
    setError("");
    setSpec({...spec,branches:spec.branches.map((b,j)=>i===j?next:b)});
  }
  function changeSteps(i:number,steps:BodyStep[]) {
    const refs=ports(steps).map(o=>o.ref);
    const kept=spec.branches[i].outputs.filter(k=>refs.includes(k));
    update(i,{steps,outputs:kept.length ? kept : ports(steps.slice(-1)).map(o=>o.ref)});
  }
  const types=spec.branches.map(b=>b.outputs.map(k=>ports(b.steps).find(o=>o.ref===k)?.type));
  const mismatch=kind==="if" && JSON.stringify(types[0])!==JSON.stringify(types[1]);
  const noItem=kind==="each" && !spec.branches[0].steps.some(s=>Object.values(s.inputs).includes("item"));
  return <dialog ref={dialog} className="project-dialog flow-dialog structure-dialog"
    aria-labelledby="structure-title" onKeyDown={e=>e.stopPropagation()} onCancel={cancel}>
    <form onSubmit={async e=>{
      e.preventDefault();
      if (saving) return;
      setSaving(true);
      try {
        const failure=await submit(spec);
        if(failure) setError(failure);
      } finally {setSaving(false);}
    }}>
      <h3 id="structure-title">{node?"Edit":"Create"} {titles[kind]}</h3>
      <p>{kind==="each" ? "Each Group member becomes Item, in order. Index starts at 0." :
          kind==="range" ? "Index starts at 0. Set count on the frame or connect an integer." :
          "Only the selected branch runs. Match the output types and order on both sides."}
        {" "}Use a frame port for an external input or local parameter.</p>
      <div className="body-columns">
        {spec.branches.map((body,i)=><section key={i} className="body-column">
          <strong>{kind==="if" ? i?"Else · false":"If · true" : "Loop body"}</strong>
          {body.steps.map((step,j)=>{
            const fn=definition(step), prior=body.steps.slice(0,j);
            const missing=!library.some(d=>d.id===step.function);
            return <div className="body-editor" key={step.id}>
              <div className="body-function">
                <strong>{step.id}</strong>
                <select aria-label={"Function "+step.id} value={step.function} onChange={e=>{
                  const next=library.find(d=>d.id===e.target.value)!;
                  changeSteps(i,body.steps.map(s=>s===step ? makeStep(s.id,next,kind,ports(prior)) : s));
                }}>
                  {missing && <option value={step.function}>{fn.name} · unavailable</option>}
                  {library.map(d=><option key={d.id} value={d.id}>{d.name} · {d.category}</option>)}
                </select>
                <button className="icon-button" type="button" aria-label={"Remove "+step.id}
                  disabled={body.steps.length===1} onClick={()=>changeSteps(i,body.steps.filter(s=>s!==step))}>×</button>
              </div>
              {fn.inputs.map(p=>{
                const ref=step.inputs[p.id];
                const options=[{ref:"port",label:step.id+"_"+p.id+" · Frame port"},
                  ...(kind==="each"?[{ref:"item",label:"Item"}]:[]),
                  ...(kind!=="if" && p.type==="int"?[{ref:"index",label:"Index"}]:[]),
                  ...ports(prior).filter(o=>o.type===p.type || p.type==="optional["+o.type+"]")
                    .map(o=>({ref:o.ref,label:o.ref}))];
                const invalid=!options.some(opt=>opt.ref===ref);
                return <label key={p.id}><span>{p.id}<small>{p.type}</small></span>
                  <select aria-label={step.id+" input "+p.id} value={invalid?"":ref} required onChange={e=>{
                    const inputs={...step.inputs,[p.id]:e.target.value};
                    update(i,{...body,steps:body.steps.map(s=>s===step?{...s,inputs}:s)});
                  }}>
                    {invalid && <option value="">Reconnect input…</option>}
                    {options.map(o=><option key={o.ref} value={o.ref}>{o.label}</option>)}
                  </select>
                </label>;
              })}
              {fn.effect && <p className="effect-tag">{fn.effect}</p>}
            </div>;
          })}
          <select className="body-add" value="" aria-label={"Add function "+(i+1)} disabled={body.steps.length>=128}
            onChange={e=>{setSpec(append(spec,i,library.find(d=>d.id===e.target.value)!));setError("");}}>
            <option value="" disabled>＋ Add function…</option>
            {library.map(d=><option key={d.id} value={d.id}>{d.name} · {d.category}</option>)}
          </select>
          <fieldset><legend>{kind==="if"?"Return":"Collect in order"}</legend>
            {ports(body.steps).map(o=>{
              const position=body.outputs.indexOf(o.ref);
              return <label key={o.ref}><input type="checkbox" checked={position>=0}
                onChange={e=>update(i,{...body,outputs:e.target.checked ? [...body.outputs,o.ref] : body.outputs.filter(k=>k!==o.ref)})}/>
                <span>{o.ref} · {o.type}</span>
                {position>=0 && <small>→ {position===0?"result":"result_"+(position+1)}</small>}
              </label>;
            })}
          </fieldset>
        </section>)}
      </div>
      <div className="body-save">
        {(error || noItem || mismatch || types.some(t=>!t.length)) && <p className="error-text" role="alert">
          {error || (noItem?"Bind at least one input to Item.":mismatch?"Branch output types must match.":"Choose an output.")}
        </p>}
        <div className="dialog-actions">
          <button type="button" className="button" disabled={saving} onClick={cancel}>Cancel</button>
          <button className="button primary" disabled={saving || mismatch || noItem || types.some(t=>!t.length)}>
            {node?"Apply changes":"Place frame"}
          </button>
        </div>
      </div>
    </form>
  </dialog>;
}
