"""Preserve legacy login and add email verification state."""

import sqlalchemy as sa
from alembic import op

revision = "0002_email_verification"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column(
            "verification_status", sa.String(8),
            sa.CheckConstraint(
                "verification_status IN ('legacy', 'pending', 'verified')",
                name="ck_users_verification_status",
            ),
            nullable=False, server_default="pending",
        ),
    )
    op.execute(sa.text("UPDATE users SET verification_status = 'legacy'"))
    op.create_table(
        "verification_challenges",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("issued_at", sa.BigInteger(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
    )
    op.create_table(
        "auth_rate_limits",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
    )


def downgrade():
    raise RuntimeError("Downgrading would remove verification and permit pending users to sign in.")
