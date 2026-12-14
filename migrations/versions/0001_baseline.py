"""Adopt the existing RuneMind schema or initialize a fresh database."""

import sqlalchemy as sa
from alembic import op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None

ATTRIBUTES = ("vigor", "mind", "endurance", "strength", "dexterity",
              "intelligence", "faith", "arcane")


def upgrade():
    inspector = sa.inspect(op.get_bind())
    users = inspector.has_table("users")
    characters = inspector.has_table("characters")
    if users or characters:
        if not users or not characters:
            raise RuntimeError("Expected both existing RuneMind tables.")
        for table, required in {
            "users": {"id", "username", "email", "password_hash"},
            "characters": {"id", "user_id", "name", *ATTRIBUTES},
        }.items():
            if not required <= {column["name"] for column in inspector.get_columns(table)}:
                raise RuntimeError(f"The existing {table} schema is incompatible with this baseline.")
        return

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(50), nullable=False, unique=True),
        sa.Column("email", sa.String(120), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
    )
    op.create_table(
        "characters",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        *[
            sa.Column(
                attribute, sa.Integer(), nullable=False,
                server_default=None if attribute in {"vigor", "strength", "dexterity"} else "10",
            )
            for attribute in ATTRIBUTES
        ],
    )


def downgrade():
    raise RuntimeError("The baseline can represent an existing database and cannot be dropped.")
