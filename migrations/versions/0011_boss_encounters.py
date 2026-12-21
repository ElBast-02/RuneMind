"""Store each character's boss fights. Progress is calculated from these rows."""

from alembic import op
import sqlalchemy as sa

revision = "0011_boss_encounters"
down_revision = "0010_character_attributes"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "boss_encounters",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("character_id", sa.Integer(), sa.ForeignKey("characters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("boss_id", sa.Integer(), sa.ForeignKey("catalog_items.id"), nullable=False),
        sa.Column("attempts", sa.SmallInteger(), nullable=False),
        sa.Column("defeated", sa.Boolean(), nullable=False),
        sa.Column("fought_on", sa.Date(), nullable=False),
        sa.Column("note", sa.String(300)),
        sa.CheckConstraint("attempts BETWEEN 1 AND 999", name="ck_encounter_attempts"),
    )
    op.create_index("ix_boss_encounters_progress", "boss_encounters", ["character_id", "boss_id"])


def downgrade():
    op.drop_table("boss_encounters")
