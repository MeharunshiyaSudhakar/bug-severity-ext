"""Triage queue and triager decisions (the feedback used for monitoring and retraining)."""
from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, selectinload
from ..db import get_db
from ..models import LEVELS, Decision, Prediction, Report, User, audit
from ..security import require
from ..services import settings_store as S
from .reports import report_out

router = APIRouter(prefix="/api", tags=["triage"])


class DecisionIn(BaseModel):
    level: int | None = Field(None, ge=0, le=2)
    severity: str | None = Field(None, pattern="^(low|medium|high)$")
    comment: str = Field("", max_length=1000)


@router.get("/triage/queue")
def queue(project_id: int | None = None, limit: int | None = Query(None, ge=1, le=500), offset: int = Query(0, ge=0),
          db: Session = Depends(get_db), _=Depends(require("triager"))):
    """Untriaged reports, most urgent first: predicted high, then 'second look', then oldest."""
    limit = limit or S.get(db, "queue_page_size")
    latest = select(Prediction.report_id, func.max(Prediction.id).label("pid")).group_by(Prediction.report_id).subquery()
    stmt = (select(Report).outerjoin(latest, latest.c.report_id == Report.id)
            .outerjoin(Prediction, Prediction.id == latest.c.pid).where(Report.status == "new"))
    if project_id:
        stmt = stmt.where(Report.project_id == project_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    order = (func.coalesce(Prediction.level, -1).desc(),
             case((Prediction.second_look.is_(True), 0), else_=1), Report.filed_at.asc(), Report.id.asc())
    rows = db.scalars(stmt.options(selectinload(Report.predictions), selectinload(Report.decisions))
                      .order_by(*order).offset(offset).limit(limit)).all()
    return {"total": total, "items": [report_out(r) for r in rows]}


@router.post("/reports/{report_id}/decision")
def decide(report_id: int, body: DecisionIn, db: Session = Depends(get_db), user: User = Depends(require("triager"))):
    """Record the triager's severity for a report (accept or change the model's); stored as feedback."""
    r = db.get(Report, report_id)
    if r is None:
        raise HTTPException(404, "no such report")
    level = body.level if body.level is not None else (LEVELS.index(body.severity) if body.severity else None)
    if level is None:
        raise HTTPException(422, "give level (0-2) or severity (low, medium, high)")
    pred = r.predictions[-1] if r.predictions else None
    d = Decision(report_id=r.id, triager_id=user.id, level=level, comment=body.comment,
                 agreed_with_model=bool(pred is not None and pred.level == level))
    db.add(d)
    r.status = "triaged"
    audit(db, user, "decision", "report", r.id, level=LEVELS[level], agreed=d.agreed_with_model,
          predicted=None if pred is None else LEVELS[pred.level])
    db.commit(); db.refresh(r)
    return report_out(r, detail=True)


@router.post("/reports/{report_id}/reopen")
def reopen(report_id: int, db: Session = Depends(get_db), user: User = Depends(require("triager"))):
    """Put a triaged report back in the queue."""
    r = db.get(Report, report_id)
    if r is None:
        raise HTTPException(404, "no such report")
    r.status = "new"
    audit(db, user, "report_reopened", "report", r.id); db.commit(); db.refresh(r)
    return report_out(r, detail=True)
