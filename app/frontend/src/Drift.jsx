import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import LineChart from "./LineChart.jsx";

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
  const [view, setView] = useState("live");
  return (
    <div className="stack">
      <div className="inline"><span className="muted small">View</span>
        <button className={view === "live" ? "tab on" : "tab"} onClick={() => setView("live")}>Live monitor</button>
        <button className={view === "study" ? "tab on" : "tab"} onClick={() => setView("study")}>Research study</button></div>
      {view === "live" ? <Live /> : <Study />}
    </div>
  );
}

const pct = (v) => `${(100 * v).toFixed(1)}%`;

function Live() {
  const [d, setD] = useState(null);
  const [err, setErr] = useState(null);
  const [msg, setMsg] = useState(null);
  const load = () => api("/api/drift").then(setD).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, []);
  if (err) return <div className="card"><div className="error">{err}</div></div>;
  if (!d) return <div className="card"><p className="muted">Loading…</p></div>;
  const ps = d.periods.filter((p) => p.enough);
  if (!ps.length) return <div className="card"><h2>Live drift monitor</h2><p className="muted">Not enough triaged reports yet: each {d.period} needs at least {d.min_reports}.</p></div>;
  const labels = ps.map((p) => p.start.slice(0, 7));
  const base = d.baselines[ps[0].model] || {};
  return (
    <>
      <section className="card">
        <div className="row between">
          <h2>Live drift monitor <span className="muted small">— served predictions vs triager decisions, per {d.period}</span></h2>
          <button className="secondary" onClick={async () => { try { const r = await api("/api/drift/snapshot", { method: "POST" }); setMsg(`Saved ${r.saved} period snapshots.`); } catch (x) { setErr(x.message); } }}>Save snapshot</button>
        </div>
        {msg && <div className="ok">{msg}</div>}
        {d.suggestion && <div className={d.triaged_since_training >= d.min_reports ? "review flag" : "review"}>{d.suggestion}</div>}
        <div className="grid three tiles">
          <div><p className="big">{d.pooled.n.toLocaleString()}</p><p className="muted small">triaged reports monitored</p></div>
          <div><p className="big">{pct(d.pooled.agreement)}</p><p className="muted small">model agreed with the triager</p></div>
          <div><p className="big">{d.pooled.macro_f1.toFixed(3)}</p><p className="muted small">Macro-F1 over all periods</p></div>
        </div>
        <LineChart title="Macro-F1 of served predictions (band: 95% CI; red: flagged)" labels={labels}
          series={[{ name: "Macro-F1", color: "#1b4f72", values: ps.map((p) => p.macro_f1), marks: ps.map((p) => p.flags.includes("accuracy")) }]}
          band={{ lo: ps.map((p) => p.macro_f1_ci95?.[0] ?? null), hi: ps.map((p) => p.macro_f1_ci95?.[1] ?? null) }}
          hlines={base.macro_f1 ? [{ y: base.macro_f1, label: "baseline", color: "#5d6b7a" }, { y: base.macro_f1 - d.alert_drop, label: "alert line", color: "#b23b2e" }] : []} />
        <div className="grid wide2">
          <LineChart title="Unknown words (share of tokens)" height={230} width={400} labels={labels} yfmt={(v) => `${(100 * v).toFixed(0)}%`}
            series={[{ name: "unknown", color: "#8a6d00", values: ps.map((p) => p.oov), marks: ps.map((p) => p.flags.includes("vocabulary")) }]}
            hlines={base.oov != null ? [{ y: base.oov, label: "baseline", color: "#5d6b7a" }, { y: base.oov + d.alert_oov_rise, label: "alert line", color: "#b23b2e" }] : []} />
          <LineChart title="Share of high severity" height={230} width={400} labels={labels} yfmt={(v) => `${(100 * v).toFixed(0)}%`}
            series={[{ name: "decided", color: "#b23b2e", values: ps.map((p) => p.decided_mix[2]), marks: ps.map((p) => p.flags.includes("mix")) },
                     { name: "predicted", color: "#1b4f72", dash: "5 4", values: ps.map((p) => p.predicted_mix[2]) }]} />
        </div>
        <p className="muted small">Baseline = the serving model's first {base.periods?.length || 3} periods. Accuracy alerts need Macro-F1 more than {d.alert_drop} below baseline
          with the whole 95% CI below it; vocabulary alerts need unknown words {100 * d.alert_oov_rise} points above baseline; mix alerts need the decided severities to move more
          than {d.alert_mix_shift ?? 0.1} (total variation). Thresholds are in Admin → Settings.</p>
      </section>
      <section className="card">
        <h2>Alerts <span className="muted small">({d.alerts.length})</span></h2>
        {!d.alerts.length ? <p className="muted">No drift found.</p> : (<>
          <ul className="alertsum">{Object.entries(d.alerts.reduce((a, x) => { (a[x.kind] = a[x.kind] || []).push(x.period); return a; }, {})).map(([k, ps]) => (
            <li key={k}><span className={`status ${k === "accuracy" ? "failed" : "training"}`}>{k}</span> {ps.length} {ps.length === 1 ? "period" : "periods"}, first {ps[0].slice(0, 7)}, latest {ps[ps.length - 1].slice(0, 7)}</li>))}</ul>
          <details><summary className="small">Show every alert</summary><table><thead><tr><th>Period</th><th>Kind</th><th>Model</th><th>Detail</th></tr></thead>
            <tbody>{d.alerts.slice().reverse().map((a, i) => <tr key={i}><td>{a.period.slice(0, 7)}</td><td><span className={`status ${a.kind === "accuracy" ? "failed" : "training"}`}>{a.kind}</span></td><td>{a.model}</td><td>{a.message}</td></tr>)}</tbody></table></details></>)}
        <h3>Periods</h3>
        <table><thead><tr><th>Period</th><th>Reports</th><th>Served by</th><th>Agreement</th><th>Macro-F1 [95% CI]</th><th>Unknown words</th><th>Decided low / med / high</th></tr></thead>
          <tbody>{d.periods.slice().reverse().map((p) => (
            <tr key={p.start} className={p.enough ? "" : "muted"}><td>{p.start.slice(0, 7)}</td><td>{p.n}</td><td>{p.model}</td><td>{pct(p.agreement)}</td>
              <td className={p.flags?.includes("accuracy") ? "bad" : ""}>{p.macro_f1.toFixed(3)}{p.macro_f1_ci95 ? ` [${p.macro_f1_ci95[0].toFixed(3)}, ${p.macro_f1_ci95[1].toFixed(3)}]` : " (too few)"}</td>
              <td className={p.flags?.includes("vocabulary") ? "bad" : ""}>{p.oov == null ? "—" : pct(p.oov)}</td>
              <td className={p.flags?.includes("mix") ? "bad" : ""}>{p.decided_mix.map((v) => `${Math.round(100 * v)}%`).join(" / ")}</td></tr>))}</tbody></table>
      </section>
    </>
  );
}

function Study() {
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
