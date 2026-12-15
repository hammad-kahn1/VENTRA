"""JWT settings validation and env-file loading tests."""

import secrets
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings


def test_jwt_secret_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)

    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)

    assert "jwt_secret_key" in str(error.value).lower()


def test_jwt_secret_requires_at_least_32_bytes() -> None:
    weak_secret = secrets.token_urlsafe(12)

    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, jwt_secret_key=SecretStr(weak_secret))

    if weak_secret in str(error.value):
        pytest.fail("JWT settings validation exposed the submitted secret.")


def test_32_byte_jwt_secret_is_accepted() -> None:
    secret = "é" * 16

    settings = Settings(_env_file=None, jwt_secret_key=SecretStr(secret))

    assert len(settings.jwt_secret_key.get_secret_value().encode("utf-8")) == 32


def test_settings_load_jwt_secret_from_env_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = secrets.token_urlsafe(48)
    env_file = tmp_path / ".env.local"
    env_file.write_text(f"JWT_SECRET_KEY={secret}\n", encoding="utf-8")
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)

    settings = Settings(_env_file=env_file)

    if settings.jwt_secret_key.get_secret_value() != secret:
        pytest.fail("JWT_SECRET_KEY was not loaded from the supplied env file.")


def test_default_env_file_path_targets_backend_directory() -> None:
    env_files = Settings.model_config["env_file"]

    assert isinstance(env_files, tuple)
    assert env_files[-1].name == ".env.local"
    assert env_files[-1].parent.name == "backend"
