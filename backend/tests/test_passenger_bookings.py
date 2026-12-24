import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.domains.audit.models import AuditEvent
from app.domains.bookings.access import (
    BookingAccessError,
    BookingOwnershipConflict,
    claim_booking_from_challenge,
)
from app.domains.bookings.models import (
    Booking,
    BookingAccessChallenge,
    BookingContact,
    GuestAccessRateLimit,
)
from app.domains.bookings.service import BookingConflict, claim_booking_for_passenger
from app.domains.identity.security import hash_secret
from app.domains.notifications.models import NotificationOutboxEvent
from app.domains.passengers.models import PassengerAccount


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[
        PassengerAccount.__table__, BookingContact.__table__, Booking.__table__,
        AuditEvent.__table__, NotificationOutboxEvent.__table__,
        BookingAccessChallenge.__table__, GuestAccessRateLimit.__table__,
    ])
    with Session(engine) as session:
        yield session
    engine.dispose()


def make_booking(db):
    contact = BookingContact(name="Synthetic Rider", phone_normalized="+251911000001")
    db.add(contact)
    db.flush()
    booking = Booking(
        booking_reference="SYNTHETIC-CLAIM-01",
        booking_contact_id=contact.id,
        trip_id=uuid4(),
        status="held",
        currency_code="ETB",
        version=1,
    )
    db.add(booking)
    db.flush()
    return booking


def test_claim_links_booking_to_one_passenger_and_is_idempotent(db):
    passenger = PassengerAccount(
        login_identifier="claim-owner@example.test",
        display_name="Synthetic Owner",
        status="active",
    )
    db.add(passenger)
    booking = make_booking(db)
    db.flush()

    first = claim_booking_for_passenger(db, booking_id=booking.id, passenger_id=passenger.id)
    second = claim_booking_for_passenger(db, booking_id=booking.id, passenger_id=passenger.id)
    db.commit()

    assert first.passenger_account_id == passenger.id
    assert second.passenger_account_id == passenger.id
    assert db.query(AuditEvent).filter_by(event_type="booking.passenger_account.linked").count() == 1
    assert db.query(NotificationOutboxEvent).filter_by(aggregate_id=str(booking.id)).count() == 1


def test_claim_rejects_a_second_passenger_account(db):
    first = PassengerAccount(login_identifier="first@example.test", display_name="First", status="active")
    second = PassengerAccount(login_identifier="second@example.test", display_name="Second", status="active")
    db.add_all([first, second])
    booking = make_booking(db)
    db.flush()
    claim_booking_for_passenger(db, booking_id=booking.id, passenger_id=first.id)
    db.commit()

    with pytest.raises(BookingConflict, match="already linked"):
        claim_booking_for_passenger(db, booking_id=booking.id, passenger_id=second.id)


def test_passenger_booking_claim_route_is_registered():
    from app.main import app

    assert "/api/v1/passenger/bookings/claim" in app.openapi()["paths"]
    assert "/api/v1/passenger/bookings" in app.openapi()["paths"]


def make_challenge(db, booking, code="123456", client_ip="203.0.113.7"):
    challenge = BookingAccessChallenge(
        booking_id=booking.id,
        code_hash=hash_secret(code),
        requester_ip_hash=hashlib.sha256(client_ip.encode("utf-8")).hexdigest(),
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
        attempt_count=0,
    )
    db.add(challenge)
    db.flush()
    return challenge


def test_claim_requires_and_consumes_a_valid_booking_contact_challenge(db):
    passenger = PassengerAccount(
        login_identifier="verified-owner@example.test",
        display_name="Verified Owner",
        status="active",
    )
    db.add(passenger)
    booking = make_booking(db)
    db.flush()
    challenge = make_challenge(db, booking)

    claimed = claim_booking_from_challenge(
        db, challenge_id=challenge.id, code="123456",
        client_ip="203.0.113.7", passenger_id=passenger.id,
    )
    db.commit()

    assert claimed.passenger_account_id == passenger.id
    assert challenge.consumed_at is not None
    assert db.query(AuditEvent).filter_by(event_type="booking.passenger_account.linked").count() == 1


def test_invalid_claim_code_increments_attempts_without_linking_booking(db):
    passenger = PassengerAccount(
        login_identifier="invalid-owner@example.test",
        display_name="Invalid Owner",
        status="active",
    )
    db.add(passenger)
    booking = make_booking(db)
    db.flush()
    challenge = make_challenge(db, booking)

    with pytest.raises(BookingAccessError):
        claim_booking_from_challenge(
            db, challenge_id=challenge.id, code="000000",
            client_ip="203.0.113.7", passenger_id=passenger.id,
        )
    db.commit()

    assert challenge.attempt_count == 1
    assert booking.passenger_account_id is None


def test_verified_claim_cannot_transfer_booking_to_a_second_account(db):
    first = PassengerAccount(login_identifier="first-owner@example.test", display_name="First", status="active")
    second = PassengerAccount(login_identifier="second-owner@example.test", display_name="Second", status="active")
    db.add_all([first, second])
    booking = make_booking(db)
    db.flush()
    first_challenge = make_challenge(db, booking)
    claim_booking_from_challenge(
        db, challenge_id=first_challenge.id, code="123456",
        client_ip="203.0.113.7", passenger_id=first.id,
    )
    second_challenge = make_challenge(db, booking)
    db.commit()

    with pytest.raises(BookingOwnershipConflict):
        claim_booking_from_challenge(
            db, challenge_id=second_challenge.id, code="123456",
            client_ip="203.0.113.7", passenger_id=second.id,
        )
    db.commit()

    assert booking.passenger_account_id == first.id
    assert second_challenge.consumed_at is not None
