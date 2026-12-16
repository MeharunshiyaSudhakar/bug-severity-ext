"""The active model and the predictions stored for reports."""
from __future__ import annotations
import json, sys, threading
from pathlib import Path
import joblib
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..config import ROOT, BACKEND, settings
from ..models import LEVELS, ModelVersion, Prediction, Report

sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(BACKEND))
import triage_model  # noqa: E402,F401  (the pickled class lives here)

_lock = threading.Lock()
_cache: dict[str, object] = {}


def register_artifacts(db: Session):
    """Make sure every model file in the artifacts folder has a ModelVersion row; activate the configured one if none is."""
    for meta_file in sorted(Path(settings.artifacts).glob("*.json")):
        name = meta_file.stem
        if not (meta_file.with_suffix(".joblib")).exists():
            continue
        if db.scalar(select(ModelVersion).where(ModelVersion.name == name)) is None:
            meta = json.loads(meta_file.read_text())
            note = "shipped with the system" if not name.startswith("retrain-") else "found in the artifacts folder"
            db.add(ModelVersion(name=name, file=f"{name}.joblib", dataset=meta.get("data", ""), metrics=meta,
                                notes=f"{note}; trained on {meta.get('data', 'unknown data')}"))
    db.flush()
    if db.scalar(select(ModelVersion).where(ModelVersion.is_active)) is None:
        mv = db.scalar(select(ModelVersion).where(ModelVersion.name == settings.model_name)) or \
            db.scalar(select(ModelVersion).order_by(ModelVersion.id))
        if mv is not None:
            from datetime import datetime, timezone
            mv.is_active, mv.status, mv.activated_at = True, "active", datetime.now(timezone.utc)
    db.commit()


def active_version(db: Session) -> ModelVersion | None:
    return db.scalar(select(ModelVersion).where(ModelVersion.is_active))


def load(mv: ModelVersion):
    with _lock:
        if mv.file not in _cache:
            _cache[mv.file] = joblib.load(Path(settings.artifacts) / mv.file)
        return _cache[mv.file]


def predict_text(db: Session, title: str, description: str = "", component: str | None = None,
                 reporter_severity: str | None = None) -> tuple[dict, ModelVersion | None]:
    mv = active_version(db)
    if mv is None:
        raise RuntimeError("no model available; train one with app/backend/train.py")
    return load(mv).predict(title, description, component, reporter_severity), mv


def _row(report: Report, r: dict, mv: ModelVersion | None) -> Prediction:
    review = r.get("review") or {}
    return Prediction(report_id=report.id, model_version_id=mv.id if mv else None, level=r["level"],
                      confidence=r["confidence"], reliability=r["validation_accuracy_at_this_confidence"],
                      second_look=bool(review.get("flag", False)), scores=r["scores"],
                      explanation={"boundary": r["boundary"], "toward_higher": r["toward_higher"],
                                   "toward_lower": r["toward_lower"], "similar": r["similar"], "review": r["review"]})


def predict_and_store_many(db: Session, reports: list[Report], batch: int = 2000) -> list[Prediction]:
    """Predict a list of stored reports with the active model (vectorised) and add the Prediction rows."""
    mv = active_version(db)
    if mv is None:
        raise RuntimeError("no model available; train one with app/backend/train.py")
    model, out = load(mv), []
    for s in range(0, len(reports), batch):
        chunk = reports[s:s + batch]
        res = model.predict_many([(r.title, r.description, r.component, r.reporter_severity or None) for r in chunk])
        for rep, r in zip(chunk, res):
            p = _row(rep, r, mv); db.add(p); out.append(p)
    return out


def predict_and_store(db: Session, report: Report) -> Prediction:
    return predict_and_store_many(db, [report])[0]


def prediction_dict(p: Prediction | None) -> dict | None:
    if p is None:
        return None
    return {"id": p.id, "level": p.level, "severity": LEVELS[p.level], "confidence": p.confidence,
            "reliability": p.reliability, "second_look": p.second_look, "scores": p.scores,
            "explanation": p.explanation, "model_version_id": p.model_version_id, "created_at": p.created_at}
