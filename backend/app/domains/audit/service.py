"""Append-only audit event creation with bounded, recursive metadata redaction."""
from collections.abc import Mapping
from uuid import UUID

from sqlalchemy.orm import Session

from app.domains.audit.models import AuditEvent

_SENSITIVE_KEYS = (
    "password", "secret", "token", "authorization", "phone", "email", "qr",
    "credential", "session", "cookie", "csrf", "api_key", "private_key",
    "national_id", "passport", "birth_date", "date_of_birth", "address",
    "evidence_reference", "object_key", "storage_key", "object_uri",
    "presigned_url", "upload_url", "download_url",
)
_MAX_DEPTH = 8
_MAX_ITEMS = 100
_MAX_STRING_LENGTH = 512


def _redact_value(value, *, depth: int):
    if depth > _MAX_DEPTH:
        return "[TRUNCATED]"
    if isinstance(value, Mapping):
        return redact_metadata(value, _depth=depth)
    if isinstance(value, (list, tuple)):
        items = [_redact_value(item, depth=depth + 1) for item in value[:_MAX_ITEMS]]
        if len(value) > _MAX_ITEMS:
            items.append("[TRUNCATED]")
        return items
    if isinstance(value, str):
        return value[:_MAX_STRING_LENGTH]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    # Never stringify arbitrary objects: their repr may contain credentials or PII.
    return "[UNSUPPORTED]"


def redact_metadata(value: Mapping | None, *, _depth: int = 0) -> dict:
    """Redact sensitive keys recursively and bound depth, collection size and strings."""
    if _depth > _MAX_DEPTH:
        return {"_redaction": "[TRUNCATED]"}
    safe = {}
    for key, item in list((value or {}).items())[:_MAX_ITEMS]:
        key_text = str(key)
        normalized_key = key_text.lower().replace("-", "_").replace(".", "_")
        if any(marker in normalized_key for marker in _SENSITIVE_KEYS):
            safe[key_text[:100]] = "[REDACTED]"
        else:
            safe[key_text[:100]] = _redact_value(item, depth=_depth + 1)
    if len(value or {}) > _MAX_ITEMS:
        safe["_redaction"] = "[TRUNCATED]"
    return safe


def record_event(
    db: Session, *, event_type: str, actor_type: str, actor_id: str | None,
    resource_type: str, resource_id: str | None, action: str, outcome: str,
    organization_id: UUID | None = None, actor_role_snapshot: str | None = None,
    reason_code: str | None = None, request_id: str | None = None,
    correlation_id: str | None = None, metadata: dict | None = None,
) -> AuditEvent:
    event = AuditEvent(
        event_type=event_type, actor_type=actor_type, actor_id=actor_id,
        actor_role_snapshot=actor_role_snapshot, organization_id=organization_id,
        resource_type=resource_type, resource_id=resource_id, action=action,
        outcome=outcome, reason_code=reason_code, request_id=request_id,
        correlation_id=correlation_id, metadata_redacted=redact_metadata(metadata),
    )
    db.add(event)
    return event
