from app.core.config import settings
from app.domains.cargo.evidence_lifecycle import (
    CargoDeliveryEvidenceClassification,
    CargoDeliveryEvidenceCopyInventory,
    CargoDeliveryEvidenceDestructionCertificate,
    CargoDeliveryEvidenceRetentionAssessment,
    CargoDeliveryEvidenceRetentionPolicy,
    CargoDeliveryEvidenceRightsRequest,
    CargoDeliveryEvidenceTombstone,
)


def test_retention_policy_is_inactive_and_has_no_default_duration():
    table = CargoDeliveryEvidenceRetentionPolicy.__table__
    assert table.c.retention_months.nullable is True
    assert table.c.status.server_default.arg == "inactive"
    assert "ck_cargo_retention_policy_activation_approvals" in {
        constraint.name for constraint in table.constraints
    }


def test_rights_requests_are_separate_from_deletion_requests():
    columns = set(CargoDeliveryEvidenceRightsRequest.__table__.columns.keys())
    assert {"request_reference", "request_type", "requester_reference"} <= columns
    assert {
        "identity_verification_status",
        "scope_review_status",
        "assessment_status",
    } <= columns
    assert "decision_reason" in columns


def test_classification_supports_multiple_axes_and_overlays():
    columns = set(CargoDeliveryEvidenceClassification.__table__.columns.keys())
    assert {
        "accounting_record_class",
        "commercial_correspondence_class",
        "operational_evidence_class",
        "personal_data_overlay",
        "sensitive_data_overlay",
        "authoritative_trigger_at",
    } <= columns


def test_retention_assessment_records_latest_mandatory_deadline():
    columns = set(CargoDeliveryEvidenceRetentionAssessment.__table__.columns.keys())
    assert {
        "applicable_classes",
        "mandatory_deadline",
        "selected_deadline",
        "owner_decision_reference",
    } <= columns


def test_copy_inventory_covers_primary_and_backup_copies():
    constraints = [
        str(constraint.sqltext)
        for constraint in CargoDeliveryEvidenceCopyInventory.__table__.constraints
        if getattr(constraint, "name", None) == "ck_cargo_evidence_copy_class"
    ]
    assert len(constraints) == 1
    assert all(
        value in constraints[0]
        for value in ("primary", "replica", "cache", "export", "backup", "restore")
    )


def test_tombstones_and_certificates_are_distinct_minimized_records():
    assert "evidence_digest" in CargoDeliveryEvidenceTombstone.__table__.columns
    assert "copy_inventory_snapshot" in CargoDeliveryEvidenceDestructionCertificate.__table__.columns


def test_cargo_retention_and_deletion_kill_switches_default_off():
    assert settings.cargo_evidence_retention_activation_enabled is False
    assert settings.cargo_evidence_deletion_enabled is False
    assert settings.cargo_evidence_orphan_cleanup_enabled is False
    assert settings.object_storage_enabled is False
