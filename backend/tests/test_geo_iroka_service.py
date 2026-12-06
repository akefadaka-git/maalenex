from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.domains.geo.iroka_service import (
    GeoEvidenceUnavailableError,
    build_public_geo_iroka_request,
)


class FakeResult:
    def __init__(self, values):
        self.values = values

    def mappings(self):
        return self

    def all(self):
        return self.values


class FakeSession:
    def __init__(self, values):
        self.values = values
        self.statement = None
        self.parameters = None

    def execute(self, statement, parameters):
        self.statement = str(statement)
        self.parameters = parameters
        return FakeResult(self.values)


def public_row():
    now = datetime.now(UTC)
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


def test_service_composes_only_public_view_evidence_into_iroka_request():
    session = FakeSession([public_row()])
    request = build_public_geo_iroka_request(
        session,
        request_id=uuid4(),
        correlation_id=uuid4(),
        actor_subject="authenticated-staff-subject",
        policy_version="geo-public-policy-v1",
        intent="ROUTE_DISCOVERY",
        locale="am",
        as_of=datetime.now(UTC),
    )

    assert request.contract_id == "MN-IROKA-IFACE-001"
    assert request.capability == "geo.intelligence.recommend"
    assert request.tenant_id is None
    assert request.context["geo_scope"] == "public_published"
    assert request.context["evidence_count"] == 1
    assert request.context["private_tracking_included"] is False
    assert request.context["synthetic_data_included"] is False
    assert "geo_public.iroka_evidence" in session.statement
    assert "geo.vehicle_positions" not in session.statement
    assert "latitude" not in request.context
    assert "longitude" not in request.context


def test_service_fails_closed_when_no_eligible_public_evidence_exists():
    with pytest.raises(GeoEvidenceUnavailableError, match="no current"):
        build_public_geo_iroka_request(
            FakeSession([]),
            request_id=uuid4(),
            correlation_id=uuid4(),
            actor_subject="authenticated-staff-subject",
            policy_version="geo-public-policy-v1",
            intent="PLACE_SUMMARY",
            locale="en",
            as_of=datetime.now(UTC),
        )
