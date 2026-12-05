from datetime import UTC, datetime

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from pydantic import ValidationError

from app.core.config import settings
from app.domains.geo.mitp_runtime import (
    TelemetryRejected,
    _configured_encryption_key,
    TelemetryPayload,
    decrypt_credential,
    encrypt_credential,
    sign_telemetry,
    verify_telemetry_signature,
)


def test_device_credential_is_encrypted_at_rest_and_round_trips():
    key = Fernet.generate_key().decode("ascii")
    raw = "synthetic-device-secret-" + ("x" * 40)
    ciphertext = encrypt_credential(raw, key)
    assert raw not in ciphertext
    assert decrypt_credential(ciphertext, key) == raw


def test_device_credential_cannot_be_decrypted_with_another_key():
    first_key = Fernet.generate_key().decode("ascii")
    second_key = Fernet.generate_key().decode("ascii")
    ciphertext = encrypt_credential("device-secret-" + ("x" * 40), first_key)
    with pytest.raises(ValueError, match="cannot be decrypted"):
        decrypt_credential(ciphertext, second_key)


def test_telemetry_signature_binds_exact_timestamp_and_body_bytes():
    credential = "synthetic-device-secret-" + ("x" * 40)
    timestamp = "1796472000"
    body = b'{"sequence":1,"synthetic":true}'
    signature = sign_telemetry(credential, timestamp, body)
    assert len(signature) == 64
    assert verify_telemetry_signature(credential, timestamp, body, signature)
    assert not verify_telemetry_signature(credential, timestamp, body + b" ", signature)
    assert not verify_telemetry_signature(credential, "1796472001", body, signature)
    assert not verify_telemetry_signature(credential, timestamp, body, "invalid")


def test_telemetry_payload_requires_timezone_and_bounded_coordinates():
    valid = {
        "sequence": 1,
        "recorded_at": datetime.now(UTC).isoformat(),
        "latitude": 6.0,
        "longitude": 37.0,
        "speed_kph": 30.0,
        "heading_degrees": 90.0,
        "accuracy_meters": 10.0,
        "synthetic": True,
    }
    assert TelemetryPayload.model_validate(valid).sequence == 1

    naive = dict(valid, recorded_at="2026-12-05T05:00:00")
    with pytest.raises(ValidationError):
        TelemetryPayload.model_validate(naive)

    invalid_coordinate = dict(valid, latitude=91.0)
    with pytest.raises(ValidationError):
        TelemetryPayload.model_validate(invalid_coordinate)


def test_telemetry_payload_rejects_unexpected_fields_and_nonfinite_values():
    valid = {
        "sequence": 1,
        "recorded_at": datetime.now(UTC).isoformat(),
        "latitude": 6.0,
        "longitude": 37.0,
        "speed_kph": 30.0,
        "heading_degrees": 90.0,
        "accuracy_meters": 10.0,
        "synthetic": True,
    }
    with pytest.raises(ValidationError):
        TelemetryPayload.model_validate(dict(valid, credential="do-not-accept"))
    with pytest.raises(ValidationError):
        TelemetryPayload.model_validate(dict(valid, speed_kph=float("nan")))

    integer_values = dict(
        valid, latitude=6, longitude=37, speed_kph=24,
        heading_degrees=90, accuracy_meters=8,
    )
    assert TelemetryPayload.model_validate(integer_values).latitude == 6.0
    with pytest.raises(ValidationError):
        TelemetryPayload.model_validate(dict(valid, latitude=True))


def test_mitp_telemetry_route_requires_device_authentication_headers():
    from fastapi.testclient import TestClient

    from app.main import app

    response = TestClient(app).post(
        "/api/v1/tracking/telemetry",
        content=b"{}",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 401


def test_mitp_device_management_routes_require_staff_session():
    from uuid import uuid4

    from fastapi.testclient import TestClient

    from app.main import app

    response = TestClient(app).get(
        "/api/v1/tracking/devices",
        params={"organization_id": str(uuid4())},
    )
    assert response.status_code == 401


def test_device_runtime_fails_closed_without_a_valid_encryption_key(monkeypatch):
    monkeypatch.setattr(settings, "mitp_device_encryption_key", None)
    with pytest.raises(TelemetryRejected, match="device_security_not_configured"):
        _configured_encryption_key()

    monkeypatch.setattr(settings, "mitp_device_encryption_key", SecretStr("not-a-fernet-key"))
    with pytest.raises(TelemetryRejected, match="device_security_not_configured"):
        _configured_encryption_key()
