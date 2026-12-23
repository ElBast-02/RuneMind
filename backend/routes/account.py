import hashlib
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import BoundedSemaphore
from urllib.parse import urlsplit

from flask import Blueprint, abort, current_app, jsonify, render_template, request, session
from flask_login import current_user, login_required
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from .auth import EMAIL_PATTERN, password_error
from ..extensions import db
from ..models import Character, User
from ..models.account import Activity, PasswordReset
from ..models.verification import VerificationChallenge
from ..security import csrf_required, rate_limited
from ..services import verification
from ..services.activity import EVENT_LABELS, record
from ..services.login_sessions import revoke_all, revoke_others
from ..services.email import DeliveryError, delivery_ready, send_email_changed, send_reset

bp = Blueprint("account", __name__)
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")
RESET_MESSAGE = "If that address is eligible and email delivery succeeds, you will receive a reset link."
WORKERS = ThreadPoolExecutor(max_workers=2, thread_name_prefix="runemind-reset")
RESET_SLOTS = BoundedSemaphore(16)


def json_object():
    value = request.get_json(silent=True)
    return value if isinstance(value, dict) else {}


def locked_user(user_id):
    return db.session.scalar(select(User).where(User.id == user_id).with_for_update()
                             .execution_options(populate_existing=True))


def reset_origin():
    value = current_app.config["PUBLIC_BASE_URL"]
    if not value:
        return None
    try:
        origin = urlsplit(value)
    except ValueError:
        return None
    loopback = origin.hostname in {"localhost", "127.0.0.1", "::1"}
    if origin.username or origin.password or origin.query or origin.fragment or origin.path not in {"", "/"}:
        return None
    if origin.hostname and (origin.scheme == "https" or (origin.scheme == "http" and loopback)):
        return value.rstrip("/")
    return None


def deliver_reset(email, base):
    matches = db.session.scalars(
        select(User).where(func.lower(User.email) == email).order_by(User.id).limit(2).with_for_update()
    ).all()
    # Previously imported emails may differ only in case. Never guess ownership.
    if len(matches) != 1:
        record("reset_request", success=False)
        db.session.commit()
        return
    user = matches[0]
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    ttl = current_app.config["RESET_TOKEN_SECONDS"]
    reset = db.session.get(PasswordReset, user.id)
    if reset is None:
        reset = PasswordReset(user_id=user.id)
        db.session.add(reset)
    reset.digest = digest
    reset.expires_at = int(time.time()) + ttl
    try:
        send_reset(user.email, base + "/reset-password#token=" + token, ttl)
    except DeliveryError:
        user_id = user.id
        db.session.rollback()
        record("reset_request", subject=user_id, success=False)
    else:
        record("reset_request", subject=user.id)
    db.session.commit()


def reset_job(app, email, base):
    try:
        with app.app_context():
            deliver_reset(email, base)
    except Exception:
        # Exceptions can carry transport data. Keep log output free of delivery details.
        app.logger.error("Password reset job failed.")
    finally:
        RESET_SLOTS.release()


@bp.get("/forgot-password")
def forgot_page():
    return render_template("forgot-password.html")


@bp.get("/reset-password")
def reset_page():
    return render_template("password-form.html", reset=True)


@bp.post("/api/password-reset/request")
@csrf_required
@rate_limited(8, 300)
def request_reset():
    email = json_object().get("email")
    email = email.strip().lower() if isinstance(email, str) else ""
    if len(email) > 120 or not EMAIL_PATTERN.fullmatch(email):
        return jsonify(error="Enter a valid email address."), 400
    base = reset_origin()
    if not base or not delivery_ready():
        record("reset_request", success=False)
        db.session.commit()
        return jsonify(error="Password recovery email is unavailable right now."), 503
    if current_app.testing:
        deliver_reset(email, base)
    elif RESET_SLOTS.acquire(blocking=False):
        WORKERS.submit(reset_job, current_app._get_current_object(), email, base)
    else:
        return jsonify(error="Password recovery is busy. Try again shortly."), 503
    return jsonify(message=RESET_MESSAGE), 202


def set_new_password(user, password, event):
    user.set_password(password)
    user.session_version += 1
    revoke_all(user.id)
    reset = db.session.get(PasswordReset, user.id)
    if reset is not None:
        db.session.delete(reset)
    record(event, actor=user.id)
    db.session.commit()
    session.clear()


@bp.post("/api/password-reset/complete")
@csrf_required
@rate_limited(15, 300)
def reset_password():
    data = json_object()
    token = data.get("token")
    if not isinstance(token, str) or not TOKEN_PATTERN.fullmatch(token):
        return jsonify(error="This reset link is invalid or expired."), 400
    digest = hashlib.sha256(token.encode()).hexdigest()
    user_id = db.session.scalar(select(PasswordReset.user_id).where(PasswordReset.digest == digest))
    user = locked_user(user_id) if user_id is not None else None
    reset = db.session.get(PasswordReset, user.id) if user else None
    if not reset or not secrets.compare_digest(reset.digest, digest) or reset.expires_at <= int(time.time()):
        return jsonify(error="This reset link is invalid or expired."), 400
    validation = password_error(data.get("password"), data.get("confirm_password"))
    if validation:
        return jsonify(error=validation[0], field=validation[1]), 400
    consumed = db.session.execute(delete(PasswordReset).where(
        PasswordReset.user_id == user.id,
        PasswordReset.digest == digest,
        PasswordReset.expires_at > int(time.time()),
    ))
    if consumed.rowcount != 1:
        db.session.rollback()
        return jsonify(error="This reset link is invalid or expired."), 400
    set_new_password(user, data["password"], "reset_complete")
    return jsonify(message="Password reset. Sign in with your new password.")


@bp.get("/profile")
@login_required
def profile_page():
    return render_template("profile.html")


@bp.get("/settings")
@login_required
def settings_page():
    return render_template("password-form.html", reset=False)


@bp.post("/api/settings/password")
@login_required
@csrf_required
@rate_limited(10, 300)
def change_password():
    data = json_object()
    validation = password_error(data.get("password"), data.get("confirm_password"))
    if validation:
        return jsonify(error=validation[0], field=validation[1]), 400
    user = locked_user(current_user.id)
    previous = data.get("current_password")
    if not isinstance(previous, str) or not user.check_password(previous):
        record("password_change", actor=user.id, success=False)
        db.session.commit()
        return jsonify(error="Current password is incorrect.", field="current_password"), 400
    set_new_password(user, data["password"], "password_change")
    return jsonify(message="Password changed. Sign in with your new password.")


@bp.post("/api/settings/username")
@login_required
@csrf_required
@rate_limited(10, 300)
def update_username():
    data = json_object()
    name = data.get("username")
    name = name.strip() if isinstance(name, str) else ""
    if not name or len(name) > 50:
        return jsonify(error="Choose a username of 1 to 50 characters.", field="username"), 400
    user = locked_user(current_user.id)
    if user.username == name:
        return jsonify(message="Your username is already set to this value.")
    user.username = name
    record("profile_update", actor=user.id)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="This username is already registered.", field="username"), 409
    return jsonify(message="Username updated.")


def new_email(data):
    email = data.get("email")
    email = email.strip().lower() if isinstance(email, str) else ""
    return email if len(email) <= 120 and EMAIL_PATTERN.fullmatch(email) else None


@bp.post("/api/settings/email")
@login_required
@csrf_required
@rate_limited(8, 300)
def request_email_change():
    """Step 1: check the password and send a code to the new address. The account does not change yet."""
    data = json_object()
    email = new_email(data)
    if email is None:
        return jsonify(error="Enter a valid email address.", field="email"), 400
    user = locked_user(current_user.id)
    password = data.get("current_password")
    if not isinstance(password, str) or not user.check_password(password):
        record("email_change", actor=user.id, success=False)
        db.session.commit()
        return jsonify(error="Current password is incorrect.", field="current_password"), 400
    # An older account may confirm the address it already has.
    if email == user.email.lower() and user.verification_status == "verified":
        return jsonify(error="This is already your verified email.", field="email"), 400
    if db.session.scalar(select(User.id).where(func.lower(User.email) == email, User.id != user.id)):
        return jsonify(error="This email address is already registered.", field="email"), 409
    try:
        verification.issue_code(user, email, db.session.get(VerificationChallenge, user.id))
        db.session.commit()
    except DeliveryError:
        db.session.rollback()
        return jsonify(error="Email delivery is unavailable. Please try again later."), 503
    return jsonify(message=f"We sent a code to {email}. It expires in five minutes.")


@bp.post("/api/settings/email/confirm")
@login_required
@csrf_required
@rate_limited(30, 300)
def confirm_email_change():
    """Step 2: the right code proves that the player can read mail at the new address."""
    data = json_object()
    email = new_email(data)
    code = data.get("code")
    if email is None or not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code):
        return jsonify(error="Enter the six-digit code from the email."), 400
    user = locked_user(current_user.id)
    challenge = db.session.get(VerificationChallenge, user.id)
    error = verification.check_code(challenge, email, code)
    if error:
        record("email_change", actor=user.id, success=False)
        db.session.commit()
        return jsonify(error=error[0]), error[1]

    old_email = user.email
    db.session.delete(challenge)
    # A reset link sent to the old address must not open the account any more.
    db.session.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))
    revoke_others(user.id)
    record("email_change", actor=user.id)
    user.email = email
    user.verification_status = "verified"
    try:
        db.session.commit()
    except IntegrityError:
        # Someone registered this address after the code was sent.
        db.session.rollback()
        return jsonify(error="This email address is already registered."), 409
    if old_email.lower() != email:
        try:
            send_email_changed(old_email)
        except DeliveryError:
            # The change is already saved. A lost notice must not undo it.
            current_app.logger.warning("Email change notice was not delivered.")
    return jsonify(message="Email changed.")


@bp.post("/api/settings/sign-out-everywhere")
@login_required
@csrf_required
def sign_out_everywhere():
    record("logout_all", actor=current_user.id)
    # Each signed-in device has one row. Without its row, a device has to sign in again.
    revoke_all(current_user.id)
    db.session.commit()
    session.clear()
    return jsonify(message="Signed out of all devices.")


def activity_context(admin):
    kind = request.args.get("event", "")
    search = request.args.get("q", "").strip()[:50]
    status = request.args.get("status", "")
    labels = EVENT_LABELS if admin else {
        key: label for key, label in EVENT_LABELS.items() if not key.startswith("admin_")
    }
    statement = select(Activity)
    if not admin:
        statement = statement.where(Activity.subject_id == current_user.id, Activity.event_type.in_(labels))
    if kind in labels:
        statement = statement.where(Activity.event_type == kind)
    else:
        kind = ""
    if admin and search:
        statement = statement.join(User, Activity.subject_id == User.id).where(User.username.icontains(search, autoescape=True))
    if status in {"success", "failure"}:
        statement = statement.where(Activity.success == (status == "success"))
    page = db.paginate(statement.order_by(
        Activity.created_at.desc(), Activity.id.desc(),
    ), per_page=20, error_out=False)
    subjects = {event.subject_id for event in page.items if event.subject_id is not None}
    names = dict(db.session.execute(select(User.id, User.username).where(User.id.in_(subjects))).all()) if admin else {}
    return dict(history=page, names=names, labels=labels, kind=kind, search=search, status=status, admin=admin)


@bp.get("/activity")
@login_required
def my_activity():
    return render_template("activity.html", **activity_context(False))


@bp.get("/admin")
@login_required
def admin_dashboard():
    if current_user.role != "admin":
        abort(403)
    registrations = db.session.execute(select(User.username, User.created_at)
                                       .where(User.created_at.is_not(None))
                                       .order_by(User.created_at.desc(), User.id.desc()).limit(5)).all()
    return render_template("activity.html", registrations=registrations,
                           user_total=User.query.count(), character_total=Character.query.count(),
                           **activity_context(True))


@bp.app_template_filter("utc_time")
def utc_time(value):
    if not isinstance(value, datetime):
        return "Not recorded"
    return value.replace(tzinfo=value.tzinfo or timezone.utc).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
