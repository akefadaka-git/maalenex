from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.db.base import Base
from app.db.session import get_db
from app.domains.audit.models import AuditEvent
from app.domains.identity.models import Credential, User
from app.domains.notifications.models import (
    NotificationChannelConsent,
    NotificationDeliveryAttempt,
    NotificationOutboxEvent,
)
from app.domains.passengers.models import (
    PassengerAccount,
    PassengerCredential,
    PassengerLoginAttempt,
    PassengerSession,
)
from app.core.config import settings
from app.main import app


ANDROID_ORIGIN = "https://appassets.androidplatform.net"
API_BASE = "https://api.example.invalid"


def test_passenger_http_register_profile_logout_login_and_session_recovery(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "staging")
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[
            User.__table__,
            Credential.__table__,
            PassengerAccount.__table__,
            PassengerCredential.__table__,
            PassengerLoginAttempt.__table__,
            PassengerSession.__table__,
            AuditEvent.__table__,
            NotificationOutboxEvent.__table__,
            NotificationDeliveryAttempt.__table__,
            NotificationChannelConsent.__table__,
        ],
    )

    def override_get_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app, base_url=API_BASE) as client:
            headers = {"Origin": ANDROID_ORIGIN}
            rejected_real_identity = client.post(
                "/api/v1/passenger/auth/register",
                headers=headers,
                json={
                    "login_identifier": "rider@realmail.com",
                    "display_name": "[SYNTHETIC] Test Rider",
                    "password": "synthetic-passphrase",
                },
            )
            assert rejected_real_identity.status_code == 422

            registered = client.post(
                "/api/v1/passenger/auth/register",
                headers=headers,
                json={
                    "login_identifier": "android-rider@example.test",
                    "display_name": "[SYNTHETIC] Android Rider",
                    "password": "synthetic-passphrase",
                },
            )
            assert registered.status_code == 201, registered.text
            assert registered.headers["access-control-allow-origin"] == ANDROID_ORIGIN
            assert registered.headers["access-control-allow-credentials"] == "true"
            assert "mnm_passenger_session=" in registered.headers["set-cookie"]
            assert "HttpOnly" in registered.headers["set-cookie"]
            assert "Secure" in registered.headers["set-cookie"]
            assert "SameSite=none" in registered.headers["set-cookie"]

            current = client.get("/api/v1/passenger/auth/sessions/current", headers=headers)
            assert current.status_code == 200, current.text
            assert current.json()["display_name"] == "[SYNTHETIC] Android Rider"

            csrf = client.cookies.get("mnm_passenger_csrf")
            assert csrf
            rejected_profile = client.patch(
                "/api/v1/passenger/auth/profile",
                headers={**headers, "X-CSRF-Token": csrf},
                json={"display_name": "Real Person"},
            )
            assert rejected_profile.status_code == 422

            updated = client.patch(
                "/api/v1/passenger/auth/profile",
                headers={**headers, "X-CSRF-Token": csrf},
                json={"display_name": "[SYNTHETIC] Android Rider Updated"},
            )
            assert updated.status_code == 200, updated.text
            assert updated.json()["display_name"] == "[SYNTHETIC] Android Rider Updated"

            rejected = client.patch(
                "/api/v1/passenger/auth/profile",
                headers={**headers, "X-CSRF-Token": "invalid-token"},
                json={"display_name": "[SYNTHETIC] Should Not Apply"},
            )
            assert rejected.status_code == 403

            logout = client.delete(
                "/api/v1/passenger/auth/sessions/current",
                headers={**headers, "X-CSRF-Token": csrf},
            )
            assert logout.status_code == 204
            expired = client.get("/api/v1/passenger/auth/sessions/current", headers=headers)
            assert expired.status_code == 401

            login = client.post(
                "/api/v1/passenger/auth/sessions",
                headers=headers,
                json={
                    "login_identifier": "android-rider@example.test",
                    "password": "synthetic-passphrase",
                },
            )
            assert login.status_code == 200, login.text
            restored = client.get("/api/v1/passenger/auth/sessions/current", headers=headers)
            assert restored.status_code == 200, restored.text
            assert restored.json()["display_name"] == "[SYNTHETIC] Android Rider Updated"
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
