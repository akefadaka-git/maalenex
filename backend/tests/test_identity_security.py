import pytest
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.domains.identity.security import (
    hash_secret,
    issue_opaque_token,
    token_digest,
    verify_secret,
)


def test_secret_hash_verifies_without_storing_plaintext():
    raw = "synthetic-test-password"
    encoded = hash_secret(raw)
    assert raw not in encoded
    assert verify_secret(raw, encoded)
    assert not verify_secret("wrong-password", encoded)


def test_secret_verification_rejects_untrusted_cost_and_malformed_hash_parameters():
    encoded = hash_secret("synthetic-test-password")
    algorithm, iterations, salt, digest = encoded.split("$")
    assert not verify_secret("synthetic-test-password", f"{algorithm}$999999999999${salt}${digest}")
    assert not verify_secret("synthetic-test-password", f"{algorithm}$1${salt}${digest}")
    assert not verify_secret("synthetic-test-password", f"{algorithm}${iterations}$abcd${digest}")
    assert not verify_secret("synthetic-test-password", f"{algorithm}${iterations}${salt}$abcd")
    assert not verify_secret("synthetic-test-password", "not-a-valid-hash")

def test_secure_cookie_setting_overrides_http_scheme_for_tls_terminating_proxy(monkeypatch):
    monkeypatch.setattr(settings, "secure_cookies", True)
    assert settings.should_use_secure_cookies("http")

def test_https_scheme_always_uses_secure_cookies(monkeypatch):
    monkeypatch.setattr(settings, "secure_cookies", False)
    assert settings.should_use_secure_cookies("https")

def test_opaque_tokens_are_random_and_digest_is_stable():
    first = issue_opaque_token()
    second = issue_opaque_token()
    assert first != second
    assert token_digest(first) == token_digest(first)
    assert token_digest(first) != first


def _test_settings(**overrides):
    values = {
        "app_env": "test",
        "synthetic_data_only": True,
        "database_url": "postgresql+psycopg://localhost:5432/maalenex_dev",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_runtime_configuration_rejects_production_environment_with_local_database():
    with pytest.raises(ValidationError, match="remote PostgreSQL endpoint"):
        _test_settings(app_env="production")


def test_runtime_configuration_rejects_non_synthetic_mode():
    with pytest.raises(ValidationError, match="Synthetic-only mode is mandatory"):
        _test_settings(synthetic_data_only=False)


def test_runtime_configuration_rejects_remote_database_hosts():
    with pytest.raises(ValidationError, match="database host must be local"):
        _test_settings(
            database_url="postgresql+psycopg://db.example.invalid:5432/maalenex_dev"
        )


def test_credentialed_cors_rejects_wildcard_origins():
    with pytest.raises(ValidationError, match="explicit origins"):
        _test_settings(cors_origins="*")


def _production_synthetic_settings(**overrides):
    values = {
        "app_env": "production",
        "synthetic_data_only": True,
        "database_url": (
            "postgresql+psycopg://runtime_user:runtime_password@"
            "db.example.invalid:5432/maalenex_prod?sslmode=verify-full"
        ),
        "cors_origins": "https://app.example.invalid",
        "secure_cookies": True,
        "identity_encryption_key": "encryption-key-material-32-bytes-minimum",
        "identity_lookup_key": "lookup-key-material-is-independent-32-bytes",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_production_synthetic_runtime_requires_hardened_database_and_identity_keys():
    configured = _production_synthetic_settings()
    assert configured.app_env == "production"
    assert configured.synthetic_data_only is True
    assert configured.secure_cookies is True


def test_production_synthetic_runtime_rejects_staging_or_unverified_database():
    with pytest.raises(ValidationError, match="verify-full"):
        _production_synthetic_settings(
            database_url=(
                "postgresql+psycopg://runtime_user:runtime_password@"
                "db.example.invalid:5432/maalenex_prod?sslmode=require"
            )
        )
    with pytest.raises(ValidationError, match="isolated from development and staging"):
        _production_synthetic_settings(
            database_url=(
                "postgresql+psycopg://runtime_user:runtime_password@"
                "db.example.invalid:5432/maalenex_staging?sslmode=verify-full"
            )
        )


def test_production_synthetic_runtime_requires_independent_identity_keys():
    with pytest.raises(ValidationError, match="IDENTITY_ENCRYPTION_KEY"):
        _production_synthetic_settings(identity_encryption_key=None)
    with pytest.raises(ValidationError, match="independently generated"):
        _production_synthetic_settings(
            identity_lookup_key="encryption-key-material-32-bytes-minimum"
        )


def test_production_synthetic_runtime_rejects_live_side_effect_capabilities():
    with pytest.raises(ValidationError, match="cannot enable side-effect capabilities"):
        _production_synthetic_settings(notifications_email_enabled=True)
    with pytest.raises(ValidationError, match="cannot enable side-effect capabilities"):
        _production_synthetic_settings(object_storage_enabled=True)
    with pytest.raises(ValidationError, match="never expose identity test tokens"):
        _production_synthetic_settings(identity_expose_test_tokens=True)


def test_production_synthetic_runtime_rejects_insecure_cookie_and_cors_configuration():
    with pytest.raises(ValidationError, match="SECURE_COOKIES=true"):
        _production_synthetic_settings(secure_cookies=False)
    with pytest.raises(ValidationError, match="explicit HTTPS origins"):
        _production_synthetic_settings(cors_origins="http://app.example.invalid")
