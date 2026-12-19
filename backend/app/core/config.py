"""Environment-based application settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]

AppEnvironment = Literal["development", "test", "staging", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Settings loaded from environment variables and backend-local env files."""

    app_name: str = "VENTRA API"
    app_env: AppEnvironment = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: SecretStr | None = None
    database_url_unpooled: SecretStr | None = None
    jwt_secret_key: SecretStr
    jwt_access_token_expire_minutes: int = Field(default=15, ge=1, le=1440)

    # Comma-separated list of exact browser origins allowed to call the API.
    cors_allowed_origins: str = ""
    # Interactive /docs and /openapi.json; defaults to off in production.
    enable_api_docs: bool | None = None
    log_level: LogLevel = "INFO"

    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_max_overflow: int = Field(default=5, ge=0, le=50)
    database_pool_timeout_seconds: int = Field(default=30, ge=1, le=300)
    database_pool_recycle_seconds: int = Field(default=300, ge=30, le=86400)
    database_connect_timeout_seconds: int = Field(default=10, ge=1, le=120)
    # Escape hatch for poolers that reject server-side prepared statements.
    database_disable_prepared_statements: bool = False

    # Failed logins allowed per account within the window before HTTP 429.
    login_rate_limit_attempts: int = Field(default=5, ge=1, le=100)
    login_rate_limit_window_seconds: int = Field(default=300, ge=10, le=86400)

    model_config = SettingsConfigDict(
        env_file=(_BACKEND_DIR / ".env", _BACKEND_DIR / ".env.local"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("jwt_secret_key")
    @classmethod
    def require_32_bytes_of_jwt_secret(cls, value: SecretStr) -> SecretStr:
        """Reject weak signing material without including it in validation errors."""
        if len(value.get_secret_value().encode("utf-8")) < 32:
            raise ValueError("JWT_SECRET_KEY must contain at least 32 bytes.")
        return value

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        if not value.startswith("/") or value.endswith("/") or " " in value:
            raise ValueError("API_V1_PREFIX must start with '/' and not end with '/'.")
        return value

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_origins(self) -> list[str]:
        """Parsed CORS origins with surrounding whitespace and trailing slashes removed."""
        return [
            origin.strip().rstrip("/")
            for origin in self.cors_allowed_origins.split(",")
            if origin.strip()
        ]

    @property
    def api_docs_enabled(self) -> bool:
        if self.enable_api_docs is not None:
            return self.enable_api_docs
        return not self.is_production

    @model_validator(mode="after")
    def validate_deployment_settings(self) -> "Settings":
        """Fail fast on unsafe combinations; messages never include secret values."""
        for origin in self.cors_origins:
            if origin == "*":
                if self.is_production:
                    raise ValueError("CORS_ALLOWED_ORIGINS cannot be '*' in production.")
                continue
            parts = urlsplit(origin)
            if parts.scheme not in {"http", "https"} or not parts.netloc or parts.path:
                raise ValueError(
                    "CORS_ALLOWED_ORIGINS entries must be origins such as https://app.example.com."
                )
            if self.is_production and parts.scheme != "https":
                raise ValueError("CORS_ALLOWED_ORIGINS must use https in production.")
        if self.is_production and self.database_url is None:
            raise ValueError("DATABASE_URL must be configured in production.")
        if self.is_production and len(set(self.jwt_secret_key.get_secret_value())) < 10:
            # Catches repeated-character or word placeholders; generated keys pass easily.
            raise ValueError("JWT_SECRET_KEY looks like a placeholder; generate a random key.")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return one cached settings instance for the application process."""
    return Settings()
