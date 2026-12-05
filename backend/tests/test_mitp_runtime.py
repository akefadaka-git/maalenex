"""PostGIS integration tests for canonical MITP device ingestion."""
import json
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from pydantic import SecretStr

from app.core.config import settings
from app.domains.geo.mitp_runtime import (
    TelemetryPayload,
    TelemetryRejected,
    encrypt_credential,
    ingest_telemetry,
    sign_telemetry,
)


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_GEO_RLS_INTEGRATION") != "1",
    reason="requires disposable PostGIS database with canonical MITP migrations applied",
)


def _create_fixture(engine, raw_credential: str, encryption_key: str):
    organization_id, vehicle_id, device_id, source_id, assignment_id = (
        uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
    )
    device_identifier = f"SIM-{device_id.hex}"
    with engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO public.organizations (id, organization_type, display_name, status)
            VALUES (:id, 'operator', 'MITP runtime test tenant', 'active')
        """), {"id": organization_id})
        connection.execute(text("""
            INSERT INTO public.vehicles
                (id, organization_id, vehicle_reference, status, review_status)
            VALUES (:id, :org, :reference, 'active', 'approved')
        """), {
            "id": vehicle_id,
            "org": organization_id,
            "reference": f"MITP-{vehicle_id.hex[:12]}",
        })
        connection.execute(text("""
            INSERT INTO geo.data_sources (
                id, organization_id, provider, source_name, source_version,
                license_identifier, license_name, attribution_text, source_srid,
                collected_at, verification_status, responsible_actor_type,
                responsible_actor_id, publication_eligible
            ) VALUES (
                :id, :org, 'MaaleNex MITP',
                'Internal vehicle telemetry (runtime)', 'a3.3',
                'INTERNAL_OPERATIONAL_DATA',
                'Internal operational data; no third-party map license asserted',
                'Internal MITP test telemetry; not approved for public publication',
                4326, now(), 'unverified', 'system', 'runtime:mitp', false
            )
        """), {"id": source_id, "org": organization_id})
        connection.execute(text("""
            INSERT INTO geo.devices (
                id, organization_id, device_identifier, credential_ciphertext,
                credential_version, status, last_sequence
            ) VALUES (
                :id, :org, :identifier, :ciphertext, 1, 'active', 0
            )
        """), {
            "id": device_id,
            "org": organization_id,
            "identifier": device_identifier,
            "ciphertext": encrypt_credential(raw_credential, encryption_key),
        })
        connection.execute(text("""
            INSERT INTO geo.device_vehicle_assignments (
                id, organization_id, device_id, vehicle_id, assigned_at
            ) VALUES (:id, :org, :device, :vehicle, now())
        """), {
            "id": assignment_id,
            "org": organization_id,
            "device": device_id,
            "vehicle": vehicle_id,
        })
    return organization_id, vehicle_id, device_id, source_id, device_identifier


def _payload(now: datetime, sequence: int = 1, synthetic: bool = True) -> TelemetryPayload:
    return TelemetryPayload(
        sequence=sequence,
        recorded_at=now,
        latitude=6.0,
        longitude=37.0,
        speed_kph=24.5,
        heading_degrees=90.0,
        accuracy_meters=8.0,
        synthetic=synthetic,
    )


def _body(payload: TelemetryPayload) -> bytes:
    return json.dumps(
        payload.model_dump(mode="json"),
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def test_canonical_ingestion_authenticates_appends_and_enforces_replay_and_rate_limits(monkeypatch):
    engine = create_engine(settings.database_url)
    key = Fernet.generate_key().decode("ascii")
    raw_credential = "synthetic-mitp-device-credential-" + ("x" * 40)
    monkeypatch.setattr(settings, "mitp_device_encryption_key", SecretStr(key))
    now = datetime.now(UTC).replace(microsecond=0)
    request_timestamp = str(int(now.timestamp()))
    organization_id = vehicle_id = device_id = source_id = None

    try:
        organization_id, vehicle_id, device_id, source_id, device_identifier = _create_fixture(
            engine, raw_credential, key
        )
        payload = _payload(now)
        body = _body(payload)
        signature = sign_telemetry(raw_credential, request_timestamp, body)

        with Session(engine) as db:
            with pytest.raises(TelemetryRejected, match="invalid_device_signature"):
                ingest_telemetry(
                    db,
                    device_identifier=device_identifier,
                    request_timestamp=request_timestamp,
                    request_body=body,
                    signature="0" * 64,
                    payload=payload,
                    now=now,
                )
            db.rollback()

        with Session(engine) as db:
            accepted = ingest_telemetry(
                db,
                device_identifier=device_identifier,
                request_timestamp=request_timestamp,
                request_body=body,
                signature=signature,
                payload=payload,
                now=now,
            )
            db.commit()
        assert accepted["sequence"] == 1
        assert accepted["vehicle_id"] == vehicle_id
        assert accepted["is_synthetic"] is True

        with Session(engine) as db:
            with pytest.raises(TelemetryRejected, match="sequence_replayed_or_out_of_order"):
                ingest_telemetry(
                    db,
                    device_identifier=device_identifier,
                    request_timestamp=request_timestamp,
                    request_body=body,
                    signature=signature,
                    payload=payload,
                    now=now,
                )
            db.rollback()

        # Fill the one-minute window with 119 more fixes; the next valid
        # sequence must be rejected before a 121st position can be appended.
        with engine.begin() as connection:
            connection.execute(text("""
                INSERT INTO geo.vehicle_positions (
                    id, organization_id, device_id, vehicle_id, source_id, sequence,
                    recorded_at, received_at, geom, speed_kph, heading_degrees,
                    accuracy_meters, is_synthetic
                )
                SELECT gen_random_uuid(), :org, :device, :vehicle, :source, n,
                       :recorded_at, :received_at,
                       ST_SetSRID(ST_MakePoint(37.0, 6.0), 4326),
                       24.5, 90, 8, true
                FROM generate_series(2, 120) AS n
            """), {
                "org": organization_id,
                "device": device_id,
                "vehicle": vehicle_id,
                "source": source_id,
                "recorded_at": now,
                "received_at": now,
            })
            connection.execute(text("""
                UPDATE geo.devices SET last_sequence = 120
                WHERE id = :device AND organization_id = :org
            """), {"device": device_id, "org": organization_id})

        rate_limited_payload = _payload(now, sequence=121)
        rate_limited_body = _body(rate_limited_payload)
        rate_limited_signature = sign_telemetry(
            raw_credential, request_timestamp, rate_limited_body
        )
        with Session(engine) as db:
            with pytest.raises(TelemetryRejected, match="device_rate_limit_exceeded"):
                ingest_telemetry(
                    db,
                    device_identifier=device_identifier,
                    request_timestamp=request_timestamp,
                    request_body=rate_limited_body,
                    signature=rate_limited_signature,
                    payload=rate_limited_payload,
                    now=now,
                )
            db.rollback()

        with engine.connect() as connection:
            count = connection.scalar(text("""
                SELECT count(*) FROM geo.vehicle_positions
                WHERE organization_id = :org AND device_id = :device
            """), {"org": organization_id, "device": device_id})
            assert count == 120
            audit_count = connection.scalar(text("""
                SELECT count(*) FROM public.audit_events
                WHERE organization_id = :org
                  AND event_type = 'mitp.telemetry.accepted'
                  AND resource_id = :position_id
            """), {"org": organization_id, "position_id": str(accepted["id"])})
            assert audit_count == 1
    finally:
        if organization_id is not None:
            with engine.begin() as connection:
                connection.execute(text("""
                    DELETE FROM public.audit_events WHERE organization_id = :org
                """), {"org": organization_id})
                connection.execute(text("""
                    DELETE FROM geo.vehicle_positions WHERE organization_id = :org
                """), {"org": organization_id})
                connection.execute(text("""
                    DELETE FROM geo.device_vehicle_assignments WHERE organization_id = :org
                """), {"org": organization_id})
                connection.execute(text("""
                    DELETE FROM geo.devices WHERE organization_id = :org
                """), {"org": organization_id})
                connection.execute(text("""
                    DELETE FROM geo.data_sources WHERE organization_id = :org
                """), {"org": organization_id})
                connection.execute(text("""
                    DELETE FROM public.vehicles WHERE organization_id = :org
                """), {"org": organization_id})
                connection.execute(text("""
                    DELETE FROM public.organizations WHERE id = :org
                """), {"org": organization_id})
        engine.dispose()


def test_ingestion_rejects_stale_timestamps_and_non_synthetic_fixes(monkeypatch):
    engine = create_engine(settings.database_url)
    key = Fernet.generate_key().decode("ascii")
    raw_credential = "synthetic-mitp-device-credential-" + ("y" * 40)
    monkeypatch.setattr(settings, "mitp_device_encryption_key", SecretStr(key))
    now = datetime.now(UTC).replace(microsecond=0)
    organization_id = None
    try:
        organization_id, vehicle_id, device_id, source_id, device_identifier = _create_fixture(
            engine, raw_credential, key
        )
        payload = _payload(now)
        body = _body(payload)
        stale_timestamp = str(int((now - timedelta(seconds=301)).timestamp()))
        signature = sign_telemetry(raw_credential, stale_timestamp, body)
        with Session(engine) as db:
            with pytest.raises(TelemetryRejected, match="request_timestamp_outside_window"):
                ingest_telemetry(
                    db,
                    device_identifier=device_identifier,
                    request_timestamp=stale_timestamp,
                    request_body=body,
                    signature=signature,
                    payload=payload,
                    now=now,
                )
            db.rollback()

        non_synthetic = _payload(now, sequence=1, synthetic=False)
        non_synthetic_body = _body(non_synthetic)
        timestamp = str(int(now.timestamp()))
        non_synthetic_signature = sign_telemetry(
            raw_credential, timestamp, non_synthetic_body
        )
        with Session(engine) as db:
            with pytest.raises(TelemetryRejected, match="non_synthetic_telemetry_forbidden"):
                ingest_telemetry(
                    db,
                    device_identifier=device_identifier,
                    request_timestamp=timestamp,
                    request_body=non_synthetic_body,
                    signature=non_synthetic_signature,
                    payload=non_synthetic,
                    now=now,
                )
            db.rollback()
    finally:
        if organization_id is not None:
            with engine.begin() as connection:
                connection.execute(text("DELETE FROM geo.device_vehicle_assignments WHERE organization_id = :org"), {"org": organization_id})
                connection.execute(text("DELETE FROM geo.devices WHERE organization_id = :org"), {"org": organization_id})
                connection.execute(text("DELETE FROM geo.data_sources WHERE organization_id = :org"), {"org": organization_id})
                connection.execute(text("DELETE FROM public.vehicles WHERE organization_id = :org"), {"org": organization_id})
                connection.execute(text("DELETE FROM public.organizations WHERE id = :org"), {"org": organization_id})
        engine.dispose()
