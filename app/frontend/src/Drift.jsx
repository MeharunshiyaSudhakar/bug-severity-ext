import React, { useEffect, useState } from "react";
import { api } from "./api.js";

const STRATS = [
  ["static", "Static (never updated)", "#8a8a8a", "6 4"],
  ["recal", "Recalibrate thresholds", "#b5651d", "2 3"],
  ["sliding", "Retrain, recent window only", "#2a7ab8", "0"],
  ["expanding", "Retrain, all history", "#1b4f72", "0"],
];

function Chart({ windows }) {
  const W = 760, H = 310, L = 48, R = 12, T = 26, B = 40;
  const n = Math.max(...windows.map((w) => +w.window)) + 1;
  const ys = windows.map((w) => +w.macro_f1);
  const lo = Math.floor(Math.min(...ys) * 50) / 50, hi = Math.ceil(Math.max(...ys) * 50) / 50;
  const x = (i) => L + (i / Math.max(n - 1, 1)) * (W - L - R);
  const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  const ticks = []; for (let v = lo; v <= hi + 1e-9; v += 0.02) ticks.push(+v.toFixed(2));
  const labels = windows.filter((w) => w.strategy === "static");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img" aria-label="Macro-F1 per quarter for each update strategy">
      {ticks.map((t) => (
        <g key={t}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} className="grid" /><text x={L - 6} y={y(t) + 4} className="tick" textAnchor="end">{t.toFixed(2)}</text></g>
      ))}
      {labels.filter((_, i) => i % 4 === 0).map((w) => (
        <text key={w.window} x={x(+w.window)} y={H - 18} className="tick" textAnchor="middle">{w.start.slice(0, 7)}</text>
      ))}
      <text x={L - 40} y={12} className="axis">Macro-F1 per quarter</text>
      {STRATS.map(([s, , c, d]) => {
        const pts = windows.filter((w) => w.strategy === s).sort((a, b) => a.window - b.window);
        return (
          <g key={s}>
            <polyline fill="none" stroke={c} strokeWidth="2" strokeDasharray={d} points={pts.map((w) => `${x(+w.window)},${y(+w.macro_f1)}`).join(" ")} />
            {pts.map((w) => <circle key={w.window} cx={x(+w.window)} cy={y(+w.macro_f1)} r="2.5" fill={c}><title>{`${s} ${w.start}: ${(+w.macro_f1).toFixed(3)}`}</title></circle>)}
          </g>
        );
      })}
    </svg>
  );
}

const TITLES = { bugsrepo: "BugsRepo, Mozilla 2022–2024", msr2013: "MSR 2013, Eclipse and Mozilla 2008–2012" };

export default function Drift() {
  const [ds, setDs] = useState("bugsrepo");
  const [d, setD] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => { setD(null); setErr(null); api("/api/research/drift", { params: { dataset: ds } }).then(setD).catch((e) => setErr(e.message)); }, [ds]);
  return (
    <div className="card">
      <div className="row between"><h2>Does the model age? Quarterly test windows — {TITLES[ds]}</h2>
        <select value={ds} onChange={(e) => setDs(e.target.value)}><option value="bugsrepo">BugsRepo</option><option value="msr2013">MSR 2013</option></select></div>
      {err && <div className="error">{err}</div>}
      {!d ? <p className="muted">Loading…</p> : <DriftBody d={d} />}
    </div>
  );
}

function DriftBody({ d }) {
  return (
    <>
      <div className="legend">{STRATS.map(([s, label, c, dash]) => (
        <span key={s}><svg width="26" height="8"><line x1="0" x2="26" y1="4" y2="4" stroke={c} strokeWidth="2" strokeDasharray={dash} /></svg>{label}</span>
      ))}</div>
      {d.windows.length > 0 ? <Chart windows={d.windows} /> : <p className="muted small">Per-quarter results for this dataset are not loaded yet; pooled results below.</p>}
      <table><thead><tr><th>Strategy</th><th>Macro-F1 (all test reports)</th><th>QWK</th><th>MAE</th></tr></thead>
        <tbody>{STRATS.map(([s, label]) => d.pooled[s] && <tr key={s}><td>{label}</td><td>{d.pooled[s].macro_f1.toFixed(3)}</td><td>{d.pooled[s].qwk.toFixed(3)}</td><td>{d.pooled[s].mae.toFixed(3)}</td></tr>)}</tbody></table>
      <table>
        <thead><tr><th>Comparison</th><th>Macro-F1 difference [95% CI]</th><th>Quarters better / worse</th><th>Wilcoxon p (Holm)</th></tr></thead>
        <tbody>
          {Object.entries(d.paired).map(([k, v]) => (
            <tr key={k}><td>{k}</td><td>{v.diff_macro_f1 >= 0 ? "+" : ""}{v.diff_macro_f1.toFixed(3)} [{v.ci95.map((c) => c.toFixed(3)).join(", ")}]</td><td>{v.windows_better} / {v.windows_worse}</td><td>{v.wilcoxon_p_holm < 0.001 ? "<0.001" : v.wilcoxon_p_holm.toFixed(3)}</td></tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
