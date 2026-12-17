"""Admin: settings and the audit log."""
from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import AuditLog, User, audit
from ..security import require
from ..services import settings_store as S

router = APIRouter(prefix="/api", tags=["admin"])


class SettingIn(BaseModel):
    value: bool | int | float | str


@router.get("/settings")
def get_settings(db: Session = Depends(get_db), _=Depends(require("admin"))):
    """All settings with their values, defaults and descriptions."""
    return S.all_settings(db)


@router.put("/settings/{key}")
def put_setting(key: str, body: SettingIn, db: Session = Depends(get_db), admin: User = Depends(require("admin"))):
    """Change one setting. The value must have the setting's type and not be negative; drift_period is month or quarter."""
    try:
        old = S.get(db, key)
        v = S.put(db, key, body.value)
    except KeyError:
        raise HTTPException(404, "no such setting")
    except (TypeError, ValueError) as e:
        raise HTTPException(422, f"bad value for {key}: {e}")
    audit(db, admin, "setting_changed", "setting", None, key=key, old=old, new=v); db.commit()
    return {"key": key, "value": v}


@router.get("/audit")
def audit_log(action: str | None = None, user_id: int | None = None, page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=500),
              db: Session = Depends(get_db), _=Depends(require("admin"))):
    """The audit log, newest first, with filters (action, user) and paging."""
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if user_id:
        stmt = stmt.where(AuditLog.user_id == user_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).offset((page - 1) * size).limit(size)).all()
    names = {u.id: u.email for u in db.scalars(select(User)).all()}
    actions = sorted(db.scalars(select(AuditLog.action).distinct()).all())
    return {"total": total, "actions": actions,
            "items": [{"id": a.id, "at": a.at, "user": names.get(a.user_id), "user_id": a.user_id, "action": a.action,
                       "entity": a.entity, "entity_id": a.entity_id, "details": a.details} for a in rows]}
