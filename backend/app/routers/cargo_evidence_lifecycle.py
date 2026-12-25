"""Private cargo delivery evidence lifecycle APIs.

This router is additive: the existing PR #48 upload and proof endpoints remain
available. Lifecycle-aware clients use the registration and attachment endpoints
below. No scheduled deletion or production policy activation is performed here.
"""
# ruff: noqa: B008,I001
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal, get_db
from app.domains.audit.models import AuditEvent
from app.domains.audit.service import record_event
from app.domains.cargo.carrier_operations import CargoDeliveryProof
from app.domains.cargo.dispatch import CargoDispatch
from app.domains.cargo.evidence_lifecycle import (
    CargoDeliveryEvidence, CargoDeliveryEvidenceAccessGrant,
    CargoDeliveryEvidenceClassification, CargoDeliveryEvidenceCopyInventory,
    CargoDeliveryEvidenceDeletionIntent, CargoDeliveryEvidenceDeletionRequest, CargoDeliveryEvidenceDestructionCertificate,
    CargoDeliveryEvidenceHold, CargoDeliveryEvidenceRetentionPolicy,
    CargoDeliveryEvidenceRightsRequest, CargoDeliveryEvidenceTombstone,
)
from app.domains.cargo.deletion_decision import (
    build_deletion_facts, evaluate_deletion,
)
from app.domains.cargo.governance_interlocks import (
    DPO_SUSPENSION_PREFIX, deletion_governance_blockers,
)
from app.domains.fleet.object_storage import (
    InvalidStoredObject, StorageNotConfigured, StorageOperationFailed,
    create_cargo_delivery_download_url, create_cargo_delivery_upload_intent,
    cargo_delete_target_matches_intent, execute_cargo_delivery_delete,
    prepare_cargo_delivery_delete_target,
    reconcile_cargo_delivery_delete, verify_cargo_delivery_object,
)
from app.domains.identity.authorization import has_permission
from app.domains.identity.models import User
from app.domains.identity.service import StaffContext
from app.routers.auth import current_staff_context, require_csrf

router = APIRouter(prefix="/cargo", tags=["cargo evidence lifecycle"])
UPLOAD_TTL_SECONDS = 300
DOWNLOAD_TTL_SECONDS = 60


class EvidenceUploadIntentCreate(BaseModel):
    content_type: Literal["application/pdf", "image/jpeg", "image/png"]
    content_length: int = Field(ge=1, le=10 * 1024 * 1024)


class LifecycleDeliveryProofCreate(BaseModel):
    evidence_id: UUID
    idempotency_key: str = Field(min_length=16, max_length=128)
    received_by_name: str = Field(min_length=1, max_length=160)
    delivery_notes: str | None = Field(default=None, max_length=500)
    occurred_at: datetime


class EvidenceAttach(BaseModel):
    delivery_proof_id: UUID


class EvidenceHoldCreate(BaseModel):
    case_reference: str = Field(min_length=3, max_length=120)
    legal_basis: str = Field(min_length=10, max_length=500)
    review_due_at: datetime


class EvidenceHoldReview(BaseModel):
    outcome: Literal["reviewed", "release_recommended"]
    note: str = Field(min_length=3, max_length=500)


class EvidenceHoldRelease(BaseModel):
    note: str = Field(min_length=3, max_length=500)


class EvidenceDeletionRequestCreate(BaseModel):
    reason: str = Field(min_length=10, max_length=500)


class EvidenceDeletionApproval(BaseModel):
    confirmation: Literal["approve"]


class EvidenceRetentionClassify(BaseModel):
    classification: Literal["ordinary", "accounting_document", "extended_review"]
    legal_review_reference: str = Field(min_length=5, max_length=160)
    accounting_record_class: str | None = Field(default=None, max_length=48)
    commercial_correspondence_class: str | None = Field(default=None, max_length=48)
    operational_evidence_class: str | None = Field(default=None, max_length=48)
    personal_data_overlay: bool = False
    sensitive_data_overlay: bool = False
    authoritative_trigger_type: str | None = Field(default=None, max_length=48)
    authoritative_trigger_at: datetime | None = None
    source_reference: str | None = Field(default=None, max_length=160)


class EvidenceDpoSuspensionCreate(BaseModel):
    suspension_reference: str = Field(min_length=5, max_length=96)
    legal_basis: str = Field(min_length=10, max_length=500)
    review_due_at: datetime


class EvidenceDpoSuspensionRelease(BaseModel):
    note: str = Field(min_length=5, max_length=500)


class EvidenceRightsRequestCreate(BaseModel):
    request_type: Literal["access", "rectification", "erasure", "restriction", "portability", "objection"]
    requester_reference: str = Field(min_length=5, max_length=160)


class EvidenceDeletionDryRun(BaseModel):
    dry_run_reference: str = Field(min_length=8, max_length=160)


class EvidenceRetentionReview(BaseModel):
    note: str = Field(min_length=5, max_length=500)


class EvidenceAccessGrantCreate(BaseModel):
    user_id: UUID
    reason: str = Field(min_length=10, max_length=500)
    expires_at: datetime


def _allowed(db: Session, context: StaffContext, code: str, organization_id: UUID | None = None) -> bool:
    return has_permission(
        db, user_id=context.user.id, permission_code=code, organization_id=organization_id,
    )


def _active_policy(db: Session, version: str | None) -> CargoDeliveryEvidenceRetentionPolicy | None:
    if (version is None or not settings.cargo_evidence_retention_activation_enabled
            or not settings.cargo_evidence_deletion_enabled):
        return None
    policy = db.scalar(select(CargoDeliveryEvidenceRetentionPolicy).where(
        CargoDeliveryEvidenceRetentionPolicy.version == version,
        CargoDeliveryEvidenceRetentionPolicy.status == "active",
    ))
    if policy is None or any(value is None for value in (
        policy.retention_months, policy.legal_validation_reference, policy.validated_by,
        policy.legal_validated_at, policy.dpo_review_reference, policy.dpo_reviewed_by,
        policy.dpo_reviewed_at, policy.owner_decision_reference, policy.owner_approved_by,
        policy.owner_approved_at, policy.activated_by, policy.activated_at,
    )):
        return None
    return policy


def _active_hold(db: Session, evidence_id: UUID) -> CargoDeliveryEvidenceHold | None:
    return db.scalar(select(CargoDeliveryEvidenceHold).where(
        CargoDeliveryEvidenceHold.evidence_id == evidence_id,
        CargoDeliveryEvidenceHold.released_at.is_(None),
    ).limit(1))


def _restore_evidence_lifecycle_after_hold_release(db: Session, evidence: CargoDeliveryEvidence) -> None:
    """Keep evidence held until every legal hold and DPO suspension is released."""
    # Session.scalar() autoflushes the released_at change before this query.
    if _active_hold(db, evidence.id) is not None:
        evidence.lifecycle_state = "held"
        return
    evidence.lifecycle_state = (
        "attached" if evidence.delivery_proof_id
        else "verified" if evidence.verified_at is not None
        else "pending"
    )


def _audit(db: Session, *, context: StaffContext, evidence: CargoDeliveryEvidence,
           action: str, outcome: str, reason: str | None = None,
           metadata_extra: dict | None = None) -> None:
    record_event(
        db, event_type=f"cargo.delivery_evidence.{action}", actor_type="staff",
        actor_id=str(context.user.id), resource_type="cargo_delivery_evidence",
        resource_id=str(evidence.id), action=action, outcome=outcome,
        organization_id=evidence.carrier_organization_id, reason_code=reason[:100] if reason else None,
        metadata={
            "evidence_id": str(evidence.id), "dispatch_id": str(evidence.dispatch_id),
            **(metadata_extra or {}),
        },
    )



def _audit_deletion_request(
    db: Session, *, context: StaffContext, evidence: CargoDeliveryEvidence,
    item: CargoDeliveryEvidenceDeletionRequest, action: str, outcome: str,
    reason: str | None = None, metadata_extra: dict | None = None,
) -> None:
    """Persist a deletion-request-scoped event without overloading HTTP request_id."""
    record_event(
        db, event_type=f"cargo.delivery_evidence.{action}", actor_type="staff",
        actor_id=str(context.user.id),
        resource_type="cargo_delivery_evidence_deletion_request",
        resource_id=str(item.id), action=action, outcome=outcome,
        organization_id=evidence.carrier_organization_id,
        reason_code=reason[:100] if reason else None,
        correlation_id=str(item.id),
        metadata=metadata_extra or {},
    )


def _audit_manual_review(
    db: Session, *, context: StaffContext, evidence: CargoDeliveryEvidence,
    item: CargoDeliveryEvidenceDeletionRequest, reason: str,
) -> None:
    _audit_deletion_request(
        db, context=context, evidence=evidence, item=item,
        action="deletion_manual_review_entered", outcome="manual_review",
        reason=reason,
    )


def _persist_deletion_audit_event(
    *, context: StaffContext, evidence: CargoDeliveryEvidence,
    item: CargoDeliveryEvidenceDeletionRequest, action: str, outcome: str,
    reason: str | None = None, metadata_extra: dict | None = None,
) -> None:
    """Commit a phase event independently without releasing lifecycle row locks."""
    with SessionLocal() as audit_db:
        _audit_deletion_request(
            audit_db, context=context, evidence=evidence, item=item,
            action=action, outcome=outcome, reason=reason,
            metadata_extra=metadata_extra,
        )
        audit_db.commit()


def _reconcile_cargo_deletion_with_audit(
    db: Session, *, context: StaffContext, evidence: CargoDeliveryEvidence,
    item: CargoDeliveryEvidenceDeletionRequest, target, operation_key: str,
):
    """Record reconciliation phases without committing the lifecycle transaction."""
    _persist_deletion_audit_event(
        context=context, evidence=evidence, item=item,
        action="deletion_reconciliation_started", outcome="started",
    )
    result = reconcile_cargo_delivery_delete(target=target, operation_key=operation_key)
    normalized = result.outcome if result.outcome in {"deleted", "not_deleted", "unknown"} else "unknown"
    _persist_deletion_audit_event(
        context=context, evidence=evidence, item=item,
        action="deletion_reconciliation_completed", outcome=normalized,
        metadata_extra={"reconciliation_outcome": normalized},
    )
    return result


def _commit_cargo_deletion_completion(db: Session) -> None:
    """Rollback a failed finalization commit; durable T2 intent remains recoverable."""
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise


def _claim_cargo_deletion_execution(
    db: Session, *, intent_id: UUID, lease_owner: str, now: datetime,
    lease_duration: timedelta = timedelta(minutes=2),
) -> bool:
    """Atomically claim a prepared intent; only one independent transaction can win."""
    result = db.execute(
        update(CargoDeliveryEvidenceDeletionIntent)
        .where(
            CargoDeliveryEvidenceDeletionIntent.id == intent_id,
            CargoDeliveryEvidenceDeletionIntent.state == "prepared",
            CargoDeliveryEvidenceDeletionIntent.lease_owner.is_(None),
            CargoDeliveryEvidenceDeletionIntent.lease_expires_at.is_(None),
        )
        .values(
            state="executing",
            storage_outcome="unknown",
            attempt_count=CargoDeliveryEvidenceDeletionIntent.attempt_count + 1,
            lease_owner=lease_owner,
            lease_expires_at=now + lease_duration,
            started_at=func.coalesce(CargoDeliveryEvidenceDeletionIntent.started_at, now),
        )
    )
    return result.rowcount == 1


def _resolve_ambiguous_cargo_deletion(
    intent: CargoDeliveryEvidenceDeletionIntent, outcome, *, now: datetime,
) -> bool:
    """Resolve ambiguity conservatively; only confirmed absence permits completion."""
    intent.reconciled_at = now
    intent.lease_owner = None
    intent.lease_expires_at = None
    if outcome.outcome == "deleted":
        intent.state = "confirmed_deleted"
        intent.storage_outcome = "deleted"
        intent.storage_request_id = outcome.request_id
        return True
    intent.state = "manual_review"
    intent.storage_outcome = "not_deleted" if outcome.outcome == "not_deleted" else "unknown"
    intent.last_error_code = (
        outcome.error_code
        or ("storage_object_present_after_ambiguous_delete"
            if outcome.outcome == "not_deleted" else "reconciliation_unknown")
    )
    return False



def _lock_evidence_then_child(db: Session, child_model, child_id: UUID):
    """Serialize governance mutations through the evidence parent before child locks."""
    candidate = db.scalar(select(child_model).where(child_model.id == child_id))
    if candidate is None:
        return None, None
    evidence = db.scalar(
        select(CargoDeliveryEvidence)
        .where(CargoDeliveryEvidence.id == candidate.evidence_id)
        .with_for_update()
    )
    if evidence is None:
        return None, None
    child = db.scalar(
        select(child_model).where(child_model.id == child_id).with_for_update()
    )
    if child is None or child.evidence_id != evidence.id:
        return None, None
    return evidence, child


@router.post("/dispatches/{dispatch_id}/delivery-proof/evidence-upload-intents", status_code=201)
def create_lifecycle_upload_intent(
    dispatch_id: UUID, payload: EvidenceUploadIntentCreate, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    dispatch = db.get(CargoDispatch, dispatch_id)
    if dispatch is None:
        raise HTTPException(status_code=404, detail="Dispatch not found.")
    if dispatch.status != "in_transit" or not _allowed(
        db, context, "operator.cargo.delivery_proof.submit", dispatch.carrier_organization_id,
    ):
        raise HTTPException(status_code=403, detail="Assigned carrier delivery-proof permission is required.")
    try:
        intent = create_cargo_delivery_upload_intent(
            carrier_organization_id=str(dispatch.carrier_organization_id),
            dispatch_id=str(dispatch.id), content_type=payload.content_type,
            content_length=payload.content_length,
        )
    except StorageNotConfigured as exc:
        raise HTTPException(status_code=503, detail="Private evidence storage is not configured.") from exc
    except InvalidStoredObject as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    now = datetime.now(UTC)
    evidence = CargoDeliveryEvidence(
        carrier_organization_id=dispatch.carrier_organization_id,
        dispatch_id=dispatch.id, object_key=intent["object_key"],
        content_type=payload.content_type, content_length=payload.content_length,
        upload_intent_created_at=now,
        upload_intent_expires_at=now + timedelta(seconds=UPLOAD_TTL_SECONDS),
        lifecycle_state="pending", classification_status="unclassified",
    )
    db.add(evidence)
    db.flush()
    db.add(CargoDeliveryEvidenceCopyInventory(
        evidence_id=evidence.id,
        copy_class="primary",
        provider_reference=settings.object_storage_provider,
        region=settings.object_storage_region,
        object_key_reference=evidence.object_key,
        lifecycle_status="pending_upload",
    ))
    _audit(db, context=context, evidence=evidence, action="upload_intent_created", outcome="success")
    db.commit()
    return {
        "evidence_id": str(evidence.id), "upload_url": intent["upload_url"],
        "method": intent["method"], "content_type": intent["content_type"],
        "max_bytes": intent["max_bytes"], "expires_in_seconds": intent["expires_in_seconds"],
    }


@router.post("/dispatches/{dispatch_id}/delivery-proof/lifecycle", status_code=201)
def submit_lifecycle_delivery_proof(
    dispatch_id: UUID, payload: LifecycleDeliveryProofCreate, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    dispatch = db.scalar(select(CargoDispatch).where(
        CargoDispatch.id == dispatch_id,
    ).with_for_update())
    if dispatch is None:
        raise HTTPException(status_code=404, detail="Dispatch not found.")
    if dispatch.status != "in_transit" or not _allowed(
        db, context, "operator.cargo.delivery_proof.submit", dispatch.carrier_organization_id,
    ):
        raise HTTPException(status_code=403, detail="Assigned carrier delivery-proof permission is required.")
    evidence = db.scalar(select(CargoDeliveryEvidence).where(
        CargoDeliveryEvidence.id == payload.evidence_id,
        CargoDeliveryEvidence.dispatch_id == dispatch.id,
        CargoDeliveryEvidence.carrier_organization_id == dispatch.carrier_organization_id,
    ).with_for_update())
    if evidence is None:
        raise HTTPException(status_code=404, detail="Dispatch-scoped evidence record not found.")
    if evidence.lifecycle_state != "pending" or datetime.now(UTC) > evidence.upload_intent_expires_at:
        raise HTTPException(status_code=409, detail="Upload intent is expired or no longer attachable.")
    if payload.occurred_at.tzinfo is None or payload.occurred_at.utcoffset() is None:
        raise HTTPException(status_code=422, detail="occurred_at must include an explicit timezone offset.")
    existing = db.scalar(select(CargoDeliveryProof).where(
        CargoDeliveryProof.dispatch_id == dispatch.id,
    ))
    if existing is not None:
        if (existing.idempotency_key != payload.idempotency_key
                or existing.evidence_reference != evidence.object_key):
            raise HTTPException(status_code=409, detail="A delivery proof already exists for this dispatch.")
        return {
            "id": str(existing.id), "dispatch_id": str(existing.dispatch_id),
            "consignment_id": str(existing.consignment_id), "status": existing.status,
            "evidence_id": str(evidence.id),
        }
    try:
        verified = verify_cargo_delivery_object(
            object_key=evidence.object_key,
            carrier_organization_id=str(dispatch.carrier_organization_id),
            dispatch_id=str(dispatch.id),
        )
    except StorageNotConfigured as exc:
        raise HTTPException(status_code=503, detail="Private evidence storage is not configured.") from exc
    except StorageOperationFailed as exc:
        raise HTTPException(status_code=503, detail="Evidence storage is temporarily unavailable; retry safely.") from exc
    except InvalidStoredObject as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    proof = CargoDeliveryProof(
        dispatch_id=dispatch.id, consignment_id=dispatch.consignment_id,
        idempotency_key=payload.idempotency_key, received_by_name=payload.received_by_name,
        evidence_reference=evidence.object_key, delivery_notes=payload.delivery_notes,
        occurred_at=payload.occurred_at, submitted_by=context.user.id,
    )
    db.add(proof)
    db.flush()
    evidence.delivery_proof_id = proof.id
    evidence.verified_at = datetime.now(UTC)
    evidence.attached_at = evidence.verified_at
    evidence.content_type = verified["content_type"]
    evidence.content_length = verified["content_length"]
    evidence.lifecycle_state = "attached"
    primary_copy = db.scalar(select(CargoDeliveryEvidenceCopyInventory).where(
        CargoDeliveryEvidenceCopyInventory.evidence_id == evidence.id,
        CargoDeliveryEvidenceCopyInventory.copy_class == "primary",
    ).with_for_update())
    if primary_copy is None:
        primary_copy = CargoDeliveryEvidenceCopyInventory(
            evidence_id=evidence.id,
            copy_class="primary",
            provider_reference=settings.object_storage_provider,
            region=settings.object_storage_region,
            object_key_reference=evidence.object_key,
        )
        db.add(primary_copy)
    primary_copy.lifecycle_status = "present"
    primary_copy.last_verified_at = evidence.verified_at
    record_event(
        db, event_type="cargo.delivery_proof.submitted", actor_type="staff",
        actor_id=str(context.user.id), resource_type="cargo_delivery_proof",
        resource_id=str(proof.id), action="submit", outcome="success",
        organization_id=dispatch.carrier_organization_id,
        metadata={"dispatch_id": str(dispatch.id), "evidence_id": str(evidence.id)},
    )
    _audit(db, context=context, evidence=evidence, action="attached", outcome="success")
    db.commit()
    return {
        "id": str(proof.id), "dispatch_id": str(proof.dispatch_id),
        "consignment_id": str(proof.consignment_id), "status": proof.status,
        "evidence_id": str(evidence.id),
    }


@router.post("/evidence/{evidence_id}/attach")
def attach_evidence_to_proof(
    evidence_id: UUID, payload: EvidenceAttach, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    evidence = db.scalar(select(CargoDeliveryEvidence).where(
        CargoDeliveryEvidence.id == evidence_id,
    ).with_for_update())
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence record not found.")
    if not _allowed(db, context, "operator.cargo.delivery_proof.submit", evidence.carrier_organization_id):
        raise HTTPException(status_code=403, detail="Assigned carrier delivery-proof permission is required.")
    proof = db.get(CargoDeliveryProof, payload.delivery_proof_id)
    if proof is None or proof.dispatch_id != evidence.dispatch_id or proof.evidence_reference != evidence.object_key:
        raise HTTPException(status_code=422, detail="Delivery proof does not reference this dispatch evidence.")
    if evidence.delivery_proof_id not in {None, proof.id}:
        raise HTTPException(status_code=409, detail="Evidence is already attached to another delivery proof.")
    if evidence.lifecycle_state == "deleted":
        raise HTTPException(status_code=409, detail="Deleted evidence cannot be attached.")
    try:
        verified = verify_cargo_delivery_object(
            object_key=evidence.object_key,
            carrier_organization_id=str(evidence.carrier_organization_id),
            dispatch_id=str(evidence.dispatch_id),
        )
    except StorageNotConfigured as exc:
        raise HTTPException(status_code=503, detail="Private evidence storage is not configured.") from exc
    except StorageOperationFailed as exc:
        raise HTTPException(status_code=503, detail="Evidence storage is temporarily unavailable; retry safely.") from exc
    except InvalidStoredObject as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    now = datetime.now(UTC)
    evidence.delivery_proof_id = proof.id
    evidence.verified_at = now
    evidence.attached_at = now
    evidence.content_type = verified["content_type"]
    evidence.content_length = verified["content_length"]
    evidence.lifecycle_state = "attached"
    primary_copy = db.scalar(select(CargoDeliveryEvidenceCopyInventory).where(
        CargoDeliveryEvidenceCopyInventory.evidence_id == evidence.id,
        CargoDeliveryEvidenceCopyInventory.copy_class == "primary",
    ).with_for_update())
    if primary_copy is None:
        primary_copy = CargoDeliveryEvidenceCopyInventory(
            evidence_id=evidence.id,
            copy_class="primary",
            provider_reference=settings.object_storage_provider,
            region=settings.object_storage_region,
            object_key_reference=evidence.object_key,
        )
        db.add(primary_copy)
    primary_copy.lifecycle_status = "present"
    primary_copy.last_verified_at = evidence.verified_at
    _audit(db, context=context, evidence=evidence, action="attached", outcome="success")
    db.commit()
    return {
        "evidence_id": str(evidence.id), "delivery_proof_id": str(proof.id),
        "lifecycle_state": evidence.lifecycle_state,
        "retention_policy_version": evidence.retention_policy_version,
        "retention_expires_at": evidence.retention_expires_at.isoformat() if evidence.retention_expires_at else None,
        "classification_status": evidence.classification_status,
    }


@router.get("/evidence/{evidence_id}/download")
def get_private_evidence_download(
    evidence_id: UUID, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    evidence = db.get(CargoDeliveryEvidence, evidence_id)
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence record not found.")
    carrier_allowed = _allowed(
        db, context, "operator.cargo.delivery_proof.evidence.read", evidence.carrier_organization_id,
    )
    platform_permission = _allowed(db, context, "platform.cargo.delivery_proof.evidence.read")
    platform_grant = db.scalar(select(CargoDeliveryEvidenceAccessGrant).where(
        CargoDeliveryEvidenceAccessGrant.evidence_id == evidence.id,
        CargoDeliveryEvidenceAccessGrant.user_id == context.user.id,
        CargoDeliveryEvidenceAccessGrant.revoked_at.is_(None),
        CargoDeliveryEvidenceAccessGrant.expires_at > datetime.now(UTC),
    ))
    platform_allowed = platform_permission and platform_grant is not None
    if not (carrier_allowed or platform_allowed):
        _audit(db, context=context, evidence=evidence, action="access_denied", outcome="denied")
        db.commit()
        raise HTTPException(status_code=403, detail="Explicit evidence-read permission is required.")
    if evidence.lifecycle_state == "deleted" or evidence.storage_deleted_at is not None:
        raise HTTPException(status_code=410, detail="Evidence has been deleted.")
    if evidence.lifecycle_state != "attached":
        raise HTTPException(status_code=409, detail="Evidence is not attached to an accepted delivery record.")
    dispatch = db.get(CargoDispatch, evidence.dispatch_id)
    if dispatch is None or dispatch.carrier_organization_id != evidence.carrier_organization_id:
        raise HTTPException(status_code=409, detail="Evidence ownership relationship is inconsistent.")
    try:
        verify_cargo_delivery_object(
            object_key=evidence.object_key,
            carrier_organization_id=str(evidence.carrier_organization_id),
            dispatch_id=str(evidence.dispatch_id),
        )
        url = create_cargo_delivery_download_url(
            object_key=evidence.object_key,
            carrier_organization_id=str(evidence.carrier_organization_id),
            dispatch_id=str(evidence.dispatch_id),
            expires_in_seconds=DOWNLOAD_TTL_SECONDS,
        )
    except StorageNotConfigured as exc:
        raise HTTPException(status_code=503, detail="Private evidence storage is not configured.") from exc
    except InvalidStoredObject as exc:
        raise HTTPException(status_code=410, detail="Evidence object is unavailable or invalid.") from exc
    except StorageOperationFailed as exc:
        raise HTTPException(status_code=503, detail="Private evidence storage is temporarily unavailable.") from exc
    _audit(db, context=context, evidence=evidence, action="access_granted", outcome="success")
    db.commit()
    return {"download_url": url, "expires_in_seconds": DOWNLOAD_TTL_SECONDS}


@router.post("/evidence/{evidence_id}/access-grants", status_code=201)
def grant_case_scoped_evidence_access(
    evidence_id: UUID, payload: EvidenceAccessGrantCreate, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    if not _allowed(db, context, "platform.cargo.delivery_proof.evidence.access.manage"):
        raise HTTPException(status_code=403, detail="Evidence access-grant administration permission is required.")
    evidence = db.get(CargoDeliveryEvidence, evidence_id)
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence record not found.")
    grantee = db.get(User, payload.user_id)
    if grantee is None or grantee.status != "active":
        raise HTTPException(status_code=404, detail="Active evidence-access grantee was not found.")
    if payload.expires_at.tzinfo is None or payload.expires_at <= datetime.now(UTC):
        raise HTTPException(status_code=422, detail="Access grant expiry must be timezone-aware and in the future.")
    grant = CargoDeliveryEvidenceAccessGrant(
        evidence_id=evidence.id, user_id=payload.user_id, granted_by=context.user.id,
        reason=payload.reason, expires_at=payload.expires_at,
    )
    db.add(grant)
    db.flush()
    record_event(
        db, event_type="cargo.delivery_evidence.access_granted", actor_type="staff",
        actor_id=str(context.user.id), resource_type="cargo_delivery_evidence_access_grant",
        resource_id=str(grant.id), action="grant_access", outcome="success",
        organization_id=evidence.carrier_organization_id,
        metadata={"evidence_id": str(evidence.id), "grantee_user_id": str(payload.user_id)},
    )
    db.commit()
    return {"grant_id": str(grant.id), "evidence_id": str(evidence.id), "expires_at": grant.expires_at.isoformat()}


@router.delete("/evidence/{evidence_id}/access-grants/{grant_id}")
def revoke_case_scoped_evidence_access(
    evidence_id: UUID, grant_id: UUID, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    if not _allowed(db, context, "platform.cargo.delivery_proof.evidence.access.manage"):
        raise HTTPException(status_code=403, detail="Evidence access-grant administration permission is required.")
    grant = db.scalar(select(CargoDeliveryEvidenceAccessGrant).where(
        CargoDeliveryEvidenceAccessGrant.id == grant_id,
        CargoDeliveryEvidenceAccessGrant.evidence_id == evidence_id,
    ).with_for_update())
    if grant is None:
        raise HTTPException(status_code=404, detail="Evidence access grant not found.")
    if grant.revoked_at is None:
        grant.revoked_at = datetime.now(UTC)
        record_event(
            db, event_type="cargo.delivery_evidence.access_revoked", actor_type="staff",
            actor_id=str(context.user.id), resource_type="cargo_delivery_evidence_access_grant",
            resource_id=str(grant.id), action="revoke_access", outcome="success",
            metadata={"evidence_id": str(evidence_id), "grantee_user_id": str(grant.user_id)},
        )
        db.commit()
    return {"grant_id": str(grant.id), "status": "revoked"}


@router.post("/evidence/{evidence_id}/holds", status_code=201)
def create_evidence_hold(
    evidence_id: UUID, payload: EvidenceHoldCreate, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    if not _allowed(db, context, "platform.cargo.delivery_proof.evidence.hold.manage"):
        raise HTTPException(status_code=403, detail="Legal/Compliance evidence-hold permission is required.")
    evidence = db.scalar(select(CargoDeliveryEvidence).where(
        CargoDeliveryEvidence.id == evidence_id,
    ).with_for_update())
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence record not found.")
    if evidence.storage_deleted_at is not None or evidence.lifecycle_state == "deleted":
        raise HTTPException(status_code=410, detail="Deleted evidence cannot be placed on legal hold.")
    if payload.review_due_at.tzinfo is None or payload.review_due_at <= datetime.now(UTC):
        raise HTTPException(status_code=422, detail="A future timezone-aware hold review date is required.")
    if _active_hold(db, evidence.id):
        raise HTTPException(status_code=409, detail="An active legal hold already exists.")
    hold = CargoDeliveryEvidenceHold(
        evidence_id=evidence.id, case_reference=payload.case_reference,
        legal_basis=payload.legal_basis, issued_by=context.user.id,
        issued_at=datetime.now(UTC), review_due_at=payload.review_due_at,
    )
    db.add(hold)
    evidence.lifecycle_state = "held"
    db.flush()
    _audit(db, context=context, evidence=evidence, action="hold_created", outcome="success")
    db.commit()
    return {"hold_id": str(hold.id), "evidence_id": str(evidence.id), "status": "active"}


@router.post("/evidence/holds/{hold_id}/dpo-review")
def review_evidence_hold(
    hold_id: UUID, payload: EvidenceHoldReview, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    if not _allowed(db, context, "platform.cargo.delivery_proof.evidence.hold.review"):
        raise HTTPException(status_code=403, detail="Independent DPO hold-oversight permission is required.")
    evidence, hold = _lock_evidence_then_child(db, CargoDeliveryEvidenceHold, hold_id)
    if hold is None or hold.released_at is not None:
        raise HTTPException(status_code=404, detail="Active legal hold not found.")
    if hold.issued_by == context.user.id:
        raise HTTPException(status_code=409, detail="Hold issuer cannot provide the independent DPO oversight record.")
    hold.dpo_reviewed_by = context.user.id
    hold.dpo_reviewed_at = datetime.now(UTC)
    _audit(
        db, context=context, evidence=evidence, action="hold_dpo_reviewed", outcome="success",
        reason=f"{payload.outcome}:{payload.note}",
        metadata_extra={"hold_id": str(hold.id), "review_outcome": payload.outcome},
    )
    db.commit()
    return {"hold_id": str(hold.id), "oversight_recorded": True, "outcome": payload.outcome}


@router.post("/evidence/holds/{hold_id}/release")
def release_evidence_hold(
    hold_id: UUID, payload: EvidenceHoldRelease, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    if not _allowed(db, context, "platform.cargo.delivery_proof.evidence.hold.manage"):
        raise HTTPException(status_code=403, detail="Legal/Compliance evidence-hold permission is required.")
    evidence, hold = _lock_evidence_then_child(db, CargoDeliveryEvidenceHold, hold_id)
    if hold is None or hold.released_at is not None:
        raise HTTPException(status_code=404, detail="Active legal hold not found.")
    if hold.case_reference.startswith(DPO_SUSPENSION_PREFIX):
        raise HTTPException(status_code=409, detail="DPO suspensions must use the independently audited suspension-release endpoint.")
    if hold.dpo_reviewed_at is None or hold.dpo_reviewed_by is None:
        raise HTTPException(status_code=409, detail="DPO oversight must be recorded before hold release.")
    review_events = db.scalars(select(AuditEvent).where(
        AuditEvent.event_type == "cargo.delivery_evidence.hold_dpo_reviewed",
        AuditEvent.resource_id == str(evidence.id),
        AuditEvent.actor_id == str(hold.dpo_reviewed_by),
    ).order_by(AuditEvent.occurred_at.desc()).limit(50)).all()
    latest_review = next(
        (event for event in review_events
         if (event.metadata_redacted or {}).get("hold_id") == str(hold.id)),
        None,
    )
    if latest_review is None or (latest_review.metadata_redacted or {}).get("review_outcome") != "release_recommended":
        raise HTTPException(status_code=409, detail="The recorded independent DPO review must explicitly recommend release.")
    if context.user.id in {hold.issued_by, hold.dpo_reviewed_by}:
        raise HTTPException(
            status_code=409,
            detail="Hold issuer, DPO reviewer and releaser must be three distinct people.",
        )
    hold.released_by = context.user.id
    hold.released_at = datetime.now(UTC)
    hold.release_note = payload.note
    _restore_evidence_lifecycle_after_hold_release(db, evidence)
    _audit(db, context=context, evidence=evidence, action="hold_released", outcome="success", reason=payload.note)
    db.commit()
    return {"hold_id": str(hold.id), "status": "released"}


@router.post("/evidence/{evidence_id}/dpo-suspensions", status_code=201)
def create_evidence_dpo_suspension(
    evidence_id: UUID, payload: EvidenceDpoSuspensionCreate, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    if not _allowed(db, context, "platform.cargo.delivery_proof.evidence.retention.review"):
        raise HTTPException(status_code=403, detail="Independent DPO suspension permission is required.")
    if payload.review_due_at.tzinfo is None or payload.review_due_at.utcoffset() is None:
        raise HTTPException(status_code=422, detail="review_due_at must include an explicit timezone offset.")
    evidence = db.scalar(select(CargoDeliveryEvidence).where(
        CargoDeliveryEvidence.id == evidence_id,
    ).with_for_update())
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence record not found.")
    if evidence.storage_deleted_at is not None:
        raise HTTPException(status_code=410, detail="Deleted evidence cannot be suspended.")
    suspension = CargoDeliveryEvidenceHold(
        evidence_id=evidence.id,
        case_reference=f"{DPO_SUSPENSION_PREFIX}{payload.suspension_reference}",
        legal_basis=payload.legal_basis,
        issued_by=context.user.id,
        issued_at=datetime.now(UTC),
        review_due_at=payload.review_due_at,
    )
    db.add(suspension)
    evidence.lifecycle_state = "held"
    _audit(db, context=context, evidence=evidence, action="dpo_suspension_issued",
           outcome="success", reason=payload.suspension_reference)
    db.commit()
    return {"suspension_id": str(suspension.id), "status": "active"}


@router.post("/evidence/dpo-suspensions/{suspension_id}/release")
def release_evidence_dpo_suspension(
    suspension_id: UUID, payload: EvidenceDpoSuspensionRelease, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    if not _allowed(db, context, "platform.cargo.delivery_proof.evidence.hold.manage"):
        raise HTTPException(status_code=403, detail="DPO suspension release permission is required.")
    evidence, suspension = _lock_evidence_then_child(
        db, CargoDeliveryEvidenceHold, suspension_id,
    )
    if (suspension is None or suspension.released_at is not None
            or not suspension.case_reference.startswith(DPO_SUSPENSION_PREFIX)):
        raise HTTPException(status_code=404, detail="Active DPO suspension not found.")
    if suspension.dpo_reviewed_at is None or suspension.dpo_reviewed_by is None:
        raise HTTPException(status_code=409, detail="Independent DPO review is required before release.")
    if context.user.id in {suspension.issued_by, suspension.dpo_reviewed_by}:
        raise HTTPException(status_code=409, detail="Suspension issuer, DPO reviewer and releaser must be three distinct people.")
    review_events = db.scalars(select(AuditEvent).where(
        AuditEvent.event_type == "cargo.delivery_evidence.hold_dpo_reviewed",
        AuditEvent.resource_id == str(suspension.evidence_id),
        AuditEvent.actor_id == str(suspension.dpo_reviewed_by),
    ).order_by(AuditEvent.occurred_at.desc()).limit(50)).all()
    latest_review = next(
        (event for event in review_events
         if (event.metadata_redacted or {}).get("hold_id") == str(suspension.id)),
        None,
    )
    if latest_review is None or (latest_review.metadata_redacted or {}).get("review_outcome") != "release_recommended":
        raise HTTPException(status_code=409, detail="The recorded independent DPO review must explicitly recommend release.")
    suspension.released_by = context.user.id
    suspension.released_at = datetime.now(UTC)
    suspension.release_note = payload.note
    _restore_evidence_lifecycle_after_hold_release(db, evidence)
    _audit(db, context=context, evidence=evidence, action="dpo_suspension_released",
           outcome="success", reason=payload.note)
    db.commit()
    return {"suspension_id": str(suspension.id), "status": "released"}


@router.post("/evidence/{evidence_id}/rights-requests", status_code=201)
def create_evidence_rights_request(
    evidence_id: UUID, payload: EvidenceRightsRequestCreate, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    if not _allowed(db, context, "platform.cargo.delivery_proof.evidence.rights.manage"):
        raise HTTPException(status_code=403, detail="Cargo evidence rights-request permission is required.")
    evidence = db.scalar(select(CargoDeliveryEvidence).where(
        CargoDeliveryEvidence.id == evidence_id,
    ).with_for_update())
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence record not found.")
    if evidence.lifecycle_state == "deleted" or evidence.storage_deleted_at is not None:
        raise HTTPException(status_code=410, detail="Deleted evidence cannot receive a new rights request.")
    item = CargoDeliveryEvidenceRightsRequest(
        evidence_id=evidence.id,
        request_reference=f"CARGO-RIGHTS-{uuid4().hex}",
        request_type=payload.request_type,
        requester_reference=payload.requester_reference,
        identity_verification_status="pending",
        scope_review_status="pending",
        assessment_status="pending",
    )
    db.add(item)
    _audit(db, context=context, evidence=evidence, action="rights_request_received", outcome="success")
    db.commit()
    return {
        "rights_request_id": str(item.id),
        "request_reference": item.request_reference,
        "assessment_status": item.assessment_status,
        "identity_verification_status": item.identity_verification_status,
    }


@router.post("/evidence/{evidence_id}/retention-classification")
def classify_evidence_retention(
    evidence_id: UUID, payload: EvidenceRetentionClassify, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    if not _allowed(db, context, "platform.cargo.delivery_proof.evidence.retention.manage"):
        raise HTTPException(status_code=403, detail="Legal/Compliance retention-classification permission is required.")
    evidence = db.scalar(select(CargoDeliveryEvidence).where(
        CargoDeliveryEvidence.id == evidence_id,
    ).with_for_update())
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence record not found.")
    if evidence.lifecycle_state not in {"attached", "held"}:
        raise HTTPException(status_code=409, detail="Evidence must be attached to a closed delivery before classification.")
    classification = CargoDeliveryEvidenceClassification(
        evidence_id=evidence.id,
        classification_version=f"cv1-{uuid4().hex}",
        accounting_record_class=payload.accounting_record_class,
        commercial_correspondence_class=payload.commercial_correspondence_class,
        operational_evidence_class=payload.operational_evidence_class,
        personal_data_overlay=payload.personal_data_overlay,
        sensitive_data_overlay=payload.sensitive_data_overlay,
        authoritative_trigger_type=payload.authoritative_trigger_type,
        authoritative_trigger_at=payload.authoritative_trigger_at,
        source_reference=payload.source_reference,
        legal_basis_reference=payload.legal_review_reference,
        status="pending_dpo",
        classified_by=context.user.id,
        classified_at=datetime.now(UTC),
    )
    db.add(classification)
    evidence.classification_status = f"{payload.classification}_pending_dpo"
    evidence.retention_legal_review_reference = payload.legal_review_reference
    evidence.retention_classified_by = context.user.id
    evidence.retention_classified_at = datetime.now(UTC)
    evidence.retention_dpo_reviewed_by = None
    evidence.retention_dpo_reviewed_at = None
    _audit(db, context=context, evidence=evidence, action="retention_classification_submitted", outcome="success")
    db.commit()
    return {"evidence_id": str(evidence.id), "classification_status": evidence.classification_status}


@router.post("/evidence/{evidence_id}/retention-classification/dpo-review")
def review_evidence_retention_classification(
    evidence_id: UUID, payload: EvidenceRetentionReview, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    if not _allowed(db, context, "platform.cargo.delivery_proof.evidence.retention.review"):
        raise HTTPException(status_code=403, detail="Independent DPO retention-review permission is required.")
    evidence = db.scalar(select(CargoDeliveryEvidence).where(
        CargoDeliveryEvidence.id == evidence_id,
    ).with_for_update())
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence record not found.")
    if not evidence.classification_status.endswith("_pending_dpo"):
        raise HTTPException(status_code=409, detail="No pending Legal/Compliance classification requires DPO review.")
    if evidence.retention_classified_by == context.user.id:
        raise HTTPException(status_code=409, detail="The Legal/Compliance classifier cannot provide independent DPO review.")
    classification = evidence.classification_status.removesuffix("_pending_dpo")
    evidence.classification_status = classification
    classification_record = db.scalar(select(CargoDeliveryEvidenceClassification).where(
        CargoDeliveryEvidenceClassification.evidence_id == evidence.id,
        CargoDeliveryEvidenceClassification.status == "pending_dpo",
    ).order_by(CargoDeliveryEvidenceClassification.created_at.desc()).limit(1).with_for_update())
    if classification_record is None or classification_record.classified_by == context.user.id:
        raise HTTPException(status_code=409, detail="Independent classification record is missing.")
    classification_record.status = "reviewed"
    classification_record.reviewed_by = context.user.id
    classification_record.reviewed_at = datetime.now(UTC)
    evidence.retention_dpo_reviewed_by = context.user.id
    evidence.retention_dpo_reviewed_at = datetime.now(UTC)
    _audit(db, context=context, evidence=evidence, action="retention_classification_dpo_reviewed",
           outcome="success", reason=f"{classification}:{payload.note}")
    db.commit()
    return {"evidence_id": str(evidence.id), "classification_status": evidence.classification_status,
            "dpo_reviewed": True}


@router.post("/evidence/{evidence_id}/deletion-requests", status_code=201)
def request_evidence_deletion(
    evidence_id: UUID, payload: EvidenceDeletionRequestCreate, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    if not settings.cargo_evidence_deletion_enabled:
        raise HTTPException(status_code=409, detail="Cargo evidence deletion is disabled pending Legal/DPO/Owner approval.")
    if not _allowed(db, context, "platform.cargo.delivery_proof.evidence.delete"):
        raise HTTPException(status_code=403, detail="Platform evidence-deletion permission is required.")
    evidence = db.scalar(select(CargoDeliveryEvidence).where(
        CargoDeliveryEvidence.id == evidence_id,
    ).with_for_update())
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence record not found.")
    if evidence.storage_deleted_at is not None:
        raise HTTPException(status_code=410, detail="Evidence has already been deleted.")
    if _active_hold(db, evidence.id):
        raise HTTPException(status_code=409, detail="Active legal hold prevents deletion.")
    governance_blockers = deletion_governance_blockers(db, evidence.id)
    if governance_blockers:
        raise HTTPException(status_code=409, detail="Governance interlocks prevent deletion: " + ", ".join(governance_blockers) + ".")
    policy = _active_policy(db, evidence.retention_policy_version)
    if (evidence.classification_status != "ordinary" or evidence.retention_dpo_reviewed_at is None
            or evidence.retention_expires_at is None or policy is None):
        raise HTTPException(status_code=409, detail="Legal classification, independent DPO review or activated retention policy is missing; deletion fails closed.")
    if evidence.retention_expires_at > datetime.now(UTC):
        raise HTTPException(status_code=409, detail="Evidence is still within its retention period.")
    item = CargoDeliveryEvidenceDeletionRequest(
        evidence_id=evidence.id, requested_by=context.user.id,
        reason=payload.reason, status="requested",
    )
    db.add(item)
    db.flush()
    _audit(db, context=context, evidence=evidence, action="deletion_requested", outcome="success", reason=payload.reason)
    db.commit()
    return {"deletion_request_id": str(item.id), "status": item.status}


@router.post("/evidence/deletion-requests/{request_id}/verify")
def verify_evidence_deletion_dry_run(
    request_id: UUID, payload: EvidenceDeletionDryRun, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    if not settings.cargo_evidence_deletion_enabled:
        raise HTTPException(status_code=409, detail="Cargo evidence deletion is disabled pending Legal/DPO/Owner approval.")
    if not _allowed(db, context, "platform.cargo.delivery_proof.evidence.deletion.verify"):
        raise HTTPException(status_code=403, detail="Independent deletion verification permission is required.")
    candidate = db.scalar(select(CargoDeliveryEvidenceDeletionRequest).where(
        CargoDeliveryEvidenceDeletionRequest.id == request_id,
    ))
    if candidate is None:
        raise HTTPException(status_code=404, detail="Deletion request not found.")
    evidence = db.scalar(select(CargoDeliveryEvidence).where(
        CargoDeliveryEvidence.id == candidate.evidence_id,
    ).with_for_update())
    if evidence is None:
        raise HTTPException(status_code=409, detail="Evidence is missing; verification fails closed.")
    item = db.scalar(select(CargoDeliveryEvidenceDeletionRequest).where(
        CargoDeliveryEvidenceDeletionRequest.id == request_id,
    ).with_for_update())
    if item is None or item.evidence_id != evidence.id:
        raise HTTPException(status_code=409, detail="Deletion request changed during verification.")
    if item.requested_by == context.user.id:
        raise HTTPException(status_code=409, detail="Deletion verification requires a distinct person.")
    if _active_hold(db, evidence.id):
        raise HTTPException(status_code=409, detail="Evidence is missing or subject to an active legal hold.")
    governance_blockers = deletion_governance_blockers(db, evidence.id)
    if governance_blockers:
        raise HTTPException(status_code=409, detail="Governance interlocks prevent deletion: " + ", ".join(governance_blockers) + ".")
    policy = _active_policy(db, evidence.retention_policy_version)
    if policy is None or evidence.retention_expires_at is None or evidence.retention_expires_at > datetime.now(UTC):
        raise HTTPException(status_code=409, detail="An approved retention policy and expired retention deadline are required.")
    copies = db.scalars(select(CargoDeliveryEvidenceCopyInventory).where(
        CargoDeliveryEvidenceCopyInventory.evidence_id == evidence.id,
    ).with_for_update()).all()
    if not copies or any(copy.last_verified_at is None or copy.lifecycle_status not in {"present", "deleted", "not_present"} for copy in copies):
        raise HTTPException(status_code=409, detail="Every primary, replica, backup, export and restore copy must be inventoried and verified.")
    if any(copy.copy_class != "primary" and copy.lifecycle_status == "present" for copy in copies):
        raise HTTPException(status_code=409, detail="Secondary evidence copies must be reconciled before deletion.")
    item.dry_run_reference = payload.dry_run_reference
    item.copy_reconciliation_status = "verified"
    item.verified_by = context.user.id
    item.verified_at = datetime.now(UTC)
    _audit_deletion_request(
        db, context=context, evidence=evidence, item=item,
        action="deletion_verified", outcome="success",
        metadata_extra={"copy_reconciliation_status": "verified"},
    )
    db.commit()
    return {"deletion_request_id": str(item.id), "copy_reconciliation_status": item.copy_reconciliation_status}


@router.post("/evidence/deletion-requests/{request_id}/approve")
def approve_and_execute_evidence_deletion(
    request_id: UUID, payload: EvidenceDeletionApproval, request: Request,
    context: StaffContext = Depends(current_staff_context), db: Session = Depends(get_db),
) -> dict:
    require_csrf(request, context)
    if not settings.cargo_evidence_deletion_enabled:
        raise HTTPException(status_code=409, detail="Cargo evidence deletion is disabled pending Legal/DPO/Owner approval.")
    if not _allowed(db, context, "platform.cargo.delivery_proof.evidence.delete"):
        raise HTTPException(status_code=403, detail="Platform evidence-deletion permission is required.")
    candidate = db.scalar(select(CargoDeliveryEvidenceDeletionRequest).where(
        CargoDeliveryEvidenceDeletionRequest.id == request_id,
    ))
    if candidate is None:
        raise HTTPException(status_code=404, detail="Deletion request not found.")
    evidence = db.scalar(select(CargoDeliveryEvidence).where(
        CargoDeliveryEvidence.id == candidate.evidence_id,
    ).with_for_update())
    if evidence is None:
        raise HTTPException(status_code=409, detail="Evidence is missing; deletion fails closed.")
    item = db.scalar(select(CargoDeliveryEvidenceDeletionRequest).where(
        CargoDeliveryEvidenceDeletionRequest.id == request_id,
    ).with_for_update())
    if item is None or item.evidence_id != evidence.id:
        raise HTTPException(status_code=409, detail="Deletion request changed during approval.")
    if item.status == "completed":
        return {"deletion_request_id": str(item.id), "status": "completed"}
    if item.status not in {"requested", "failed"} or item.requested_by == context.user.id or item.verified_by is None or item.verified_by == context.user.id:
        raise HTTPException(status_code=409, detail="Approval requires distinct requester, verifier and approver identities.")
    if _active_hold(db, evidence.id):
        raise HTTPException(status_code=409, detail="Active legal hold prevents deletion.")
    governance_blockers = deletion_governance_blockers(db, evidence.id)
    if governance_blockers:
        raise HTTPException(status_code=409, detail="Governance interlocks prevent deletion: " + ", ".join(governance_blockers) + ".")
    policy = _active_policy(db, evidence.retention_policy_version)
    if (evidence.classification_status != "ordinary" or evidence.retention_dpo_reviewed_at is None
            or policy is None or evidence.retention_expires_at is None
            or evidence.retention_expires_at > datetime.now(UTC)
            or item.copy_reconciliation_status != "verified" or not item.dry_run_reference):
        raise HTTPException(status_code=409, detail="Legal classification, independent DPO review, activated policy or expiry eligibility is missing; deletion fails closed.")
    copies = db.scalars(select(CargoDeliveryEvidenceCopyInventory).where(
        CargoDeliveryEvidenceCopyInventory.evidence_id == evidence.id,
    ).with_for_update()).all()
    if not copies or any(copy.copy_class != "primary" and copy.lifecycle_status == "present" for copy in copies):
        raise HTTPException(status_code=409, detail="Copy reconciliation is incomplete; no deletion performed.")
    primary_copy = next((copy for copy in copies if copy.copy_class == "primary" and copy.lifecycle_status == "present"), None)
    if primary_copy is None:
        raise HTTPException(status_code=409, detail="Primary evidence copy is not in a verified present state.")
    # Rebuild the complete decision snapshot from current persisted facts at
    # the final storage boundary. Earlier dry-run/approval checks are not authority.
    decision_facts = build_deletion_facts(
        db,
        evidence=evidence,
        deletion_request=item,
        approver_id=context.user.id,
        now=datetime.now(UTC),
        deletion_enabled=settings.cargo_evidence_deletion_enabled,
    )
    if decision_facts is None:
        raise HTTPException(status_code=409, detail="Deletion decision input is unavailable; deletion fails closed.")
    decision = evaluate_deletion(decision_facts)
    if not decision.allowed:
        _audit(
            db, context=context, evidence=evidence, action="deletion_decision_denied",
            outcome="denied", reason=decision.decision_code,
            metadata_extra={
                "policy_version": decision.policy_version,
                "retention_policy_version": policy.version,
                "decision_code": decision.decision_code,
                "reason_codes": list(decision.reason_codes),
            },
        )
        db.commit()
        raise HTTPException(
            status_code=409,
            detail="Unified deletion decision blocked execution: "
            + ", ".join(decision.reason_codes) + ".",
        )
    try:
        target = prepare_cargo_delivery_delete_target(
            object_key=evidence.object_key,
            carrier_organization_id=str(evidence.carrier_organization_id),
            dispatch_id=str(evidence.dispatch_id),
        )
    except (StorageOperationFailed, StorageNotConfigured) as exc:
        _audit(
            db, context=context, evidence=evidence, action="deletion_recovery_required",
            outcome="blocked", reason="storage_target_not_provable",
        )
        db.commit()
        raise HTTPException(
            status_code=503,
            detail="Storage target safety could not be established; no deletion was attempted.",
        ) from exc

    operation_key = f"cargo-evidence-delete:v1:{item.id}"
    intent = db.scalar(select(CargoDeliveryEvidenceDeletionIntent).where(
        CargoDeliveryEvidenceDeletionIntent.deletion_request_id == item.id,
    ).with_for_update())
    now = datetime.now(UTC)
    if intent is None:
        intent = CargoDeliveryEvidenceDeletionIntent(
            deletion_request_id=item.id,
            operation_key=operation_key,
            state="prepared",
            provider=target.provider,
            endpoint_fingerprint=target.endpoint_fingerprint,
            bucket=target.bucket,
            region=target.region,
            object_key_digest=sha256(evidence.object_key.encode("utf-8")).hexdigest(),
            decision_version=decision.policy_version,
            decision_fingerprint=sha256(repr(decision_facts).encode("utf-8")).hexdigest(),
            attempt_count=0,
            storage_outcome="unknown",
            prepared_at=now,
        )
        db.add(intent)
        item.approved_by = context.user.id
        item.approved_at = now
        item.executed_by = context.user.id
        _audit(
            db, context=context, evidence=evidence, action="deletion_intent_prepared",
            outcome="success", metadata_extra={"operation_key": operation_key},
        )
        _audit_deletion_request(
            db, context=context, evidence=evidence, item=item,
            action="deletion_approved", outcome="success",
            metadata_extra={"policy_version": decision.policy_version},
        )
        db.commit()
        # T1 is durable before a worker may issue the storage request.
        evidence = db.scalar(select(CargoDeliveryEvidence).where(
            CargoDeliveryEvidence.id == candidate.evidence_id,
        ).with_for_update())
        item = db.scalar(select(CargoDeliveryEvidenceDeletionRequest).where(
            CargoDeliveryEvidenceDeletionRequest.id == request_id,
        ).with_for_update())
        intent = db.scalar(select(CargoDeliveryEvidenceDeletionIntent).where(
            CargoDeliveryEvidenceDeletionIntent.deletion_request_id == request_id,
        ).with_for_update())
        if evidence is None or item is None or intent is None:
            raise HTTPException(status_code=409, detail="Deletion intent could not be reloaded safely.")

    if intent.state == "completed":
        return {"deletion_request_id": str(item.id), "status": "completed"}
    if intent.state == "manual_review":
        return {
            "deletion_request_id": str(item.id),
            "status": "manual_review",
            "storage_outcome": intent.storage_outcome,
        }
    if intent.state == "cancelled":
        raise HTTPException(status_code=409, detail="This deletion intent is terminally cancelled.")
    if intent.state not in {
        "prepared", "executing", "outcome_unknown",
        "confirmed_not_deleted", "confirmed_deleted",
    }:
        raise HTTPException(status_code=409, detail="Unknown deletion intent state; manual review is required.")
    if not cargo_delete_target_matches_intent(
        target=target, intent=intent, object_key=evidence.object_key,
        operation_key=operation_key,
    ):
        intent.state = "manual_review"
        intent.storage_outcome = "unknown"
        intent.last_error_code = "storage_target_mismatch"
        _audit_manual_review(
            db, context=context, evidence=evidence, item=item,
            reason="storage_target_mismatch",
        )
        intent.lease_owner = None
        intent.lease_expires_at = None
        _audit(
            db, context=context, evidence=evidence,
            action="deletion_recovery_required", outcome="blocked",
            reason="storage_target_mismatch",
        )
        db.commit()
        return {
            "deletion_request_id": str(item.id),
            "status": "manual_review",
            "storage_outcome": "unknown",
        }
    if intent.state == "executing":
        if intent.lease_expires_at is not None and intent.lease_expires_at > now:
            return {"deletion_request_id": str(item.id), "status": "executing"}
        # A lease expiry cannot prove that an earlier provider request is no
        # longer in flight. Reconcile once; a present or unknown object enters
        # manual review rather than issuing a potentially duplicate DELETE.
        reconciled = _reconcile_cargo_deletion_with_audit(
            db, context=context, evidence=evidence, item=item,
            target=target, operation_key=operation_key,
        )
        if not _resolve_ambiguous_cargo_deletion(intent, reconciled, now=datetime.now(UTC)):
            _audit_manual_review(
                db, context=context, evidence=evidence, item=item,
                reason="reconciliation_outcome_ambiguous",
            )
            _audit(
                db, context=context, evidence=evidence,
                action="deletion_recovery_required", outcome="blocked",
                reason=intent.last_error_code,
            )
            db.commit()
            return {
                "deletion_request_id": str(item.id),
                "status": "manual_review",
                "storage_outcome": intent.storage_outcome,
            }

    if intent.state == "outcome_unknown":
        reconciled = _reconcile_cargo_deletion_with_audit(
            db, context=context, evidence=evidence, item=item,
            target=target, operation_key=operation_key,
        )
        if not _resolve_ambiguous_cargo_deletion(intent, reconciled, now=datetime.now(UTC)):
            _audit_manual_review(
                db, context=context, evidence=evidence, item=item,
                reason="reconciliation_outcome_ambiguous",
            )
            _audit(
                db, context=context, evidence=evidence,
                action="deletion_recovery_required", outcome="blocked",
                reason=intent.last_error_code,
            )
            db.commit()
            return {
                "deletion_request_id": str(item.id),
                "status": "manual_review",
                "storage_outcome": intent.storage_outcome,
            }

    if intent.state == "confirmed_not_deleted":
        # This state records an earlier ambiguous provider result. It is not
        # proof that the original request can no longer complete.
        intent.state = "manual_review"
        intent.lease_owner = None
        intent.lease_expires_at = None
        intent.last_error_code = "retry_refused_after_ambiguous_provider_outcome"
        _audit_manual_review(
            db, context=context, evidence=evidence, item=item,
            reason="retry_refused_after_ambiguous_provider_outcome",
        )
        _audit(
            db, context=context, evidence=evidence,
            action="deletion_recovery_required", outcome="blocked",
            reason=intent.last_error_code,
        )
        db.commit()
        return {
            "deletion_request_id": str(item.id),
            "status": "manual_review",
            "storage_outcome": intent.storage_outcome,
        }

    if intent.state == "confirmed_deleted":
        outcome = None
    else:
        # A confirmed-not-deleted result may be retried only after this request's
        # fresh C3 decision has passed above.
        claim_time = datetime.now(UTC)
        if not _claim_cargo_deletion_execution(
            db,
            intent_id=intent.id,
            lease_owner=str(context.user.id),
            now=claim_time,
        ):
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Deletion execution was claimed concurrently; refresh the request status.",
            )
        intent.decision_version = decision.policy_version
        intent.decision_fingerprint = sha256(repr(decision_facts).encode("utf-8")).hexdigest()
        _audit_deletion_request(
            db, context=context, evidence=evidence, item=item,
            action="deletion_execution_started", outcome="started",
            metadata_extra={"attempt_number": int(intent.attempt_count)},
        )
        db.commit()  # T2 atomic claim and its audit event are durable before the storage call.

        # Re-lock in universal order and rebuild the decision at the final boundary.
        evidence = db.scalar(select(CargoDeliveryEvidence).where(
            CargoDeliveryEvidence.id == candidate.evidence_id,
        ).with_for_update())
        item = db.scalar(select(CargoDeliveryEvidenceDeletionRequest).where(
            CargoDeliveryEvidenceDeletionRequest.id == request_id,
        ).with_for_update())
        intent = db.scalar(select(CargoDeliveryEvidenceDeletionIntent).where(
            CargoDeliveryEvidenceDeletionIntent.deletion_request_id == request_id,
        ).with_for_update())
        if evidence is None or item is None or intent is None:
            raise HTTPException(status_code=409, detail="Execution intent could not be re-locked safely.")

        # The durable execution-claim commit releases row locks. Re-check every
        # governance interlock after reacquiring the evidence lock and immediately
        # before the provider boundary, so a hold or rights request cannot win
        # the claim/re-lock gap and be bypassed.
        final_governance_blockers = []
        if _active_hold(db, evidence.id) is not None:
            final_governance_blockers.append("active_legal_hold")
        final_governance_blockers.extend(deletion_governance_blockers(db, evidence.id))
        if final_governance_blockers:
            intent.state = "manual_review"
            intent.storage_outcome = "unknown"
            intent.last_error_code = "governance_interlock_changed_before_storage"
            _audit_manual_review(
                db, context=context, evidence=evidence, item=item,
                reason="governance_interlock_changed_before_storage",
            )
            intent.lease_owner = None
            intent.lease_expires_at = None
            _audit(
                db, context=context, evidence=evidence,
                action="deletion_recovery_required", outcome="blocked",
                reason=",".join(final_governance_blockers),
                metadata_extra={"operation_key": operation_key},
            )
            db.commit()
            return {
                "deletion_request_id": str(item.id),
                "status": "manual_review",
                "storage_outcome": "unknown",
            }

        policy = _active_policy(db, evidence.retention_policy_version)
        copies = db.scalars(select(CargoDeliveryEvidenceCopyInventory).where(
            CargoDeliveryEvidenceCopyInventory.evidence_id == evidence.id,
        ).order_by(CargoDeliveryEvidenceCopyInventory.id).with_for_update()).all()
        primary_copy = next((
            copy for copy in copies
            if copy.copy_class == "primary" and copy.lifecycle_status == "present"
        ), None)
        if policy is None or primary_copy is None:
            intent.state = "cancelled"
            intent.lease_owner = None
            intent.lease_expires_at = None
            _audit_deletion_request(
                db, context=context, evidence=evidence, item=item,
                action="deletion_cancelled", outcome="cancelled",
                reason="fresh_policy_or_primary_copy_validation_failed",
            )
            db.commit()
            raise HTTPException(status_code=409, detail="Fresh policy or primary-copy validation failed.")
        decision_facts = build_deletion_facts(
            db, evidence=evidence, deletion_request=item,
            approver_id=context.user.id, now=datetime.now(UTC),
            deletion_enabled=settings.cargo_evidence_deletion_enabled,
        )
        decision = evaluate_deletion(decision_facts) if decision_facts is not None else None
        if decision is None or not decision.allowed:
            intent.state = "cancelled"
            intent.lease_owner = None
            intent.lease_expires_at = None
            _audit_deletion_request(
                db, context=context, evidence=evidence, item=item,
                action="deletion_cancelled", outcome="cancelled",
                reason="fresh_deletion_decision_blocked",
            )
            _audit(
                db, context=context, evidence=evidence, action="deletion_decision_denied",
                outcome="denied",
                reason=decision.decision_code if decision else "decision_input_invalid",
            )
            db.commit()
            raise HTTPException(status_code=409, detail="Fresh C3 decision blocked storage execution.")
        outcome = execute_cargo_delivery_delete(target=target, operation_key=operation_key)
        normalized_provider_outcome = (
            outcome.outcome if outcome.outcome in {"deleted", "not_deleted", "unknown"} else "unknown"
        )
        _persist_deletion_audit_event(
            context=context, evidence=evidence, item=item,
            action="deletion_provider_outcome",
            outcome=normalized_provider_outcome,
            metadata_extra={"provider_outcome": normalized_provider_outcome},
        )
        if outcome.outcome == "unknown":
            outcome = _reconcile_cargo_deletion_with_audit(
                db, context=context, evidence=evidence, item=item,
                target=target, operation_key=operation_key,
            )
        # Only the explicit, validated provider success value may authorize
        # destructive finalization. Unknown future/malformed adapter values
        # are treated as ambiguous and sent to manual review.
        if outcome.outcome != "deleted":
            _resolve_ambiguous_cargo_deletion(intent, outcome, now=datetime.now(UTC))
            if intent.state == "manual_review":
                _audit_manual_review(
                    db, context=context, evidence=evidence, item=item,
                    reason="provider_outcome_ambiguous",
                )
            _audit(
                db, context=context, evidence=evidence,
                action="deletion_recovery_required", outcome="blocked",
                reason=intent.last_error_code,
                metadata_extra={"operation_key": operation_key},
            )
            db.commit()
            return {
                "deletion_request_id": str(item.id),
                "status": "manual_review",
                "storage_outcome": intent.storage_outcome,
            }
        intent.state = "confirmed_deleted"
        intent.storage_outcome = "deleted"
        intent.storage_request_id = outcome.request_id
        intent.object_version_id = outcome.version_id
        intent.reconciled_at = datetime.now(UTC)
        intent.lease_owner = None
        intent.lease_expires_at = None

    item.approved_by = item.approved_by or context.user.id
    item.approved_at = item.approved_at or datetime.now(UTC)
    item.executed_by = context.user.id
    item.status = "completed"
    item.completed_at = datetime.now(UTC)
    intent.state = "completed"
    intent.storage_outcome = "deleted"
    intent.completed_at = item.completed_at
    intent.lease_owner = None
    intent.lease_expires_at = None
    primary_copy.lifecycle_status = "deleted"
    primary_copy.last_verified_at = item.completed_at
    evidence.storage_deleted_at = item.completed_at
    digest = sha256(evidence.object_key.encode("utf-8")).hexdigest()
    tombstone = CargoDeliveryEvidenceTombstone(
        evidence_digest=digest,
        deletion_request_id=item.id,
        policy_version=policy.version,
        legal_basis_reference=policy.legal_validation_reference,
        copy_reconciliation_status="verified",
        deleted_at=item.completed_at,
    )
    db.add(tombstone)
    db.flush()
    copy_snapshot = [
        {
            "copy_class": copy.copy_class,
            "provider_reference": copy.provider_reference,
            "region": copy.region,
            "lifecycle_status": copy.lifecycle_status,
            "object_key_digest": sha256(copy.object_key_reference.encode("utf-8")).hexdigest(),
        }
        for copy in copies
    ]
    db.add(CargoDeliveryEvidenceDestructionCertificate(
        tombstone_id=tombstone.id,
        certificate_reference=f"CARGO-DESTROY-{uuid4().hex}",
        copy_inventory_snapshot=copy_snapshot,
        verification_status="verified",
        issued_by=context.user.id,
        issued_at=item.completed_at,
    ))
    evidence.lifecycle_state = "deleted"
    evidence.deletion_failure_code = None
    _audit(
        db, context=context, evidence=evidence, action="deletion_completed",
        outcome="success",
        metadata_extra={
            "policy_version": decision.policy_version,
            "retention_policy_version": policy.version,
            "decision_code": decision.decision_code,
            "reason_codes": list(decision.reason_codes),
        },
    )
    _commit_cargo_deletion_completion(db)
    return {"deletion_request_id": str(item.id), "status": "completed", "evidence_metadata_preserved": True}
