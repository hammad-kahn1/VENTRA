"""Company profile CRUD, input validation, and permission checks."""

import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.passwords import hash_password
from app.database.base import Base
from app.database.session import get_db_session
from app.main import app
from app.models.company_profile import CompanyProfile
from app.models.identity import Permission, Role, RolePermission, User, UserRole


@pytest.fixture
def profile_client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_urlsafe(48))
    get_settings.cache_clear()
    admin_password = secrets.token_urlsafe(24)
    user_password = secrets.token_urlsafe(24)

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
        manage_profile = Permission(code="company_profile:manage")
        read_self = Permission(code="users:read:self")
        session.add_all([admin_role, user_role, manage_profile, read_self])
        session.flush()
        session.add_all(
            [
                RolePermission(role_id=admin_role.id, permission_id=manage_profile.id),
                RolePermission(role_id=admin_role.id, permission_id=read_self.id),
                RolePermission(role_id=user_role.id, permission_id=read_self.id),
            ]
        )
        admin = User(
            email="company-admin@example.com",
            hashed_password=hash_password(admin_password),
        )
        user = User(
            email="company-user@example.com",
            hashed_password=hash_password(user_password),
        )
        session.add_all([admin, user])
        session.flush()
        session.add_all(
            [
                UserRole(user_id=admin.id, role_id=admin_role.id),
                UserRole(user_id=user.id, role_id=user_role.id),
            ]
        )

    def override_database_session():
        with factory() as session, session.begin():
            yield session

    prior_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db_session] = override_database_session
    with TestClient(app) as client:
        yield client, factory, admin_password, user_password
    app.dependency_overrides.clear()
    app.dependency_overrides.update(prior_overrides)
    engine.dispose()
    get_settings.cache_clear()


def access_token(client: TestClient, email: str, password: str) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def valid_profile(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "company_name": "  Ventra Trading  ",
        "legal_name": "Ventra Trading Limited",
        "registration_number": "REG-12345",
        "tax_id": "TAX-67890",
        "email": "office@example.com",
        "phone": "+1 555 010 2040",
        "website": "https://example.com",
        "business_address": "10 Market Street, Example City",
    }
    payload.update(overrides)
    return payload


def test_company_profile_crud_and_authenticated_read(profile_client) -> None:
    client, _, admin_password, user_password = profile_client
    admin_token = access_token(client, "company-admin@example.com", admin_password)
    user_token = access_token(client, "company-user@example.com", user_password)

    unauthenticated = client.get("/api/v1/company-profile")
    assert unauthenticated.status_code == 401

    create = client.post(
        "/api/v1/company-profile",
        headers={"Authorization": f"Bearer {admin_token}"},
        json=valid_profile(),
    )
    assert create.status_code == 201
    created = create.json()
    assert created["id"] == 1
    assert created["company_name"] == "Ventra Trading"
    assert created["website"] == "https://example.com/"

    duplicate = client.post(
        "/api/v1/company-profile",
        headers={"Authorization": f"Bearer {admin_token}"},
        json=valid_profile(),
    )
    assert duplicate.status_code == 409

    read = client.get(
        "/api/v1/company-profile",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert read.status_code == 200
    assert read.json()["tax_id"] == "TAX-67890"

    updated = client.put(
        "/api/v1/company-profile",
        headers={"Authorization": f"Bearer {admin_token}"},
        json=valid_profile(company_name="Ventra Group", phone=None),
    )
    assert updated.status_code == 200
    assert updated.json()["company_name"] == "Ventra Group"
    assert updated.json()["phone"] is None

    deleted = client.delete(
        "/api/v1/company-profile",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert deleted.status_code == 204
    missing = client.get(
        "/api/v1/company-profile",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert missing.status_code == 404


def test_only_administrators_can_create_update_or_delete(profile_client) -> None:
    client, _, _, user_password = profile_client
    user_token = access_token(client, "company-user@example.com", user_password)
    headers = {"Authorization": f"Bearer {user_token}"}

    create = client.post("/api/v1/company-profile", headers=headers, json=valid_profile())
    update = client.put("/api/v1/company-profile", headers=headers, json=valid_profile())
    delete = client.delete("/api/v1/company-profile", headers=headers)

    assert create.status_code == update.status_code == delete.status_code == 403


def test_missing_profile_update_and_delete_return_not_found(profile_client) -> None:
    client, _, admin_password, _ = profile_client
    admin_token = access_token(client, "company-admin@example.com", admin_password)
    headers = {"Authorization": f"Bearer {admin_token}"}

    update = client.put(
        "/api/v1/company-profile", headers=headers, json=valid_profile()
    )
    delete = client.delete("/api/v1/company-profile", headers=headers)

    assert update.status_code == delete.status_code == 404
    assert update.json() == delete.json()


def test_company_profile_input_validation(profile_client) -> None:
    client, _, admin_password, _ = profile_client
    admin_token = access_token(client, "company-admin@example.com", admin_password)
    headers = {"Authorization": f"Bearer {admin_token}"}

    invalid_fields = client.post(
        "/api/v1/company-profile",
        headers=headers,
        json=valid_profile(company_name="   ", email="not-an-email", website="javascript:alert(1)"),
    )
    forbidden_id = client.post(
        "/api/v1/company-profile",
        headers=headers,
        json=valid_profile(id=2),
    )

    assert invalid_fields.status_code == forbidden_id.status_code == 422
    assert invalid_fields.json() == forbidden_id.json() == {
        "detail": "Request validation failed."
    }


def test_database_constraint_enforces_single_profile(profile_client) -> None:
    _, factory, _, _ = profile_client
    with factory() as session:
        try:
            with session.begin():
                session.add(CompanyProfile(id=2, company_name="Second company"))
                session.flush()
        except IntegrityError:
            pass
        else:
            pytest.fail("Database accepted a profile with an id other than the singleton id.")
