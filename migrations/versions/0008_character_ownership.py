"""Require active-character references to match the character owner."""

from alembic import op

revision = "0008_character_ownership"
down_revision = "0007_reviewed_catalog"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("uq_characters_id_user_id", "characters", ["id", "user_id"], unique=True)
    with op.batch_alter_table("active_characters") as batch:
        batch.create_foreign_key(
            "fk_active_character_owner", "characters",
            ["character_id", "user_id"], ["id", "user_id"], ondelete="CASCADE",
        )


def downgrade():
    with op.batch_alter_table("active_characters") as batch:
        batch.drop_constraint("fk_active_character_owner", type_="foreignkey")
    op.drop_index("uq_characters_id_user_id", table_name="characters")
