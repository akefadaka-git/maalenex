from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.domains.audit.models import AuditEvent
from app.domains.identity.models import Credential, User
from app.domains.identity.passenger_service import (
    PassengerAuthenticationError,
    PassengerRateLimited,
    create_passenger_session,
    register_passenger,
    resolve_passenger_session,
    verify_passenger_csrf,
)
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
from app.routers.passenger_auth import PassengerRegistration


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[
        User.__table__, Credential.__table__, PassengerAccount.__table__,
        PassengerCredential.__table__, PassengerLoginAttempt.__table__,
        PassengerSession.__table__, AuditEvent.__table__,
        NotificationOutboxEvent.__table__, NotificationDeliveryAttempt.__table__,
        NotificationChannelConsent.__table__,
    ])
    with Session(engine) as session:
        yield session
    engine.dispose()

def test_registration_and_login_use_isolated_passenger_identity(db):
    passenger = register_passenger(db, login_identifier="rider@example.test", display_name="Synthetic Rider", password="correct-horse-battery")
    issued = create_passenger_session(db, login_identifier="rider@example.test", password="correct-horse-battery", client_ip="127.0.0.1")
    db.commit()
    assert issued.passenger.id == passenger.id
    assert db.scalar(select(User.id)) is None
    context = resolve_passenger_session(db, raw_token=issued.session_token)
    assert context.passenger.id == passenger.id
    assert verify_passenger_csrf(context, cookie_token=issued.csrf_token, header_token=issued.csrf_token)
    assert not verify_passenger_csrf(context, cookie_token=issued.csrf_token, header_token="wrong")
    events = db.query(NotificationOutboxEvent).filter_by(recipient_id=passenger.id).all()
    assert len(events) == 1
    assert events[0].event_type == "passenger.security.session_created"
    assert events[0].payload["resource_reference"] == str(issued.session.id)

def test_duplicate_registration_is_rejected(db):
    register_passenger(db, login_identifier="rider@example.test", display_name="First Rider", password="correct-horse-battery")
    db.commit()
    with pytest.raises(PassengerAuthenticationError, match="account_exists"):
        register_passenger(db, login_identifier="rider@example.test", display_name="Second Rider", password="correct-horse-battery")

def test_failed_login_throttles_after_five_attempts(db):
    register_passenger(db, login_identifier="rider@example.test", display_name="Synthetic Rider", password="correct-horse-battery")
    db.commit()
    for _ in range(5):
        with pytest.raises(PassengerAuthenticationError):
            create_passenger_session(db, login_identifier="rider@example.test", password="incorrect-password", client_ip="127.0.0.1")
        db.commit()
    with pytest.raises(PassengerRateLimited):
        create_passenger_session(db, login_identifier="rider@example.test", password="correct-horse-battery", client_ip="127.0.0.1")
    assert db.scalar(select(PassengerLoginAttempt)).failed_count == 5
    events = db.query(NotificationOutboxEvent).filter_by(
        event_type="passenger.security.login_locked",
    ).all()
    assert len(events) == 1
    assert "unsuccessful sign-in attempts" in events[0].payload["body"]

def test_revoked_session_is_rejected(db):
    register_passenger(db, login_identifier="rider@example.test", display_name="Synthetic Rider", password="correct-horse-battery")
    issued = create_passenger_session(db, login_identifier="rider@example.test", password="correct-horse-battery", client_ip="127.0.0.1")
    db.commit()
    issued.session.revoked_at = datetime.now(UTC)
    db.commit()
    with pytest.raises(PassengerAuthenticationError):
        resolve_passenger_session(db, raw_token=issued.session_token)


def test_passenger_registration_password_minimum_is_six_characters():
    valid = PassengerRegistration(login_identifier="test@example.test", display_name="Test Passenger", password="abc123")
    assert valid.password.get_secret_value() == "abc123"
    with pytest.raises(ValidationError):
        PassengerRegistration(login_identifier="test@example.test", display_name="Test Passenger", password="abc12")

