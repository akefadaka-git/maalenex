from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    app_name: str = "MaaleNex Moto"
    app_env: str = "development"
    api_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://localhost:5432/maalenex_dev"
    cors_origins: str = "http://localhost:5173"
    synthetic_data_only: bool = True
    secure_cookies: bool = False

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def enforce_environment_boundary(self) -> "Settings":
        if self.app_env not in {"development", "test", "staging"}:
            raise ValueError("Only development/test and synthetic-only staging are permitted.")

        if not self.synthetic_data_only:
            raise ValueError("Synthetic-only mode is mandatory in every supported environment.")

        database = make_url(self.database_url)
        if database.drivername in {"postgresql", "postgres"}:
            database = database.set(drivername="postgresql+psycopg")
            self.database_url = database.render_as_string(hide_password=False)

        if database.drivername != "postgresql+psycopg":
            raise ValueError("Database configuration must use PostgreSQL with psycopg.")

        if self.app_env in {"development", "test"}:
            if database.host not in {"localhost", "127.0.0.1", "::1"}:
                raise ValueError("Development/test database host must be local.")
            if database.database != "maalenex_dev":
                raise ValueError("Development/test database name must be maalenex_dev.")
        else:
            if not database.host or database.host in {"localhost", "127.0.0.1", "::1"}:
                raise ValueError("Staging requires a remote managed PostgreSQL host.")
            if not database.host.endswith(".render.com"):
                raise ValueError("Staging database host must be a Render PostgreSQL endpoint.")
            if database.database != "maalenex_staging":
                raise ValueError("Staging database name must be maalenex_staging.")
            if database.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
                raise ValueError("Staging database connections must require TLS via sslmode.")
            if not database.username or not database.password:
                raise ValueError("Staging database credentials must be supplied through secrets.")
            origins = self.allowed_origins
            if not origins or any(not origin.startswith("https://") for origin in origins):
                raise ValueError("Staging CORS origins must be explicit HTTPS origins.")
            if not self.secure_cookies:
                raise ValueError("Staging must set SECURE_COOKIES=true.")

        return self

    def should_use_secure_cookies(self, request_scheme: str) -> bool:
        """Use explicit proxy/TLS configuration without trusting client-supplied forwarded headers."""
        return self.secure_cookies or request_scheme.lower() == "https"

    @property
    def allowed_origins(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


settings = Settings()
