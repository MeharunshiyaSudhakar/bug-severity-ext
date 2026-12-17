import React, { useEffect, useState } from "react";
import { api } from "./api.js";

const pct = (v) => (v === null || v === undefined ? "—" : `${(100 * v).toFixed(1)}%`);
const SRC_COLORS = { form: "#1b4f72", csv: "#2a7ab8", bugzilla: "#b5651d", github: "#4a4a4a", replay: "#8fa9bf" };
const LV = ["low", "medium", "high"];

function Bars({ labels, series, unit, gaps = [] }) {
  const W = 760, H = 220, L = 44, R = 10, T = 16, B = 30;
  const keys = Object.keys(series);
  const tot = labels.map((_, i) => keys.reduce((a, k) => a + series[k][i], 0));
  const max = Math.max(1, ...tot);
  const bw = (W - L - R) / labels.length;
  const y = (v) => T + (1 - v / max) * (H - T - B);
  const step = Math.pow(10, Math.floor(Math.log10(max))) / (max / Math.pow(10, Math.floor(Math.log10(max))) < 3 ? 2 : 1);
  const ticks = []; for (let v = 0; v <= max; v += step) ticks.push(v);
  const every = Math.max(1, Math.ceil(labels.length / 8));
  const gapAt = Object.fromEntries(gaps.map((g) => [g.index, g]));
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img" aria-label={`Reports per ${unit}`}>
        {ticks.map((t) => <g key={t}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} className="grid" /><text x={L - 6} y={y(t) + 4} className="tick" textAnchor="end">{t}</text></g>)}
        {labels.map((l, i) => {
          let acc = 0;
          const g = gapAt[i];
          if (g) return (
            <g key={l}>
              <line x1={L + i * bw + bw / 2} x2={L + i * bw + bw / 2} y1={T} y2={H - B} className="gap" />
              <text x={L + i * bw + bw / 2} y={H - B - 6} className="tick" textAnchor="middle">⋯</text>
              <title>{`no reports from ${g.from.slice(0, 7)} to ${g.to.slice(0, 7)} (${g.periods} ${unit}s, not drawn)`}</title>
            </g>);
          return (
            <g key={l}>
              {keys.map((k) => { const v = series[k][i]; const y0 = y(acc + v), h = y(acc) - y(acc + v); acc += v;
                return v ? <rect key={k} x={L + i * bw + 1} y={y0} width={Math.max(1, bw - 2)} height={Math.max(0, h - (h > 3 ? 1 : 0))} rx="2" fill={SRC_COLORS[k] || "#999"}><title>{`${l} ${k}: ${v}`}</title></rect> : null; })}
              {(i % every === 0 || gapAt[i - 1]) && <text x={L + i * bw + bw / 2} y={H - 10} className="tick" textAnchor="middle">{l.slice(0, 7)}</text>}
            </g>
          );
        })}
      </svg>
      <div className="legend">{keys.map((k) => <span key={k}><svg width="12" height="12"><rect width="12" height="12" rx="2" fill={SRC_COLORS[k] || "#999"} /></svg>{k}</span>)}</div>
    </>
  );
}

function Mix({ title, counts }) {
  const n = counts.reduce((a, b) => a + b, 0) || 1;
  return (
    <div className="mix"><div className="muted small">{title}</div>
      <div className="mixbar">{counts.map((c, i) => c ? <div key={i} className={`seg ${LV[i]}`} style={{ width: `${(100 * c) / n}%` }} title={`${LV[i]}: ${c}`} /> : null)}</div>
      <div className="small">{counts.map((c, i) => <span key={i} className="mixlab"><b>{LV[i]}</b> {c.toLocaleString()} ({Math.round((100 * c) / n)}%)</span>)}</div>
    </div>
  );
}

export default function Dashboard({ projects }) {
  const [project, setProject] = useState("");
  const [d, setD] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => { setD(null); api("/api/dashboard", { params: { project_id: project } }).then(setD).catch((x) => setErr(x.message)); }, [project]);
  return (
    <div className="stack">
      <div className="row between"><span className="muted small">{d?.totals ? `Reports filed ${d.totals.first} to ${d.totals.last}` : ""}</span>
        <select value={project} onChange={(e) => setProject(e.target.value)} style={{ width: "auto" }}><option value="">all projects</option>{projects.map((p) => <option key={p.id} value={p.id}>{p.key}</option>)}</select></div>
      {err && <div className="error">{err}</div>}
      {!d ? <div className="card"><p className="muted">Loading…</p></div> : d.empty ? <div className="card"><p className="muted">No reports yet.</p></div> : (
        <>
          <section className="card">
            <div className="grid four tiles">
              <div><p className="big">{d.totals.reports.toLocaleString()}</p><p className="muted small">reports</p></div>
              <div><p className="big">{d.totals.open.toLocaleString()}</p><p className="muted small">waiting for triage · {d.totals.open_high} predicted high · {d.totals.open_flagged} flagged</p></div>
              <div><p className="big">{pct(d.agreement)}</p><p className="muted small">model agreed with the triager ({pct(d.within_one_level)} within one level)</p></div>
              <div><p className="big">{d.time_to_triage_hours.median === null ? "—" : `${d.time_to_triage_hours.median.toFixed(1)} h`}</p><p className="muted small">median time to triage{d.time_to_triage_hours.n ? ` · ${pct(d.time_to_triage_hours.within_24h)} within a day` : ""}{d.time_to_triage_hours.excluded_replay ? ` · replayed history not counted` : ""}</p></div>
            </div>
            <h3>Reports per {d.volume.unit}, by source</h3>
            <Bars labels={d.volume.labels} series={d.volume.series} unit={d.volume.unit} gaps={d.volume.gaps} />
            {d.volume.gaps?.length > 0 && <p className="muted small">⋯ marks a stretch with no reports: {d.volume.gaps.map((g) => `${g.from.slice(0, 7)} to ${g.to.slice(0, 7)}`).join(", ")} ({d.volume.gaps.map((g) => g.periods).join(", ")} {d.volume.unit}s, not drawn).</p>}
          </section>
          <div className="grid">
            <section className="card">
              <h2>Severity mix</h2>
              <Mix title="Predicted (all reports)" counts={d.predicted_mix} />
              <Mix title="Decided by triagers" counts={d.decided_mix} />
              <h3>Predicted (rows) vs decided (columns)</h3>
              <table className="cm"><thead><tr><th></th>{LV.map((l) => <th key={l}>{l}</th>)}</tr></thead>
                <tbody>{d.confusion.rows_predicted_cols_decided.map((row, i) => {
                  const s = row.reduce((a, b) => a + b, 0) || 1;
                  return <tr key={i}><th>{LV[i]}</th>{row.map((v, j) => <td key={j} className={i === j ? "diag" : ""} style={{ background: i === j ? `rgba(46,125,79,${0.1 + 0.5 * v / s})` : `rgba(178,59,46,${0.6 * v / s})` }}>{v.toLocaleString()}</td>)}</tr>;
                })}</tbody></table>
            </section>
            <section className="card">
              <h2>Second-look flag</h2>
              {d.second_look.reports_with_filed_severity ? <>
                <p>Of {d.second_look.reports_with_filed_severity.toLocaleString()} triaged reports filed with a severity, triagers changed <b>{d.second_look.changed_by_triager.toLocaleString()}</b> ({pct(d.second_look.base_rate)}).</p>
                <p>The flag marked <b>{d.second_look.flagged.toLocaleString()}</b>. Of those, <b>{pct(d.second_look.precision)}</b> were changed (precision), and the flag caught <b>{pct(d.second_look.recall)}</b> of all changes (recall).</p>
              </> : <p className="muted">No triaged reports with a reporter severity yet.</p>}
              <h3>By triager</h3>
              <table><thead><tr><th>Triager</th><th>Decisions</th><th>Agreed with model</th></tr></thead>
                <tbody>{d.triagers.map((t) => <tr key={t.triager}><td>{t.triager}</td><td>{t.decisions.toLocaleString()}</td><td>{pct(t.agreement)}</td></tr>)}</tbody></table>
            </section>
          </div>
          <section className="card">
            <h2>Top components</h2>
            <table><thead><tr><th>Component</th><th>Triaged reports</th><th>Decided high</th><th>Model agreed</th></tr></thead>
              <tbody>{d.components.map((c) => <tr key={c.component}><td>{c.component}</td><td>{c.n.toLocaleString()}</td><td>{pct(c.share_high)}</td><td>{pct(c.agreement)}</td></tr>)}</tbody></table>
          </section>
        </>
      )}
    </div>
  );
}
