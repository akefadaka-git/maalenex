"""Real PostgreSQL concurrency acceptance for C3 deletion execution and recovery."""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, select

from app.db.session import SessionLocal
from app.domains.cargo.dispatch import CargoDispatch
from app.domains.cargo.evidence_lifecycle import (
    CargoDeliveryEvidence,
    CargoDeliveryEvidenceDeletionIntent,
    CargoDeliveryEvidenceDeletionRequest,
)
from app.domains.cargo.models import CargoConsignment
from app.domains.identity.models import User
from app.domains.organizations.models import Organization
from app.routers import cargo_evidence_lifecycle as routes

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
        user = User(
            login_identifier=f"c3-{uuid4().hex}@example.test",
            display_name="Synthetic C3 concurrency actor",
            status="active",
        )
        db.add_all([organization, user])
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
            created_by=user.id,
        )
        db.add(consignment)
        db.flush()

        dispatch = CargoDispatch(
            consignment_id=consignment.id,
            dispatch_reference=f"C3-DISPATCH-{uuid4().hex[:12]}",
            idempotency_key=f"c3-dispatch-{uuid4().hex}",
            carrier_organization_id=organization.id,
            offered_by=user.id,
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
            )
            db.add(evidence)
            db.flush()
            evidence_ids.append(str(evidence.id))
            deletion_request = CargoDeliveryEvidenceDeletionRequest(
                evidence_id=evidence.id,
                requested_by=user.id,
                reason="Synthetic C3 concurrency acceptance fixture",
                status="requested",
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
            "user_id": str(user.id),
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
            db.execute(delete(User).where(User.id == UUID(batch["user_id"])))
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
