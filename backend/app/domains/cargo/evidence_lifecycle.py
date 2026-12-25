"""Governed lifecycle metadata for private cargo delivery evidence."""
# ruff: noqa: I001
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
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


class CargoDeliveryEvidence(Base):
    __tablename__ = "cargo_delivery_evidence"
    __table_args__ = (
        UniqueConstraint("object_key", name="uq_cargo_delivery_evidence_object_key"),
        UniqueConstraint("delivery_proof_id", name="uq_cargo_delivery_evidence_proof"),
        Index("ix_cargo_delivery_evidence_dispatch_state", "dispatch_id", "lifecycle_state"),
        Index("ix_cargo_delivery_evidence_retention", "retention_expires_at", "lifecycle_state"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    carrier_organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False,
    )
    dispatch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cargo_dispatches.id", ondelete="RESTRICT"), nullable=False,
    )
    delivery_proof_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cargo_delivery_proofs.id", ondelete="RESTRICT"),
    )
    object_key: Mapped[str] = mapped_column(String(512), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(120))
    content_length: Mapped[int | None] = mapped_column(Integer)
    upload_intent_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    upload_intent_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attached_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lifecycle_state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", server_default="pending")
    retention_policy_version: Mapped[str | None] = mapped_column(String(40))
    retention_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retention_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    classification_status: Mapped[str] = mapped_column(String(48), nullable=False, default="unclassified", server_default="unclassified")
    retention_legal_review_reference: Mapped[str | None] = mapped_column(String(160))
    retention_classified_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    retention_classified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retention_dpo_reviewed_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    retention_dpo_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    storage_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deletion_failure_code: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )


class CargoDeliveryEvidenceHold(Base):
    __tablename__ = "cargo_delivery_evidence_holds"
    __table_args__ = (Index("ix_cargo_evidence_hold_evidence_active", "evidence_id", "released_at"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    evidence_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cargo_delivery_evidence.id", ondelete="RESTRICT"), nullable=False,
    )
    case_reference: Mapped[str] = mapped_column(String(120), nullable=False)
    legal_basis: Mapped[str] = mapped_column(String(500), nullable=False)
    issued_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    dpo_reviewed_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    dpo_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    review_alerted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    release_note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CargoDeliveryEvidenceDeletionRequest(Base):
    __tablename__ = "cargo_delivery_evidence_deletion_requests"
    __table_args__ = (
        Index("ix_cargo_evidence_deletion_status", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    evidence_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cargo_delivery_evidence.id", ondelete="RESTRICT"), nullable=False,
    )
    requested_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"), nullable=False)
    approved_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    executed_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="requested", server_default="requested")
    failure_code: Mapped[str | None] = mapped_column(String(80))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dry_run_reference: Mapped[str | None] = mapped_column(String(160))
    batch_reference: Mapped[str | None] = mapped_column(String(120))
    copy_reconciliation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", server_default="pending")
    verified_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CargoDeliveryEvidenceAccessGrant(Base):
    __tablename__ = "cargo_delivery_evidence_access_grants"
    __table_args__ = (
        Index("ix_cargo_evidence_access_user_active", "user_id", "revoked_at", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    evidence_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cargo_delivery_evidence.id", ondelete="RESTRICT"), nullable=False,
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"), nullable=False,
    )
    granted_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"), nullable=False,
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)



class CargoDeliveryEvidenceRetentionPolicy(Base):
    __tablename__ = "cargo_delivery_evidence_retention_policies"
    __table_args__ = (
        CheckConstraint(
            "retention_months IS NULL OR retention_months > 0",
            name="ck_cargo_retention_policy_positive_duration",
        ),
        CheckConstraint(
            "status IN ('inactive', 'active', 'suspended', 'retired')",
            name="ck_cargo_retention_policy_status",
        ),
        CheckConstraint(
            "status <> 'active' OR (retention_months IS NOT NULL "
            "AND legal_validation_reference IS NOT NULL AND validated_by IS NOT NULL "
            "AND legal_validated_at IS NOT NULL AND dpo_review_reference IS NOT NULL "
            "AND dpo_reviewed_by IS NOT NULL AND dpo_reviewed_at IS NOT NULL "
            "AND owner_decision_reference IS NOT NULL AND owner_approved_by IS NOT NULL "
            "AND owner_approved_at IS NOT NULL AND activated_by IS NOT NULL "
            "AND activated_at IS NOT NULL)",
            name="ck_cargo_retention_policy_activation_approvals",
        ),
    )

    version: Mapped[str] = mapped_column(String(40), primary_key=True)
    retention_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="inactive", server_default="inactive")
    legal_validation_reference: Mapped[str | None] = mapped_column(String(160))
    validated_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    legal_validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dpo_review_reference: Mapped[str | None] = mapped_column(String(160))
    dpo_reviewed_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    dpo_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    owner_decision_reference: Mapped[str | None] = mapped_column(String(160))
    owner_approved_by: Mapped[str | None] = mapped_column(String(120))
    owner_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    activated_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CargoDeliveryEvidenceRightsRequest(Base):
    __tablename__ = "cargo_delivery_evidence_rights_requests"
    __table_args__ = (
        UniqueConstraint("request_reference", name="uq_cargo_evidence_rights_request_reference"),
        Index("ix_cargo_evidence_rights_evidence_status", "evidence_id", "assessment_status"),
        CheckConstraint(
            "request_type IN ('access', 'rectification', 'erasure', 'restriction', 'portability', 'objection')",
            name="ck_cargo_evidence_rights_request_type",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    evidence_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("cargo_delivery_evidence.id", ondelete="RESTRICT"), nullable=False)
    request_reference: Mapped[str] = mapped_column(String(80), nullable=False)
    request_type: Mapped[str] = mapped_column(String(24), nullable=False)
    requester_reference: Mapped[str] = mapped_column(String(160), nullable=False)
    identity_verification_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", server_default="pending")
    scope_review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", server_default="pending")
    assessment_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", server_default="pending")
    decision: Mapped[str | None] = mapped_column(String(24))
    decision_reason: Mapped[str | None] = mapped_column(String(500))
    legal_review_reference: Mapped[str | None] = mapped_column(String(160))
    dpo_review_reference: Mapped[str | None] = mapped_column(String(160))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assessed_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    assessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class CargoDeliveryEvidenceClassification(Base):
    __tablename__ = "cargo_delivery_evidence_classifications"
    __table_args__ = (
        UniqueConstraint("evidence_id", "classification_version", name="uq_cargo_evidence_classification_version"),
        Index("ix_cargo_evidence_classification_status", "evidence_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    evidence_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("cargo_delivery_evidence.id", ondelete="RESTRICT"), nullable=False)
    classification_version: Mapped[str] = mapped_column(String(48), nullable=False)
    accounting_record_class: Mapped[str | None] = mapped_column(String(48))
    commercial_correspondence_class: Mapped[str | None] = mapped_column(String(48))
    operational_evidence_class: Mapped[str | None] = mapped_column(String(48))
    personal_data_overlay: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    sensitive_data_overlay: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    authoritative_trigger_type: Mapped[str | None] = mapped_column(String(48))
    authoritative_trigger_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_reference: Mapped[str | None] = mapped_column(String(160))
    legal_basis_reference: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft", server_default="draft")
    classified_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"), nullable=False)
    classified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CargoDeliveryEvidenceRetentionAssessment(Base):
    __tablename__ = "cargo_delivery_evidence_retention_assessments"
    __table_args__ = (
        Index("ix_cargo_evidence_retention_assessment_status", "evidence_id", "status"),
        CheckConstraint(
            "status IN ('blocked', 'draft', 'pending_legal', 'pending_dpo', 'pending_owner', 'approved', 'rejected')",
            name="ck_cargo_evidence_retention_assessment_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    evidence_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("cargo_delivery_evidence.id", ondelete="RESTRICT"), nullable=False)
    classification_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("cargo_delivery_evidence_classifications.id", ondelete="RESTRICT"))
    policy_version: Mapped[str | None] = mapped_column(String(40), ForeignKey("cargo_delivery_evidence_retention_policies.version", ondelete="RESTRICT"))
    applicable_classes: Mapped[dict | None] = mapped_column(JSON)
    mandatory_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    selected_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    selected_class: Mapped[str | None] = mapped_column(String(48))
    trigger_type: Mapped[str | None] = mapped_column(String(48))
    trigger_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_reference: Mapped[str | None] = mapped_column(String(160))
    legal_review_reference: Mapped[str | None] = mapped_column(String(160))
    dpo_review_reference: Mapped[str | None] = mapped_column(String(160))
    owner_decision_reference: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="blocked", server_default="blocked")
    assessed_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    assessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CargoDeliveryEvidenceCopyInventory(Base):
    __tablename__ = "cargo_delivery_evidence_copy_inventory"
    __table_args__ = (
        UniqueConstraint("evidence_id", "copy_class", "object_key_reference", name="uq_cargo_evidence_copy_identity"),
        Index("ix_cargo_evidence_copy_status", "evidence_id", "lifecycle_status"),
        CheckConstraint(
            "copy_class IN ('primary', 'replica', 'cache', 'export', 'backup', 'restore')",
            name="ck_cargo_evidence_copy_class",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    evidence_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("cargo_delivery_evidence.id", ondelete="RESTRICT"), nullable=False)
    copy_class: Mapped[str] = mapped_column(String(24), nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(String(120))
    region: Mapped[str | None] = mapped_column(String(120))
    object_key_reference: Mapped[str] = mapped_column(String(512), nullable=False)
    lifecycle_status: Mapped[str] = mapped_column(String(24), nullable=False, default="unknown", server_default="unknown")
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expected_disposition_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disposition_reference: Mapped[str | None] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class CargoDeliveryEvidenceTombstone(Base):
    __tablename__ = "cargo_delivery_evidence_tombstones"
    __table_args__ = (
        UniqueConstraint("evidence_digest", name="uq_cargo_evidence_tombstone_digest"),
        UniqueConstraint("deletion_request_id", name="uq_cargo_evidence_tombstone_request"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    evidence_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    deletion_request_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("cargo_delivery_evidence_deletion_requests.id", ondelete="RESTRICT"), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(40), nullable=False)
    legal_basis_reference: Mapped[str] = mapped_column(String(160), nullable=False)
    copy_reconciliation_status: Mapped[str] = mapped_column(String(24), nullable=False)
    deleted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CargoDeliveryEvidenceDestructionCertificate(Base):
    __tablename__ = "cargo_delivery_evidence_destruction_certificates"
    __table_args__ = (
        UniqueConstraint("tombstone_id", name="uq_cargo_evidence_certificate_tombstone"),
        UniqueConstraint("certificate_reference", name="uq_cargo_evidence_certificate_reference"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tombstone_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("cargo_delivery_evidence_tombstones.id", ondelete="RESTRICT"), nullable=False)
    certificate_reference: Mapped[str] = mapped_column(String(120), nullable=False)
    copy_inventory_snapshot: Mapped[dict | None] = mapped_column(JSON)
    verification_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", server_default="pending")
    issued_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("staff_users.id", ondelete="RESTRICT"))
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CargoDeliveryEvidenceDeletionIntent(Base):
    """Durable, one-per-request record of storage deletion execution and recovery."""

    __tablename__ = "cargo_delivery_evidence_deletion_intents"
    __table_args__ = (
        UniqueConstraint("deletion_request_id", name="uq_cargo_deletion_intent_request"),
        UniqueConstraint("operation_key", name="uq_cargo_deletion_intent_operation_key"),
        CheckConstraint(
            "state IN ('prepared', 'executing', 'outcome_unknown', "
            "'confirmed_not_deleted', 'confirmed_deleted', 'completed', "
            "'cancelled', 'manual_review')",
            name="ck_cargo_deletion_intent_state",
        ),
        CheckConstraint(
            "storage_outcome IN ('unknown', 'deleted', 'not_deleted', 'permanent_failure')",
            name="ck_cargo_deletion_intent_storage_outcome",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_cargo_deletion_intent_attempt_count"),
        CheckConstraint(
            "(lease_owner IS NULL AND lease_expires_at IS NULL) OR "
            "(lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)",
            name="ck_cargo_deletion_intent_lease_pair",
        ),
        CheckConstraint(
            "state <> 'completed' OR "
            "(storage_outcome = 'deleted' AND completed_at IS NOT NULL)",
            name="ck_cargo_deletion_intent_completed",
        ),
        Index("ix_cargo_deletion_intent_recovery", "state", "lease_expires_at"),
        Index("ix_cargo_deletion_intent_created", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    deletion_request_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cargo_delivery_evidence_deletion_requests.id", ondelete="RESTRICT"),
        nullable=False,
    )
    operation_key: Mapped[str] = mapped_column(String(160), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="prepared", server_default="prepared")
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    endpoint_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    bucket: Mapped[str] = mapped_column(String(128), nullable=False)
    region: Mapped[str] = mapped_column(String(64), nullable=False)
    object_key_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    object_version_id: Mapped[str | None] = mapped_column(String(512))
    decision_version: Mapped[str] = mapped_column(String(40), nullable=False)
    decision_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    lease_owner: Mapped[str | None] = mapped_column(String(120))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    storage_request_id: Mapped[str | None] = mapped_column(String(160))
    storage_outcome: Mapped[str] = mapped_column(String(24), nullable=False, default="unknown", server_default="unknown")
    last_error_code: Mapped[str | None] = mapped_column(String(80))
    prepared_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )
