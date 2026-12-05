from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.base import Base
from app.domains.audit.models import AuditEvent
from app.domains.notifications.models import (
    NotificationChannelConsent,
    NotificationDeliveryAttempt,
    NotificationOutboxEvent,
)
from app.domains.notifications.service import (
    claim_notification_outbox_batch,
    enqueue_notification_event,
    process_notification_outbox_event,
    replay_dead_letter,
    schedule_notification_retry,
)
from app.domains.passengers.models import (
    PassengerAccount,
    PassengerNotification,
    PassengerNotificationPreference,
)


def _db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[
        PassengerAccount.__table__,
        PassengerNotification.__table__,
        PassengerNotificationPreference.__table__,
        NotificationOutboxEvent.__table__,
        NotificationDeliveryAttempt.__table__,
        NotificationChannelConsent.__table__,
        AuditEvent.__table__,
    ])
    return engine, Session(engine)


def _passenger(db):
    item = PassengerAccount(
        id=uuid4(),
        login_identifier="outbox-rider@example.test",
        display_name="Outbox Rider",
        status="active",
    )
    db.add(item)
    db.flush()
    return item


def _enqueue(db, passenger, dedupe_key="outbox-event-1"):
    return enqueue_notification_event(
        db,
        recipient_type="passenger",
        recipient_id=passenger.id,
        source_domain="identity",
        event_type="passenger.security.session_created",
        aggregate_type="passenger_account",
        aggregate_id=str(passenger.id),
        dedupe_key=dedupe_key,
        payload={
            "notification_type": "account_security",
            "title": "New sign-in",
            "body": "A sign-in occurred.",
            "resource_type": "passenger_session",
            "resource_reference": str(uuid4()),
        },
    )


def test_outbox_enqueue_is_idempotent_and_payload_is_allowlisted():
    engine, db = _db()
    try:
        passenger = _passenger(db)
        first = _enqueue(db, passenger)
        duplicate = _enqueue(db, passenger)
        assert first.id == duplicate.id
        assert first.status == "pending"
        assert "password" not in first.payload
    finally:
        db.close()
        engine.dispose()


def test_dispatcher_is_disabled_by_default(monkeypatch):
    engine, db = _db()
    try:
        passenger = _passenger(db)
        event = _enqueue(db, passenger)
        monkeypatch.setattr(settings, "notification_dispatcher_enabled", False)
        assert process_notification_outbox_event(db, event.id) == "disabled"
        assert db.query(PassengerNotification).count() == 0
    finally:
        db.close()
        engine.dispose()


def test_enabled_dispatcher_delivers_only_to_in_app_inbox(monkeypatch):
    engine, db = _db()
    try:
        passenger = _passenger(db)
        event = _enqueue(db, passenger)
        monkeypatch.setattr(settings, "notification_dispatcher_enabled", True)
        result = process_notification_outbox_event(db, event.id, worker_id="test-worker")
        db.flush()
        assert result == "delivered"
        assert db.query(PassengerNotification).filter_by(passenger_id=passenger.id).count() == 1
        attempt = db.scalar(select(NotificationDeliveryAttempt).where(
            NotificationDeliveryAttempt.outbox_event_id == event.id,
        ))
        assert attempt.channel == "in_app"
        assert attempt.status == "delivered"
    finally:
        db.close()
        engine.dispose()


def test_outbox_batch_requires_scheduler_and_dispatcher(monkeypatch):
    engine, db = _db()
    try:
        passenger = _passenger(db)
        _enqueue(db, passenger)
        monkeypatch.setattr(settings, "notification_dispatcher_enabled", True)
        monkeypatch.setattr(settings, "scheduler_enabled", False)
        assert claim_notification_outbox_batch(db, worker_id="test-worker") == []
    finally:
        db.close()
        engine.dispose()


def test_retry_backoff_and_dead_letter_threshold(monkeypatch):
    engine, db = _db()
    try:
        passenger = _passenger(db)
        event = _enqueue(db, passenger, dedupe_key="retry-event")
        monkeypatch.setattr(settings, "notification_max_attempts", 2)
        monkeypatch.setattr(settings, "notification_base_retry_seconds", 10)
        monkeypatch.setattr(settings, "notification_max_retry_seconds", 60)
        now = datetime(2026, 12, 2, tzinfo=UTC)
        first = schedule_notification_retry(db, event.id, error_code="temporary", now=now)
        assert first == "retry_wait"
        assert event.available_at == now + timedelta(seconds=10)
        second = schedule_notification_retry(db, event.id, error_code="still-failing", now=now)
        assert second == "dead_letter"
        assert db.query(NotificationDeliveryAttempt).filter_by(outbox_event_id=event.id).count() == 2
    finally:
        db.close()
        engine.dispose()


def test_replay_requires_dead_letter_and_records_audit():
    engine, db = _db()
    try:
        passenger = _passenger(db)
        event = _enqueue(db, passenger)
        event.status = "dead_letter"
        replayed = replay_dead_letter(db, event.id, actor_id="staff-1", reason="reviewed")
        assert replayed.status == "pending"
        assert replayed.last_error_code is None
        assert db.query(AuditEvent).filter_by(event_type="notification.outbox.replayed").count() == 1
    finally:
        db.close()
        engine.dispose()
