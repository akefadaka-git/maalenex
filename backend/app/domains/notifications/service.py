"""Transactional notification inbox and outbox services."""
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.domains.audit.service import record_event, redact_metadata
from app.domains.notifications.models import NotificationDeliveryAttempt, NotificationOutboxEvent
from app.domains.passengers.models import PassengerNotification, PassengerNotificationPreference

_ALLOWED_PAYLOAD_KEYS = {"notification_type", "title", "body", "resource_type", "resource_reference", "template_key", "locale"}


def get_preferences(db: Session, passenger_id: UUID) -> PassengerNotificationPreference:
    prefs = db.scalar(select(PassengerNotificationPreference).where(
        PassengerNotificationPreference.passenger_id == passenger_id,
    ).with_for_update())
    if prefs is None:
        prefs = PassengerNotificationPreference(
            passenger_id=passenger_id, in_app_enabled=True, email_enabled=False, sms_enabled=False,
        )
        db.add(prefs)
        db.flush()
    return prefs


def create_notification(
    db: Session, *, passenger_id: UUID, notification_type: str, title: str,
    body: str, dedupe_key: str, resource_type: str | None = None,
    resource_reference: str | None = None,
) -> PassengerNotification | None:
    prefs = db.scalar(select(PassengerNotificationPreference).where(
        PassengerNotificationPreference.passenger_id == passenger_id,
    ))
    if prefs is not None and not prefs.in_app_enabled:
        return None
    existing = db.scalar(select(PassengerNotification).where(
        PassengerNotification.passenger_id == passenger_id,
        PassengerNotification.dedupe_key == dedupe_key,
    ))
    if existing is not None:
        return existing
    item = PassengerNotification(
        passenger_id=passenger_id, notification_type=notification_type, title=title,
        body=body, resource_type=resource_type, resource_reference=resource_reference,
        dedupe_key=dedupe_key,
    )
    db.add(item)
    db.flush()
    return item


def list_notifications(db: Session, passenger_id: UUID, *, limit: int = 50) -> dict[str, Any]:
    bounded_limit = max(1, min(limit, 100))
    items = db.scalars(select(PassengerNotification).where(
        PassengerNotification.passenger_id == passenger_id,
    ).order_by(PassengerNotification.created_at.desc()).limit(bounded_limit)).all()
    unread_count = db.scalar(select(func.count()).select_from(PassengerNotification).where(
        PassengerNotification.passenger_id == passenger_id,
        PassengerNotification.read_at.is_(None),
    )) or 0
    return {"items": [notification_payload(item) for item in items], "unread_count": unread_count}


def notification_payload(item: PassengerNotification) -> dict[str, Any]:
    return {
        "id": str(item.id), "notification_type": item.notification_type,
        "title": item.title, "body": item.body, "resource_type": item.resource_type,
        "resource_reference": item.resource_reference, "read": item.read_at is not None,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


def mark_notification_read(db: Session, passenger_id: UUID, notification_id: UUID) -> PassengerNotification | None:
    item = db.scalar(select(PassengerNotification).where(
        PassengerNotification.id == notification_id,
        PassengerNotification.passenger_id == passenger_id,
    ).with_for_update())
    if item is None:
        return None
    if item.read_at is None:
        item.read_at = datetime.now(UTC)
        record_event(
            db, event_type="passenger.notification.read", actor_type="passenger",
            actor_id=str(passenger_id), resource_type="passenger_notification",
            resource_id=str(item.id), action="read", outcome="success",
        )
    return item


def enqueue_notification_event(
    db: Session, *, recipient_type: str, recipient_id: UUID, source_domain: str,
    event_type: str, aggregate_type: str, aggregate_id: str, dedupe_key: str,
    payload: dict[str, Any], organization_id: UUID | None = None,
) -> NotificationOutboxEvent:
    if recipient_type not in {"passenger", "user", "organization", "system"}:
        raise ValueError("Unsupported notification recipient type.")
    if not dedupe_key or len(dedupe_key) > 160:
        raise ValueError("Notification dedupe key is required and must be at most 160 characters.")
    if set(payload) - _ALLOWED_PAYLOAD_KEYS:
        raise ValueError("Notification payload contains unsupported fields.")
    existing = db.scalar(select(NotificationOutboxEvent).where(NotificationOutboxEvent.dedupe_key == dedupe_key))
    if existing is not None:
        return existing
    item = NotificationOutboxEvent(
        organization_id=organization_id, recipient_type=recipient_type, recipient_id=recipient_id,
        source_domain=source_domain, event_type=event_type, schema_version="v1",
        aggregate_type=aggregate_type, aggregate_id=aggregate_id,
        payload=redact_metadata(payload), dedupe_key=dedupe_key,
        status="pending", available_at=datetime.now(UTC),
    )
    try:
        with db.begin_nested():
            db.add(item)
            db.flush()
        return item
    except IntegrityError:
        existing = db.scalar(select(NotificationOutboxEvent).where(NotificationOutboxEvent.dedupe_key == dedupe_key))
        if existing is None:
            raise
        return existing


def claim_notification_outbox_batch(
    db: Session, *, worker_id: str, batch_size: int | None = None, now: datetime | None = None,
) -> list[NotificationOutboxEvent]:
    if not settings.scheduler_enabled or not settings.notification_dispatcher_enabled:
        return []
    current = now or datetime.now(UTC)
    limit = batch_size or settings.notification_batch_size
    rows = db.scalars(select(NotificationOutboxEvent).where(or_(
        (NotificationOutboxEvent.status.in_(("pending", "retry_wait"))) & (NotificationOutboxEvent.available_at <= current),
        (NotificationOutboxEvent.status == "leased") & (NotificationOutboxEvent.lease_expires_at <= current),
    )).order_by(NotificationOutboxEvent.created_at).limit(limit).with_for_update(skip_locked=True)).all()
    for item in rows:
        item.status = "leased"
        item.lease_owner = worker_id
        item.lease_expires_at = current + timedelta(seconds=settings.notification_lease_seconds)
    db.flush()
    return rows


def process_notification_outbox_event(
    db: Session, event_id: UUID, *, worker_id: str = "manual-dispatch", now: datetime | None = None,
) -> str:
    if not settings.notification_dispatcher_enabled:
        return "disabled"
    current = now or datetime.now(UTC)
    item = db.scalar(select(NotificationOutboxEvent).where(NotificationOutboxEvent.id == event_id).with_for_update())
    if item is None:
        return "missing"
    if item.status in {"delivered", "suppressed", "dead_letter", "cancelled"}:
        return item.status
    if item.available_at > current:
        return item.status
    if item.status == "leased" and item.lease_owner not in {None, worker_id}:
        return "leased"
    item.status = "leased"
    item.lease_owner = worker_id
    item.lease_expires_at = current + timedelta(seconds=settings.notification_lease_seconds)
    item.attempt_count += 1
    attempt = NotificationDeliveryAttempt(
        outbox_event_id=item.id, channel="in_app", provider_key="internal",
        attempt_number=item.attempt_count, status="started", started_at=current,
        request_metadata_redacted={"source_domain": item.source_domain, "event_type": item.event_type},
    )
    db.add(attempt)
    try:
        if item.recipient_type != "passenger":
            status = "suppressed"
        else:
            payload = item.payload
            notification = create_notification(
                db, passenger_id=item.recipient_id,
                notification_type=str(payload.get("notification_type", "general")),
                title=str(payload.get("title", "Account notification")),
                body=str(payload.get("body", "You have a new notification.")),
                dedupe_key=f"outbox:{sha256(item.dedupe_key.encode()).hexdigest()}",
                resource_type=payload.get("resource_type"),
                resource_reference=payload.get("resource_reference"),
            )
            status = "delivered" if notification is not None else "suppressed"
        attempt.status = status
        attempt.completed_at = current
        item.status = status
        item.processed_at = current
        item.lease_owner = None
        item.lease_expires_at = None
        item.last_error_code = None
    except (ValueError, TypeError) as exc:
        attempt.error_class = type(exc).__name__
        attempt.error_code = "invalid_notification_payload"
        attempt.completed_at = current
        item.last_error_code = attempt.error_code
        if item.attempt_count >= settings.notification_max_attempts:
            item.status = "dead_letter"
            attempt.status = "dead_letter"
        else:
            delay = min(settings.notification_base_retry_seconds * (2 ** (item.attempt_count - 1)), settings.notification_max_retry_seconds)
            item.status = "retry_wait"
            item.available_at = current + timedelta(seconds=delay)
            attempt.status = "retry_wait"
            attempt.next_attempt_at = item.available_at
        item.lease_owner = None
        item.lease_expires_at = None
    db.flush()
    return item.status



def process_notification_outbox_batch(
    db: Session, *, worker_id: str, batch_size: int | None = None,
) -> dict[str, int]:
    events = claim_notification_outbox_batch(
        db, worker_id=worker_id, batch_size=batch_size,
    )
    counts = {"claimed": len(events), "delivered": 0, "suppressed": 0, "retry_wait": 0, "dead_letter": 0}
    for event in events:
        status = process_notification_outbox_event(db, event.id, worker_id=worker_id)
        if status in counts:
            counts[status] += 1
    return counts


def schedule_notification_retry(
    db: Session, event_id: UUID, *, error_code: str, error_class: str = "transient",
    now: datetime | None = None,
) -> str:
    current = now or datetime.now(UTC)
    item = db.scalar(select(NotificationOutboxEvent).where(
        NotificationOutboxEvent.id == event_id,
    ).with_for_update())
    if item is None:
        return "missing"
    item.attempt_count += 1
    if item.attempt_count >= settings.notification_max_attempts:
        item.status = "dead_letter"
        next_attempt = None
    else:
        delay = min(
            settings.notification_base_retry_seconds * (2 ** (item.attempt_count - 1)),
            settings.notification_max_retry_seconds,
        )
        next_attempt = current + timedelta(seconds=delay)
        item.status = "retry_wait"
        item.available_at = next_attempt
    item.last_error_code = error_code[:64]
    item.lease_owner = None
    item.lease_expires_at = None
    db.add(NotificationDeliveryAttempt(
        outbox_event_id=item.id, channel="in_app", provider_key="internal",
        attempt_number=item.attempt_count, status=item.status,
        error_class=error_class[:64], error_code=error_code[:64],
        started_at=current, completed_at=current, next_attempt_at=next_attempt,
    ))
    db.flush()
    return item.status


def replay_dead_letter(db: Session, event_id: UUID, *, actor_id: str, reason: str) -> NotificationOutboxEvent:
    item = db.scalar(select(NotificationOutboxEvent).where(NotificationOutboxEvent.id == event_id).with_for_update())
    if item is None:
        raise ValueError("Notification outbox event not found.")
    if item.status != "dead_letter":
        raise ValueError("Only dead-letter events can be replayed.")
    item.status = "pending"
    item.available_at = datetime.now(UTC)
    item.last_error_code = None
    item.lease_owner = None
    item.lease_expires_at = None
    record_event(
        db, event_type="notification.outbox.replayed", actor_type="staff",
        actor_id=actor_id, resource_type="notification_outbox_event",
        resource_id=str(item.id), action="replay", outcome="success",
        metadata={"reason": reason[:200]},
    )
    db.flush()
    return item
