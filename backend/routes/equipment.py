from dataclasses import replace

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user, login_required
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import Character
from ..models.character import ActiveCharacter
from ..models.equipment import (
    BUILD_LIMIT, CATEGORIES, SLOTS, SLOT_CATEGORIES, STATUS_TYPES, Build, CatalogItem, CatalogSource, EquipmentAssignment,
)
from ..security import csrf_required
from ..services.activity import record
from ..services.combat import Scenario, ScenarioError, compare_shortlist, with_attack
from ..services.build_advice import slot_advice, talisman_ideas
from ..services.build_insight import grades, playstyle, strong_and_weak
from ..services.level_plan import PLAN_LIMIT, plan_levels
from ..services.recommendations import hand_power, load_description, rank_replacements, weapon_attack
from ..services.equipment import SLOT_LABELS, analyzed_build, boss_comparison, requirements_for, upgrade_valid
from ..services.equipment_facts import equipment_load

bp = Blueprint("equipment", __name__, url_prefix="/equipment")


@bp.app_context_processor
def feature_access():
    admin = current_user.is_authenticated and current_user.role == "admin"
    preview = admin and current_app.config.get("EQUIPMENT_PREVIEW_ENABLED", False)
    published = current_app.config["EQUIPMENT_ENABLED"]
    return {"equipment_available": published or preview, "equipment_is_preview": preview and not published,
            "analysis_available": published or preview}


@bp.before_request
def check_availability():
    if not feature_access()["equipment_available"]:
        abort(404)


@bp.get("/pictures/<path:path>")
@login_required
def picture(path):
    """Send a real game picture. They exist only on the owner's computer, next to the private catalog."""
    if not current_app.config["RESEARCH_CATALOG_ENABLED"]:
        abort(404)
    return send_from_directory(current_app.config["PICTURE_FOLDER"], path)


def active_character():
    return db.session.scalar(select(Character).join(
        ActiveCharacter, ActiveCharacter.character_id == Character.id,
    ).where(ActiveCharacter.user_id == current_user.id, Character.user_id == current_user.id))


def owned_build(build_id, lock=False):
    if not 1 <= build_id <= 2147483647:
        abort(404)
    query = select(Build, Character).join(Character).where(Build.id == build_id, Character.user_id == current_user.id)
    if lock:
        query = query.with_for_update(of=Build)
    row = db.session.execute(query).one_or_none()
    if row is None:
        abort(404)
    return row


def visible_kinds():
    kinds = {"approved"}
    if current_app.config.get("CATALOG_TEST_FIXTURES"):
        kinds.add("fixture")
    if current_app.config.get("RESEARCH_CATALOG_ENABLED"):
        kinds.add("research")
    return kinds


def visible_source():
    return CatalogSource.availability.in_(visible_kinds())


def visible_bosses():
    return db.session.scalars(select(CatalogItem).join(CatalogSource).where(
        CatalogItem.category == "boss", visible_source(),
    ).order_by(CatalogItem.name, CatalogItem.id)).all()


def visible_sources():
    return {source.revision: source for source in db.session.scalars(select(CatalogSource).where(visible_source()))}


def assigned_rows(build_ids):
    return db.session.execute(select(EquipmentAssignment, CatalogItem).join(
        CatalogItem, CatalogItem.id == EquipmentAssignment.item_id,
    ).where(EquipmentAssignment.build_id.in_(build_ids))).all()


def candidate_items(sources, assigned):
    categories = {item.category for item in assigned.values() if item.source_revision in sources}
    if not categories:
        return []
    return db.session.scalars(select(CatalogItem).where(
        CatalogItem.category.in_(categories), CatalogItem.source_revision.in_(sources),
    ).order_by(CatalogItem.name, CatalogItem.id)).all()


def new_build(character, name, focus=None, original=None):
    # Serialize allocations with other creations for this character.
    locked = db.session.scalar(select(Character.id).where(
        Character.id == character.id, Character.user_id == current_user.id,
    ).with_for_update())
    if locked is None:
        abort(404)
    taken = set(db.session.scalars(select(Build.position).where(Build.character_id == character.id)))
    position = next((number for number in range(1, BUILD_LIMIT + 1) if number not in taken), None)
    if position is None:
        flash("This character already has five builds.", "error")
        return None
    if original:
        original, _ = owned_build(original.id, lock=True)
    build = Build(character_id=character.id, name=name, focus=focus, position=position)
    db.session.add(build)
    try:
        db.session.flush()
        if original:
            originals = db.session.scalars(select(EquipmentAssignment).where(EquipmentAssignment.build_id == original.id))
            db.session.add_all([
                EquipmentAssignment(build_id=build.id, slot=item.slot, category=item.category,
                                    item_id=item.item_id, upgrade_level=item.upgrade_level)
                for item in originals
            ])
        record("build_create", actor=current_user.id, build=build.id)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Could not save this build. Refresh and try again.", "error")
        return None
    return build


@bp.get("")
@login_required
def landing():
    character = active_character()
    search = request.args.get("q", "").strip()[:80]
    state = request.args.get("state", "")
    builds = []
    if character:
        builds = db.session.execute(select(Build, CatalogItem.name, CatalogSource.availability).outerjoin(
            EquipmentAssignment, (EquipmentAssignment.build_id == Build.id) & (EquipmentAssignment.slot == "right_1"),
        ).outerjoin(CatalogItem, CatalogItem.id == EquipmentAssignment.item_id).outerjoin(
            CatalogSource, CatalogSource.revision == CatalogItem.source_revision,
        ).where(Build.character_id == character.id).order_by(Build.position)).all()
    count = len(builds)
    permitted = visible_kinds()
    builds = [(build, primary if availability in permitted else "Unavailable" if primary else None)
              for build, primary, availability in builds
              if search.casefold() in f"{build.name} {build.focus or ''}".casefold() and
              (state not in {"assigned", "empty"} or (state == "assigned") == bool(primary))]
    findings, insights = {}, {}
    if builds and feature_access()["analysis_available"]:
        grouped = {build.id: {} for build, _ in builds}
        for assignment, item in assigned_rows(grouped):
            grouped[assignment.build_id][assignment.slot] = item
        sources = visible_sources()
        findings = {identifier: analyzed_build(character, items, sources) for identifier, items in grouped.items()}
        bosses = visible_bosses()
        insights = {identifier: {"style": playstyle(character, items, sources, bosses),
                                 "matchups": strong_and_weak(character, items, sources, bosses)}
                    for identifier, items in grouped.items()}
    return render_template("equipment.html", character=character, builds=builds, count=count, limit=BUILD_LIMIT,
                           search=search, state=state, findings=findings, insights=insights,
                           fixture=current_app.config.get("CATALOG_TEST_FIXTURES", False))


@bp.post("/builds")
@login_required
@csrf_required
def create_build():
    character = active_character()
    name = request.form.get("name", "").strip()
    focus = request.form.get("focus", "").strip()
    if not character or not 1 <= len(name) <= 80 or len(focus) > 80:
        flash("Choose an active character and enter a build name of 1 to 80 characters.", "error")
        return redirect(url_for(".landing"), 303)
    build = new_build(character, name, focus or None)
    return redirect(url_for(".detail", build_id=build.id) if build else url_for(".landing"), 303)


@bp.get("/builds/<int:build_id>")
@login_required
def detail(build_id):
    build, character = owned_build(build_id)
    siblings = db.session.scalars(select(Build).where(Build.character_id == character.id).order_by(Build.position)).all()
    rows = assigned_rows([build.id])
    sources = visible_sources()
    assigned = {assignment.slot: item for assignment, item in rows}
    visible = {slot: item for slot, item in assigned.items() if item.source_revision in sources}
    upgrades = {assignment.slot: assignment.upgrade_level for assignment, item in rows if assignment.slot in visible}
    requirements = {slot: requirements_for(item, character) for slot, item in visible.items()}
    attacks = {slot: hand_power(character, item, sources, upgrades[slot]) for slot, item in visible.items()}
    upgrade_issues = {slot for slot, item in visible.items() if not upgrade_valid(item, upgrades[slot])}
    assessment = analyzed_build(character, assigned, sources)
    bosses = visible_bosses()
    return render_template("build.html", build=build, character=character, siblings=siblings,
                           assigned=visible, unavailable=set(assigned) - visible.keys(), upgrades=upgrades,
                           requirements=requirements, upgrade_issues=upgrade_issues, load=assessment["load"], attacks=attacks,
                           fixture=any(source.availability == "fixture" for source in sources.values()),
                           slot_groups=SLOTS, limit=BUILD_LIMIT, assessment=assessment, sources=sources.values(),
                           style=playstyle(character, assigned, sources, bosses),
                           matchups=strong_and_weak(character, assigned, sources, bosses),
                           grades=grades(character, assigned, upgrades, sources, bosses))


@bp.get("/builds/<int:build_id>/recommendations")
@login_required
def recommendations(build_id):
    build, character = owned_build(build_id)
    levels = request.args.get("levels", 10, type=lambda value: int(value) if value.isascii() and value.isdecimal() else 0)
    if not 1 <= levels <= PLAN_LIMIT:
        abort(404)
    bosses = visible_bosses()
    chosen = request.args.get("boss", "")
    boss = next((row for row in bosses if str(row.id) == chosen), None)
    if chosen and boss is None:
        abort(404)
    sources = visible_sources()
    rows = assigned_rows([build.id])
    assigned = {assignment.slot: item for assignment, item in rows}
    upgrades = {assignment.slot: assignment.upgrade_level for assignment, _ in rows}
    items = db.session.scalars(select(CatalogItem).where(
        CatalogItem.category.in_({category for group in SLOT_CATEGORIES.values() for category in group}),
        CatalogItem.source_revision.in_(sources),
    )).all()
    siblings = db.session.scalars(select(Build).where(Build.character_id == character.id).order_by(Build.position)).all()
    return render_template("build-recommendations.html", build=build, character=character, siblings=siblings,
                           limit=BUILD_LIMIT, bosses=bosses, boss=boss, levels=levels, plan_limit=PLAN_LIMIT, sources=sources.values(),
                           plan=plan_levels(character, assigned, sources, levels, boss=boss, focus=build.focus),
                           advice=slot_advice(character, assigned, sources, items, levels=upgrades, boss=boss, focus=build.focus),
                           ideas=talisman_ideas(character, assigned, sources, [row for row in items if row.category == "talisman"]),
                           advice_ready=bool(items))


@bp.get("/analysis")
@login_required
def analysis():
    if not feature_access()["analysis_available"]:
        abort(404)
    build_arg = request.args.get("build")
    build_id = request.args.get("build", type=int)
    if build_arg is not None and build_id is None:
        abort(404)
    if build_id is not None:
        build, character = owned_build(build_id)
    else:
        character = active_character()
        build = None
    builds = [] if character is None else db.session.scalars(select(Build).where(
        Build.character_id == character.id,
    ).order_by(Build.position)).all()
    if build is None and builds:
        build = builds[0]
    sources = visible_sources()
    rows = [] if build is None else assigned_rows([build.id])
    assigned = {assignment.slot: item for assignment, item in rows}
    levels = {assignment.slot: assignment.upgrade_level for assignment, item in rows}
    alternatives = candidate_items(sources, assigned)
    assessment = (None if build is None else
                  analyzed_build(character, assigned, sources, alternatives, levels=levels, focus=build.focus))
    search = request.args.get("q", "").strip()[:80]
    boss_id = request.args.get("boss", type=int)
    boss_query = select(CatalogItem).join(CatalogSource).where(
        CatalogItem.category == "boss", visible_source(),
    )
    boss = None
    if "boss" in request.args:
        if boss_id is None or not 1 <= boss_id <= 2147483647:
            abort(404)
        boss = db.session.scalar(boss_query.where(CatalogItem.id == boss_id))
        if boss is None:
            abort(404)
    if search:
        boss_query = boss_query.where(CatalogItem.name.icontains(search, autoescape=True))
    page = request.args.get("page", 1, type=int)
    if not 1 <= page <= 10000:
        abort(404)
    bosses = db.paginate(boss_query.order_by(CatalogItem.name, CatalogItem.id), page=page,
                         per_page=24, error_out=False)
    comparison = (boss_comparison(character, assigned, boss, sources, alternatives, levels=levels, focus=build.focus)
                  if build is not None and boss else None)
    return render_template("gameplay-analysis.html", limit=BUILD_LIMIT, build=build, character=character, builds=builds,
                           assessment=assessment, boss=boss, bosses=bosses, comparison=comparison,
                           search=search, slot_labels=SLOT_LABELS,
                           fixture=any(source.availability == "fixture" for source in sources.values()))


@bp.get("/builds/<int:build_id>/simulation")
@login_required
def simulation(build_id):
    if not feature_access()["analysis_available"]:
        abort(404)
    build, character = owned_build(build_id)
    sources = visible_sources()
    rows = assigned_rows([build.id])
    assigned = {assignment.slot: item for assignment, item in rows}
    levels = {assignment.slot: assignment.upgrade_level for assignment, item in rows}
    hands = {slot: assigned[slot] for slot in SLOT_LABELS if slot in assigned
             and assigned[slot].category in {"weapon", "shield", "catalyst"}
             and assigned[slot].source_revision in sources}
    slot = request.args.get("slot", next(iter(hands), ""))
    if slot and slot not in hands:
        abort(404)
    current = hands.get(slot)
    bosses = []
    options = []
    ranked = []
    if current:
        bosses = db.session.scalars(select(CatalogItem).where(
            CatalogItem.category == "boss", CatalogItem.source_revision == current.source_revision
        ).order_by(CatalogItem.name, CatalogItem.id)).all()
    choosing = request.args.get("choose") == "1"
    boss_id = None if choosing else request.args.get("boss", type=int)
    boss = next((item for item in bosses if item.id == boss_id), None)
    if not choosing and "boss" in request.args and boss is None:
        abort(404)
    if boss is None and bosses:
        boss = bosses[0]
    if boss:
        alternatives = candidate_items(sources, assigned)
        ranked = rank_replacements(character, assigned, sources, alternatives, slot,
                                   boss=boss, focus=build.focus, level=levels.get(slot), limit=None)
        by_id = {item.id: item for item in alternatives}
        options = [by_id[option["id"]] for option in ranked]
    raw_choice = request.args.get("alternative", "all")
    if choosing or request.args.get("refresh") == "1":
        raw_choice = "all"
    alternative = next((item for item in options if str(item.id) == raw_choice), None)
    if raw_choice not in ("", "all") and alternative is None:
        abort(404)
    choices = options[:3] if raw_choice == "all" else ([alternative] if alternative else [])
    attack = weapon_attack(character, current, sources, levels.get(slot)) if current else None

    scenario = Scenario()
    alternative_scenario = scenario
    results, error = [], None
    running = request.args.get("run") == "1"
    if running or request.args.get("refresh") == "1":
        try:
            submitted = {}
            for key, default in vars(scenario).items():
                if isinstance(default, bool):
                    submitted[key] = request.args.get(key) == "1"
                elif isinstance(default, str):
                    submitted[key] = request.args.get(key, default)
                else:
                    converter = int if key in {"duration", "trials", "seed"} else float
                    submitted[key] = converter(request.args.get(key, default))
            if attack:
                # Attack power already contains the scaling, so the manual scaling inputs must not add it again.
                submitted |= {"scaling_bonus": 0, "coefficient_mode": False}
            scenario = Scenario(**submitted)
            alternative_scenario = replace(scenario,
                scaling_bonus=0 if attack else float(request.args.get("alternative_scaling_bonus", scenario.scaling_bonus)),
                upgrade_multiplier=float(request.args.get("alternative_upgrade_multiplier", scenario.upgrade_multiplier)))
        except ScenarioError as exc:
            error = str(exc)
        except (ValueError, TypeError, OverflowError):
            error = "Every setting must be a number."
        if running and not error:
            if not current or not boss:
                error = "Choose a weapon and a boss first."
            else:
                evidence = {row["id"]: row for row in ranked}
                results = compare_shortlist(with_attack(current, attack),
                                            [with_attack(item, evidence[item.id]["attack"]) for item in choices],
                                            boss, scenario, alternative_scenario, require_complete_requirements=True)
                for result in results[1:]:
                    result["comparison"] = evidence[result["item_id"]]
                if results:
                    results[0]["comparison"] = {
                        "projected_load": ranked[0]["current_load"] if ranked else
                        load_description(equipment_load(character, assigned, sources)),
                        "benefits": [], "disadvantages": [], "missing": [],
                    }
    return render_template("combat-simulation.html", build=build, character=character, hands=hands,
                           slot=slot, slot_labels=SLOT_LABELS, current=current, attack=attack, options=options,
                           compare_all=raw_choice == "all", alternative=alternative, bosses=bosses, boss=boss, scenario=scenario,
                           status_types=STATUS_TYPES, results=results, error=error, alternative_scenario=alternative_scenario,
                           current_requirements=requirements_for(current, character) if current else None)


@bp.post("/builds/<int:build_id>")
@login_required
@csrf_required
def update_build(build_id):
    action = request.form.get("action")
    build, character = owned_build(build_id, lock=action != "duplicate")
    if action == "rename":
        name = request.form.get("name", "").strip()
        focus = request.form.get("focus", build.focus or "").strip()
        if not 1 <= len(name) <= 80 or len(focus) > 80:
            flash("Enter a build name and an optional focus, each up to 80 characters.", "error")
        else:
            build.name, build.focus = name, focus or None
            record("build_update", actor=current_user.id, build=build.id)
            db.session.commit()
            flash("Build renamed.")
    elif action == "duplicate":
        duplicate = new_build(character, f"{build.name[:73]} (copy)", build.focus, original=build)
        if duplicate:
            flash("Build duplicated.")
            return redirect(url_for(".detail", build_id=duplicate.id), 303)
    elif action == "delete" and request.form.get("confirm") == "yes":
        record("build_delete", actor=current_user.id, build=build.id)
        db.session.query(EquipmentAssignment).filter_by(build_id=build.id).delete()
        db.session.delete(build)
        db.session.commit()
        flash("Build deleted.")
        return redirect(url_for(".landing"), 303)
    else:
        abort(400)
    return redirect(url_for(".detail", build_id=build_id), 303)


def lock_character(character):
    locked = db.session.scalar(select(Character).where(
        Character.id == character.id, Character.user_id == current_user.id,
    ).with_for_update().execution_options(populate_existing=True))
    if locked is None:
        abort(404)
    return locked


@bp.post("/builds/<int:build_id>/talisman-slots")
@login_required
@csrf_required
def set_talisman_slots(build_id):
    _, owner = owned_build(build_id)
    character = lock_character(owner)
    raw = request.form.get("slots", "")
    if raw not in ("", "1", "2", "3", "4"):
        abort(400)
    slots = int(raw) if raw else None
    conflict = slots and db.session.scalar(select(EquipmentAssignment.build_id).join(Build).where(
        Build.character_id == character.id,
        EquipmentAssignment.slot.in_([f"talisman_{index}" for index in range(slots + 1, 5)]),
    ).limit(1))
    if conflict:
        flash("Remove talismans in higher slots before lowering the unlocked count.", "error")
    else:
        character.talisman_slots = slots
        record("character_edit", actor=current_user.id, character=character.id)
        db.session.commit()
        flash("Talisman progression updated.")
    return redirect(url_for(".detail", build_id=build_id), 303)


@bp.post("/builds/<int:build_id>/slots/<slot>")
@login_required
@csrf_required
def update_slot(build_id, slot):
    _, owner = owned_build(build_id)
    character = lock_character(owner)
    build, _ = owned_build(build_id, lock=True)
    if slot not in SLOT_CATEGORIES:
        abort(404)
    assignment = db.session.get(EquipmentAssignment, (build.id, slot))
    if request.form.get("action") == "remove":
        if assignment:
            db.session.delete(assignment)
        else:
            return redirect(url_for(".detail", build_id=build.id, _anchor=slot), 303)
    else:
        if slot.startswith("talisman_") and character.talisman_slots is not None:
            if int(slot.rsplit("_", 1)[1]) > character.talisman_slots:
                abort(400)
        if request.form.get("action") == "upgrade":
            if assignment is None:
                abort(404)
            item_id = assignment.item_id
        else:
            item_id = request.form.get("item_id", type=int)
        if not item_id or not 0 < item_id <= 2147483647:
            abort(400)
        item = db.session.scalar(select(CatalogItem).join(CatalogSource).where(
            CatalogItem.id == item_id, visible_source(),
        ))
        if not item or item.category not in SLOT_CATEGORIES[slot]:
            abort(400)
        raw = request.form.get("upgrade_level", "")
        if raw and (not raw.isascii() or not raw.isdecimal() or len(raw) > 3):
            abort(400)
        level = int(raw) if raw else None
        if not upgrade_valid(item, level):
            abort(400)
        if assignment is None:
            assignment = EquipmentAssignment(build_id=build.id, slot=slot)
            db.session.add(assignment)
        assignment.item_id = item.id
        assignment.category = item.category
        assignment.upgrade_level = level
    record("build_update", actor=current_user.id, build=build.id)
    db.session.commit()
    flash("Equipment updated.")
    return redirect(url_for(".detail", build_id=build.id, _anchor=slot), 303)


@bp.get("/catalog")
@login_required
def catalog():
    build_id = request.args.get("build", type=int)
    slot = request.args.get("slot")
    if build_id is not None or slot is not None:
        if not build_id or slot not in SLOT_CATEGORIES:
            abort(404)
        build, _ = owned_build(build_id)
    else:
        build = None
    allowed = SLOT_CATEGORIES[slot] if build else tuple(category for category in CATEGORIES if category != "boss")
    category = request.args.get("category", "")
    search = request.args.get("q", "").strip()[:80]
    reinforcement = request.args.get("reinforcement", "")
    query = select(CatalogItem).join(CatalogSource).where(CatalogItem.category.in_(allowed), visible_source())
    if category in allowed:
        query = query.where(CatalogItem.category == category)
    if reinforcement in {"standard", "somber", "none"}:
        query = query.where(CatalogItem.reinforcement == reinforcement)
    if search:
        query = query.where(CatalogItem.name.icontains(search, autoescape=True))
    page = request.args.get("page", 1, type=int)
    if not 1 <= page <= 10000:
        abort(404)
    items = db.paginate(query.order_by(CatalogItem.name, CatalogItem.id), page=page, per_page=24, error_out=False)
    sources = db.session.scalars(select(CatalogSource).where(visible_source()).order_by(CatalogSource.revision)).all()
    return render_template("catalog.html", build=build, slot=slot, items=items, categories=CATEGORIES,
                           allowed=allowed, category=category, search=search, reinforcement=reinforcement, sources=sources)
