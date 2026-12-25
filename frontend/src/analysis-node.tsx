import { useEffect, useState } from "react";
import { Handle, Position, useUpdateNodeInternals, type Node, type NodeProps } from "@xyflow/react";
import type { EditorNode, NodeState, ParameterView } from "./types";

export type NodeActions = {
  scopeKey: string;
  drafts: Map<string, Map<string,string>>;
  draftsChanged: () => void;
  run: (id: string) => void;
  inspect: (id: string, port: string) => void;
  parameter: (id: string, name: string, text: string) => Promise<string | undefined>;
  useLocal: (id:string, name:string) => void;
  editStructure: (node:EditorNode)=>void;
  editCompound: (id:string)=>void;
  expand: (id: string, expanded: boolean) => void;
};
export type FlowNode = Node<{
  model: EditorNode;
  actions: NodeActions;
  active: boolean;
  busy: boolean;
}, "analysis">;

export function stateLabel(state: NodeState): { label: string; tone: string } {
  if (state.running) return { label: "Running", tone: "running" };
  if (state.error) return { label: "Error", tone: "error" };
  if (state.cancelled) return { label: "Stopped", tone: "stale" };
  if (state.missing_inputs.length) {
    return { label: state.has_result ? "Stale · missing" : "Missing input", tone: "stale" };
  }
  if (state.dirty) return { label: state.has_result ? "Stale" : "Not run", tone: "stale" };
  return { label: "Current", tone: "current" };
}

export function Status({ state, unavailable }: { state: NodeState; unavailable?: string | null }) {
  const { label, tone } = unavailable ? {label: "Unavailable", tone: "error"} : stateLabel(state);
  return <span className={`state-badge ${tone}`}><span className="state-dot" />{label}</span>;
}

export function displayValue(value: string) {
  return value === "" ? '""' : value;
}

function ParameterControl({
  model, parameter, busy, active, actions,
}: {
  model: EditorNode;
  parameter: ParameterView;
  busy: boolean;
  active: boolean;
  actions: NodeActions;
}) {
  const [owner,field] = model.compound ? parameter.name.split(".") : [model.id,parameter.name];
  const key = `${actions.scopeKey}:${owner}`;
  const [draft, displayDraft] = useState(() => actions.drafts?.get(key)?.get(field) ?? parameter.value ?? "");
  function setDraft(text: string, applied = parameter.value ?? "") {
    const fields = actions.drafts.get(key) ?? new Map<string,string>();
    if (text === applied) fields.delete(field);
    else fields.set(field, text);
    if (fields.size) actions.drafts.set(key, fields);
    else actions.drafts.delete(key);
    actions.draftsChanged();
    displayDraft(text);
  }
  useEffect(() => {
    displayDraft(actions.drafts?.get(key)?.get(field) ?? parameter.value ?? "");
  }, [actions.drafts, key, parameter.name, parameter.value]);
  // Show the committed input while locked. Keep any unsent text local so
  // unlocking cannot silently discard it or apply it to a future plan.
  const displayed = active ? parameter.value ?? "" : draft;
  const locked = busy || active || !parameter.editable;
  const name = `${model.definition.name} (${model.id}) ${parameter.name}`;
  const changed = displayed !== (parameter.value ?? "");
  const list = parameter.control?.startsWith("list[");

  async function apply() {
    if (changed && !locked) {
      const value = await actions.parameter(owner, field, draft);
      if (value !== undefined) setDraft(value, value);
    }
  }

  if (parameter.connected) {
    return <div className="parameter-note">Linked input · local {displayValue(parameter.summary)}</div>;
  }
  if ((parameter.value === null && !list) || !parameter.control) {
    return <div className="parameter-note" title={parameter.summary}>{parameter.summary} · read-only</div>;
  }
  return (
    <div className={`parameter-control nodrag nopan${list ? " list-control" : ""}`}>
      {parameter.control === "bool" ? (
        <select aria-label={name} value={displayed} onChange={(e) => setDraft(e.target.value)} disabled={locked}>
          <option value="true">true</option>
          <option value="false">false</option>
        </select>
      ) : list ? (
        <textarea aria-label={name} data-testid={`parameter-${model.id}-${parameter.name}`}
          className="nowheel" value={displayed} disabled={locked} maxLength={16384} rows={2}
          spellCheck={false} placeholder={parameter.value === null ? "Enter replacement list" : "[1.0,2.0]"}
          onChange={e => setDraft(e.target.value)}
          onKeyDown={e => {
            if (e.key === "Escape") setDraft(parameter.value ?? "");
            if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void apply(); }
          }} />
      ) : (
        <input
          aria-label={name}
          data-testid={`parameter-${model.id}-${parameter.name}`}
          value={displayed}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") { e.preventDefault(); void apply(); }
            if (e.key === "Escape") { setDraft(parameter.value ?? ""); }
          }}
          inputMode={parameter.control === "int" ? "numeric" : parameter.control === "float" ? "decimal" : "text"}
          maxLength={4096}
          disabled={locked}
        />
      )}
      {parameter.unit && <span className="unit">{parameter.unit}</span>}
      <button
        className={`apply-button ${changed ? "changed" : ""}`}
        type="button"
        disabled={!changed || locked}
        onClick={() => void apply()}
        aria-label={`Apply ${name}`}
        title={changed ? "Apply the pending parameter (does not run)" : "Parameter is applied"}
      >Apply</button>
      {list && parameter.value === null && <small>{parameter.summary} · Apply replaces the full list</small>}
      {changed && <small>Not applied · Run and Save use the applied value</small>}
    </div>
  );
}

export function AnalysisNode({ data, selected }: NodeProps<FlowNode>) {
  const { model, actions, active, busy } = data;
  const definition = model.definition;
  const connectable = !active && !busy;
  const frame = model.structure;
  const fixed = definition.parameters.filter((p) => p.kind === "fixed");
  const updateInternals = useUpdateNodeInternals();
  useEffect(() => { updateInternals(model.id); }, [model.id, model.expanded, model.compound, frame, updateInternals]);
  return (
    <article className={`analysis-node ${frame ? "structure-node" : ""} ${model.compound ? "compound-node" : ""} ${selected ? "selected" : ""} ${model.state.running ? "executing" : ""}`}
      data-testid={`node-${model.id}`} aria-label={`${definition.name} node ${model.id}`}>
      <header className={`node-header ${model.source ? "source-header" : ""}`}>
        <div className="node-glyph" aria-hidden="true">{frame ? frame.spec.kind==="if" ? "⑂" : "↻" : model.compound ? "◇" : definition.category === "Math" ? "ƒ" : "●"}</div>
        <div className="node-title">
          <strong>{definition.name}</strong>
          <span>{definition.category} · {model.id}</span>
        </div>
        {model.source ? <span className="source-lock" title="Stored immutable value">DATA</span> :
        <button className="node-run nodrag nopan" title="Run this node and its necessary upstream nodes"
          aria-label={`Run ${definition.name} (${model.id})`}
          onClick={() => actions.run(model.id)} disabled={active || busy || !!model.unavailable}>▷</button>}
      </header>
      <div className="node-state-row">
        <Status state={model.state} unavailable={model.unavailable} />
        {definition.effect && <span className="effect-tag" title={definition.effect}>Approval required</span>}
        {fixed.length > 0 && <span className="muted">{fixed.length} fixed</span>}
      </div>
      {model.compound && <div className="compound-tools nodrag nopan">
        <button className="small-button" disabled={active || busy} onClick={e=>{
          e.stopPropagation(); actions.expand(model.id,true);
        }}>Expand · {model.compound.members.length} nodes</button>
        <button className="small-button" disabled={active || busy} onClick={e=>{
          e.stopPropagation(); actions.editCompound(model.id);
        }}>Edit ports</button>
      </div>}
      {model.subgraph && !frame && <button className="subgraph-toggle nodrag nopan" aria-expanded={model.expanded}
        aria-label={`${model.expanded ? "Fold" : "Expand"} parameters (${model.id})`}
        disabled={busy || active} onClick={event => { event.stopPropagation(); actions.expand(model.id,!model.expanded); }}>
        <span>{model.expanded ? "⌄" : "›"}</span> {model.expanded ? "Fold parameter subgraph" : `Expand parameters · ${model.parameters.length}`}
      </button>}
      {definition.inputs.length > 0 && <section className="port-section" aria-label="Inputs">
        <div className="section-label">INPUTS</div>
        {definition.inputs.map((port) => {
          const parameter = model.parameters.find((p) => p.name === port.id);
          const missing = model.state.missing_inputs.includes(port.id);
          return (
            <div key={port.id} className="input-block">
              <div className="port-row">
                <Handle
                  id={`in:${port.id}`} type="target" position={Position.Left}
                  className={`typed-handle ${port.type === "int" || port.type === "float" ? "numeric" : "other"}`}
                  isConnectable={connectable}
                  isConnectableStart={connectable} isConnectableEnd={connectable}
                  aria-disabled={!connectable}
                  title={`Input ${port.id}: ${port.type}`}
                  aria-label={`${definition.name} (${model.id}) input ${port.id}`}
                  data-testid={`in-${model.id}-${port.id}`}
                />
                <span className="port-label">{port.id}</span>
                {missing && <span className="required-indicator" title="External input not connected">{parameter ? "Missing" : "Required"}</span>}
                <span className="type-label">{port.type}</span>
              </div>
              {parameter && missing && <button type="button" className="small-button nodrag nopan" disabled={busy || active}
                onClick={()=>model.compound ? actions.useLocal(port.id.split(".")[0],port.id.split(".")[1]) : actions.useLocal(model.id,port.id)}>Use local {port.id}</button>}
              {parameter && !model.expanded && <ParameterControl model={model} parameter={parameter} busy={busy} active={active} actions={actions} />}
            </div>
          );
        })}
      </section>}
      {model.expanded && model.subgraph && <section className="subgraph-panel" aria-label="Internal parameter subgraph">
        <div className="section-label">SUBGRAPH · INTERNAL</div>
        {model.subgraph.inputs.map(boundary => {
          const parameter = model.parameters.find(p => p.name === boundary.id);
          const control = model.subgraph?.controls[boundary.id];
          const link = model.subgraph?.links.find(l => l.target === boundary.node && l.target_port === boundary.port);
          return <div key={boundary.id} className="inner-binding">
            {parameter && control ? <div className={`inner-constant ${link?.active ? "" : "inactive"}`}>
              <strong>Constant · {parameter.name}</strong>
              <code>{control} · {parameter.type}</code>
              <ParameterControl model={model} parameter={parameter} busy={busy} active={active} actions={actions} />
            </div> : <div className="inner-boundary">Input boundary · {boundary.id}</div>}
            {parameter && boundary.external && <div className="inner-boundary">External input · {boundary.id}</div>}
            <div className={`inner-wire ${link && !link.active ? "inactive" : ""}`} title={link && !link.active ? "Local connection bypassed by external boundary" : "Internal connection"}>
              <span>{link && !link.active ? "↳" : "↓"}</span> {boundary.node}.{boundary.port}
            </div>
          </div>;
        })}
        <div className="inner-raw"><div className="eyebrow">RAW FUNCTION · raw</div><strong>{definition.name}</strong>
          {definition.inputs.map(p => <div key={p.id} className="inner-port">← {p.id} <small>{p.type}</small></div>)}
          {fixed.map(p => <div key={p.name} className="inner-port">Fixed · {p.name} <small>{p.fixed_summary}</small></div>)}
          {model.subgraph.outputs.map(p => <div key={p.id} className="inner-port">{p.port} → {p.id}</div>)}
        </div>
        <div className="inner-wire">↓ Output boundary</div>
      </section>}
      {frame && <section className="structure-body nodrag nopan" aria-label="Structure body">
        <div className="structure-body-title">
          <strong>{frame.spec.kind==="each" ? "Group → Item + Index" : frame.spec.kind==="range" ? "Index · 0 … count − 1" : "Boolean switch"}</strong>
          <button className="small-button" disabled={active || busy}
            onClick={e=>{e.stopPropagation();actions.editStructure(model);}}>Edit body</button>
        </div>
        <div className="structure-arms">
          {frame.spec.branches.map((branch,i)=><div className="structure-arm" key={i} data-branch={i}>
            {frame.spec.kind==="if" && <div className="section-label">
              {i===0?"IF · TRUE":"ELSE · FALSE"}{frame.selected===i && <strong> · Selected</strong>}
            </div>}
            {branch.steps.map(step=>{
              const fn=frame.definitions[step.id];
              return <div className="structure-step" key={step.id}>
                <strong><small>{step.id}</small> {fn.name}</strong>
                {fn.inputs.map(p=><span key={p.id}>{p.id} ← {step.inputs[p.id]==="port"?step.id+"_"+p.id:step.inputs[p.id]}</span>)}
                {fn.effect && <span className="effect-tag">Approval required</span>}
                {frame.missing[step.id] && <span className="error-text">{frame.missing[step.id]}</span>}
              </div>;
            })}
            <div className="structure-return">{frame.spec.kind==="if"?"Return":"Collect"} · {branch.outputs.join(", ")}</div>
          </div>)}
        </div>
      </section>}
      <section className="port-section outputs-section" aria-label="Outputs">
        <div className="section-label">OUTPUTS</div>
        {definition.outputs.map((port) => (
          <div key={port.id} className="output-block">
            <div className="port-row">
              <span className="port-label">{port.id}</span>
              <span className="type-label">{port.type}</span>
              <Handle
                id={`out:${port.id}`} type="source" position={Position.Right}
                className={`typed-handle ${port.type === "int" || port.type === "float" ? "numeric" : "other"}`}
                isConnectable={connectable}
                isConnectableStart={connectable} isConnectableEnd={connectable}
                aria-disabled={!connectable}
                title={`Output ${port.id}: ${port.type}`}
                aria-label={`${definition.name} (${model.id}) output ${port.id}`}
                data-testid={`out-${model.id}-${port.id}`}
              />
            </div>
            <div className={`result-value ${model.results !== null && model.state.dirty ? "old" : ""}`}
              data-testid={`result-${model.id}-${port.id}`}
              title={model.results !== null ? model.results[port.id] : "No successful result yet"}>
              {model.results !== null ? displayValue(model.results[port.id]) : <span className="muted">— No result</span>}
              {model.results !== null && model.state.dirty && <span className="old-label">Old</span>}
            </div>
            {model.results !== null && <button className="result-inspect nodrag nopan"
              aria-label={`Inspect ${definition.name} (${model.id}) output ${port.id}`}
              onClick={e => { e.stopPropagation(); actions.inspect(model.id, port.id); }}>
              Inspect result ↗
            </button>}
          </div>
        ))}
      </section>
      {model.state.error && <div className="node-error" title={model.state.error}>{model.state.error}</div>}
    </article>
  );
}
