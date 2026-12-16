import React, { useEffect, useState, useCallback } from "react";
import { api } from "./api.js";
import Prediction from "./Prediction.jsx";
import Decide from "./Decide.jsx";

// Untriaged reports, most urgent first. Keyboard: A accept, 1/2/3 set low/medium/high, J/K next/previous.
export default function Queue({ projects }) {
  const [project, setProject] = useState("");
  const [data, setData] = useState({ total: 0, items: [] });
  const [i, setI] = useState(0);
  const [cur, setCur] = useState(null);
  const [done, setDone] = useState({ n: 0, agreed: 0 });
  const [err, setErr] = useState(null);
  const load = useCallback(() => api("/api/triage/queue", { params: { project_id: project, limit: 100 } })
    .then((d) => { setData(d); setI(0); }).catch((x) => setErr(x.message)), [project]);
  useEffect(() => { load(); }, [load]);
  const item = data.items[i];
  useEffect(() => { setCur(null); if (item) api(`/api/reports/${item.id}`).then(setCur).catch((x) => setErr(x.message)); }, [item?.id]);
  const decided = (r) => {
    setDone((d) => ({ n: d.n + 1, agreed: d.agreed + (r.decision?.agreed_with_model ? 1 : 0) }));
    const items = data.items.filter((x) => x.id !== r.id);
    setData({ total: data.total - 1, items });
    setI(Math.min(i, Math.max(0, items.length - 1)));
    if (!items.length) load();
  };
  useEffect(() => {
    const h = async (e) => {
      if (!cur || ["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) return;
      const k = e.key.toLowerCase();
      let level = null;
      if (k === "a" && cur.prediction) level = cur.prediction.level;
      if (["1", "2", "3"].includes(k)) level = Number(k) - 1;
      if (k === "j") setI((x) => Math.min(x + 1, data.items.length - 1));
      if (k === "k") setI((x) => Math.max(x - 1, 0));
      if (level !== null) {
        try { decided(await api(`/api/reports/${cur.id}/decision`, { method: "POST", body: { level } })); } catch (x) { setErr(x.message); }
      }
    };
    window.addEventListener("keydown", h); return () => window.removeEventListener("keydown", h);
  });
  const pname = (id) => projects.find((p) => p.id === id)?.key || id;
  return (
    <div className="grid wide">
      <section className="card">
        <div className="row between">
          <h2>Triage queue <span className="muted small">({data.total.toLocaleString()} waiting)</span></h2>
          <select value={project} onChange={(e) => setProject(e.target.value)}><option value="">all projects</option>{projects.map((p) => <option key={p.id} value={p.id}>{p.key}</option>)}</select>
        </div>
        <p className="muted small">Ordered by predicted severity, then the second-look flag, then age. This session: {done.n} decided, {done.agreed} agreed with the model.
          Keys: <b>A</b> accept · <b>1/2/3</b> low/medium/high · <b>J/K</b> next/previous.</p>
        {err && <div className="error">{err}</div>}
        <table className="clickable">
          <thead><tr><th>#</th><th>Project</th><th>Title</th><th>Reporter</th><th>Predicted</th><th>Filed</th></tr></thead>
          <tbody>{data.items.map((r, j) => (
            <tr key={r.id} onClick={() => setI(j)} className={j === i ? "sel" : ""}>
              <td>{r.id}</td><td>{pname(r.project_id)}</td><td>{r.title}</td><td>{r.reporter_severity || "—"}</td>
              <td>{r.prediction ? <span className={`pill small ${r.prediction.severity}`}>{r.prediction.severity}</span> : "—"}{r.prediction?.second_look ? <span className="flagdot" title="second look">●</span> : null}</td>
              <td>{new Date(r.filed_at).toLocaleDateString()}</td>
            </tr>
          ))}</tbody>
        </table>
        {!data.items.length && <p className="ok">The queue is empty.</p>}
      </section>
      <section className="card">
        {!cur ? <p className="muted">{data.items.length ? "Loading…" : "Nothing to triage."}</p> : (
          <>
            <h2>#{cur.id} {cur.title}</h2>
            <p className="muted small">{pname(cur.project_id)} · {cur.component || "no component"} · reporter severity {cur.reporter_severity || "not given"} · {cur.source}{cur.external_id ? ` ${cur.external_id}` : ""}</p>
            {cur.description && <pre className="desc">{cur.description}</pre>}
            <Decide report={cur} onDone={decided} />
            <Prediction p={cur.prediction} />
          </>
        )}
      </section>
    </div>
  );
}
