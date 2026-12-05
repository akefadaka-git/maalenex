from fastapi.testclient import TestClient
from starlette.requests import Request

from app.main import app
from app.routers.bookings import _cookie_policy as booking_cookie_policy
from app.routers.passenger_auth import _cookie_policy as passenger_cookie_policy

client = TestClient(app)
PACKAGED_ANDROID_ORIGIN = "https://appassets.androidplatform.net"


def test_packaged_android_origin_can_preflight_credentialed_passenger_patch():
    response = client.options(
        "/api/v1/passenger/auth/profile",
        headers={
            "Origin": PACKAGED_ANDROID_ORIGIN,
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == PACKAGED_ANDROID_ORIGIN
    assert response.headers["access-control-allow-credentials"] == "true"
    allowed_methods = {
        method.strip()
        for method in response.headers["access-control-allow-methods"].split(",")
    }
    assert "PATCH" in allowed_methods
    allowed_headers = {
        header.strip().lower()
        for header in response.headers["access-control-allow-headers"].split(",")
    }
    assert {"content-type", "x-csrf-token"} <= allowed_headers


def test_untrusted_origin_cannot_preflight_credentialed_passenger_patch():
    response = client.options(
        "/api/v1/passenger/auth/profile",
        headers={
            "Origin": "https://untrusted.example.invalid",
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def _request(origin: str, scheme: str = "https") -> Request:
    return Request({
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": scheme,
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "headers": [
            (b"host", b"api.example.invalid"),
            (b"origin", origin.encode("ascii")),
        ],
        "client": ("127.0.0.1", 12345),
        "server": ("api.example.invalid", 443 if scheme == "https" else 80),
    })


def test_cross_origin_passenger_and_booking_cookies_use_secure_none_policy():
    request = _request(PACKAGED_ANDROID_ORIGIN)
    assert passenger_cookie_policy(request) == (True, "none")
    assert booking_cookie_policy(request) == (True, "none")


def test_same_origin_passenger_and_booking_cookies_keep_lax_policy():
    request = _request("https://api.example.invalid")
    assert passenger_cookie_policy(request) == (True, "lax")
    assert booking_cookie_policy(request) == (True, "lax")


def test_cross_origin_http_never_issues_insecure_none_cookies():
    request = _request(PACKAGED_ANDROID_ORIGIN, scheme="http")
    assert passenger_cookie_policy(request) == (False, "lax")
    assert booking_cookie_policy(request) == (False, "lax")
