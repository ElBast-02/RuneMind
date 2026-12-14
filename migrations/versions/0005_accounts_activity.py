"""Add roles, session revocation, password recovery, and activity history."""

import sqlalchemy as sa
from alembic import op

revision = "0005_accounts_activity"
down_revision = "0004_active_character"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column(
        "role", sa.String(8), sa.CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
        nullable=False, server_default="user",
    ))
    op.add_column("users", sa.Column("session_version", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "password_resets",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "activity_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("subject_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("resource_type", sa.String(20), nullable=False),
        sa.Column("resource_id", sa.Integer()),
        sa.Column("success", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_activity_events_subject_id", "activity_events", ["subject_id"])


def downgrade():
    raise RuntimeError("Downgrading would remove roles and account activity.")
