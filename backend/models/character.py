from ..extensions import db

CHARACTER_ATTRIBUTES = (
    "vigor", "mind", "endurance", "strength", "dexterity",
    "intelligence", "faith", "arcane",
)
REQUIRED_ATTRIBUTES = ("vigor", "strength", "dexterity")
DEFAULT_ATTRIBUTE = 10


class Character(db.Model):
    __tablename__ = "characters"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    name = db.Column(db.String(100), nullable=False)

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
