import React, { useEffect, useState } from "react";
import { api } from "./api.js";

const f3 = (x) => (x === null || x === undefined ? "—" : Number(x).toFixed(3));
const when = (d) => (d ? new Date(d).toLocaleString() : "—");

function Check({ c }) {
  if (!c) return <span className="muted">—</span>;
  if (c.skipped) return <span className="muted small">{c.skipped}</span>;
  if (!c.challenger) return <span className="muted">—</span>;
  const d = c.diff_macro_f1;
  return (
    <div className="small">
      <div>Hold-out from {c.holdout_start} · {c.n_holdout.toLocaleString()} triaged reports</div>
      <div>new <b>{f3(c.challenger.macro_f1)}</b> vs active {c.champion ? <b>{f3(c.champion.macro_f1)}</b> : "—"} Macro-F1
        {d ? <> · diff {d.diff >= 0 ? "+" : ""}{f3(d.diff)} [{f3(d.ci95[0])}, {f3(d.ci95[1])}], p = {d.p}</> : null}</div>
      <div className={c.passed ? "good" : "bad"}>{c.passed ? "passed" : "did not pass"}</div>
    </div>
  );
}

const prevDay = (d) => { const t = new Date(d + "T00:00:00Z"); t.setUTCDate(t.getUTCDate() - 1); return t.toISOString().slice(0, 10); };

export default function Models({ me, onChange }) {
  const [rows, setRows] = useState([]);
  const [sel, setSel] = useState(null);
  const [err, setErr] = useState(null);
  const [msg, setMsg] = useState(null);
  const admin = me.role === "admin";
  const load = () => api("/api/models").then(setRows).catch((x) => setErr(x.message));
  useEffect(() => { load(); }, []);
  const training = rows.some((r) => r.status === "training");
  useEffect(() => { if (!training) return; const t = setInterval(load, 3000); return () => clearInterval(t); }, [training]);
  async function act(path, body, ok) {
    setErr(null); setMsg(null);
    try { await api(path, { method: "POST", body }); setMsg(ok); await load(); onChange?.(); } catch (x) { setErr(x.message); }
  }
  const active = rows.find((r) => r.is_active);
  return (
    <div className="stack">
      <section className="card">
        <div className="row between">
          <h2>Model versions</h2>
          {admin && <div className="row">
            <button className="primary" disabled={training} onClick={() => act("/api/models/retrain", undefined, "Retraining started. It runs in the background; this page updates when it finishes.")}>
              {training ? "Training…" : "Retrain from triaged reports"}</button>
            <button className="secondary" onClick={() => act("/api/models/rollback", undefined, "Rolled back to the previous model.")}>Roll back</button>
          </div>}
        </div>
        <p className="muted small">A retrained model learns from the base data plus every triaged report. Before anyone can activate it, it is
          checked against the active model on the newest triaged reports, which it did not see in training. Activation never happens automatically.</p>
        {err && <div className="error">{err}</div>}
        {msg && <div className="ok">{msg}</div>}
        <table className="clickable">
          <thead><tr><th>Version</th><th>Status</th><th>Trained on</th><th>Test / check</th><th>Created</th><th>Activated</th>{admin && <th></th>}</tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id} onClick={() => api(`/api/models/${r.id}`).then(setSel)} className={sel?.id === r.id ? "sel" : ""}>
              <td><b>{r.name}</b></td>
              <td><span className={`status ${r.status}`}>{r.status}</span>{r.notes ? <div className="muted small">{r.notes}</div> : null}</td>
              <td className="small">{r.dataset || "—"}{r.period ? (r.test_period_start
                ? <div className="muted">learned from {r.period[0]} to {prevDay(r.test_period_start)}<br />tested on {r.test_period_start} to {r.period[1]}</div>
                : <div className="muted">{r.period[0]} to {r.period[1]}</div>) : null}</td>
              <td>{r.holdout_check ? <Check c={r.holdout_check} /> : r.test?.macro_f1 !== undefined ? <span className="small">test Macro-F1 <b>{f3(r.test.macro_f1)}</b></span> : "—"}</td>
              <td className="small">{when(r.created_at)}</td>
              <td className="small">{when(r.activated_at)}</td>
              {admin && <td onClick={(e) => e.stopPropagation()}>
                {!r.is_active && ["candidate", "retired"].includes(r.status) && (r.holdout_check?.passed === false
                  ? <button className="secondary" onClick={() => { if (window.confirm(`${r.name} did not beat the active model on the hold-out. Activate it anyway?`)) act(`/api/models/${r.id}/activate`, { force: true }, `${r.name} is now active.`); }}>Activate anyway</button>
                  : <button className="primary" onClick={() => act(`/api/models/${r.id}/activate`, { force: false }, `${r.name} is now active.`)}>Activate</button>)}
                {!r.is_active && r.status === "candidate" && <button className="link" onClick={() => act(`/api/models/${r.id}/reject`, undefined, `${r.name} rejected.`)}>Reject</button>}
              </td>}
            </tr>
          ))}</tbody>
        </table>
        {active && <p className="muted small">Active: <b>{active.name}</b> since {when(active.activated_at)}.</p>}
      </section>
      {sel && (
        <section className="card">
          <h2>{sel.name}</h2>
          {sel.status === "failed" ? <pre className="desc">{sel.notes}{"\n"}{sel.metrics?.traceback}</pre> : (
            <div className="grid three">
              <div><h3>Model</h3><p className="small">{sel.metrics?.model || "—"}</p>
                <p className="small">C = {sel.metrics?.C ?? "—"} · validation Macro-F1 {f3(sel.metrics?.val_macro_f1)} · vocabulary {sel.metrics?.vocabulary?.toLocaleString() ?? "—"} terms</p></div>
              <div><h3>Reliability by confidence</h3>{sel.metrics?.reliability_by_confidence ? Object.entries(sel.metrics.reliability_by_confidence).map(([k, v]) =>
                <p key={k} className="small">{k}: right {Math.round(v * 100)}% of the time on validation data</p>) : "—"}</div>
              <div><h3>Second-look detector</h3>{sel.metrics?.change_detector ? <p className="small">trained on {sel.metrics.change_detector.trained_on?.toLocaleString()} reports ·
                validation average precision {f3(sel.metrics.change_detector.val_ap)} · base rate {(100 * sel.metrics.change_detector.val_base_rate).toFixed(1)}%</p> : <p className="small muted">none</p>}</div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
