"""Server-authoritative expiration and per-device sign-out."""

import hashlib
import secrets
import time

from flask import session
from sqlalchemy import delete

from ..extensions import db
from ..models.account import LoginSession

NORMAL_SECONDS = 12 * 60 * 60
REMEMBER_SECONDS = 30 * 24 * 60 * 60
SESSION_KEY = "_login_token"


def current_digest():
    token = session.get(SESSION_KEY)
    return hashlib.sha256(token.encode()).hexdigest() if isinstance(token, str) else None


def revoke():
    digest = current_digest()
    if digest:
        db.session.execute(delete(LoginSession).where(LoginSession.digest == digest))


def revoke_all(user_id):
    db.session.execute(delete(LoginSession).where(LoginSession.user_id == user_id))


def revoke_others(user_id):
    db.session.execute(delete(LoginSession).where(
        LoginSession.user_id == user_id, LoginSession.digest != current_digest(),
    ))


def start(user_id, remember):
    now = int(time.time())
    revoke()
    db.session.execute(delete(LoginSession).where(LoginSession.user_id == user_id, LoginSession.expires_at <= now))
    session.clear()
    session.permanent = remember
    session[SESSION_KEY] = secrets.token_urlsafe(32)
    db.session.add(LoginSession(digest=current_digest(), user_id=user_id,
                               expires_at=now + (REMEMBER_SECONDS if remember else NORMAL_SECONDS)))


def valid(user_id):
    digest = current_digest()
    login = db.session.get(LoginSession, digest) if digest else None
    return login is not None and login.user_id == user_id and login.expires_at > int(time.time())
