import {registerResultRenderer, type RendererProps} from "./registry";
import type {JsonValue} from "../types";

// Example extension using ordinary HTML elements and JavaScript.
// Additional trusted renderers can be registered here and included by the normal build.
function SummaryCard({data}:RendererProps) {
  const payload=data.data;
  if (!payload || Array.isArray(payload) || typeof payload !== "object")
    return <pre className="object-text">{JSON.stringify(payload, null, 2)}</pre>;
  return <div className="result-summary-card">
    {Object.entries(payload).map(([name,value]:[string,JsonValue])=>
      <div className="result-summary-field" key={name}>
        <span>{name}</span>
        <strong>{typeof value === "string" ? value : JSON.stringify(value)}</strong>
      </div>)}
  </div>;
}

registerResultRenderer("example.summary",SummaryCard);
