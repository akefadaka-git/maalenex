"""Read-only operational inventory for C3 evidence-deletion recovery."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.domains.cargo.evidence_lifecycle import (
    CargoDeliveryEvidence,
    CargoDeliveryEvidenceDeletionIntent,
    CargoDeliveryEvidenceDeletionRequest,
    CargoDeliveryEvidenceDestructionCertificate,
    CargoDeliveryEvidenceTombstone,
)

RECOVERY_STATES = (
    "prepared",
    "executing",
    "outcome_unknown",
    "confirmed_not_deleted",
    "confirmed_deleted",
    "completed",
    "cancelled",
    "manual_review",
)
STORAGE_OUTCOMES = ("unknown", "deleted", "not_deleted", "permanent_failure")
TERMINAL_STATES = ("completed", "cancelled")
OUTCOME_UNKNOWN_AGE = timedelta(minutes=15)
MANUAL_REVIEW_AGE = timedelta(hours=24)
MAX_FINDING_LIMIT = 500

# Only exact, reviewed persisted codes are classified. Everything else stays unknown.
_ERROR_CATEGORIES = {
    "storage_object_present_after_ambiguous_delete": "storage_error",
    "storage_target_mismatch": "configuration_error",
    "retry_refused_after_ambiguous_provider_outcome": "unknown",
    "governance_interlock_changed_before_storage": "unknown",
    "storage_response_unknown": "unknown",
    "storage_reconciliation_unknown": "unknown",
}


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _age_seconds(observed_at: datetime, occurred_at: datetime | None) -> int | None:
    timestamp = _utc(occurred_at)
    if timestamp is None:
        return None
    return max(0, int((observed_at - timestamp).total_seconds()))


def _safe_reference(value: Any) -> str:
    """Return a stable opaque correlation token, never a raw database identifier."""
    # Deterministic pseudonymization, not anonymization: stable and correlatable.
    # Consumers must treat this token as sensitive pseudonymous data.
    return sha256(str(value).encode("utf-8")).hexdigest()[:16]


def _count(db: Session, statement) -> int:
    value = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
    return int(value or 0)


def _append_findings(
    db: Session,
    *,
    statement,
    code: str,
    severity: str,
    observed_at: datetime,
    findings: list[dict[str, Any]],
    counts: dict[str, int],
    limit: int,
) -> None:
    total = _count(db, statement)
    counts[code] = total
    # Collect bounded candidates per diagnostic; global severity ordering is applied later.
    if limit == 0 or total == 0:
        return
    timestamp_column = statement.selected_columns[1]
    rows = db.execute(statement.order_by(timestamp_column.asc().nullsfirst()).limit(limit)).all()
    for reference, occurred_at in rows:
        findings.append({
            "code": code,
            "severity": severity,
            "observed_at": observed_at.isoformat(),
            "reference": _safe_reference(reference),
            "age_seconds": _age_seconds(observed_at, occurred_at),
        })


def build_recovery_observability_snapshot(
    db: Session,
    *,
    observed_at: datetime | None = None,
    finding_limit: int = 100,
    organization_id: UUID | None = None,
) -> dict[str, Any]:
    """Build a bounded read-only C3 recovery snapshot from persisted records.

    This function performs SELECT queries only. It does not commit, flush, mutate
    ORM entities, invoke storage adapters, or advance any recovery state.
    """
    observed = _utc(observed_at or datetime.now(UTC))
    if observed is None:
        raise ValueError("observed_at must be a timezone-aware datetime")
    if finding_limit < 1 or finding_limit > MAX_FINDING_LIMIT:
        raise ValueError(f"finding_limit must be between 1 and {MAX_FINDING_LIMIT}")

    Intent = CargoDeliveryEvidenceDeletionIntent
    Request = CargoDeliveryEvidenceDeletionRequest
    Evidence = CargoDeliveryEvidence
    Tombstone = CargoDeliveryEvidenceTombstone
    Certificate = CargoDeliveryEvidenceDestructionCertificate

    # Tenant scoping follows the canonical deletion-request -> evidence relationship.
    intent_scope = ()
    request_scope = ()
    if organization_id is not None:
        tenant_intents = (
            select(Intent.id)
            .join(Request, Request.id == Intent.deletion_request_id)
            .join(Evidence, Evidence.id == Request.evidence_id)
            .where(Evidence.carrier_organization_id == organization_id)
        )
        tenant_evidence = select(Evidence.id).where(
            Evidence.carrier_organization_id == organization_id
        )
        intent_scope = (Intent.id.in_(tenant_intents),)
        request_scope = (Request.evidence_id.in_(tenant_evidence),)

    state_rows = db.execute(
        select(Intent.state, func.count()).where(*intent_scope).group_by(Intent.state)
    ).all()
    state_counts = {state: 0 for state in RECOVERY_STATES}
    for state, count in state_rows:
        if state in state_counts:
            state_counts[state] = int(count)

    outcome_rows = db.execute(
        select(Intent.storage_outcome, func.count()).where(*intent_scope).group_by(Intent.storage_outcome)
    ).all()
    outcome_counts = {outcome: 0 for outcome in STORAGE_OUTCOMES}
    for outcome, count in outcome_rows:
        if outcome in outcome_counts:
            outcome_counts[outcome] = int(count)

    attempt_summary = db.execute(select(
        func.coalesce(func.sum(Intent.attempt_count), 0),
        func.count(Intent.id).filter(Intent.attempt_count > 0),
        func.max(Intent.started_at),
    ).where(*intent_scope)).one()

    active_lease_count = _count(db, select(Intent.id).where(
        Intent.lease_owner.is_not(None),
        Intent.lease_expires_at > observed,
        *intent_scope,
    ))
    expired_lease_count = _count(db, select(Intent.id).where(
        Intent.lease_owner.is_not(None),
        Intent.lease_expires_at.is_not(None),
        Intent.lease_expires_at <= observed,
        *intent_scope,
    ))
    unexpected_lease_count = _count(db, select(Intent.id).where(
        Intent.state != "executing",
        Intent.lease_owner.is_not(None),
        *intent_scope,
    ))

    pending_created_at = db.scalar(
        select(func.min(Request.created_at))
        .join(Intent, Intent.deletion_request_id == Request.id)
        .where(Intent.state.not_in(TERMINAL_STATES), *intent_scope, *request_scope)
    )
    unknown_updated_at = db.scalar(select(func.min(Intent.updated_at)).where(
        Intent.state == "outcome_unknown",
        *intent_scope,
    ))
    # updated_at is refreshed on intent changes. It is a conservative lower-bound
    # proxy: later edits may reset it, but request creation cannot inflate state age.
    manual_review_updated_at = db.scalar(select(func.min(Intent.updated_at)).where(
        Intent.state == "manual_review",
        *intent_scope,
    ))

    reconciliation_count = _count(db, select(Intent.id).where(Intent.reconciled_at.is_not(None), *intent_scope))
    last_reconciled = db.execute(
        select(Intent.reconciled_at, Intent.state, Intent.storage_outcome)
        .where(Intent.reconciled_at.is_not(None), *intent_scope)
        .order_by(Intent.reconciled_at.desc())
        .limit(1)
    ).first()

    error_rows = db.execute(
        select(Intent.last_error_code, func.count())
        .where(Intent.state == "manual_review", *intent_scope)
        .group_by(Intent.last_error_code)
    ).all()
    error_categories: dict[str, int] = {}
    for error_code, count in error_rows:
        category = _ERROR_CATEGORIES.get(error_code, "unknown")
        error_categories[category] = error_categories.get(category, 0) + int(count)

    findings: list[dict[str, Any]] = []
    finding_counts: dict[str, int] = {}

    _append_findings(
        db,
        statement=select(Intent.id, Intent.lease_expires_at).where(
            Intent.state == "executing",
            Intent.lease_owner.is_not(None),
            Intent.lease_expires_at <= observed,
            *intent_scope,
        ),
        code="C3-OBS-001",
        severity="warning",
        observed_at=observed,
        findings=findings,
        counts=finding_counts,
        limit=finding_limit,
    )
    _append_findings(
        db,
        statement=select(Intent.id, Intent.updated_at).where(
            Intent.state == "outcome_unknown",
            Intent.updated_at <= observed - OUTCOME_UNKNOWN_AGE,
            *intent_scope,
        ),
        code="C3-OBS-002",
        severity="warning",
        observed_at=observed,
        findings=findings,
        counts=finding_counts,
        limit=finding_limit,
    )
    _append_findings(
        db,
        statement=select(Intent.id, Intent.updated_at).where(
            Intent.state == "manual_review",
            Intent.updated_at <= observed - MANUAL_REVIEW_AGE,
            *intent_scope,
        ),
        code="C3-OBS-003",
        severity="warning",
        observed_at=observed,
        findings=findings,
        counts=finding_counts,
        limit=finding_limit,
    )
    _append_findings(
        db,
        statement=select(Request.id, Request.created_at)
        .outerjoin(Tombstone, Tombstone.deletion_request_id == Request.id)
        .where(Request.status == "completed", Tombstone.id.is_(None), *request_scope),
        code="C3-OBS-004",
        severity="critical",
        observed_at=observed,
        findings=findings,
        counts=finding_counts,
        limit=finding_limit,
    )
    _append_findings(
        db,
        statement=select(Request.id, Request.created_at)
        .join(Tombstone, Tombstone.deletion_request_id == Request.id)
        .outerjoin(Certificate, Certificate.tombstone_id == Tombstone.id)
        .where(
            Request.status == "completed",
            or_(
                Certificate.id.is_(None),
                Certificate.verification_status != "verified",
                Certificate.issued_at.is_(None),
            ),
            *request_scope,
        ),
        code="C3-OBS-005",
        severity="critical",
        observed_at=observed,
        findings=findings,
        counts=finding_counts,
        limit=finding_limit,
    )
    _append_findings(
        db,
        statement=select(Intent.id, Intent.updated_at)
        .join(Request, Request.id == Intent.deletion_request_id)
        .where(Intent.state == "completed", Request.status != "completed", *intent_scope),
        code="C3-OBS-006",
        severity="critical",
        observed_at=observed,
        findings=findings,
        counts=finding_counts,
        limit=finding_limit,
    )
    _append_findings(
        db,
        statement=select(Intent.id, Intent.lease_expires_at).where(
            Intent.state == "manual_review",
            Intent.lease_owner.is_not(None),
            Intent.lease_expires_at > observed,
            *intent_scope,
        ),
        code="C3-OBS-007",
        severity="warning",
        observed_at=observed,
        findings=findings,
        counts=finding_counts,
        limit=finding_limit,
    )
    evidence_deleted = or_(
        Evidence.lifecycle_state == "deleted",
        Evidence.storage_deleted_at.is_not(None),
    )
    evidence_conflict = or_(
        and_(
            Intent.state == "completed",
            or_(
                Evidence.lifecycle_state != "deleted",
                Evidence.storage_deleted_at.is_(None),
                Intent.storage_outcome != "deleted",
            ),
        ),
        and_(
            evidence_deleted,
            or_(
                Intent.state.not_in(("confirmed_deleted", "completed")),
                Intent.storage_outcome != "deleted",
            ),
        ),
    )
    _append_findings(
        db,
        statement=select(Intent.id, Intent.updated_at)
        .join(Request, Request.id == Intent.deletion_request_id)
        .join(Evidence, Evidence.id == Request.evidence_id)
        .where(evidence_conflict, *intent_scope),
        code="C3-OBS-008",
        severity="critical",
        observed_at=observed,
        findings=findings,
        counts=finding_counts,
        limit=finding_limit,
    )
    _append_findings(
        db,
        statement=select(Intent.id, Intent.updated_at)
        .outerjoin(Request, Request.id == Intent.deletion_request_id)
        .outerjoin(Evidence, Evidence.id == Request.evidence_id)
        .where(or_(
            Request.id.is_(None),
            Evidence.id.is_(None),
            and_(
                Intent.state == "executing",
                or_(
                    Intent.started_at.is_(None),
                    Intent.lease_owner.is_(None),
                    Intent.lease_expires_at.is_(None),
                ),
            ),
            and_(Request.status == "completed", Request.completed_at.is_(None)),
            and_(Intent.lease_owner.is_(None), Intent.lease_expires_at.is_not(None)),
            and_(Intent.lease_owner.is_not(None), Intent.lease_expires_at.is_(None)),
        ), *intent_scope),
        code="C3-OBS-009",
        severity="warning",
        observed_at=observed,
        findings=findings,
        counts=finding_counts,
        limit=finding_limit,
    )

    total_findings = sum(finding_counts.values())
    severity_order = {"critical": 0, "warning": 1}
    findings.sort(key=lambda finding: (
        severity_order.get(finding["severity"], 2),
        finding["age_seconds"] is None,
        -(finding["age_seconds"] or 0),
        finding["code"],
        finding["reference"],
    ))
    findings = findings[:finding_limit]
    return {
        "observed_at": observed.isoformat(),
        "scope": "c3_recovery",
        "reference_policy": {
            "kind": "pseudonymized_correlation_token",
            "algorithm": "unkeyed SHA-256 truncated to 16 hexadecimal characters (64 bits)",
            "keyed": False,
            "stable_across_snapshots": True,
            "anonymization": False,
            "handling": "Treat as sensitive pseudonymous data; do not use as metric labels or publish externally.",
        },
        "summary": {
            "intent_counts_by_state": state_counts,
            "intent_count": sum(state_counts.values()),
            "attempt_count_sum": int(attempt_summary[0] or 0),
            "intents_with_attempts": int(attempt_summary[1] or 0),
            "latest_started_at": (
                _utc(attempt_summary[2]).isoformat() if attempt_summary[2] else None
            ),
            "active_lease_count": active_lease_count,
            "expired_lease_count": expired_lease_count,
            "unexpected_retained_lease_count": unexpected_lease_count,
            "manual_review_count": state_counts["manual_review"],
            "integrity_finding_count": sum(
                finding_counts.get(code, 0)
                for code in ("C3-OBS-004", "C3-OBS-005", "C3-OBS-006", "C3-OBS-008", "C3-OBS-009")
            ),
        },
        "aging": {
            "oldest_pending_seconds": _age_seconds(observed, pending_created_at),
            "outcome_unknown_count": state_counts["outcome_unknown"],
            "oldest_outcome_unknown_seconds": _age_seconds(observed, unknown_updated_at),
            "manual_review_oldest_seconds": _age_seconds(observed, manual_review_updated_at),
        },
        "provider_outcomes": outcome_counts,
        "attempts": {
            "attempt_count_sum": int(attempt_summary[0] or 0),
            "intents_with_attempts": int(attempt_summary[1] or 0),
            "latest_started_at": (
                _utc(attempt_summary[2]).isoformat() if attempt_summary[2] else None
            ),
            "history_available": False,
        },
        "reconciliation": {
            "reconciled_intent_count": reconciliation_count,
            "last_reconciled_at": (
                _utc(last_reconciled[0]).isoformat() if last_reconciled else None
            ),
            "last_reconciled_state": last_reconciled[1] if last_reconciled else None,
            "last_reconciled_outcome": last_reconciled[2] if last_reconciled else None,
            "separate_event_ledger_available": False,
        },
        "manual_review_error_categories": error_categories,
        "integrity_findings": findings,
        "finding_counts_by_code": finding_counts,
        "findings_truncated": len(findings) < total_findings,
    }
