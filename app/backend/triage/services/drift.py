"""Live drift monitor: how well the served predictions match triager decisions over time, and whether the words in
new reports are drifting away from the model's vocabulary.

For each period (month or quarter, by filing date) over triaged reports:
  agreement  = share of reports where the prediction the triager saw equals the triager's decision
  macro_f1   = Macro-F1 of those predictions against the decisions, with a bootstrap 95% CI
  oov        = share of word tokens unknown to the active model's vocabulary
  mix        = share of low / medium / high among decisions and among predictions
Baseline per serving model version = mean over its first `BASELINE_PERIODS` qualifying periods. A period is flagged for
  accuracy   when its Macro-F1 is below baseline - drift_alert_drop AND the upper end of its 95% CI is below baseline
             (so one noisy month does not raise an alarm),
  vocabulary when its OOV rate (against the serving model's vocabulary) is above baseline + drift_alert_oov_rise,
  mix        when the mix of decided severities is more than drift_alert_mix_shift (total variation) from baseline."""
from __future__ import annotations
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from ..config import ROOT
from ..models import DriftSnapshot, ModelVersion, Prediction, Report
from . import predictor, settings_store as S

sys.path.insert(0, str(ROOT))
from ordtriage import metrics as M  # noqa: E402

BASELINE_PERIODS = 3


def _period(d, kind: str) -> tuple[date, date]:
    if kind == "quarter":
        q = (d.month - 1) // 3
        start = date(d.year, 3 * q + 1, 1)
        end = date(d.year + (q == 3), (3 * q + 3) % 12 + 1, 1)
    else:
        start = date(d.year, d.month, 1)
        end = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return start, end


def _seen_prediction(r: Report):
    """The prediction the triager saw: the latest one made before the first decision (else the first one)."""
    if not r.predictions:
        return None
    if r.decisions:
        t = r.decisions[0].created_at
        before = [p for p in r.predictions if p.created_at is not None and t is not None and
                  p.created_at.replace(tzinfo=None) <= t.replace(tzinfo=None)]
        if before:
            return before[-1]
    return r.predictions[0]


def _f1_ci(y, p, n_boot: int = 200, seed: int = 0):
    y, p = np.asarray(y), np.asarray(p)
    rng = np.random.default_rng(seed)
    vals = [M.fast_metrics(y[i], p[i])["macro_f1"] for i in (rng.integers(0, len(y), len(y)) for _ in range(n_boot))]
    return [float(np.quantile(vals, 0.025)), float(np.quantile(vals, 0.975))]


def compute(db: Session, project_id: int | None = None) -> dict:
    kind = S.get(db, "drift_period")
    min_n = S.get(db, "drift_min_reports")
    drop, oov_rise = S.get(db, "drift_alert_drop"), S.get(db, "drift_alert_oov_rise")
    mix_shift = S.get(db, "drift_alert_mix_shift")
    stmt = select(Report).where(Report.status == "triaged").options(selectinload(Report.predictions).defer(Prediction.explanation).defer(Prediction.scores), selectinload(Report.decisions))
    if project_id:
        stmt = stmt.where(Report.project_id == project_id)
    reps = db.scalars(stmt).all()
    active = predictor.active_version(db)
    versions = {v.id: v for v in db.scalars(select(ModelVersion)).all()}
    names = {k: v.name for k, v in versions.items()}

    def model_for(vid):
        mv = versions.get(vid) or active
        try:
            return predictor.load(mv) if mv is not None else None
        except FileNotFoundError:
            return predictor.load(active) if active is not None else None
    groups = defaultdict(list)
    for r in reps:
        p = _seen_prediction(r)
        if p is None or not r.decisions:
            continue
        groups[_period(r.filed_at, kind)].append((p.level, r.decisions[-1].level, p.model_version_id,
                                                  (r.title + " . " + (r.description or "")).strip()))
    periods = []
    for (start, end), rows in sorted(groups.items()):
        pred = np.array([x[0] for x in rows]); dec = np.array([x[1] for x in rows])
        mv_id = Counter(x[2] for x in rows).most_common(1)[0][0]
        m = M.fast_metrics(dec, pred)
        item = {"start": str(start), "end": str(end), "n": len(rows), "enough": len(rows) >= min_n,
                "model_version_id": mv_id, "model": names.get(mv_id, "?"),
                "agreement": round(float((pred == dec).mean()), 4), "macro_f1": round(float(m["macro_f1"]), 4),
                "qwk": round(float(m["qwk"]), 4), "mae": round(float(m["mae"]), 4),
                "decided_mix": [round(float((dec == k).mean()), 4) for k in range(3)],
                "predicted_mix": [round(float((pred == k).mean()), 4) for k in range(3)],
                "oov": None}
        model = model_for(mv_id)
        if model is not None:
            item["oov"] = round(model.oov_rate([x[3] for x in rows]), 4)
        if len(rows) >= min_n:
            item["macro_f1_ci95"] = [round(v, 4) for v in _f1_ci(dec, pred)]
        periods.append(item)
    # baselines per serving model version, alerts
    base = {}
    for vid in {p["model_version_id"] for p in periods}:
        first = [p for p in periods if p["model_version_id"] == vid and p["enough"]][:BASELINE_PERIODS]
        if first:
            base[vid] = {"macro_f1": round(float(np.mean([p["macro_f1"] for p in first])), 4),
                         "decided_mix": [round(float(np.mean([p["decided_mix"][k] for p in first])), 4) for k in range(3)],
                         "oov": round(float(np.mean([p["oov"] for p in first])), 4) if first[0]["oov"] is not None else None,
                         "periods": [p["start"] for p in first]}
    alerts = []
    for p in periods:
        b = base.get(p["model_version_id"])
        p["flags"] = []
        if not p["enough"] or b is None or p["start"] in b["periods"]:
            continue
        if p["macro_f1"] < b["macro_f1"] - drop and p.get("macro_f1_ci95", [0, 1])[1] < b["macro_f1"]:
            p["flags"].append("accuracy")
            alerts.append({"period": p["start"], "kind": "accuracy", "model": p["model"],
                           "message": f"Macro-F1 {p['macro_f1']:.3f} is more than {drop:.2f} below the baseline {b['macro_f1']:.3f}"})
        if b["oov"] is not None and p["oov"] is not None and p["oov"] > b["oov"] + oov_rise:
            p["flags"].append("vocabulary")
            alerts.append({"period": p["start"], "kind": "vocabulary", "model": p["model"],
                           "message": f"{100 * p['oov']:.1f}% unknown words, more than {100 * oov_rise:.0f} points above the baseline {100 * b['oov']:.1f}%"})
        tv = 0.5 * sum(abs(a - c) for a, c in zip(p["decided_mix"], b["decided_mix"]))
        p["mix_shift"] = round(tv, 4)
        if tv > mix_shift:
            p["flags"].append("mix")
            alerts.append({"period": p["start"], "kind": "mix", "model": p["model"],
                           "message": "decided severities low/medium/high " + " / ".join(f"{100 * v:.0f}%" for v in p["decided_mix"])
                           + " vs baseline " + " / ".join(f"{100 * v:.0f}%" for v in b["decided_mix"])})
    recent = [p for p in periods if p["enough"]][-2:]
    flagged_recent = [p for p in recent if p["flags"]]
    since = 0
    end_train = training_data_end(active.metrics if active is not None else None)
    if end_train:
        since = sum(1 for r in reps if str(r.filed_at.date()) >= end_train)
    suggestion = None
    if flagged_recent and since >= min_n:
        suggestion = (f"Drift found in {len(flagged_recent)} of the last {len(recent)} periods. Retraining is suggested: "
                      f"{since:,} triaged reports are newer than the active model's training data.")
    elif flagged_recent:
        suggestion = (f"Drift found in {len(flagged_recent)} of the last {len(recent)} periods, but the active model "
                      f"({active.name if active else '—'}) has already learned from them. Watch the next periods.")
    pooled = None
    if periods:
        allp = np.array([x[0] for rows in groups.values() for x in rows]); alld = np.array([x[1] for rows in groups.values() for x in rows])
        pm = M.fast_metrics(alld, allp)
        pooled = {"n": int(len(allp)), "agreement": round(float((allp == alld).mean()), 4), "macro_f1": round(float(pm["macro_f1"]), 4)}
    return {"period": kind, "min_reports": min_n, "alert_drop": drop, "alert_oov_rise": oov_rise, "alert_mix_shift": mix_shift,
            "active_model": None if active is None else active.name, "periods": periods,
            "baselines": {names.get(k, str(k)): v for k, v in base.items()}, "alerts": alerts,
            "suggestion": suggestion, "pooled": pooled, "triaged_since_training": since}


def training_data_end(meta: dict | None) -> str | None:
    """First day NOT covered by a model's training data. Shipped models (train.py) learned only from reports before their
    test period; a retrained model (retrain.py) learned from everything up to its last report."""
    if not meta:
        return None
    if meta.get("train_end"):
        return str((date.fromisoformat(meta["train_end"]) + timedelta(days=1)))
    if meta.get("test_period_start"):
        return meta["test_period_start"]
    if meta.get("period"):
        return str((date.fromisoformat(meta["period"][1]) + timedelta(days=1)))
    return None


def save_snapshots(db: Session, result: dict) -> int:
    n = 0
    for p in result["periods"]:
        if not p["enough"]:
            continue
        start = date.fromisoformat(p["start"])
        row = db.scalar(select(DriftSnapshot).where(DriftSnapshot.model_version_id == p["model_version_id"],
                                                    DriftSnapshot.period_start == start))
        if row is None:
            row = DriftSnapshot(model_version_id=p["model_version_id"], period_start=start,
                                period_end=date.fromisoformat(p["end"]), n=0, agreement=0, macro_f1=0, oov=0)
            db.add(row)
        row.n, row.agreement, row.macro_f1, row.oov = p["n"], p["agreement"], p["macro_f1"], p["oov"] or 0.0
        n += 1
    return n
