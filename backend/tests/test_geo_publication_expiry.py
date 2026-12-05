"""PostGIS integration tests for expiry, revocation and public attribution."""
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text

from app.core.config import settings

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_GEO_PUBLICATION_EXPIRY_INTEGRATION") != "1",
    reason="requires disposable PostGIS database after 0029 publication migration",
)


def _source(connection, source_name):
    source_id = uuid4()
    connection.execute(text("""
        INSERT INTO geo.data_sources (
            id, provider, source_name, source_uri, source_version,
            license_identifier, license_name, license_uri, attribution_text,
            source_srid, collected_at, verified_at, verification_status,
            responsible_actor_type, responsible_actor_id, publication_eligible,
            license_review_status, license_reviewed_at, license_reviewed_by
        ) VALUES (
            :id, 'A3.4 synthetic', :name, 'https://example.invalid/dataset',
            '2026-test', 'TEST-LICENSE', 'Synthetic test terms',
            'https://example.invalid/license', 'Synthetic attribution only',
            4326, now(), now(), 'verified', 'test', 'a3.4-ci',
            true, 'approved', now(), 'a3.4-ci-reviewer'
        )
    """), {"id": source_id, "name": source_name})
    return source_id


def _published_location(connection, source_id, name, *, expiry, status="published"):
    location_id = uuid4()
    connection.execute(text("""
        INSERT INTO geo.locations (
            id, name, location_type, status, geom, source_id, publication_eligible
        ) VALUES (
            :id, :name, 'boarding_point', 'published',
            ST_SetSRID(ST_MakePoint(37.0, 6.0), 4326), :source, true
        )
    """), {"id": location_id, "name": name, "source": source_id})
    connection.execute(text("""
        INSERT INTO geo.publications (
            entity_type, entity_id, source_id, status, published_at,
            revoked_at, expires_at
        ) VALUES (
            'location', :entity, :source, :status, now() - interval '2 days',
            CASE WHEN :revoked THEN now() ELSE NULL END,
            CASE WHEN :expiry = 'expired' THEN now() - interval '1 day'
                 ELSE now() + interval '1 day' END
        )
    """), {
        "entity": location_id,
        "source": source_id,
        "status": status,
        "revoked": status == "revoked",
        "expiry": expiry,
    })
    return location_id


def test_all_public_spatial_views_filter_expired_publications():
    engine = create_engine(settings.database_url)
    try:
        with engine.connect() as connection:
            definitions = dict(connection.execute(text("""
                SELECT table_name, view_definition
                FROM information_schema.views
                WHERE table_schema = 'geo_public'
                  AND table_name IN (
                    'locations', 'terminals', 'routes', 'route_stops',
                    'boundaries', 'roads'
                  )
            """)).all())
        assert set(definitions) == {
            "locations", "terminals", "routes", "route_stops", "boundaries", "roads"
        }
        for definition in definitions.values():
            normalized = definition.lower().replace(" ", "")
            assert "expires_at" in normalized
            assert "now()" in normalized
    finally:
        engine.dispose()


def test_expired_and_revoked_features_are_hidden_and_not_attributed():
    engine = create_engine(settings.database_url)
    expired_source_name = "Expired synthetic source"
    revoked_source_name = "Revoked synthetic source"
    active_source_name = "Active synthetic source"
    try:
        with engine.begin() as connection:
            expired_source = _source(connection, expired_source_name)
            revoked_source = _source(connection, revoked_source_name)
            active_source = _source(connection, active_source_name)

            expired_id = _published_location(
                connection, expired_source, "EXPIRED-DO-NOT-SHOW",
                expiry="expired",
            )
            revoked_id = _published_location(
                connection, revoked_source, "REVOKED-DO-NOT-SHOW",
                expiry="valid", status="revoked",
            )
            active_id = _published_location(
                connection, active_source, "Current published location",
                expiry="valid",
            )

        with engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE maalenex_geo_public_reader"))
            visible_ids = set(connection.scalars(text("SELECT id FROM geo_public.locations")))
            assert active_id in visible_ids
            assert expired_id not in visible_ids
            assert revoked_id not in visible_ids

            attributions = set(connection.scalars(text("""
                SELECT source_name FROM geo_public.source_attributions
            """)))
            assert active_source_name in attributions
            assert expired_source_name not in attributions
            assert revoked_source_name not in attributions
    finally:
        engine.dispose()
