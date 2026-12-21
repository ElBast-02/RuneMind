from ..extensions import db

CHARACTER_ATTRIBUTES = (
    "vigor", "mind", "endurance", "strength", "dexterity",
    "intelligence", "faith", "arcane",
)
REQUIRED_ATTRIBUTES = ("vigor", "strength", "dexterity")
DEFAULT_ATTRIBUTE = 10
CHARACTER_LIMIT = 10
MAX_LEVEL = 713
MAX_RUNES = 999_999_999
# Level followed by Vigor, Mind, Endurance, Strength, Dexterity, Intelligence, Faith, Arcane.
_STARTING_STATS = {
    "Vagabond": (9, 15, 10, 11, 14, 13, 9, 9, 7),
    "Warrior": (8, 11, 12, 11, 10, 16, 10, 8, 9),
    "Hero": (7, 14, 9, 12, 16, 9, 7, 8, 11),
    "Bandit": (5, 10, 11, 10, 9, 13, 9, 8, 14),
    "Astrologer": (6, 9, 15, 9, 8, 12, 16, 7, 9),
    "Prophet": (7, 10, 14, 8, 11, 10, 7, 16, 10),
    "Samurai": (9, 12, 11, 13, 12, 15, 9, 8, 8),
    "Prisoner": (9, 11, 12, 11, 11, 14, 14, 6, 9),
    "Confessor": (10, 10, 13, 10, 12, 12, 9, 14, 9),
    "Wretch": (1, 10, 10, 10, 10, 10, 10, 10, 10),
}
STARTING_CLASSES = {
    name: dict(zip(("level", *CHARACTER_ATTRIBUTES), values, strict=True))
    for name, values in _STARTING_STATS.items()
}


def stat_budget_error(starting_class, level, attributes):
    preset = STARTING_CLASSES[starting_class]
    for attribute, value in attributes.items():
        if value < preset[attribute]:
            return f"{attribute.capitalize()} cannot be below {preset[attribute]} for {starting_class}."
    expected = sum(preset[attribute] for attribute in CHARACTER_ATTRIBUTES) + level - preset["level"]
    actual = sum(attributes.values())
    if actual != expected:
        return f"Level {level} requires {expected} total attribute points. You entered {actual}."
    return None



class Character(db.Model):
    __tablename__ = "characters"
    __table_args__ = (
        db.Index("uq_characters_id_user_id", "id", "user_id", unique=True),
        *(db.CheckConstraint(f"{field} BETWEEN 1 AND 99", name=f"ck_character_{field}_range")
          for field in CHARACTER_ATTRIBUTES),
    )

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    name = db.Column(db.String(100), nullable=False)

    talisman_slots = db.Column(db.SmallInteger, db.CheckConstraint(
        "talisman_slots BETWEEN 1 AND 4", name="ck_character_talisman_slots",
    ))
    starting_class = db.Column(db.String(20), nullable=True)
    level = db.Column(db.Integer, nullable=True)
    # Runes the character holds now, typed in by the player. Empty means not entered.
    runes = db.Column(db.Integer, db.CheckConstraint(
        f"runes BETWEEN 0 AND {MAX_RUNES}", name="ck_character_runes_range",
    ))

    # All eight Elden Ring attributes
    vigor = db.Column(db.Integer, nullable=False)
    mind = db.Column(db.Integer, nullable=False, server_default=str(DEFAULT_ATTRIBUTE))
    endurance = db.Column(db.Integer, nullable=False, server_default=str(DEFAULT_ATTRIBUTE))
    strength = db.Column(db.Integer, nullable=False)
    dexterity = db.Column(db.Integer, nullable=False)
    intelligence = db.Column(db.Integer, nullable=False, server_default=str(DEFAULT_ATTRIBUTE))
    faith = db.Column(db.Integer, nullable=False, server_default=str(DEFAULT_ATTRIBUTE))
    arcane = db.Column(db.Integer, nullable=False, server_default=str(DEFAULT_ATTRIBUTE))

    user = db.relationship(
        "User",
        backref=db.backref("characters", lazy=True)
    )

class ActiveCharacter(db.Model):
    __tablename__ = "active_characters"
    __table_args__ = (
        db.ForeignKeyConstraint(
            ("character_id", "user_id"), ("characters.id", "characters.user_id"),
            name="fk_active_character_owner", ondelete="CASCADE",
        ),
    )

    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    character_id = db.Column(db.Integer, db.ForeignKey("characters.id", ondelete="CASCADE"), nullable=False)
