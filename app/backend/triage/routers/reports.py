from __future__ import annotations
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload
from ..db import get_db
from ..models import Prediction, Project, Report, User, audit
from ..schemas import ReportDetail, ReportIn, ReportOut, ReportPage
from ..security import current_user, require
from ..services import predictor

router = APIRouter(prefix="/api/reports", tags=["reports"])


def report_out(r: Report, detail: bool = False) -> dict:
    d = {c: getattr(r, c) for c in ("id", "project_id", "external_id", "title", "description", "component",
                                    "reporter_severity", "source", "status", "created_by", "filed_at", "created_at")}
    d["prediction"] = predictor.prediction_dict(r.predictions[-1] if r.predictions else None)
    last = r.decisions[-1] if r.decisions else None
    d["decision"] = None if last is None else {"level": last.level, "severity": ("low", "medium", "high")[last.level],
                                               "agreed_with_model": last.agreed_with_model, "triager_id": last.triager_id,
                                               "comment": last.comment, "created_at": last.created_at}
    if detail:
        d["predictions"] = [predictor.prediction_dict(p) for p in r.predictions]
        d["decisions"] = r.decisions
    return d


def store_reports(db: Session, project: Project, rows: list[dict], user: User, source: str) -> tuple[int, int, list[Report]]:
    """Insert rows (skipping external ids already in the project) and predict each one."""
    ext = [r["external_id"] for r in rows if r.get("external_id")]
    have = set(db.scalars(select(Report.external_id).where(Report.project_id == project.id,
                                                           Report.external_id.in_(ext)))) if ext else set()
    added, skipped, seen = [], 0, set()
    for r in rows:
        e = r.get("external_id")
        if e and (e in have or e in seen):
            skipped += 1; continue
        seen.add(e)
        rep = Report(project_id=project.id, external_id=e, title=r["title"], description=r.get("description", ""),
                     component=r.get("component", ""), reporter_severity=r.get("reporter_severity", ""),
                     source=source, created_by=user.id, filed_at=r.get("filed_at") or datetime.now(timezone.utc))
        db.add(rep); added.append(rep)
    db.flush()
    if added:
        predictor.predict_and_store_many(db, added)
    return len(added), skipped, added


@router.post("", response_model=ReportDetail, status_code=201)
def submit(body: ReportIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Submit one report; it is predicted at once with the active model."""
    project = db.get(Project, body.project_id)
    if project is None:
        raise HTTPException(404, "no such project")
    row = body.model_dump(exclude={"project_id"}); row["reporter_severity"] = row["reporter_severity"].strip().lower()
    try:
        _, _, added = store_reports(db, project, [row], user, "form")
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    audit(db, user, "report_submitted", "report", added[0].id); db.commit()
    db.refresh(added[0])
    return report_out(added[0], detail=True)


@router.get("", response_model=ReportPage)
def list_reports(project_id: int | None = None, status: str | None = Query(None, pattern="^(new|triaged)$"),
                 level: int | None = Query(None, ge=0, le=2), flagged: bool | None = None, q: str | None = None,
                 page: int = Query(1, ge=1), size: int = Query(25, ge=1, le=200),
                 db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Reports with filters (project, status, predicted level, second-look flag, text) and paging. Reporters see only their own."""
    latest = select(Prediction.report_id, func.max(Prediction.id).label("pid")).group_by(Prediction.report_id).subquery()
    stmt = select(Report).outerjoin(latest, latest.c.report_id == Report.id).outerjoin(Prediction, Prediction.id == latest.c.pid)
    if user.role == "reporter":
        stmt = stmt.where(Report.created_by == user.id)
    if project_id:
        stmt = stmt.where(Report.project_id == project_id)
    if status:
        stmt = stmt.where(Report.status == status)
    if level is not None:
        stmt = stmt.where(Prediction.level == level)
    if flagged is not None:
        stmt = stmt.where(Prediction.second_look == flagged)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Report.title.ilike(like), Report.description.ilike(like), Report.external_id == q.strip()))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.options(selectinload(Report.predictions)).order_by(Report.id.desc())
                      .offset((page - 1) * size).limit(size)).all()
    return {"total": total, "items": [report_out(r) for r in rows]}


@router.get("/{report_id}", response_model=ReportDetail)
def get_report(report_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """One report with all its predictions and triager decisions."""
    r = db.get(Report, report_id)
    if r is None or (user.role == "reporter" and r.created_by != user.id):
        raise HTTPException(404, "no such report")
    return report_out(r, detail=True)


@router.post("/{report_id}/predict", response_model=ReportDetail)
def repredict(report_id: int, db: Session = Depends(get_db), user: User = Depends(require("triager"))):
    """Predict the report again with the active model (e.g. after a new model was activated)."""
    r = db.get(Report, report_id)
    if r is None:
        raise HTTPException(404, "no such report")
    try:
        predictor.predict_and_store(db, r)
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    audit(db, user, "report_repredicted", "report", r.id); db.commit(); db.refresh(r)
    return report_out(r, detail=True)
