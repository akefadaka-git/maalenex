"""Acceptance tests for durable C3 deletion intents and storage reconciliation."""
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError, ReadTimeoutError

from app.domains.cargo.evidence_lifecycle import (
    CargoDeliveryEvidenceDeletionIntent,
    CargoDeliveryEvidenceHold,
)
from app.domains.fleet import object_storage
from app.routers import cargo_evidence_lifecycle as routes


class FakeDB:
    def __init__(self, values):
        self.values = list(values)
        self.statements = []

    def scalar(self, statement):
        self.statements.append(str(statement))
        return self.values.pop(0)


class FakeS3:
    def __init__(self, *, versioning=None, delete=None, head=None):
        self.versioning = versioning or {}
        self.delete_result = delete
        self.head_result = head
        self.delete_calls = 0

    def get_bucket_versioning(self, **_kwargs):
        return self.versioning

    def delete_object(self, **_kwargs):
        self.delete_calls += 1
        if isinstance(self.delete_result, Exception):
            raise self.delete_result
        return self.delete_result or {"ResponseMetadata": {"RequestId": "req-1"}}

    def head_object(self, **_kwargs):
        if isinstance(self.head_result, Exception):
            raise self.head_result
        return self.head_result or {"ContentLength": 12}


def _target(monkeypatch, fake):
    monkeypatch.setattr(object_storage, "_client", lambda: fake)
    monkeypatch.setattr(object_storage.settings, "object_storage_enabled", True, raising=False)
    monkeypatch.setattr(object_storage.settings, "object_storage_provider", "s3_compatible", raising=False)
    monkeypatch.setattr(object_storage.settings, "object_storage_bucket", "cargo-test-bucket", raising=False)
    monkeypatch.setattr(object_storage.settings, "object_storage_endpoint", "https://storage.invalid", raising=False)
    monkeypatch.setattr(object_storage.settings, "object_storage_region", "test-region", raising=False)
    return object_storage.prepare_cargo_delivery_delete_target(
        object_key="cargo-delivery/org/dispatch/evidence",
        carrier_organization_id="org",
        dispatch_id="dispatch",
    )


def test_intent_model_has_unique_request_and_operation_identity():
    table = CargoDeliveryEvidenceDeletionIntent.__table__
    unique_columns = {
        tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if constraint.__class__.__name__ == "UniqueConstraint"
    }
    assert ("deletion_request_id",) in unique_columns
    assert ("operation_key",) in unique_columns
    assert "ix_cargo_deletion_intent_recovery" in {index.name for index in table.indexes}


def test_evidence_first_child_locking_locks_parent_before_child():
    evidence_id, child_id = uuid4(), uuid4()
    candidate = SimpleNamespace(id=child_id, evidence_id=evidence_id)
    evidence = SimpleNamespace(id=evidence_id)
    locked_child = SimpleNamespace(id=child_id, evidence_id=evidence_id)
    db = FakeDB([candidate, evidence, locked_child])

    locked_evidence, result = routes._lock_evidence_then_child(
        db, CargoDeliveryEvidenceHold, child_id,
    )

    assert locked_evidence is evidence
    assert result is locked_child
    assert "FOR UPDATE" not in db.statements[0]
    assert "FOR UPDATE" in db.statements[1]
    assert "FOR UPDATE" in db.statements[2]


def test_versioned_bucket_is_refused_before_delete(monkeypatch):
    fake = FakeS3(versioning={"Status": "Enabled"})
    monkeypatch.setattr(object_storage, "_client", lambda: fake)
    monkeypatch.setattr(object_storage.settings, "object_storage_bucket", "cargo-test-bucket", raising=False)
    with pytest.raises(object_storage.StorageNotConfigured):
        object_storage.prepare_cargo_delivery_delete_target(
            object_key="cargo-delivery/org/dispatch/evidence",
            carrier_organization_id="org",
            dispatch_id="dispatch",
        )
    assert fake.delete_calls == 0


def test_delete_transport_failure_is_unknown_and_never_retried(monkeypatch):
    fake = FakeS3(delete=ReadTimeoutError(
        endpoint_url="https://storage.invalid",
        error="Read timed out",
    ))
    target = _target(monkeypatch, fake)
    result = object_storage.execute_cargo_delivery_delete(
        target=target, operation_key="cargo-evidence-delete:v1:request-1",
    )
    assert result.outcome == "unknown"
    assert fake.delete_calls == 1


def test_reconciliation_distinguishes_present_from_absent_unversioned_object(monkeypatch):
    present = FakeS3(head={"ContentLength": 12})
    target = _target(monkeypatch, present)
    result = object_storage.reconcile_cargo_delivery_delete(
        target=target, operation_key="cargo-evidence-delete:v1:request-2",
    )
    assert result.outcome == "not_deleted"

    absent = FakeS3(head=ClientError(
        {
            "Error": {"Code": "NoSuchKey", "Message": "The object does not exist."},
            "ResponseMetadata": {"HTTPStatusCode": 404},
        },
        "HeadObject",
    ))
    target = _target(monkeypatch, absent)
    result = object_storage.reconcile_cargo_delivery_delete(
        target=target, operation_key="cargo-evidence-delete:v1:request-2",
    )
    assert result.outcome == "deleted"


def test_recovery_target_must_match_every_persisted_identity_field(monkeypatch):
    fake = FakeS3()
    target = _target(monkeypatch, fake)
    object_key = target.object_key
    intent = SimpleNamespace(
        operation_key="cargo-evidence-delete:v1:recovery",
        provider=target.provider,
        endpoint_fingerprint=target.endpoint_fingerprint,
        bucket=target.bucket,
        region=target.region,
        object_key_digest=object_storage.sha256(object_key.encode("utf-8")).hexdigest(),
    )
    assert object_storage.cargo_delete_target_matches_intent(
        target=target, intent=intent, object_key=object_key,
        operation_key="cargo-evidence-delete:v1:recovery",
    )
    for field, changed in (
        ("operation_key", "cargo-evidence-delete:v1:other"),
        ("provider", "different-provider"),
        ("endpoint_fingerprint", "0" * 64),
        ("bucket", "different-bucket"),
        ("region", "different-region"),
        ("object_key_digest", "f" * 64),
    ):
        drifted = SimpleNamespace(**vars(intent))
        setattr(drifted, field, changed)
        assert not object_storage.cargo_delete_target_matches_intent(
            target=target, intent=drifted, object_key=object_key,
            operation_key="cargo-evidence-delete:v1:recovery",
        )
    drifted_target = replace(
        target, object_key="cargo-delivery/org/dispatch/other-object",
    )
    assert not object_storage.cargo_delete_target_matches_intent(
        target=drifted_target,
        intent=intent,
        object_key=object_key,
        operation_key="cargo-evidence-delete:v1:recovery",
    )


def test_runtime_storage_configuration_drift_blocks_delete_and_reconciliation(monkeypatch):
    fake = FakeS3()
    target = _target(monkeypatch, fake)
    monkeypatch.setattr(
        object_storage.settings, "object_storage_endpoint",
        "https://changed-storage.invalid", raising=False,
    )
    with pytest.raises(object_storage.StorageNotConfigured):
        object_storage.execute_cargo_delivery_delete(
            target=target, operation_key="cargo-evidence-delete:v1:drift",
        )
    with pytest.raises(object_storage.StorageNotConfigured):
        object_storage.reconcile_cargo_delivery_delete(
            target=target, operation_key="cargo-evidence-delete:v1:drift",
        )
    assert fake.delete_calls == 0


def test_ambiguous_delete_and_unknown_reconciliation_never_issue_second_delete(monkeypatch):
    ambiguous = ClientError(
        {
            "Error": {"Code": "InternalError", "Message": "Provider outcome unavailable."},
            "ResponseMetadata": {"HTTPStatusCode": 500},
        },
        "HeadObject",
    )
    fake = FakeS3(
        delete=ReadTimeoutError(endpoint_url="https://storage.invalid", error="Read timed out"),
        head=ambiguous,
    )
    target = _target(monkeypatch, fake)
    result = object_storage.execute_cargo_delivery_delete(
        target=target, operation_key="cargo-evidence-delete:v1:ambiguous",
    )
    assert result.outcome == "unknown"
    reconciled = object_storage.reconcile_cargo_delivery_delete(
        target=target, operation_key="cargo-evidence-delete:v1:ambiguous",
    )
    assert reconciled.outcome == "unknown"
    assert fake.delete_calls == 1


def test_finalization_commit_failure_rolls_back_and_preserves_recovery_path():
    from sqlalchemy.exc import SQLAlchemyError

    class CommitFailDB:
        def __init__(self):
            self.commit_calls = 0
            self.rollback_calls = 0

        def commit(self):
            self.commit_calls += 1
            raise SQLAlchemyError("synthetic database commit failure")

        def rollback(self):
            self.rollback_calls += 1

    db = CommitFailDB()
    with pytest.raises(SQLAlchemyError, match="synthetic database commit failure"):
        routes._commit_cargo_deletion_completion(db)
    assert db.commit_calls == 1
    assert db.rollback_calls == 1



def test_bucket_versioning_drift_blocks_delete_and_reconciliation(monkeypatch):
    fake = FakeS3()
    target = _target(monkeypatch, fake)
    fake.versioning = {"Status": "Enabled"}
    with pytest.raises(object_storage.StorageNotConfigured, match="Bucket versioning changed"):
        object_storage.execute_cargo_delivery_delete(
            target=target, operation_key="cargo-evidence-delete:v1:versioning-drift",
        )
    with pytest.raises(object_storage.StorageNotConfigured, match="Bucket versioning changed"):
        object_storage.reconcile_cargo_delivery_delete(
            target=target, operation_key="cargo-evidence-delete:v1:versioning-drift",
        )
    assert fake.delete_calls == 0
