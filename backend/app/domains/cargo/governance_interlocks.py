"""Fail-closed governance checks shared by cargo deletion entry points."""
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.domains.cargo.evidence_lifecycle import (
    CargoDeliveryEvidenceClassification,
    CargoDeliveryEvidenceHold,
    CargoDeliveryEvidenceRightsRequest,
)


TERMINAL_RIGHTS_STATES = frozenset({"closed", "completed", "rejected", "withdrawn"})
DPO_SUSPENSION_PREFIX = "DPO-SUSPENSION:"


def has_blocking_rights_request(db: Session, evidence_id: UUID) -> bool:
    """Unknown, unverified, pending, or not explicitly closed requests block deletion."""
    request_id = db.scalar(
        select(CargoDeliveryEvidenceRightsRequest.id).where(
            CargoDeliveryEvidenceRightsRequest.evidence_id == evidence_id,
            or_(
                CargoDeliveryEvidenceRightsRequest.closed_at.is_(None),
                CargoDeliveryEvidenceRightsRequest.assessment_status.notin_(TERMINAL_RIGHTS_STATES),
            ),
        ).limit(1)
    )
    return request_id is not None


def has_active_dpo_suspension(db: Session, evidence_id: UUID) -> bool:
    """A DPO suspension is an auditable hold that needs independent release."""
    suspension_id = db.scalar(
        select(CargoDeliveryEvidenceHold.id).where(
            CargoDeliveryEvidenceHold.evidence_id == evidence_id,
            CargoDeliveryEvidenceHold.case_reference.startswith(DPO_SUSPENSION_PREFIX),
            CargoDeliveryEvidenceHold.released_at.is_(None),
        ).limit(1)
    )
    return suspension_id is not None


def has_incomplete_sensitive_review(db: Session, evidence_id: UUID) -> bool:
    """Require the latest classification and an independent review for sensitive data."""
    classification = db.scalar(
        select(CargoDeliveryEvidenceClassification).where(
            CargoDeliveryEvidenceClassification.evidence_id == evidence_id,
        ).order_by(CargoDeliveryEvidenceClassification.created_at.desc()).limit(1)
    )
    if classification is None or classification.status != "reviewed":
        return True
    if not classification.sensitive_data_overlay:
        return False
    return (
        classification.reviewed_by is None
        or classification.reviewed_at is None
        or classification.reviewed_by == classification.classified_by
    )


def deletion_governance_blockers(db: Session, evidence_id: UUID) -> tuple[str, ...]:
    """Return stable blocker codes; an empty tuple is the only deletion-eligible result."""
    blockers = []
    if has_blocking_rights_request(db, evidence_id):
        blockers.append("rights_request_open")
    if has_active_dpo_suspension(db, evidence_id):
        blockers.append("dpo_suspension_active")
    if has_incomplete_sensitive_review(db, evidence_id):
        blockers.append("classification_or_sensitive_review_incomplete")
    return tuple(blockers)
