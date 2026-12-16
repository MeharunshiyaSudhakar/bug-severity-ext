from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import User, audit
from ..schemas import LoginIn, PasswordChange, TokenOut, UserOut
from ..security import check_password_rules, create_token, current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _login(db: Session, email: str, password: str) -> TokenOut:
    user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if user is None or not verify_password(password, user.password_hash):
        audit(db, None, "login_failed", "user", details_email=email.strip().lower()); db.commit()
        raise HTTPException(401, "wrong e-mail or password")
    if not user.is_active:
        raise HTTPException(403, "this account is deactivated")
    audit(db, user, "login", "user", user.id); db.commit()
    return TokenOut(access_token=create_token(user), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    return _login(db, body.email, body.password)


@router.post("/token", response_model=TokenOut, include_in_schema=False)
def token(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """Same as /login, in the OAuth2 form shape (used by the API docs' Authorize button)."""
    return _login(db, form.username, form.password)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.post("/password", status_code=204)
def change_password(body: PasswordChange, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not verify_password(body.current, user.password_hash):
        raise HTTPException(400, "the current password is wrong")
    check_password_rules(body.new)
    u = db.get(User, user.id)
    u.password_hash = hash_password(body.new)
    audit(db, u, "password_changed", "user", u.id); db.commit()
