"""Store an explicit active-character choice for each account."""

import sqlalchemy as sa
from alembic import op

revision = "0004_active_character"
down_revision = "0003_character_profile"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "active_characters",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("character_id", sa.Integer(), sa.ForeignKey("characters.id", ondelete="CASCADE"), nullable=False),
    )


def downgrade():
    op.drop_table("active_characters")
