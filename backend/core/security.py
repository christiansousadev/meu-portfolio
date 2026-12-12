"""Short-lived JWT sessions with a shared revocation registry."""
import hashlib
import secrets
import sqlite3
import time
from contextlib import contextmanager

import jwt
from fastapi import HTTPException, Request

from core.config import settings

SESSION_COOKIE_NAME = "admin_session"


@contextmanager
def _sessions():
    path = settings.data_dir / "sessions.sqlite3"
    db = sqlite3.connect(path, timeout=10)
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize_sessions():
    with _sessions() as db:
        db.execute("CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, expiry INTEGER NOT NULL)")
        db.execute("CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expiry)")
        db.execute("DELETE FROM sessions WHERE expiry <= ?", (int(time.time()),))
    (settings.data_dir / "sessions.sqlite3").chmod(0o600)


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def create_access_token(subject: str) -> str:
    now = int(time.time())
    expiry = now + settings.jwt_expiration_minutes * 60
    session_id = secrets.token_urlsafe(32)
    with _sessions() as db:
        db.execute("DELETE FROM sessions WHERE expiry <= ?", (now,))
        db.execute("INSERT INTO sessions(id, expiry) VALUES (?, ?)", (_digest(session_id), expiry))
    return jwt.encode({"sub": subject, "iat": now, "exp": expiry, "jti": session_id},
                      settings.jwt_secret, algorithm=settings.jwt_algorithm)


def _claims(token):
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm],
                          options={"require": ["exp", "iat", "sub", "jti"]})
    except jwt.InvalidTokenError:
        return None


def revoke_session(token):
    claims = _claims(token) if token else None
    if claims:
        with _sessions() as db:
            db.execute("DELETE FROM sessions WHERE id = ?", (_digest(claims["jti"]),))


def verify_token(request: Request) -> str:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    claims = _claims(token) if token else None
    if claims and claims["sub"] == settings.admin_user:
        with _sessions() as db:
            found = db.execute("SELECT 1 FROM sessions WHERE id = ? AND expiry > ?",
                               (_digest(claims["jti"]), int(time.time()))).fetchone()
        if found:
            return claims["sub"]
    raise HTTPException(status_code=401, detail="Autenticação administrativa necessária.")
