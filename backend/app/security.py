"""Security basics: password hashing, session tokens, current-user dependency.

- Passwords: bcrypt (cost 12), never stored or logged in plain text.
- Sessions: signed JWT (HS256, SECRET_KEY) in an httpOnly, SameSite=Lax
  cookie. A Bearer header is also accepted for scripts and curl.
- Login attempts: 5 failures per email lock it for 5 minutes (in-memory;
  fine for one process, move to the database/Redis before scaling).
"""

import os
import time
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, Request
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app import models
from app.database import get_db

COOKIE_NAME = "wexlo_session"
TOKEN_TTL = timedelta(days=7)
ALGORITHM = "HS256"
MAX_FAILURES = 5
LOCKOUT_SECONDS = 300
_DEFAULT_KEY = "change-me-to-a-long-random-string"


def secret_key() -> str:
    key = os.getenv("SECRET_KEY", "")
    if not key or key == _DEFAULT_KEY or len(key) < 32:
        raise HTTPException(status_code=500, detail="Server misconfigured: set a SECRET_KEY of 32+ characters in backend/.env")
    return key


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=int(os.getenv("BCRYPT_ROUNDS", "12")))).decode()


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user_id), "iat": now, "exp": now + TOKEN_TTL}, secret_key(), algorithm=ALGORITHM)


def _token_from(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get(COOKIE_NAME)


def current_user(request: Request, db: Session = Depends(get_db)) -> models.User:
    token = _token_from(request)
    if not token:
        raise HTTPException(status_code=401, detail="Not signed in")
    try:
        payload = jwt.decode(token, secret_key(), algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Session expired, please sign in again")
    user = db.get(models.User, user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Not signed in")
    return user


# --- brute-force protection --------------------------------------------------
_failures: dict[str, list[float]] = {}


def check_not_locked(email: str) -> None:
    now = time.monotonic()
    recent = [t for t in _failures.get(email, []) if now - t < LOCKOUT_SECONDS]
    _failures[email] = recent
    if len(recent) >= MAX_FAILURES:
        raise HTTPException(status_code=429, detail="Too many attempts. Try again in a few minutes.")


def record_failure(email: str) -> None:
    _failures.setdefault(email, []).append(time.monotonic())


def clear_failures(email: str) -> None:
    _failures.pop(email, None)
