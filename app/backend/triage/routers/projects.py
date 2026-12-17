from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import Project, Report, audit
from ..schemas import ProjectIn, ProjectOut, ProjectUpdate
from ..security import current_user, require

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _out(db, p: Project) -> ProjectOut:
    n = db.scalar(select(func.count(Report.id)).where(Report.project_id == p.id)) or 0
    return ProjectOut.model_validate(p).model_copy(update={"n_reports": n})


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db), _=Depends(current_user)):
    """All projects with their data source settings."""
    return [_out(db, p) for p in db.scalars(select(Project).order_by(Project.id))]


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, db: Session = Depends(get_db), admin=Depends(require("admin"))):
    """Create a project (a product of a tracker) and its data source."""
    if db.scalar(select(Project).where(func.lower(Project.key) == body.key.lower())):
        raise HTTPException(409, "a project with this key already exists")
    p = Project(**body.model_dump())
    db.add(p); db.flush()
    audit(db, admin, "project_created", "project", p.id, key=p.key); db.commit()
    return _out(db, p)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, db: Session = Depends(get_db), _=Depends(current_user)):
    """One project."""
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(404, "no such project")
    return _out(db, p)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(project_id: int, body: ProjectUpdate, db: Session = Depends(get_db), admin=Depends(require("admin"))):
    """Change a project's name, tracker or data source settings."""
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(404, "no such project")
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(p, k, v)
    audit(db, admin, "project_updated", "project", p.id, **{k: v for k, v in changes.items()})
    db.commit(); db.refresh(p)
    return _out(db, p)
