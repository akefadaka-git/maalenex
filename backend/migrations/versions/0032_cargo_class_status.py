"""Widen cargo evidence classification status for pending DPO labels.

Revision ID: 0032_cargo_class_status
Revises: 0031_cargo_delete_intents
"""
from alembic import op
import sqlalchemy as sa

revision = "0032_cargo_class_status"
down_revision = "0031_cargo_delete_intents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "cargo_delivery_evidence",
        "classification_status",
        existing_type=sa.String(length=24),
        type_=sa.String(length=48),
        existing_nullable=False,
    )


def downgrade() -> None:
    bind = op.get_bind()
    oversized = bind.execute(sa.text(
        "SELECT COUNT(*) FROM cargo_delivery_evidence "
        "WHERE length(classification_status) > 24"
    )).scalar_one()
    if oversized:
        raise RuntimeError(
            "Refusing to narrow classification_status while values exceed 24 characters."
        )
    op.alter_column(
        "cargo_delivery_evidence",
        "classification_status",
        existing_type=sa.String(length=48),
        type_=sa.String(length=24),
        existing_nullable=False,
    )
