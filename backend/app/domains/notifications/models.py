"""Transactional notification outbox, delivery attempts and channel consent."""
# ruff: noqa: I001
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NotificationOutboxEvent(Base):
    __tablename__ = "notification_outbox_events"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_notification_outbox_dedupe_key"),
        CheckConstraint(
            "recipient_type IN ('passenger', 'user', 'organization', 'system')",
            name="ck_notification_outbox_recipient_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'leased', 'retry_wait', 'delivered', 'suppressed', 'dead_letter', 'cancelled')",
            name="ck_notification_outbox_status",
        ),
        Index("ix_notification_outbox_due", "status", "available_at"),
        Index("ix_notification_outbox_recipient", "recipient_type", "recipient_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    recipient_type: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_domain: Mapped[str] = mapped_column(String(48), nullable=False)
    event_type: Mapped[str] = mapped_column(String(96), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(24), nullable=False, default="v1", server_default="v1")
    aggregate_type: Mapped[str] = mapped_column(String(48), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", server_default="pending")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    lease_owner: Mapped[str | None] = mapped_column(String(120), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class NotificationDeliveryAttempt(Base):
    __tablename__ = "notification_delivery_attempts"
    __table_args__ = (
        UniqueConstraint("outbox_event_id", "channel", "attempt_number", name="uq_notification_delivery_attempt_number"),
        CheckConstraint(
            "channel IN ('in_app', 'email', 'sms', 'push', 'whatsapp_business', 'telegram')",
            name="ck_notification_delivery_attempt_channel",
        ),
        CheckConstraint(
            "status IN ('started', 'delivered', 'suppressed', 'retry_wait', 'dead_letter', 'failed')",
            name="ck_notification_delivery_attempt_status",
        ),
        Index("ix_notification_delivery_attempt_event", "outbox_event_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    outbox_event_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("notification_outbox_events.id", ondelete="RESTRICT"),
        nullable=False,
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    provider_key: Mapped[str] = mapped_column(String(48), nullable=False, default="internal", server_default="internal")
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="started", server_default="started")
    provider_message_reference: Mapped[str | None] = mapped_column(String(160), nullable=True)
    error_class: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    request_metadata_redacted: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    response_metadata_redacted: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class NotificationChannelConsent(Base):
    __tablename__ = "notification_channel_consents"
    __table_args__ = (
        UniqueConstraint(
            "recipient_type", "recipient_id", "channel", "purpose",
            name="uq_notification_channel_consent_scope",
        ),
        CheckConstraint(
            "channel IN ('in_app', 'email', 'sms', 'push', 'whatsapp_business', 'telegram')",
            name="ck_notification_channel_consent_channel",
        ),
        CheckConstraint(
            "status IN ('unknown', 'granted', 'revoked')",
            name="ck_notification_channel_consent_status",
        ),
        Index("ix_notification_channel_consent_recipient", "recipient_type", "recipient_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    recipient_type: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    purpose: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="unknown", server_default="unknown")
    source: Mapped[str | None] = mapped_column(String(48), nullable=True)
    evidence_reference: Mapped[str | None] = mapped_column(String(160), nullable=True)
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
