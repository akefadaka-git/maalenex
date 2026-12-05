"""PostgreSQL integration tests for A3.5 tenant RLS."""
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app.core.config import settings


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_GEO_RLS_INTEGRATION") != "1",
    reason="requires disposable PostGIS database with A3.5 migrations applied",
)


def _insert_tenant_fixture(connection, organization_id, vehicle_id, device_id, source_id, position_id):
    connection.execute(text("""
        INSERT INTO public.organizations (id, organization_type, display_name, status)
        VALUES (:org, 'operator', 'A3.5 synthetic tenant', 'active')
    """), {"org": organization_id})
    connection.execute(text("""
        INSERT INTO public.vehicles
            (id, organization_id, vehicle_reference, status, review_status)
        VALUES (:vehicle, :org, :reference, 'active', 'approved')
    """), {"vehicle": vehicle_id, "org": organization_id, "reference": str(vehicle_id)})
    connection.execute(text("""
        INSERT INTO geo.data_sources (
            id, organization_id, provider, source_name, license_identifier,
            license_name, attribution_text, source_srid, collected_at,
            verification_status, responsible_actor_type, responsible_actor_id,
            publication_eligible
        ) VALUES (
            :source, :org, 'A3.5 synthetic fixture', 'Synthetic fixture',
            'INTERNAL_TEST', 'Synthetic test only', 'No external data',
            4326, now(), 'unverified', 'test', 'a3.5-test', false
        )
    """), {"source": source_id, "org": organization_id})
    connection.execute(text("""
        INSERT INTO geo.devices (
            id, organization_id, device_identifier, credential_ciphertext,
            credential_version, status, last_sequence
        ) VALUES (
            :device, :org, :identifier, 'synthetic-ciphertext',
            1, 'active', 1
        )
    """), {"device": device_id, "org": organization_id, "identifier": str(device_id)})
    connection.execute(text("""
        INSERT INTO geo.vehicle_positions (
            id, organization_id, device_id, vehicle_id, source_id, sequence,
            recorded_at, received_at, geom, speed_kph, heading_degrees,
            accuracy_meters, is_synthetic
        ) VALUES (
            :position, :org, :device, :vehicle, :source, 1,
            now(), now(), ST_SetSRID(ST_MakePoint(37.0, 6.0), 4326),
            0, 0, 5, true
        )
    """), {
        "position": position_id, "org": organization_id, "device": device_id,
        "vehicle": vehicle_id, "source": source_id,
    })


def test_internal_reader_is_fail_closed_and_tenant_scoped():
    engine = create_engine(settings.database_url)
    org_a, org_b = uuid4(), uuid4()
    fixtures = []
    try:
        with engine.begin() as connection:
            for org in (org_a, org_b):
                values = (org, uuid4(), uuid4(), uuid4(), uuid4())
                _insert_tenant_fixture(connection, *values)
                fixtures.append(values)

        with engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE maalenex_geo_internal_reader"))
            assert connection.execute(text("""
                SELECT count(*) FROM geo_internal.vehicle_positions
            """)).scalar_one() == 0
            assert connection.execute(text("""
                SELECT count(*) FROM geo.vehicle_positions
            """)).scalar_one() == 0
            connection.execute(text("""
                SELECT pg_catalog.set_config(
                    'app.current_organization_id', 'not-a-uuid', true
                )
            """))
            assert connection.execute(text("""
                SELECT count(*) FROM geo_internal.vehicle_positions
            """)).scalar_one() == 0

        with engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE maalenex_geo_internal_reader"))
            connection.execute(text("""
                SELECT pg_catalog.set_config(
                    'app.current_organization_id', :org, true
                )
            """), {"org": str(org_a)})
            view_ids = set(connection.scalars(text("""
                SELECT id FROM geo_internal.vehicle_positions
            """)))
            raw_ids = set(connection.scalars(text("""
                SELECT id FROM geo.vehicle_positions
            """)))
            assert view_ids == {fixtures[0][4]}
            assert raw_ids == {fixtures[0][4]}
            assert fixtures[1][4] not in view_ids
    finally:
        engine.dispose()


def test_internal_reader_cannot_read_sensitive_device_or_quarantine_tables():
    engine = create_engine(settings.database_url)
    try:
        for relation in (
            "geo.devices", "geo.device_vehicle_assignments",
            "geo.legacy_tracking_quarantine",
        ):
            with engine.begin() as connection:
                connection.execute(text("SET LOCAL ROLE maalenex_geo_internal_reader"))
                with pytest.raises(Exception):
                    connection.execute(text(f"SELECT * FROM {relation} LIMIT 1"))
    finally:
        engine.dispose()

def test_tenant_manager_cannot_read_or_write_another_organizations_devices():
    engine = create_engine(settings.database_url)
    org_a, org_b = uuid4(), uuid4()
    fixtures = []
    try:
        with engine.begin() as connection:
            for org in (org_a, org_b):
                values = (org, uuid4(), uuid4(), uuid4(), uuid4())
                _insert_tenant_fixture(connection, *values)
                fixtures.append(values)

        with engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE maalenex_geo_tenant_manager"))
            connection.execute(text("""
                SELECT pg_catalog.set_config(
                    'app.current_organization_id', :org, true
                )
            """), {"org": str(org_a)})
            visible = set(connection.scalars(text("SELECT id FROM geo.devices")))
            assert visible == {fixtures[0][2]}
            assert fixtures[1][2] not in visible

        with pytest.raises(DBAPIError):
            with engine.begin() as connection:
                connection.execute(text("SET LOCAL ROLE maalenex_geo_tenant_manager"))
                connection.execute(text("""
                    SELECT pg_catalog.set_config(
                        'app.current_organization_id', :org, true
                    )
                """), {"org": str(org_a)})
                connection.execute(text("""
                    INSERT INTO geo.devices (
                        id, organization_id, device_identifier, credential_ciphertext,
                        credential_version, status, last_sequence
                    ) VALUES (
                        :device, :org_b, :identifier, 'synthetic-ciphertext',
                        1, 'active', 0
                    )
                """), {
                    "device": uuid4(), "org_b": org_b, "identifier": str(uuid4()),
                })
    finally:
        engine.dispose()


def test_catalog_manager_cannot_bind_tenant_location_to_other_tenant_source():
    engine = create_engine(settings.database_url)
    org_a, org_b = uuid4(), uuid4()
    fixtures = []
    try:
        with engine.begin() as connection:
            for org in (org_a, org_b):
                values = (org, uuid4(), uuid4(), uuid4(), uuid4())
                _insert_tenant_fixture(connection, *values)
                fixtures.append(values)

        with pytest.raises(DBAPIError):
            with engine.begin() as connection:
                connection.execute(text("SET LOCAL ROLE maalenex_geo_catalog_manager"))
                connection.execute(text("""
                    SELECT pg_catalog.set_config(
                        'app.current_organization_id', :org, true
                    )
                """), {"org": str(org_a)})
                connection.execute(text("""
                    INSERT INTO geo.locations (
                        id, organization_id, name, location_type, status,
                        source_id, publication_eligible
                    ) VALUES (
                        :location, :org_a, 'Cross-tenant source test',
                        'boarding_point', 'draft', :source_b, false
                    )
                """), {
                    "location": uuid4(), "org_a": org_a, "source_b": fixtures[1][3],
                })
    finally:
        engine.dispose()


def test_geo_audit_events_are_tenant_scoped_and_append_only():
    engine = create_engine(settings.database_url)
    org_a, org_b = uuid4(), uuid4()
    fixtures = []
    try:
        with engine.begin() as connection:
            for org in (org_a, org_b):
                values = (org, uuid4(), uuid4(), uuid4(), uuid4())
                _insert_tenant_fixture(connection, *values)
                fixtures.append(values)

        with engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE maalenex_geo_internal_reader"))
            connection.execute(text("""
                SELECT pg_catalog.set_config(
                    'app.current_organization_id', :org, true
                )
            """), {"org": str(org_a)})
            connection.execute(text("""
                SELECT geo_audit.record_access_event(
                    NULL, 'platform.tracking.read', 'read'
                )
            """))

        with engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE maalenex_geo_audit_reader"))
            connection.execute(text("""
                SELECT pg_catalog.set_config(
                    'app.current_organization_id', :org, true
                )
            """), {"org": str(org_a)})
            events = connection.execute(text("""
                SELECT id, organization_id, permission_code, action, outcome
                FROM geo_audit.events
            """)).all()
            assert len(events) == 1
            event_id = events[0][0]
            assert events[0][1] == org_a
            assert events[0][2:] == (
                "platform.tracking.read", "read", "authorized",
            )

        with engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE maalenex_geo_internal_reader"))
            with pytest.raises(Exception):
                connection.execute(text("SELECT * FROM geo_audit.events"))

        with pytest.raises(DBAPIError):
            with engine.begin() as connection:
                connection.execute(text("""
                    UPDATE geo_audit.events SET action = 'manage' WHERE id = :event_id
                """), {"event_id": event_id})
    finally:
        engine.dispose()


def test_rls_is_enabled_on_all_canonical_geo_tables():
    engine = create_engine(settings.database_url)
    expected = {
        "data_sources", "locations", "terminals", "routes", "route_stops",
        "route_versions", "boundaries", "roads", "devices",
        "device_vehicle_assignments", "vehicle_positions", "publications",
        "legacy_tracking_quarantine",
    }
    try:
        with engine.connect() as connection:
            enabled = set(connection.scalars(text("""
                SELECT c.relname
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'geo'
                  AND c.relkind = 'r'
                  AND c.relrowsecurity
            """)))
        assert expected <= enabled
        with engine.connect() as connection:
            audit_enabled = connection.scalar(text("""
                SELECT c.relrowsecurity
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'geo_audit' AND c.relname = 'events'
            """))
        assert audit_enabled is True
    finally:
        engine.dispose()


def _insert_active_assignment(connection, organization_id, device_id, vehicle_id):
    connection.execute(text("""
        INSERT INTO geo.device_vehicle_assignments (
            id, organization_id, device_id, vehicle_id, assigned_at
        ) VALUES (:id, :org, :device, :vehicle, now())
    """), {
        "id": uuid4(),
        "org": organization_id,
        "device": device_id,
        "vehicle": vehicle_id,
    })


def test_device_reader_is_tenant_scoped_and_cannot_read_device_secrets_or_write():
    engine = create_engine(settings.database_url)
    org_a, org_b = uuid4(), uuid4()
    fixtures = []
    try:
        with engine.begin() as connection:
            for org in (org_a, org_b):
                values = (org, uuid4(), uuid4(), uuid4(), uuid4())
                _insert_tenant_fixture(connection, *values)
                fixtures.append(values)

        with engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE maalenex_geo_device_reader"))
            connection.execute(text("""
                SELECT pg_catalog.set_config(
                    'app.current_organization_id', :org, true
                )
            """), {"org": str(org_a)})
            visible = set(connection.scalars(text("SELECT id FROM geo.devices")))
            assert visible == {fixtures[0][2]}
            assert fixtures[1][2] not in visible
            position_ids = set(connection.scalars(text("""
                SELECT id FROM geo_internal.vehicle_positions
            """)))
            assert position_ids == {fixtures[0][4]}
        with pytest.raises(DBAPIError):
            with engine.begin() as connection:
                connection.execute(text("SET LOCAL ROLE maalenex_geo_device_reader"))
                connection.execute(text("""
                    SELECT pg_catalog.set_config(
                        'app.current_organization_id', :org, true
                    )
                """), {"org": str(org_a)})
                connection.execute(text("SELECT credential_ciphertext FROM geo.devices"))
        with pytest.raises(DBAPIError):
            with engine.begin() as connection:
                connection.execute(text("SET LOCAL ROLE maalenex_geo_device_reader"))
                connection.execute(text("""
                    SELECT pg_catalog.set_config(
                        'app.current_organization_id', :org, true
                    )
                """), {"org": str(org_a)})
                connection.execute(text("""
                    UPDATE geo.devices SET status = 'suspended'
                    WHERE id = :device
                """), {"device": fixtures[0][2]})
    finally:
        engine.dispose()


def test_telemetry_ingester_is_tenant_scoped_and_has_append_only_column_limited_access():
    engine = create_engine(settings.database_url)
    org_a, org_b = uuid4(), uuid4()
    fixtures = []
    try:
        with engine.begin() as connection:
            for org in (org_a, org_b):
                values = (org, uuid4(), uuid4(), uuid4(), uuid4())
                _insert_tenant_fixture(connection, *values)
                _insert_active_assignment(connection, org, values[2], values[1])
                fixtures.append(values)

        with engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE maalenex_geo_telemetry_ingester"))
            connection.execute(text("""
                SELECT pg_catalog.set_config(
                    'app.current_organization_id', :org, true
                )
            """), {"org": str(org_a)})
            visible = set(connection.scalars(text("SELECT id FROM geo.devices")))
            assert visible == {fixtures[0][2]}
            assignment_vehicle = connection.scalar(text("""
                SELECT geo.resolve_active_device_vehicle(:device, :org)
            """), {"device": fixtures[0][2], "org": org_a})
            assert assignment_vehicle == fixtures[0][1]
            assert connection.execute(text("""
                UPDATE geo.devices SET last_sequence = 2, last_seen_at = now()
                WHERE id = :device
            """), {"device": fixtures[0][2]}).rowcount == 1
            connection.execute(text("""
                INSERT INTO geo.vehicle_positions (
                    id, organization_id, device_id, vehicle_id, source_id, sequence,
                    recorded_at, received_at, geom, speed_kph, heading_degrees,
                    accuracy_meters, is_synthetic
                ) VALUES (
                    :position, :org, :device, :vehicle, :source, 2,
                    now(), now(), ST_SetSRID(ST_MakePoint(37.1, 6.1), 4326),
                    12, 90, 5, true
                )
            """), {
                "position": uuid4(), "org": org_a, "device": fixtures[0][2],
                "vehicle": fixtures[0][1], "source": fixtures[0][3],
            })
            assert connection.scalar(text("""
                SELECT count(device_id) FROM geo.vehicle_positions
                WHERE device_id = :device
            """), {"device": fixtures[0][2]}) == 2
            assert connection.scalar(text("""
                SELECT count(id) FROM geo.devices WHERE id = :other_device
            """), {"other_device": fixtures[1][2]}) == 0
        with pytest.raises(DBAPIError):
            with engine.begin() as connection:
                connection.execute(text("SET LOCAL ROLE maalenex_geo_telemetry_ingester"))
                connection.execute(text("""
                    SELECT pg_catalog.set_config(
                        'app.current_organization_id', :org, true
                    )
                """), {"org": str(org_a)})
                connection.execute(text("SELECT vehicle_id FROM geo.device_vehicle_assignments"))

        with pytest.raises(DBAPIError):
            with engine.begin() as connection:
                connection.execute(text("SET LOCAL ROLE maalenex_geo_telemetry_ingester"))
                connection.execute(text("""
                    SELECT pg_catalog.set_config(
                        'app.current_organization_id', :org, true
                    )
                """), {"org": str(org_a)})
                connection.execute(text("""
                    UPDATE geo.devices SET status = 'suspended'
                    WHERE id = :device
                """), {"device": fixtures[0][2]})

        for statement, parameters in (
            ("SELECT geom FROM geo.vehicle_positions", {}),
            ("""
                UPDATE geo.vehicle_positions SET is_synthetic = false
                WHERE device_id = :device
            """, {"device": fixtures[0][2]}),
            ("""
                DELETE FROM geo.vehicle_positions WHERE device_id = :device
            """, {"device": fixtures[0][2]}),
        ):
            with pytest.raises(DBAPIError):
                with engine.begin() as connection:
                    connection.execute(text("SET LOCAL ROLE maalenex_geo_telemetry_ingester"))
                    connection.execute(text("""
                        SELECT pg_catalog.set_config(
                            'app.current_organization_id', :org, true
                        )
                    """), {"org": str(org_a)})
                    connection.execute(text(statement), parameters)

        with pytest.raises(DBAPIError):
            with engine.begin() as connection:
                connection.execute(text("SET LOCAL ROLE maalenex_geo_telemetry_ingester"))
                connection.execute(text("""
                    SELECT pg_catalog.set_config(
                        'app.current_organization_id', :org, true
                    )
                """), {"org": str(org_a)})
                connection.execute(text("""
                    INSERT INTO geo.vehicle_positions (
                        id, organization_id, device_id, vehicle_id, source_id, sequence,
                        recorded_at, received_at, geom, speed_kph, heading_degrees,
                        accuracy_meters, is_synthetic
                    ) VALUES (
                        :position, :org_b, :device_b, :vehicle_b, :source_b, 2,
                        now(), now(), ST_SetSRID(ST_MakePoint(37.2, 6.2), 4326),
                        12, 90, 5, true
                    )
                """), {
                    "position": uuid4(), "org_b": org_b, "device_b": fixtures[1][2],
                    "vehicle_b": fixtures[1][1], "source_b": fixtures[1][3],
                })

        with pytest.raises(DBAPIError):
            with engine.begin() as connection:
                connection.execute(text("SET LOCAL ROLE maalenex_geo_telemetry_ingester"))
                connection.execute(text("""
                    SELECT pg_catalog.set_config(
                        'app.current_organization_id', :org, true
                    )
                """), {"org": str(org_a)})
                connection.execute(text("""
                    INSERT INTO geo.vehicle_positions (
                        id, organization_id, device_id, vehicle_id, source_id, sequence,
                        recorded_at, received_at, geom, speed_kph, heading_degrees,
                        accuracy_meters, is_synthetic
                    ) VALUES (
                        :position, :org, :device, :vehicle, :source, 99,
                        now(), now(), ST_SetSRID(ST_MakePoint(37.3, 6.3), 4326),
                        12, 90, 5, false
                    )
                """), {
                    "position": uuid4(), "org": org_a, "device": fixtures[0][2],
                    "vehicle": fixtures[0][1], "source": fixtures[0][3],
                })

    finally:
        engine.dispose()


def test_device_tenant_resolver_returns_only_device_and_organization_ids():
    engine = create_engine(settings.database_url)
    organization_id, vehicle_id, device_id, source_id, position_id = (
        uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
    )
    try:
        with engine.begin() as connection:
            _insert_tenant_fixture(
                connection, organization_id, vehicle_id, device_id, source_id, position_id
            )
        with engine.connect() as connection:
            resolved = connection.execute(text("""
                SELECT device_id, organization_id
                FROM geo.resolve_device_tenant(:identifier)
            """), {"identifier": str(device_id)}).one()
            assert resolved == (device_id, organization_id)
    finally:
        engine.dispose()


def test_mitp_database_capabilities_are_nonlogin_noninherit_and_set_only():
    engine = create_engine(settings.database_url)
    expected = {
        "maalenex_geo_device_reader",
        "maalenex_geo_telemetry_ingester",
    }
    try:
        with engine.connect() as connection:
            roles = connection.execute(text("""
                SELECT rolname, rolcanlogin, rolsuper, rolbypassrls, rolinherit
                FROM pg_roles
                WHERE rolname IN (
                    'maalenex_geo_device_reader',
                    'maalenex_geo_telemetry_ingester'
                )
            """)).mappings().all()
            assert {row["rolname"] for row in roles} == expected
            assert all(
                not row["rolcanlogin"] and not row["rolsuper"] and not row["rolbypassrls"] and not row["rolinherit"]
                for row in roles
            )
            memberships = connection.execute(text("""
                SELECT granted.rolname, membership.inherit_option, membership.set_option
                FROM pg_auth_members AS membership
                JOIN pg_roles AS granted ON granted.oid = membership.roleid
                WHERE membership.member = (SELECT oid FROM pg_roles WHERE rolname = current_user)
                  AND granted.rolname IN (
                    'maalenex_geo_device_reader',
                    'maalenex_geo_telemetry_ingester'
                  )
            """)).mappings().all()
            assert {row["rolname"] for row in memberships} == expected
            assert all(not row["inherit_option"] and row["set_option"] for row in memberships)
    finally:
        engine.dispose()


def test_telemetry_resolver_rejects_inactive_or_unapproved_vehicle():
    engine = create_engine(settings.database_url)
    organization_id, vehicle_id, device_id, source_id, position_id = (
        uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
    )
    try:
        with engine.begin() as connection:
            _insert_tenant_fixture(
                connection, organization_id, vehicle_id, device_id, source_id, position_id
            )
            _insert_active_assignment(connection, organization_id, device_id, vehicle_id)
            connection.execute(text("""
                UPDATE public.vehicles SET review_status = 'pending'
                WHERE id = :vehicle AND organization_id = :org
            """), {"vehicle": vehicle_id, "org": organization_id})

        with engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE maalenex_geo_telemetry_ingester"))
            connection.execute(text("""
                SELECT pg_catalog.set_config(
                    'app.current_organization_id', :org, true
                )
            """), {"org": str(organization_id)})
            resolved = connection.scalar(text("""
                SELECT geo.resolve_active_device_vehicle(:device, :org)
            """), {"device": device_id, "org": organization_id})
            assert resolved is None
    finally:
        engine.dispose()
