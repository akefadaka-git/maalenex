"""Add bounded per-user, per-organization API rate-limit buckets.

Revision ID: 0034_cargo_recovery_rate
Revises: 0033_cargo_recovery_read
"""
from alembic import op
import sqlalchemy as sa

revision = "0034_cargo_recovery_rate"
down_revision = "0033_cargo_recovery_read"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "api_rate_limit_buckets",
        sa.Column("scope_key", sa.String(length=64), primary_key=True),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "request_count >= 1",
            name="ck_api_rate_limit_buckets_positive_count",
        ),
    )


def downgrade() -> None:
    op.drop_table("api_rate_limit_buckets")
