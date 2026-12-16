"""Validate all eight base attributes. Leave incompatible legacy rows untouched."""

from alembic import op
import sqlalchemy as sa

revision = "0010_character_attributes"
down_revision = "0009_login_sessions"
branch_labels = None
depends_on = None

FIELDS = ("vigor", "mind", "endurance", "strength", "dexterity",
          "intelligence", "faith", "arcane")


def upgrade():
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        conn.exec_driver_sql("LOCK TABLE characters IN SHARE ROW EXCLUSIVE MODE")
    invalid = " OR ".join(f"{field} NOT BETWEEN 1 AND 99" for field in FIELDS)
    count = conn.scalar(sa.text(f"SELECT count(*) FROM characters WHERE {invalid}"))
    if count:
        raise RuntimeError(f"{count} character(s) outside 1..99. Review privately before migrating.")
    with op.batch_alter_table("characters") as batch:
        for field in FIELDS:
            batch.create_check_constraint(f"ck_character_{field}_range", f"{field} BETWEEN 1 AND 99")


def downgrade():
    with op.batch_alter_table("characters") as batch:
        for field in FIELDS:
            batch.drop_constraint(f"ck_character_{field}_range", type_="check")
