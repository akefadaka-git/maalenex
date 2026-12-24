from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import Column, String, Uuid, create_engine
from sqlalchemy.orm import Session

from app.db.base import Base

# Register the two FK targets used by the cargo governance tables without
# importing unrelated application domains into this focused SQLite test.
for table_name in ("cargo_delivery_evidence", "staff_users"):
    if table_name not in Base.metadata.tables:
        from sqlalchemy import Table
        Table(table_name, Base.metadata, Column("id", Uuid(as_uuid=True), primary_key=True))

from app.domains.cargo.evidence_lifecycle import (
    CargoDeliveryEvidenceClassification,
    CargoDeliveryEvidenceCopyInventory,
    CargoDeliveryEvidenceHold,
    CargoDeliveryEvidenceRetentionAssessment,
    CargoDeliveryEvidenceRetentionPolicy,
    CargoDeliveryEvidenceRightsRequest,
)
from app.domains.cargo.deletion_decision import build_deletion_facts, evaluate_deletion


def _database_snapshot(*, mandatory_deadline, selected_deadline):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    tables = [
        CargoDeliveryEvidenceClassification.__table__,
        CargoDeliveryEvidenceCopyInventory.__table__,
        CargoDeliveryEvidenceHold.__table__,
        CargoDeliveryEvidenceRetentionAssessment.__table__,
        CargoDeliveryEvidenceRetentionPolicy.__table__,
        CargoDeliveryEvidenceRightsRequest.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)
    db = Session(engine)
    now = datetime(2026, 12, 24, 12, 0, 0)
    evidence_id = uuid4()
    classifier_id, reviewer_id = uuid4(), uuid4()
    requester_id, verifier_id, approver_id = uuid4(), uuid4(), uuid4()
    evidence = SimpleNamespace(
        id=evidence_id,
        retention_policy_version="policy-v1",
        classification_status="ordinary",
        retention_dpo_reviewed_at=now - timedelta(days=10),
        storage_deleted_at=None,
    )
    classification = CargoDeliveryEvidenceClassification(
        id=uuid4(),
        evidence_id=evidence_id,
        classification_version="classification-v1",
        status="reviewed",
        classified_by=classifier_id,
        classified_at=now - timedelta(days=20),
        reviewed_by=reviewer_id,
        reviewed_at=now - timedelta(days=19),
        sensitive_data_overlay=False,
    )
    policy = CargoDeliveryEvidenceRetentionPolicy(
        version="policy-v1",
        retention_months=12,
        status="active",
        legal_validation_reference="LEGAL-1",
        validated_by=uuid4(),
        legal_validated_at=now - timedelta(days=40),
        dpo_review_reference="DPO-1",
        dpo_reviewed_by=uuid4(),
        dpo_reviewed_at=now - timedelta(days=39),
        owner_decision_reference="OWNER-1",
        owner_approved_by="owner",
        owner_approved_at=now - timedelta(days=38),
        activated_by=uuid4(),
        activated_at=now - timedelta(days=37),
    )
    assessment = CargoDeliveryEvidenceRetentionAssessment(
        id=uuid4(),
        evidence_id=evidence_id,
        classification_id=classification.id,
        policy_version="policy-v1",
        selected_deadline=selected_deadline,
        mandatory_deadline=mandatory_deadline,
        status="approved",
        approved_by=uuid4(),
        approved_at=now - timedelta(days=2),
    )
    primary_copy = CargoDeliveryEvidenceCopyInventory(
        id=uuid4(),
        evidence_id=evidence_id,
        copy_class="primary",
        provider_reference="provider-1",
        object_key_reference="objects/evidence-1",
        lifecycle_status="present",
        last_verified_at=now - timedelta(hours=1),
    )
    db.add_all([classification, policy, assessment, primary_copy])
    db.commit()
    deletion_request = SimpleNamespace(
        status="requested",
        copy_reconciliation_status="verified",
        dry_run_reference="dry-run-1",
        verified_at=now - timedelta(hours=1),
        requested_by=requester_id,
        verified_by=verifier_id,
    )
    facts = build_deletion_facts(
        db,
        evidence=evidence,
        deletion_request=deletion_request,
        approver_id=approver_id,
        now=now,
        deletion_enabled=True,
    )
    return db, facts


def test_adapter_uses_mandatory_deadline_as_floor_over_earlier_selected_date():
    now = datetime(2026, 12, 24, 12, 0, 0)
    db, facts = _database_snapshot(
        mandatory_deadline=now + timedelta(days=30),
        selected_deadline=now - timedelta(days=10),
    )
    try:
        decision = evaluate_deletion(facts)
        assert facts.retention_obligations_resolved is True
        assert facts.retention_expired is False
        assert decision.allowed is False
        assert "retention_not_expired" in decision.reason_codes
    finally:
        db.close()


def test_adapter_allows_expiry_only_when_selected_and_mandatory_deadlines_pass():
    now = datetime(2026, 12, 24, 12, 0, 0)
    db, facts = _database_snapshot(
        mandatory_deadline=now - timedelta(days=20),
        selected_deadline=now - timedelta(days=10),
    )
    try:
        decision = evaluate_deletion(facts)
        assert facts.retention_obligations_resolved is True
        assert facts.retention_expired is True
        assert decision.allowed is True
    finally:
        db.close()
