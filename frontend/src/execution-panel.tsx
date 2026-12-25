import { useLayoutEffect, useRef } from "react";
import type { Command, EditorNode, EffectRequest } from "./types";
import type { executionControls } from "./execution-controls";

type SendCommand = (action: Command, payload: Record<string, unknown>) => void;

export function ExecutionButtons({ controls, selected, selection, command, onRunNode, runAll }: {
  controls: ReturnType<typeof executionControls>;
  selected: EditorNode | undefined;
  selection: string[];
  command: SendCommand;
  onRunNode: (id: string) => void;
  runAll: () => void;
}) {
  const {running, phase} = controls;
  return <>
    <button className="button" disabled={!selected || selected.source || !!selected.unavailable || !controls.canRun} onClick={() => selected && onRunNode(selected.id)}>
      <span>▷</span> Run node
    </button>
    <button className="button" disabled={!selection.length || !controls.canRun}
      title="Run selected targets and required upstream nodes once" onClick={() => void command("run_selected", {targets: selection})}>Run selected{selection.length > 1 ? ` (${selection.length})` : ""}</button>
    <button className="button" disabled={!controls.canStep}
      title="Execute one pending node, keeping the same locked plan" onClick={() => {
        if (!running) command("start_step", {targets: selection});
        else if (controls.pauseId) command("continue_step", {pause_id: controls.pauseId});
      }}>Step</button>
    <button className="button primary" disabled={!controls.canRun} onClick={runAll}>
      <span>▶</span> Run all
    </button>
    {phase === "paused" || phase === "pausing" ? <button className="button" disabled={!controls.canResume}
      onClick={() => void command("resume", {})}>Resume</button> :
      <button className="button" disabled={!controls.canPause} onClick={() => void command("pause", {})}>Pause</button>}
    <button className="button stop" disabled={!controls.canStop}
      onClick={() => void command("stop", {})}><span>■</span> Stop</button>
  </>;
}

export function EffectDialog({ authorization, busy, command, minimize }: {
  minimize: () => void;
  authorization: EffectRequest;
  busy: boolean;
  command: SendCommand;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const element = dialog.current!;
    element.showModal();
    element.querySelector("h3")?.focus();
    return () => element.close();
  }, [authorization.id]);
  return <dialog ref={dialog} className="project-dialog effect-dialog" role="alertdialog"
      aria-modal="true" aria-labelledby="effect-dialog-title"
      onCancel={event => {event.preventDefault(); if (!busy) minimize();}}
      onKeyDown={event => event.stopPropagation()}>
      <h3 id="effect-dialog-title" tabIndex={-1}>Authorize external operation?</h3>
      <p className="dialog-file">{authorization.name} · {authorization.node_id}</p>
      <p>{authorization.effect}</p>
      <p className="muted">This call has not started. Review the frozen input values. Large values are summarized; trusted Python operations may not be reversible.</p>
      <dl className="effect-inputs">{authorization.inputs.map(([name,type,value]) => <div key={name}><dt>{name} · {type}</dt><dd>{value === "" ? '""' : value}</dd></div>)}</dl>
      <p className="muted">Approval is for this exact call only; it is not saved or reused. Stop cancels the plan without invoking this operation.</p>
      <div className="dialog-actions"><button className="button" disabled={busy} onClick={minimize}>View canvas</button>
      <button className="button stop" disabled={busy} onClick={() => void command("stop", {})}>Stop without approving</button>
      <button className="button primary" disabled={busy} onClick={() => void command("authorize_effect", {request_id:authorization.id,node_id:authorization.node_id})}>Authorize once</button></div>
    </dialog>;
}
