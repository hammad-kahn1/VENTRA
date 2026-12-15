"""Environment-based application settings."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Settings loaded from environment variables and backend-local env files."""

    app_name: str = "VENTRA API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: SecretStr | None = None
    database_url_unpooled: SecretStr | None = None
    jwt_secret_key: SecretStr
    jwt_access_token_expire_minutes: int = Field(default=15, ge=1, le=1440)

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


@lru_cache
def get_settings() -> Settings:
    """Return one cached settings instance for the application process."""
    return Settings()
