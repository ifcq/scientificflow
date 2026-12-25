import {useLayoutEffect, useMemo, useRef, useState} from "react";
import type { Definition, FileLibrary, GroupOptions, NodeFile } from "./types";
import { libraryTree, type Branch } from "./library-tree";
import { desktop } from "./api";

export const dragType = "application/x-scientificflow-definition";
type Manage = (action:string,payload:Record<string,unknown>)=>Promise<boolean>;
type Dialog = {file:NodeFile; mode:"mkdir"|"move"|"archive"|"actions"|"approve"; source?:string; digest?:string};

function FileDialog({state,busy,close,manage}:{
  state:Dialog; busy:boolean; close:()=>void; manage:Manage;
}) {
  const ref=useRef<HTMLDialogElement>(null);
  useLayoutEffect(()=>{
    const dialog=ref.current!;
    dialog.showModal();
    dialog.querySelector("input")?.select();
    return ()=>dialog.close();
  },[]);
  const {file}=state, path=file.path;
  const [mode,setMode]=useState(state.mode);
  const [name,setName]=useState(state.mode==="mkdir"?"":path);
  const [error,setError]=useState("");
  const title={mkdir:"New folder",move:"Move or rename",archive:"Archive from library?",
    actions:"Library item",approve:"Review Python file"}[mode];
  const send=async(action:string,payload:Record<string,unknown>)=>{
    setError("");
    try { if(await manage(action,payload)) close(); }
    catch(e){setError(String(e));}
  };
  return <dialog ref={ref} className={"project-dialog effect-dialog codex-dialog "+(mode==="approve"?"review":"")}
    aria-label={title} onKeyDown={e=>e.stopPropagation()} onCancel={e=>{e.preventDefault();if(!busy) close();}}>
    <form onSubmit={e=>{e.preventDefault();
      if(mode==="mkdir") void send(mode,{path:path+"/"+name});
      if(mode==="move") void send(mode,{path,target:name});
      if(mode==="archive") void send(mode,{path});
    }}>
      <h3>{title}</h3><p className="dialog-file">{path}</p>
      {mode==="actions" && <div className="file-options">
        {file.kind==="folder" && <>
          <button type="button" disabled={busy} onClick={()=>{setName("");setMode("mkdir");}}>＋ New folder</button>
          <button type="button" disabled={busy} onClick={()=>void send("import",{path})}>Import Python here…</button>
        </>}
        {path.includes("/") && <>
          <button type="button" disabled={busy} onClick={()=>setMode("move")}>Move or rename…</button>
          <button type="button" disabled={busy} onClick={()=>setMode("archive")}>Archive…</button>
        </>}
      </div>}
      {(mode==="move"||mode==="mkdir") && <label className="dialog-label">
        {mode==="move"?"Destination including filename or folder name":"Folder name"}
        <input required autoFocus value={name} maxLength={210} onChange={e=>setName(e.target.value)}
          placeholder={mode==="move"?"UserNodes/Signal/Filter.py":"Signal"}/>
      </label>}
      {mode==="archive" && <p>Move this item and its contents to ArchivedNodes beside the Nodes folder.
        Existing board instances keep their loaded definitions. Move files back in Explorer to restore.</p>}
      {mode==="approve" && <>
        <p>Only approve trusted scripts. Module code runs during registration and on each node call with your
           Windows permissions. This computer remembers this exact script and environment.</p>
        <pre tabIndex={0} dir="ltr">{state.source}</pre>
      </>}
      {file.error && <p className="error-text">{file.error}</p>}
      {error && <p className="error-text" role="alert">{error}</p>}
      <div className="dialog-actions">
        <button type="button" disabled={busy} onClick={close}>Cancel</button>
        {mode==="approve" && <button type="button" disabled={busy} className="button primary"
          onClick={()=>void send("approve",{path,digest:state.digest})}>Trust & register…</button>}
        {mode!=="actions" && mode!=="approve" && <button className="button primary" type="submit"
          disabled={busy || (mode==="move" && name===path)}>{mode==="archive"?"Archive":mode==="mkdir"?"Create":"Move"}</button>}
      </div>
    </form>
  </dialog>;
}

export function Library({definitions,files,disabled,onPlace,searchRef,groupOptions,onGroup,onLoad,loading,manage,review}:{
  definitions:Definition[]; files?:FileLibrary; disabled:boolean; onPlace:(definition:Definition)=>void;
  searchRef:React.RefObject<HTMLInputElement|null>; groupOptions:GroupOptions; onGroup:(op:string)=>void;
  onLoad:()=>Promise<void>; loading:boolean; manage:Manage;
  review:(path:string)=>Promise<{source:string;digest:string}>;
}) {
  const [search,setSearch]=useState("");
  const [filteredClosed,setFilteredClosed]=useState(new Set<string>());
  const [normalClosed,setNormalClosed]=useState(new Set(["Builtin/Constants","Builtin/Scientific","Builtin/Group operations"]));
  const [closed,setClosed]=search.trim()?[filteredClosed,setFilteredClosed] as const:[normalClosed,setNormalClosed] as const;
  const [dialog,setDialog]=useState<Dialog|null>(null);
  const [error,setError]=useState("");
  const tree=useMemo(()=>libraryTree(files,definitions,groupOptions.operations,search),
    [files,definitions,groupOptions,search]);
  const root:NodeFile={path:"UserNodes",kind:"folder"};
  function actions(file:NodeFile) {setError("");setDialog({file,mode:"actions"});}
  function more(file:NodeFile) {
    return <button className="file-more" disabled={disabled} type="button" aria-label={"Manage "+file.path}
      title={"Manage "+file.path} onClick={()=>actions(file)}>···</button>;
  }
  async function inspect(file:NodeFile) {
    try {setError("");setDialog({file,mode:"approve",...await review(file.path)});}
    catch(e){setError(String(e));}
  }
  function render(b:Branch,depth:number):React.ReactNode {
    const open=!closed.has(b.path);
    return <section key={b.path} className="tree-branch" style={{paddingLeft:depth>0&&depth<6?11:0}}>
      <div className="tree-line" onContextMenu={e=>{if(b.folder&&!disabled){e.preventDefault();actions(b.folder);}}}>
        <button className="category-toggle" title={b.path} aria-expanded={open}
          onClick={()=>setClosed(prev=>{const next=new Set(prev);if(open)next.add(b.path);else next.delete(b.path);return next;})}>
          <span>{open?"⌄":"›"}</span><strong>{b.label}</strong><span className="category-count">{b.count}</span>
        </button>
        {b.folder && more(b.folder)}
      </div>
      {open && <>
        {[...b.children.values()].map(child=>render(child,depth+1))}
        {!b.count && !b.children.size && <small className="empty-folder">Empty folder</small>}
        {b.items.map(({file,definition:d,group,name,detail})=>
          <div key={d?.id??file?.path??group} className="tree-line leaf"
            onContextMenu={e=>{if(file&&!disabled){e.preventDefault();actions(file);}}}>
            <button type="button" disabled={disabled} draggable={!!d&&!disabled} className="library-item"
              aria-label={(d?"Place ":group?"Configure ":"Review ")+name} title={(file?.path??name)+" · "+detail}
              onDragStart={e=>{if(d){e.dataTransfer.setData(dragType,d.id); e.dataTransfer.effectAllowed="copy";}}}
              onClick={()=>d?onPlace(d):group?onGroup(group):file&&void inspect(file)}>
              <span className="library-glyph">{group?"▤":!d?"Py":d.nodeFile?"◫":d.category==="Control flow"?"↻":"ƒ"}</span>
              <span className="library-item-text"><strong>{name}</strong>
                <small className={!d&&!group?"effect-tag":""}>{detail}</small>
                {d?.effect && <small className="effect-tag">Approval required</small>}
              </span>
              {!file&&<span className="library-plus">+</span>}
            </button>
            {file && more(file)}
          </div>)}
      </>}
    </section>;
  }
  return <aside className="library" aria-label="Function library">
    <div className="library-heading">
      <div><div className="eyebrow">NODE LIBRARY</div><h2>Functions</h2></div>
      <span className="count-chip">{tree.count}</span>
    </div>
    <label className="search"><span aria-hidden="true">⌕</span>
      <input ref={searchRef} value={search} onChange={e=>{setSearch(e.target.value);setFilteredClosed(new Set());}}
        aria-label="Search functions" placeholder="Search functions or folders…"/>
      {search?<button type="button" aria-label="Clear search" onClick={()=>setSearch("")}>×</button>:<kbd>Ctrl K</kbd>}
    </label>
    {files && desktop && <div className="library-tools">
      <button disabled={disabled} title="Create folder in UserNodes" onClick={()=>setDialog({file:root,mode:"mkdir"})}>＋ Folder</button>
      <button disabled={disabled} title="Copy Python file into UserNodes for review"
        onClick={()=>{setError("");void manage("import",{path:root.path}).catch(e=>setError(String(e)));}}>Import .py</button>
      <button title="Open library in Explorer" onClick={()=>void desktop?.folder().catch(e=>setError(String(e)))}>Open</button>
      <button title="Refresh library" aria-label="Refresh library" disabled={disabled}
        onClick={()=>{setError("");void manage("refresh",{}).catch(e=>setError(String(e)));}}>↻</button>
    </div>}
    {desktop ? <button className="small-button load-script" disabled={disabled} title="Register a trusted Python file for this session only"
      onClick={()=>{setSearch("");setNormalClosed(new Set());void onLoad();}}>
      {loading?"Loading Python…":"＋ Load Python script · session only"}</button>
      :<p className="library-help">Drag to the canvas, or click to place an independent node.</p>}
    {(error||!!files?.skipped) && <p className="error-text">{error||files?.skipped+" inaccessible or unsupported paths"}</p>}
    <div className="library-list">
      {[...tree.children.values()].map(child=>render(child,0))}
      {!tree.children.size && <p className="no-matches">No matching functions.</p>}
    </div>
    <div className="library-footer"><span className="local-dot"/>{files?"Right-click to manage files":"Registered Python functions"}<span>Local</span></div>
    {dialog && <FileDialog state={dialog} busy={disabled} close={()=>setDialog(null)} manage={manage}/>}
  </aside>;
}
