"""Transaction safety, headers, CORS, configuration, tokens, throttling, and accounts."""

import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import create_engine, select, text

from app.core.config import Settings, get_settings
from app.core.tokens import JWT_ALGORITHM, create_access_token
from app.database import session as database_session
from app.database.session import get_db_session
from app.main import app, create_app
from app.models.audit_log import AuditLog
from app.models.identity import Role, User, UserRole
from support import build_harness, iter_api_routes


def _settings(**overrides) -> Settings:
    values = {"jwt_secret_key": SecretStr(secrets.token_urlsafe(48)), "app_env": "test"}
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture
def harness(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_urlsafe(48))
    get_settings.cache_clear()
    built, engine = build_harness(app)
    yield built
    app.dependency_overrides.clear()
    engine.dispose()
    get_settings.cache_clear()


# --- Transaction boundaries -------------------------------------------------


def test_every_database_dependency_commits_before_the_response() -> None:
    """A late commit would let a failed COMMIT still return a success response."""

    def session_dependencies(dependant):
        for dependency in dependant.dependencies:
            if dependency.call is get_db_session:
                yield dependency
            yield from session_dependencies(dependency)

    checked = 0
    for route in iter_api_routes(app):
        for dependency in session_dependencies(route.dependant):
            assert dependency.scope == "function", route.path
            checked += 1
    assert checked > 50


def test_commit_failure_returns_error_instead_of_success(harness) -> None:
    headers = harness.admin_headers()

    class CommitFailed(Exception):
        pass

    def failing_commit_session():
        with harness.factory() as session:
            session.begin()
            yield session
            session.rollback()
            raise CommitFailed("deferred constraint violated")

    app.dependency_overrides[get_db_session] = failing_commit_session
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(
        "/api/v1/customers", json={"name": "Never Persisted"}, headers=headers
    )
    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred."}
    assert "deferred" not in response.text


# --- Headers, CORS, docs ----------------------------------------------------


def test_security_headers_and_request_id() -> None:
    client = TestClient(create_app(_settings()))
    response = client.get("/health", headers={"X-Request-ID": "trace-1234567"})
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]
    assert "Strict-Transport-Security" not in response.headers
    assert response.headers["X-Request-ID"] == "trace-1234567"

    injected = client.get("/health", headers={"X-Request-ID": "bad id\twith spaces"})
    assert injected.headers["X-Request-ID"] != "bad id\twith spaces"
    assert len(injected.headers["X-Request-ID"]) == 32

    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "Content-Security-Policy" not in docs.headers


def test_production_sends_hsts_and_hides_docs() -> None:
    settings = _settings(
        app_env="production", database_url=SecretStr("postgresql://u:p@db.example.test/v")
    )
    client = TestClient(create_app(settings))
    response = client.get("/health")
    assert response.headers["Strict-Transport-Security"].startswith("max-age=")
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_cors_allows_only_configured_origins() -> None:
    client = TestClient(create_app(_settings(cors_allowed_origins="https://app.example.com/")))
    preflight = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "Authorization, Content-Type, Idempotency-Key",
    }
    allowed = client.options(
        "/api/v1/auth/login", headers={"Origin": "https://app.example.com", **preflight}
    )
    assert allowed.status_code == 200
    assert allowed.headers["Access-Control-Allow-Origin"] == "https://app.example.com"
    assert "Access-Control-Allow-Credentials" not in allowed.headers

    denied = client.options(
        "/api/v1/auth/login", headers={"Origin": "https://evil.example.com", **preflight}
    )
    assert "Access-Control-Allow-Origin" not in denied.headers

    no_cors = TestClient(create_app(_settings()))
    simple = no_cors.get("/health", headers={"Origin": "https://app.example.com"})
    assert "Access-Control-Allow-Origin" not in simple.headers


def test_unhandled_errors_are_logged_with_request_id_but_not_exposed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    application = create_app(_settings())

    @application.get("/boom")
    def boom() -> None:
        raise RuntimeError("internal detail: password=hunter2")

    client = TestClient(application, raise_server_exceptions=False)
    with caplog.at_level(logging.ERROR, logger="app.main"):
        response = client.get("/boom", headers={"X-Request-ID": "trace-boom-001"})
    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred."}
    assert "hunter2" not in response.text
    assert response.headers["X-Request-ID"] == "trace-boom-001"
    assert any(record.request_id == "trace-boom-001" for record in caplog.records)


# --- Configuration ----------------------------------------------------------


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"app_env": "production"}, "DATABASE_URL"),
        (
            {"app_env": "production", "cors_allowed_origins": "*",
             "database_url": SecretStr("postgresql://u:p@h/d")},
            "cannot be '*'",
        ),
        (
            {"app_env": "production", "cors_allowed_origins": "http://app.example.com",
             "database_url": SecretStr("postgresql://u:p@h/d")},
            "https",
        ),
        ({"cors_allowed_origins": "app.example.com"}, "origins"),
        ({"cors_allowed_origins": "https://app.example.com/path"}, "origins"),
        ({"app_env": "prod"}, "app_env"),
        ({"api_v1_prefix": "api/v1"}, "API_V1_PREFIX"),
    ],
)
def test_unsafe_configuration_is_rejected(overrides, message) -> None:
    secret = secrets.token_urlsafe(48)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, jwt_secret_key=SecretStr(secret), **overrides)
    assert message in str(error.value)
    assert secret not in str(error.value)
    assert "u:p@h" not in str(error.value)


def test_development_defaults_keep_docs_and_parse_origins() -> None:
    settings = _settings(cors_allowed_origins=" https://a.example.com , http://localhost:5173 ")
    assert settings.cors_origins == ["https://a.example.com", "http://localhost:5173"]
    assert settings.api_docs_enabled is True
    assert _settings(app_env="production", database_url=SecretStr("postgresql://u:p@h/d"),
                     enable_api_docs=True).api_docs_enabled is True


# --- Readiness --------------------------------------------------------------


def test_readiness_requires_the_deployed_migration_head(monkeypatch, tmp_path) -> None:
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'ready.sqlite'}")
    monkeypatch.setattr(database_session, "get_engine", lambda: engine)
    head = database_session.expected_migration_head()
    assert head is not None

    assert database_session.check_database_readiness() == "unavailable"
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32))"))
        connection.execute(text("INSERT INTO alembic_version VALUES ('20261216_01')"))
    assert database_session.check_database_readiness() == "migrations_pending"
    with engine.begin() as connection:
        connection.execute(text("UPDATE alembic_version SET version_num = :head"), {"head": head})
    assert database_session.check_database_readiness() == "ok"

    client = TestClient(create_app(_settings()))
    assert client.get("/health/ready").json() == {"status": "ok"}
    engine.dispose()


def test_readiness_endpoint_reports_unavailable(monkeypatch) -> None:
    import app.main as main

    monkeypatch.setattr(main, "check_database_readiness", lambda: "migrations_pending")
    response = TestClient(create_app(_settings())).get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "migrations_pending"}


# --- Token validation -------------------------------------------------------


def _forged(claims: dict) -> str:
    now = datetime.now(timezone.utc)
    base = {
        "sub": str(uuid.uuid4()), "jti": uuid.uuid4().hex, "iat": now, "nbf": now,
        "exp": now + timedelta(minutes=5), "iss": "ventra-api", "aud": "ventra-api",
        "type": "access", "ver": 0,
    }
    base.update(claims)
    base = {key: value for key, value in base.items() if value is not None}
    return jwt.encode(base, get_settings().jwt_secret_key.get_secret_value(), algorithm=JWT_ALGORITHM)


@pytest.mark.parametrize(
    "claims",
    [
        {"iss": "someone-else"},
        {"aud": "another-api"},
        {"ver": None},
        {"ver": "0"},
        {"type": "refresh"},
        {"exp": datetime.now(timezone.utc) - timedelta(seconds=5)},
    ],
)
def test_tokens_with_invalid_claims_are_rejected(harness, claims) -> None:
    with harness.factory() as session:
        admin_id = session.scalar(select(User.id).where(User.email == harness.admin_email))
    token = _forged({"sub": str(admin_id), **claims})
    response = harness.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_alg_none_and_wrong_key_tokens_are_rejected(harness) -> None:
    with harness.factory() as session:
        admin_id = session.scalar(select(User.id).where(User.email == harness.admin_email))
    unsigned = jwt.encode({"sub": str(admin_id), "type": "access"}, None, algorithm="none")
    wrong_key = jwt.encode(
        {"sub": str(admin_id), "jti": "x", "iat": 1, "exp": 4102444800, "type": "access",
         "iss": "ventra-api", "aud": "ventra-api", "ver": 0},
        secrets.token_urlsafe(48), algorithm=JWT_ALGORITHM,
    )
    for token in (unsigned, wrong_key):
        response = harness.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401


# --- Login throttling -------------------------------------------------------


def test_repeated_failed_logins_are_throttled_per_account(harness) -> None:
    client = harness.client
    for _ in range(5):
        response = client.post(
            "/api/v1/auth/login", json={"email": harness.admin_email, "password": "wrong-password"}
        )
        assert response.status_code == 401
    throttled = client.post(
        "/api/v1/auth/login",
        json={"email": harness.admin_email.upper(), "password": harness.admin_password},
    )
    assert throttled.status_code == 429
    assert int(throttled.headers["Retry-After"]) > 0
    assert harness.admin_password not in throttled.text

    # Other accounts are unaffected.
    assert harness.member_headers()

    with harness.factory() as session:
        events = session.scalars(
            select(AuditLog).where(AuditLog.action == "auth.login_throttled")
        ).all()
    assert len(events) == 1
    assert events[0].entity_id is None
    assert events[0].event_metadata == {"reason": "too_many_attempts"}


def test_successful_login_resets_failure_count(harness) -> None:
    for _ in range(4):
        harness.client.post(
            "/api/v1/auth/login", json={"email": harness.member_email, "password": "nope-nope"}
        )
    harness.member_headers()
    for _ in range(4):
        response = harness.client.post(
            "/api/v1/auth/login", json={"email": harness.member_email, "password": "nope-nope"}
        )
        assert response.status_code == 401


# --- Password change and token versioning -----------------------------------


def test_password_change_revokes_all_existing_tokens(harness) -> None:
    first = harness.member_headers()
    second = harness.member_headers()
    new_password = secrets.token_urlsafe(24)

    wrong = harness.client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "not-the-password", "new_password": new_password},
        headers=first,
    )
    assert wrong.status_code == 400
    same = harness.client.post(
        "/api/v1/auth/change-password",
        json={"current_password": harness.member_password, "new_password": harness.member_password},
        headers=first,
    )
    assert same.status_code == 400
    short = harness.client.post(
        "/api/v1/auth/change-password",
        json={"current_password": harness.member_password, "new_password": "short"},
        headers=first,
    )
    assert short.status_code == 422
    assert harness.member_password not in short.text

    changed = harness.client.post(
        "/api/v1/auth/change-password",
        json={"current_password": harness.member_password, "new_password": new_password},
        headers=first,
    )
    assert changed.status_code == 200
    assert changed.json() == {"status": "password_changed"}
    for stale in (first, second):
        assert harness.client.get("/api/v1/auth/me", headers=stale).status_code == 401

    old_login = harness.client.post(
        "/api/v1/auth/login", json={"email": harness.member_email, "password": harness.member_password}
    )
    assert old_login.status_code == 401
    fresh = harness.login(harness.member_email, new_password)
    assert harness.client.get("/api/v1/auth/me", headers=fresh).status_code == 200

    with harness.factory() as session:
        event = session.scalar(select(AuditLog).where(AuditLog.action == "user.password_changed"))
        stored_hash = session.scalar(select(User.hashed_password).where(User.email == harness.member_email))
    assert event.event_metadata == {}
    assert new_password not in stored_hash


def test_password_change_attempts_are_throttled(harness) -> None:
    headers = harness.member_headers()
    for _ in range(5):
        harness.client.post(
            "/api/v1/auth/change-password",
            json={"current_password": "guess-guess", "new_password": secrets.token_urlsafe(24)},
            headers=headers,
        )
    response = harness.client.post(
        "/api/v1/auth/change-password",
        json={"current_password": harness.member_password, "new_password": secrets.token_urlsafe(24)},
        headers=headers,
    )
    assert response.status_code == 429


# --- User administration and last-administrator protection -------------------


def test_user_listing_requires_permission_and_hides_secrets(harness) -> None:
    admin = harness.admin_headers()
    member = harness.member_headers()
    assert harness.client.get("/api/v1/users", headers=member).status_code == 403
    listing = harness.client.get("/api/v1/users", headers=admin)
    assert listing.status_code == 200
    assert {row["email"] for row in listing.json()} == {harness.admin_email, harness.member_email}
    for row in listing.json():
        assert set(row) == {
            "id", "email", "full_name", "job_title", "phone", "is_active", "role_names", "created_at",
        }
    detail = harness.client.get(f"/api/v1/users/{harness.ids['member_id']}", headers=admin)
    assert detail.status_code == 200
    assert "hashed_password" not in detail.text and "token_version" not in detail.text
    missing = harness.client.get(f"/api/v1/users/{uuid.uuid4()}", headers=admin)
    assert missing.status_code == 404


def test_deactivation_blocks_access_and_reactivation_does_not_revive_tokens(harness) -> None:
    admin = harness.admin_headers()
    member = harness.member_headers()
    member_id = harness.ids["member_id"]

    forbidden = harness.client.post(f"/api/v1/users/{member_id}/deactivate", headers=member)
    assert forbidden.status_code == 403

    response = harness.client.post(f"/api/v1/users/{member_id}/deactivate", headers=admin)
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert harness.client.get("/api/v1/auth/me", headers=member).status_code == 401
    login = harness.client.post(
        "/api/v1/auth/login", json={"email": harness.member_email, "password": harness.member_password}
    )
    assert login.status_code == 401
    again = harness.client.post(f"/api/v1/users/{member_id}/deactivate", headers=admin)
    assert again.status_code == 409

    reactivated = harness.client.post(f"/api/v1/users/{member_id}/activate", headers=admin)
    assert reactivated.status_code == 200
    assert harness.client.get("/api/v1/auth/me", headers=member).status_code == 401
    assert harness.member_headers()

    with harness.factory() as session:
        actions = session.scalars(
            select(AuditLog.action).where(AuditLog.entity_id == str(member_id))
        ).all()
    assert "user.deactivated" in actions and "user.activated" in actions


def test_last_active_administrator_is_protected(harness) -> None:
    admin = harness.admin_headers()
    admin_id = harness.ids["admin_id"]
    admin_role_id = harness.ids["admin_role_id"]

    self_deactivation = harness.client.post(f"/api/v1/users/{admin_id}/deactivate", headers=admin)
    assert self_deactivation.status_code == 409
    role_removal = harness.client.delete(
        f"/api/v1/users/{admin_id}/roles/{admin_role_id}", headers=admin
    )
    assert role_removal.status_code == 409

    # Promote the member to a second administrator, then the first may be deactivated
    # by the second, but the second can no longer be removed.
    member_id = harness.ids["member_id"]
    promote = harness.client.post(
        f"/api/v1/users/{member_id}/roles", json={"role_id": str(admin_role_id)}, headers=admin
    )
    assert promote.status_code == 201
    second_admin = harness.member_headers()
    deactivate_first = harness.client.post(
        f"/api/v1/users/{admin_id}/deactivate", headers=second_admin
    )
    assert deactivate_first.status_code == 200
    remove_second = harness.client.delete(
        f"/api/v1/users/{member_id}/roles/{admin_role_id}", headers=second_admin
    )
    assert remove_second.status_code == 409

    with harness.factory() as session:
        active_admins = session.scalars(
            select(User.id)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(Role.name == "admin", User.is_active.is_(True))
        ).all()
    assert active_admins == [member_id]


def test_three_segment_report_permissions_can_be_delegated(harness) -> None:
    admin = harness.admin_headers()
    member = harness.member_headers()
    assert harness.client.get("/api/v1/reports/sales", headers=member).status_code == 403
    grant = harness.client.post(
        f"/api/v1/roles/{harness.ids['member_role_id']}/permissions",
        json={"permission_code": "reports:sales:read"},
        headers=admin,
    )
    assert grant.status_code == 201, grant.text
    assert harness.client.get("/api/v1/reports/sales", headers=member).status_code == 200
    invalid = harness.client.post(
        f"/api/v1/roles/{harness.ids['member_role_id']}/permissions",
        json={"permission_code": "a:b:c:d"},
        headers=admin,
    )
    assert invalid.status_code == 422


def test_tokens_issued_for_an_old_version_are_rejected(harness) -> None:
    with harness.factory() as session, session.begin():
        member = session.scalar(select(User).where(User.email == harness.member_email))
        member.token_version = 3
        member_id = member.id
    stale = create_access_token(member_id, 2).token
    current = create_access_token(member_id, 3).token
    assert harness.client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {stale}"}
    ).status_code == 401
    assert harness.client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {current}"}
    ).status_code == 200


def test_logout_purges_only_expired_revocations(harness) -> None:
    from app.models.identity import RevokedToken

    now = datetime.now(timezone.utc)
    member_id = harness.ids["member_id"]
    with harness.factory() as session, session.begin():
        session.add_all([
            RevokedToken(jti="expired-token-0001", user_id=member_id, expires_at=now - timedelta(minutes=1)),
            RevokedToken(jti="live-token-0001", user_id=member_id, expires_at=now + timedelta(minutes=10)),
        ])
    headers = harness.member_headers()
    assert harness.client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    with harness.factory() as session:
        remaining = set(session.scalars(select(RevokedToken.jti)).all())
    assert "expired-token-0001" not in remaining
    assert "live-token-0001" in remaining
    assert len(remaining) == 2  # the live record plus the token just revoked
    assert harness.client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_production_rejects_placeholder_jwt_secrets() -> None:
    for weak in ("a" * 48, "replace-me" * 4, "secretsecretsecretsecretsecret!!"):
        with pytest.raises(ValidationError) as error:
            Settings(_env_file=None, app_env="production", jwt_secret_key=SecretStr(weak),
                     database_url=SecretStr("postgresql://u:p@h/d"))
        assert "placeholder" in str(error.value)
        assert weak not in str(error.value)
    strong = secrets.token_urlsafe(48)
    assert Settings(_env_file=None, app_env="production", jwt_secret_key=SecretStr(strong),
                    database_url=SecretStr("postgresql://u:p@h/d")).is_production


def test_production_accepts_common_random_key_formats() -> None:
    for _ in range(200):
        for key in (secrets.token_hex(32), secrets.token_urlsafe(48)):
            settings = Settings(_env_file=None, app_env="production", jwt_secret_key=SecretStr(key),
                                database_url=SecretStr("postgresql://u:p@h/d"))
            assert settings.is_production
