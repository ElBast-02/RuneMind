"""Add optional class and level without backfilling legacy characters."""

import sqlalchemy as sa
from alembic import op

revision = "0003_character_profile"
down_revision = "0002_email_verification"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("characters", sa.Column("starting_class", sa.String(20), nullable=True))
    op.add_column("characters", sa.Column("level", sa.Integer(), nullable=True))


def downgrade():
    with op.batch_alter_table("characters") as batch:
        batch.drop_column("level")
        batch.drop_column("starting_class")
