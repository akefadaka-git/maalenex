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
    evidence = SimpleNamespace(id=evidence_id, dispatch_id=uuid4(), carrier_organization_id=uuid4())
    review_event = SimpleNamespace(metadata_redacted={
        "hold_id": str(suspension.id), "review_outcome": "release_recommended",
    })
    db = SimpleNamespace(
        scalar=lambda statement: suspension,
        scalars=lambda statement: SimpleNamespace(all=lambda: [review_event]),
        get=lambda model, key: evidence,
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
    db = SimpleNamespace(scalar=lambda statement: suspension)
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
    values = iter([item, evidence])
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
        routes, "delete_cargo_delivery_object",
        lambda **kwargs: pytest.fail("storage deletion must not run while governance is blocked"),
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
    suspension = SimpleNamespace(
        id=uuid4(), evidence_id=uuid4(), case_reference="DPO-SUSPENSION:case-3",
        released_at=None, issued_by=issuer, dpo_reviewed_by=reviewer,
        dpo_reviewed_at=datetime.now(UTC),
    )
    review_event = SimpleNamespace(metadata_redacted={
        "hold_id": str(suspension.id), "review_outcome": "reviewed",
    })
    db = SimpleNamespace(
        scalar=lambda statement: suspension,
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
