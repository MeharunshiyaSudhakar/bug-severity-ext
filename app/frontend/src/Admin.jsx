import React, { useEffect, useState } from "react";
import { api } from "./api.js";

export default function Admin({ projects, reloadProjects, me }) {
  const [users, setUsers] = useState([]);
  const [nu, setNu] = useState({ email: "", name: "", password: "", role: "reporter" });
  const [np, setNp] = useState({ key: "", name: "", tracker: "manual", product: "", repo: "" });
  const [msg, setMsg] = useState(null);
  const load = () => api("/api/users").then(setUsers).catch((x) => setMsg({ err: x.message }));
  useEffect(() => { load(); }, []);
  const act = async (fn, ok) => { setMsg(null); try { await fn(); setMsg({ ok }); load(); reloadProjects(); } catch (x) { setMsg({ err: x.message }); } };

  return (
    <div className="stack">
      {msg?.ok && <div className="ok">{msg.ok}</div>}
      {msg?.err && <div className="error">{msg.err}</div>}
      <div className="grid">
        <form className="card" onSubmit={(e) => { e.preventDefault(); act(() => api("/api/users", { method: "POST", body: nu }), `User ${nu.email} created.`).then(() => setNu({ email: "", name: "", password: "", role: "reporter" })); }}>
          <h2>Add a user</h2>
          <div className="row"><label>E-mail<input type="email" value={nu.email} onChange={(e) => setNu({ ...nu, email: e.target.value })} required /></label>
            <label>Name<input value={nu.name} onChange={(e) => setNu({ ...nu, name: e.target.value })} required /></label></div>
          <div className="row"><label>First password<input type="password" value={nu.password} onChange={(e) => setNu({ ...nu, password: e.target.value })} required minLength={8} autoComplete="new-password" /></label>
            <label>Role<select value={nu.role} onChange={(e) => setNu({ ...nu, role: e.target.value })}><option>reporter</option><option>triager</option><option>admin</option></select></label></div>
          <button className="primary">Create user</button>
        </form>
        <form className="card" onSubmit={(e) => { e.preventDefault(); const cfg = np.tracker === "bugzilla" ? { product: np.product } : np.tracker === "github" ? { repo: np.repo } : {};
          act(() => api("/api/projects", { method: "POST", body: { key: np.key, name: np.name, tracker: np.tracker, source_config: cfg } }), `Project ${np.key} created.`); }}>
          <h2>Add a project</h2>
          <div className="row"><label>Key<input value={np.key} onChange={(e) => setNp({ ...np, key: e.target.value.toUpperCase() })} required pattern="[A-Za-z0-9_-]{2,40}" /></label>
            <label>Name<input value={np.name} onChange={(e) => setNp({ ...np, name: e.target.value })} required /></label></div>
          <div className="row"><label>Tracker<select value={np.tracker} onChange={(e) => setNp({ ...np, tracker: e.target.value })}><option>manual</option><option>bugzilla</option><option>github</option></select></label>
            {np.tracker === "bugzilla" && <label>Bugzilla product<input value={np.product} onChange={(e) => setNp({ ...np, product: e.target.value })} /></label>}
            {np.tracker === "github" && <label>Repository<input value={np.repo} onChange={(e) => setNp({ ...np, repo: e.target.value })} placeholder="owner/repo" /></label>}</div>
          <button className="primary">Create project</button>
        </form>
      </div>
      <div className="card">
        <h2>Users</h2>
        <table>
          <thead><tr><th>E-mail</th><th>Name</th><th>Role</th><th>Active</th><th>Since</th></tr></thead>
          <tbody>{users.map((u) => (
            <tr key={u.id}><td>{u.email}</td><td>{u.name}</td>
              <td><select value={u.role} disabled={u.id === me.id} onChange={(e) => act(() => api(`/api/users/${u.id}`, { method: "PATCH", body: { role: e.target.value } }), `Role of ${u.email} changed.`)}><option>reporter</option><option>triager</option><option>admin</option></select></td>
              <td><input type="checkbox" checked={u.is_active} disabled={u.id === me.id} onChange={(e) => act(() => api(`/api/users/${u.id}`, { method: "PATCH", body: { is_active: e.target.checked } }), `${u.email} ${e.target.checked ? "activated" : "deactivated"}.`)} /></td>
              <td>{new Date(u.created_at).toLocaleDateString()}</td></tr>
          ))}</tbody>
        </table>
      </div>
      <div className="card">
        <h2>Projects</h2>
        <table><thead><tr><th>Key</th><th>Name</th><th>Tracker</th><th>Source</th><th>Reports</th></tr></thead>
          <tbody>{projects.map((p) => <tr key={p.id}><td>{p.key}</td><td>{p.name}</td><td>{p.tracker}</td><td>{Object.values(p.source_config || {}).join(", ")}</td><td>{p.n_reports.toLocaleString()}</td></tr>)}</tbody></table>
      </div>
    </div>
  );
}
