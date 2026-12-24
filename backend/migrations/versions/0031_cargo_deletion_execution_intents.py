"""Persist durable C3 cargo evidence deletion execution intents.

Revision ID: 0031_cargo_deletion_execution_intents
Revises: 0030_ledger_integrity
"""
import sqlalchemy as sa
from alembic import op

revision = "0031_cargo_deletion_execution_intents"
down_revision = "0030_ledger_integrity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cargo_delivery_evidence_deletion_intents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "deletion_request_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey(
                "cargo_delivery_evidence_deletion_requests.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column("operation_key", sa.String(length=160), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False, server_default="prepared"),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("endpoint_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("bucket", sa.String(length=128), nullable=False),
        sa.Column("region", sa.String(length=64), nullable=False),
        sa.Column("object_key_digest", sa.String(length=64), nullable=False),
        sa.Column("object_version_id", sa.String(length=512), nullable=True),
        sa.Column("decision_version", sa.String(length=40), nullable=False),
        sa.Column("decision_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lease_owner", sa.String(length=120), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("storage_request_id", sa.String(length=160), nullable=True),
        sa.Column("storage_outcome", sa.String(length=24), nullable=False, server_default="unknown"),
        sa.Column("last_error_code", sa.String(length=80), nullable=True),
        sa.Column("prepared_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reconciled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("deletion_request_id", name="uq_cargo_deletion_intent_request"),
        sa.UniqueConstraint("operation_key", name="uq_cargo_deletion_intent_operation_key"),
        sa.CheckConstraint(
            "state IN ('prepared', 'executing', 'outcome_unknown', "
            "'confirmed_not_deleted', 'confirmed_deleted', 'completed', "
            "'cancelled', 'manual_review')",
            name="ck_cargo_deletion_intent_state",
        ),
        sa.CheckConstraint(
            "storage_outcome IN ('unknown', 'deleted', 'not_deleted', 'permanent_failure')",
            name="ck_cargo_deletion_intent_storage_outcome",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_cargo_deletion_intent_attempt_count"),
        sa.CheckConstraint(
            "(lease_owner IS NULL AND lease_expires_at IS NULL) OR "
            "(lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)",
            name="ck_cargo_deletion_intent_lease_pair",
        ),
        sa.CheckConstraint(
            "state <> 'completed' OR "
            "(storage_outcome = 'deleted' AND completed_at IS NOT NULL)",
            name="ck_cargo_deletion_intent_completed",
        ),
    )
    op.create_index(
        "ix_cargo_deletion_intent_recovery",
        "cargo_delivery_evidence_deletion_intents",
        ["state", "lease_expires_at"],
    )
    op.create_index(
        "ix_cargo_deletion_intent_created",
        "cargo_delivery_evidence_deletion_intents",
        ["created_at"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    pending_intents = bind.execute(
        sa.text("SELECT COUNT(*) FROM cargo_delivery_evidence_deletion_intents")
    ).scalar_one()
    if pending_intents:
        raise RuntimeError(
            "Refusing to drop the C3 deletion execution ledger while intent records exist."
        )
    op.drop_index(
        "ix_cargo_deletion_intent_created",
        table_name="cargo_delivery_evidence_deletion_intents",
    )
    op.drop_index(
        "ix_cargo_deletion_intent_recovery",
        table_name="cargo_delivery_evidence_deletion_intents",
    )
    op.drop_table("cargo_delivery_evidence_deletion_intents")
