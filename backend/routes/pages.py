from flask import Blueprint, jsonify, render_template
from flask_login import current_user, login_required

from ..models import CHARACTER_ATTRIBUTES, DEFAULT_ATTRIBUTE, REQUIRED_ATTRIBUTES

bp = Blueprint("pages", __name__)


@bp.get("/")
def home():
    return jsonify({
        "project": "RuneMind",
        "message": "Welcome to RuneMind!",
        "status": "running"
    })


@bp.get("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "service": "RuneMind Backend"
    })


@bp.get("/login")
def login_page():
    return render_template("login.html")


@bp.get("/register")
def register_page():
    return render_template("register.html")


@bp.get("/dashboard")
@login_required
def dashboard():
    return render_template(
        "dashboard.html",
        username=current_user.username
    )


@bp.get("/characters")
@login_required
def characters_page():
    return render_template(
        "characters.html",
        attributes=CHARACTER_ATTRIBUTES,
        required_attributes=REQUIRED_ATTRIBUTES,
        default_attribute=DEFAULT_ATTRIBUTE,
    )
