import { useLayoutEffect, useRef, useState } from "react";
import type { Proposal } from "./desktop";

export function CodexDialog({proposal, busy, error, cancel, accept, canShareLibrary}: {
  proposal: Proposal | null; busy:boolean; error:string | null; cancel:()=>void; accept:(library:boolean)=>void; canShareLibrary?:boolean;
}) {
  const [library,setLibrary]=useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const element = dialog.current!;
    element.showModal();
    element.querySelector("h3")?.focus();
    return () => element.close();
  }, []);
  return <dialog ref={dialog} className={`project-dialog effect-dialog codex-dialog ${proposal?"review":""}`}
    aria-labelledby="codex-title" onCancel={e=>{e.preventDefault(); if (!busy) cancel();}}
    onKeyDown={e=>e.stopPropagation()}>
    <h3 id="codex-title" tabIndex={-1}>{proposal?"Review Python from Codex":"Share this board with Codex?"}</h3>
    {proposal ? <>
      <p>Review the entire script. Loading runs module code now and on each node call with your Windows permissions.
        Only save and load code you trust. The project does not store the script.</p>
      {proposal.path && <p className="dialog-file">Install in {proposal.path} · Remember this code on this computer</p>}
      <pre tabIndex={0} dir="ltr">{proposal.source}</pre>
    </> : <>
      <p>Use the ScientificFlow tools in the Codex client to add, connect, move, configure or remove nodes.
        Changes appear here immediately. Run and save stay under your control.</p>
      <p>Codex can receive this board’s name, layout, ports, numeric and boolean settings, status and function catalog.
        Results and script contents are excluded. Other local tools using this Windows account can also access the link.</p>
      <p>Switching boards or closing this window stops sharing. You can undo the latest Codex batch before the next edit or run.</p>
      {canShareLibrary && <label className="share-library"><input type="checkbox" checked={library}
        onChange={e=>setLibrary(e.target.checked)} /> Manage node library</label>}
      {library && <p>Allow Codex to list paths, create and move folders, move or archive files, save and place compounds,
        and propose Python files for review. File changes persist across projects and cannot be undone on the board.</p>}
    </>}
    {error && <p role="alert" className="error-text">{error}</p>}
    <div className="dialog-actions">
      <button className="button" disabled={busy} onClick={cancel}>{proposal?"Reject":"Cancel"}</button>
      <button className="button primary" disabled={busy} onClick={()=>accept(library)}>
        {proposal?.path?"Install & load Python…":proposal?"Save & load Python…":"Share board"}</button>
    </div>
  </dialog>;
}
