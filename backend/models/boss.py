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


class BossAssessment(db.Model):
    """A saved readiness rating. It keeps the values used that day, so later edits do not rewrite history."""

    __tablename__ = "boss_assessments"
    __table_args__ = (
        db.CheckConstraint("score BETWEEN 0 AND 100", name="ck_assessment_score"),
        db.CheckConstraint("rating IN ('Underprepared', 'Reasonably Prepared', 'Well Prepared')", name="ck_assessment_rating"),
        db.Index("ix_boss_assessments_history", "character_id", "boss_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    character_id = db.Column(db.Integer, db.ForeignKey("characters.id", ondelete="CASCADE"), nullable=False)
    boss_id = db.Column(db.Integer, db.ForeignKey("catalog_items.id"), nullable=False)
    build_id = db.Column(db.Integer, db.ForeignKey("builds.id", ondelete="SET NULL"))
    build_name = db.Column(db.String(80), nullable=False)
    character_level = db.Column(db.Integer)
    rating = db.Column(db.String(20), nullable=False)
    score = db.Column(db.SmallInteger, nullable=False)
    method = db.Column(db.String(20), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
    parts = db.relationship("BossAssessmentPart", order_by="BossAssessmentPart.position",
                            cascade="all, delete-orphan", passive_deletes=True)


class BossAssessmentPart(db.Model):
    """One scored part of a rating. Empty points mean the data was missing."""

    __tablename__ = "boss_assessment_parts"
    __table_args__ = (
        db.CheckConstraint("points BETWEEN 0 AND maximum", name="ck_assessment_part_points"),
    )
    assessment_id = db.Column(db.Integer, db.ForeignKey("boss_assessments.id", ondelete="CASCADE"), primary_key=True)
    position = db.Column(db.SmallInteger, primary_key=True)
    name = db.Column(db.String(40), nullable=False)
    points = db.Column(db.SmallInteger)
    maximum = db.Column(db.SmallInteger, nullable=False)
    reason = db.Column(db.Text, nullable=False)
