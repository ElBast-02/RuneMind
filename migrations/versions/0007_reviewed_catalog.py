"""Quarantine legacy sources and add reviewed catalog metadata and build fields."""

import sqlalchemy as sa
from alembic import op

revision = "0007_reviewed_catalog"
down_revision = "0006_equipment"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("catalog_sources", sa.Column("availability", sa.String(12), nullable=False,
                                               server_default="quarantined"))
    op.add_column("catalog_sources", sa.Column("provenance", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("catalog_items", sa.Column("stats", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("builds", sa.Column("focus", sa.String(80)))
    op.add_column("equipment_assignments", sa.Column("upgrade_level", sa.SmallInteger(),
                  sa.CheckConstraint("upgrade_level BETWEEN 0 AND 255", name="ck_assignment_upgrade")))
    op.add_column("characters", sa.Column("talisman_slots", sa.SmallInteger(),
                  sa.CheckConstraint("talisman_slots BETWEEN 1 AND 4", name="ck_character_talisman_slots")))


def downgrade():
    for table, fields in (
        ("characters", ("talisman_slots",)),
        ("equipment_assignments", ("upgrade_level",)),
        ("builds", ("focus",)),
        ("catalog_items", ("stats",)),
        ("catalog_sources", ("provenance", "availability")),
    ):
        with op.batch_alter_table(table) as batch:
            if table == "equipment_assignments":
                batch.drop_constraint("ck_assignment_upgrade", type_="check")
            if table == "characters":
                batch.drop_constraint("ck_character_talisman_slots", type_="check")
            for field in fields:
                batch.drop_column(field)
