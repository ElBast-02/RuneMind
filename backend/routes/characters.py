from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from ..extensions import db
from ..models import (
    CHARACTER_ATTRIBUTES,
    DEFAULT_ATTRIBUTE,
    REQUIRED_ATTRIBUTES,
    Character,
)

bp = Blueprint("characters", __name__)


def character_to_dict(character):
    result = {
        "id": character.id,
        "name": character.name
    }

    for attribute in CHARACTER_ATTRIBUTES:
        result[attribute] = getattr(character, attribute)

    return result


@bp.post("/api/characters")
@login_required
def create_character():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "A JSON object is required"
        }), 400

    name = data.get("name")

    if not isinstance(name, str) or not name.strip():
        return jsonify({
            "error": "Character name is required"
        }), 400

    name = name.strip()

    if len(name) > 100:
        return jsonify({
            "error": "Character name must not exceed 100 characters"
        }), 400

    character_values = {}

    for attribute in CHARACTER_ATTRIBUTES:

        if attribute in REQUIRED_ATTRIBUTES:
            value = data.get(attribute)
        else:
            value = data.get(attribute, DEFAULT_ATTRIBUTE)

        if type(value) is not int:
            return jsonify({
                "error": f"{attribute.capitalize()} must be an integer"
            }), 400

        if not 1 <= value <= 99:
            return jsonify({
                "error": f"{attribute.capitalize()} must be between 1 and 99"
            }), 400

        character_values[attribute] = value

    character = Character(
        user_id=current_user.id,
        name=name,
        **character_values
    )

    db.session.add(character)
    db.session.commit()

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
