"""Provide an ephemeral signing key when running tests without local secrets."""

import os
import secrets

import pytest

os.environ.setdefault("JWT_SECRET_KEY", secrets.token_urlsafe(48))
# Environment variables take precedence over backend/.env.local, so a local
# APP_ENV=production cannot change test behaviour.
os.environ.setdefault("APP_ENV", "test")


@pytest.fixture(autouse=True)
def _reset_login_throttle():
    """Login throttling is process-global; isolate it between tests."""
    from app.core.rate_limit import login_throttle

    login_throttle.reset()
    yield
    login_throttle.reset()


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch):
    """An isolated SQLite-backed API with an all-permission admin and a plain member."""
    from app.core.config import get_settings
    from app.main import app
    from support import build_harness

    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_urlsafe(48))
    get_settings.cache_clear()
    built, engine = build_harness(app)
    yield built
    app.dependency_overrides.clear()
    engine.dispose()
    get_settings.cache_clear()
