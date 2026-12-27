import re
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request, session
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import User
from ..models.verification import VerificationChallenge
from ..security import csrf_required, csrf_token, rate_limited
from ..services import login_sessions, verification
from ..services.activity import record
from ..services.email import DeliveryError

bp = Blueprint("auth", __name__)
EMAIL_PATTERN = re.compile(r"[^\s@<>(),;:\\]+@[^\s@<>(),;:\\]+\.[^\s@<>(),;:\\]+")


def password_error(password, confirmation):
    if not isinstance(password, str) or not isinstance(confirmation, str) or password != confirmation:
        return "Passwords must match", "confirm_password"
    if not 8 <= len(password) <= 128 or not all(re.search(pattern, password) for pattern in (
        r"[A-Z]", r"[a-z]", r"[0-9]", r"[^\w\s]|_",
    )):
        return "Use 8 to 128 characters with uppercase, lowercase, a digit and a special character", "password"
    return None


def registration_conflicts(username, email):
    matches = User.query.filter((User.username == username) | (User.email == email)).all()
    errors = {}
    if any(user.username == username for user in matches):
        errors["username"] = "This username is already registered."
    if any(user.email == email for user in matches):
        errors["email"] = "This email address is already registered."
    return errors


@bp.get("/api/csrf")
def session_token():
    return jsonify(csrf_token=csrf_token()), 200, {"Cache-Control": "no-store"}


@bp.post("/api/register")
@csrf_required
@rate_limited(12, 300)
def register():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="A JSON object is required"), 400

    username, email, password, confirmation = (
        data.get(key) for key in ("username", "email", "password", "confirm_password")
    )
    if not all(isinstance(value, str) for value in (username, email, password, confirmation)):
        return jsonify(error="Username, email, password and confirmation are required"), 400

    username = username.strip()
    email = email.strip().lower()
    if not username or len(username) > 50:
        return jsonify(error="Choose a username of 1 to 50 characters", field="username"), 400
    if len(email) > 120 or not EMAIL_PATTERN.fullmatch(email):
        return jsonify(error="Invalid email address", field="email"), 400
    validation = password_error(password, confirmation)
    if validation:
        return jsonify(error=validation[0], field=validation[1]), 400

    duplicates = registration_conflicts(username, email)
    if duplicates:
        return jsonify(error="Username or email already registered", errors=duplicates), 409

    user = User(username=username, email=email, verification_status="pending",
                created_at=datetime.now(timezone.utc))
    user.set_password(password)
    try:
        db.session.add(user)
        db.session.flush()
        user_id = user.id
        verification.issue_code(user, user.email)
        record("registration", actor=user_id)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(
            error="Username or email already registered", errors=registration_conflicts(username, email)
        ), 409
    except DeliveryError:
        db.session.rollback()
        return jsonify(error="Email delivery is unavailable. Please try again later."), 503

    session["pending_verification"] = user_id
    return jsonify(
        message="Account created. Check your email for the verification code.",
        user_id=user_id,
        username=username,
        verification_required=True,
    ), 201


def pending_user():
    return db.session.scalar(
        select(User).where(User.id == session.get("pending_verification")).with_for_update()
    )


@bp.post("/api/verify-email")
@csrf_required
@rate_limited(30, 300)
def verify_email():
    data = request.get_json(silent=True)
    code = data.get("code") if isinstance(data, dict) else None
    if not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code):
        return jsonify(error="Enter a six-digit verification code"), 400

    user = pending_user()
    if user is None or user.verification_status != "pending":
        return jsonify(error="Sign in with your credentials to continue verification."), 400
    challenge = db.session.get(VerificationChallenge, user.id)
    error = verification.check_code(challenge, user.email, code)
    if error:
        record("verification", subject=user.id, success=False)
        db.session.commit()
        return jsonify(error=error[0]), error[1]

    user.verification_status = "verified"
    db.session.delete(challenge)
    record("verification", actor=user.id)
    db.session.commit()
    session.pop("pending_verification", None)
    return jsonify(message="Email verified. You can now sign in."), 200


@bp.post("/api/resend-verification")
@csrf_required
@rate_limited(12, 300)
def resend_verification():
    user = pending_user()
    if user is None or user.verification_status != "pending":
        return jsonify(error="Sign in with your credentials to continue verification."), 400
    challenge = db.session.get(VerificationChallenge, user.id)
    retry = challenge.issued_at + verification.RESEND_DELAY - verification.now() if challenge else 0
    if retry > 0:
        return jsonify(error="Wait before requesting another code."), 429, {"Retry-After": str(retry)}
    try:
        verification.issue_code(user, user.email, challenge)
        db.session.commit()
    except DeliveryError:
        db.session.rollback()
        return jsonify(error="Email delivery is unavailable. Please try again later."), 503
    return jsonify(message="A new code was sent.", resend_after=verification.RESEND_DELAY), 200


@bp.post("/api/login")
@csrf_required
@rate_limited(20, 300)
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="A JSON object is required"), 400

    username = data.get("username")
    email = data.get("email")
    identifier = username if username is not None else email
    password = data.get("password")
    if not isinstance(identifier, str) or not identifier.strip() or not isinstance(password, str) or not password:
        return jsonify(error="Username or email and password are required"), 400

    identifier = identifier.strip()
    user = User.query.filter_by(username=identifier).with_for_update().first() if username is not None else None
    if user is None:
        user = User.query.filter_by(email=identifier.lower()).with_for_update().first()

    if user is None or not user.check_password(password):
        record("login", subject=user.id if user else None, success=False)
        db.session.commit()
        return jsonify(error="Invalid username, email or password"), 401
    if user.verification_status == "pending":
        session["pending_verification"] = user.id
        record("login", subject=user.id, success=False)
        db.session.commit()
        return jsonify(error="Verify your email before signing in.", verification_required=True), 403

    login_sessions.start(user.id, data.get("remember") is True)
    login_user(user)
    record("login", actor=user.id)
    db.session.commit()
    return jsonify(message="Logged in successfully", user_id=user.id, username=user.username), 200


@bp.get("/api/profile")
@login_required
def profile():
    return jsonify(user_id=current_user.id, username=current_user.username, email=current_user.email), 200


@bp.post("/api/logout")
@login_required
@csrf_required
def logout():
    record("logout", actor=current_user.id)
    login_sessions.revoke()
    db.session.commit()
    logout_user()
    session.clear()
    return jsonify(message="Logged out successfully"), 200
