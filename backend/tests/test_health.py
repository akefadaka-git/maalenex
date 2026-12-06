import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.main import app

client = TestClient(app)


def staging_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "staging",
        "database_url": (
            "postgresql+psycopg://staging_user:staging_password@"
            "dpg-example-a:5432/maalenex_staging?sslmode=require"
        ),
        "cors_origins": "https://staging.example.com",
        "synthetic_data_only": True,
        "secure_cookies": True,
    }
    values.update(overrides)
    return Settings(**values)


def test_health_endpoint_is_available() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "mode": f"synthetic-{settings.app_env}",
    }


def test_root_discloses_environment_and_synthetic_only_status() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "name": "MaaleNex Moto",
        "environment": settings.app_env,
        "status": settings.app_env,
        "synthetic_data_only": True,
    }


def test_production_runtime_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="production")


def test_disabling_synthetic_only_mode_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(synthetic_data_only=False)


def test_non_postgresql_database_url_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(database_url="sqlite+pysqlite:///:memory:")


def test_remote_database_host_is_rejected_outside_staging() -> None:
    with pytest.raises(ValidationError):
        Settings(
            database_url=(
                "postgresql+psycopg://user:pass@example.com:5432/maalenex_dev"
            )
        )


def test_non_development_database_name_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(
            database_url=(
                "postgresql+psycopg://user:pass@localhost:5432/maalenex_other"
            )
        )


def test_valid_render_internal_staging_settings_are_accepted() -> None:
    config = staging_settings()
    assert config.app_env == "staging"
    assert config.synthetic_data_only is True
    assert config.allowed_origins == ["https://staging.example.com"]
    assert config.database_url.startswith("postgresql+psycopg://")


def test_valid_render_external_staging_settings_are_accepted() -> None:
    config = staging_settings(
        database_url=(
            "postgresql+psycopg://u:p@dpg-example-a.oregon-postgres.render.com:5432/"
            "maalenex_staging?sslmode=require"
        )
    )
    assert config.app_env == "staging"


@pytest.mark.parametrize(
    "overrides",
    [
        {"database_url": "postgresql+psycopg://u:p@localhost:5432/maalenex_staging?sslmode=require"},
        {"database_url": "postgresql+psycopg://u:p@db.example.com:5432/maalenex_staging?sslmode=require"},
        {"database_url": "postgresql+psycopg://u:p@dpg-example-a:5432/maalenex_dev?sslmode=require"},
        {"database_url": "postgresql+psycopg://u:p@dpg-example-a:5432/maalenex_staging"},
        {"cors_origins": "*"},
        {"cors_origins": "http://staging.example.com"},
        {"secure_cookies": False},
        {"synthetic_data_only": False},
    ],
)
def test_unsafe_staging_configuration_is_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        staging_settings(**overrides)


def test_staging_requires_credentials() -> None:
    with pytest.raises(ValidationError):
        staging_settings(
            database_url=(
                "postgresql+psycopg://@dpg-example-a:5432/"
                "maalenex_staging?sslmode=require"
            )
        )


def test_staging_cookie_security_is_explicit() -> None:
    config = staging_settings()
    assert config.should_use_secure_cookies("http") is True
