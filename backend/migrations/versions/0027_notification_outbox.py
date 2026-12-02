"""Transactional notification outbox and delivery attempt ledger.

Revision ID: 0027_notification_outbox
Revises: 0026_merge_three_streams
"""
from alembic import op
import sqlalchemy as sa

revision = "0027_notification_outbox"
down_revision = "0026_merge_three_streams"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notification_outbox_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("recipient_type", sa.String(length=32), nullable=False),
        sa.Column("recipient_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_domain", sa.String(length=48), nullable=False),
        sa.Column("event_type", sa.String(length=96), nullable=False),
        sa.Column("schema_version", sa.String(length=24), server_default="v1", nullable=False),
        sa.Column("aggregate_type", sa.String(length=48), nullable=False),
        sa.Column("aggregate_id", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("dedupe_key", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="pending", nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("lease_owner", sa.String(length=120), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("dedupe_key", name="uq_notification_outbox_dedupe_key"),
        sa.CheckConstraint(
            "recipient_type IN ('passenger', 'user', 'organization', 'system')",
            name="ck_notification_outbox_recipient_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'leased', 'retry_wait', 'delivered', 'suppressed', 'dead_letter', 'cancelled')",
            name="ck_notification_outbox_status",
        ),
    )
    op.create_index(
        "ix_notification_outbox_due",
        "notification_outbox_events",
        ["status", "available_at"],
    )
    op.create_index(
        "ix_notification_outbox_recipient",
        "notification_outbox_events",
        ["recipient_type", "recipient_id", "created_at"],
    )

    op.create_table(
        "notification_delivery_attempts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("outbox_event_id", sa.Uuid(as_uuid=True), sa.ForeignKey("notification_outbox_events.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("provider_key", sa.String(length=48), server_default="internal", nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="started", nullable=False),
        sa.Column("provider_message_reference", sa.String(length=160), nullable=True),
        sa.Column("error_class", sa.String(length=64), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("request_metadata_redacted", sa.JSON(), nullable=True),
        sa.Column("response_metadata_redacted", sa.JSON(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint(
            "outbox_event_id", "channel", "attempt_number",
            name="uq_notification_delivery_attempt_number",
        ),
        sa.CheckConstraint(
            "channel IN ('in_app', 'email', 'sms', 'push', 'whatsapp_business', 'telegram')",
            name="ck_notification_delivery_attempt_channel",
        ),
        sa.CheckConstraint(
            "status IN ('started', 'delivered', 'suppressed', 'retry_wait', 'dead_letter', 'failed')",
            name="ck_notification_delivery_attempt_status",
        ),
    )
    op.create_index(
        "ix_notification_delivery_attempt_event",
        "notification_delivery_attempts",
        ["outbox_event_id", "created_at"],
    )

    op.create_table(
        "notification_channel_consents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("recipient_type", sa.String(length=32), nullable=False),
        sa.Column("recipient_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("purpose", sa.String(length=48), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="unknown", nullable=False),
        sa.Column("source", sa.String(length=48), nullable=True),
        sa.Column("evidence_reference", sa.String(length=160), nullable=True),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint(
            "recipient_type", "recipient_id", "channel", "purpose",
            name="uq_notification_channel_consent_scope",
        ),
        sa.CheckConstraint(
            "channel IN ('in_app', 'email', 'sms', 'push', 'whatsapp_business', 'telegram')",
            name="ck_notification_channel_consent_channel",
        ),
        sa.CheckConstraint(
            "status IN ('unknown', 'granted', 'revoked')",
            name="ck_notification_channel_consent_status",
        ),
    )
    op.create_index(
        "ix_notification_channel_consent_recipient",
        "notification_channel_consents",
        ["recipient_type", "recipient_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_notification_channel_consent_recipient", table_name="notification_channel_consents")
    op.drop_table("notification_channel_consents")
    op.drop_index("ix_notification_delivery_attempt_event", table_name="notification_delivery_attempts")
    op.drop_table("notification_delivery_attempts")
    op.drop_index("ix_notification_outbox_recipient", table_name="notification_outbox_events")
    op.drop_index("ix_notification_outbox_due", table_name="notification_outbox_events")
    op.drop_table("notification_outbox_events")
