"""Save readiness ratings with the parts that explain them."""

from alembic import op
import sqlalchemy as sa

revision = "0012_boss_assessments"
down_revision = "0011_boss_encounters"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "boss_assessments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("character_id", sa.Integer(), sa.ForeignKey("characters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("boss_id", sa.Integer(), sa.ForeignKey("catalog_items.id"), nullable=False),
        sa.Column("build_id", sa.Integer(), sa.ForeignKey("builds.id", ondelete="SET NULL")),
        sa.Column("build_name", sa.String(80), nullable=False),
        sa.Column("character_level", sa.Integer()),
        sa.Column("rating", sa.String(20), nullable=False),
        sa.Column("score", sa.SmallInteger(), nullable=False),
        sa.Column("method", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("score BETWEEN 0 AND 100", name="ck_assessment_score"),
        sa.CheckConstraint("rating IN ('Underprepared', 'Reasonably Prepared', 'Well Prepared')", name="ck_assessment_rating"),
    )
    op.create_index("ix_boss_assessments_history", "boss_assessments", ["character_id", "boss_id"])
    op.create_table(
        "boss_assessment_parts",
        sa.Column("assessment_id", sa.Integer(), sa.ForeignKey("boss_assessments.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("position", sa.SmallInteger(), primary_key=True),
        sa.Column("name", sa.String(40), nullable=False),
        sa.Column("points", sa.SmallInteger()),
        sa.Column("maximum", sa.SmallInteger(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.CheckConstraint("points BETWEEN 0 AND maximum", name="ck_assessment_part_points"),
    )


def downgrade():
    op.drop_table("boss_assessment_parts")
    op.drop_table("boss_assessments")
