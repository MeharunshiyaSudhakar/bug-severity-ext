"""Model management: versions with metrics, retraining from triager decisions, a hold-out check, activation, rollback."""
from __future__ import annotations
from datetime import datetime, timezone
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from .. import db as dbmod
from ..db import get_db
from ..models import ModelVersion, Report, User, audit
from ..security import require
from ..services import predictor, retrain, settings_store as S

router = APIRouter(prefix="/api/models", tags=["models"])


def version_out(mv: ModelVersion, full: bool = False) -> dict:
    m = mv.metrics or {}
    d = {"id": mv.id, "name": mv.name, "dataset": mv.dataset, "is_active": mv.is_active,
         "status": mv.status or ("active" if mv.is_active else "candidate"), "notes": mv.notes or "",
         "created_at": mv.created_at, "activated_at": mv.activated_at, "created_by": mv.created_by,
         "test": m.get("test"), "val_macro_f1": m.get("val_macro_f1"), "C": m.get("C"),
         "period": m.get("period"), "test_period_start": m.get("test_period_start"), "trained_seconds": m.get("trained_seconds"),
         "holdout_check": mv.holdout_check or m.get("holdout_check")}
    if full:
        d["metrics"] = m
    return d


class ActivateIn(BaseModel):
    force: bool = False


def _repredict_untriaged(session_factory):
    db = session_factory()
    try:
        reps = db.scalars(select(Report).where(Report.status == "new")).all()
        if reps:
            predictor.predict_and_store_many(db, list(reps)); db.commit()
    finally:
        db.close()


def activate_version(db: Session, mv: ModelVersion, user: User, bg: BackgroundTasks | None, action: str):
    for other in db.scalars(select(ModelVersion).where(ModelVersion.is_active)).all():
        if other.id != mv.id:
            other.is_active, other.status = False, "retired"
    mv.is_active, mv.status, mv.activated_at = True, "active", datetime.now(timezone.utc)
    audit(db, user, action, "model", mv.id, name=mv.name)
    db.commit()
    if bg is not None and S.get(db, "retrain_repredict_on_activate"):
        bg.add_task(_repredict_untriaged, dbmod.SessionLocal)


@router.get("")
def list_versions(db: Session = Depends(get_db), _=Depends(require("triager"))):
    """All model versions with status, training data and test or hold-out results."""
    return [version_out(v) for v in db.scalars(select(ModelVersion).order_by(ModelVersion.id.desc())).all()]


@router.get("/{version_id}")
def get_version(version_id: int, db: Session = Depends(get_db), _=Depends(require("triager"))):
    """One model version with its full metrics."""
    mv = db.get(ModelVersion, version_id)
    if mv is None:
        raise HTTPException(404, "no such model version")
    return version_out(mv, full=True)


@router.post("/retrain", status_code=202)
def start_retrain(bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    """Train a new candidate from the triagers' decisions (and the base data) in the background; it is checked on the latest quarter against the active model."""
    if db.scalar(select(ModelVersion).where(ModelVersion.status == "training")) is not None:
        raise HTTPException(409, "a model is already being trained")
    name = "retrain-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    mv = ModelVersion(name=name, file=f"{name}.joblib", dataset="", metrics={}, status="training",
                      notes="training started", created_by=user.id)
    db.add(mv); audit(db, user, "retrain_started", "model", None, name=name); db.commit(); db.refresh(mv)
    bg.add_task(retrain.run, mv.id, dbmod.SessionLocal, user.id)
    return version_out(mv)


@router.post("/{version_id}/activate")
def activate(version_id: int, body: ActivateIn, bg: BackgroundTasks, db: Session = Depends(get_db),
             user: User = Depends(require("admin"))):
    """Make a version the active model (force needed if it did not pass its hold-out check)."""
    mv = db.get(ModelVersion, version_id)
    if mv is None:
        raise HTTPException(404, "no such model version")
    if mv.is_active:
        raise HTTPException(409, "this version is already active")
    if (mv.status or "candidate") in ("training", "failed"):
        raise HTTPException(409, f"a {mv.status} version cannot be activated")
    if (mv.holdout_check or {}).get("passed") is False and not body.force:
        raise HTTPException(409, "this version did not beat the active model on the hold-out check; "
                                 "activate with force to override")
    activate_version(db, mv, user, bg, "model_activated" if not body.force else "model_activated_forced")
    return version_out(mv)


@router.post("/{version_id}/reject")
def reject(version_id: int, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    """Mark a candidate as rejected."""
    mv = db.get(ModelVersion, version_id)
    if mv is None:
        raise HTTPException(404, "no such model version")
    if mv.is_active:
        raise HTTPException(409, "activate another version first")
    mv.status = "rejected"; audit(db, user, "model_rejected", "model", mv.id); db.commit()
    return version_out(mv)


@router.post("/rollback")
def rollback(bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    """Go back to the previously active version."""
    cur = predictor.active_version(db)
    prev = db.scalar(select(ModelVersion).where(ModelVersion.activated_at.is_not(None), ModelVersion.is_active.is_(False),
                                                ModelVersion.status.in_(["retired", "candidate"]))
                     .order_by(ModelVersion.activated_at.desc()))
    if prev is None:
        raise HTTPException(409, "no earlier active version to go back to")
    activate_version(db, prev, user, bg, "model_rolled_back")
    return {"active": version_out(prev), "previous": None if cur is None else version_out(cur)}
