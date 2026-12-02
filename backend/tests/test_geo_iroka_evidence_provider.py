from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.domains.geo.iroka_evidence import (
    PublicIrokaEvidenceRecord,
    read_public_iroka_evidence,
)


def row(**overrides):
    now = datetime.now(UTC)
    values = {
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
    values.update(overrides)
    return values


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


def test_provider_maps_canonical_public_view_rows_to_exact_evidence_shape():
    session = FakeSession([row()])
    result = read_public_iroka_evidence(session, as_of=datetime.now(UTC))

    assert len(result) == 1
    assert isinstance(result[0], PublicIrokaEvidenceRecord)
    assert set(result[0].model_dump()) == {
        "evidence_ref", "dataset_id", "license_id", "geometry_type",
        "publication_status", "provenance_status", "classification",
        "is_synthetic", "published_at", "verified_at", "expires_at",
    }
    assert "geo_public.iroka_evidence" in session.statement
    assert "expires_at > :as_of" in session.statement
    assert "geo.vehicle_positions" not in session.statement
    assert "organization_id" not in session.statement
    assert session.parameters["limit"] == 16


def test_provider_caps_result_size_and_rejects_naive_time():
    session = FakeSession([])
    with pytest.raises(ValueError, match="between 1 and 16"):
        read_public_iroka_evidence(session, as_of=datetime.now(UTC), limit=17)
    with pytest.raises(ValueError, match="timezone-aware"):
        read_public_iroka_evidence(session, as_of=datetime(2026, 12, 2))


def test_provider_rejects_malformed_or_non_public_view_rows():
    for changes in (
        {"classification": "INTERNAL"},
        {"publication_status": "REVOKED"},
        {"provenance_status": "UNVERIFIED"},
        {"is_synthetic": True},
        {"geometry_type": "GEOMETRYCOLLECTION"},
    ):
        session = FakeSession([row(**changes)])
        with pytest.raises(ValidationError):
            read_public_iroka_evidence(session, as_of=datetime.now(UTC))


def test_provider_returns_empty_tuple_when_no_current_public_evidence():
    assert read_public_iroka_evidence(
        FakeSession([]), as_of=datetime.now(UTC)
    ) == ()
