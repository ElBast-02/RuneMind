from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import select

from ..extensions import db
from ..models import Character
from ..models.boss import ATTEMPT_LIMIT, NOTE_LIMIT, BossEncounter
from ..models.equipment import CatalogItem, CatalogSource
from ..security import csrf_required
from ..services.activity import record
from ..services.boss_progress import STATUSES, boss_progress, progress_by_boss, progress_totals, validated_record
from .equipment import active_character, check_availability, visible_source, visible_sources

bp = Blueprint("bosses", __name__, url_prefix="/bosses")
bp.before_request(check_availability)

STATUS_FILTERS = {status.lower().replace(" ", "-"): status for status in STATUSES}


def visible_bosses():
    return db.session.scalars(select(CatalogItem).join(CatalogSource).where(
        CatalogItem.category == "boss", visible_source(),
    ).order_by(CatalogItem.name, CatalogItem.id)).all()


def visible_boss(boss_id):
    boss = db.session.scalar(select(CatalogItem).join(CatalogSource).where(
        CatalogItem.id == boss_id, CatalogItem.category == "boss", visible_source(),
    )) if boss_id <= 2147483647 else None
    return boss or abort(404)


def encounters_for(character_id, boss_id=None):
    query = select(BossEncounter).where(BossEncounter.character_id == character_id)
    if boss_id is not None:
        query = query.where(BossEncounter.boss_id == boss_id)
    return db.session.scalars(query.order_by(BossEncounter.fought_on.desc(), BossEncounter.id.desc())).all()


def character_progress(character, bosses):
    records = encounters_for(character.id) if character else []
    return progress_by_boss([boss.id for boss in bosses], records)


def owned_encounter(encounter_id):
    encounter = db.session.scalar(select(BossEncounter).join(Character).where(
        BossEncounter.id == encounter_id, Character.user_id == current_user.id,
    ).with_for_update(of=BossEncounter)) if encounter_id <= 2147483647 else None
    return encounter or abort(404)


@bp.get("")
@login_required
def landing():
    character = active_character()
    bosses = visible_bosses()
    progress = character_progress(character, bosses)
    search = request.args.get("q", "").strip()[:80]
    status = STATUS_FILTERS.get(request.args.get("status"))
    shown = [boss for boss in bosses
             if search.casefold() in f"{boss.name} {boss.stats.get('encounter', {}).get('location', '')}".casefold()
             and status in (None, progress[boss.id]["status"])]
    return render_template("bosses.html", character=character, bosses=shown, progress=progress,
                           totals=progress_totals(progress), search=search, status=request.args.get("status"),
                           status_filters=STATUS_FILTERS, sources=visible_sources().values())


@bp.get("/<int:boss_id>")
@login_required
def detail(boss_id):
    boss = visible_boss(boss_id)
    character = active_character()
    records = encounters_for(character.id, boss.id) if character else []
    return render_template("boss.html", boss=boss, character=character, records=records,
                           progress=boss_progress(records), today=date.today(),
                           attempt_limit=ATTEMPT_LIMIT, note_limit=NOTE_LIMIT, sources=visible_sources().values())


@bp.post("/<int:boss_id>/records")
@login_required
@csrf_required
def add_record(boss_id):
    boss = visible_boss(boss_id)
    character = active_character()
    # The form names its character, so a fight cannot land on one activated in another tab.
    if character is None or request.form.get("character_id") != str(character.id):
        flash("Your active character changed. Check the character and try again.", "error")
        return redirect(url_for(".detail", boss_id=boss.id), 303)
    values, error = validated_record(request.form)
    if error:
        flash(error, "error")
    else:
        db.session.add(BossEncounter(character_id=character.id, boss_id=boss.id, **values))
        record("boss_record_create", actor=current_user.id, character=character.id)
        db.session.commit()
        flash("Fight recorded.")
    return redirect(url_for(".detail", boss_id=boss.id, _anchor="records"), 303)


@bp.post("/records/<int:encounter_id>")
@login_required
@csrf_required
def change_record(encounter_id):
    encounter = owned_encounter(encounter_id)
    boss_id = encounter.boss_id
    action = request.form.get("action")
    if action == "delete" and request.form.get("confirm") == "yes":
        db.session.delete(encounter)
        record("boss_record_delete", actor=current_user.id, character=encounter.character_id)
        flash("Record deleted.")
    elif action == "edit":
        values, error = validated_record(request.form)
        if error:
            flash(error, "error")
        else:
            for name, value in values.items():
                setattr(encounter, name, value)
            record("boss_record_edit", actor=current_user.id, character=encounter.character_id)
            flash("Record updated.")
    else:
        abort(400)
    db.session.commit()
    return redirect(url_for(".detail", boss_id=boss_id, _anchor="records"), 303)
