import React, { useEffect, useState } from "react";
import { api } from "./api.js";

const SECTIONS = [["users", "Users"], ["projects", "Projects and data sources"], ["settings", "Settings"], ["audit", "Audit log"]];

export default function Admin({ projects, reloadProjects, me }) {
  const [sec, setSec] = useState("users");
  const [msg, setMsg] = useState(null);
  const act = async (fn, ok) => { setMsg(null); try { const r = await fn(); setMsg({ ok }); return r; } catch (x) { setMsg({ err: x.message }); throw x; } };
  return (
    <div className="stack">
      <div className="inline">{SECTIONS.map(([k, l]) => <button key={k} className={sec === k ? "tab on" : "tab"} onClick={() => { setSec(k); setMsg(null); }}>{l}</button>)}</div>
      {msg?.ok && <div className="ok">{msg.ok}</div>}
      {msg?.err && <div className="error">{msg.err}</div>}
      {sec === "users" && <Users me={me} act={act} />}
      {sec === "projects" && <Projects projects={projects} reload={reloadProjects} act={act} />}
      {sec === "settings" && <Settings act={act} />}
      {sec === "audit" && <Audit />}
    </div>
  );
}

function Users({ me, act }) {
  const [users, setUsers] = useState([]);
  const [nu, setNu] = useState({ email: "", name: "", password: "", role: "reporter" });
  const [reset, setReset] = useState(null);
  const load = () => api("/api/users").then(setUsers).catch(() => {});
  useEffect(() => { load(); }, []);
  const run = (fn, ok) => act(fn, ok).then(load).catch(() => {});
  return (
    <div className="grid wide">
      <div className="card">
        <h2>Users</h2>
        <table>
          <thead><tr><th>E-mail</th><th>Name</th><th>Role</th><th>Active</th><th>Since</th><th></th></tr></thead>
          <tbody>{users.map((u) => (
            <tr key={u.id}><td>{u.email}</td><td>{u.name}</td>
              <td><select value={u.role} disabled={u.id === me.id} onChange={(e) => run(() => api(`/api/users/${u.id}`, { method: "PATCH", body: { role: e.target.value } }), `Role of ${u.email} changed.`)}><option>reporter</option><option>triager</option><option>admin</option></select></td>
              <td><input type="checkbox" checked={u.is_active} disabled={u.id === me.id} onChange={(e) => run(() => api(`/api/users/${u.id}`, { method: "PATCH", body: { is_active: e.target.checked } }), `${u.email} ${e.target.checked ? "activated" : "deactivated"}.`)} /></td>
              <td>{new Date(u.created_at).toLocaleDateString()}</td>
              <td><button className="link" onClick={() => setReset({ id: u.id, email: u.email, password: "" })}>Set password</button></td></tr>
          ))}</tbody>
        </table>
        {reset && <form className="decide" onSubmit={(e) => { e.preventDefault(); run(() => api(`/api/users/${reset.id}`, { method: "PATCH", body: { password: reset.password } }), `Password of ${reset.email} changed.`); setReset(null); }}>
          <h3>New password for {reset.email}</h3>
          <div className="row"><input type="password" value={reset.password} minLength={8} required autoComplete="new-password" onChange={(e) => setReset({ ...reset, password: e.target.value })} style={{ flex: 1 }} />
            <button className="primary">Save</button><button type="button" className="secondary" onClick={() => setReset(null)}>Cancel</button></div>
          <p className="muted small">8 or more characters, with letters and digits. Tell the user to change it after signing in.</p>
        </form>}
      </div>
      <form className="card" onSubmit={(e) => { e.preventDefault(); run(() => api("/api/users", { method: "POST", body: nu }), `User ${nu.email} created.`).then(() => setNu({ email: "", name: "", password: "", role: "reporter" })); }}>
        <h2>Add a user</h2>
        <label>E-mail<input type="email" value={nu.email} onChange={(e) => setNu({ ...nu, email: e.target.value })} required /></label>
        <label>Name<input value={nu.name} onChange={(e) => setNu({ ...nu, name: e.target.value })} required /></label>
        <label>First password<input type="password" value={nu.password} onChange={(e) => setNu({ ...nu, password: e.target.value })} required minLength={8} autoComplete="new-password" /></label>
        <label>Role<select value={nu.role} onChange={(e) => setNu({ ...nu, role: e.target.value })}><option>reporter</option><option>triager</option><option>admin</option></select></label>
        <button className="primary">Create user</button>
      </form>
    </div>
  );
}

const blank = { key: "", name: "", tracker: "manual", product: "", repo: "", server: "" };
const cfgOf = (p) => (p.tracker === "bugzilla" ? { product: p.product, ...(p.server ? { server: p.server } : {}) } : p.tracker === "github" ? { repo: p.repo } : {});

function ProjectFields({ p, set, editKey }) {
  return (
    <>
      {editKey && <label>Key<input value={p.key} onChange={(e) => set({ ...p, key: e.target.value.toUpperCase() })} required pattern="[A-Za-z0-9_-]{2,40}" /></label>}
      <label>Name<input value={p.name} onChange={(e) => set({ ...p, name: e.target.value })} required /></label>
      <label>Tracker<select value={p.tracker} onChange={(e) => set({ ...p, tracker: e.target.value })}><option>manual</option><option>bugzilla</option><option>github</option></select></label>
      {p.tracker === "bugzilla" && <>
        <label>Bugzilla product<input value={p.product} onChange={(e) => set({ ...p, product: e.target.value })} placeholder="Firefox" /></label>
        <label>Bugzilla server (optional)<input value={p.server} onChange={(e) => set({ ...p, server: e.target.value })} placeholder="https://bugzilla.mozilla.org" pattern="https://.*" /></label></>}
      {p.tracker === "github" && <label>Repository<input value={p.repo} onChange={(e) => set({ ...p, repo: e.target.value })} placeholder="owner/repo" /></label>}
    </>
  );
}

function Projects({ projects, reload, act }) {
  const [np, setNp] = useState(blank);
  const [ed, setEd] = useState(null);
  const run = (fn, ok) => act(fn, ok).then(reload).catch(() => {});
  return (
    <div className="grid wide">
      <div className="card">
        <h2>Projects and data sources</h2>
        <table className="clickable"><thead><tr><th>Key</th><th>Name</th><th>Tracker</th><th>Source</th><th>Reports</th></tr></thead>
          <tbody>{projects.map((p) => <tr key={p.id} className={ed?.id === p.id ? "sel" : ""} onClick={() => setEd({ id: p.id, key: p.key, name: p.name, tracker: p.tracker, product: p.source_config?.product || "", repo: p.source_config?.repo || "", server: p.source_config?.server || "" })}>
            <td>{p.key}</td><td>{p.name}</td><td>{p.tracker}</td><td className="small">{Object.entries(p.source_config || {}).map(([k, v]) => `${k}: ${v}`).join(" · ") || "—"}</td><td>{p.n_reports.toLocaleString()}</td></tr>)}</tbody></table>
        <p className="muted small">Click a project to edit it. The Import page uses its Bugzilla product or GitHub repository.</p>
        {ed && <form className="decide" onSubmit={(e) => { e.preventDefault(); run(() => api(`/api/projects/${ed.id}`, { method: "PATCH", body: { name: ed.name, tracker: ed.tracker, source_config: cfgOf(ed) } }), `Project ${ed.key} saved.`); }}>
          <h3>Edit {ed.key}</h3><ProjectFields p={ed} set={setEd} />
          <div className="row"><button className="primary">Save</button><button type="button" className="secondary" onClick={() => setEd(null)}>Close</button></div>
        </form>}
      </div>
      <form className="card" onSubmit={(e) => { e.preventDefault(); run(() => api("/api/projects", { method: "POST", body: { key: np.key, name: np.name, tracker: np.tracker, source_config: cfgOf(np) } }), `Project ${np.key} created.`).then(() => setNp(blank)); }}>
        <h2>Add a project</h2><ProjectFields p={np} set={setNp} editKey />
        <button className="primary">Create project</button>
      </form>
    </div>
  );
}

function Settings({ act }) {
  const [rows, setRows] = useState([]);
  const [edit, setEdit] = useState({});
  const load = () => api("/api/settings").then((r) => { setRows(r); setEdit(Object.fromEntries(r.map((x) => [x.key, String(x.value)]))); }).catch(() => {});
  useEffect(() => { load(); }, []);
  const save = (s) => act(() => api(`/api/settings/${s.key}`, { method: "PUT", body: { value: s.type === "bool" ? edit[s.key] === "true" : s.type === "str" ? edit[s.key] : Number(edit[s.key]) } }), `${s.key} saved.`).then(load).catch(() => {});
  return (
    <div className="card">
      <h2>Settings</h2>
      <table><thead><tr><th>Setting</th><th>What it does</th><th>Value</th><th>Default</th><th></th></tr></thead>
        <tbody>{rows.map((s) => (
          <tr key={s.key}><td><code>{s.key}</code></td><td className="small">{s.description}</td>
            <td style={{ minWidth: 120 }}>{s.type === "bool" ? <select value={edit[s.key]} onChange={(e) => setEdit({ ...edit, [s.key]: e.target.value })}><option value="true">yes</option><option value="false">no</option></select>
              : s.key === "drift_period" ? <select value={edit[s.key]} onChange={(e) => setEdit({ ...edit, [s.key]: e.target.value })}><option>month</option><option>quarter</option></select>
              : <input value={edit[s.key] ?? ""} onChange={(e) => setEdit({ ...edit, [s.key]: e.target.value })} inputMode="decimal" />}</td>
            <td className="small muted">{String(s.default)}</td>
            <td><button className="secondary" disabled={edit[s.key] === String(s.value)} onClick={() => save(s)}>Save</button></td></tr>))}</tbody></table>
    </div>
  );
}

function Audit() {
  const [f, setF] = useState({ action: "" });
  const [page, setPage] = useState(1);
  const [d, setD] = useState({ total: 0, items: [], actions: [] });
  const size = 50;
  useEffect(() => { api("/api/audit", { params: { ...f, page, size } }).then(setD).catch(() => {}); }, [f, page]);
  return (
    <div className="card">
      <div className="row between"><h2>Audit log <span className="muted small">({d.total.toLocaleString()})</span></h2>
        <select value={f.action} onChange={(e) => { setF({ action: e.target.value }); setPage(1); }} style={{ width: "auto" }}><option value="">all actions</option>{d.actions.map((a) => <option key={a}>{a}</option>)}</select></div>
      <table><thead><tr><th>When</th><th>Who</th><th>Action</th><th>On</th><th>Details</th></tr></thead>
        <tbody>{d.items.map((a) => <tr key={a.id}><td className="small">{new Date(a.at).toLocaleString()}</td><td>{a.user || "—"}</td><td><code>{a.action}</code></td>
          <td>{a.entity}{a.entity_id ? ` #${a.entity_id}` : ""}</td><td className="small">{Object.entries(a.details || {}).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ")}</td></tr>)}</tbody></table>
      <div className="row pager">
        <button className="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
        <span className="muted small">page {page} of {Math.max(1, Math.ceil(d.total / size))}</span>
        <button className="secondary" disabled={page * size >= d.total} onClick={() => setPage(page + 1)}>Next</button>
      </div>
    </div>
  );
}
