from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.domains.audit.models import AuditEvent
from app.domains.bookings.models import Booking, BookingContact
from app.domains.bookings.service import BookingConflict, claim_booking_for_passenger
from app.domains.notifications.models import NotificationOutboxEvent
from app.domains.passengers.models import PassengerAccount


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[
        PassengerAccount.__table__, BookingContact.__table__, Booking.__table__,
        AuditEvent.__table__, NotificationOutboxEvent.__table__,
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
