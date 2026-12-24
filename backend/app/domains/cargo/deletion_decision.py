"""Deterministic, persistence-agnostic C3 deletion decision contract.

Callers must build a fresh DeletionFacts value from current persisted state at
each boundary, especially immediately before object-storage deletion.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

DELETION_DECISION_VERSION = "cargo-deletion-v1"


class DeletionBlocker(StrEnum):
    DECISION_INPUT_INVALID = "decision_input_invalid"
    DELETION_DISABLED = "deletion_disabled"
    EVIDENCE_MISSING = "evidence_missing"
    EVIDENCE_ALREADY_DELETED = "evidence_already_deleted"
    RETENTION_OBLIGATION_UNRESOLVED = "retention_obligation_unresolved"
    RIGHTS_REQUEST_OPEN = "rights_request_open"
    LEGAL_HOLD_ACTIVE = "legal_hold_active"
    DPO_SUSPENSION_ACTIVE = "dpo_suspension_active"
    CLASSIFICATION_INCOMPLETE = "classification_incomplete"
    SENSITIVE_REVIEW_INCOMPLETE = "sensitive_review_incomplete"
    RETENTION_POLICY_UNAPPROVED = "retention_policy_unapproved"
    RETENTION_NOT_EXPIRED = "retention_not_expired"
    COPY_INVENTORY_INCOMPLETE = "copy_inventory_incomplete"
    SECONDARY_COPY_PRESENT = "secondary_copy_present"
    PRIMARY_COPY_UNAVAILABLE = "primary_copy_unavailable"
    REQUEST_STATE_INVALID = "request_state_invalid"
    REQUESTER_APPROVER_NOT_DISTINCT = "requester_approver_not_distinct"
    VERIFIER_APPROVER_NOT_DISTINCT = "verifier_approver_not_distinct"
    REQUESTER_VERIFIER_NOT_DISTINCT = "requester_verifier_not_distinct"


@dataclass(frozen=True, slots=True)
class DeletionFacts:
    deletion_enabled: bool
    evidence_exists: bool
    already_deleted: bool
    retention_obligations_resolved: bool
    rights_requests_clear: bool
    legal_holds_clear: bool
    dpo_suspensions_clear: bool
    classification_complete: bool
    sensitive_review_complete: bool
    retention_policy_approved: bool
    retention_expired: bool
    copy_inventory_complete: bool
    secondary_copies_clear: bool
    primary_copy_available: bool
    request_executable: bool
    requester_id: str | None
    verifier_id: str | None
    approver_id: str | None


@dataclass(frozen=True, slots=True)
class DeletionDecision:
    allowed: bool
    decision_code: str
    reason_codes: tuple[str, ...]
    policy_version: str = DELETION_DECISION_VERSION


def evaluate_deletion(facts: DeletionFacts) -> DeletionDecision:
    """Return all blockers in fixed precedence; only an empty set permits deletion."""
    boolean_fields = (
        facts.deletion_enabled, facts.evidence_exists, facts.already_deleted,
        facts.retention_obligations_resolved, facts.rights_requests_clear,
        facts.legal_holds_clear, facts.dpo_suspensions_clear,
        facts.classification_complete, facts.sensitive_review_complete,
        facts.retention_policy_approved, facts.retention_expired,
        facts.copy_inventory_complete, facts.secondary_copies_clear,
        facts.primary_copy_available, facts.request_executable,
    )
    checks = (
        (any(type(value) is not bool for value in boolean_fields), DeletionBlocker.DECISION_INPUT_INVALID),
        (not facts.deletion_enabled, DeletionBlocker.DELETION_DISABLED),
        (not facts.evidence_exists, DeletionBlocker.EVIDENCE_MISSING),
        (facts.already_deleted, DeletionBlocker.EVIDENCE_ALREADY_DELETED),
        (not facts.retention_obligations_resolved, DeletionBlocker.RETENTION_OBLIGATION_UNRESOLVED),
        (not facts.rights_requests_clear, DeletionBlocker.RIGHTS_REQUEST_OPEN),
        (not facts.legal_holds_clear, DeletionBlocker.LEGAL_HOLD_ACTIVE),
        (not facts.dpo_suspensions_clear, DeletionBlocker.DPO_SUSPENSION_ACTIVE),
        (not facts.classification_complete, DeletionBlocker.CLASSIFICATION_INCOMPLETE),
        (not facts.sensitive_review_complete, DeletionBlocker.SENSITIVE_REVIEW_INCOMPLETE),
        (not facts.retention_policy_approved, DeletionBlocker.RETENTION_POLICY_UNAPPROVED),
        (not facts.retention_expired, DeletionBlocker.RETENTION_NOT_EXPIRED),
        (not facts.copy_inventory_complete, DeletionBlocker.COPY_INVENTORY_INCOMPLETE),
        (not facts.secondary_copies_clear, DeletionBlocker.SECONDARY_COPY_PRESENT),
        (not facts.primary_copy_available, DeletionBlocker.PRIMARY_COPY_UNAVAILABLE),
        (not facts.request_executable, DeletionBlocker.REQUEST_STATE_INVALID),
        (
            not facts.requester_id or not facts.approver_id
            or facts.requester_id == facts.approver_id,
            DeletionBlocker.REQUESTER_APPROVER_NOT_DISTINCT,
        ),
        (
            not facts.verifier_id or not facts.approver_id
            or facts.verifier_id == facts.approver_id,
            DeletionBlocker.VERIFIER_APPROVER_NOT_DISTINCT,
        ),
        (
            not facts.requester_id or not facts.verifier_id
            or facts.requester_id == facts.verifier_id,
            DeletionBlocker.REQUESTER_VERIFIER_NOT_DISTINCT,
        ),
    )
    reasons = tuple(code.value for blocked, code in checks if blocked)
    return DeletionDecision(
        allowed=not reasons,
        decision_code=reasons[0] if reasons else "deletion_allowed",
        reason_codes=reasons,
    )



def build_deletion_facts(
    db,
    *,
    evidence,
    deletion_request,
    approver_id,
    now,
    deletion_enabled,
):
    """Build a fresh fail-closed snapshot from persisted cargo governance records.

    All reads are intentionally performed for each call. Call inside the final
    approval transaction after locking the deletion request and evidence rows.
    """
    from sqlalchemy import select

    from app.domains.cargo.evidence_lifecycle import (
        CargoDeliveryEvidenceClassification,
        CargoDeliveryEvidenceCopyInventory,
        CargoDeliveryEvidenceHold,
        CargoDeliveryEvidenceRetentionAssessment,
        CargoDeliveryEvidenceRetentionPolicy,
    )
    from app.domains.cargo.governance_interlocks import (
        DPO_SUSPENSION_PREFIX,
        has_blocking_rights_request,
    )

    if evidence is None:
        return None

    classification = db.scalar(
        select(CargoDeliveryEvidenceClassification)
        .where(CargoDeliveryEvidenceClassification.evidence_id == evidence.id)
        .order_by(
            CargoDeliveryEvidenceClassification.created_at.desc(),
            CargoDeliveryEvidenceClassification.id.desc(),
        )
        .limit(1)
        .with_for_update()
    )
    assessment = db.scalar(
        select(CargoDeliveryEvidenceRetentionAssessment)
        .where(CargoDeliveryEvidenceRetentionAssessment.evidence_id == evidence.id)
        .order_by(
            CargoDeliveryEvidenceRetentionAssessment.created_at.desc(),
            CargoDeliveryEvidenceRetentionAssessment.assessed_at.desc(),
            CargoDeliveryEvidenceRetentionAssessment.id.desc(),
        )
        .limit(1)
        .with_for_update()
    )
    policy = None
    if evidence.retention_policy_version:
        policy = db.scalar(
            select(CargoDeliveryEvidenceRetentionPolicy).where(
                CargoDeliveryEvidenceRetentionPolicy.version == evidence.retention_policy_version,
                CargoDeliveryEvidenceRetentionPolicy.status == "active",
            ).with_for_update()
        )
    holds = db.scalars(
        select(CargoDeliveryEvidenceHold).where(
            CargoDeliveryEvidenceHold.evidence_id == evidence.id,
            CargoDeliveryEvidenceHold.released_at.is_(None),
        ).with_for_update()
    ).all()
    copies = db.scalars(
        select(CargoDeliveryEvidenceCopyInventory)
        .where(CargoDeliveryEvidenceCopyInventory.evidence_id == evidence.id)
        .order_by(CargoDeliveryEvidenceCopyInventory.copy_class,
                  CargoDeliveryEvidenceCopyInventory.object_key_reference)
    ).all()

    policy_approved = policy is not None and all(
        getattr(policy, field, None) is not None
        for field in (
            "retention_months", "legal_validation_reference", "validated_by",
            "legal_validated_at", "dpo_review_reference", "dpo_reviewed_by",
            "dpo_reviewed_at", "owner_decision_reference", "owner_approved_by",
            "owner_approved_at", "activated_by", "activated_at",
        )
    )
    classification_complete = (
        classification is not None
        and classification.status == "reviewed"
        and evidence.classification_status == "ordinary"
        and evidence.retention_dpo_reviewed_at is not None
    )
    sensitive_review_complete = (
        classification_complete
        and (
            not classification.sensitive_data_overlay
            or (
                classification.reviewed_by is not None
                and classification.reviewed_at is not None
                and classification.reviewed_by != classification.classified_by
            )
        )
    )
    assessment_matches = (
        assessment is not None
        and classification is not None
        and assessment.status == "approved"
        and assessment.policy_version == evidence.retention_policy_version
        and assessment.classification_id == classification.id
    )
    selected_deadline = assessment.selected_deadline if assessment_matches else None
    mandatory_deadline = assessment.mandatory_deadline if assessment_matches else None
    # A selected class-specific deadline may extend, but must never shorten,
    # the mandatory legal retention floor. Use the later applicable deadline.
    deadline = (
        max(selected_deadline, mandatory_deadline)
        if selected_deadline is not None and mandatory_deadline is not None
        else selected_deadline or mandatory_deadline
    )
    obligations_resolved = bool(assessment_matches and deadline is not None)
    copy_inventory_complete = bool(copies) and all(
        copy.last_verified_at is not None
        and copy.lifecycle_status in {"present", "deleted", "not_present"}
        and copy.provider_reference
        and copy.object_key_reference
        for copy in copies
    )
    secondary_copies_clear = copy_inventory_complete and all(
        copy.copy_class == "primary" or copy.lifecycle_status in {"deleted", "not_present"}
        for copy in copies
    )
    primary_copy_available = any(
        copy.copy_class == "primary"
        and copy.lifecycle_status == "present"
        and copy.last_verified_at is not None
        for copy in copies
    )
    active_dpo_suspension = any(
        hold.case_reference.startswith(DPO_SUSPENSION_PREFIX) for hold in holds
    )
    return DeletionFacts(
        deletion_enabled=deletion_enabled is True,
        evidence_exists=True,
        already_deleted=evidence.storage_deleted_at is not None,
        retention_obligations_resolved=obligations_resolved,
        rights_requests_clear=not has_blocking_rights_request(db, evidence.id),
        legal_holds_clear=not any(
            not hold.case_reference.startswith(DPO_SUSPENSION_PREFIX) for hold in holds
        ),
        dpo_suspensions_clear=not active_dpo_suspension,
        classification_complete=classification_complete,
        sensitive_review_complete=sensitive_review_complete,
        retention_policy_approved=policy_approved,
        retention_expired=bool(deadline is not None and deadline <= now),
        copy_inventory_complete=copy_inventory_complete,
        secondary_copies_clear=secondary_copies_clear,
        primary_copy_available=primary_copy_available,
        request_executable=(
            deletion_request.status in {"requested", "failed"}
            and deletion_request.copy_reconciliation_status == "verified"
            and bool(deletion_request.dry_run_reference)
            and deletion_request.verified_at is not None
        ),
        requester_id=str(deletion_request.requested_by) if deletion_request.requested_by else None,
        verifier_id=str(deletion_request.verified_by) if deletion_request.verified_by else None,
        approver_id=str(approver_id) if approver_id else None,
    )
