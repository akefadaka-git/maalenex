from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.domains.cargo.governance_interlocks import (
    deletion_governance_blockers,
    has_active_dpo_suspension,
    has_blocking_rights_request,
    has_incomplete_sensitive_review,
)


class FakeDB:
    def __init__(self, values):
        self.values = iter(values)

    def scalar(self, statement):
        return next(self.values)


def test_open_rights_request_blocks_deletion():
    assert has_blocking_rights_request(FakeDB([uuid4()]), uuid4())


def test_closed_rights_request_does_not_block_deletion():
    assert not has_blocking_rights_request(FakeDB([None]), uuid4())


def test_active_dpo_suspension_blocks_deletion():
    assert has_active_dpo_suspension(FakeDB([uuid4()]), uuid4())


def test_released_dpo_suspension_does_not_block_deletion():
    assert not has_active_dpo_suspension(FakeDB([None]), uuid4())


def test_missing_or_unreviewed_classification_blocks_deletion():
    evidence_id = uuid4()
    assert has_incomplete_sensitive_review(FakeDB([None]), evidence_id)
    unreviewed = SimpleNamespace(status="pending_dpo", sensitive_data_overlay=True)
    assert has_incomplete_sensitive_review(FakeDB([unreviewed]), evidence_id)


def test_sensitive_data_requires_independent_dpo_review():
    evidence_id = uuid4()
    actor = uuid4()
    sensitive = SimpleNamespace(
        status="reviewed", sensitive_data_overlay=True, classified_by=actor,
        reviewed_by=actor, reviewed_at=datetime.now(UTC),
    )
    assert has_incomplete_sensitive_review(FakeDB([sensitive]), evidence_id)
    sensitive.reviewed_by = uuid4()
    assert not has_incomplete_sensitive_review(FakeDB([sensitive]), evidence_id)


def test_non_sensitive_reviewed_classification_needs_no_extra_sensitive_gate():
    classification = SimpleNamespace(status="reviewed", sensitive_data_overlay=False)
    assert not has_incomplete_sensitive_review(FakeDB([classification]), uuid4())


def test_combined_interlocks_return_all_blocker_codes():
    evidence_id = uuid4()
    unreviewed = SimpleNamespace(status="draft", sensitive_data_overlay=True)
    db = FakeDB([uuid4(), uuid4(), unreviewed])
    assert deletion_governance_blockers(db, evidence_id) == (
        "rights_request_open",
        "dpo_suspension_active",
        "classification_or_sensitive_review_incomplete",
    )


def test_dpo_suspension_release_requires_three_distinct_people(monkeypatch):
    from app.routers import cargo_evidence_lifecycle as routes

    issuer, reviewer, releaser = uuid4(), uuid4(), uuid4()
    evidence_id = uuid4()
    suspension = SimpleNamespace(
        id=uuid4(), evidence_id=evidence_id, case_reference="DPO-SUSPENSION:case-1",
        released_at=None, issued_by=issuer, dpo_reviewed_by=reviewer,
        dpo_reviewed_at=datetime.now(UTC), released_by=None, release_note=None,
    )
    evidence = SimpleNamespace(
        id=evidence_id, dispatch_id=uuid4(), carrier_organization_id=uuid4(),
        delivery_proof_id=uuid4(), verified_at=datetime.now(UTC),
    )
    review_event = SimpleNamespace(metadata_redacted={
        "hold_id": str(suspension.id), "review_outcome": "release_recommended",
    })
    scalar_values = iter([suspension, evidence, suspension, None])
    db = SimpleNamespace(
        scalar=lambda statement: next(scalar_values),
        scalars=lambda statement: SimpleNamespace(all=lambda: [review_event]),
        commit=lambda: None,
    )
    context = SimpleNamespace(user=SimpleNamespace(id=releaser))
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: None)
    result = routes.release_evidence_dpo_suspension(
        suspension.id, routes.EvidenceDpoSuspensionRelease(note="Independent release"),
        SimpleNamespace(), context, db,
    )
    assert result["status"] == "released"
    assert suspension.released_by == releaser
    assert suspension.released_at is not None


def test_dpo_suspension_issuer_cannot_release_own_suspension(monkeypatch):
    from fastapi import HTTPException

    from app.routers import cargo_evidence_lifecycle as routes

    issuer, reviewer = uuid4(), uuid4()
    suspension = SimpleNamespace(
        id=uuid4(), evidence_id=uuid4(), case_reference="DPO-SUSPENSION:case-2",
        released_at=None, issued_by=issuer, dpo_reviewed_by=reviewer,
        dpo_reviewed_at=datetime.now(UTC),
    )
    evidence = SimpleNamespace(id=suspension.evidence_id)
    scalar_values = iter([suspension, evidence, suspension])
    db = SimpleNamespace(scalar=lambda statement: next(scalar_values))
    context = SimpleNamespace(user=SimpleNamespace(id=issuer))
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    with pytest.raises(HTTPException) as error:
        routes.release_evidence_dpo_suspension(
            suspension.id, routes.EvidenceDpoSuspensionRelease(note="Attempted self release"),
            SimpleNamespace(), context, db,
        )
    assert error.value.status_code == 409


def test_final_deletion_approval_rechecks_governance_interlocks(monkeypatch):
    from fastapi import HTTPException

    from app.routers import cargo_evidence_lifecycle as routes

    requester, verifier, approver = uuid4(), uuid4(), uuid4()
    evidence_id = uuid4()
    item = SimpleNamespace(
        id=uuid4(), evidence_id=evidence_id, status="requested",
        requested_by=requester, verified_by=verifier,
        copy_reconciliation_status="verified", dry_run_reference="dry-run-1",
    )
    evidence = SimpleNamespace(id=evidence_id, retention_policy_version="policy-v1")
    values = iter([item, evidence, item])
    db = SimpleNamespace(scalar=lambda statement: next(values))
    context = SimpleNamespace(user=SimpleNamespace(id=approver))
    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        routes, "deletion_governance_blockers",
        lambda *args, **kwargs: ("rights_request_open",),
    )
    monkeypatch.setattr(
        routes, "prepare_cargo_delivery_delete_target",
        lambda **kwargs: pytest.fail("storage preparation must not run while governance is blocked"),
    )
    with pytest.raises(HTTPException) as error:
        routes.approve_and_execute_evidence_deletion(
            item.id, SimpleNamespace(), SimpleNamespace(), context, db,
        )
    assert error.value.status_code == 409
    assert "rights_request_open" in error.value.detail


def test_dpo_suspension_release_rejects_review_without_release_recommendation(monkeypatch):
    from fastapi import HTTPException

    from app.routers import cargo_evidence_lifecycle as routes

    issuer, reviewer, releaser = uuid4(), uuid4(), uuid4()
    evidence_id = uuid4()
    suspension = SimpleNamespace(
        id=uuid4(), evidence_id=evidence_id, case_reference="DPO-SUSPENSION:case-3",
        released_at=None, issued_by=issuer, dpo_reviewed_by=reviewer,
        dpo_reviewed_at=datetime.now(UTC),
    )
    evidence = SimpleNamespace(id=evidence_id)
    review_event = SimpleNamespace(metadata_redacted={
        "hold_id": str(suspension.id), "review_outcome": "reviewed",
    })
    scalar_values = iter([suspension, evidence, suspension])
    db = SimpleNamespace(
        scalar=lambda statement: next(scalar_values),
        scalars=lambda statement: SimpleNamespace(all=lambda: [review_event]),
    )
    context = SimpleNamespace(user=SimpleNamespace(id=releaser))
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    with pytest.raises(HTTPException) as error:
        routes.release_evidence_dpo_suspension(
            suspension.id, routes.EvidenceDpoSuspensionRelease(note="Attempted release"),
            SimpleNamespace(), context, db,
        )
    assert error.value.status_code == 409
    assert "recommend release" in error.value.detail


def test_final_approval_reloads_facts_after_dry_run_and_never_deletes_on_new_rights_request(monkeypatch):
    from fastapi import HTTPException

    from app.routers import cargo_evidence_lifecycle as routes

    requester, verifier, approver = uuid4(), uuid4(), uuid4()
    evidence_id = uuid4()
    item = SimpleNamespace(
        id=uuid4(), evidence_id=evidence_id, status="requested",
        requested_by=requester, verified_by=verifier,
        copy_reconciliation_status="verified", dry_run_reference="dry-run-approved",
        verified_at=datetime.now(UTC), approved_by=None, approved_at=None,
        executed_by=None,
    )
    evidence = SimpleNamespace(
        id=evidence_id, retention_policy_version="policy-v1",
        classification_status="ordinary",
        retention_dpo_reviewed_at=datetime.now(UTC),
        retention_expires_at=datetime(2020, 1, 1, tzinfo=UTC),
        storage_deleted_at=None, object_key="private/evidence/object",
        carrier_organization_id=uuid4(), dispatch_id=uuid4(),
        lifecycle_state="attached", deletion_failure_code=None,
    )
    primary = SimpleNamespace(
        copy_class="primary", lifecycle_status="present",
        last_verified_at=datetime.now(UTC), provider_reference="private-store",
        region="eu", object_key_reference=evidence.object_key,
    )
    scalar_values = iter([item, evidence, item])
    db = SimpleNamespace(
        scalar=lambda statement: next(scalar_values),
        scalars=lambda statement: SimpleNamespace(all=lambda: [primary]),
        add=lambda value: None, flush=lambda: None, commit=lambda: None,
    )
    context = SimpleNamespace(user=SimpleNamespace(id=approver))

    # The earlier dry-run snapshot was eligible. A rights request is opened
    # after that snapshot and is visible only to the final fresh adapter read.
    dry_run_snapshot = SimpleNamespace(
        deletion_enabled=True, evidence_exists=True, already_deleted=False,
        retention_obligations_resolved=True, rights_requests_clear=True,
        legal_holds_clear=True, dpo_suspensions_clear=True,
        classification_complete=True, sensitive_review_complete=True,
        retention_policy_approved=True, retention_expired=True,
        copy_inventory_complete=True, secondary_copies_clear=True,
        primary_copy_available=True, request_executable=True,
        requester_id=str(requester), verifier_id=str(verifier), approver_id=str(approver),
    )
    assert routes.evaluate_deletion(dry_run_snapshot).allowed is True

    current_snapshot = SimpleNamespace(**{
        **vars(dry_run_snapshot),
        "rights_requests_clear": False,
    })
    adapter_calls = []
    def fresh_snapshot(*args, **kwargs):
        adapter_calls.append(kwargs)
        return current_snapshot

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: SimpleNamespace(
        version="policy-v1", legal_validation_reference="legal-review",
    ))
    monkeypatch.setattr(routes, "build_deletion_facts", fresh_snapshot)
    monkeypatch.setattr(
        routes, "prepare_cargo_delivery_delete_target",
        lambda **kwargs: pytest.fail("storage preparation must not run after a new rights request"),
    )

    with pytest.raises(HTTPException) as error:
        routes.approve_and_execute_evidence_deletion(
            item.id, routes.EvidenceDeletionApproval(confirmation="approve"),
            SimpleNamespace(), context, db,
        )

    assert error.value.status_code == 409
    assert "rights_request_open" in error.value.detail
    assert len(adapter_calls) == 1
    assert item.approved_by is None



@pytest.mark.parametrize("blocked", [False, True])
def test_final_deletion_audit_records_policy_and_decision_tuple(monkeypatch, blocked):
    from datetime import timedelta

    from fastapi import HTTPException

    from app.domains.cargo.evidence_lifecycle import CargoDeliveryEvidenceDeletionIntent
    from app.routers import cargo_evidence_lifecycle as routes

    requester, verifier, approver = uuid4(), uuid4(), uuid4()
    evidence_id = uuid4()
    now = datetime.now(UTC)
    item = SimpleNamespace(
        id=uuid4(), evidence_id=evidence_id, status="requested",
        requested_by=requester, verified_by=verifier,
        copy_reconciliation_status="verified", dry_run_reference="dry-run-audit",
        verified_at=now, approved_by=None, approved_at=None, executed_by=None,
        completed_at=None, failure_code=None,
    )
    evidence = SimpleNamespace(
        id=evidence_id, retention_policy_version="retention-v7",
        classification_status="ordinary", retention_dpo_reviewed_at=now,
        retention_expires_at=now - timedelta(days=1), storage_deleted_at=None,
        object_key="cargo-delivery/org/dispatch/audit-object",
        carrier_organization_id="org", dispatch_id="dispatch",
        lifecycle_state="attached", deletion_failure_code=None,
    )
    primary = SimpleNamespace(
        id=uuid4(), copy_class="primary", lifecycle_status="present", last_verified_at=now,
        provider_reference="provider", region="region",
        object_key_reference=evidence.object_key,
    )
    policy = SimpleNamespace(version="retention-v7", legal_validation_reference="LEGAL-7")
    facts = SimpleNamespace(
        deletion_enabled=True, evidence_exists=True, already_deleted=False,
        retention_obligations_resolved=True, rights_requests_clear=not blocked,
        legal_holds_clear=True, dpo_suspensions_clear=True,
        classification_complete=True, sensitive_review_complete=True,
        retention_policy_approved=True, retention_expired=True,
        copy_inventory_complete=True, secondary_copies_clear=True,
        primary_copy_available=True, request_executable=True,
        requester_id=str(requester), verifier_id=str(verifier),
        approver_id=str(approver),
    )
    commits, audit_events, storage_calls, added = [], [], [], []

    class FakeDB:
        def scalar(self, statement):
            query = str(statement)
            if "cargo_delivery_evidence_deletion_intents" in query:
                return next((value for value in added if isinstance(
                    value, CargoDeliveryEvidenceDeletionIntent,
                )), None)
            if "cargo_delivery_evidence_deletion_requests" in query:
                return item
            if "cargo_delivery_evidence" in query:
                return evidence
            raise AssertionError(f"Unexpected scalar query: {query}")

        def scalars(self, statement):
            return SimpleNamespace(all=lambda: [primary])

        def add(self, value):
            added.append(value)

        def flush(self):
            return None

        def commit(self):
            commits.append(True)

    db = FakeDB()
    context = SimpleNamespace(user=SimpleNamespace(id=approver))
    target = SimpleNamespace(
        provider="s3_compatible_unversioned",
        endpoint_fingerprint="a" * 64,
        bucket="bucket", region="region", object_key=evidence.object_key,
        versioning_status="Disabled",
    )
    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)
    monkeypatch.setattr(routes, "_claim_cargo_deletion_execution", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: facts)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: audit_events.append(kwargs))
    monkeypatch.setattr(routes, "_persist_deletion_audit_event", lambda **kwargs: None)
    monkeypatch.setattr(routes, "prepare_cargo_delivery_delete_target", lambda **kwargs: target)
    monkeypatch.setattr(
        routes, "execute_cargo_delivery_delete",
        lambda **kwargs: (storage_calls.append(kwargs) or SimpleNamespace(
            outcome="deleted", request_id="request-1", version_id=None,
        )),
    )

    if blocked:
        with pytest.raises(HTTPException) as error:
            routes.approve_and_execute_evidence_deletion(
                item.id, routes.EvidenceDeletionApproval(confirmation="approve"),
                SimpleNamespace(), context, db,
            )
        assert error.value.status_code == 409
        expected_action = "deletion_decision_denied"
        expected_code = "rights_request_open"
    else:
        result = routes.approve_and_execute_evidence_deletion(
            item.id, routes.EvidenceDeletionApproval(confirmation="approve"),
            SimpleNamespace(), context, db,
        )
        assert result["status"] == "completed"
        expected_action = "deletion_completed"
        expected_code = "deletion_allowed"

    event = audit_events[-1]
    assert event["action"] == expected_action
    assert event["metadata_extra"] == {
        "policy_version": "cargo-deletion-v1",
        "retention_policy_version": "retention-v7",
        "decision_code": expected_code,
        "reason_codes": ["rights_request_open"] if blocked else [],
    }
    assert len(commits) == (1 if blocked else 3)
    assert len(storage_calls) == (0 if blocked else 1)
