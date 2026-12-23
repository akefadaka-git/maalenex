from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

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
