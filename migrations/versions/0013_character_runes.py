"""Save the runes a character holds. Existing characters start without a value."""

from alembic import op
import sqlalchemy as sa

revision = "0013_character_runes"
down_revision = "0012_boss_assessments"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("characters") as batch:
        batch.add_column(sa.Column("runes", sa.Integer()))
        batch.create_check_constraint("ck_character_runes_range", "runes BETWEEN 0 AND 999999999")


def downgrade():
    with op.batch_alter_table("characters") as batch:
        batch.drop_constraint("ck_character_runes_range", type_="check")
        batch.drop_column("runes")
