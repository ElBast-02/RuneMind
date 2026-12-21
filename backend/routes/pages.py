from collections import Counter

from flask import Blueprint, abort, jsonify, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required
from sqlalchemy import select

from ..extensions import db
from ..models import (
    CHARACTER_ATTRIBUTES,
    Character,
    User,
)
from ..models.character import (
    CHARACTER_LIMIT, MAX_LEVEL, STARTING_CLASSES, ActiveCharacter, stat_budget_error,
)
from ..models.boss import BossEncounter
from ..models.verification import VerificationChallenge
from ..models.equipment import SLOTS, Build
from .bosses import visible_bosses
from .equipment import assigned_rows, feature_access, visible_sources
from ..security import wants_html
from ..services.boss_progress import progress_by_boss, progress_totals
from ..services.verification import RESEND_DELAY, now

bp = Blueprint("pages", __name__)


@bp.get("/")
def home():
    if wants_html():
        return redirect(url_for("pages.dashboard" if current_user.is_authenticated else "pages.login_page"))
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


@bp.get("/verify-email")
def verify_page():
    user = db.session.get(User, session["pending_verification"]) if "pending_verification" in session else None
    if user is None or user.verification_status != "pending":
        return redirect(url_for("pages.login_page"))
    challenge = db.session.get(VerificationChallenge, user.id)
    cooldown = max(0, challenge.issued_at + RESEND_DELAY - now()) if challenge else 0
    return render_template("verify.html", cooldown=cooldown), 200, {"Cache-Control": "no-store"}


@bp.get("/dashboard")
@login_required
def dashboard():
    context = character_context()
    grouped = {character.id: [] for character in context["characters"]}
    if grouped and feature_access()["equipment_available"]:
        for build in Build.query.filter(Build.character_id.in_(grouped)).order_by(Build.position).all():
            grouped[build.character_id].append(build)
    return render_template("dashboard.html", build_overview=grouped,
                           boss_overview=boss_overview(context["characters"]), **context)


def boss_overview(characters):
    """Boss totals for every character, so switching the active one needs no reload."""
    if not characters or not feature_access()["equipment_available"]:
        return {}
    boss_ids = [boss.id for boss in visible_bosses()]
    records = {character.id: [] for character in characters}
    for fight in db.session.scalars(select(BossEncounter).where(BossEncounter.character_id.in_(records))):
        records[fight.character_id].append(fight)
    return {character_id: progress_totals(progress_by_boss(boss_ids, rows)) for character_id, rows in records.items()}


def character_context():
    characters = Character.query.filter_by(user_id=current_user.id).order_by(Character.id).all()
    roster = {character.id: character for character in characters}
    preference = db.session.get(ActiveCharacter, current_user.id)
    active = roster.get(preference.character_id) if preference else None
    requested = roster.get(request.args.get("selected", type=int))
    selected = requested or active or (characters[0] if characters else None)
    counts = Counter(character.name for character in characters)
    labels = {
        character.id: f"Roster slot {index}"
        for index, character in enumerate(characters, 1)
        if counts[character.name] > 1
    }
    budget_warning = None
    if selected and selected.starting_class in STARTING_CLASSES and selected.level is not None:
        budget_warning = stat_budget_error(
            selected.starting_class, selected.level,
            {attribute: getattr(selected, attribute) for attribute in CHARACTER_ATTRIBUTES},
        )
    return dict(
        characters=characters,
        selected=selected,
        active=active,
        labels=labels,
        budget_warning=budget_warning,
        limit=CHARACTER_LIMIT,
        attributes=CHARACTER_ATTRIBUTES,
        classes=STARTING_CLASSES,
        max_level=MAX_LEVEL,
    )


def equipment_summary(character):
    """The items of the character's first build, in the four rows that the Characters page shows."""
    build = db.session.scalar(select(Build).where(Build.character_id == character.id).order_by(Build.position))
    if build is None:
        return None
    sources = visible_sources()
    worn = {fitted.slot: item for fitted, item in assigned_rows([build.id]) if item.source_revision in sources}
    rows = [{"label": label, "item": worn.get(slot), "text": worn[slot].name if slot in worn else "Empty"}
            for slot, label in (("right_1", "Right hand"), ("left_1", "Left hand"))]
    for group in ("Armor", "Talismans"):
        items = [worn[slot] for slot in SLOTS[group] if slot in worn]
        rows.append({"label": group, "item": items[0] if items else None, "text": f"{len(items)} equipped"})
    return {"build": build, "rows": rows}


@bp.get("/characters")
@login_required
def characters_page():
    context = character_context()
    shown = context["selected"] and feature_access()["equipment_available"]
    return render_template("characters.html", summary=equipment_summary(context["selected"]) if shown else None, **context)


@bp.get("/characters/new")
@login_required
def create_character_page():
    return render_template("character-create.html", **character_context())

@bp.get("/characters/<int:character_id>/edit")
@login_required
def edit_character_page(character_id):
    context = character_context()
    character = next((item for item in context["characters"] if item.id == character_id), None)
    if character is None:
        abort(404)
    return render_template("character-create.html", editing=character, **context)


@bp.get("/about")
def about():
    return render_template("about.html")
