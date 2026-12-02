"""Compatibility tests for the canonical Maps evidence row and IROKA v1.0 boundary."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.integrations.iroka_geo import (
    PublishedGeoEvidence,
    build_iroka_geo_request,
)


def maps_provider_record():
    now = datetime.now(UTC)
    # Exact column names and scalar types returned by geo_public.iroka_evidence.
    return {
        "evidence_ref": "geo:route:00000000-0000-4000-8000-000000000001:1",
        "dataset_id": "00000000-0000-4000-8000-000000000002",
        "license_id": "ODbL-1.0",
        "geometry_type": "LINESTRING",
        "publication_status": "PUBLISHED",
        "provenance_status": "VERIFIED",
        "classification": "PUBLIC",
        "is_synthetic": False,
        "published_at": now - timedelta(days=1),
        "verified_at": now - timedelta(hours=1),
        "expires_at": now + timedelta(days=1),
    }


def test_maps_public_view_row_validates_against_iroka_evidence_model_exactly():
    record = maps_provider_record()
    evidence = PublishedGeoEvidence.model_validate(record)

    assert set(record) == set(PublishedGeoEvidence.model_fields)
    assert evidence.model_dump() == record
    assert evidence.classification == "PUBLIC"
    assert evidence.is_synthetic is False


def test_maps_evidence_builds_the_exact_iroka_v1_authorization_envelope():
    evidence = PublishedGeoEvidence.model_validate(maps_provider_record())
    request = build_iroka_geo_request(
        request_id=uuid4(),
        correlation_id=uuid4(),
        actor_subject="authenticated-staff-subject",
        policy_version="geo-public-policy-v1",
        intent="ROUTE_DISCOVERY",
        locale="am",
        evidence=(evidence,),
        as_of=datetime.now(UTC),
    )

    assert request.contract_id == "MN-IROKA-IFACE-001"
    assert request.contract_version == "1.0.0"
    assert request.tenant_id is None
    assert request.capability == "geo.intelligence.recommend"
    assert request.resource == "geography:public"
    assert request.data_classification == "INTERNAL"
    assert request.context["geo_evidence_classification"] == "PUBLIC"
    assert request.context["evidence_refs"] == evidence.evidence_ref
    assert request.context["dataset_ids"] == evidence.dataset_id
    assert request.context["license_ids"] == evidence.license_id
    assert request.context["geometry_types"] == "LINESTRING"
    assert request.context["private_tracking_included"] is False
    assert request.context["synthetic_data_included"] is False
    assert "latitude" not in request.context
    assert "longitude" not in request.context


def test_maps_provider_cannot_send_unapproved_or_expired_evidence_to_iroka():
    record = maps_provider_record()
    record["publication_status"] = "REVOKED"
    try:
        PublishedGeoEvidence.model_validate(record)
        raise AssertionError("revoked publication unexpectedly validated")
    except ValueError:
        pass

    expired = maps_provider_record()
    expired["expires_at"] = datetime.now(UTC) - timedelta(seconds=1)
    item = PublishedGeoEvidence.model_validate(expired)
    try:
        build_iroka_geo_request(
            request_id=uuid4(),
            correlation_id=uuid4(),
            actor_subject="authenticated-staff-subject",
            policy_version="geo-public-policy-v1",
            intent="PLACE_SUMMARY",
            locale="en",
            evidence=(item,),
            as_of=datetime.now(UTC),
        )
        raise AssertionError("expired evidence unexpectedly entered the IROKA request")
    except ValueError:
        pass
