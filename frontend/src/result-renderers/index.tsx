import { Component, type ReactNode } from "react";
import type { ResultPreview } from "../types";
import { WavePreview } from "../wave-preview";
import { registerResultRenderer, resolveResultRenderer } from "./registry";
import { JsonResult, ImageResult } from "./display";
import "./custom";
import "./photometry";

registerResultRenderer("json",JsonResult);
registerResultRenderer("image",ImageResult);

class RendererBoundary extends Component<{children:ReactNode; fallback:ReactNode},{failed:boolean}> {
  state = {failed:false};
  static getDerivedStateFromError() { return {failed:true}; }
  render() {
    return this.state.failed ? <><p className="muted" role="status">Custom renderer failed. Showing stored preview.</p>
      {this.props.fallback}</> : this.props.children;
  }
}

type Props = {
  data:ResultPreview;
  openMember:(index:number)=>void;
  changeOffset:(offset:number)=>void;
};

function DefaultPreview({data,openMember,changeOffset}:Props) {
  if (data.kind === "display")
    return <JsonResult data={data}/>;
  if (data.kind === "wave")
    return <WavePreview data={data}/>;
  if (data.kind === "array")
    return <>
      <h4>Array</h4><p className="muted">Shape: [{data.shape?.join(", ")}] · {data.dtype}</p>
      <div className="object-table"><table aria-label="Array preview"><tbody>
        {data.rows?.map((row,i)=><tr key={i}>{row.map((cell,j)=><td key={j}>{cell}</td>)}</tr>)}
      </tbody></table></div>
      {data.truncated && <p className="muted">Limited table preview; export includes the complete array.</p>}
    </>;
  if (data.kind === "members") {
    const offset = data.offset ?? 0;
    return <>
      <h4>{data.count} members</h4>
      {data.members?.map(member=><button key={member.index} className="object-member" onClick={()=>openMember(member.index)}>
        <strong>[{member.index}] <small>{member.type}</small></strong>
        <span>{member.summary} ›</span>
      </button>)}
      <div className="object-nav">
        <button className="small-button" disabled={!offset} onClick={()=>changeOffset(Math.max(0,offset-32))}>Previous</button>
        <button className="small-button" disabled={offset+32 >= (data.count ?? 0)} onClick={()=>changeOffset(offset+32)}>Next</button>
      </div>
    </>;
  }
  return <><h4>Value</h4><pre className="object-text">{data.text === "" ? '""' : data.text ?? data.summary}</pre>
    {data.length !== undefined && <p className="muted">{data.length} characters{data.truncated ? " · preview truncated" : ""}</p>}</>;
}

export function ResultContent(props:Props) {
  const {data}=props;
  const {id,component:Renderer} = resolveResultRenderer(data);
  const fallback = <DefaultPreview {...props}/>;
  if (!Renderer) return <>{id && <p className="muted">Renderer {id} unavailable.</p>}{fallback}</>;
  return <RendererBoundary key={JSON.stringify([id,data.result_key,data.offset])} fallback={fallback}>
    <Renderer data={data}/>
  </RendererBoundary>;
}
