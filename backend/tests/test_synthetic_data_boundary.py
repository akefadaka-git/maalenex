from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.core.config import settings
from app.routers import bookings


def _request() -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/bookings/holds",
            "headers": [],
            "client": ("127.0.0.1", 12345),
            "scheme": "https",
            "server": ("api.example.invalid", 443),
        }
    )


def test_booking_hold_rejects_unmarked_contact_and_passenger_data_in_staging(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "staging")
    payload = bookings.CreateHoldRequest(
        trip_id=uuid4(),
        booking_contact_name="Real Passenger",
        booking_contact_phone="+251911234567",
        passengers=[{"name": "Real Passenger"}],
        seat_ids=[uuid4()],
    )
    with pytest.raises(HTTPException) as error:
        bookings.create_booking_hold(
            payload, _request(), db=object(), idempotency_key="test-key-0001"
        )
    assert error.value.status_code == 422


def test_guest_support_rejects_unmarked_personal_free_text_in_staging(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "staging")
    monkeypatch.setattr(bookings, "verify_booking_csrf", lambda *args, **kwargs: True)
    payload = bookings.SupportCaseRequest(
        category="other",
        subject="My real booking problem",
        message="Please contact me about my personal travel details.",
    )
    with pytest.raises(HTTPException) as error:
        bookings.create_guest_support_case(
            uuid4(),
            payload,
            _request(),
            grant=SimpleNamespace(scope="manage"),
            db=object(),
        )
    assert error.value.status_code == 422


def test_reserved_synthetic_names_and_text_are_accepted_in_staging(monkeypatch):
    from app.core.synthetic_data import require_synthetic_write

    monkeypatch.setattr(settings, "app_env", "staging")
    require_synthetic_write(
        identifiers=("rider@example.test", "+99912345678"),
        names=("[SYNTHETIC] Test Rider",),
        text_fields=("[SYNTHETIC] Test support request",),
    )
