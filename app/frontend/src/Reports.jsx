import React, { useEffect, useState } from "react";
import { api, LEVELS } from "./api.js";
import Prediction from "./Prediction.jsx";
import Decide from "./Decide.jsx";

export default function Reports({ projects, user }) {
  const [f, setF] = useState({ project_id: "", status: "", level: "", flagged: "", q: "" });
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ total: 0, items: [] });
  const [sel, setSel] = useState(null);
  const [err, setErr] = useState(null);
  const size = 20;
  const set = (k) => (e) => { setF({ ...f, [k]: e.target.value }); setPage(1); };
  useEffect(() => {
    api("/api/reports", { params: { ...f, page, size } }).then(setData).catch((x) => setErr(x.message));
  }, [f, page]);
  async function open(id) { try { setSel(await api(`/api/reports/${id}`)); } catch (x) { setErr(x.message); } }
  const pname = (id) => projects.find((p) => p.id === id)?.key || id;
  return (
    <div className="grid wide">
      <section className="card">
        <h2>{user.role === "reporter" ? "My reports" : "Reports"} <span className="muted small">({data.total.toLocaleString()})</span></h2>
        <div className="filters">
          <select value={f.project_id} onChange={set("project_id")}><option value="">all projects</option>{projects.map((p) => <option key={p.id} value={p.id}>{p.key}</option>)}</select>
          <select value={f.level} onChange={set("level")}><option value="">any predicted level</option>{LEVELS.map((l, i) => <option key={l} value={i}>{l}</option>)}</select>
          <select value={f.status} onChange={set("status")}><option value="">any status</option><option value="new">new</option><option value="triaged">triaged</option></select>
          <select value={f.flagged} onChange={set("flagged")}><option value="">flag: any</option><option value="true">second look</option><option value="false">not flagged</option></select>
          <input placeholder="search title, text or id" value={f.q} onChange={set("q")} />
        </div>
        {err && <div className="error">{err}</div>}
        <table className="clickable">
          <thead><tr><th>#</th><th>Project</th><th>Title</th><th>Reporter</th><th>Predicted</th><th>Decided</th><th>Source</th><th>Filed</th></tr></thead>
          <tbody>{data.items.map((r) => (
            <tr key={r.id} onClick={() => open(r.id)} className={sel?.id === r.id ? "sel" : ""}>
              <td>{r.id}{r.external_id ? <div className="muted small">{r.external_id}</div> : null}</td>
              <td>{pname(r.project_id)}</td><td>{r.title}</td><td>{r.reporter_severity || "—"}</td>
              <td>{r.prediction ? <span className={`pill small ${r.prediction.severity}`}>{r.prediction.severity}</span> : "—"}{r.prediction?.second_look ? <span className="flagdot" title="second look">●</span> : null}</td>
              <td>{r.decision ? <span className={`pill small ${r.decision.severity}`}>{r.decision.severity}</span> : "—"}</td>
              <td>{r.source}</td><td>{new Date(r.filed_at).toLocaleDateString()}</td>
            </tr>
          ))}</tbody>
        </table>
        <div className="row pager">
          <button className="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
          <span className="muted small">page {page} of {Math.max(1, Math.ceil(data.total / size))}</span>
          <button className="secondary" disabled={page * size >= data.total} onClick={() => setPage(page + 1)}>Next</button>
        </div>
      </section>
      <section className="card">
        {!sel ? <p className="muted">Select a report to see its prediction.</p> : (
          <>
            <h2>#{sel.id} {sel.title}</h2>
            <p className="muted small">{pname(sel.project_id)} · {sel.component || "no component"} · reporter severity {sel.reporter_severity || "not given"} · {sel.source}{sel.external_id ? ` ${sel.external_id}` : ""}</p>
            {sel.description && <pre className="desc">{sel.description}</pre>}
            {user.role !== "reporter" ? <Decide report={sel} onDone={(r) => { setSel(r); setData({ ...data, items: data.items.map((x) => x.id === r.id ? { ...x, status: r.status, decision: r.decision } : x) }); }} />
              : sel.decision ? <p>Triaged as <span className={`pill small ${sel.decision.severity}`}>{sel.decision.severity}</span></p> : <p className="muted small">Waiting for triage.</p>}
            <Prediction p={sel.prediction} />
          </>
        )}
      </section>
    </div>
  );
}
