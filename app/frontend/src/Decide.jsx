import React, { useState } from "react";
import { api, LEVELS } from "./api.js";

// Accept the model's level or pick another; the decision is saved as feedback for monitoring and retraining.
export default function Decide({ report, onDone }) {
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const predicted = report.prediction?.level;
  async function decide(level) {
    setBusy(true); setErr(null);
    try { const r = await api(`/api/reports/${report.id}/decision`, { method: "POST", body: { level, comment } }); setComment(""); onDone?.(r); }
    catch (x) { setErr(x.message); } finally { setBusy(false); }
  }
  if (report.status === "triaged" && report.decision) {
    const d = report.decision;
    return (
      <div className="decided">
        Triaged as <span className={`pill small ${d.severity}`}>{d.severity}</span>{" "}
        {d.agreed_with_model ? "— agreed with the model" : "— changed from the model's prediction"}
        {d.comment ? <div className="muted small">“{d.comment}”</div> : null}
        <button className="link" disabled={busy} onClick={async () => { try { onDone?.(await api(`/api/reports/${report.id}/reopen`, { method: "POST" })); } catch (x) { setErr(x.message); } }}>Reopen</button>
        {err && <div className="error">{err}</div>}
      </div>
    );
  }
  return (
    <div className="decide">
      <h3>Your decision</h3>
      <div className="row">
        {predicted !== undefined && predicted !== null && (
          <button className="primary" disabled={busy} onClick={() => decide(predicted)} title="Shortcut: A">Accept {LEVELS[predicted]}</button>
        )}
        {LEVELS.map((l, i) => i !== predicted && (
          <button key={l} className="secondary" disabled={busy} onClick={() => decide(i)} title={`Shortcut: ${i + 1}`}>Set {l}</button>
        ))}
      </div>
      <label>Comment (optional)<input value={comment} onChange={(e) => setComment(e.target.value)} placeholder="why you changed it, duplicates, notes" /></label>
      {err && <div className="error">{err}</div>}
    </div>
  );
}
