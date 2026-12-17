from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import User, audit
from ..schemas import UserCreate, UserOut, UserUpdate
from ..security import check_password_rules, hash_password, require

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _=Depends(require("admin"))):
    """All users with their roles and active flag."""
    return db.scalars(select(User).order_by(User.id)).all()


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), admin=Depends(require("admin"))):
    """Create a user with a role (reporter, triager, admin)."""
    if db.scalar(select(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(409, "a user with this e-mail already exists")
    check_password_rules(body.password)
    u = User(email=body.email.lower(), name=body.name, role=body.role, password_hash=hash_password(body.password))
    db.add(u); db.flush()
    audit(db, admin, "user_created", "user", u.id, role=u.role); db.commit()
    return u


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, db: Session = Depends(get_db), admin=Depends(require("admin"))):
    """Change a user's name, role, active flag or password. Admins cannot demote or deactivate themselves."""
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "no such user")
    if u.id == admin.id and (body.role not in (None, "admin") or body.is_active is False):
        raise HTTPException(400, "you cannot remove your own admin role or deactivate yourself")
    changes = body.model_dump(exclude_none=True)
    if "password" in changes:
        check_password_rules(changes["password"])
        u.password_hash = hash_password(changes.pop("password"))
        changes["password"] = "changed"
    for k in ("name", "role", "is_active"):
        if k in changes:
            setattr(u, k, changes[k])
    audit(db, admin, "user_updated", "user", u.id, **changes); db.commit()
    return u
