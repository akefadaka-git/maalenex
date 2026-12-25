from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    app_name: str = "MaaleNex Moto"
    app_env: str = "development"
    api_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://localhost:5432/maalenex_dev"
    cors_origins: str = "http://localhost:5173,https://appassets.androidplatform.net"
    synthetic_data_only: bool = True
    secure_cookies: bool = False
    identity_encryption_key: str | None = None
    identity_lookup_key: str | None = None
    mitp_device_encryption_key: SecretStr | None = None
    identity_expose_test_tokens: bool = False
    identity_email_delivery_enabled: bool = False
    object_storage_enabled: bool = False
    object_storage_provider: str = "s3_compatible"
    object_storage_endpoint: str | None = None
    object_storage_bucket: str | None = None
    object_storage_access_key: str | None = None
    object_storage_secret_key: str | None = None
    object_storage_region: str = "us-east-1"
    cargo_evidence_retention_activation_enabled: bool = False
    cargo_evidence_deletion_enabled: bool = False
    cargo_evidence_orphan_cleanup_enabled: bool = False
    cargo_evidence_orphan_grace_hours: int = 0
    scheduler_enabled: bool = False
    notification_dispatcher_enabled: bool = False
    notifications_email_enabled: bool = False
    notifications_sms_enabled: bool = False
    notifications_push_enabled: bool = False
    notifications_whatsapp_business_enabled: bool = False
    notifications_telegram_enabled: bool = False
    notification_max_attempts: int = 5
    notification_base_retry_seconds: int = 30
    notification_max_retry_seconds: int = 3600
    notification_lease_seconds: int = 90
    notification_batch_size: int = 100
    identity_smtp_host: str | None = None
    identity_smtp_port: int = 587
    identity_smtp_username: str | None = None
    identity_smtp_password: str | None = None
    identity_smtp_from_email: str | None = None
    identity_smtp_from_name: str = "MaaleNex"
    identity_smtp_starttls: bool = True
    identity_smtp_use_ssl: bool = False
    identity_smtp_timeout_seconds: int = 10

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def enforce_environment_boundary(self) -> "Settings":
        if self.identity_smtp_port < 1 or self.identity_smtp_port > 65535:
            raise ValueError("IDENTITY_SMTP_PORT must be between 1 and 65535.")
        if self.identity_smtp_timeout_seconds < 1 or self.identity_smtp_timeout_seconds > 30:
            raise ValueError("IDENTITY_SMTP_TIMEOUT_SECONDS must be between 1 and 30.")
        if self.identity_email_delivery_enabled:
            if not self.identity_smtp_host or not self.identity_smtp_from_email:
                raise ValueError("Enabled email delivery requires SMTP host and sender address.")
            if self.identity_smtp_use_ssl and self.identity_smtp_starttls:
                raise ValueError("SMTP implicit SSL and STARTTLS cannot both be enabled.")
            if bool(self.identity_smtp_username) != bool(self.identity_smtp_password):
                raise ValueError("SMTP username and password must be configured together.")
        if self.app_env not in {"development", "test", "staging", "production"}:
            raise ValueError("APP_ENV must be development, test, staging, or production.")
        if not self.synthetic_data_only:
            raise ValueError("Synthetic-only mode is mandatory until a separately approved data-activation phase.")
        if "*" in self.allowed_origins:
            raise ValueError(
                "CORS_ORIGINS must enumerate explicit origins when credentialed CORS is enabled."
            )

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
        elif self.app_env == "staging":
            host = database.host or ""
            render_external_host = host.endswith(".render.com")
            render_internal_host = host.startswith("dpg-") and all(
                character.isalnum() or character == "-" for character in host
            )
            if not (render_external_host or render_internal_host):
                raise ValueError("Staging database host must be a Render PostgreSQL endpoint.")
            if database.database not in {"maalenex_staging", "maalenex_staging_db"}:
                raise ValueError(
                    "Staging database name must be maalenex_staging or maalenex_staging_db."
                )
            if database.query.get("sslmode") != "require":
                raise ValueError("Staging database connections must set sslmode=require.")
            if not database.username or not database.password:
                raise ValueError("Staging database credentials must be supplied through secrets.")
            origins = self.allowed_origins
            if not origins or any(not origin.startswith("https://") for origin in origins):
                raise ValueError("Staging CORS origins must be explicit HTTPS origins.")
            if not self.secure_cookies:
                raise ValueError("Staging must set SECURE_COOKIES=true.")
        else:
            host = (database.host or "").lower()
            if host in {"localhost", "127.0.0.1", "::1"} or not host:
                raise ValueError("Production database host must be a remote PostgreSQL endpoint.")
            if database.database in {
                "maalenex_dev", "maalenex_staging", "maalenex_staging_db"
            }:
                raise ValueError("Production must use a database isolated from development and staging.")
            if database.query.get("sslmode") != "verify-full":
                raise ValueError("Production database connections must set sslmode=verify-full.")
            if not database.username or not database.password:
                raise ValueError("Production database credentials must be supplied through secrets.")
            origins = self.allowed_origins
            if not origins or any(not origin.startswith("https://") for origin in origins):
                raise ValueError("Production CORS origins must be explicit HTTPS origins.")
            if not self.secure_cookies:
                raise ValueError("Production must set SECURE_COOKIES=true.")
            if not self.identity_encryption_key or len(self.identity_encryption_key.encode()) < 32:
                raise ValueError("Production requires IDENTITY_ENCRYPTION_KEY with at least 32 bytes.")
            if not self.identity_lookup_key or len(self.identity_lookup_key.encode()) < 32:
                raise ValueError("Production requires IDENTITY_LOOKUP_KEY with at least 32 bytes.")
            if self.identity_encryption_key == self.identity_lookup_key:
                raise ValueError("Identity encryption and lookup keys must be independently generated.")
            if self.identity_expose_test_tokens:
                raise ValueError("Production must never expose identity test tokens.")
            disabled_capabilities = {
                "identity email delivery": self.identity_email_delivery_enabled,
                "object storage": self.object_storage_enabled,
                "cargo evidence retention activation": self.cargo_evidence_retention_activation_enabled,
                "cargo evidence deletion": self.cargo_evidence_deletion_enabled,
                "cargo evidence orphan cleanup": self.cargo_evidence_orphan_cleanup_enabled,
                "scheduler": self.scheduler_enabled,
                "notification dispatcher": self.notification_dispatcher_enabled,
                "email notifications": self.notifications_email_enabled,
                "SMS notifications": self.notifications_sms_enabled,
                "push notifications": self.notifications_push_enabled,
                "WhatsApp notifications": self.notifications_whatsapp_business_enabled,
                "Telegram notifications": self.notifications_telegram_enabled,
            }
            enabled = [name for name, is_enabled in disabled_capabilities.items() if is_enabled]
            if enabled:
                raise ValueError(
                    "Production synthetic-only runtime cannot enable side-effect capabilities: "
                    + ", ".join(enabled)
                )

        return self

    def should_use_secure_cookies(self, request_scheme: str) -> bool:
        """Honor explicit proxy/TLS configuration without trusting forwarded headers."""
        return self.secure_cookies or request_scheme.lower() == "https"

    @property
    def allowed_origins(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


settings = Settings()
