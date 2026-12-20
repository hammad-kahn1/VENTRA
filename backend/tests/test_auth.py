"""Authentication, request validation, and server-side permission tests."""

import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.passwords import hash_password
from app.database.base import Base
from app.database.session import get_db_session
from app.main import app
from app.models.identity import Permission, Role, RolePermission, User, UserRole


@pytest.fixture
def auth_client(monkeypatch: pytest.MonkeyPatch):
    test_secret = secrets.token_urlsafe(48)
    admin_password = secrets.token_urlsafe(24)
    monkeypatch.setenv("JWT_SECRET_KEY", test_secret)
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
    get_settings.cache_clear()

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

    with factory() as session, session.begin():
        admin_role = Role(name="admin", description="test administrator")
        user_role = Role(name="user", description="test user")
        create_users = Permission(code="users:create")
        read_self = Permission(code="users:read:self")
        session.add_all([admin_role, user_role, create_users, read_self])
        session.flush()
        session.add_all(
            [
                RolePermission(role_id=admin_role.id, permission_id=create_users.id),
                RolePermission(role_id=admin_role.id, permission_id=read_self.id),
                RolePermission(role_id=user_role.id, permission_id=read_self.id),
            ]
        )
        admin = User(
            email="admin@example.com",
            hashed_password=hash_password(admin_password),
        )
        session.add(admin)
        session.flush()
        session.add(UserRole(user_id=admin.id, role_id=admin_role.id))

    def override_database_session():
        with factory() as session, session.begin():
            yield session

    prior_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db_session] = override_database_session
    with TestClient(app) as client:
        yield client, factory, test_secret, admin_password
    app.dependency_overrides.clear()
    app.dependency_overrides.update(prior_overrides)
    engine.dispose()
    get_settings.cache_clear()


def login(client: TestClient, email: str, password: str) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_login_and_profile_do_not_expose_password_hash(auth_client) -> None:
    client, _, _, admin_password = auth_client

    token = login(client, "admin@example.com", admin_password)
    response = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    assert response.json()["email"] == "admin@example.com"
    assert "hashed_password" not in response.json()
    assert "password" not in response.json()


def test_public_setup_is_closed_once_any_account_exists(auth_client) -> None:
    client, _, _, _ = auth_client

    status_response = client.get("/api/v1/auth/setup-status")
    setup_response = client.post(
        "/api/v1/auth/setup",
        json={
            "company": {"company_name": "Another Company"},
            "administrator_email": "public-admin@example.com",
            "administrator_password": secrets.token_urlsafe(20),
        },
    )

    assert status_response.status_code == 200
    assert status_response.json() == {
        "setup_required": False,
        "company_profile_configured": False,
    }
    assert setup_response.status_code == 409


def test_notification_preferences_are_authenticated_and_scoped_to_each_account(auth_client) -> None:
    client, _, _, admin_password = auth_client
    anonymous = client.get("/api/v1/notifications/preferences")
    assert anonymous.status_code == 401

    admin_token = login(client, "admin@example.com", admin_password)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    defaults = client.get("/api/v1/notifications/preferences", headers=admin_headers)
    assert defaults.status_code == 200
    assert defaults.json()["email_enabled"] is False
    assert defaults.json()["in_app_enabled"] is True
    assert defaults.json()["updated_at"] is None

    saved = client.put(
        "/api/v1/notifications/preferences",
        headers=admin_headers,
        json={"email_enabled": True, "in_app_enabled": False},
    )
    assert saved.status_code == 200
    assert saved.json()["email_enabled"] is True
    assert saved.json()["in_app_enabled"] is False
    assert saved.json()["updated_at"] is not None

    member_password = secrets.token_urlsafe(24)
    created = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={"email": "preferences-member@example.com", "password": member_password},
    )
    assert created.status_code == 201
    member_token = login(client, "preferences-member@example.com", member_password)
    member_preferences = client.get(
        "/api/v1/notifications/preferences",
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert member_preferences.status_code == 200
    assert member_preferences.json()["email_enabled"] is False
    assert member_preferences.json()["in_app_enabled"] is True


def test_admin_can_create_user_with_only_a_password_hash(auth_client) -> None:
    client, factory, _, admin_password = auth_client
    token = login(client, "admin@example.com", admin_password)
    user_password = secrets.token_urlsafe(24)

    response = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {token}"},
        json={"email": "New.User@example.com", "password": user_password},
    )

    assert response.status_code == 201
    assert response.json()["email"] == "new.user@example.com"
    assert "hashed_password" not in response.json()
    with factory() as session:
        user = session.query(User).filter_by(email="new.user@example.com").one()
        assert user.hashed_password.startswith("$argon2id$")
        if user.hashed_password == user_password:
            pytest.fail("The submitted password was stored without hashing.")


def test_user_registration_requires_server_side_permission(auth_client) -> None:
    client, _, _, admin_password = auth_client
    member_password = secrets.token_urlsafe(24)
    anonymous = client.post(
        "/api/v1/users",
        json={"email": "new@example.com", "password": secrets.token_urlsafe(24)},
    )
    assert anonymous.status_code == 401

    admin_token = login(client, "admin@example.com", admin_password)
    created = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"email": "member@example.com", "password": member_password},
    )
    assert created.status_code == 201

    member_token = login(client, "member@example.com", member_password)
    denied = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {member_token}"},
        json={"email": "another@example.com", "password": secrets.token_urlsafe(24)},
    )
    assert denied.status_code == 403


def test_logout_revokes_token(auth_client) -> None:
    client, _, _, admin_password = auth_client
    token = login(client, "admin@example.com", admin_password)
    headers = {"Authorization": f"Bearer {token}"}

    response = client.post("/api/v1/auth/logout", headers=headers)
    after_logout = client.get("/api/v1/auth/me", headers=headers)

    assert response.status_code == 200
    assert response.json() == {"status": "logged_out"}
    assert after_logout.status_code == 401


def test_expired_access_token_is_rejected(auth_client) -> None:
    client, _, secret, _ = auth_client
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "jti": uuid.uuid4().hex,
            "iat": now - timedelta(minutes=2),
            "exp": now - timedelta(minutes=1),
            "type": "access",
        },
        secret,
        algorithm="HS256",
    )

    response = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401


def test_tampered_access_token_is_rejected(auth_client) -> None:
    client, _, _, admin_password = auth_client
    token = login(client, "admin@example.com", admin_password)
    header, payload, signature = token.split(".")
    replacement = "A" if signature[0] != "A" else "B"
    tampered_token = f"{header}.{payload}.{replacement}{signature[1:]}"

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tampered_token}"},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or expired credentials."}


def test_missing_and_malformed_bearer_credentials_are_safe(auth_client) -> None:
    client, _, _, _ = auth_client
    missing = client.get("/api/v1/auth/me")
    malformed_token = "not-a-valid-access-token"
    malformed = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {malformed_token}"},
    )

    assert missing.status_code == malformed.status_code == 401
    assert missing.json() == malformed.json()
    if malformed_token in malformed.text or "hashed_password" in malformed.text:
        pytest.fail("Authentication error exposed credentials or password fields.")


def test_login_validation_does_not_reflect_submitted_password(auth_client) -> None:
    client, _, _, _ = auth_client
    sensitive_input = secrets.token_urlsafe(24)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "not-an-email", "password": sensitive_input},
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Request validation failed."}
    if sensitive_input in response.text:
        pytest.fail("Validation response reflected a submitted password.")


def test_invalid_login_uses_generic_response(auth_client) -> None:
    client, _, _, _ = auth_client
    unknown_password = secrets.token_urlsafe(24)
    incorrect_password = secrets.token_urlsafe(24)

    unknown_user = client.post(
        "/api/v1/auth/login",
        json={"email": "unknown@example.com", "password": unknown_password},
    )
    wrong_password = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": incorrect_password},
    )

    assert unknown_user.status_code == wrong_password.status_code == 401
    assert unknown_user.json() == wrong_password.json()
    assert unknown_user.json() == {"detail": "Invalid email or password."}
    if any(
        value in body
        for value in (unknown_password, incorrect_password, "hashed_password")
        for body in (unknown_user.text, wrong_password.text)
    ):
        pytest.fail("Login error response reflected submitted credentials.")
