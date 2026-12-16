import React, { useEffect, useState } from "react";
import { api } from "./api.js";

const NAMES = ["low", "medium", "high"];
const ROWS = [
  ["reporter", "Copy the reporter's severity"],
  ["text_oUc", "Text model (calibrated ordinal)"],
  ["text_nUr", "Text model (plain SVM)"],
  ["text+reporter", "Text + reporter's severity"],
];

const TITLES = { msr2013: "MSR 2013 (Eclipse and Mozilla, 2006–2012)", bugsrepo: "BugsRepo (Mozilla, 2021–2024)" };

export default function Labels() {
  const [ds, setDs] = useState("msr2013");
  const [d, setD] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    setD(null); setErr(null);
    api("/api/research/labels", { params: { dataset: ds } }).then(setD).catch((e) => setErr(e.message));
  }, [ds]);
  const pick = <div className="row between"><span className="muted small">Research result · {TITLES[ds]}</span>
    <select value={ds} onChange={(e) => setDs(e.target.value)} style={{ width: "auto" }}><option value="msr2013">MSR 2013</option><option value="bugsrepo">BugsRepo</option></select></div>;
  if (err) return <div className="stack">{pick}<div className="error">{err}</div></div>;
  if (!d) return <div className="stack">{pick}<p className="muted">Loading…</p></div>;
  const f = d.filing_vs_final, t = f.transitions_rows_filed_cols_final, c = d.change_detector;
  const nFiled = f.n_sample - (f.filing_not_severity || 0);
  return (
    <div className="stack">{pick}
    <div className="grid">
      <section className="card">
        <h2>How often do triagers change the reporter's severity?</h2>
        <p className="big">{(100 * f.level_agreement).toFixed(1)}%</p>
        <p className="muted">of {nFiled.toLocaleString()} reports filed with a severity keep the level the reporter filed{f.filing_not_severity ? ` (${f.filing_not_severity.toLocaleString()} more were filed without one)` : ""}. {f.level_changed.toLocaleString()} change: {f.changed_up.toLocaleString()} up, {f.changed_down.toLocaleString()} down; {Math.round(100 * f.changed_within_1_day)}% of changes happen within a day.</p>
        <table>
          <thead><tr><th>Filed \ Final</th>{NAMES.map((n) => <th key={n}>{n}</th>)}</tr></thead>
          <tbody>{NAMES.map((r) => <tr key={r}><td><b>{r}</b></td>{NAMES.map((col) => <td key={col}>{t[r][col].toLocaleString()}</td>)}</tr>)}</tbody>
        </table>
      </section>
      <section className="card">
        <h2>Predicting the final severity (same test reports)</h2>
        <table>
          <thead><tr><th>Predictor</th><th>Macro-F1</th><th>QWK</th><th>MAE</th></tr></thead>
          <tbody>{ROWS.map(([k, label]) => {
            const m = d.test_metrics[k];
            return <tr key={k}><td>{label}</td><td>{m.macro_f1.toFixed(3)}</td><td>{m.qwk.toFixed(3)}</td><td>{m.mae.toFixed(3)}</td></tr>;
          })}</tbody>
        </table>
        <h3>Flagging reports whose severity will change</h3>
        <p className="muted">Base rate {(100 * c.test_prevalence).toFixed(1)}%. Reviewing the top 5% of reports by the change detector's score finds {(100 * c.review_top["5%"].recall).toFixed(0)}% of all changes at a precision of {(100 * c.review_top["5%"].precision).toFixed(0)}%. Average precision {c.test_AP.toFixed(3)} [{c.test_AP_ci95.map((x) => x.toFixed(3)).join(", ")}].</p>
      </section>
    </div>
    </div>
  );
}
