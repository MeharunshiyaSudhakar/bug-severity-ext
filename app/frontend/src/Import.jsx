import React, { useEffect, useState } from "react";
import { api } from "./api.js";

export default function Import({ projects, onDone }) {
  const [pid, setPid] = useState("");
  const [file, setFile] = useState(null);
  const [bz, setBz] = useState({ product: "Firefox", component: "", since: "2024-11-01", until: "", limit: 100 });
  const [gh, setGh] = useState({ repo: "", since: "", state: "all", limit: 100, token: "" });
  const [jobs, setJobs] = useState([]);
  const [busy, setBusy] = useState(null);
  const [msg, setMsg] = useState(null);
  const load = () => api("/api/imports").then(setJobs).catch(() => {});
  useEffect(() => { load(); }, []);
  useEffect(() => { if (!pid && projects.length) setPid(String(projects[0].id)); }, [projects]);

  async function go(kind, call) {
    setBusy(kind); setMsg(null);
    try {
      const j = await call();
      setMsg(j.status === "done" ? { ok: `Imported ${j.n_imported}, skipped ${j.n_skipped} already present.` } : { err: j.error });
      load(); onDone && onDone();
    } catch (x) { setMsg({ err: x.message }); } finally { setBusy(null); }
  }
  const csv = () => { const fd = new FormData(); fd.append("project_id", pid); fd.append("file", file); return api("/api/imports/csv", { method: "POST", form: fd }); };
  const bugzilla = () => api("/api/imports/bugzilla", { method: "POST", body: { project_id: Number(pid), product: bz.product, component: bz.component || null, since: bz.since, until: bz.until || null, limit: Number(bz.limit) } });
  const github = () => api("/api/imports/github", { method: "POST", body: { project_id: Number(pid), repo: gh.repo, since: gh.since || null, state: gh.state, limit: Number(gh.limit), token: gh.token || null } });

  return (
    <div className="stack">
      <div className="card">
        <label className="inline">Import into project
          <select value={pid} onChange={(e) => setPid(e.target.value)}>{projects.map((p) => <option key={p.id} value={p.id}>{p.key} — {p.name}</option>)}</select>
        </label>
        {msg?.ok && <div className="ok">{msg.ok}</div>}
        {msg?.err && <div className="error">{msg.err}</div>}
      </div>
      <div className="grid three">
        <form className="card" onSubmit={(e) => { e.preventDefault(); go("csv", csv); }}>
          <h2>CSV file</h2>
          <p className="muted small">Columns: title (required), description, component, severity, id, created_at.</p>
          <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files[0])} required />
          <button className="primary" disabled={!pid || !file || busy}>{busy === "csv" ? "Importing…" : "Upload and import"}</button>
        </form>
        <form className="card" onSubmit={(e) => { e.preventDefault(); go("bugzilla", bugzilla); }}>
          <h2>Bugzilla</h2>
          <p className="muted small">Public defects from bugzilla.mozilla.org, filed in the date range.</p>
          <div className="row"><label>Product<input value={bz.product} onChange={(e) => setBz({ ...bz, product: e.target.value })} required /></label>
            <label>Component<input value={bz.component} onChange={(e) => setBz({ ...bz, component: e.target.value })} placeholder="any" /></label></div>
          <div className="row"><label>From<input type="date" value={bz.since} onChange={(e) => setBz({ ...bz, since: e.target.value })} required /></label>
            <label>To<input type="date" value={bz.until} onChange={(e) => setBz({ ...bz, until: e.target.value })} /></label>
            <label>Max<input type="number" min="1" max="5000" value={bz.limit} onChange={(e) => setBz({ ...bz, limit: e.target.value })} /></label></div>
          <button className="primary" disabled={!pid || busy}>{busy === "bugzilla" ? "Importing…" : "Import from Bugzilla"}</button>
        </form>
        <form className="card" onSubmit={(e) => { e.preventDefault(); go("github", github); }}>
          <h2>GitHub Issues</h2>
          <p className="muted small">Issues (not pull requests) of a repository. A token is only needed for private repositories; it is used for this request and never stored.</p>
          <label>Repository (owner/name)<input value={gh.repo} onChange={(e) => setGh({ ...gh, repo: e.target.value })} placeholder="owner/repo" required /></label>
          <div className="row"><label>Since<input type="date" value={gh.since} onChange={(e) => setGh({ ...gh, since: e.target.value })} /></label>
            <label>State<select value={gh.state} onChange={(e) => setGh({ ...gh, state: e.target.value })}><option>all</option><option>open</option><option>closed</option></select></label>
            <label>Max<input type="number" min="1" max="5000" value={gh.limit} onChange={(e) => setGh({ ...gh, limit: e.target.value })} /></label></div>
          <label>Token (optional)<input type="password" value={gh.token} onChange={(e) => setGh({ ...gh, token: e.target.value })} autoComplete="off" /></label>
          <button className="primary" disabled={!pid || busy}>{busy === "github" ? "Importing…" : "Import from GitHub"}</button>
        </form>
      </div>
      <div className="card">
        <h2>Import history</h2>
        <table>
          <thead><tr><th>#</th><th>Kind</th><th>Project</th><th>Status</th><th>Imported</th><th>Skipped</th><th>Started</th><th>Details</th></tr></thead>
          <tbody>{jobs.map((j) => (
            <tr key={j.id}><td>{j.id}</td><td>{j.kind}</td><td>{projects.find((p) => p.id === j.project_id)?.key}</td>
              <td className={j.status === "failed" ? "bad" : ""}>{j.status}</td><td>{j.n_imported}</td><td>{j.n_skipped}</td>
              <td>{new Date(j.started_at).toLocaleString()}</td><td className="small">{j.error || Object.entries(j.params).filter(([k]) => !["server"].includes(k)).map(([k, v]) => `${k}: ${v}`).join(", ")}</td></tr>
          ))}</tbody>
        </table>
      </div>
    </div>
  );
}
