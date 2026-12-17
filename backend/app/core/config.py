"""Environment-backed settings with safe database target selection."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime settings loaded from environment or the ignored project .env."""

    database_url: str | None = None
    test_database_url: str | None = None
    database_target: Literal["local", "test", "hosted"] | None = None
    app_env: Literal["development", "test", "production"] = "development"
    public_origin: str | None = None
    llm_mode: Literal["replay", "live"] = "replay"
    llm_live_enabled: bool = False
    groq_api_key: SecretStr | None = None

    @model_validator(mode="after")
    def validate_live_mode(self) -> "Settings":
        if self.llm_mode == "live" and (not self.llm_live_enabled or not self.groq_api_key):
            raise ValueError("Live mode requires LLM_LIVE_ENABLED and GROQ_API_KEY")
        return self

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("database_url", "test_database_url")
    @classmethod
    def validate_postgres_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        url = make_url(value)
        if url.drivername != "postgresql+psycopg":
            raise ValueError("Database URLs must use postgresql+psycopg")
        return value

    def isolated_test_url(self) -> str:
        """Return only an explicit, distinct PostgreSQL test database URL."""
        if not self.test_database_url:
            raise ValueError("TEST_DATABASE_URL must point to an isolated test database")
        test_url = make_url(self.test_database_url)
        if "test" not in (test_url.database or "").lower():
            raise ValueError("The test database name must contain 'test'")
        if self.database_url and test_url == make_url(self.database_url):
            raise ValueError("TEST_DATABASE_URL must differ from DATABASE_URL")
        return self.test_database_url

    def migration_url(self) -> str:
        """Require explicit target intent before a schema-changing command."""
        if self.database_target == "test":
            return self.isolated_test_url()
        if self.database_target == "hosted" and self.database_url:
            url = make_url(self.database_url)
            if not (url.host or "").lower().endswith(".neon.tech"):
                raise ValueError("Hosted migrations are restricted to Neon PostgreSQL hosts")
            if url.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
                raise ValueError("Hosted Neon migrations require sslmode=require or stronger")
            if "test" in (url.database or "").lower():
                raise ValueError("Use DATABASE_TARGET=test for an isolated test database")
            return self.database_url
        if self.database_target != "local" or not self.database_url:
            raise ValueError("Set DATABASE_TARGET=local, test, or hosted before running migrations")
        url = make_url(self.database_url)
        if url.host not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Local migrations are restricted to a loopback PostgreSQL host")
        if "prod" in (url.database or "").lower():
            raise ValueError(
                "Refusing to run a local migration against a production-named database"
            )
        return self.database_url

    def account_provisioning_url(self) -> str:
        """Allow private account creation only on an explicit local or hosted target."""
        if not self.database_url:
            raise ValueError("DATABASE_URL must be configured before provisioning an account")
        url = make_url(self.database_url)
        database_name = (url.database or "").lower()
        if self.database_target == "local":
            if url.host not in {"localhost", "127.0.0.1", "::1"}:
                raise ValueError("Local account provisioning is restricted to loopback hosts")
            if "test" in database_name or "prod" in database_name:
                raise ValueError("Refusing account provisioning against a test or production DB")
            return self.database_url
        if self.database_target == "hosted":
            if not (url.host or "").lower().endswith(".neon.tech"):
                raise ValueError("Hosted account provisioning is restricted to Neon hosts")
            if url.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
                raise ValueError("Hosted Neon provisioning requires sslmode=require or stronger")
            if "test" in database_name:
                raise ValueError("Use DATABASE_TARGET=test for an isolated test database")
            return self.database_url
        raise ValueError("Set DATABASE_TARGET=local or hosted before provisioning an account")

    def allowed_origins(self) -> set[str]:
        """Return an exact origin allowlist; never reflect arbitrary browser origins."""
        if self.app_env != "production":
            return {
                "http://localhost:3000",
                "http://127.0.0.1:3000",
                "http://localhost:8000",
                "http://127.0.0.1:8000",
            }
        if not self.public_origin:
            return set()
        origin = self.public_origin.rstrip("/")
        parsed = urlsplit(origin)
        if (
            parsed.scheme.lower() != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            return set()
        return {f"https://{parsed.netloc.lower()}"}

    @property
    def secure_cookies(self) -> bool:
        """Use secure cookies outside explicit local/test development modes."""
        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cache process settings so URLs are not repeatedly parsed or logged."""
    return Settings()
