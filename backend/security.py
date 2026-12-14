import hmac
import secrets
import time
from functools import wraps

from flask import current_app, jsonify, request, session
from sqlalchemy import case, or_
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .extensions import db
from .models.verification import AuthRateLimit


def wants_html():
    return any(
        mime == "text/html" and quality > 0 and quality >= request.accept_mimetypes["application/json"]
        for mime, quality in request.accept_mimetypes
    )


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def csrf_required(view):
    @wraps(view)
    def protected(*args, **kwargs):
        supplied = request.headers.get("X-CSRF-Token") or request.form.get("_csrf", "")
        expected = session.get("_csrf")
        if not expected or not hmac.compare_digest(expected.encode(), supplied.encode()):
            return jsonify(error="Invalid session token. Refresh the page and try again."), 400
        return view(*args, **kwargs)

    return protected


def rate_limited(limit, seconds):
    def decorate(view):
        @wraps(view)
        def limited(*args, **kwargs):
            key = hmac.digest(
                current_app.secret_key.encode(),
                f"rate:{view.__name__}:{request.remote_addr}".encode(),
                "sha256",
            ).hex()
            now = int(time.time())
            table = AuthRateLimit.__table__
            with db.engine.begin() as conn:
                insert = postgres_insert if conn.dialect.name == "postgresql" else sqlite_insert
                expired = table.c.expires_at <= now
                statement = insert(table).values(key=key, expires_at=now + seconds, count=1)
                statement = statement.on_conflict_do_update(
                    index_elements=[table.c.key],
                    set_={
                        "count": case((expired, 1), else_=table.c.count + 1),
                        "expires_at": case((expired, now + seconds), else_=table.c.expires_at),
                    },
                    where=or_(expired, table.c.count < limit),
                ).returning(table.c.expires_at)
                accepted = conn.execute(statement).scalar_one_or_none()
                if accepted is None:
                    expires = conn.execute(
                        table.select().with_only_columns(table.c.expires_at).where(table.c.key == key)
                    ).scalar_one()
            if accepted is None:
                return jsonify(error="Too many requests. Try again shortly."), 429, {
                    "Retry-After": str(max(1, expires - now))
                }
            return view(*args, **kwargs)

        return limited

    return decorate
