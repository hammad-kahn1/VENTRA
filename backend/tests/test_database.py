"""Tests for database configuration and safe health checks."""

from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.database import session as database_session


def test_settings_load_database_urls_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql://app:secret@db.example.test/ventra?sslmode=require"
    )
    monkeypatch.setenv(
        "DATABASE_URL_UNPOOLED",
        "postgresql://app:secret@direct.example.test/ventra?sslmode=require",
    )
    get_settings.cache_clear()

    settings = get_settings()

    assert isinstance(settings.database_url, SecretStr)
    assert settings.database_url.get_secret_value().startswith("postgresql://")
    assert settings.database_url_unpooled.get_secret_value().startswith("postgresql://")
    get_settings.cache_clear()


def test_engine_normalizes_postgres_url_without_connecting(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(database_url="postgresql://app:secret@db.example.test/ventra")
    monkeypatch.setattr(database_session, "get_settings", lambda: settings)
    create_engine = MagicMock(return_value=object())
    monkeypatch.setattr(database_session, "create_engine", create_engine)
    database_session.get_engine.cache_clear()

    database_session.get_engine()

    url = create_engine.call_args.args[0]
    assert url.drivername == "postgresql+psycopg"
    assert create_engine.call_args.kwargs == {"pool_pre_ping": True}


def test_engine_requires_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        database_session,
        "get_settings",
        lambda: Settings(database_url=None, database_url_unpooled=None, _env_file=None),
    )
    database_session.get_engine.cache_clear()

    with pytest.raises(RuntimeError, match="DATABASE_URL must be configured"):
        database_session.get_engine()


def test_session_dependency_closes_session(monkeypatch: pytest.MonkeyPatch) -> None:
    session = MagicMock()
    session_context = MagicMock()
    session_context.__enter__.return_value = session
    monkeypatch.setattr(
        database_session, "get_session_factory", lambda: lambda: session_context
    )

    dependency = database_session.get_db_session()
    assert next(dependency) is session
    with pytest.raises(StopIteration):
        next(dependency)

    session_context.__exit__.assert_called_once_with(None, None, None)


def test_connectivity_check_runs_only_select_one(monkeypatch: pytest.MonkeyPatch) -> None:
    connection = MagicMock()
    connection_context = MagicMock()
    connection_context.__enter__.return_value = connection
    engine = MagicMock()
    engine.connect.return_value = connection_context
    monkeypatch.setattr(database_session, "get_engine", lambda: engine)

    assert database_session.check_database_connection() is True
    assert str(connection.execute.call_args.args[0]) == "SELECT 1"


def test_connectivity_check_hides_database_error(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = MagicMock()
    engine.connect.side_effect = SQLAlchemyError("sensitive driver detail")
    monkeypatch.setattr(database_session, "get_engine", lambda: engine)

    assert database_session.check_database_connection() is False


def test_database_health_endpoint_returns_generic_status(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from app import main

    client = TestClient(main.app)
    monkeypatch.setattr(main, "check_database_connection", lambda: False)

    response = client.get("/health/database")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
