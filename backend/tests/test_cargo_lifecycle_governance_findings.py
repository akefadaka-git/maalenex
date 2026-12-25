"""Regression coverage for cargo evidence lifecycle/governance review findings."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.domains.cargo.evidence_lifecycle import CargoDeliveryEvidence
from app.routers import cargo_evidence_lifecycle as routes


class FakeDB:
    def __init__(self, scalars=(), audit_events=()):
        self.values = list(scalars)
        self.audit_events = list(audit_events)
        self.added = []
        self.commits = 0
        self.flushes = 0

    def scalar(self, statement):
        return self.values.pop(0) if self.values else None

    def scalars(self, statement):
        return SimpleNamespace(all=lambda: self.audit_events)

    def add(self, value):
        self.added.append(value)

    def flush(self):
        self.flushes += 1

    def commit(self):
        self.commits += 1


def actor(user_id):
    return SimpleNamespace(user=SimpleNamespace(id=user_id))


def test_classification_status_column_fits_pending_dpo_values():
    column = CargoDeliveryEvidence.__table__.c.classification_status
    assert column.type.length >= len("accounting_document_pending_dpo")
    assert column.type.length >= len("extended_review_pending_dpo")


def test_releasing_one_hold_keeps_evidence_held_while_another_is_active():
    evidence = SimpleNamespace(
        id=uuid4(), lifecycle_state="held", delivery_proof_id=uuid4(),
        verified_at=datetime.now(UTC),
    )
    another_active_hold = SimpleNamespace(id=uuid4(), released_at=None)
    db = FakeDB([another_active_hold])

    routes._restore_evidence_lifecycle_after_hold_release(db, evidence)

    assert evidence.lifecycle_state == "held"
    assert db.flushes == 0


@pytest.mark.parametrize(
    ("delivery_proof_id", "verified_at", "expected"),
    [
        (uuid4(), datetime.now(UTC), "attached"),
        (None, datetime.now(UTC), "verified"),
        (None, None, "pending"),
    ],
)
def test_releasing_last_hold_restores_underlying_evidence_state(
    delivery_proof_id, verified_at, expected,
):
    evidence = SimpleNamespace(
        id=uuid4(), lifecycle_state="held",
        delivery_proof_id=delivery_proof_id, verified_at=verified_at,
    )
    db = FakeDB([None])

    routes._restore_evidence_lifecycle_after_hold_release(db, evidence)

    assert evidence.lifecycle_state == expected


def test_creating_dpo_suspension_sets_evidence_state_to_held(monkeypatch):
    evidence = SimpleNamespace(
        id=uuid4(), lifecycle_state="attached", storage_deleted_at=None,
        carrier_organization_id=uuid4(), dispatch_id=uuid4(),
    )
    db = FakeDB([evidence])
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: None)

    result = routes.create_evidence_dpo_suspension(
        evidence.id,
        routes.EvidenceDpoSuspensionCreate(
            suspension_reference="DPO-CASE-001",
            legal_basis="Independent DPO investigation requires preservation.",
            review_due_at=datetime.now(UTC) + timedelta(days=7),
        ),
        SimpleNamespace(),
        actor(uuid4()),
        db,
    )

    assert result["status"] == "active"
    assert evidence.lifecycle_state == "held"
    assert db.commits == 1


@pytest.mark.parametrize("releaser_role", ["issuer", "reviewer"])
def test_ordinary_hold_release_requires_three_distinct_people(monkeypatch, releaser_role):
    issuer, reviewer = uuid4(), uuid4()
    hold = SimpleNamespace(
        id=uuid4(), evidence_id=uuid4(), released_at=None,
        case_reference="LEGAL-CASE-001",
        issued_by=issuer, dpo_reviewed_by=reviewer,
        dpo_reviewed_at=datetime.now(UTC),
    )
    evidence = SimpleNamespace(
        id=hold.evidence_id, lifecycle_state="held",
        carrier_organization_id=uuid4(), dispatch_id=uuid4(),
    )
    db = FakeDB([hold, evidence, hold])
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)

    releaser = issuer if releaser_role == "issuer" else reviewer
    with pytest.raises(HTTPException) as error:
        routes.release_evidence_hold(
            hold.id,
            routes.EvidenceHoldRelease(note="Release after independent review."),
            SimpleNamespace(),
            actor(releaser),
            db,
        )

    assert error.value.status_code == 409
    assert hold.released_at is None
    assert db.commits == 0


@pytest.mark.parametrize(
    ("review_outcome", "expected_status"),
    [("reviewed", 409), ("release_recommended", 200)],
)
def test_ordinary_hold_release_requires_explicit_dpo_release_recommendation(
    monkeypatch, review_outcome, expected_status,
):
    issuer, reviewer, releaser = uuid4(), uuid4(), uuid4()
    hold = SimpleNamespace(
        id=uuid4(), evidence_id=uuid4(), released_at=None,
        case_reference="LEGAL-CASE-REVIEW-001",
        issued_by=issuer, dpo_reviewed_by=reviewer,
        dpo_reviewed_at=datetime.now(UTC),
    )
    evidence = SimpleNamespace(
        id=hold.evidence_id, lifecycle_state="held",
        delivery_proof_id=uuid4(), verified_at=datetime.now(UTC),
        carrier_organization_id=uuid4(), dispatch_id=uuid4(),
    )
    review_event = SimpleNamespace(metadata_redacted={
        "hold_id": str(hold.id),
        "review_outcome": review_outcome,
    })
    db = FakeDB([hold, evidence, hold, None], audit_events=[review_event])
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: None)

    if expected_status == 409:
        with pytest.raises(HTTPException) as error:
            routes.release_evidence_hold(
                hold.id,
                routes.EvidenceHoldRelease(note="Release after independent review."),
                SimpleNamespace(),
                actor(releaser),
                db,
            )
        assert error.value.status_code == 409
        assert hold.released_at is None
        assert db.commits == 0
    else:
        result = routes.release_evidence_hold(
            hold.id,
            routes.EvidenceHoldRelease(note="Release after independent review."),
            SimpleNamespace(),
            actor(releaser),
            db,
        )
        assert result["status"] == "released"
        assert hold.released_by == releaser
        assert hold.released_at is not None
        assert db.commits == 1
