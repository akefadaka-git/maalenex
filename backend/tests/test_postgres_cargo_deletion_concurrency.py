"""Real PostgreSQL concurrency acceptance for C3 deletion execution and recovery."""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier, Event, Lock
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, event, func, select
from sqlalchemy.orm import Session as SQLAlchemySession

from app.db.session import SessionLocal
from app.domains.audit.models import AuditEvent
from app.domains.cargo.dispatch import CargoDispatch
from app.domains.cargo.evidence_lifecycle import (
    CargoDeliveryEvidence,
    CargoDeliveryEvidenceClassification,
    CargoDeliveryEvidenceCopyInventory,
    CargoDeliveryEvidenceDeletionIntent,
    CargoDeliveryEvidenceDeletionRequest,
    CargoDeliveryEvidenceDestructionCertificate,
    CargoDeliveryEvidenceHold,
    CargoDeliveryEvidenceRightsRequest,
    CargoDeliveryEvidenceTombstone,
)
from app.domains.cargo.models import CargoConsignment
from app.domains.identity.models import User
from app.domains.organizations.models import Organization
from app.routers import cargo_evidence_lifecycle as routes


def test_postgres_recovery_observability_reports_existing_states_and_diagnostics():
    from app.domains.cargo.recovery_observability import (
        RECOVERY_STATES,
        build_recovery_observability_snapshot,
    )

    seeded = _seed_intents(count=len(RECOVERY_STATES))
    observed_at = datetime.now(UTC)
    by_state = dict(zip(RECOVERY_STATES, seeded, strict=True))

    with SessionLocal() as db:
        for state, (intent_id_text, request_id_text) in by_state.items():
            intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(intent_id_text))
            deletion_request = db.get(
                CargoDeliveryEvidenceDeletionRequest, UUID(request_id_text),
            )
            assert intent is not None and deletion_request is not None
            intent.state = state
            intent.updated_at = observed_at - timedelta(hours=2)
            intent.attempt_count = 1
            intent.started_at = observed_at - timedelta(hours=3)
            if state == "executing":
                intent.lease_owner = "synthetic-expired-observer"
                intent.lease_expires_at = observed_at - timedelta(minutes=5)
                intent.started_at = None
            elif state == "outcome_unknown":
                intent.updated_at = observed_at - timedelta(minutes=20)
            elif state == "manual_review":
                intent.lease_owner = "synthetic-retained-observer"
                intent.lease_expires_at = observed_at + timedelta(minutes=5)
                deletion_request.created_at = observed_at - timedelta(hours=25)
            elif state == "completed":
                # Deliberately inconsistent request/evidence facts exercise diagnostics.
                intent.storage_outcome = "deleted"
                intent.completed_at = observed_at
                deletion_request.status = "requested"
            elif state == "cancelled":
                # A completed request without tombstone/certificate is intentionally seeded.
                deletion_request.status = "completed"
                evidence = db.get(CargoDeliveryEvidence, deletion_request.evidence_id)
                assert evidence is not None
                evidence.lifecycle_state = "deleted"
                evidence.storage_deleted_at = observed_at
                intent.storage_outcome = "deleted"
        db.commit()

    engine = SessionLocal.kw["bind"]
    statements = []

    def capture_sql(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement.lstrip().split(None, 1)[0].upper())

    event.listen(engine, "before_cursor_execute", capture_sql)
    try:
        with SessionLocal() as db:
            snapshot = build_recovery_observability_snapshot(
                db, observed_at=observed_at, finding_limit=100,
            )
    finally:
        event.remove(engine, "before_cursor_execute", capture_sql)

    assert snapshot["summary"]["intent_counts_by_state"] == {
        state: 1 for state in RECOVERY_STATES
    }
    assert snapshot["summary"]["attempt_count_sum"] == len(RECOVERY_STATES)
    assert snapshot["summary"]["active_lease_count"] == 1
    assert snapshot["summary"]["expired_lease_count"] == 1
    assert snapshot["summary"]["unexpected_retained_lease_count"] == 1
    assert snapshot["summary"]["manual_review_count"] == 1
    assert snapshot["aging"]["outcome_unknown_count"] == 1
    assert snapshot["reconciliation"]["separate_event_ledger_available"] is False
    assert snapshot["attempts"]["history_available"] is False
    assert snapshot["manual_review_error_categories"]["unknown"] == 1
    assert {
        "C3-OBS-001", "C3-OBS-002", "C3-OBS-003", "C3-OBS-004",
        "C3-OBS-005", "C3-OBS-006", "C3-OBS-007", "C3-OBS-008",
        "C3-OBS-009",
    }.issubset(snapshot["finding_counts_by_code"])
    assert all(statement == "SELECT" for statement in statements), statements


def test_postgres_recovery_observability_bounds_findings_without_losing_counts():
    from app.domains.cargo.recovery_observability import (
        build_recovery_observability_snapshot,
    )

    seeded = _seed_intents(count=3, initial_state="executing")
    observed_at = datetime.now(UTC)
    with SessionLocal() as db:
        for intent_id_text, _request_id_text in seeded:
            intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(intent_id_text))
            assert intent is not None
            intent.lease_owner = "synthetic-expired-observer"
            intent.lease_expires_at = observed_at - timedelta(minutes=5)
        db.commit()

    with SessionLocal() as db:
        snapshot = build_recovery_observability_snapshot(
            db, observed_at=observed_at, finding_limit=1,
        )

    assert snapshot["finding_counts_by_code"]["C3-OBS-001"] == 3
    assert len(snapshot["integrity_findings"]) == 1
    assert snapshot["findings_truncated"] is True


pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_POSTGRES_INTEGRATION") != "1",
    reason="Requires the isolated PostgreSQL CI service.",
)


_SEEDED_BATCHES: list[dict[str, object]] = []


def _seed_intents(*, count: int, initial_state: str = "prepared") -> list[tuple[str, str]]:
    now = datetime.now(UTC)
    with SessionLocal() as db:
        organization = Organization(
            display_name="Synthetic C3 concurrency operator",
            status="approved",
        )
        requester = User(
            login_identifier=f"c3-requester-{uuid4().hex}@example.test",
            display_name="Synthetic C3 requester",
            status="active",
        )
        verifier = User(
            login_identifier=f"c3-verifier-{uuid4().hex}@example.test",
            display_name="Synthetic C3 verifier",
            status="active",
        )
        approver = User(
            login_identifier=f"c3-approver-{uuid4().hex}@example.test",
            display_name="Synthetic C3 approver",
            status="active",
        )
        db.add_all([organization, requester, verifier, approver])
        db.flush()

        consignment = CargoConsignment(
            organization_id=organization.id,
            consignment_reference=f"C3-{uuid4().hex[:16]}",
            idempotency_key=f"c3-consignment-{uuid4().hex}",
            sender_name="Synthetic sender",
            recipient_name="Synthetic recipient",
            destination="Synthetic destination",
            description="Synthetic concurrency fixture",
            status="delivered",
            created_by=requester.id,
        )
        db.add(consignment)
        db.flush()

        dispatch = CargoDispatch(
            consignment_id=consignment.id,
            dispatch_reference=f"C3-DISPATCH-{uuid4().hex[:12]}",
            idempotency_key=f"c3-dispatch-{uuid4().hex}",
            carrier_organization_id=organization.id,
            offered_by=requester.id,
            status="delivered",
        )
        db.add(dispatch)
        db.flush()

        intent_ids = []
        evidence_ids = []
        for _ in range(count):
            evidence = CargoDeliveryEvidence(
                carrier_organization_id=organization.id,
                dispatch_id=dispatch.id,
                object_key=f"cargo-delivery/{organization.id}/{dispatch.id}/{uuid4().hex}",
                lifecycle_state="attached",
                classification_status="ordinary",
                retention_policy_version="synthetic-c3-policy",
                retention_dpo_reviewed_by=verifier.id,
                retention_dpo_reviewed_at=now,
                retention_expires_at=now - timedelta(days=1),
            )
            db.add(evidence)
            db.flush()
            db.add(CargoDeliveryEvidenceCopyInventory(
                evidence_id=evidence.id,
                copy_class="primary",
                provider_reference="synthetic-primary",
                region="synthetic-region",
                object_key_reference=evidence.object_key,
                lifecycle_status="present",
                last_verified_at=now,
            ))
            evidence_ids.append(str(evidence.id))
            deletion_request = CargoDeliveryEvidenceDeletionRequest(
                evidence_id=evidence.id,
                requested_by=requester.id,
                reason="Synthetic C3 concurrency acceptance fixture",
                status="requested",
                verified_by=verifier.id,
                verified_at=now,
                dry_run_reference="synthetic-c3-dry-run",
                copy_reconciliation_status="verified",
            )
            db.add(deletion_request)
            db.flush()
            intent = CargoDeliveryEvidenceDeletionIntent(
                deletion_request_id=deletion_request.id,
                operation_key=f"cargo-evidence-delete:v1:{deletion_request.id}",
                state=initial_state,
                provider="s3_compatible_unversioned",
                endpoint_fingerprint="a" * 64,
                bucket="synthetic-c3-bucket",
                region="synthetic-region",
                object_key_digest="b" * 64,
                decision_version="cargo-deletion-v1",
                decision_fingerprint="c" * 64,
                attempt_count=0,
                lease_owner=None,
                lease_expires_at=None,
                storage_outcome="unknown",
                prepared_at=now,
            )
            if initial_state == "executing":
                intent.lease_owner = "synthetic-expired-worker"
                intent.lease_expires_at = now - timedelta(minutes=1)
                intent.attempt_count = 1
            db.add(intent)
            db.flush()
            intent_ids.append((str(intent.id), str(deletion_request.id)))
        db.commit()
        _SEEDED_BATCHES.append({
            "organization_id": str(organization.id),
            "user_ids": [str(requester.id), str(verifier.id), str(approver.id)],
            "approver_id": str(approver.id),
            "consignment_id": str(consignment.id),
            "dispatch_id": str(dispatch.id),
            "evidence_ids": evidence_ids,
            "request_ids": [request_id for _intent_id, request_id in intent_ids],
            "intent_ids": [intent_id for intent_id, _request_id in intent_ids],
        })
        return intent_ids


@pytest.fixture(autouse=True)
def cleanup_c3_synthetic_rows():
    batch_offset = len(_SEEDED_BATCHES)
    yield
    batches = _SEEDED_BATCHES[batch_offset:]
    del _SEEDED_BATCHES[batch_offset:]
    if not batches:
        return
    with SessionLocal() as db:
        for batch in batches:
            request_ids = [UUID(value) for value in batch["request_ids"]]
            tombstone_ids = select(CargoDeliveryEvidenceTombstone.id).where(
                CargoDeliveryEvidenceTombstone.deletion_request_id.in_(request_ids)
            )
            db.execute(delete(CargoDeliveryEvidenceDestructionCertificate).where(
                CargoDeliveryEvidenceDestructionCertificate.tombstone_id.in_(tombstone_ids)
            ))
            db.execute(delete(CargoDeliveryEvidenceTombstone).where(
                CargoDeliveryEvidenceTombstone.deletion_request_id.in_(request_ids)
            ))
            db.execute(delete(CargoDeliveryEvidenceDeletionIntent).where(
                CargoDeliveryEvidenceDeletionIntent.id.in_(
                    [UUID(value) for value in batch["intent_ids"]]
                )
            ))
            db.execute(delete(CargoDeliveryEvidenceDeletionRequest).where(
                CargoDeliveryEvidenceDeletionRequest.id.in_(
                    [UUID(value) for value in batch["request_ids"]]
                )
            ))
            evidence_ids = [UUID(value) for value in batch["evidence_ids"]]
            db.execute(delete(CargoDeliveryEvidenceClassification).where(
                CargoDeliveryEvidenceClassification.evidence_id.in_(evidence_ids)
            ))
            db.execute(delete(CargoDeliveryEvidenceHold).where(
                CargoDeliveryEvidenceHold.evidence_id.in_(evidence_ids)
            ))
            db.execute(delete(CargoDeliveryEvidenceRightsRequest).where(
                CargoDeliveryEvidenceRightsRequest.evidence_id.in_(evidence_ids)
            ))
            db.execute(delete(CargoDeliveryEvidenceCopyInventory).where(
                CargoDeliveryEvidenceCopyInventory.evidence_id.in_(evidence_ids)
            ))
            db.execute(delete(CargoDeliveryEvidence).where(
                CargoDeliveryEvidence.id.in_(
                    [UUID(value) for value in batch["evidence_ids"]]
                )
            ))
            db.execute(delete(CargoDispatch).where(
                CargoDispatch.id == UUID(batch["dispatch_id"])
            ))
            db.execute(delete(CargoConsignment).where(
                CargoConsignment.id == UUID(batch["consignment_id"])
            ))
            db.execute(delete(User).where(User.id.in_(
                [UUID(value) for value in batch["user_ids"]]
            )))
            db.execute(delete(Organization).where(
                Organization.id == UUID(batch["organization_id"])
            ))
        db.commit()


def test_postgres_only_one_of_two_independent_execution_claims_wins_ten_times():
    intent_ids = _seed_intents(count=10)

    for intent_id, _request_id in intent_ids:
        barrier = Barrier(2)

        def claim(owner: str, *, _barrier=barrier, _intent_id=intent_id) -> bool:
            with SessionLocal() as db:
                _barrier.wait(timeout=15)
                result = routes._claim_cargo_deletion_execution(
                    db,
                    intent_id=UUID(_intent_id),
                    lease_owner=owner,
                    now=datetime.now(UTC),
                )
                db.commit()
                return result

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(claim, ("worker-a", "worker-b")))

        assert results.count(True) == 1, results
        assert results.count(False) == 1, results

        with SessionLocal() as db:
            intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(intent_id))
            assert intent is not None
            assert intent.state == "executing"
            assert intent.attempt_count == 1
            assert intent.lease_owner in {"worker-a", "worker-b"}
            assert intent.lease_expires_at is not None


def test_postgres_concurrent_expired_lease_recovery_serializes_on_evidence_parent():
    intent_id, request_id = _seed_intents(count=1, initial_state="executing")[0]
    barrier = Barrier(2)

    def recover() -> str:
        with SessionLocal() as db:
            barrier.wait(timeout=15)
            evidence, deletion_request = routes._lock_evidence_then_child(
                db,
                CargoDeliveryEvidenceDeletionRequest,
                UUID(request_id),
            )
            assert evidence is not None
            assert deletion_request is not None
            intent = db.scalar(select(CargoDeliveryEvidenceDeletionIntent).where(
                CargoDeliveryEvidenceDeletionIntent.deletion_request_id == deletion_request.id,
            ).with_for_update())
            assert intent is not None
            observed = intent.state
            if observed == "executing":
                intent.state = "manual_review"
                intent.storage_outcome = "unknown"
                intent.last_error_code = "synthetic_recovery_claim"
                intent.lease_owner = None
                intent.lease_expires_at = None
            db.commit()
            return observed

    with ThreadPoolExecutor(max_workers=2) as pool:
        observed_states = list(pool.map(lambda _index: recover(), (1, 2)))

    assert observed_states.count("executing") == 1, observed_states
    assert observed_states.count("manual_review") == 1, observed_states

    with SessionLocal() as db:
        intent = db.get(CargoDeliveryEvidenceDeletionIntent, intent_id)
        assert intent is not None
        assert intent.state == "manual_review"
        assert intent.lease_owner is None
        assert intent.lease_expires_at is None


def test_ambiguous_present_object_is_manual_review_not_a_retryable_delete():
    from types import SimpleNamespace

    intent = SimpleNamespace(
        state="executing",
        storage_outcome="unknown",
        lease_owner="worker",
        lease_expires_at=datetime.now(UTC) + timedelta(minutes=1),
        last_error_code=None,
        reconciled_at=None,
    )
    outcome = SimpleNamespace(outcome="not_deleted", request_id=None, error_code=None)

    resolved = routes._resolve_ambiguous_cargo_deletion(
        intent,
        outcome,
        now=datetime.now(UTC),
    )

    assert resolved is False
    assert intent.state == "manual_review"
    assert intent.storage_outcome == "not_deleted"
    assert intent.lease_owner is None
    assert intent.lease_expires_at is None
    assert intent.last_error_code == "storage_object_present_after_ambiguous_delete"



def test_postgres_crash_boundaries_preserve_recoverable_intent_states():
    from types import SimpleNamespace

    prepared_id, _ = _seed_intents(count=1)[0]
    before_provider_id, _ = _seed_intents(count=1)[0]
    provider_success_id, _ = _seed_intents(count=1)[0]
    ambiguous_id, _ = _seed_intents(count=1)[0]

    # T1 is durable before any execution claim. A crash here leaves a prepared intent.
    with SessionLocal() as db:
        prepared = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(prepared_id))
        assert prepared is not None
        assert prepared.state == "prepared"
        assert prepared.attempt_count == 0
        assert prepared.lease_owner is None

    # T2 is committed before the provider call. A crash before sending the
    # request leaves an executing lease; a present object must fail closed.
    with SessionLocal() as db:
        assert routes._claim_cargo_deletion_execution(
            db,
            intent_id=UUID(before_provider_id),
            lease_owner="crashed-before-provider",
            now=datetime.now(UTC),
        )
        db.commit()
    with SessionLocal() as db:
        intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(before_provider_id))
        assert intent is not None
        assert intent.state == "executing"
        assert intent.attempt_count == 1
        assert routes._resolve_ambiguous_cargo_deletion(
            intent,
            SimpleNamespace(outcome="not_deleted", request_id=None, error_code=None),
            now=datetime.now(UTC),
        ) is False
        db.commit()
    with SessionLocal() as db:
        intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(before_provider_id))
        assert intent is not None
        assert intent.state == "manual_review"

    # Provider deletion may succeed while the process dies before persisting
    # its response. Reconciliation can confirm absence and resume finalization.
    with SessionLocal() as db:
        assert routes._claim_cargo_deletion_execution(
            db,
            intent_id=UUID(provider_success_id),
            lease_owner="crashed-after-provider-success",
            now=datetime.now(UTC),
        )
        db.commit()
    with SessionLocal() as db:
        intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(provider_success_id))
        assert intent is not None
        assert intent.state == "executing"
        assert routes._resolve_ambiguous_cargo_deletion(
            intent,
            SimpleNamespace(outcome="deleted", request_id="synthetic-confirmed-delete", error_code=None),
            now=datetime.now(UTC),
        ) is True
        db.commit()

    # Simulate a failed finalization transaction: rollback must preserve the
    # confirmed-deleted checkpoint so a later transaction can finish safely.
    with SessionLocal() as db:
        intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(provider_success_id))
        assert intent is not None
        assert intent.state == "confirmed_deleted"
        intent.state = "completed"
        intent.completed_at = datetime.now(UTC)
        db.flush()
        db.rollback()
    with SessionLocal() as db:
        intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(provider_success_id))
        assert intent is not None
        assert intent.state == "confirmed_deleted"
        intent.state = "completed"
        intent.completed_at = datetime.now(UTC)
        db.commit()
    with SessionLocal() as db:
        intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(provider_success_id))
        assert intent is not None
        assert intent.state == "completed"

    # Unknown provider/reconciliation outcome is never converted into a retry.
    with SessionLocal() as db:
        assert routes._claim_cargo_deletion_execution(
            db,
            intent_id=UUID(ambiguous_id),
            lease_owner="crashed-with-ambiguous-outcome",
            now=datetime.now(UTC),
        )
        db.commit()
    with SessionLocal() as db:
        intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(ambiguous_id))
        assert intent is not None
        assert routes._resolve_ambiguous_cargo_deletion(
            intent,
            SimpleNamespace(outcome="unknown", request_id=None, error_code="provider_timeout"),
            now=datetime.now(UTC),
        ) is False
        db.commit()
    with SessionLocal() as db:
        intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(ambiguous_id))
        assert intent is not None
        assert intent.state == "manual_review"
        assert intent.storage_outcome == "unknown"
        assert intent.last_error_code == "provider_timeout"


@pytest.mark.parametrize(
    ("reconciliation_outcome", "expected_storage_outcome"),
    [("not_deleted", "not_deleted"), ("unknown", "unknown"), ("future_provider_state", "unknown")],
)
def test_postgres_endpoint_expired_lease_recovery_fails_closed(
    monkeypatch, reconciliation_outcome, expected_storage_outcome,
):
    """Exercise the real approval/recovery endpoint over PostgreSQL, not helper-only state changes."""
    from types import SimpleNamespace

    intent_id, request_id = _seed_intents(count=1, initial_state="executing")[0]
    approver_id = UUID(_SEEDED_BATCHES[-1]["approver_id"])
    target = SimpleNamespace(
        provider="s3_compatible_unversioned",
        endpoint_fingerprint="a" * 64,
        bucket="synthetic-c3-bucket",
        region="synthetic-region",
    )
    policy = SimpleNamespace(version="synthetic-c3-policy", legal_validation_reference="synthetic-legal")
    decision = SimpleNamespace(allowed=True, policy_version="cargo-deletion-v1")
    audit_events = []
    calls = {"reconcile": 0, "delete": 0}

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: object())
    monkeypatch.setattr(routes, "evaluate_deletion", lambda *args, **kwargs: decision)
    monkeypatch.setattr(routes, "prepare_cargo_delivery_delete_target", lambda **kwargs: target)
    monkeypatch.setattr(routes, "cargo_delete_target_matches_intent", lambda **kwargs: True)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: audit_events.append(kwargs))

    def reconcile(**kwargs):
        calls["reconcile"] += 1
        return SimpleNamespace(
            outcome=reconciliation_outcome,
            request_id=None,
            error_code="synthetic_reconciliation_error",
        )

    def execute(**kwargs):
        calls["delete"] += 1
        pytest.fail("Expired-lease recovery must reconcile and must never issue another DELETE.")

    monkeypatch.setattr(routes, "reconcile_cargo_delivery_delete", reconcile)
    monkeypatch.setattr(routes, "execute_cargo_delivery_delete", execute)

    with SessionLocal() as db:
        result = routes.approve_and_execute_evidence_deletion(
            UUID(request_id),
            routes.EvidenceDeletionApproval(confirmation="approve"),
            SimpleNamespace(),
            SimpleNamespace(user=SimpleNamespace(id=approver_id)),
            db,
        )

    assert result["status"] == "manual_review"
    assert result["storage_outcome"] == expected_storage_outcome
    assert calls == {"reconcile": 1, "delete": 0}
    assert any(event.get("action") == "deletion_recovery_required" for event in audit_events)

    with SessionLocal() as db:
        intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(intent_id))
        deletion_request = db.get(CargoDeliveryEvidenceDeletionRequest, UUID(request_id))
        evidence = db.get(CargoDeliveryEvidence, deletion_request.evidence_id)
        assert intent is not None and intent.state == "manual_review"
        assert intent.storage_outcome == expected_storage_outcome
        assert intent.lease_owner is None and intent.lease_expires_at is None
        assert deletion_request.status == "requested"
        assert evidence is not None and evidence.storage_deleted_at is None
        assert evidence.lifecycle_state == "attached"


def test_postgres_endpoint_unrecognized_provider_outcome_is_manual_review(monkeypatch):
    """An unknown adapter outcome must never be finalized as a successful deletion."""
    from types import SimpleNamespace

    intent_id, request_id = _seed_intents(count=1)[0]
    approver_id = UUID(_SEEDED_BATCHES[-1]["approver_id"])
    target = SimpleNamespace(
        provider="s3_compatible_unversioned",
        endpoint_fingerprint="a" * 64,
        bucket="synthetic-c3-bucket",
        region="synthetic-region",
    )
    policy = SimpleNamespace(version="synthetic-c3-policy", legal_validation_reference="synthetic-legal")
    decision = SimpleNamespace(allowed=True, policy_version="cargo-deletion-v1")
    audit_events = []
    calls = {"execute": 0, "reconcile": 0}

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: object())
    monkeypatch.setattr(routes, "evaluate_deletion", lambda *args, **kwargs: decision)
    monkeypatch.setattr(routes, "prepare_cargo_delivery_delete_target", lambda **kwargs: target)
    monkeypatch.setattr(routes, "cargo_delete_target_matches_intent", lambda **kwargs: True)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: audit_events.append(kwargs))

    def execute(**kwargs):
        calls["execute"] += 1
        return SimpleNamespace(
            outcome="future_provider_state",
            request_id=None,
            version_id=None,
            error_code="unrecognized_provider_outcome",
        )

    def reconcile(**kwargs):
        calls["reconcile"] += 1
        pytest.fail("An unrecognized provider result is not proof that reconciliation is safe to retry.")

    monkeypatch.setattr(routes, "execute_cargo_delivery_delete", execute)
    monkeypatch.setattr(routes, "reconcile_cargo_delivery_delete", reconcile)

    with SessionLocal() as db:
        result = routes.approve_and_execute_evidence_deletion(
            UUID(request_id),
            routes.EvidenceDeletionApproval(confirmation="approve"),
            SimpleNamespace(),
            SimpleNamespace(user=SimpleNamespace(id=approver_id)),
            db,
        )

    assert result["status"] == "manual_review"
    assert result["storage_outcome"] == "unknown"
    assert calls == {"execute": 1, "reconcile": 0}
    assert any(event.get("action") == "deletion_recovery_required" for event in audit_events)

    with SessionLocal() as db:
        intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(intent_id))
        deletion_request = db.get(CargoDeliveryEvidenceDeletionRequest, UUID(request_id))
        evidence = db.get(CargoDeliveryEvidence, deletion_request.evidence_id)
        assert intent is not None and intent.state == "manual_review"
        assert intent.storage_outcome == "unknown"
        assert intent.last_error_code == "unrecognized_provider_outcome"
        assert deletion_request.status == "requested"
        assert evidence is not None and evidence.storage_deleted_at is None
        assert evidence.lifecycle_state == "attached"


def test_postgres_concurrent_approval_endpoint_executes_one_synthetic_delete(monkeypatch):
    """Two independent sessions race through the real endpoint; one provider DELETE wins."""
    import time
    from types import SimpleNamespace

    _intent_id, request_id = _seed_intents(count=1)[0]
    approver_id = UUID(_SEEDED_BATCHES[-1]["approver_id"])
    target = SimpleNamespace(
        provider="s3_compatible_unversioned",
        endpoint_fingerprint="a" * 64,
        bucket="synthetic-c3-bucket",
        region="synthetic-region",
    )
    policy = SimpleNamespace(
        version="synthetic-c3-policy",
        legal_validation_reference="synthetic-legal",
    )
    decision = SimpleNamespace(
        allowed=True,
        policy_version="cargo-deletion-v1",
        decision_code="deletion_allowed",
        reason_codes=(),
    )
    calls = {"delete": 0}
    calls_lock = Lock()
    delete_entered = Event()
    release_delete = Event()
    second_endpoint_started = Event()
    start = Barrier(3)
    audit_events = []

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: object())
    monkeypatch.setattr(routes, "evaluate_deletion", lambda *args, **kwargs: decision)
    monkeypatch.setattr(routes, "prepare_cargo_delivery_delete_target", lambda **kwargs: target)
    monkeypatch.setattr(routes, "cargo_delete_target_matches_intent", lambda **kwargs: True)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: audit_events.append(kwargs))

    def execute(**kwargs):
        with calls_lock:
            calls["delete"] += 1
            delete_entered.set()
        assert release_delete.wait(timeout=15), "test did not release synthetic provider boundary"
        return SimpleNamespace(
            outcome="deleted",
            request_id="synthetic-c3-delete-request",
            version_id=None,
        )

    monkeypatch.setattr(routes, "execute_cargo_delivery_delete", execute)
    monkeypatch.setattr(
        routes,
        "reconcile_cargo_delivery_delete",
        lambda **kwargs: pytest.fail("Successful synthetic DELETE must not invoke reconciliation."),
    )

    def approve(label: str):
        with SessionLocal() as db:
            start.wait(timeout=15)
            if label == "endpoint-b":
                second_endpoint_started.set()
            return routes.approve_and_execute_evidence_deletion(
                UUID(request_id),
                routes.EvidenceDeletionApproval(confirmation="approve"),
                SimpleNamespace(),
                SimpleNamespace(user=SimpleNamespace(id=approver_id)),
                db,
            )

    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="c3-endpoint") as pool:
        first = pool.submit(approve, "endpoint-a")
        second = pool.submit(approve, "endpoint-b")
        start.wait(timeout=15)
        assert delete_entered.wait(timeout=15), "no endpoint reached the synthetic DELETE"
        assert second_endpoint_started.wait(timeout=15), "second endpoint did not start"
        # Keep the first provider call open while the second independent session
        # enters the endpoint and contends for the evidence/request row locks.
        time.sleep(0.2)
        release_delete.set()
        results = [first.result(timeout=20), second.result(timeout=20)]

    statuses = {result["status"] for result in results}
    assert statuses <= {"executing", "completed"}
    assert "completed" in statuses
    assert calls == {"delete": 1}
    assert any(event.get("action") == "deletion_completed" for event in audit_events)

    with SessionLocal() as db:
        deletion_request = db.get(CargoDeliveryEvidenceDeletionRequest, UUID(request_id))
        evidence = db.get(CargoDeliveryEvidence, deletion_request.evidence_id)
        intent = db.scalar(select(CargoDeliveryEvidenceDeletionIntent).where(
            CargoDeliveryEvidenceDeletionIntent.deletion_request_id == UUID(request_id)
        ))
        tombstones = db.scalar(select(func.count()).select_from(
            CargoDeliveryEvidenceTombstone
        ).where(CargoDeliveryEvidenceTombstone.deletion_request_id == UUID(request_id)))
        certificates = db.scalar(select(func.count()).select_from(
            CargoDeliveryEvidenceDestructionCertificate
        ).where(CargoDeliveryEvidenceDestructionCertificate.tombstone_id.in_(
            select(CargoDeliveryEvidenceTombstone.id).where(
                CargoDeliveryEvidenceTombstone.deletion_request_id == UUID(request_id)
            )
        )))
        primary_copy = db.scalar(select(CargoDeliveryEvidenceCopyInventory).where(
            CargoDeliveryEvidenceCopyInventory.evidence_id == evidence.id,
            CargoDeliveryEvidenceCopyInventory.copy_class == "primary",
        ))
        assert deletion_request.status == "completed"
        assert intent is not None and intent.state == "completed"
        assert evidence.storage_deleted_at is not None
        assert evidence.lifecycle_state == "deleted"
        assert primary_copy is not None and primary_copy.lifecycle_status == "deleted"
        assert tombstones == 1
        assert certificates == 1


def test_postgres_concurrent_dpo_suspension_cannot_cross_delete_boundary(monkeypatch):
    """A governance mutation racing the final storage boundary must serialize on evidence."""
    import time
    from types import SimpleNamespace

    _intent_id, request_id = _seed_intents(count=1)[0]
    batch = _SEEDED_BATCHES[-1]
    evidence_id = UUID(batch["evidence_ids"][0])
    approver_id = UUID(batch["approver_id"])
    requester_id = UUID(batch["user_ids"][0])
    now = datetime.now(UTC)
    with SessionLocal() as db:
        db.add(CargoDeliveryEvidenceClassification(
            evidence_id=evidence_id,
            classification_version=f"c3-race-{uuid4().hex[:16]}",
            personal_data_overlay=False,
            sensitive_data_overlay=False,
            status="reviewed",
            classified_by=requester_id,
            classified_at=now,
        ))
        db.commit()

    target = SimpleNamespace(
        provider="s3_compatible_unversioned",
        endpoint_fingerprint="a" * 64,
        bucket="synthetic-c3-bucket",
        region="synthetic-region",
    )
    policy = SimpleNamespace(
        version="synthetic-c3-policy",
        legal_validation_reference="synthetic-legal",
    )
    decision = SimpleNamespace(
        allowed=True,
        policy_version="cargo-deletion-v1",
        decision_code="deletion_allowed",
        reason_codes=(),
    )
    delete_entered = Event()
    release_delete = Event()
    mutation_started = Event()
    start = Barrier(3)
    calls = {"delete": 0}
    calls_lock = Lock()

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: object())
    monkeypatch.setattr(routes, "evaluate_deletion", lambda *args, **kwargs: decision)
    monkeypatch.setattr(routes, "prepare_cargo_delivery_delete_target", lambda **kwargs: target)
    monkeypatch.setattr(routes, "cargo_delete_target_matches_intent", lambda **kwargs: True)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: None)

    def execute(**kwargs):
        with calls_lock:
            calls["delete"] += 1
            delete_entered.set()
        assert release_delete.wait(timeout=15), "test did not release synthetic storage boundary"
        return SimpleNamespace(
            outcome="deleted",
            request_id="synthetic-c3-delete-request",
            version_id=None,
        )

    monkeypatch.setattr(routes, "execute_cargo_delivery_delete", execute)
    monkeypatch.setattr(
        routes,
        "reconcile_cargo_delivery_delete",
        lambda **kwargs: pytest.fail("Successful synthetic DELETE must not reconcile."),
    )

    def approve():
        with SessionLocal() as db:
            start.wait(timeout=15)
            return routes.approve_and_execute_evidence_deletion(
                UUID(request_id),
                routes.EvidenceDeletionApproval(confirmation="approve"),
                SimpleNamespace(),
                SimpleNamespace(user=SimpleNamespace(id=approver_id)),
                db,
            )

    def create_suspension():
        with SessionLocal() as db:
            start.wait(timeout=15)
            assert delete_entered.wait(timeout=15), "approval did not reach synthetic storage boundary"
            mutation_started.set()
            try:
                return routes.create_evidence_dpo_suspension(
                    evidence_id,
                    routes.EvidenceDpoSuspensionCreate(
                        suspension_reference="DPO-RACE-CASE-001",
                        legal_basis="Preservation request races the final deletion boundary.",
                        review_due_at=datetime.now(UTC) + timedelta(days=7),
                    ),
                    SimpleNamespace(),
                    SimpleNamespace(user=SimpleNamespace(id=requester_id)),
                    db,
                )
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="c3-governance-race") as pool:
        approval = pool.submit(approve)
        mutation = pool.submit(create_suspension)
        start.wait(timeout=15)
        assert delete_entered.wait(timeout=15), "approval did not reach synthetic storage boundary"
        assert mutation_started.wait(timeout=15), "governance mutation did not start"
        # The approval holds the evidence row lock across the storage boundary.
        time.sleep(0.2)
        release_delete.set()
        approval_result = approval.result(timeout=20)
        mutation_result = mutation.result(timeout=20)

    assert approval_result["status"] == "completed"
    assert mutation_result == 410
    assert calls == {"delete": 1}

    with SessionLocal() as db:
        deletion_request = db.get(CargoDeliveryEvidenceDeletionRequest, UUID(request_id))
        evidence = db.get(CargoDeliveryEvidence, evidence_id)
        active_holds = db.scalar(select(func.count()).select_from(
            CargoDeliveryEvidenceHold
        ).where(
            CargoDeliveryEvidenceHold.evidence_id == evidence_id,
            CargoDeliveryEvidenceHold.released_at.is_(None),
        ))
        tombstones = db.scalar(select(func.count()).select_from(
            CargoDeliveryEvidenceTombstone
        ).where(CargoDeliveryEvidenceTombstone.deletion_request_id == UUID(request_id)))
        assert deletion_request.status == "completed"
        assert evidence.storage_deleted_at is not None
        assert evidence.lifecycle_state == "deleted"
        assert active_holds == 0
        assert tombstones == 1


def test_postgres_hold_created_in_claim_relock_gap_blocks_storage_delete(monkeypatch):
    """A DPO hold committed after T2 must be observed before the storage call."""
    from threading import current_thread
    from types import SimpleNamespace

    _intent_id, request_id = _seed_intents(count=1)[0]
    batch = _SEEDED_BATCHES[-1]
    evidence_id = UUID(batch["evidence_ids"][0])
    approver_id = UUID(batch["approver_id"])
    requester_id = UUID(batch["user_ids"][0])
    verifier_id = UUID(batch["user_ids"][1])
    now = datetime.now(UTC)
    with SessionLocal() as db:
        db.add(CargoDeliveryEvidenceClassification(
            evidence_id=evidence_id,
            classification_version=f"c3-gap-{uuid4().hex[:16]}",
            personal_data_overlay=False,
            sensitive_data_overlay=False,
            status="reviewed",
            classified_by=requester_id,
            classified_at=now,
        ))
        db.commit()

    target = SimpleNamespace(
        provider="s3_compatible_unversioned",
        endpoint_fingerprint="a" * 64,
        bucket="synthetic-c3-bucket",
        region="synthetic-region",
    )
    policy = SimpleNamespace(
        version="synthetic-c3-policy",
        legal_validation_reference="synthetic-legal",
    )
    decision = SimpleNamespace(
        allowed=True,
        policy_version="cargo-deletion-v1",
        decision_code="deletion_allowed",
        reason_codes=(),
    )
    claim_commit_reached = Event()
    mutation_committed = Event()
    calls = {"delete": 0}

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: object())
    monkeypatch.setattr(routes, "evaluate_deletion", lambda *args, **kwargs: decision)
    monkeypatch.setattr(routes, "prepare_cargo_delivery_delete_target", lambda **kwargs: target)
    monkeypatch.setattr(routes, "cargo_delete_target_matches_intent", lambda **kwargs: True)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: None)

    def execute(**kwargs):
        calls["delete"] += 1
        pytest.fail("A newly committed DPO suspension must block the storage DELETE.")

    monkeypatch.setattr(routes, "execute_cargo_delivery_delete", execute)
    monkeypatch.setattr(
        routes,
        "reconcile_cargo_delivery_delete",
        lambda **kwargs: pytest.fail("No provider call means no reconciliation."),
    )

    def pause_approval_after_claim_commit(session):
        if current_thread().name.startswith("c3-approval") and not claim_commit_reached.is_set():
            claim_commit_reached.set()
            assert mutation_committed.wait(timeout=15), (
                "concurrent DPO suspension did not commit in the claim/re-lock gap"
            )

    event.listen(SQLAlchemySession, "after_commit", pause_approval_after_claim_commit)
    try:
        def approve():
            with SessionLocal() as db:
                return routes.approve_and_execute_evidence_deletion(
                    UUID(request_id),
                    routes.EvidenceDeletionApproval(confirmation="approve"),
                    SimpleNamespace(),
                    SimpleNamespace(user=SimpleNamespace(id=approver_id)),
                    db,
                )

        def create_suspension():
            assert claim_commit_reached.wait(timeout=15), "approval did not commit its execution claim"
            with SessionLocal() as db:
                result = routes.create_evidence_dpo_suspension(
                    evidence_id,
                    routes.EvidenceDpoSuspensionCreate(
                        suspension_reference="DPO-CLAIM-GAP-001",
                        legal_basis="Independent preservation requirement during deletion approval.",
                        review_due_at=datetime.now(UTC) + timedelta(days=7),
                    ),
                    SimpleNamespace(),
                    SimpleNamespace(user=SimpleNamespace(id=verifier_id)),
                    db,
                )
                mutation_committed.set()
                return result

        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="c3-approval") as pool:
            approval_future = pool.submit(approve)
            mutation_future = pool.submit(create_suspension)
            approval_result = approval_future.result(timeout=25)
            mutation_result = mutation_future.result(timeout=25)
    finally:
        event.remove(SQLAlchemySession, "after_commit", pause_approval_after_claim_commit)

    assert mutation_result["status"] == "active"
    assert approval_result["status"] == "manual_review"
    assert approval_result["storage_outcome"] == "unknown"
    assert calls == {"delete": 0}

    with SessionLocal() as db:
        intent = db.scalar(select(CargoDeliveryEvidenceDeletionIntent).where(
            CargoDeliveryEvidenceDeletionIntent.deletion_request_id == UUID(request_id)
        ))
        deletion_request = db.get(CargoDeliveryEvidenceDeletionRequest, UUID(request_id))
        evidence = db.get(CargoDeliveryEvidence, evidence_id)
        active_holds = db.scalar(select(func.count()).select_from(
            CargoDeliveryEvidenceHold
        ).where(
            CargoDeliveryEvidenceHold.evidence_id == evidence_id,
            CargoDeliveryEvidenceHold.released_at.is_(None),
        ))
        tombstones = db.scalar(select(func.count()).select_from(
            CargoDeliveryEvidenceTombstone
        ).where(CargoDeliveryEvidenceTombstone.deletion_request_id == UUID(request_id)))
        assert intent is not None and intent.state == "manual_review"
        assert intent.last_error_code == "governance_interlock_changed_before_storage"
        assert intent.lease_owner is None and intent.lease_expires_at is None
        assert deletion_request.status == "requested"
        assert evidence.storage_deleted_at is None
        assert evidence.lifecycle_state == "held"
        assert active_holds == 1
        assert tombstones == 0


def test_postgres_rights_request_created_in_claim_relock_gap_blocks_storage_delete(monkeypatch):
    """A rights request committed after T2 must be observed before the storage call."""
    from threading import current_thread
    from types import SimpleNamespace

    _intent_id, request_id = _seed_intents(count=1)[0]
    batch = _SEEDED_BATCHES[-1]
    evidence_id = UUID(batch["evidence_ids"][0])
    approver_id = UUID(batch["approver_id"])
    requester_id = UUID(batch["user_ids"][0])
    now = datetime.now(UTC)
    with SessionLocal() as db:
        db.add(CargoDeliveryEvidenceClassification(
            evidence_id=evidence_id,
            classification_version=f"c3-rights-gap-{uuid4().hex[:16]}",
            personal_data_overlay=False,
            sensitive_data_overlay=False,
            status="reviewed",
            classified_by=requester_id,
            classified_at=now,
        ))
        db.commit()

    target = SimpleNamespace(
        provider="s3_compatible_unversioned",
        endpoint_fingerprint="a" * 64,
        bucket="synthetic-c3-bucket",
        region="synthetic-region",
    )
    policy = SimpleNamespace(
        version="synthetic-c3-policy",
        legal_validation_reference="synthetic-legal",
    )
    decision = SimpleNamespace(
        allowed=True,
        policy_version="cargo-deletion-v1",
        decision_code="deletion_allowed",
        reason_codes=(),
    )
    claim_commit_reached = Event()
    mutation_committed = Event()
    calls = {"delete": 0}

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: object())
    monkeypatch.setattr(routes, "evaluate_deletion", lambda *args, **kwargs: decision)
    monkeypatch.setattr(routes, "prepare_cargo_delivery_delete_target", lambda **kwargs: target)
    monkeypatch.setattr(routes, "cargo_delete_target_matches_intent", lambda **kwargs: True)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: None)

    def execute(**kwargs):
        calls["delete"] += 1
        pytest.fail("A newly committed rights request must block the storage DELETE.")

    monkeypatch.setattr(routes, "execute_cargo_delivery_delete", execute)
    monkeypatch.setattr(
        routes,
        "reconcile_cargo_delivery_delete",
        lambda **kwargs: pytest.fail("No provider call means no reconciliation."),
    )

    def pause_approval_after_claim_commit(session):
        if current_thread().name.startswith("c3-rights-approval") and not claim_commit_reached.is_set():
            claim_commit_reached.set()
            assert mutation_committed.wait(timeout=15), (
                "concurrent rights request did not commit in the claim/re-lock gap"
            )

    event.listen(SQLAlchemySession, "after_commit", pause_approval_after_claim_commit)
    try:
        def approve():
            with SessionLocal() as db:
                return routes.approve_and_execute_evidence_deletion(
                    UUID(request_id),
                    routes.EvidenceDeletionApproval(confirmation="approve"),
                    SimpleNamespace(),
                    SimpleNamespace(user=SimpleNamespace(id=approver_id)),
                    db,
                )

        def create_rights_request():
            assert claim_commit_reached.wait(timeout=15), "approval did not commit its execution claim"
            with SessionLocal() as db:
                result = routes.create_evidence_rights_request(
                    evidence_id,
                    routes.EvidenceRightsRequestCreate(
                        request_type="erasure",
                        requester_reference="SYNTHETIC-CLAIM-GAP-001",
                    ),
                    SimpleNamespace(),
                    SimpleNamespace(user=SimpleNamespace(id=requester_id)),
                    db,
                )
                mutation_committed.set()
                return result

        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="c3-rights-approval") as pool:
            approval_future = pool.submit(approve)
            mutation_future = pool.submit(create_rights_request)
            approval_result = approval_future.result(timeout=25)
            mutation_result = mutation_future.result(timeout=25)
    finally:
        event.remove(SQLAlchemySession, "after_commit", pause_approval_after_claim_commit)

    assert mutation_result["assessment_status"] == "pending"
    assert approval_result["status"] == "manual_review"
    assert approval_result["storage_outcome"] == "unknown"
    assert calls == {"delete": 0}

    with SessionLocal() as db:
        intent = db.scalar(select(CargoDeliveryEvidenceDeletionIntent).where(
            CargoDeliveryEvidenceDeletionIntent.deletion_request_id == UUID(request_id)
        ))
        deletion_request = db.get(CargoDeliveryEvidenceDeletionRequest, UUID(request_id))
        evidence = db.get(CargoDeliveryEvidence, evidence_id)
        rights_requests = db.scalars(select(CargoDeliveryEvidenceRightsRequest).where(
            CargoDeliveryEvidenceRightsRequest.evidence_id == evidence_id,
            CargoDeliveryEvidenceRightsRequest.assessment_status == "pending",
            CargoDeliveryEvidenceRightsRequest.closed_at.is_(None),
        )).all()
        assert intent is not None and intent.state == "manual_review"
        assert intent.last_error_code == "governance_interlock_changed_before_storage"
        assert intent.lease_owner is None and intent.lease_expires_at is None
        assert deletion_request.status == "requested"
        assert evidence.storage_deleted_at is None
        assert evidence.lifecycle_state == "attached"
        assert len(rights_requests) == 1


def test_postgres_classification_downgrade_refuses_to_truncate_persisted_value(monkeypatch):
    """The 0032 guard must preserve both the wide schema and long persisted values."""
    from importlib.util import module_from_spec, spec_from_file_location
    from pathlib import Path

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import inspect, update

    _intent_id, _request_id = _seed_intents(count=1)[0]
    evidence_id = UUID(_SEEDED_BATCHES[-1]["evidence_ids"][0])
    oversized_value = "accounting_document_pending_dpo"
    with SessionLocal() as db:
        db.execute(update(CargoDeliveryEvidence).where(
            CargoDeliveryEvidence.id == evidence_id
        ).values(classification_status=oversized_value))
        db.commit()

    migration_path = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "0032_cargo_class_status.py"
    )
    spec = spec_from_file_location("c3_cargo_class_status_migration", migration_path)
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)

    with SessionLocal() as db:
        connection = db.connection()
        operations = Operations(MigrationContext.configure(connection))
        monkeypatch.setattr(migration, "op", operations)
        with pytest.raises(
            RuntimeError,
            match="Refusing to narrow classification_status while values exceed 24 characters",
        ):
            migration.downgrade()

        columns = {column["name"]: column for column in inspect(connection).get_columns(
            "cargo_delivery_evidence"
        )}
        persisted_value = db.scalar(select(CargoDeliveryEvidence.classification_status).where(
            CargoDeliveryEvidence.id == evidence_id
        ))
        assert columns["classification_status"]["type"].length == 48
        assert persisted_value == oversized_value
        db.rollback()


def test_postgres_recovery_observability_uses_manual_review_state_age_not_request_age():
    from app.domains.cargo.recovery_observability import build_recovery_observability_snapshot

    seeded = _seed_intents(count=2)
    observed_at = datetime.now(UTC)
    with SessionLocal() as db:
        recent_id, recent_request_id = seeded[0]
        stale_id, stale_request_id = seeded[1]
        recent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(recent_id))
        recent_request = db.get(CargoDeliveryEvidenceDeletionRequest, UUID(recent_request_id))
        stale = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(stale_id))
        stale_request = db.get(CargoDeliveryEvidenceDeletionRequest, UUID(stale_request_id))
        assert recent is not None and recent_request is not None
        assert stale is not None and stale_request is not None
        recent.state = "manual_review"
        recent.updated_at = observed_at - timedelta(minutes=10)
        recent_request.created_at = observed_at - timedelta(days=30)
        stale.state = "manual_review"
        stale.updated_at = observed_at - timedelta(hours=25)
        stale_request.created_at = observed_at - timedelta(minutes=5)
        db.commit()

    with SessionLocal() as db:
        snapshot = build_recovery_observability_snapshot(db, observed_at=observed_at)

    assert snapshot["aging"]["manual_review_oldest_seconds"] == 25 * 60 * 60
    assert snapshot["finding_counts_by_code"]["C3-OBS-003"] == 1


def test_postgres_recovery_observability_prioritizes_critical_findings_over_warnings():
    from app.domains.cargo.recovery_observability import build_recovery_observability_snapshot

    seeded = _seed_intents(count=4)
    observed_at = datetime.now(UTC)
    with SessionLocal() as db:
        for intent_id, _request_id in seeded[:3]:
            intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(intent_id))
            assert intent is not None
            intent.state = "executing"
            intent.lease_owner = "synthetic-expired-observer"
            intent.lease_expires_at = observed_at - timedelta(minutes=5)
        _critical_intent_id, critical_request_id = seeded[3]
        critical_request = db.get(
            CargoDeliveryEvidenceDeletionRequest, UUID(critical_request_id),
        )
        assert critical_request is not None
        critical_request.status = "completed"
        db.commit()

    with SessionLocal() as db:
        snapshot = build_recovery_observability_snapshot(
            db, observed_at=observed_at, finding_limit=1,
        )

    assert snapshot["finding_counts_by_code"]["C3-OBS-001"] == 3
    assert snapshot["finding_counts_by_code"]["C3-OBS-004"] == 1
    assert len(snapshot["integrity_findings"]) == 1
    assert snapshot["integrity_findings"][0]["code"] == "C3-OBS-004"
    assert snapshot["findings_truncated"] is True


def test_postgres_recovery_observability_flags_unverified_or_unissued_certificates():
    from app.domains.cargo.recovery_observability import build_recovery_observability_snapshot

    seeded = _seed_intents(count=2)
    observed_at = datetime.now(UTC)
    with SessionLocal() as db:
        for index, (_intent_id, request_id) in enumerate(seeded):
            deletion_request = db.get(
                CargoDeliveryEvidenceDeletionRequest, UUID(request_id),
            )
            assert deletion_request is not None
            deletion_request.status = "completed"
            tombstone = CargoDeliveryEvidenceTombstone(
                evidence_digest=f"{index + 1:064x}",
                deletion_request_id=deletion_request.id,
                policy_version="synthetic-c3-policy",
                legal_basis_reference="synthetic-legal-basis",
                copy_reconciliation_status="verified",
                deleted_at=observed_at,
            )
            db.add(tombstone)
            db.flush()
            db.add(CargoDeliveryEvidenceDestructionCertificate(
                tombstone_id=tombstone.id,
                certificate_reference=f"SYNTHETIC-CERT-{index}",
                verification_status="pending" if index == 0 else "verified",
                issued_at=None,
            ))
        db.commit()

    with SessionLocal() as db:
        snapshot = build_recovery_observability_snapshot(db, observed_at=observed_at)

    assert snapshot["finding_counts_by_code"]["C3-OBS-005"] == 2
    assert sum(item["code"] == "C3-OBS-005" for item in snapshot["integrity_findings"]) == 2
    assert snapshot["reference_policy"]["anonymization"] is False
    assert snapshot["reference_policy"]["stable_across_snapshots"] is True


def test_postgres_verification_route_persists_canonical_deletion_audit_event(monkeypatch):
    """The real verification route commits its event against the deletion request."""
    from types import SimpleNamespace

    _intent_id, request_id = _seed_intents(count=1)[0]
    batch = _SEEDED_BATCHES[-1]
    approver_id = UUID(batch["approver_id"])
    policy = SimpleNamespace(version="synthetic-c3-policy")

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)

    with SessionLocal() as db:
        result = routes.verify_evidence_deletion_dry_run(
            UUID(request_id),
            routes.EvidenceDeletionDryRun(dry_run_reference="synthetic-dry-run-verified"),
            SimpleNamespace(),
            SimpleNamespace(user=SimpleNamespace(id=approver_id)),
            db,
        )
        assert result["copy_reconciliation_status"] == "verified"

    with SessionLocal() as db:
        event_row = db.scalar(select(AuditEvent).where(
            AuditEvent.event_type == "cargo.delivery_evidence.deletion_verified",
            AuditEvent.resource_type == "cargo_delivery_evidence_deletion_request",
            AuditEvent.resource_id == request_id,
            AuditEvent.correlation_id == request_id,
        ))
    assert event_row is not None
    assert event_row.request_id is None
    assert event_row.outcome == "success"
    assert event_row.metadata_redacted == {"copy_reconciliation_status": "verified"}


def test_postgres_approval_route_persists_approval_execution_and_provider_events(monkeypatch):
    """Approval, execution claim and provider result events persist with one request key."""
    from types import SimpleNamespace

    _intent_id, request_id = _seed_intents(count=1)[0]
    batch = _SEEDED_BATCHES[-1]
    approver_id = UUID(batch["approver_id"])
    policy = SimpleNamespace(
        version="synthetic-c3-policy",
        legal_validation_reference="synthetic-legal",
    )
    decision = SimpleNamespace(
        allowed=True,
        policy_version="cargo-deletion-v1",
        decision_code="deletion_allowed",
        reason_codes=(),
    )
    target = SimpleNamespace(
        provider="s3_compatible_unversioned",
        endpoint_fingerprint="a" * 64,
        bucket="synthetic-c3-bucket",
        region="synthetic-region",
    )

    with SessionLocal() as db:
        old_intent = db.scalar(select(CargoDeliveryEvidenceDeletionIntent).where(
            CargoDeliveryEvidenceDeletionIntent.deletion_request_id == UUID(request_id),
        ))
        assert old_intent is not None
        db.delete(old_intent)
        db.commit()

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: object())
    monkeypatch.setattr(routes, "evaluate_deletion", lambda *args, **kwargs: decision)
    monkeypatch.setattr(routes, "prepare_cargo_delivery_delete_target", lambda **kwargs: target)
    monkeypatch.setattr(routes, "cargo_delete_target_matches_intent", lambda **kwargs: True)
    monkeypatch.setattr(
        routes, "execute_cargo_delivery_delete",
        lambda **kwargs: SimpleNamespace(
            outcome="deleted", request_id="synthetic-provider-request", version_id=None,
        ),
    )
    monkeypatch.setattr(
        routes, "reconcile_cargo_delivery_delete",
        lambda **kwargs: pytest.fail("A confirmed provider deletion must not reconcile."),
    )

    with SessionLocal() as db:
        result = routes.approve_and_execute_evidence_deletion(
            UUID(request_id),
            routes.EvidenceDeletionApproval(confirmation="approve"),
            SimpleNamespace(),
            SimpleNamespace(user=SimpleNamespace(id=approver_id)),
            db,
        )
    assert result["status"] == "completed"

    with SessionLocal() as db:
        created_intent = db.scalar(select(CargoDeliveryEvidenceDeletionIntent).where(
            CargoDeliveryEvidenceDeletionIntent.deletion_request_id == UUID(request_id),
        ))
        assert created_intent is not None
        batch["intent_ids"].append(str(created_intent.id))
        rows = db.scalars(select(AuditEvent).where(
            AuditEvent.correlation_id == request_id,
            AuditEvent.resource_type == "cargo_delivery_evidence_deletion_request",
            AuditEvent.resource_id == request_id,
        )).all()
    by_type = {row.event_type: row for row in rows}
    expected = {
        "cargo.delivery_evidence.deletion_approved",
        "cargo.delivery_evidence.deletion_execution_started",
        "cargo.delivery_evidence.deletion_provider_outcome",
    }
    assert expected.issubset(by_type)
    assert by_type["cargo.delivery_evidence.deletion_approved"].outcome == "success"
    assert by_type["cargo.delivery_evidence.deletion_execution_started"].outcome == "started"
    assert by_type["cargo.delivery_evidence.deletion_execution_started"].metadata_redacted["attempt_number"] == 1
    assert by_type["cargo.delivery_evidence.deletion_provider_outcome"].outcome == "deleted"
    assert all(row.request_id is None for row in rows)


def test_postgres_reconciliation_route_persists_phase_and_manual_review_events(monkeypatch):
    """Expired-lease reconciliation records both phases and the manual-review transition."""
    from types import SimpleNamespace

    _intent_id, request_id = _seed_intents(count=1, initial_state="executing")[0]
    batch = _SEEDED_BATCHES[-1]
    approver_id = UUID(batch["approver_id"])
    policy = SimpleNamespace(
        version="synthetic-c3-policy",
        legal_validation_reference="synthetic-legal",
    )
    decision = SimpleNamespace(
        allowed=True,
        policy_version="cargo-deletion-v1",
        decision_code="deletion_allowed",
        reason_codes=(),
    )
    target = SimpleNamespace(
        provider="s3_compatible_unversioned",
        endpoint_fingerprint="a" * 64,
        bucket="synthetic-c3-bucket",
        region="synthetic-region",
    )

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: object())
    monkeypatch.setattr(routes, "evaluate_deletion", lambda *args, **kwargs: decision)
    monkeypatch.setattr(routes, "prepare_cargo_delivery_delete_target", lambda **kwargs: target)
    monkeypatch.setattr(routes, "cargo_delete_target_matches_intent", lambda **kwargs: True)
    monkeypatch.setattr(
        routes, "reconcile_cargo_delivery_delete",
        lambda **kwargs: SimpleNamespace(
            outcome="not_deleted", request_id=None, error_code="synthetic-provider-present",
        ),
    )

    with SessionLocal() as db:
        result = routes.approve_and_execute_evidence_deletion(
            UUID(request_id),
            routes.EvidenceDeletionApproval(confirmation="approve"),
            SimpleNamespace(),
            SimpleNamespace(user=SimpleNamespace(id=approver_id)),
            db,
        )
    assert result["status"] == "manual_review"

    with SessionLocal() as db:
        rows = db.scalars(select(AuditEvent).where(
            AuditEvent.correlation_id == request_id,
            AuditEvent.resource_type == "cargo_delivery_evidence_deletion_request",
            AuditEvent.resource_id == request_id,
        )).all()
    by_type = {row.event_type: row for row in rows}
    assert "cargo.delivery_evidence.deletion_reconciliation_started" in by_type
    assert "cargo.delivery_evidence.deletion_reconciliation_completed" in by_type
    assert "cargo.delivery_evidence.deletion_manual_review_entered" in by_type
    assert by_type["cargo.delivery_evidence.deletion_reconciliation_completed"].outcome == "not_deleted"
    assert by_type["cargo.delivery_evidence.deletion_manual_review_entered"].reason_code == "reconciliation_outcome_ambiguous"


def test_postgres_cancelled_deletion_intent_persists_cancellation_event(monkeypatch):
    """A fresh final-boundary policy failure records the existing cancellation transition."""
    from types import SimpleNamespace

    _intent_id, request_id = _seed_intents(count=1)[0]
    batch = _SEEDED_BATCHES[-1]
    approver_id = UUID(batch["approver_id"])
    policy = SimpleNamespace(
        version="synthetic-c3-policy",
        legal_validation_reference="synthetic-legal",
    )
    decision = SimpleNamespace(
        allowed=True,
        policy_version="cargo-deletion-v1",
        decision_code="deletion_allowed",
        reason_codes=(),
    )
    target = SimpleNamespace(
        provider="s3_compatible_unversioned",
        endpoint_fingerprint="a" * 64,
        bucket="synthetic-c3-bucket",
        region="synthetic-region",
    )
    policies = iter((policy, None))

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: next(policies))
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: object())
    monkeypatch.setattr(routes, "evaluate_deletion", lambda *args, **kwargs: decision)
    monkeypatch.setattr(routes, "prepare_cargo_delivery_delete_target", lambda **kwargs: target)
    monkeypatch.setattr(routes, "cargo_delete_target_matches_intent", lambda **kwargs: True)

    with SessionLocal() as db, pytest.raises(HTTPException) as error:
        routes.approve_and_execute_evidence_deletion(
            UUID(request_id),
            routes.EvidenceDeletionApproval(confirmation="approve"),
            SimpleNamespace(),
            SimpleNamespace(user=SimpleNamespace(id=approver_id)),
            db,
        )
    assert error.value.status_code == 409

    with SessionLocal() as db:
        event_row = db.scalar(select(AuditEvent).where(
            AuditEvent.event_type == "cargo.delivery_evidence.deletion_cancelled",
            AuditEvent.correlation_id == request_id,
            AuditEvent.resource_type == "cargo_delivery_evidence_deletion_request",
            AuditEvent.resource_id == request_id,
        ))
    assert event_row is not None
    assert event_row.outcome == "cancelled"
    assert event_row.reason_code == "fresh_policy_or_primary_copy_validation_failed"


def test_postgres_deletion_audit_history_is_read_only_correlated_and_redacted():
    from app.domains.cargo.deletion_audit_history import build_deletion_audit_history

    _intent_id, request_id = _seed_intents(count=1)[0]
    batch = _SEEDED_BATCHES[-1]
    evidence_id = batch["evidence_ids"][0]
    requester_id = UUID(batch["user_ids"][0])
    organization_id = UUID(batch["organization_id"])
    observed_at = datetime.now(UTC)

    # A second request for the same evidence makes unkeyed legacy evidence events ambiguous.
    with SessionLocal() as db:
        second_request = CargoDeliveryEvidenceDeletionRequest(
            evidence_id=UUID(evidence_id),
            requested_by=requester_id,
            reason="Synthetic second request",
            status="requested",
        )
        db.add(second_request)
        db.flush()
        batch["request_ids"].append(str(second_request.id))
        db.add_all([
            AuditEvent(
                event_type="cargo.delivery_evidence.deletion_verified",
                occurred_at=observed_at - timedelta(minutes=3),
                actor_type="staff",
                actor_id="raw-actor-identifier",
                actor_role_snapshot="cargo_manager",
                organization_id=organization_id,
                resource_type="cargo_delivery_evidence_deletion_request",
                resource_id=request_id,
                action="deletion_verified",
                outcome="success",
                reason_code="user supplied private text",
                request_id="raw-http-request-id",
                correlation_id=request_id,
                metadata_redacted={
                    "nested": [{"token": "must-not-escape", "object_key": "private"}],
                    "copy_reconciliation_status": "verified",
                },
            ),
            AuditEvent(
                event_type="cargo.delivery_evidence.deletion_intent_prepared",
                occurred_at=observed_at - timedelta(minutes=2),
                actor_type="staff",
                actor_id="raw-actor-identifier",
                actor_role_snapshot="cargo_manager",
                organization_id=organization_id,
                resource_type="cargo_delivery_evidence",
                resource_id=evidence_id,
                action="deletion_intent_prepared",
                outcome="success",
                reason_code="unapproved free-form reason",
                request_id="unrelated-http-request-id",
                correlation_id=None,
                metadata_redacted={
                    "operation_key": f"cargo-evidence-delete:v1:{request_id}",
                    "object_key": "must-not-escape",
                },
            ),
            AuditEvent(
                event_type="cargo.delivery_evidence.deletion_requested",
                occurred_at=observed_at - timedelta(minutes=1),
                actor_type="staff",
                actor_id="raw-actor-identifier",
                actor_role_snapshot="cargo_manager",
                organization_id=organization_id,
                resource_type="cargo_delivery_evidence",
                resource_id=evidence_id,
                action="deletion_requested",
                outcome="success",
                reason_code="raw user request reason",
                request_id=None,
                correlation_id=None,
                metadata_redacted={"evidence_id": evidence_id},
            ),
            AuditEvent(
                event_type="cargo.delivery_evidence.unreviewed_event",
                occurred_at=observed_at,
                actor_type="staff",
                actor_id="raw-actor-identifier",
                organization_id=organization_id,
                resource_type="cargo_delivery_evidence",
                resource_id=evidence_id,
                action="unreviewed_event",
                outcome="success",
            ),
        ])
        db.commit()

    engine = SessionLocal.kw["bind"]
    statements = []

    def capture_sql(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement.lstrip().split(None, 1)[0].upper())

    event.listen(engine, "before_cursor_execute", capture_sql)
    try:
        with SessionLocal() as db:
            history = build_deletion_audit_history(
                db,
                deletion_request_id=UUID(request_id),
                observed_at=observed_at,
                window_days=30,
                max_events=20,
            )
    finally:
        event.remove(engine, "before_cursor_execute", capture_sql)

    assert statements and set(statements) == {"SELECT"}, statements
    assert history["candidate_source_event_count"] == 3
    assert history["returned_event_count"] == 3
    by_type = {row["event_type"]: row for row in history["events"]}
    assert by_type["cargo.delivery_evidence.deletion_verified"]["correlation_status"] == "exact"
    assert by_type["cargo.delivery_evidence.deletion_intent_prepared"]["correlation_status"] == "legacy_exact"
    assert by_type["cargo.delivery_evidence.deletion_requested"]["correlation_status"] == "ambiguous"
    assert history["history_completeness"] == "incomplete"
    assert history["zero_rows_proves_no_activity"] is False
    assert history["producer_coverage"]["deletion_verified"] == "verified"
    assert history["producer_coverage"]["deletion_requested"] == "unverified"

    serialized = repr(history)
    for secret in (
        "raw-actor-identifier",
        "raw-http-request-id",
        "unrelated-http-request-id",
        "must-not-escape",
        "user supplied private text",
        evidence_id,
        request_id,
    ):
        assert secret not in serialized
    assert all("metadata" not in row for row in history["events"])
    assert all(row["reason_code"] is None for row in history["events"])


def test_postgres_deletion_audit_history_enforces_time_window_and_hard_event_cap():
    from app.domains.cargo.deletion_audit_history import (
        MAX_HISTORY_EVENTS,
        build_deletion_audit_history,
    )

    _intent_id, request_id = _seed_intents(count=1)[0]
    batch = _SEEDED_BATCHES[-1]
    organization_id = UUID(batch["organization_id"])
    observed_at = datetime.now(UTC)
    event_ids = [
        UUID(int=910001), UUID(int=910002), UUID(int=910003), UUID(int=910004),
    ]
    event_ages = (timedelta(days=2), timedelta(hours=3), timedelta(hours=2), timedelta(hours=1))

    with SessionLocal() as db:
        for event_id, age in zip(event_ids, event_ages, strict=True):
            db.add(AuditEvent(
                id=event_id,
                event_type="cargo.delivery_evidence.deletion_verified",
                occurred_at=observed_at - age,
                actor_type="staff",
                actor_id="private-actor",
                organization_id=organization_id,
                resource_type="cargo_delivery_evidence_deletion_request",
                resource_id=request_id,
                action="deletion_verified",
                outcome="success",
                correlation_id=request_id,
            ))
        db.commit()

    with SessionLocal() as db:
        history = build_deletion_audit_history(
            db,
            deletion_request_id=UUID(request_id),
            observed_at=observed_at,
            window_days=1,
            max_events=2,
        )

    assert history["candidate_source_event_count"] == 3
    assert history["returned_event_count"] == 2
    assert history["truncated"] is True
    assert MAX_HISTORY_EVENTS == 200
    with SessionLocal() as db, pytest.raises(ValueError):
        build_deletion_audit_history(
            db, deletion_request_id=UUID(request_id),
            observed_at=observed_at, max_events=MAX_HISTORY_EVENTS + 1,
        )

@pytest.mark.parametrize(
    ("action", "outcome"),
    [
        ("deletion_requested", "success"),
        ("deletion_decision_denied", "denied"),
        ("deletion_intent_prepared", "success"),
        ("deletion_recovery_required", "blocked"),
        ("deletion_completed", "success"),
    ],
)
def test_postgres_legacy_deletion_audit_helper_persists_each_event_type(action, outcome):
    """Verify each existing evidence-scoped legacy event is committed to PostgreSQL."""
    from types import SimpleNamespace

    evidence_id = uuid4()
    dispatch_id = uuid4()
    organization_id = uuid4()
    actor_id = uuid4()
    context = SimpleNamespace(user=SimpleNamespace(id=actor_id))
    evidence = SimpleNamespace(
        id=evidence_id,
        dispatch_id=dispatch_id,
        carrier_organization_id=organization_id,
    )
    metadata_extra = {}
    if action in {"deletion_intent_prepared", "deletion_recovery_required"}:
        metadata_extra["operation_key"] = f"cargo-evidence-delete:v1:{uuid4()}"

    with SessionLocal() as db:
        routes._audit(
            db,
            context=context,
            evidence=evidence,
            action=action,
            outcome=outcome,
            reason="synthetic legacy PostgreSQL persistence verification",
            metadata_extra=metadata_extra,
        )
        db.commit()

    event_type = f"cargo.delivery_evidence.{action}"
    with SessionLocal() as db:
        persisted = db.scalar(
            select(AuditEvent).where(
                AuditEvent.event_type == event_type,
                AuditEvent.resource_type == "cargo_delivery_evidence",
                AuditEvent.resource_id == str(evidence_id),
            )
        )

    assert persisted is not None
    assert persisted.event_type == event_type
    assert persisted.action == action
    assert persisted.outcome == outcome
    assert persisted.actor_type == "staff"
    assert persisted.actor_id == str(actor_id)
    assert persisted.organization_id == organization_id
    assert persisted.reason_code == "synthetic legacy PostgreSQL persistence verification"
    assert persisted.metadata_redacted["evidence_id"] == str(evidence_id)
    assert persisted.metadata_redacted["dispatch_id"] == str(dispatch_id)
    if metadata_extra:
        assert persisted.metadata_redacted["operation_key"] == metadata_extra["operation_key"]


def _fetch_legacy_route_event(action: str, evidence_id: UUID) -> AuditEvent | None:
    with SessionLocal() as db:
        return db.scalar(select(AuditEvent).where(
            AuditEvent.event_type == f"cargo.delivery_evidence.{action}",
            AuditEvent.resource_type == "cargo_delivery_evidence",
            AuditEvent.resource_id == str(evidence_id),
        ).order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc()))


def test_postgres_request_deletion_route_persists_legacy_requested_event(monkeypatch):
    """The real request route commits the legacy evidence-scoped requested event."""
    from types import SimpleNamespace

    _intent_id, _request_id = _seed_intents(count=1)[0]
    batch = _SEEDED_BATCHES[-1]
    evidence_id = UUID(batch["evidence_ids"][0])
    actor_id = UUID(batch["approver_id"])

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(
        routes, "_active_policy",
        lambda *args, **kwargs: SimpleNamespace(version="synthetic-c3-policy"),
    )

    with SessionLocal() as db:
        result = routes.request_evidence_deletion(
            evidence_id,
            routes.EvidenceDeletionRequestCreate(
                reason="Synthetic route-level legacy audit persistence test",
            ),
            SimpleNamespace(),
            SimpleNamespace(user=SimpleNamespace(id=actor_id)),
            db,
        )
    batch["request_ids"].append(result["deletion_request_id"])

    assert result["status"] == "requested"
    event_row = _fetch_legacy_route_event("deletion_requested", evidence_id)
    assert event_row is not None
    assert event_row.outcome == "success"
    assert event_row.actor_id == str(actor_id)
    assert event_row.organization_id == UUID(batch["organization_id"])
    assert event_row.reason_code == "Synthetic route-level legacy audit persistence test"
    assert event_row.metadata_redacted["evidence_id"] == str(evidence_id)


def test_postgres_approval_denial_route_persists_legacy_denied_event(monkeypatch):
    """The real approval route persists the legacy decision-denied branch."""
    from types import SimpleNamespace

    _intent_id, request_id = _seed_intents(count=1)[0]
    batch = _SEEDED_BATCHES[-1]
    evidence_id = UUID(batch["evidence_ids"][0])
    actor_id = UUID(batch["approver_id"])
    policy = SimpleNamespace(version="synthetic-c3-policy")
    decision = SimpleNamespace(
        allowed=False,
        policy_version="cargo-deletion-v1",
        decision_code="fresh_deletion_decision_blocked",
        reason_codes=("synthetic_policy_block",),
    )

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: object())
    monkeypatch.setattr(routes, "evaluate_deletion", lambda *args, **kwargs: decision)

    with SessionLocal() as db, pytest.raises(HTTPException) as error:
        routes.approve_and_execute_evidence_deletion(
            UUID(request_id),
            routes.EvidenceDeletionApproval(confirmation="approve"),
            SimpleNamespace(),
            SimpleNamespace(user=SimpleNamespace(id=actor_id)),
            db,
        )

    assert error.value.status_code == 409
    event_row = _fetch_legacy_route_event("deletion_decision_denied", evidence_id)
    assert event_row is not None
    assert event_row.outcome == "denied"
    assert event_row.actor_id == str(actor_id)
    assert event_row.reason_code == "fresh_deletion_decision_blocked"
    assert event_row.metadata_redacted["decision_code"] == "fresh_deletion_decision_blocked"


def test_postgres_approval_route_persists_legacy_intent_prepared_event(monkeypatch):
    """The real approval route persists intent-prepared after creating its intent."""
    from types import SimpleNamespace

    old_intent_id, request_id = _seed_intents(count=1)[0]
    batch = _SEEDED_BATCHES[-1]
    evidence_id = UUID(batch["evidence_ids"][0])
    actor_id = UUID(batch["approver_id"])
    policy = SimpleNamespace(
        version="synthetic-c3-policy",
        legal_validation_reference="synthetic-legal",
    )
    decision = SimpleNamespace(
        allowed=True,
        policy_version="cargo-deletion-v1",
        decision_code="deletion_allowed",
        reason_codes=(),
    )
    target = SimpleNamespace(
        provider="s3_compatible_unversioned",
        endpoint_fingerprint="a" * 64,
        bucket="synthetic-c3-bucket",
        region="synthetic-region",
    )

    with SessionLocal() as db:
        old_intent = db.get(CargoDeliveryEvidenceDeletionIntent, UUID(old_intent_id))
        assert old_intent is not None
        db.delete(old_intent)
        db.commit()

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: object())
    monkeypatch.setattr(routes, "evaluate_deletion", lambda *args, **kwargs: decision)
    monkeypatch.setattr(routes, "prepare_cargo_delivery_delete_target", lambda **kwargs: target)
    monkeypatch.setattr(routes, "cargo_delete_target_matches_intent", lambda **kwargs: True)
    monkeypatch.setattr(
        routes, "execute_cargo_delivery_delete",
        lambda **kwargs: SimpleNamespace(
            outcome="deleted", request_id="synthetic-provider-request", version_id=None,
        ),
    )
    monkeypatch.setattr(
        routes, "reconcile_cargo_delivery_delete",
        lambda **kwargs: pytest.fail("A confirmed synthetic deletion must not reconcile."),
    )

    with SessionLocal() as db:
        result = routes.approve_and_execute_evidence_deletion(
            UUID(request_id),
            routes.EvidenceDeletionApproval(confirmation="approve"),
            SimpleNamespace(),
            SimpleNamespace(user=SimpleNamespace(id=actor_id)),
            db,
        )
    assert result["status"] == "completed"

    with SessionLocal() as db:
        created_intent = db.scalar(select(CargoDeliveryEvidenceDeletionIntent).where(
            CargoDeliveryEvidenceDeletionIntent.deletion_request_id == UUID(request_id),
        ))
        assert created_intent is not None
        batch["intent_ids"].append(str(created_intent.id))

    event_row = _fetch_legacy_route_event("deletion_intent_prepared", evidence_id)
    assert event_row is not None
    assert event_row.outcome == "success"
    assert event_row.actor_id == str(actor_id)
    assert event_row.metadata_redacted["operation_key"] == (
        f"cargo-evidence-delete:v1:{request_id}"
    )


def test_postgres_approval_recovery_route_persists_legacy_recovery_required_event(monkeypatch):
    """The real approval route persists the legacy recovery-required safety branch."""
    from types import SimpleNamespace

    _intent_id, request_id = _seed_intents(count=1)[0]
    batch = _SEEDED_BATCHES[-1]
    evidence_id = UUID(batch["evidence_ids"][0])
    actor_id = UUID(batch["approver_id"])
    policy = SimpleNamespace(version="synthetic-c3-policy")
    decision = SimpleNamespace(
        allowed=True,
        policy_version="cargo-deletion-v1",
        decision_code="deletion_allowed",
        reason_codes=(),
    )
    target = SimpleNamespace(
        provider="s3_compatible_unversioned",
        endpoint_fingerprint="a" * 64,
        bucket="synthetic-c3-bucket",
        region="synthetic-region",
    )

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: object())
    monkeypatch.setattr(routes, "evaluate_deletion", lambda *args, **kwargs: decision)
    monkeypatch.setattr(routes, "prepare_cargo_delivery_delete_target", lambda **kwargs: target)
    monkeypatch.setattr(routes, "cargo_delete_target_matches_intent", lambda **kwargs: False)
    monkeypatch.setattr(
        routes, "execute_cargo_delivery_delete",
        lambda **kwargs: pytest.fail("A mismatched target must never reach the provider."),
    )

    with SessionLocal() as db:
        result = routes.approve_and_execute_evidence_deletion(
            UUID(request_id),
            routes.EvidenceDeletionApproval(confirmation="approve"),
            SimpleNamespace(),
            SimpleNamespace(user=SimpleNamespace(id=actor_id)),
            db,
        )

    assert result["status"] == "manual_review"
    event_row = _fetch_legacy_route_event("deletion_recovery_required", evidence_id)
    assert event_row is not None
    assert event_row.outcome == "blocked"
    assert event_row.actor_id == str(actor_id)
    assert event_row.reason_code == "storage_target_mismatch"


def test_postgres_approval_completion_route_persists_legacy_completed_event(monkeypatch):
    """The real approval route persists the legacy completed event after finalization."""
    from types import SimpleNamespace

    _intent_id, request_id = _seed_intents(count=1)[0]
    batch = _SEEDED_BATCHES[-1]
    evidence_id = UUID(batch["evidence_ids"][0])
    actor_id = UUID(batch["approver_id"])
    policy = SimpleNamespace(
        version="synthetic-c3-policy",
        legal_validation_reference="synthetic-legal",
    )
    decision = SimpleNamespace(
        allowed=True,
        policy_version="cargo-deletion-v1",
        decision_code="deletion_allowed",
        reason_codes=(),
    )
    target = SimpleNamespace(
        provider="s3_compatible_unversioned",
        endpoint_fingerprint="a" * 64,
        bucket="synthetic-c3-bucket",
        region="synthetic-region",
    )

    monkeypatch.setattr(routes.settings, "cargo_evidence_deletion_enabled", True)
    monkeypatch.setattr(routes, "require_csrf", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(routes, "_active_hold", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "deletion_governance_blockers", lambda *args, **kwargs: ())
    monkeypatch.setattr(routes, "_active_policy", lambda *args, **kwargs: policy)
    monkeypatch.setattr(routes, "build_deletion_facts", lambda *args, **kwargs: object())
    monkeypatch.setattr(routes, "evaluate_deletion", lambda *args, **kwargs: decision)
    monkeypatch.setattr(routes, "prepare_cargo_delivery_delete_target", lambda **kwargs: target)
    monkeypatch.setattr(routes, "cargo_delete_target_matches_intent", lambda **kwargs: True)
    monkeypatch.setattr(
        routes, "execute_cargo_delivery_delete",
        lambda **kwargs: SimpleNamespace(
            outcome="deleted", request_id="synthetic-provider-request", version_id=None,
        ),
    )
    monkeypatch.setattr(
        routes, "reconcile_cargo_delivery_delete",
        lambda **kwargs: pytest.fail("A confirmed synthetic deletion must not reconcile."),
    )

    with SessionLocal() as db:
        result = routes.approve_and_execute_evidence_deletion(
            UUID(request_id),
            routes.EvidenceDeletionApproval(confirmation="approve"),
            SimpleNamespace(),
            SimpleNamespace(user=SimpleNamespace(id=actor_id)),
            db,
        )

    assert result["status"] == "completed"
    event_row = _fetch_legacy_route_event("deletion_completed", evidence_id)
    assert event_row is not None
    assert event_row.outcome == "success"
    assert event_row.actor_id == str(actor_id)
    assert event_row.reason_code is None
    assert event_row.metadata_redacted["evidence_id"] == str(evidence_id)
