"""Replace provisional Cargo retention defaults with an inactive, governed model.

Revision ID: 0024_cargo_retention_replacement
Revises: 0023_evidence_hold_review
"""
from alembic import op
import sqlalchemy as sa

revision = "0024_cargo_retention_replacement"
down_revision = "0023_evidence_hold_review"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # No retention duration or active policy is assumed by this replacement.
    op.alter_column(
        "cargo_delivery_evidence_retention_policies",
        "retention_months",
        existing_type=sa.Integer(),
        nullable=True,
    )
    op.alter_column(
        "cargo_delivery_evidence_retention_policies",
        "status",
        existing_type=sa.String(length=24),
        server_default="inactive",
    )
    op.execute(sa.text(
        "UPDATE cargo_delivery_evidence_retention_policies "
        "SET status = 'inactive', retention_months = NULL"
    ))
    op.execute(sa.text(
        "UPDATE cargo_delivery_evidence "
        "SET retention_policy_version = NULL, retention_started_at = NULL, "
        "retention_expires_at = NULL "
        "WHERE retention_policy_version LIKE 'owner-approved-provisional-%'"
    ))

    op.add_column(
        "cargo_delivery_evidence_retention_policies",
        sa.Column("legal_validated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "cargo_delivery_evidence_retention_policies",
        sa.Column("dpo_review_reference", sa.String(length=160), nullable=True),
    )
    op.add_column(
        "cargo_delivery_evidence_retention_policies",
        sa.Column("dpo_reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "cargo_delivery_evidence_retention_policies",
        sa.Column("owner_decision_reference", sa.String(length=160), nullable=True),
    )
    op.add_column(
        "cargo_delivery_evidence_retention_policies",
        sa.Column("owner_approved_by", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "cargo_delivery_evidence_retention_policies",
        sa.Column("owner_approved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "cargo_delivery_evidence_retention_policies",
        sa.Column("activated_by", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column(
        "cargo_delivery_evidence_retention_policies",
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_cargo_retention_policy_activated_by_staff",
        "cargo_delivery_evidence_retention_policies",
        "staff_users",
        ["activated_by"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_cargo_retention_policy_positive_duration",
        "cargo_delivery_evidence_retention_policies",
        "retention_months IS NULL OR retention_months > 0",
    )
    op.create_check_constraint(
        "ck_cargo_retention_policy_status",
        "cargo_delivery_evidence_retention_policies",
        "status IN ('inactive', 'active', 'suspended', 'retired')",
    )
    op.create_check_constraint(
        "ck_cargo_retention_policy_activation_approvals",
        "cargo_delivery_evidence_retention_policies",
        "status <> 'active' OR (retention_months IS NOT NULL "
        "AND legal_validation_reference IS NOT NULL AND validated_by IS NOT NULL "
        "AND legal_validated_at IS NOT NULL AND dpo_review_reference IS NOT NULL "
        "AND dpo_reviewed_by IS NOT NULL AND dpo_reviewed_at IS NOT NULL "
        "AND owner_decision_reference IS NOT NULL AND owner_approved_by IS NOT NULL "
        "AND owner_approved_at IS NOT NULL AND activated_by IS NOT NULL "
        "AND activated_at IS NOT NULL)",
    )

    op.add_column(
        "cargo_delivery_evidence_deletion_requests",
        sa.Column("dry_run_reference", sa.String(length=160), nullable=True),
    )
    op.add_column(
        "cargo_delivery_evidence_deletion_requests",
        sa.Column("batch_reference", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "cargo_delivery_evidence_deletion_requests",
        sa.Column(
            "copy_reconciliation_status",
            sa.String(length=24),
            server_default="pending",
            nullable=False,
        ),
    )
    op.add_column(
        "cargo_delivery_evidence_deletion_requests",
        sa.Column("verified_by", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column(
        "cargo_delivery_evidence_deletion_requests",
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_cargo_evidence_deletion_verified_by_staff",
        "cargo_delivery_evidence_deletion_requests",
        "staff_users",
        ["verified_by"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_table(
        "cargo_delivery_evidence_rights_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("evidence_id", sa.Uuid(as_uuid=True), sa.ForeignKey("cargo_delivery_evidence.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("request_reference", sa.String(length=80), nullable=False),
        sa.Column("request_type", sa.String(length=24), nullable=False),
        sa.Column("requester_reference", sa.String(length=160), nullable=False),
        sa.Column("identity_verification_status", sa.String(length=24), server_default="pending", nullable=False),
        sa.Column("scope_review_status", sa.String(length=24), server_default="pending", nullable=False),
        sa.Column("assessment_status", sa.String(length=24), server_default="pending", nullable=False),
        sa.Column("decision", sa.String(length=24), nullable=True),
        sa.Column("decision_reason", sa.String(length=500), nullable=True),
        sa.Column("legal_review_reference", sa.String(length=160), nullable=True),
        sa.Column("dpo_review_reference", sa.String(length=160), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("assessed_by", sa.Uuid(as_uuid=True), sa.ForeignKey("staff_users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("request_reference", name="uq_cargo_evidence_rights_request_reference"),
        sa.CheckConstraint(
            "request_type IN ('access', 'rectification', 'erasure', 'restriction', 'portability', 'objection')",
            name="ck_cargo_evidence_rights_request_type",
        ),
    )
    op.create_index(
        "ix_cargo_evidence_rights_evidence_status",
        "cargo_delivery_evidence_rights_requests",
        ["evidence_id", "assessment_status"],
    )

    op.create_table(
        "cargo_delivery_evidence_classifications",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("evidence_id", sa.Uuid(as_uuid=True), sa.ForeignKey("cargo_delivery_evidence.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("classification_version", sa.String(length=48), nullable=False),
        sa.Column("accounting_record_class", sa.String(length=48), nullable=True),
        sa.Column("commercial_correspondence_class", sa.String(length=48), nullable=True),
        sa.Column("operational_evidence_class", sa.String(length=48), nullable=True),
        sa.Column("personal_data_overlay", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("sensitive_data_overlay", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("authoritative_trigger_type", sa.String(length=48), nullable=True),
        sa.Column("authoritative_trigger_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_reference", sa.String(length=160), nullable=True),
        sa.Column("legal_basis_reference", sa.String(length=160), nullable=True),
        sa.Column("status", sa.String(length=24), server_default="draft", nullable=False),
        sa.Column("classified_by", sa.Uuid(as_uuid=True), sa.ForeignKey("staff_users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("classified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_by", sa.Uuid(as_uuid=True), sa.ForeignKey("staff_users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("evidence_id", "classification_version", name="uq_cargo_evidence_classification_version"),
    )
    op.create_index(
        "ix_cargo_evidence_classification_status",
        "cargo_delivery_evidence_classifications",
        ["evidence_id", "status"],
    )

    op.create_table(
        "cargo_delivery_evidence_retention_assessments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("evidence_id", sa.Uuid(as_uuid=True), sa.ForeignKey("cargo_delivery_evidence.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("classification_id", sa.Uuid(as_uuid=True), sa.ForeignKey("cargo_delivery_evidence_classifications.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("policy_version", sa.String(length=40), sa.ForeignKey("cargo_delivery_evidence_retention_policies.version", ondelete="RESTRICT"), nullable=True),
        sa.Column("applicable_classes", sa.JSON(), nullable=True),
        sa.Column("mandatory_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("selected_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("selected_class", sa.String(length=48), nullable=True),
        sa.Column("trigger_type", sa.String(length=48), nullable=True),
        sa.Column("trigger_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_reference", sa.String(length=160), nullable=True),
        sa.Column("legal_review_reference", sa.String(length=160), nullable=True),
        sa.Column("dpo_review_reference", sa.String(length=160), nullable=True),
        sa.Column("owner_decision_reference", sa.String(length=160), nullable=True),
        sa.Column("status", sa.String(length=24), server_default="blocked", nullable=False),
        sa.Column("assessed_by", sa.Uuid(as_uuid=True), sa.ForeignKey("staff_users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.Uuid(as_uuid=True), sa.ForeignKey("staff_users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('blocked', 'draft', 'pending_legal', 'pending_dpo', 'pending_owner', 'approved', 'rejected')",
            name="ck_cargo_evidence_retention_assessment_status",
        ),
    )
    op.create_index(
        "ix_cargo_evidence_retention_assessment_status",
        "cargo_delivery_evidence_retention_assessments",
        ["evidence_id", "status"],
    )

    op.create_table(
        "cargo_delivery_evidence_copy_inventory",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("evidence_id", sa.Uuid(as_uuid=True), sa.ForeignKey("cargo_delivery_evidence.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("copy_class", sa.String(length=24), nullable=False),
        sa.Column("provider_reference", sa.String(length=120), nullable=True),
        sa.Column("region", sa.String(length=120), nullable=True),
        sa.Column("object_key_reference", sa.String(length=512), nullable=False),
        sa.Column("lifecycle_status", sa.String(length=24), server_default="unknown", nullable=False),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expected_disposition_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("disposition_reference", sa.String(length=160), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("evidence_id", "copy_class", "object_key_reference", name="uq_cargo_evidence_copy_identity"),
        sa.CheckConstraint(
            "copy_class IN ('primary', 'replica', 'cache', 'export', 'backup', 'restore')",
            name="ck_cargo_evidence_copy_class",
        ),
    )
    op.create_index(
        "ix_cargo_evidence_copy_status",
        "cargo_delivery_evidence_copy_inventory",
        ["evidence_id", "lifecycle_status"],
    )

    op.create_table(
        "cargo_delivery_evidence_tombstones",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("evidence_digest", sa.String(length=64), nullable=False),
        sa.Column("deletion_request_id", sa.Uuid(as_uuid=True), sa.ForeignKey("cargo_delivery_evidence_deletion_requests.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("policy_version", sa.String(length=40), nullable=False),
        sa.Column("legal_basis_reference", sa.String(length=160), nullable=False),
        sa.Column("copy_reconciliation_status", sa.String(length=24), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("evidence_digest", name="uq_cargo_evidence_tombstone_digest"),
        sa.UniqueConstraint("deletion_request_id", name="uq_cargo_evidence_tombstone_request"),
    )

    op.create_table(
        "cargo_delivery_evidence_destruction_certificates",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("tombstone_id", sa.Uuid(as_uuid=True), sa.ForeignKey("cargo_delivery_evidence_tombstones.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("certificate_reference", sa.String(length=120), nullable=False),
        sa.Column("copy_inventory_snapshot", sa.JSON(), nullable=True),
        sa.Column("verification_status", sa.String(length=24), server_default="pending", nullable=False),
        sa.Column("issued_by", sa.Uuid(as_uuid=True), sa.ForeignKey("staff_users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("tombstone_id", name="uq_cargo_evidence_certificate_tombstone"),
        sa.UniqueConstraint("certificate_reference", name="uq_cargo_evidence_certificate_reference"),
    )


def downgrade() -> None:
    op.drop_table("cargo_delivery_evidence_destruction_certificates")
    op.drop_table("cargo_delivery_evidence_tombstones")
    op.drop_index("ix_cargo_evidence_copy_status", table_name="cargo_delivery_evidence_copy_inventory")
    op.drop_table("cargo_delivery_evidence_copy_inventory")
    op.drop_index("ix_cargo_evidence_retention_assessment_status", table_name="cargo_delivery_evidence_retention_assessments")
    op.drop_table("cargo_delivery_evidence_retention_assessments")
    op.drop_index("ix_cargo_evidence_classification_status", table_name="cargo_delivery_evidence_classifications")
    op.drop_table("cargo_delivery_evidence_classifications")
    op.drop_index("ix_cargo_evidence_rights_evidence_status", table_name="cargo_delivery_evidence_rights_requests")
    op.drop_table("cargo_delivery_evidence_rights_requests")
    op.drop_constraint("fk_cargo_evidence_deletion_verified_by_staff", "cargo_delivery_evidence_deletion_requests", type_="foreignkey")
    for column in ("verified_at", "verified_by", "copy_reconciliation_status", "batch_reference", "dry_run_reference"):
        op.drop_column("cargo_delivery_evidence_deletion_requests", column)
    op.drop_constraint("ck_cargo_retention_policy_activation_approvals", "cargo_delivery_evidence_retention_policies", type_="check")
    op.drop_constraint("ck_cargo_retention_policy_status", "cargo_delivery_evidence_retention_policies", type_="check")
    op.drop_constraint("ck_cargo_retention_policy_positive_duration", "cargo_delivery_evidence_retention_policies", type_="check")
    op.drop_constraint("fk_cargo_retention_policy_activated_by_staff", "cargo_delivery_evidence_retention_policies", type_="foreignkey")
    for column in ("activated_at", "activated_by", "owner_approved_at", "owner_approved_by", "owner_decision_reference", "dpo_reviewed_at", "dpo_review_reference", "legal_validated_at"):
        op.drop_column("cargo_delivery_evidence_retention_policies", column)
    # Keep the duration nullable and status default inactive: downgrading must not
    # resurrect the unapproved provisional retention schedule.
