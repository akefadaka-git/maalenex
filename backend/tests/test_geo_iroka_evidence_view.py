"""PostgreSQL integration checks for the public IROKA evidence view."""
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text

from app.core.config import settings

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_GEO_IROKA_EVIDENCE_INTEGRATION") != "1",
    reason="requires disposable PostGIS database after 0025 migration",
)


def _published_location(connection, *, synthetic=False, expires_in_days=5, evidence=True):
    source_id, location_id = uuid4(), uuid4()
    connection.execute(text("""
        INSERT INTO geo.data_sources (
            id, provider, source_name, license_identifier, license_name,
            attribution_text, source_srid, collected_at, verification_status,
            verified_at, license_review_status, license_reviewed_at,
            license_reviewed_by, source_method, evidence_reference,
            responsible_actor_type, responsible_actor_id, publication_eligible,
            is_synthetic
        ) VALUES (
            :source, 'A3.9 integration', 'Reviewed public dataset',
            'ODbL-1.0', 'Open Database License', 'Attribution required',
            4326, now(), 'verified', now(), 'approved', now(),
            'a3.9-reviewer', 'field_survey', 'review-record-001',
            'test', 'a3.9-ci', true, :synthetic
        )
    """), {"source": source_id, "synthetic": synthetic})
    if evidence:
        connection.execute(text("""
            INSERT INTO geo.source_evidence (
                source_id, evidence_type, evidence_uri, evidence_note
            ) VALUES (:source, 'license_document',
                      'https://example.invalid/license-record', 'CI-only evidence')
        """), {"source": source_id})
    connection.execute(text("""
        INSERT INTO geo.locations (
            id, name, location_type, status, geom, source_id, publication_eligible
        ) VALUES (
            :location, 'A39 public evidence fixture', 'boarding_point', 'published',
            ST_SetSRID(ST_MakePoint(36.7, 5.7), 4326), :source, true
        )
    """), {"location": location_id, "source": source_id})
    connection.execute(text("""
        INSERT INTO geo.publications (
            entity_type, entity_id, source_id, status, published_at, expires_at
        ) VALUES (
            'location', :location, :source, 'published',
            now() + make_interval(days => LEAST(:days - 1, 0)),
            now() + make_interval(days => :days)
        )
    """), {"location": location_id, "source": source_id, "days": expires_in_days})
    return location_id


def test_public_evidence_view_exposes_only_reviewed_non_synthetic_unexpired_rows():
    engine = create_engine(settings.database_url)
    expected_id = uuid4()
    expired_id = uuid4()
    try:
        with engine.begin() as connection:
            expected_id = _published_location(connection)
            _published_location(connection, synthetic=True)
            _published_location(connection, evidence=False)
            expired_id = _published_location(connection, expires_in_days=-1)

        with engine.connect() as connection:
            rows = connection.execute(text("""
                SELECT evidence_ref, dataset_id, license_id, geometry_type,
                       publication_status, provenance_status, classification,
                       is_synthetic, published_at, verified_at, expires_at
                FROM geo_public.iroka_evidence
                WHERE evidence_ref LIKE :ref
            """), {"ref": f"geo:location:{expected_id}:%"}).mappings().all()
            assert len(rows) == 1
            row = rows[0]
            assert row["geometry_type"] == "POINT"
            assert row["publication_status"] == "PUBLISHED"
            assert row["provenance_status"] == "VERIFIED"
            assert row["classification"] == "PUBLIC"
            assert row["is_synthetic"] is False
            assert row["expires_at"] > row["published_at"]

            expired_rows = connection.execute(text("""
                SELECT evidence_ref FROM geo_public.iroka_evidence
                WHERE evidence_ref LIKE :ref
            """), {"ref": f"geo:location:{expired_id}:%"}).all()
            assert expired_rows == []

            columns = {
                item[0] for item in connection.execute(text("""
                    SELECT column_name FROM information_schema.columns
                    WHERE table_schema = 'geo_public' AND table_name = 'iroka_evidence'
                """)).all()
            }
            assert columns == {
                "evidence_ref", "dataset_id", "license_id", "geometry_type",
                "publication_status", "provenance_status", "classification",
                "is_synthetic", "published_at", "verified_at", "expires_at",
            }
            assert connection.execute(text("""
                SELECT has_table_privilege(
                    'maalenex_geo_public_reader', 'geo_public.iroka_evidence', 'SELECT'
                )
            """)).scalar_one()
            assert not connection.execute(text("""
                SELECT has_table_privilege(
                    'maalenex_geo_public_reader', 'geo.source_evidence', 'SELECT'
                )
            """)).scalar_one()
    finally:
        engine.dispose()
