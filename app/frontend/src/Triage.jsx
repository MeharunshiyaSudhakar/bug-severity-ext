import React, { useState } from "react";

const EXAMPLES = [
  { title: "Browser crashes when closing a tab with a playing video", description: "", reporter_severity: "normal" },
  { title: "Typo in the preferences dialog label", description: "", reporter_severity: "major" },
  { title: "Debugger hangs on breakpoint in generic method", description: "", reporter_severity: "normal" },
];
const SEVERITIES = ["", "trivial", "minor", "normal", "major", "critical", "blocker", "S1", "S2", "S3", "S4"];

export default function Triage({ info }) {
  const [form, setForm] = useState({ title: "", description: "", component: "", reporter_severity: "" });
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function submit(e) {
    e && e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const body = { ...form, component: form.component || null, reporter_severity: form.reporter_severity || null };
      const r = await fetch("/api/predict", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (!r.ok) throw new Error((await r.json()).detail || r.statusText);
      setRes(await r.json());
    } catch (x) {
      setErr(String(x.message || x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid">
      <form className="card" onSubmit={submit}>
        <h2>New report</h2>
        <label>Title<input value={form.title} onChange={set("title")} placeholder="Short summary of the problem" required minLength={3} /></label>
        <label>Description<textarea rows={6} value={form.description} onChange={set("description")} placeholder="Steps to reproduce, expected and actual result" /></label>
        <div className="row">
          <label>Component<input value={form.component} onChange={set("component")} placeholder="optional" /></label>
          <label>Reporter's severity
            <select value={form.reporter_severity} onChange={set("reporter_severity")}>
              {SEVERITIES.map((s) => <option key={s} value={s}>{s || "not given"}</option>)}
            </select>
          </label>
        </div>
        <div className="row">
          <button className="primary" disabled={busy || form.title.length < 3}>{busy ? "Predicting…" : "Predict severity"}</button>
          <span className="examples">Try:{" "}
            {EXAMPLES.map((x, i) => (
              <button type="button" key={i} className="link" onClick={() => { setForm({ ...form, ...x }); setRes(null); }}>example {i + 1}</button>
            ))}
          </span>
        </div>
        {err && <div className="error">{err}</div>}
      </form>

      <section className="card">
        <h2>Prediction</h2>
        {!res && <p className="muted">Enter a report and press Predict.</p>}
        {res && (
          <>
            <div className="verdict">
              <span className={`pill ${res.severity}`}>{res.severity}</span>
              <span>confidence <b>{res.confidence}</b> — on validation data, predictions this confident were right{" "}
                <b>{Math.round(res.validation_accuracy_at_this_confidence * 100)}%</b> of the time</span>
            </div>
            {res.review && (
              <div className={res.review.flag ? "review flag" : "review"}>
                Reporter said <b>{res.review.reporter_level}</b>; the model {res.review.model_agrees ? "agrees" : "disagrees"}.
                {"flag" in res.review && (res.review.flag
                  ? " Triagers often change reports like this one — worth a second look."
                  : " Triagers rarely change reports like this one.")}
              </div>
            )}
            <div className="terms">
              <div><h3>Pushed toward higher</h3>{res.toward_higher.length ? res.toward_higher.map((t) => <code key={t.term}>{t.term}</code>) : <span className="muted">none</span>}</div>
              <div><h3>Pushed toward lower</h3>{res.toward_lower.length ? res.toward_lower.map((t) => <code key={t.term}>{t.term}</code>) : <span className="muted">none</span>}</div>
            </div>
            <p className="muted small">Words weighed at the {res.boundary} decision, the one that set this prediction.</p>
            <h3>Similar past reports</h3>
            <table>
              <thead><tr><th>Report</th><th>Text</th><th>Final severity</th><th>Similarity</th></tr></thead>
              <tbody>
                {res.similar.map((s) => (
                  <tr key={s.report_id}><td>{s.report_id}</td><td>{s.text}</td><td><span className={`pill small ${s.severity}`}>{s.severity}</span></td><td>{s.similarity.toFixed(2)}</td></tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </section>
    </div>
  );
}
