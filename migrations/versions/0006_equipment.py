"""Add equipment catalog and character-owned builds."""

import sqlalchemy as sa
from alembic import op

revision = "0006_equipment"
down_revision = "0005_accounts_activity"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("item_categories", sa.Column("code", sa.String(24), primary_key=True),
                    sa.Column("name", sa.String(40), nullable=False))
    op.create_table("catalog_sources", sa.Column("revision", sa.String(40), primary_key=True),
                    sa.Column("url", sa.String(300), nullable=False), sa.Column("digest", sa.String(64), nullable=False))
    op.create_table(
        "catalog_items", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("category", sa.String(24), sa.ForeignKey("item_categories.code"), nullable=False),
        sa.Column("game_id", sa.Integer(), nullable=False), sa.Column("name", sa.String(180), nullable=False),
        sa.Column("item_type", sa.String(60)), sa.Column("reinforcement", sa.String(12)),
        sa.Column("source_revision", sa.String(40), sa.ForeignKey("catalog_sources.revision"), nullable=False),
        sa.UniqueConstraint("category", "game_id"), sa.UniqueConstraint("id", "category"),
    )
    op.create_index("ix_catalog_search", "catalog_items", ["category", "name", "id"])
    op.create_table(
        "builds", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("character_id", sa.Integer(), sa.ForeignKey("characters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False), sa.Column("name", sa.String(80), nullable=False),
        sa.UniqueConstraint("character_id", "position"),
        sa.CheckConstraint("position BETWEEN 1 AND 5", name="ck_build_position"),
    )
    op.create_table(
        "equipment_slot_categories", sa.Column("slot", sa.String(24), primary_key=True),
        sa.Column("category", sa.String(24), sa.ForeignKey("item_categories.code"), primary_key=True),
    )
    op.create_table(
        "equipment_assignments",
        sa.Column("build_id", sa.Integer(), sa.ForeignKey("builds.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("slot", sa.String(24), primary_key=True),
        sa.Column("item_id", sa.Integer(), nullable=False), sa.Column("category", sa.String(24), nullable=False),
        sa.ForeignKeyConstraint(["item_id", "category"], ["catalog_items.id", "catalog_items.category"]),
        sa.ForeignKeyConstraint(["slot", "category"], ["equipment_slot_categories.slot", "equipment_slot_categories.category"]),
    )


def downgrade():
    for table in ("equipment_assignments", "equipment_slot_categories", "builds",
                  "catalog_items", "catalog_sources", "item_categories"):
        op.drop_table(table)
