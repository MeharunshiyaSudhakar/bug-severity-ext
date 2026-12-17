from __future__ import annotations
import csv, json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..config import settings
from ..db import get_db
from ..schemas import PredictIn
from ..security import current_user
from ..services import predictor

router = APIRouter(prefix="/api", tags=["model"])


@router.post("/predict")
def predict(body: PredictIn, db: Session = Depends(get_db), _=Depends(current_user)):
    """Predict a report without storing it (try-out)."""
    try:
        r, mv = predictor.predict_text(db, body.title, body.description, body.component, body.reporter_severity)
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    return {**r, "model_version": mv.name}


@router.get("/model")
def model_info(db: Session = Depends(get_db), _=Depends(current_user)):
    """Metadata and test metrics of the active model."""
    mv = predictor.active_version(db)
    if mv is None:
        raise HTTPException(503, "no model available")
    return {"id": mv.id, "name": mv.name, **mv.metrics}


@router.get("/research/drift")
def drift(dataset: str = "bugsrepo", _=Depends(current_user)):
    """Results of the drift study (pooled and per-quarter) for the research page."""
    p = settings.results / f"drift_{dataset}" / "summary.json"
    if not p.exists():
        raise HTTPException(404, f"no drift results for {dataset}")
    summ = json.loads(p.read_text())
    w = p.parent / "windows.csv"
    keep = ("window", "start", "end", "n_test", "strategy", "macro_f1", "qwk", "mae", "recall_high", "oov", "share_high")
    windows = [{k: r[k] for k in keep if k in r} for r in csv.DictReader(w.open())] if w.exists() else []
    return {"dataset": dataset, "windows": windows,
            "pooled": {s: {k: v[k] for k in ("macro_f1", "qwk", "mae")} for s, v in summ["pooled"].items()},
            "paired": {k: {"diff_macro_f1": v["bootstrap"]["macro_f1"]["diff"], "ci95": v["bootstrap"]["macro_f1"]["ci95"],
                           "windows_better": v["windows_better"], "windows_worse": v["windows_worse"],
                           "wilcoxon_p_holm": v["wilcoxon_p_holm"]} for k, v in summ["paired"].items()}}


@router.get("/research/labels")
def labels(dataset: str = "msr2013", _=Depends(current_user)):
    """Results of the reporter-vs-final-severity study for the research page."""
    p = settings.results / f"labels_{dataset}" / "summary.json"
    if not p.exists():
        raise HTTPException(404, f"no label study for {dataset}")
    s = json.loads(p.read_text())
    return {"filing_vs_final": s["filing_vs_final"], "test_metrics": s["test_metrics"], "change_detector": s["change_detector"]}
