import type { ResultPreview } from "./types";

// A bounded read-only scientific preview, not a formal plotting node.
export function WavePreview({ data }: {data: ResultPreview}) {
  const points = data.points ?? [];
  const width = 286, height = 136, left = 26, right = 8, top = 8, bottom = 22;
  const origin = points.length > 1 && points[0][0].toPrecision(5) === points.at(-1)![0].toPrecision(5)
    ? points[0][0] : 0;
  const x = points.map(p => p[0] - origin), y = points.map(p => p[1]);
  const limits = (values: number[]) => {
    const scale = Math.max(1, ...values.map(Math.abs));
    const normalized = values.map(v => v / scale);
    return {min: Math.min(...normalized), max: Math.max(...normalized), scale};
  };
  const lx = limits(x), ly = limits(y);
  const pos = (v: number, l: ReturnType<typeof limits>) =>
    l.max === l.min ? .5 : (v / l.scale - l.min) / (l.max - l.min);
  const xy = points.map((p,i) => [left + pos(x[i], lx)*(width-left-right),
    height-bottom - pos(p[1], ly)*(height-top-bottom)] as const);
  const boundaries = [0, ...(data.breaks ?? []), xy.length];
  const segments = boundaries.slice(0, -1).map((start,i) => xy.slice(start,boundaries[i+1]));
  const format = (n: number) => Number.isFinite(n) ? n.toPrecision(5).replace(/\.0+(?=e|$)/,"") : "—";
  return <div className="wave-preview">
    <h4>Wave · {data.name || "Signal"}</h4>
    {origin !== 0 && <p className="muted">Relative seconds from {origin} s</p>}
    <p className="muted">{data.samples} samples · {data.sampling_rate} Hz · {format(data.duration ?? 0)} s span
      {data.unit && <> · {data.unit}</>}</p>
    {!!data.invalid_samples && <p className="muted">{data.invalid_samples} invalid samples</p>}
    {(data.subject_id || data.channel) && <p className="muted">{[data.subject_id,data.channel].filter(Boolean).join(" · ")}</p>}
    {xy.length ? <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Read-only Wave signal versus seconds">
      {[0,.25,.5,.75,1].map(i => <line key={i} x1={left} x2={width-right} y1={top+i*(height-top-bottom)} y2={top+i*(height-top-bottom)} className="wave-grid"/>)}
      <path d={`M${left} ${top}V${height-bottom}H${width-right}`} className="wave-axis" />
      {segments.map((segment,i) => segment.length === 1
        ? <circle key={i} cx={segment[0][0]} cy={segment[0][1]} r="3" className="wave-point"/>
        : <polyline key={i} points={segment.map(p=>p.join(",")).join(" ")} className="wave-line" />)}
      <text x={left-4} y={top+4} textAnchor="end">{format(ly.max*ly.scale)}</text>
      <text x={left-4} y={height-bottom} textAnchor="end">{format(ly.min*ly.scale)}</text>
      <text x={left} y={height-7}>{format(x[0])}</text>
      <text x={width-right} y={height-7} textAnchor="end">{format(x[x.length-1])} s</text>
    </svg> : <p className="muted">Samples are not representable in browser preview.</p>}
    <p className="muted">{data.truncated ? "Peak preview · up to 256 points. Export preserves the full signal." : "Read-only signal preview; no analysis execution."}</p>
  </div>;
}
