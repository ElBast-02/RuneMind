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
    CHARACTER_LIMIT, MAX_LEVEL, MAX_RUNES, STARTING_CLASSES, ActiveCharacter, stat_budget_error,
)
from ..models.boss import BossAssessment, BossEncounter
from ..models.verification import VerificationChallenge
from ..models.equipment import SLOTS, Build, CatalogItem
from .equipment import active_character, assigned_rows, feature_access, visible_bosses, visible_sources
from ..security import wants_html
from ..services import build_insight, readiness
from ..services.boss_progress import progress_by_boss, progress_totals
from ..services.level_plan import SOFT_CAPS
from ..services.notices import build_problems, character_problems
from ..services.verification import RESEND_DELAY, now

bp = Blueprint("pages", __name__)
HOME_RATINGS = 5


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


def open_notices():
    """Problems of the signed-in player's active character and its builds, each with a link that fixes it."""
    if not current_user.is_authenticated:
        return []
    character = active_character()
    if character is None:
        return [{"text": "Choose or create an active character.", "url": url_for("pages.characters_page"), "action": "Open Characters"}]
    edit = url_for("pages.edit_character_page", character_id=character.id)
    notices = [{"text": text, "url": edit, "action": "Edit character"} for text in character_problems(character)]
    if not feature_access()["equipment_available"]:
        return notices
    builds = db.session.scalars(select(Build).where(Build.character_id == character.id).order_by(Build.position)).all()
    if not builds:
        return notices + [{"text": f"{character.name} has no build yet.", "url": url_for("equipment.landing"), "action": "Create a build"}]
    rows, sources = assigned_rows([build.id for build in builds]), visible_sources()
    for build in builds:
        mine = [(row, item) for row, item in rows if row.build_id == build.id]
        assigned = {row.slot: item for row, item in mine}
        levels = {row.slot: row.upgrade_level for row, _ in mine}
        notices += [{"text": text, "url": url_for("equipment.detail", build_id=build.id), "action": "Open build"}
                    for text in build_problems(character, build, assigned, levels, sources)]
    return notices


@bp.app_context_processor
def notice_context():
    # Templates call this function, so pages without the bell run no extra queries.
    return {"open_notices": open_notices}


@bp.get("/dashboard")
@login_required
def dashboard():
    context = character_context()
    grouped = {character.id: [] for character in context["characters"]}
    if grouped and feature_access()["equipment_available"]:
        for build in Build.query.filter(Build.character_id.in_(grouped)).order_by(Build.position).all():
            grouped[build.character_id].append(build)
    return render_template("dashboard.html", build_overview=grouped,
                           boss_overview=boss_overview(context["characters"]),
                           rating_overview=rating_overview(context["characters"]), **context)


def boss_overview(characters):
    """Boss totals for every character, so switching the active one needs no reload."""
    if not characters or not feature_access()["equipment_available"]:
        return {}
    boss_ids = [boss.id for boss in visible_bosses()]
    records = {character.id: [] for character in characters}
    for fight in db.session.scalars(select(BossEncounter).where(BossEncounter.character_id.in_(records))):
        records[fight.character_id].append(fight)
    return {character_id: progress_totals(progress_by_boss(boss_ids, rows)) for character_id, rows in records.items()}


def rating_overview(characters):
    """The latest readiness ratings of every character, newest first, each with its boss."""
    if not characters or not feature_access()["equipment_available"]:
        return {}
    boss_ids = [boss.id for boss in visible_bosses()]
    # A player has at most ten characters, so one small query for each stays simple and fast.
    return {character.id: db.session.execute(
        select(BossAssessment, CatalogItem).join(CatalogItem, CatalogItem.id == BossAssessment.boss_id).where(
            BossAssessment.character_id == character.id, BossAssessment.boss_id.in_(boss_ids),
        ).order_by(BossAssessment.id.desc()).limit(HOME_RATINGS)).all() for character in characters}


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
        max_runes=MAX_RUNES,
    )


def equipment_summary(character):
    """The first build of a character: its items in four rows, and its playstyle."""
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
    style = build_insight.playstyle(character, worn, sources, visible_bosses())
    return {"build": build, "rows": rows, "style": style}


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


@bp.get("/guides")
def guides():
    """The numbers come from the rules themselves, so this page always matches them."""
    return render_template(
        "guides.html",
        stages=[(name[0].upper() + name[1:], level, vigor, f"+{upgrade}") for _, name, level, vigor, upgrade in readiness.STAGES],
        ratings=[(readiness.WELL, f"{readiness.WELL_FROM} or more"), (readiness.REASONABLE, f"{readiness.REASONABLE_FROM} or more"),
                 (readiness.UNDER, f"Below {readiness.REASONABLE_FROM}")],
        status_bonus=round(readiness.STATUS_BONUS * 100), no_points_at=round(readiness.NO_POINTS_AT * 100), strong_from=round(build_insight.STRONG_FROM * 100),
        weak_up_to=round(build_insight.WEAK_UP_TO * 100), way_points=build_insight.WAY_POINTS,
        grade_limits=[(letter, f"{limit} or more") for limit, letter in build_insight.GRADES],
        soft_caps=[(name.title(), value) for name, value in SOFT_CAPS.items()],
    )
