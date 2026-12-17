from __future__ import annotations
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..config import settings
from ..db import get_db
from ..models import ImportJob, Project, User, audit
from ..schemas import BugzillaImportIn, GithubImportIn, ImportJobOut
from ..security import require
from ..services import importers
from .reports import store_reports

router = APIRouter(prefix="/api/imports", tags=["imports"])
FETCH = {"fn": importers.http_fetch}          # replaced in tests


def _project(db, pid) -> Project:
    p = db.get(Project, pid)
    if p is None:
        raise HTTPException(404, "no such project")
    return p


def _run(db: Session, user: User, project: Project, kind: str, params: dict, load) -> ImportJob:
    job = ImportJob(project_id=project.id, kind=kind, params=params, created_by=user.id)
    db.add(job); db.commit()
    try:
        rows = load()
        job.n_imported, job.n_skipped, _ = store_reports(db, project, rows, user, kind)
        job.status = "done"
    except (ValueError, RuntimeError) as e:
        db.rollback(); job = db.merge(job)
        job.status, job.error = "failed", str(e)[:2000]
    job.finished_at = datetime.now(timezone.utc)
    audit(db, user, f"import_{kind}", "import_job", job.id, status=job.status, imported=job.n_imported,
          skipped=job.n_skipped)
    db.commit()
    return job


@router.post("/csv", response_model=ImportJobOut, status_code=201)
async def import_csv(project_id: int = Form(...), file: UploadFile = File(...), db: Session = Depends(get_db),
                     user: User = Depends(require("triager"))):
    """Upload a CSV of reports (title, description, component, severity, external_id, created_at; up to 50 MB); duplicates are skipped."""
    p = _project(db, project_id)
    data = await file.read()
    if len(data) > 50 * 1024 * 1024:
        raise HTTPException(413, "file larger than 50 MB")
    return _run(db, user, p, "csv", {"file": file.filename, "bytes": len(data)}, lambda: importers.from_csv(data))


@router.post("/bugzilla", response_model=ImportJobOut, status_code=201)
def import_bugzilla(body: BugzillaImportIn, db: Session = Depends(get_db), user: User = Depends(require("triager"))):
    """Import reports from a Bugzilla REST server by product, component and date range."""
    p = _project(db, body.project_id)
    params = body.model_dump(mode="json", exclude={"project_id"})
    server = (p.source_config or {}).get("server") or settings.bugzilla_url      # per-project server (https only)
    return _run(db, user, p, "bugzilla", {**params, "server": server}, lambda: importers.from_bugzilla(
        server, body.product, body.since, body.until, body.component, body.limit, body.defects_only,
        fetch=FETCH["fn"]))


@router.post("/github", response_model=ImportJobOut, status_code=201)
def import_github(body: GithubImportIn, db: Session = Depends(get_db), user: User = Depends(require("triager"))):
    """Import issues from a GitHub repository; a token may be given for one request and is never stored."""
    p = _project(db, body.project_id)
    params = body.model_dump(mode="json", exclude={"project_id", "token"})      # the token is never stored
    params["used_token"] = bool(body.token)
    return _run(db, user, p, "github", params, lambda: importers.from_github(
        settings.github_api, body.repo, body.since, body.state, body.limit, body.token, fetch=FETCH["fn"]))


@router.get("", response_model=list[ImportJobOut])
def list_jobs(db: Session = Depends(get_db), _=Depends(require("triager"))):
    """Import jobs with their counts and errors."""
    return db.scalars(select(ImportJob).order_by(ImportJob.id.desc()).limit(100)).all()
