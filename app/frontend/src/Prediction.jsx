import React from "react";

// Shows a prediction from /api/predict (model output) or a stored one (report.prediction).
export function normalize(p) {
  if (!p) return null;
  if (p.explanation) return { severity: p.severity, confidence: p.confidence, reliability: p.reliability,
    secondLook: p.second_look, ...p.explanation };
  return { severity: p.severity, confidence: p.confidence, reliability: p.validation_accuracy_at_this_confidence,
    secondLook: p.review?.flag, boundary: p.boundary, toward_higher: p.toward_higher, toward_lower: p.toward_lower,
    similar: p.similar, review: p.review };
}

export default function Prediction({ p }) {
  const r = normalize(p);
  if (!r) return <p className="muted">No prediction.</p>;
  return (
    <>
      <div className="verdict">
        <span className={`pill ${r.severity}`}>{r.severity}</span>
        <span>confidence <b>{r.confidence}</b> — on validation data, predictions this confident were right{" "}
          <b>{Math.round(r.reliability * 100)}%</b> of the time</span>
      </div>
      {r.review && (
        <div className={r.review.flag ? "review flag" : "review"}>
          Reporter said <b>{r.review.reporter_level}</b>; the model {r.review.model_agrees ? "agrees" : "disagrees"}.
          {"flag" in r.review && (r.review.flag ? " Triagers often change reports like this one — worth a second look."
            : " Triagers rarely change reports like this one.")}
        </div>
      )}
      <div className="terms">
        <div><h3>Pushed toward higher</h3>{r.toward_higher?.length ? r.toward_higher.map((t) => <code key={t.term}>{t.term}</code>) : <span className="muted">none</span>}</div>
        <div><h3>Pushed toward lower</h3>{r.toward_lower?.length ? r.toward_lower.map((t) => <code key={t.term}>{t.term}</code>) : <span className="muted">none</span>}</div>
      </div>
      <p className="muted small">Words weighed at the {r.boundary} decision, the one that set this prediction.</p>
      {r.similar?.length > 0 && (
        <>
          <h3>Similar past reports</h3>
          <table>
            <thead><tr><th>Report</th><th>Text</th><th>Final severity</th><th>Similarity</th></tr></thead>
            <tbody>{r.similar.map((s) => (
              <tr key={s.report_id}><td>{s.report_id}</td><td>{s.text}</td><td><span className={`pill small ${s.severity}`}>{s.severity}</span></td><td>{s.similarity.toFixed(2)}</td></tr>
            ))}</tbody>
          </table>
        </>
      )}
    </>
  );
}
