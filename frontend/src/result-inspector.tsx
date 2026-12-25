import { useEffect, useState } from "react";
import { api, desktop } from "./api";
import type { EditorNode, ResultPreview, Scope } from "./types";
import { ResultContent } from "./result-renderers";

export function ResultInspector({ scope, node, port, disabled, copy, close, back }: {
  scope: Scope; node: EditorNode; port: string; disabled: boolean;
  copy: (key: string) => void; close: () => void; back: () => void;
}) {
  const [path, setPath] = useState<number[]>([]);
  const [offset, setOffset] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [data, setData] = useState<ResultPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [exported, setExported] = useState<{blob: Blob; key: string} | null>(null);
  const [downloadLink, setDownloadLink] = useState<{ blob: Blob; url: string } | null>(null);
  useEffect(() => {
    if (exported === null) { setDownloadLink(null); return; }
    const url = URL.createObjectURL(exported.blob);
    setDownloadLink({ blob: exported.blob, url });
    return () => URL.revokeObjectURL(url);
  }, [exported]);
  useEffect(() => {
    let disposed = false;
    setData(null); setError(null);
    api.preview(scope, node.id, port, path, offset).then(value => {
      if (!disposed) setData(value);
    }).catch(reason => {
      if (!disposed) setError(reason instanceof Error ? reason.message : String(reason));
    });
    return () => { disposed = true; };
  }, [scope, node.id, port, path, offset, refresh]);
  // Workspace remounts on an output-key change. The API also checks the
  // preview key under the graph lock in case another window has run a node.
  async function download() {
    if (!data || disabled || downloading) return;
    setDownloading(true); setDownloadError(null); setExported(null);
    try {
      if (desktop) {
        setSaved(await desktop.exportFile(scope, node.id, port, data.result_key));
        return;
      }
      const blob = await api.exportObject(scope, node.id, port, data.result_key);
      setExported({blob, key: data.result_key});
    }
    catch (reason) { setDownloadError(reason instanceof Error ? reason.message : String(reason)); }
    finally { setDownloading(false); }
  }
  return <aside className="inspector result-panel" aria-label="Result inspector">
    <div className="inspector-header">
      <div><div className="eyebrow">READ-ONLY RESULT</div><h3>{port}</h3></div>
      <button className="icon-button" aria-label="Close result" onClick={close}>×</button>
    </div>
    <div className="inspector-body">
      <div className="object-nav">
        <button className="small-button" onClick={back}>‹ Node details</button>
        <button className="small-button" disabled={downloading} onClick={() => {
          setExported(null); setDownloadError(null); setData(null); setPath([]); setOffset(0); setRefresh(n => n + 1);
        }}>Refresh</button>
      </div>
      <p className="muted">{node.definition.name} · {node.id}<br />{node.source ? "Independent data source" : "Latest successful output"}</p>
      {(node.state.dirty || data?.old) && <p className="object-warning">Old successful result retained.</p>}
      {path.length > 0 && <div className="object-nav"><button className="small-button" onClick={() => {
        setPath(path.slice(0, -1)); setOffset(0);
      }}>‹ Parent</button><code>{path.map(n => `[${n}]`).join("")}</code></div>}
      {error ? <p className="error-text" role="alert">{error}</p> : !data ? <p className="muted">Reading stored data…</p> :
        <>
          <h4>Type</h4><code className="object-type">{data.type}</code>
          <ResultContent data={data}
            openMember={index=>{ setPath([...path,index]); setOffset(0); }}
            changeOffset={setOffset}/>
        </>}
      <h4>Independent output</h4>
      <p className="muted">Copy or export the entire latest successful output, not just the displayed member or preview.</p>
      <div className="object-actions">
        <button className="button" disabled={disabled || !data} onClick={() => data && copy(data.result_key)}>Copy to canvas</button>
        <button className="button" disabled={disabled || downloading || !data} onClick={() => void download()}>{downloading ? "Exporting…" : "Export .sfobj"}</button>
      </div>
      {downloadError && <p className="error-text" role="alert">{downloadError}</p>}
      {saved && <p role="status">Saved {saved}</p>}
      {downloadLink && exported?.blob === downloadLink.blob && exported.key === data?.result_key && <div className="export-ready" role="status">
        <p>Data-only snapshot ready · {exported.blob.size.toLocaleString()} bytes.</p>
        <a className="button primary download-link" href={downloadLink.url} download="scientificflow-object.sfobj">
          ↓ Download .sfobj
        </a>
        <p className="muted">The browser handles saving the file. No source node or execution information is included.</p>
      </div>}
    </div>
    <p className="inspector-footer">Preview updates when the output changes. Viewing never runs a node.</p>
  </aside>;
}
