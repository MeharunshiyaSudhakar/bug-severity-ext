"""Password hashing (salted PBKDF2-SHA256), signed access tokens (JWT, HS256) and role checks."""
from __future__ import annotations
import base64, hashlib, hmac, os
from datetime import datetime, timedelta, timezone
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from .config import settings
from .db import get_db
from .models import ROLES, User

ITERATIONS = 240_000


class LoginLimiter:
    """Slows down password guessing: after `max_failures` failed sign-ins for one e-mail address (or from one client
    address) within `window` seconds, further attempts are refused with 429 until the window passes."""

    def __init__(self, max_failures: int = 5, window: float = 900):
        import threading
        self.max, self.window, self.fails, self.lock = max_failures, window, {}, threading.Lock()

    def _recent(self, key, now):
        return [t for t in self.fails.get(key, []) if now - t < self.window]

    def retry_after(self, *keys) -> int:
        import time
        now = time.time()
        with self.lock:
            waits = [int(self.window - (now - r[0])) + 1 for k in keys if len(r := self._recent(k, now)) >= self.max]
        return max(waits, default=0)

    def failed(self, *keys):
        import time
        now = time.time()
        with self.lock:
            for k in keys:
                self.fails[k] = self._recent(k, now) + [now]

    def succeeded(self, *keys):
        with self.lock:
            for k in keys:
                self.fails.pop(k, None)


_window = float(os.environ.get("TRIAGE_LOGIN_WINDOW_SECONDS", "900"))
email_limiter = LoginLimiter(int(os.environ.get("TRIAGE_LOGIN_MAX_FAILURES", "5")), _window)       # per account
ip_limiter = LoginLimiter(int(os.environ.get("TRIAGE_LOGIN_MAX_FAILURES_IP", "20")), _window)     # per client address
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, it, salt, dk = stored.split("$")
        new = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt), int(it))
        return algo == "pbkdf2_sha256" and hmac.compare_digest(new, base64.b64decode(dk))
    except Exception:
        return False


def check_password_rules(password: str):
    if len(password) < 8 or password.isalpha() or password.isdigit():
        raise HTTPException(400, "password must have at least 8 characters, with letters and digits")


def create_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=settings.token_hours)
    return jwt.encode({"sub": str(user.id), "role": user.role, "exp": exp}, settings.secret_key, algorithm="HS256")


def current_user(token: str | None = Depends(oauth2), db: Session = Depends(get_db)) -> User:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not signed in", headers={"WWW-Authenticate": "Bearer"})
    try:
        data = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, int(data["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "account not active")
    return user


def require(*roles: str):
    """Dependency: the signed-in user must have one of these roles (admin always passes)."""
    for r in roles:
        assert r in ROLES, r

    def dep(user: User = Depends(current_user)) -> User:
        if user.role != "admin" and user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"needs role: {' or '.join(roles)}")
        return user
    dep.roles = roles                     # read by scripts/make_docs.py for the API reference
    return dep
