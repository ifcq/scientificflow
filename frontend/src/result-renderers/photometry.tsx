import { registerResultRenderer, type RendererProps } from "./registry";

type Point = [number, number | null, number | null, number];
type Heatmap = {
  shape: [number, number]; time: number[]; rows: number[]; event_times: number[]; center_times: number[];
  matrix: (number | null)[][]; limits: [number, number] | null;
  sampled: boolean; unit: string; subject_id: string; event_name: string; baseline_corrected: boolean;
};
type MeanSEM = {
  points: Point[]; trial_count: number | null; level?: "individual" | "group"; subject_count?: number;
  n_min: number; n_max: number; samples: number;
  sampled: boolean; unit: string; subject_id: string; event_name: string; baseline_corrected: boolean;
};

const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const nonnegativeInteger = (v: unknown): v is number => Number.isSafeInteger(v) && (v as number) >= 0;
const finiteOrNull = (v: unknown) => v === null || finite(v);
const format = (v: number) => Number.isFinite(v) ? Number(v.toPrecision(4)).toString() : "—";
const ordered = (values: number[]) => values.every((v,i) => finite(v) && (!i || v > values[i-1]));

function heatmapData(value: unknown): Heatmap | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const d = value as Heatmap;
  if (!Array.isArray(d.shape) || d.shape.length !== 2 || !d.shape.every(nonnegativeInteger)
      || !Array.isArray(d.time) || !d.time.length || d.time.length > 128 || !ordered(d.time)
      || !Array.isArray(d.rows) || d.rows.length > 64 || !d.rows.every(v=>nonnegativeInteger(v) && v >= 1 && v <= d.shape[0])
      || !ordered(d.rows) || !Array.isArray(d.event_times) || d.event_times.length !== d.rows.length
      || !d.event_times.every(finite) || !Array.isArray(d.center_times) || d.center_times.length !== d.rows.length
      || !d.center_times.every(finite) || !Array.isArray(d.matrix) || d.matrix.length !== d.rows.length
      || !d.matrix.every(row => Array.isArray(row) && row.length === d.time.length && row.every(finiteOrNull))
      || (d.limits !== null && (!Array.isArray(d.limits) || d.limits.length !== 2
        || !d.limits.every(finite) || d.limits[0] > d.limits[1]))
      || !metadata(d)) return null;
  return d;
}
function metadata(d: Heatmap | MeanSEM) {
  return typeof d.unit === "string" && typeof d.subject_id === "string" && typeof d.event_name === "string"
    && typeof d.sampled === "boolean" && typeof d.baseline_corrected === "boolean";
}
function meanData(value: unknown): MeanSEM | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const d = value as MeanSEM;
  const count = d.level === "group" ? d.subject_count : d.trial_count;
  if (!Array.isArray(d.points) || !d.points.length || d.points.length > 256
      || (d.level !== undefined && d.level !== "group" && d.level !== "individual")
      || !nonnegativeInteger(count) || !nonnegativeInteger(d.n_min)
      || !nonnegativeInteger(d.n_max) || d.n_min > d.n_max || d.n_max > count
      || !d.points.every(p => Array.isArray(p) && p.length === 4 && finite(p[0])
        && finiteOrNull(p[1]) && finiteOrNull(p[2]) && nonnegativeInteger(p[3])
        && p[3] <= count && (p[3] ? finite(p[1]) : p[1] === null)
        && (p[3] > 1 ? finite(p[2]) && p[2] >= 0 : p[2] === null))
      || !ordered(d.points.map(p=>p[0])) || !metadata(d)) return null;
  return d;
}

const W=320, H=200, L=42, R=9, T=13, B=37;
const plotW=W-L-R, plotH=H-T-B;
const position=(value:number,min:number,max:number) => min===max ? .5 : (value-min)/(max-min);
function timePosition(value:number, times:number[]) {
  const scale=Math.max(1,Math.abs(times[0]),Math.abs(times.at(-1)!));
  return L+position(value/scale,times[0]/scale,times.at(-1)!/scale)*plotW;
}
function eventLine(times:number[], height=plotH) {
  if (times[0]>0 || times.at(-1)!<0) return null;
  const x=timePosition(0,times);
  return <line x1={x} x2={x} y1={T} y2={T+height} className="peth-event-line"/>;
}
function timeLabels(times:number[], y:number) {
  return <><text x={L} y={y} textAnchor="start">{format(times[0])}</text>
    {times[0]<0 && times.at(-1)!>0 && <text x={timePosition(0,times)} y={y} textAnchor="middle">0</text>}
    {times.length>1 && <text x={W-R} y={y} textAnchor="end">{format(times.at(-1)!)} s</text>}</>;
}

const blue=[37,91,172], white=[246,247,244], red=[191,53,42];
function gradient(low:number,high:number,value:number) {
  const scale=Math.max(1,Math.abs(low),Math.abs(high));
  const fraction=Math.max(0,Math.min(1,position(value/scale,low/scale,high/scale)));
  const a=fraction<.5?blue:white, b=fraction<.5?white:red;
  const t=fraction<.5?fraction*2:(fraction-.5)*2;
  return `rgb(${a.map((v,i)=>Math.round(v+(b[i]-v)*t)).join(",")})`;
}
function caption(d: Heatmap | MeanSEM) {
  return [d.subject_id,d.event_name,d.unit,d.baseline_corrected?"baseline-subtracted":""].filter(Boolean).join(" · ");
}

export function HeatmapResult({data}:RendererProps) {
  const d=heatmapData(data.data);
  if (!d) return <p className="error-text" role="alert">Invalid heatmap data.</p>;
  if (!d.rows.length || !d.limits) return <div className="peth-preview"><h4>Peri-event heatmap</h4>
    <p className="muted">No accepted trials to display.</p></div>;
  let [lo,hi]=d.limits;
  if(lo<0 && hi>0) { const m=Math.max(-lo,hi); lo=-m; hi=m; }
  const centers=d.time.map(t=>timePosition(t,d.time));
  const edges=[L,...centers.slice(1).map((v,i)=>(centers[i]+v)/2),W-R];
  const rowHeight=plotH/d.rows.length;
  return <div className="peth-preview">
    <h4>Peri-event heatmap</h4><p className="muted">{d.shape[0]} trials × {d.shape[1]} samples · {caption(d)}</p>
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Peri-event heatmap with event time at zero">
      {d.matrix.flatMap((row,i)=>row.map((v,j)=><rect key={`${i}-${j}`}
        x={edges[j]} y={T+i*rowHeight} width={edges[j+1]-edges[j]+.05} height={rowHeight+.05}
        fill={v===null?"#9298a2":gradient(lo,hi,v)} data-trial={d.rows[i]} data-value={v===null?"missing":v}>
        <title>{`Trial ${d.rows[i]} · event ${format(d.event_times[i])} s · center offset ${format((d.center_times[i]-d.event_times[i])*1000)} ms · ${format(d.time[j])} s · ${v===null?"missing":format(v)} ${d.unit}`}</title>
      </rect>))}
      {eventLine(d.time)}
      <text x={L-4} y={T+7} textAnchor="end">{d.rows[0]}</text>
      {d.rows.length>1 && <text x={L-4} y={T+plotH-2} textAnchor="end">{d.rows.at(-1)}</text>}
      <text transform={`translate(10 ${T+plotH/2}) rotate(-90)`} textAnchor="middle">Trial</text>
      {timeLabels(d.time,T+plotH+11)}
      {Array.from({length:32},(_,i)=><rect key={i} x={L+i*plotW/32} y={T+plotH+15}
        width={plotW/32+.05} height={8} fill={gradient(lo,hi,lo*(1-i/31)+hi*(i/31))}/>)}
      <text x={L} y={H-3}>{format(lo)}</text>
      <text x={W-R} y={H-3} textAnchor="end">{format(hi)}</text>
    </svg>
    <p className="muted">Gray indicates missing samples.{d.sampled?" Showing evenly sampled rows and timepoints.":""}
      {data.type==="peri_event_trials"?" Export preserves the full trial matrix.":" The source trials retain the complete matrix."}</p>
  </div>;
}

function segments<T>(values:T[],predicate:(value:T)=>boolean) {
  const result:T[][]=[];
  let group:T[]=[];
  for (const value of values) {
    if (predicate(value)) group.push(value);
    else if(group.length) { result.push(group); group=[]; }
  }
  if(group.length) result.push(group);
  return result;
}

export function MeanSEMResult({data}:RendererProps) {
  const d=meanData(data.data);
  if (!d) return <p className="error-text" role="alert">Invalid mean/SEM data.</p>;
  const valid=d.points.filter(p=>p[1]!==null);
  const t=d.points.map(p=>p[0]);
  const hasSEM=valid.some(p=>p[2]!==null);
  const group=d.level==="group";
  const title=group?"Group PETH":"Individual PETH";
  const observations=group?"animals":"trials";
  if (!valid.length) return <div className="peth-preview"><h4>{title} · Mean ± SEM</h4>
    <p className="muted">No valid {observations} or samples.</p></div>;
  const scale=Math.max(1,...valid.flatMap(p=>[Math.abs(p[1]!),Math.abs(p[2]??0)]));
  const lo=Math.min(...valid.map(p=>p[1]!/scale-(p[2]??0)/scale));
  const hi=Math.max(...valid.map(p=>p[1]!/scale+(p[2]??0)/scale));
  const y=(normalized:number)=>T+plotH-position(normalized,lo,hi)*plotH;
  const xy=(p:Point,side=0)=>[timePosition(p[0],t),y(p[1]!/scale+side*(p[2]??0)/scale)];
  return <div className="peth-preview">
    <h4>{title} · Mean ± SEM</h4>
    <p className="muted">{group?d.subject_count:d.trial_count} {observations} · effective n {d.n_min===d.n_max?d.n_min:`${d.n_min}–${d.n_max}`} · {caption(d)}</p>
    <svg viewBox={`0 0 ${W} ${H-12}`} role="img" aria-label={`${title} mean with sample SEM`}>
      {[0,.25,.5,.75,1].map(i=><line key={i} x1={L} x2={W-R} y1={T+i*plotH} y2={T+i*plotH} className="wave-grid"/>)}
      <path d={`M${L} ${T}V${T+plotH}H${W-R}`} className="wave-axis"/>
      {eventLine(t)}
      {segments(d.points,p=>p[1]!==null&&p[2]!==null).map((group,i)=>group.length===1
        ? <line key={i} x1={xy(group[0])[0]} x2={xy(group[0])[0]} y1={xy(group[0],1)[1]} y2={xy(group[0],-1)[1]} className="peth-mean"/>
        : <polygon key={i} className="peth-sem" points={[...group.map(p=>xy(p,1)),...group.slice().reverse().map(p=>xy(p,-1))].map(p=>p.join(",")).join(" ")}/>)}
      {segments(d.points,p=>p[1]!==null).map((group,i)=>group.length===1
        ? <circle key={i} cx={xy(group[0])[0]} cy={xy(group[0])[1]} r="2.4" className="wave-point"/>
        : <polyline key={i} className="peth-mean" points={group.map(p=>xy(p).join(",")).join(" ")}/>)}
      <text x={L-4} y={T+4} textAnchor="end">{format(hi*scale)}</text>
      <text x={L-4} y={T+plotH} textAnchor="end">{format(lo*scale)}</text>
      {timeLabels(t,T+plotH+15)}
    </svg>
    <p className="muted">{group?"Animals weighted equally. ":""}{hasSEM?"Shaded band: sample SEM where n ≥ 2.":`SEM unavailable (fewer than two valid ${observations}).`}
      {d.sampled?" Sampled preview; export preserves the complete curve.":""}</p>
  </div>;
}

registerResultRenderer("photometry.heatmap",HeatmapResult);
registerResultRenderer("photometry.mean_sem",MeanSEMResult);

type Metrics = {
  count:number; start_s:number; end_s:number; peak_mode:string; units:string[];
  rows:[string, number|null, number|null, number|null][];
  statistics:{mean:number|null; sem:number|null; n:number}[];
};

function MetricPlot({data, index, label}:{data:Metrics; index:1|2; label:string}) {
  const stat=data.statistics[index-1];
  const valid=data.rows.flatMap((row,i)=>finite(row[index])?[{name:row[0]||`Animal ${i+1}`,value:row[index]}]:[]);
  if (stat.mean===null) return null;
  const scale=Math.max(1,Math.abs(stat.mean),Math.abs(stat.sem??0),...valid.map(v=>Math.abs(v.value)));
  const center=stat.mean/scale, sem=(stat.sem??0)/scale;
  const low=Math.min(0,center-sem,...valid.map(v=>v.value/scale));
  const high=Math.max(0,center+sem,...valid.map(v=>v.value/scale));
  const x=(n:number)=>L+position(n,low,high)*plotW;
  return <svg viewBox={`0 0 ${W} 82`} role="img" aria-label={`${label} individual animals and mean with sample SEM`}>
    <text x={L} y="10">{label} ({data.units[index-1]})</text>
    <line x1={x(0)} x2={x(0)} y1="15" y2="59" className="peth-event-line"/>
    {valid.map((v,i)=><circle key={i} cx={x(v.value/scale)} cy={22+(i%5)*4} r="2.5" className="wave-point">
      <title>{v.name}: {format(v.value)}</title></circle>)}
    {stat.sem!==null&&<line x1={x(center-sem)} x2={x(center+sem)} y1="49" y2="49" className="peth-mean"/>}
    <circle cx={x(center)} cy="49" r="4" className="wave-point"><title>Mean {format(stat.mean)}</title></circle>
    <line x1={L} x2={W-R} y1="59" y2="59" className="wave-axis"/>
    <text x={L} y="72">{format(low*scale)}</text><text x={W-R} y="72" textAnchor="end">{format(high*scale)}</text>
  </svg>;
}

export function WindowMetricsResult({data}:RendererProps) {
  const d=data.data as Metrics;
  if (!d || !nonnegativeInteger(d.count) || !finite(d.start_s) || !finite(d.end_s)
      || typeof d.peak_mode!=="string" || !Array.isArray(d.units) || d.units.length!==3
      || !d.units.every(v=>typeof v==="string") || !Array.isArray(d.rows) || d.rows.length>64
      || d.rows.length>d.count || !d.rows.every(row=>Array.isArray(row)&&row.length===4&&typeof row[0]==="string"&&row.slice(1).every(finiteOrNull))
      || !Array.isArray(d.statistics) || d.statistics.length!==3
      || !d.statistics.every(s=>s&&finiteOrNull(s.mean)&&finiteOrNull(s.sem)&&nonnegativeInteger(s.n)
        && s.n<=d.count&&(s.n?finite(s.mean):s.mean===null)
        && (s.n>1?finite(s.sem)&&s.sem>=0:s.sem===null))) {
    return <p className="error-text" role="alert">Invalid animal metrics.</p>;
  }
  const labels=["AUC","Peak","Peak time"];
  const cell=(v:number|null)=>v===null?"—":format(v);
  return <div className="peth-preview">
    <h4>Animal window metrics</h4>
    <p className="muted">{format(d.start_s)} to {format(d.end_s)} s · {d.peak_mode} peak · {d.count} animals</p>
    <MetricPlot data={d} index={1} label="AUC"/>
    <MetricPlot data={d} index={2} label="Peak"/>
    <p className="muted">Dots show animals above the across-animal mean and SEM.</p>
    <div className="object-table"><table><thead><tr><th>Animal</th>{labels.map((label,i)=><th key={label}>{label} ({d.units[i]})</th>)}</tr></thead>
      <tbody>{d.rows.map((row,i)=><tr key={i}><td>{row[0]||`Animal ${i+1}`}</td>{row.slice(1).map((v,j)=><td key={j}>{cell(v as number|null)}</td>)}</tr>)}</tbody>
    </table></div>
    <div className="object-table"><table><thead><tr><th>Across animals</th><th>Mean</th><th>SEM</th><th>n</th></tr></thead>
      <tbody>{d.statistics.map((s,i)=><tr key={i}><td>{labels[i]}</td><td>{cell(s.mean)}</td><td>{cell(s.sem)}</td><td>{s.n}</td></tr>)}</tbody>
    </table></div>
    <p className="muted">— indicates an unavailable metric or SEM.{d.rows.length<d.count?" Preview limited to 64 animals.":""}</p>
  </div>;
}
registerResultRenderer("photometry.window_metrics",WindowMetricsResult);

type ResponseTable = {title:string; columns:string[]; count:number; rows:(number|null)[][];
  row_label?:"trials"|"curves"; subtitle?:string; start_s?:number; end_s?:number};
function ResponseTableResult({data}:RendererProps) {
  const table = data.data as ResponseTable | null;
  if (!table || typeof table.title !== "string" || !nonnegativeInteger(table.count)
      || !Array.isArray(table.columns) || !table.columns.length || table.columns.length > 20
      || !table.columns.every(c=>typeof c==="string")
      || !Array.isArray(table.rows) || table.rows.length>64 || table.rows.length>table.count
      || !table.rows.every(row=>Array.isArray(row)&&row.length===table.columns.length&&row.every(finiteOrNull))
      || (table.row_label!==undefined && !["trials","curves"].includes(table.row_label))
      || (table.subtitle!==undefined && typeof table.subtitle!=="string")
      || ((table.start_s!==undefined || table.end_s!==undefined)
          && (!finite(table.start_s) || !finite(table.end_s) || table.start_s>=table.end_s)))
    return <p className="error-text" role="alert">Invalid response table.</p>;
  const rowLabel = table.row_label ?? "events";
  return <div className="peth-preview">
    <h4>{table.title}</h4>
    {table.subtitle && <p className="muted">{table.subtitle}</p>}
    {finite(table.start_s) && finite(table.end_s) && <p className="muted">{format(table.start_s)} to {format(table.end_s)} s</p>}
    <p className="muted">{table.count} {rowLabel}</p>
    <div className="object-table"><table aria-label={table.title}>
      <thead><tr>{table.columns.map((column,i)=><th key={i}>{column}</th>)}</tr></thead>
      <tbody>{table.rows.map((row,i)=><tr key={i}>{row.map((value,j)=>
        <td key={j}>{value===null?"—":format(value)}</td>)}</tr>)}</tbody>
    </table></div>
    <p className="muted">— indicates an unavailable value.{table.rows.length<table.count?` Preview limited to 64 ${rowLabel}.`:""}</p>
  </div>;
}
registerResultRenderer("photometry.transients",ResponseTableResult);
registerResultRenderer("photometry.trial_metrics",ResponseTableResult);
