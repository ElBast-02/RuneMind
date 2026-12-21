from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from ..models import (
    CHARACTER_ATTRIBUTES,
    DEFAULT_ATTRIBUTE,
    REQUIRED_ATTRIBUTES,
    Character,
    User,
)
from ..models.character import (
    CHARACTER_LIMIT,
    MAX_LEVEL,
    MAX_RUNES,
    STARTING_CLASSES,
    ActiveCharacter,
    stat_budget_error,
)
from ..security import csrf_required
from ..services.activity import record

bp = Blueprint("characters", __name__)


def character_to_dict(character):
    result = {
        "id": character.id,
        "name": character.name,
        "starting_class": character.starting_class,
        "level": character.level,
        "runes": character.runes,
    }

    for attribute in CHARACTER_ATTRIBUTES:
        result[attribute] = getattr(character, attribute)

    return result


def character_profile(data):
    starting_class = data.get("starting_class")
    level = data.get("level")
    if not isinstance(starting_class, str) or starting_class not in STARTING_CLASSES:
        return "Select one of the ten base-game starting classes."
    minimum = STARTING_CLASSES[starting_class]["level"]
    if type(level) is not int or not minimum <= level <= MAX_LEVEL:
        return f"{starting_class} level must be an integer between {minimum} and {MAX_LEVEL}."
    return None


def commit_character():
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return False
    return True


def validated_character(data, *, editing=None):
    if not isinstance(data, dict):
        return None, "A JSON object is required"
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        return None, "Character name is required"
    name = name.strip()
    if len(name) > 100:
        return None, "Character name must not exceed 100 characters"
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
        return None, "Character name must not contain control characters"

    starting_class = data.get("starting_class")
    if starting_class == "":
        starting_class = None
    level = data.get("level")
    if editing is None:
        has_profile = "starting_class" in data or "level" in data
    else:
        existing = (editing.starting_class, editing.level)
        submitted = (starting_class, level)
        has_profile = None not in existing or submitted != existing
    if has_profile:
        error = character_profile(data)
        if error:
            return None, error

    values = {"name": name, "starting_class": starting_class, "level": level}
    if "runes" in data:
        runes = data["runes"]
        if runes is not None and (type(runes) is not int or not 0 <= runes <= MAX_RUNES):
            return None, f"Runes must be a whole number from 0 to {MAX_RUNES:,}, or empty."
        values["runes"] = runes
    stats = {}
    for attribute in CHARACTER_ATTRIBUTES:
        value = data.get(attribute)
        if not (editing is not None or has_profile or attribute in REQUIRED_ATTRIBUTES):
            value = data.get(attribute, DEFAULT_ATTRIBUTE)
        if type(value) is not int:
            return None, f"{attribute.capitalize()} must be an integer"
        if not 1 <= value <= 99:
            return None, f"{attribute.capitalize()} must be between 1 and 99"
        stats[attribute] = value

    if has_profile:
        error = stat_budget_error(values["starting_class"], values["level"], stats)
        if error:
            return None, error
    return values | stats, None


def owned_character(character_id):
    if not 1 <= character_id <= 2147483647:
        return None
    return db.session.scalar(select(Character).where(
        Character.id == character_id, Character.user_id == current_user.id,
    ).with_for_update())


@bp.post("/api/characters")
@login_required
@csrf_required
def create_character():
    values, error = validated_character(request.get_json(silent=True))
    if error:
        return jsonify(error=error), 400

    # Serialize creates for the same owner on PostgreSQL.
    db.session.execute(select(User.id).where(User.id == current_user.id).with_for_update())
    if Character.query.filter_by(user_id=current_user.id).count() >= CHARACTER_LIMIT:
        db.session.rollback()
        return jsonify(error="You have reached the ten-character limit."), 409

    character = Character(user_id=current_user.id, **values)
    db.session.add(character)
    try:
        db.session.flush()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="Could not save character. Please try again."), 503
    record("character_create", actor=current_user.id, character=character.id)
    if not commit_character():
        return jsonify(error="Could not save character. Please try again."), 503

    return jsonify({
        "message": "Character saved successfully",
        "character_id": character.id,
        "name": character.name
    }), 201


@bp.get("/api/characters")
@login_required
def get_characters():
    characters = Character.query.filter_by(
        user_id=current_user.id
    ).order_by(
        Character.id.asc()
    ).all()

    return jsonify({
        "characters": [
            character_to_dict(character)
            for character in characters
        ]
    }), 200

@bp.patch("/api/characters/<int:character_id>/profile")
@login_required
@csrf_required
def complete_character_profile(character_id):
    character = owned_character(character_id)
    if character is None:
        return jsonify(error="Character not found."), 404
    if character.starting_class is not None and character.level is not None:
        return jsonify(error="This character already has a class and level."), 409

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="A JSON object is required"), 400
    error = character_profile(data)
    if error:
        return jsonify(error=error), 400
    character.starting_class = data["starting_class"]
    character.level = data["level"]
    record("character_edit", actor=current_user.id, character=character.id)
    if not commit_character():
        return jsonify(error="Could not save character details. Please try again."), 503
    warning = stat_budget_error(
        character.starting_class, character.level,
        {attribute: getattr(character, attribute) for attribute in CHARACTER_ATTRIBUTES},
    )
    return jsonify(character=character_to_dict(character), warning=warning)

@bp.put("/api/characters/active")
@login_required
@csrf_required
def activate_character():
    data = request.get_json(silent=True)
    character_id = data.get("character_id") if isinstance(data, dict) else None
    if type(character_id) is not int or not 1 <= character_id <= 2147483647:
        return jsonify(error="Choose a saved character."), 400

    character = owned_character(character_id)
    if character is None:
        return jsonify(error="Character not found."), 404

    insert = postgres_insert if db.engine.dialect.name == "postgresql" else sqlite_insert
    statement = insert(ActiveCharacter).values(user_id=current_user.id, character_id=character.id)
    try:
        db.session.execute(statement.on_conflict_do_update(
            index_elements=[ActiveCharacter.user_id], set_={"character_id": character.id},
        ))
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="Could not update your active character."), 503
    record("character_activate", actor=current_user.id, character=character.id)
    if not commit_character():
        return jsonify(error="Could not update your active character."), 503
    return jsonify(character_id=character.id, message="Active character updated.")

@bp.put("/api/characters/<int:character_id>")
@login_required
@csrf_required
def edit_character(character_id):
    character = owned_character(character_id)
    if character is None:
        return jsonify(error="Character not found."), 404
    values, error = validated_character(request.get_json(silent=True), editing=character)
    if error:
        return jsonify(error=error), 400
    for key, value in values.items():
        setattr(character, key, value)
    record("character_edit", actor=current_user.id, character=character.id)
    if not commit_character():
        return jsonify(error="Could not update this character."), 503
    return jsonify(message="Character updated.", character_id=character_id)


@bp.delete("/api/characters/<int:character_id>")
@login_required
@csrf_required
def delete_character(character_id):
    character = owned_character(character_id)
    if character is None:
        return jsonify(error="Character not found."), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get("confirm") is not True:
        return jsonify(error="Confirm permanent deletion first."), 400
    db.session.execute(delete(ActiveCharacter).where(
        ActiveCharacter.user_id == current_user.id, ActiveCharacter.character_id == character_id,
    ))
    db.session.delete(character)
    record("character_delete", actor=current_user.id, character=character_id)
    if not commit_character():
        return jsonify(error="Could not delete this character."), 503
    return jsonify(message="Character deleted.")
