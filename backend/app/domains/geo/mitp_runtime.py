"""Canonical, tenant-scoped MITP device security and telemetry ingestion.

The runtime writes only to the SQL-first geo schema. Legacy public tracking
tables remain read-only migration sources and are never used for new events.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.domains.audit.service import record_event


class TelemetryRejected(Exception):
    """A device-authenticated event failed a fail-closed acceptance rule."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


class TelemetryPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    sequence: int = Field(strict=True, ge=1, le=2_147_483_647)
    recorded_at: datetime
    latitude: float = Field( ge=-90, le=90)
    longitude: float = Field( ge=-180, le=180)
    speed_kph: float = Field( ge=0, le=180)
    heading_degrees: float = Field( ge=0, lt=360)
    accuracy_meters: float = Field( gt=0, le=500)
    synthetic: bool = Field(strict=True)

    @field_validator(
        "latitude", "longitude", "speed_kph", "heading_degrees", "accuracy_meters",
        mode="before",
    )
    @classmethod
    def require_json_number(cls, value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("telemetry numeric fields must be JSON numbers")
        return float(value)

    @field_validator("recorded_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("recorded_at must include a timezone")
        return value


def _fernet(encryption_key: str) -> Fernet:
    try:
        return Fernet(encryption_key.encode("ascii"))
    except (AttributeError, UnicodeEncodeError, ValueError) as exc:
        raise ValueError("MITP device encryption key must be a valid Fernet key") from exc


def encrypt_credential(raw_credential: str, encryption_key: str) -> str:
    if len(raw_credential) < 32:
        raise ValueError("device credential must contain at least 32 characters")
    return _fernet(encryption_key).encrypt(raw_credential.encode("utf-8")).decode("ascii")


def decrypt_credential(ciphertext: str, encryption_key: str) -> str:
    try:
        return _fernet(encryption_key).decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError, AttributeError) as exc:
        raise ValueError("stored device credential cannot be decrypted") from exc


def sign_telemetry(raw_credential: str, request_timestamp: str, body: bytes) -> str:
    """Sign the timestamp and exact request bytes; never store the raw credential."""
    message = request_timestamp.encode("ascii") + b"\n" + body
    return hmac.new(raw_credential.encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_telemetry_signature(
    raw_credential: str,
    request_timestamp: str,
    body: bytes,
    supplied_signature: str,
) -> bool:
    if not re.fullmatch(r"[0-9a-fA-F]{64}", supplied_signature or ""):
        return False
    try:
        expected = sign_telemetry(raw_credential, request_timestamp, body)
        return hmac.compare_digest(expected, supplied_signature.lower())
    except (ValueError, UnicodeEncodeError, AttributeError):
        return False


def _configured_encryption_key() -> str:
    configured: SecretStr | None = settings.mitp_device_encryption_key
    if configured is None or not configured.get_secret_value():
        raise TelemetryRejected("device_security_not_configured")
    key = configured.get_secret_value()
    try:
        _fernet(key)
    except ValueError as exc:
        raise TelemetryRejected("device_security_not_configured") from exc
    return key


def ingest_telemetry(
    db: Session,
    *,
    device_identifier: str,
    request_timestamp: str,
    request_body: bytes,
    signature: str,
    payload: TelemetryPayload,
    now: datetime | None = None,
) -> dict:
    """Verify and append one device fix under the canonical geo tenant RLS role."""
    current = now or datetime.now(UTC)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("ingestion clock must be timezone-aware")
    if not re.fullmatch(r"SIM-[A-Za-z0-9._-]{1,76}", device_identifier or ""):
        raise TelemetryRejected("device_not_active")
    if not re.fullmatch(r"[0-9]{1,12}", request_timestamp or ""):
        raise TelemetryRejected("invalid_request_timestamp")
    try:
        sent_at = datetime.fromtimestamp(int(request_timestamp), tz=UTC)
    except (ValueError, OverflowError, OSError):
        raise TelemetryRejected("invalid_request_timestamp")
    if abs((current - sent_at).total_seconds()) > 300:
        raise TelemetryRejected("request_timestamp_outside_window")

    encryption_key = _configured_encryption_key()

    # The security-definer resolver returns only device and tenant UUIDs. The
    # actual credential row is read only after assuming the tenant RLS role.
    tenant_ref = db.execute(text("""
        SELECT device_id, organization_id
        FROM geo.resolve_device_tenant(:device_identifier)
    """), {"device_identifier": device_identifier}).mappings().first()
    if tenant_ref is None:
        raise TelemetryRejected("device_not_active")

    organization_id = tenant_ref["organization_id"]
    device_id = tenant_ref["device_id"]
    db.execute(text("SET LOCAL ROLE maalenex_geo_telemetry_ingester"))
    db.execute(text("""
        SELECT pg_catalog.set_config(
            'app.current_organization_id', :organization_id, true
        )
    """), {"organization_id": str(organization_id)})

    device = db.execute(text("""
        SELECT id, organization_id, device_identifier, credential_ciphertext,
               credential_version, status, last_sequence
        FROM geo.devices
        WHERE id = :device_id AND organization_id = :organization_id
        FOR UPDATE
    """), {
        "device_id": device_id,
        "organization_id": organization_id,
    }).mappings().first()
    if device is None or device["status"] != "active":
        raise TelemetryRejected("device_not_active")

    try:
        raw_credential = decrypt_credential(
            device["credential_ciphertext"], encryption_key
        )
    except ValueError as exc:
        raise TelemetryRejected("device_credential_unavailable") from exc

    if not verify_telemetry_signature(
        raw_credential, request_timestamp, request_body, signature
    ):
        raise TelemetryRejected("invalid_device_signature")

    if settings.synthetic_data_only and (
        not payload.synthetic or not device_identifier.startswith("SIM-")
    ):
        raise TelemetryRejected("non_synthetic_telemetry_forbidden")

    if payload.sequence <= device["last_sequence"]:
        raise TelemetryRejected("sequence_replayed_or_out_of_order")

    assignment = db.execute(text("""
        SELECT vehicle_id
        FROM geo.device_vehicle_assignments
        WHERE organization_id = :organization_id
          AND device_id = :device_id
          AND unassigned_at IS NULL
        ORDER BY assigned_at DESC
        LIMIT 1
    """), {
        "organization_id": organization_id,
        "device_id": device_id,
    }).mappings().first()
    if assignment is None:
        raise TelemetryRejected("device_not_assigned")

    recent_count = db.execute(text("""
        SELECT count(*)
        FROM geo.vehicle_positions
        WHERE organization_id = :organization_id
          AND device_id = :device_id
          AND received_at >= :window_start
    """), {
        "organization_id": organization_id,
        "device_id": device_id,
        "window_start": current - timedelta(minutes=1),
    }).scalar_one()
    if recent_count >= 120:
        raise TelemetryRejected("device_rate_limit_exceeded")

    recorded_at = payload.recorded_at.astimezone(UTC)
    if recorded_at > current + timedelta(seconds=60):
        raise TelemetryRejected("telemetry_timestamp_in_future")
    if recorded_at < current - timedelta(hours=24):
        raise TelemetryRejected("telemetry_older_than_24_hours")

    source_id = db.execute(text("""
        SELECT id
        FROM geo.data_sources
        WHERE organization_id = :organization_id
          AND provider = 'MaaleNex MITP'
          AND source_name = 'Internal vehicle telemetry (runtime)'
          AND publication_eligible = false
        LIMIT 1
    """), {"organization_id": organization_id}).scalar_one_or_none()
    if source_id is None:
        raise TelemetryRejected("telemetry_source_unavailable")

    position_id = uuid4()
    try:
        updated = db.execute(text("""
            UPDATE geo.devices
            SET last_sequence = :sequence, last_seen_at = :received_at
            WHERE id = :device_id
              AND organization_id = :organization_id
              AND last_sequence < :sequence
        """), {
            "sequence": payload.sequence,
            "received_at": current,
            "device_id": device_id,
            "organization_id": organization_id,
        })
        if updated.rowcount != 1:
            raise TelemetryRejected("sequence_replayed_or_out_of_order")

        inserted = db.execute(text("""
            INSERT INTO geo.vehicle_positions (
                id, organization_id, device_id, vehicle_id, source_id, sequence,
                recorded_at, received_at, geom, speed_kph, heading_degrees,
                accuracy_meters, is_synthetic
            ) VALUES (
                :id, :organization_id, :device_id, :vehicle_id, :source_id, :sequence,
                :recorded_at, :received_at,
                ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326),
                :speed_kph, :heading_degrees, :accuracy_meters, :is_synthetic
            )
            RETURNING received_at
        """), {
            "id": position_id,
            "organization_id": organization_id,
            "device_id": device_id,
            "vehicle_id": assignment["vehicle_id"],
            "source_id": source_id,
            "sequence": payload.sequence,
            "recorded_at": recorded_at,
            "received_at": current,
            "longitude": payload.longitude,
            "latitude": payload.latitude,
            "speed_kph": payload.speed_kph,
            "heading_degrees": payload.heading_degrees,
            "accuracy_meters": payload.accuracy_meters,
            "is_synthetic": payload.synthetic,
        }).mappings().one()
    except IntegrityError as exc:
        raise TelemetryRejected("duplicate_telemetry") from exc

    # The append-only application audit event is written as the application
    # role, not through the restricted telemetry database role.
    db.execute(text("RESET ROLE"))
    record_event(
        db,
        event_type="mitp.telemetry.accepted",
        actor_type="device",
        actor_id=str(device_id),
        resource_type="geo_vehicle_position",
        resource_id=str(position_id),
        action="ingest",
        outcome="success",
        organization_id=organization_id,
        metadata={
            "sequence": payload.sequence,
            "credential_version": device["credential_version"],
            "synthetic": payload.synthetic,
        },
    )
    return {
        "id": position_id,
        "device_id": device_id,
        "vehicle_id": assignment["vehicle_id"],
        "sequence": payload.sequence,
        "recorded_at": recorded_at,
        "received_at": inserted["received_at"],
        "is_synthetic": payload.synthetic,
    }
