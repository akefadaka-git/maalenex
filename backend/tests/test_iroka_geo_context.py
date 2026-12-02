from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.integrations.iroka_geo import (
    PublishedGeoEvidence,
    build_iroka_geo_request,
)


def evidence_fixture(**overrides: object) -> PublishedGeoEvidence:
    now = datetime.now(UTC)
    values: dict[str, object] = {
        "evidence_ref": "geo:route:verified-01",
        "dataset_id": "dataset:roads:01",
        "license_id": "ODbL-1.0",
        "geometry_type": "LINESTRING",
        "publication_status": "PUBLISHED",
        "provenance_status": "VERIFIED",
        "classification": "PUBLIC",
        "is_synthetic": False,
        "published_at": now - timedelta(days=1),
        "verified_at": now - timedelta(hours=2),
        "expires_at": now + timedelta(days=30),
    }
    values.update(overrides)
    return PublishedGeoEvidence.model_validate(values)


def build_request(*, evidence: tuple[PublishedGeoEvidence, ...] | None = None):
    return build_iroka_geo_request(
        request_id=uuid4(),
        correlation_id=uuid4(),
        actor_subject="staff-subject-opaque-01",
        policy_version="geo-policy-v1",
        intent="ROUTE_DISCOVERY",
        locale="am",
        evidence=evidence if evidence is not None else (evidence_fixture(),),
        as_of=datetime.now(UTC),
    )


def test_public_geo_request_is_minimized_and_bound_to_verified_evidence() -> None:
    request = build_request()
    assert request.tenant_id is None
    assert request.data_classification == "INTERNAL"
    assert request.context["geo_evidence_classification"] == "PUBLIC"
    assert request.capability == "geo.intelligence.recommend"
    assert request.context["geo_scope"] == "public_published"
    assert request.context["evidence_refs"] == "geo:route:verified-01"
    assert request.context["private_tracking_included"] is False
    assert request.context["synthetic_data_included"] is False
    assert "latitude" not in request.context
    assert "longitude" not in request.context
    assert request.actor_subject == "staff-subject-opaque-01"


def test_private_or_unpublished_evidence_is_rejected() -> None:
    with pytest.raises(ValidationError):
        evidence_fixture(classification="INTERNAL")
    with pytest.raises(ValidationError):
        evidence_fixture(publication_status="DRAFT")
    with pytest.raises(ValidationError):
        evidence_fixture(provenance_status="UNVERIFIED")


def test_synthetic_geography_is_rejected() -> None:
    with pytest.raises(ValidationError):
        evidence_fixture(is_synthetic=True)


def test_expired_evidence_is_rejected() -> None:
    expired = evidence_fixture(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    with pytest.raises(ValueError, match="expired"):
        build_request(evidence=(expired,))


def test_future_publication_or_verification_is_rejected() -> None:
    future = datetime.now(UTC) + timedelta(minutes=1)
    published_in_future = evidence_fixture(published_at=future)
    with pytest.raises(ValueError, match="future"):
        build_request(evidence=(published_in_future,))


def test_duplicate_and_empty_evidence_sets_are_rejected() -> None:
    evidence = evidence_fixture()
    duplicate = evidence_fixture(dataset_id="dataset:roads:02")
    with pytest.raises(ValueError, match="duplicate"):
        build_request(evidence=(evidence, duplicate.model_copy(update={
            "evidence_ref": evidence.evidence_ref,
        })))
    with pytest.raises(ValueError, match="between 1 and 16"):
        build_request(evidence=())


def test_naive_as_of_timestamp_is_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        build_iroka_geo_request(
            request_id=uuid4(),
            correlation_id=uuid4(),
            actor_subject="staff-subject-opaque-01",
            policy_version="geo-policy-v1",
            intent="PLACE_SUMMARY",
            locale="en",
            evidence=(evidence_fixture(),),
            as_of=datetime(2026, 12, 2),
        )
