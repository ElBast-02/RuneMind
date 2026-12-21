from ..extensions import db

# A record can hold several attempts from the same session.
ATTEMPT_LIMIT = 999
NOTE_LIMIT = 300


class BossEncounter(db.Model):
    """One entry in a character's fight log. The boss itself is a catalog item."""

    __tablename__ = "boss_encounters"
    __table_args__ = (
        db.CheckConstraint(f"attempts BETWEEN 1 AND {ATTEMPT_LIMIT}", name="ck_encounter_attempts"),
        db.Index("ix_boss_encounters_progress", "character_id", "boss_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    character_id = db.Column(db.Integer, db.ForeignKey("characters.id", ondelete="CASCADE"), nullable=False)
    boss_id = db.Column(db.Integer, db.ForeignKey("catalog_items.id"), nullable=False)
    attempts = db.Column(db.SmallInteger, nullable=False)
    defeated = db.Column(db.Boolean, nullable=False)
    fought_on = db.Column(db.Date, nullable=False)
    note = db.Column(db.String(NOTE_LIMIT))
