from fastapi.testclient import TestClient

from app.main import app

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
