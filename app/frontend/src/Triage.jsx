import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import Prediction from "./Prediction.jsx";

const SEVERITIES = ["", "trivial", "minor", "normal", "major", "critical", "blocker", "S1", "S2", "S3", "S4"];
const EXAMPLES = [
  { title: "Browser crashes when closing a tab with a playing video", description: "", reporter_severity: "normal" },
  { title: "Typo in the preferences dialog label", description: "", reporter_severity: "major" },
];

export default function Triage({ projects }) {
  const [form, setForm] = useState({ project_id: "", title: "", description: "", component: "", reporter_severity: "" });
  const [res, setRes] = useState(null);
  const [saved, setSaved] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  useEffect(() => { if (!form.project_id && projects.length) setForm((f) => ({ ...f, project_id: String(projects[0].id) })); }, [projects]);

  async function run(save) {
    setBusy(true); setErr(null); setSaved(null);
    try {
      if (save) {
        const r = await api("/api/reports", { method: "POST", body: { ...form, project_id: Number(form.project_id) } });
        setRes(r.prediction); setSaved(r);
      } else {
        setRes(await api("/api/predict", { method: "POST", body: { title: form.title, description: form.description,
          component: form.component || null, reporter_severity: form.reporter_severity || null } }));
      }
    } catch (x) { setErr(x.message); } finally { setBusy(false); }
  }

  return (
    <div className="grid">
      <form className="card" onSubmit={(e) => { e.preventDefault(); run(true); }}>
        <h2>New report</h2>
        <label>Project
          <select value={form.project_id} onChange={set("project_id")} required>
            {projects.length === 0 && <option value="">no project yet — an admin creates one</option>}
            {projects.map((p) => <option key={p.id} value={p.id}>{p.key} — {p.name}</option>)}
          </select>
        </label>
        <label>Title<input value={form.title} onChange={set("title")} placeholder="Short summary of the problem" required minLength={3} /></label>
        <label>Description<textarea rows={6} value={form.description} onChange={set("description")} placeholder="Steps to reproduce, expected and actual result" /></label>
        <div className="row">
          <label>Component<input value={form.component} onChange={set("component")} placeholder="optional" /></label>
          <label>Your severity
            <select value={form.reporter_severity} onChange={set("reporter_severity")}>
              {SEVERITIES.map((s) => <option key={s} value={s}>{s || "not given"}</option>)}
            </select>
          </label>
        </div>
        <div className="row">
          <button className="primary" disabled={busy || form.title.length < 3 || !form.project_id}>{busy ? "Working…" : "Submit report"}</button>
          <button type="button" className="secondary" disabled={busy || form.title.length < 3} onClick={() => run(false)}>Preview only</button>
          <span className="examples">Try: {EXAMPLES.map((x, i) => (
            <button type="button" key={i} className="link" onClick={() => { setForm({ ...form, ...x }); setRes(null); setSaved(null); }}>example {i + 1}</button>
          ))}</span>
        </div>
        {saved && <div className="ok">Saved as report #{saved.id}.</div>}
        {err && <div className="error">{err}</div>}
      </form>
      <section className="card">
        <h2>Prediction</h2>
        {!res ? <p className="muted">Submit a report, or preview a prediction without saving.</p> : <Prediction p={res} />}
      </section>
    </div>
  );
}
