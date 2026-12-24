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
