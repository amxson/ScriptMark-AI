"""US-01: password sign-in with server-side sessions."""
import hashlib
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .db import get_db
from .models import AuthSession, User, now

router = APIRouter(prefix="/api/auth")
hasher = PasswordHasher()
COOKIE = "scriptmark_session"
_DUMMY = hasher.hash("not-a-real-password")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(scriptmark_session: str | None = Cookie(default=None), db: Session = Depends(get_db)) -> User:
    if scriptmark_session:
        row = db.get(AuthSession, _digest(scriptmark_session))
        if row and row.expires_at > now():
            return db.get(User, row.user_id)
    raise HTTPException(401, "Please sign in.")


class Login(BaseModel):
    email: str
    password: str


def _public(user: User):
    return {"id": user.id, "email": user.email, "name": user.name}


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=body.email.strip().lower()).first()
    bad = HTTPException(401, "Invalid email or password.")
    if user and user.locked_until and user.locked_until > now():
        raise HTTPException(429, "Too many failed attempts. Try again in 15 minutes.")
    try:
        hasher.verify(user.password_hash if user else _DUMMY, body.password)
        ok = user is not None
    except VerificationError:
        ok = False
    if not ok:
        if user:
            user.failed_logins += 1
            if user.failed_logins >= 5:
                user.locked_until, user.failed_logins = now() + timedelta(minutes=15), 0
            db.commit()
        raise bad
    user.failed_logins, user.locked_until = 0, None
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(token_hash=_digest(token), user_id=user.id, expires_at=now() + timedelta(hours=8)))
    db.commit()
    https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=https, max_age=8 * 3600)
    return _public(user)


@router.post("/logout")
def logout(response: Response, scriptmark_session: str | None = Cookie(default=None), db: Session = Depends(get_db)):
    if scriptmark_session:
        db.query(AuthSession).filter_by(token_hash=_digest(scriptmark_session)).delete()
        db.commit()
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return _public(user)
