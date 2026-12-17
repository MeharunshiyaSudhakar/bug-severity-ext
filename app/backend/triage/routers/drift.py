"""Live drift monitor over triager decisions."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import DriftSnapshot, User, audit
from ..security import require
from ..services import drift

router = APIRouter(prefix="/api/drift", tags=["drift"])


@router.get("")
def live(project_id: int | None = None, db: Session = Depends(get_db), _=Depends(require("triager"))):
    """Live drift monitor: per period, agreement and Macro-F1 of served predictions against triager decisions, unknown-word rate, severity mix; alerts and a retrain suggestion."""
    return drift.compute(db, project_id)


@router.post("/snapshot")
def snapshot(db: Session = Depends(get_db), user: User = Depends(require("triager"))):
    """Store the current per-period figures as drift snapshots."""
    res = drift.compute(db)
    n = drift.save_snapshots(db, res)
    audit(db, user, "drift_snapshot", "drift", None, periods=n, alerts=len(res["alerts"]))
    db.commit()
    return {"saved": n, "alerts": res["alerts"], "suggestion": res["suggestion"]}


@router.get("/snapshots")
def snapshots(db: Session = Depends(get_db), _=Depends(require("triager"))):
    """Stored drift snapshots."""
    rows = db.scalars(select(DriftSnapshot).order_by(DriftSnapshot.period_start)).all()
    return [{"model_version_id": r.model_version_id, "start": str(r.period_start), "end": str(r.period_end), "n": r.n,
             "agreement": r.agreement, "macro_f1": r.macro_f1, "oov": r.oov, "saved_at": r.created_at} for r in rows]
