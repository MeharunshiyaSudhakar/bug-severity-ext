"""Retraining from triager decisions, checked against the active model before anyone can activate it.

1. Training data = base (historic) data + every triaged report (label = its latest decision).
2. Hold out the triaged reports of the newest `retrain_holdout_days` days.
3. Challenger = a model trained, with the study's protocol, only on data from before the hold-out start
   (dedup before split, temporal validation slice, leakage assertions).
4. Compare challenger and active model on the hold-out: Macro-F1, QWK, MAE, paired bootstrap.
5. Refit the candidate on all data with the challenger's C and save it as a new model version.
The candidate is never activated automatically; an admin activates it (or rolls back) in the Models page."""
from __future__ import annotations
import json, sys, time, traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
import joblib, numpy as np, pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from ..config import ROOT, BACKEND, settings
from ..models import ModelVersion, Report, audit
from . import predictor, settings_store as S

sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(BACKEND))
from ordtriage import data as D, metrics as M  # noqa: E402
from ordtriage.data import SEVERITY_MAP  # noqa: E402
from triage_model import TriageModel  # noqa: E402

RAW_FOR_LEVEL = ["minor", "normal", "major"]


def triaged_frame(db: Session) -> pd.DataFrame:
    reps = db.scalars(select(Report).where(Report.status == "triaged")
                      .options(selectinload(Report.decisions), selectinload(Report.project))).all()
    rows = [{"report_id": f"app-{r.id}", "title": r.title, "description": r.description or "",
             "product": r.project.key, "component": r.component or "unknown",
             "severity": RAW_FOR_LEVEL[r.decisions[-1].level], "filed": SEVERITY_MAP.get((r.reporter_severity or "").lower(), 3),
             "created_at": r.filed_at} for r in reps if r.decisions]
    return pd.DataFrame(rows, columns=["report_id", "title", "description", "product", "component", "severity", "filed", "created_at"])


def base_frame(path: Path) -> pd.DataFrame:
    raw = pd.read_csv(path, dtype={"report_id": str, "title": str, "description": str}, low_memory=False)
    out = pd.DataFrame({"report_id": raw["report_id"].astype(str), "title": raw["title"].fillna(""),
                        "description": raw.get("description", pd.Series("", index=raw.index)).fillna(""),
                        "product": raw.get("product", "base"), "component": raw["component"].fillna("unknown"),
                        "severity": raw["sev_final"] if "sev_final" in raw else raw["severity"],
                        "filed": (raw["sev_first"].map(SEVERITY_MAP).fillna(3).astype(int) if "sev_first" in raw else 3),
                        "created_at": raw["created_at"]})
    return out


def _split_train_val(frame: pd.DataFrame, val_frac: float = 0.1):
    f = frame.sort_values(["time", "report_id"], kind="stable")
    k = int(round(len(f) * (1 - val_frac)))
    return f.iloc[:k].copy(), f.iloc[k:].copy()


def _metrics(y, p) -> dict:
    m = M.fast_metrics(np.asarray(y), np.asarray(p))
    return {k: round(float(m[k]), 4) for k in ("macro_f1", "qwk", "mae", "accuracy")}


def run(version_id: int, session_factory, user_id: int | None = None):
    """Background job: fills in the ModelVersion row `version_id` (status training -> candidate | failed)."""
    db: Session = session_factory()
    mv = db.get(ModelVersion, version_id)
    t0 = time.time()
    try:
        use_base = S.get(db, "retrain_use_base_data") and settings.base_data.exists()
        app = triaged_frame(db)
        if not use_base and len(app) < S.get(db, "retrain_min_decisions"):
            raise ValueError(f"only {len(app)} triaged reports; at least {S.get(db, 'retrain_min_decisions')} are needed "
                             "without base data (see Settings)")
        raw = pd.concat([base_frame(settings.base_data), app], ignore_index=True) if use_base else app
        raw["created_at"] = pd.to_datetime(raw["created_at"], utc=True, format="mixed")
        filed = dict(zip(raw["report_id"].astype(str), raw["filed"]))
        df, rep = D.prepare(raw.drop(columns=["filed"]), severity_col="severity", component_col="component",
                            project_col="product", time_col="created_at", id_col="report_id")
        df["filed"] = df["report_id"].map(filed).fillna(3).astype(int)
        is_app = df["report_id"].str.startswith("app-")
        if is_app.sum() == 0:
            raise ValueError("no triaged reports to learn from yet")
        hold_start = df.loc[is_app, "time"].max() - pd.Timedelta(days=S.get(db, "retrain_holdout_days"))
        hold = df[is_app & (df["time"] >= hold_start)]
        pre = df[df["time"] < hold_start]
        check = {"holdout_start": str(hold_start.date()), "n_holdout": int(len(hold)), "n_before_holdout": int(len(pre)),
                 "base_data": settings.base_data.name if use_base else None, "n_triaged_used": int(is_app.sum())}
        Cs = (0.03, 0.1, 0.3)
        if len(hold) >= S.get(db, "retrain_min_holdout") and len(pre) >= 200:
            tr, va = _split_train_val(pre)
            D.assert_no_leakage(tr, va, hold, mode="temporal")
            ch = TriageModel(Cs=Cs).fit(tr, va, tr["filed"].to_numpy(), va["filed"].to_numpy())
            champ_mv = predictor.active_version(db)
            y = hold["severity"].to_numpy()
            p_ch = ch.predict_levels(hold["text"])
            check["challenger"] = _metrics(y, p_ch)
            if champ_mv is not None:
                p_cm = predictor.load(champ_mv).predict_levels(hold["text"])
                check["champion"] = {"name": champ_mv.name, **_metrics(y, p_cm)}
                d = M.fast_paired_diff(y, p_ch, p_cm, n_boot=1000, seed=0)["macro_f1"]
                check["diff_macro_f1"] = {"diff": round(d["diff"], 4), "ci95": [round(x, 4) for x in d["ci95"]],
                                          "p": round(d["p"], 4)}
                margin = S.get(db, "retrain_promote_margin")
                check["passed"] = bool(check["challenger"]["macro_f1"] >= check["champion"]["macro_f1"] - margin)
            else:
                check["passed"] = True
            Cs = (ch.C,)
        else:
            check["passed"] = None
            check["skipped"] = f"hold-out has {len(hold)} triaged reports; at least {S.get(db, 'retrain_min_holdout')} needed"
        tr, va = _split_train_val(df)
        final = TriageModel(Cs=Cs).fit(tr, va, tr["filed"].to_numpy(), va["filed"].to_numpy())
        out = Path(settings.artifacts); out.mkdir(parents=True, exist_ok=True)
        joblib.dump(final, out / mv.file, compress=3)
        meta = {"name": mv.name, "data": (f"{settings.base_data.name} + " if use_base else "") + f"{int(is_app.sum())} triaged reports",
                "trained_seconds": round(time.time() - t0, 1), "n_train_val": [len(tr), len(va)],
                "period": [str(df.time.min().date()), str(df.time.max().date())],
                "train_end": str(df.time.max().date()), "data_report": rep,
                "holdout_check": check, **final.info()}
        (out / mv.file).with_suffix(".json").write_text(json.dumps(meta, indent=1, default=str))
        mv.metrics, mv.holdout_check, mv.status = meta, check, "candidate"
        mv.dataset = meta["data"]
        mv.notes = "passed the hold-out check" if check.get("passed") else (
            "did not beat the active model on the hold-out" if check.get("passed") is False else check.get("skipped", ""))
        audit(db, type("U", (), {"id": user_id})(), "model_trained", "model", mv.id, passed=check.get("passed"),
              seconds=meta["trained_seconds"])
        db.commit()
    except Exception as e:                                         # keep the error on the row for the admin to read
        db.rollback()
        mv = db.get(ModelVersion, version_id)
        mv.status, mv.notes = "failed", f"{type(e).__name__}: {e}"
        mv.metrics = {"traceback": traceback.format_exc()[-2000:]}
        db.commit()
    finally:
        db.close()
