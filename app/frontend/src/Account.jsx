import React, { useState } from "react";
import { api } from "./api.js";

// Change your own password (every role).
export default function Account({ user }) {
  const [f, setF] = useState({ current: "", new: "", again: "" });
  const [msg, setMsg] = useState(null);
  async function submit(e) {
    e.preventDefault(); setMsg(null);
    if (f.new !== f.again) { setMsg({ err: "The two new passwords differ." }); return; }
    try { await api("/api/auth/password", { method: "POST", body: { current: f.current, new: f.new } }); setMsg({ ok: "Password changed." }); setF({ current: "", new: "", again: "" }); }
    catch (x) { setMsg({ err: x.message }); }
  }
  return (
    <form className="card narrow" onSubmit={submit}>
      <h2>My account</h2>
      <p className="muted small">{user.name} · {user.email} · {user.role}</p>
      <label>Current password<input type="password" value={f.current} onChange={(e) => setF({ ...f, current: e.target.value })} required autoComplete="current-password" /></label>
      <label>New password<input type="password" value={f.new} onChange={(e) => setF({ ...f, new: e.target.value })} required minLength={8} autoComplete="new-password" /></label>
      <label>New password again<input type="password" value={f.again} onChange={(e) => setF({ ...f, again: e.target.value })} required minLength={8} autoComplete="new-password" /></label>
      {msg?.ok && <div className="ok">{msg.ok}</div>}{msg?.err && <div className="error">{msg.err}</div>}
      <button className="primary">Change password</button>
    </form>
  );
}
