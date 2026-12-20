"""One-time public setup tests for the single-company installation."""

import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.passwords import verify_password
from app.models.audit_log import AuditLog
from app.database.base import Base
from app.database.session import get_db_session
from app.main import app
from app.models.company_profile import CompanyProfile
from app.models.identity import Permission, Role, RolePermission, User, UserRole
from app.reset_admin_password import reset_admin_password


@pytest.fixture
def setup_client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_urlsafe(48))
    get_settings.cache_clear()
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    with factory() as session, session.begin():
        admin_role = Role(name="admin", description="Administrator")
        user_role = Role(name="user")
        read_self = Permission(code="users:read:self")
        session.add_all([admin_role, user_role, read_self])
        session.flush()
        session.add(RolePermission(role_id=admin_role.id, permission_id=read_self.id))

    def override_session():
        with factory() as session, session.begin():
            yield session

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db_session] = override_session
    with TestClient(app) as client:
        yield client, factory
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)
    engine.dispose()
    get_settings.cache_clear()


def setup_payload(email: str = "owner@example.com", password: str | None = None) -> dict[str, object]:
    return {
        "company": {
            "company_name": "Northwind Tools",
            "legal_name": "Northwind Tools Limited",
            "email": "office@northwind.example",
            "business_address": "11 Market Road",
        },
        "administrator_email": email,
        "administrator_password": password or secrets.token_urlsafe(20),
    }


def test_first_run_setup_creates_company_admin_and_authenticated_session(setup_client) -> None:
    client, factory = setup_client
    payload = setup_payload()
    response = client.post("/api/v1/auth/setup", json=payload)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["company"]["company_name"] == "Northwind Tools"
    assert body["administrator"]["email"] == "owner@example.com"
    assert "hashed_password" not in body["administrator"]
    profile_status = client.get("/api/v1/auth/setup-status")
    assert profile_status.json() == {
        "setup_required": False,
        "company_profile_configured": True,
    }
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    with factory() as session:
        administrator = session.scalar(select(User).where(User.email == "owner@example.com"))
        profile = session.get(CompanyProfile, 1)
        assert profile is not None
        assert administrator is not None
        assert verify_password(str(payload["administrator_password"]), administrator.hashed_password)
        assert session.scalar(
            select(UserRole).where(UserRole.user_id == administrator.id)
        ) is not None


def test_setup_is_one_time_and_duplicate_submission_does_not_create_another_account(setup_client) -> None:
    client, factory = setup_client
    assert client.post("/api/v1/auth/setup", json=setup_payload()).status_code == 201

    duplicate = client.post(
        "/api/v1/auth/setup",
        json=setup_payload(email="second-owner@example.com"),
    )

    assert duplicate.status_code == 409
    with factory() as session:
        assert session.scalar(select(User.id).where(User.email == "second-owner@example.com")) is None
        assert session.scalar(select(User.id)) is not None
        assert session.get(CompanyProfile, 1) is not None


def test_existing_company_profile_also_closes_public_setup(setup_client) -> None:
    client, factory = setup_client
    with factory() as session, session.begin():
        session.add(CompanyProfile(id=1, company_name="Already Set Up"))

    assert client.get("/api/v1/auth/setup-status").json() == {
        "setup_required": False,
        "company_profile_configured": True,
    }
    response = client.post("/api/v1/auth/setup", json=setup_payload())
    assert response.status_code == 409
    with factory() as session:
        assert session.scalar(select(User.id)) is None
        assert session.get(CompanyProfile, 1).company_name == "Already Set Up"


def test_existing_admin_without_company_closes_public_setup_and_reports_missing_profile(setup_client) -> None:
    client, factory = setup_client
    with factory() as session, session.begin():
        admin_role = session.scalar(select(Role).where(Role.name == "admin"))
        administrator = User(email="bootstrap-admin@example.com", hashed_password="not-a-real-hash")
        session.add(administrator)
        session.flush()
        session.add(UserRole(user_id=administrator.id, role_id=admin_role.id))

    assert client.get("/api/v1/auth/setup-status").json() == {
        "setup_required": False,
        "company_profile_configured": False,
    }
    response = client.post("/api/v1/auth/setup", json=setup_payload())
    assert response.status_code == 409
    with factory() as session:
        assert session.scalar(select(User.id)) is not None
        assert session.get(CompanyProfile, 1) is None


def test_setup_requires_a_strong_password_and_does_not_echo_it(setup_client) -> None:
    client, _ = setup_client
    secret = "short"
    response = client.post("/api/v1/auth/setup", json=setup_payload(password=secret))

    assert response.status_code == 422
    assert response.json() == {"detail": "Request validation failed."}
    assert secret not in response.text


def test_operator_admin_password_reset_changes_hash_and_invalidates_sessions(setup_client) -> None:
    client, factory = setup_client
    old_password = secrets.token_urlsafe(20)
    created = client.post("/api/v1/auth/setup", json=setup_payload(password=old_password))
    assert created.status_code == 201
    old_token = created.json()["access_token"]
    old_headers = {"Authorization": f"Bearer {old_token}"}
    assert client.get("/api/v1/auth/me", headers=old_headers).status_code == 200

    new_password = secrets.token_urlsafe(20)
    with factory() as session, session.begin():
        assert reset_admin_password(session, "owner@example.com", new_password)

    assert client.get("/api/v1/auth/me", headers=old_headers).status_code == 401
    assert client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": old_password},
    ).status_code == 401
    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": new_password},
    )
    assert new_login.status_code == 200
    with factory() as session:
        user = session.scalar(select(User).where(User.email == "owner@example.com"))
        assert user is not None and user.token_version == 1
        assert verify_password(new_password, user.hashed_password)
        assert session.scalar(select(AuditLog).where(AuditLog.action == "user.password_reset"))
