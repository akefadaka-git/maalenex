"""Bounded, read-only audit history for one C3 evidence-deletion request."""

import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.domains.audit.models import AuditEvent
from app.domains.cargo.evidence_lifecycle import (
    CargoDeliveryEvidence,
    CargoDeliveryEvidenceDeletionRequest,
)

CORE_EVENT_TYPES = (
    "cargo.delivery_evidence.deletion_requested",
    "cargo.delivery_evidence.deletion_decision_denied",
    "cargo.delivery_evidence.deletion_intent_prepared",
    "cargo.delivery_evidence.deletion_recovery_required",
    "cargo.delivery_evidence.deletion_completed",
    "cargo.delivery_evidence.deletion_verified",
    "cargo.delivery_evidence.deletion_approved",
    "cargo.delivery_evidence.deletion_execution_started",
    "cargo.delivery_evidence.deletion_provider_outcome",
    "cargo.delivery_evidence.deletion_reconciliation_started",
    "cargo.delivery_evidence.deletion_reconciliation_completed",
    "cargo.delivery_evidence.deletion_manual_review_entered",
    "cargo.delivery_evidence.deletion_cancelled",
)
MAX_HISTORY_EVENTS = 200
MAX_HISTORY_WINDOW_DAYS = 3650
_OPERATION_KEY = re.compile(r"cargo-evidence-delete:v1:([0-9a-fA-F-]{36})\Z")
_SAFE_ROLE = re.compile(r"[A-Za-z0-9_.:-]{1,64}\Z")

# Coverage describes the producer contract, not whether a row happened to be found.
PRODUCER_COVERAGE = {
    "deletion_requested": "unverified",
    "deletion_decision_denied": "unverified",
    "deletion_intent_prepared": "unverified",
    "deletion_recovery_required": "unverified",
    "deletion_completed": "unverified",
    "deletion_verified": "verified",
    "deletion_approved": "verified",
    "deletion_execution_started": "verified",
    "deletion_provider_outcome": "verified",
    "deletion_reconciliation_started": "verified",
    "deletion_reconciliation_completed": "verified",
    "deletion_manual_review_entered": "verified",
    "deletion_cancelled": "verified",
}
_SAFE_REASON_CODES = {
    "storage_target_not_provable",
    "storage_target_mismatch",
    "reconciliation_outcome_ambiguous",
    "retry_refused_after_ambiguous_provider_outcome",
    "governance_interlock_changed_before_storage",
    "fresh_policy_or_primary_copy_validation_failed",
    "fresh_deletion_decision_blocked",
    "decision_input_invalid",
}
_SAFE_OUTCOMES = {
    "success", "denied", "blocked", "started", "deleted", "not_deleted",
    "unknown", "manual_review", "cancelled", "permanent_failure",
}
_SAFE_ACTOR_TYPES = {"staff", "system", "service"}


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("timestamps must be timezone-aware")
    return value.astimezone(UTC)


def _opaque_reference(value: UUID) -> str:
    # Stable pseudonym, not anonymization. Treat as sensitive pseudonymous data.
    return sha256(str(value).encode("utf-8")).hexdigest()[:16]


def _legacy_operation_request(metadata: object) -> UUID | None:
    if not isinstance(metadata, dict):
        return None
    value = metadata.get("operation_key")
    if not isinstance(value, str):
        return None
    match = _OPERATION_KEY.fullmatch(value)
    if match is None:
        return None
    try:
        return UUID(match.group(1))
    except ValueError:
        return None


def _project_event(row, request_id: UUID, evidence_request_count: int) -> dict | None:
    (
        event_id, event_type, occurred_at, actor_type, actor_role_snapshot,
        reason_code, outcome, resource_type, resource_id, correlation_id, metadata,
    ) = row
    if resource_type == "cargo_delivery_evidence_deletion_request":
        if resource_id != str(request_id):
            return None
        # A conflicting correlation field is a data-integrity ambiguity.
        correlation_status = (
            "ambiguous" if correlation_id not in (None, str(request_id)) else "exact"
        )
    elif resource_type == "cargo_delivery_evidence":
        operation_request = _legacy_operation_request(metadata)
        if operation_request is not None:
            if operation_request != request_id:
                return None
            correlation_status = "legacy_exact"
        elif evidence_request_count == 1:
            correlation_status = "legacy_exact"
        else:
            correlation_status = "ambiguous"
    else:
        return None

    suffix = event_type.removeprefix("cargo.delivery_evidence.")
    role = (
        actor_role_snapshot
        if isinstance(actor_role_snapshot, str) and _SAFE_ROLE.fullmatch(actor_role_snapshot)
        else None
    )
    safe_reason = reason_code if reason_code in _SAFE_REASON_CODES else None
    return {
        "event_reference": _opaque_reference(event_id),
        "event_type": event_type,
        "action": suffix,
        "occurred_at": occurred_at.isoformat(),
        "actor_type": actor_type if actor_type in _SAFE_ACTOR_TYPES else "other",
        "actor_role": role,
        "outcome": outcome if outcome in _SAFE_OUTCOMES else "other",
        "reason_code": safe_reason,
        "correlation_status": correlation_status,
    }


def build_deletion_audit_history(
    db: Session,
    *,
    deletion_request_id: UUID,
    observed_at: datetime | None = None,
    window_days: int = 3650,
    max_events: int = 100,
    organization_id: UUID | None = None,
) -> dict:
    """Return a bounded event projection using SELECT statements only.

    Raw actor/resource/request/correlation identifiers and metadata are never
    returned. Legacy evidence-scoped events are attached only through an exact
    operation_key or when the evidence has exactly one deletion request.
    """
    observed = _as_utc(observed_at or datetime.now(UTC))
    if not 1 <= window_days <= MAX_HISTORY_WINDOW_DAYS:
        raise ValueError(f"window_days must be between 1 and {MAX_HISTORY_WINDOW_DAYS}")
    if not 1 <= max_events <= MAX_HISTORY_EVENTS:
        raise ValueError(f"max_events must be between 1 and {MAX_HISTORY_EVENTS}")

    request_query = select(
        CargoDeliveryEvidenceDeletionRequest.id,
        CargoDeliveryEvidenceDeletionRequest.evidence_id,
    ).where(CargoDeliveryEvidenceDeletionRequest.id == deletion_request_id)
    if organization_id is not None:
        request_query = request_query.join(
            CargoDeliveryEvidence,
            CargoDeliveryEvidence.id == CargoDeliveryEvidenceDeletionRequest.evidence_id,
        ).where(CargoDeliveryEvidence.carrier_organization_id == organization_id)
    request_row = db.execute(request_query).one_or_none()
    if request_row is None:
        raise LookupError("deletion request not found")

    request_id = request_row.id
    evidence_id = request_row.evidence_id
    evidence_request_count = int(db.scalar(
        select(func.count(CargoDeliveryEvidenceDeletionRequest.id)).where(
            CargoDeliveryEvidenceDeletionRequest.evidence_id == evidence_id,
        )
    ) or 0)

    window_start = observed - timedelta(days=window_days)
    identity_filter = or_(
        and_(
            AuditEvent.resource_type == "cargo_delivery_evidence_deletion_request",
            AuditEvent.resource_id == str(request_id),
        ),
        and_(
            AuditEvent.resource_type == "cargo_delivery_evidence",
            AuditEvent.resource_id == str(evidence_id),
        ),
    )
    filters = (
        AuditEvent.event_type.in_(CORE_EVENT_TYPES),
        AuditEvent.occurred_at >= window_start,
        AuditEvent.occurred_at <= observed,
        identity_filter,
    )
    if organization_id is not None:
        filters = (*filters, AuditEvent.organization_id == organization_id)
    total_count = int(db.scalar(
        select(func.count(AuditEvent.id)).where(*filters)
    ) or 0)

    rows = db.execute(
        select(
            AuditEvent.id,
            AuditEvent.event_type,
            AuditEvent.occurred_at,
            AuditEvent.actor_type,
            AuditEvent.actor_role_snapshot,
            AuditEvent.reason_code,
            AuditEvent.outcome,
            AuditEvent.resource_type,
            AuditEvent.resource_id,
            AuditEvent.correlation_id,
            AuditEvent.metadata_redacted,
        )
        .where(*filters)
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .limit(max_events + 1)
    ).all()

    projected = [
        item for row in rows[:max_events]
        if (item := _project_event(row, request_id, evidence_request_count)) is not None
    ]
    projected.reverse()
    coverage = dict(PRODUCER_COVERAGE)
    complete = all(value == "verified" for value in coverage.values())
    coverage_counts = {status: sum(value == status for value in coverage.values()) for status in ("verified", "partial", "missing", "unverified")}
    return {
        "scope": "c3_deletion_request_audit_history",
        "observed_at": observed.isoformat(),
        "window": {
            "start": window_start.isoformat(),
            "end": observed.isoformat(),
            "days": window_days,
        },
        "operation_reference": _opaque_reference(request_id),
        "events": projected,
        "returned_event_count": len(projected),
        "candidate_source_event_count": total_count,
        "truncated": total_count > max_events,
        "producer_coverage": coverage,
        "producer_coverage_counts": coverage_counts,
        "history_completeness": "complete" if complete else "incomplete",
        "zero_rows_proves_no_activity": False,
        "correlation_policy": {
            "canonical_resource_pair": "exact",
            "legacy_operation_key": "legacy_exact_only_on_exact_versioned_UUID_match",
            "single_request_evidence_fallback": "legacy_exact",
            "multiple_request_evidence_fallback": "ambiguous",
            "request_id_column_used": False,
            "timestamp_inference_used": False,
        },
        "projection_policy": "explicit_allowlist; raw metadata and raw identifiers excluded",
        "reference_policy": {
            "algorithm": "unkeyed SHA-256 truncated to 16 hexadecimal characters (64 bits)",
            "anonymization": False,
            "handling": "Treat as sensitive pseudonymous data; do not publish externally.",
        },
    }
