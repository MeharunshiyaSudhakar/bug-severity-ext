import React from "react";

// Small SVG line chart. labels: x labels; series: [{name, color, dash, values, marks?}]; band: {lo:[], hi:[], color};
// hlines: [{y, label, color, dash}]. Values may be null (gap).
export default function LineChart({ labels, series, band, hlines = [], yfmt = (v) => v.toFixed(2), title, height = 240, width = 760, step }) {
  const W = width, H = height, L = 46, R = 78, T = 24, B = 30;
  const all = [...series.flatMap((s) => s.values), ...(band ? [...band.lo, ...band.hi] : []), ...hlines.map((h) => h.y)].filter((v) => v !== null && v !== undefined);
  if (!all.length) return null;
  let lo = Math.min(...all), hi = Math.max(...all);
  const pad = (hi - lo) * 0.08 || 0.05; lo -= pad; hi += pad;
  const n = labels.length;
  const x = (i) => L + (n === 1 ? 0.5 : i / (n - 1)) * (W - L - R);
  const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  const st = step || (hi - lo) / 4;
  const ticks = []; for (let v = Math.ceil(lo / st) * st; v <= hi; v += st) ticks.push(v);
  const every = Math.max(1, Math.ceil(n / Math.max(3, Math.floor(width / 95))));
  const path = (vals) => vals.map((v, i) => (v === null || v === undefined ? null : `${x(i)},${y(v)}`)).filter(Boolean).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img" aria-label={title}>
      {ticks.map((t) => <g key={t}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} className="grid" /><text x={L - 6} y={y(t) + 4} className="tick" textAnchor="end">{yfmt(t)}</text></g>)}
      {labels.map((l, i) => i % every === 0 && <text key={l} x={x(i)} y={H - 12} className="tick" textAnchor="middle">{l}</text>)}
      {title && <text x={L} y={13} className="axis">{title}</text>}
      {band && <polygon fill={band.color || "#1b4f72"} opacity="0.12"
        points={[...band.hi.map((v, i) => (v == null ? null : `${x(i)},${y(v)}`)), ...band.lo.map((v, i) => (v == null ? null : `${x(i)},${y(v)}`)).reverse()].filter(Boolean).join(" ")} />}
      {hlines.map((h) => <g key={h.label}><line x1={L} x2={W - R} y1={y(h.y)} y2={y(h.y)} stroke={h.color || "#888"} strokeDasharray={h.dash || "4 4"} strokeWidth="1.5" />
        <text x={W - R + 6} y={y(h.y) + 4} className="tick">{h.label}</text></g>)}
      {series.map((s) => (
        <g key={s.name}>
          <polyline fill="none" stroke={s.color} strokeWidth="2" strokeDasharray={s.dash || "0"} points={path(s.values)} />
          {s.values.map((v, i) => v === null || v === undefined ? null : (
            <circle key={i} cx={x(i)} cy={y(v)} r={s.marks?.[i] ? 5 : 3} fill={s.marks?.[i] ? "#b23b2e" : s.color} stroke="#fff" strokeWidth="1.5">
              <title>{`${s.name} ${labels[i]}: ${yfmt(v)}`}</title></circle>))}
          {series.length > 1 && (() => { const last = s.values.map((v, i) => [v, i]).filter(([v]) => v !== null && v !== undefined).pop();
            return last ? <text x={x(last[1]) + 8} y={y(last[0]) + 4} className="tick" fill={s.color}>{s.name}</text> : null; })()}
        </g>
      ))}
    </svg>
  );
}
