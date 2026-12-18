"""Role management authorization, validation, protection, and audit coverage."""

import json
import secrets
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.passwords import hash_password
from app.database.base import Base
from app.database.session import get_db_session
from app.main import app
from app.models.audit_log import AuditLog
from app.models.identity import Permission, Role, RolePermission, User, UserRole


@pytest.fixture
def rbac_client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_urlsafe(48))
    get_settings.cache_clear()
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    password = secrets.token_urlsafe(24)
    member_password = secrets.token_urlsafe(24)
    with factory() as session, session.begin():
        admin_role = Role(name="admin")
        user_role = Role(name="user")
        manage = Permission(code="rbac:manage")
        read_self = Permission(code="users:read:self")
        create_users = Permission(code="users:create")
        session.add_all([admin_role, user_role, manage, read_self, create_users])
        session.flush()
        session.add_all(
            [
                RolePermission(role_id=admin_role.id, permission_id=manage.id),
                RolePermission(role_id=admin_role.id, permission_id=create_users.id),
                RolePermission(role_id=user_role.id, permission_id=read_self.id),
            ]
        )
        admin = User(email="rbac-admin@example.com", hashed_password=hash_password(password))
        member = User(
            email="rbac-member@example.com", hashed_password=hash_password(member_password)
        )
        session.add_all([admin, member])
        session.flush()
        session.add_all(
            [
                UserRole(user_id=admin.id, role_id=admin_role.id),
                UserRole(user_id=member.id, role_id=user_role.id),
            ]
        )
        admin_id, member_id, admin_role_id, user_role_id = (
            admin.id, member.id, admin_role.id, user_role.id
        )

    def override_database_session():
        with factory() as session, session.begin():
            yield session

    prior_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db_session] = override_database_session
    with TestClient(app) as client:
        yield {
            "client": client,
            "factory": factory,
            "password": password,
            "member_password": member_password,
            "admin_id": admin_id,
            "member_id": member_id,
            "admin_role_id": admin_role_id,
            "user_role_id": user_role_id,
        }
    app.dependency_overrides.clear()
    app.dependency_overrides.update(prior_overrides)
    engine.dispose()
    get_settings.cache_clear()


def _token(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def test_admin_can_manage_roles_permissions_and_user_roles_with_safe_audit(rbac_client) -> None:
    client = rbac_client["client"]
    token = _token(client, "rbac-admin@example.com", rbac_client["password"])
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/roles", headers=headers).status_code == 200
    assert client.get("/api/v1/permissions", headers=headers).status_code == 200

    created = client.post(
        "/api/v1/roles", headers=headers,
        json={"name": "operator", "description": "Operations access"},
    )
    assert created.status_code == 201
    role = created.json()
    updated = client.put(
        f"/api/v1/roles/{role['id']}", headers=headers,
        json={"name": "operator", "description": "Updated description"},
    )
    assert updated.status_code == 200

    grant = client.post(
        f"/api/v1/roles/{role['id']}/permissions", headers=headers,
        json={"permission_code": "users:create"},
    )
    assert grant.status_code == 201
    duplicate_grant = client.post(
        f"/api/v1/roles/{role['id']}/permissions", headers=headers,
        json={"permission_code": "users:create"},
    )
    assert duplicate_grant.status_code == 409
    revoke = client.request(
        "DELETE", f"/api/v1/roles/{role['id']}/permissions", headers=headers,
        json={"permission_code": "users:create"},
    )
    assert revoke.status_code == 200

    user_id = str(rbac_client["member_id"])
    assigned = client.post(
        f"/api/v1/users/{user_id}/roles", headers=headers, json={"role_id": role["id"]}
    )
    assert assigned.status_code == 201
    duplicate_assignment = client.post(
        f"/api/v1/users/{user_id}/roles", headers=headers, json={"role_id": role["id"]}
    )
    assert duplicate_assignment.status_code == 409
    assert client.get(f"/api/v1/users/{user_id}/roles", headers=headers).json()["role_names"] == [
        "operator", "user"
    ]
    removed = client.delete(f"/api/v1/users/{user_id}/roles/{role['id']}", headers=headers)
    assert removed.status_code == 200

    with rbac_client["factory"]() as session:
        actions = set(session.scalars(select(AuditLog.action)).all())
        assert {
            "role.created", "role.updated", "role.permission_assigned",
            "role.permission_revoked", "user.role_assigned", "user.role_removed",
        } <= actions
        events = session.scalars(
            select(AuditLog).where(
                AuditLog.action.in_(
                    {
                        "role.created", "role.updated", "role.permission_assigned",
                        "role.permission_revoked", "user.role_assigned", "user.role_removed",
                    }
                )
            )
        ).all()
        assert all(event.event_metadata.keys() <= {"permission", "changed_fields"} for event in events)
        assert "operator" not in json.dumps([event.event_metadata for event in events])


def test_every_management_read_and_write_is_forbidden_without_rbac_permission(rbac_client) -> None:
    client = rbac_client["client"]
    token = _token(client, "rbac-member@example.com", rbac_client["member_password"])
    headers = {"Authorization": f"Bearer {token}"}
    paths = [
        ("GET", "/api/v1/roles", None),
        ("GET", "/api/v1/permissions", None),
        ("POST", "/api/v1/roles", {"name": "denied"}),
        ("PUT", f"/api/v1/roles/{rbac_client['user_role_id']}", {"name": "user"}),
        ("POST", f"/api/v1/roles/{rbac_client['user_role_id']}/permissions", {"permission_code": "users:create"}),
        ("DELETE", f"/api/v1/roles/{rbac_client['user_role_id']}/permissions", {"permission_code": "users:create"}),
        ("GET", f"/api/v1/users/{rbac_client['member_id']}/roles", None),
        ("POST", f"/api/v1/users/{rbac_client['member_id']}/roles", {"role_id": str(rbac_client['user_role_id'])}),
        ("DELETE", f"/api/v1/users/{rbac_client['member_id']}/roles/{rbac_client['user_role_id']}", None),
    ]
    for method, path, body in paths:
        response = client.request(method, path, headers=headers, json=body)
        assert response.status_code == 403, (method, path, response.text)


def test_invalid_ids_codes_unknown_permissions_and_duplicates_are_rejected(rbac_client) -> None:
    client = rbac_client["client"]
    token = _token(client, "rbac-admin@example.com", rbac_client["password"])
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/roles/not-a-uuid", headers=headers).status_code == 422
    assert client.get(f"/api/v1/roles/{uuid.uuid4()}", headers=headers).status_code == 404
    assert client.post("/api/v1/roles", headers=headers, json={"name": "bad name"}).status_code == 422
    assert client.post("/api/v1/roles", headers=headers, json={"name": "ADMIN"}).status_code == 409
    assert client.post("/api/v1/roles", headers=headers, json={"name": "admin"}).status_code == 409
    assert client.post("/api/v1/roles", headers=headers, json={"name": "operator"}).status_code == 201
    assert client.post("/api/v1/roles", headers=headers, json={"name": "OPERATOR"}).status_code == 409
    role = client.post("/api/v1/roles", headers=headers, json={"name": "reviewer"}).json()
    assert client.post(
        f"/api/v1/roles/{role['id']}/permissions", headers=headers,
        json={"permission_code": "bad code"},
    ).status_code == 422
    assert client.post(
        f"/api/v1/roles/{role['id']}/permissions", headers=headers,
        json={"permission_code": "missing:permission"},
    ).status_code == 404
    assert client.post(
        f"/api/v1/roles/{role['id']}/permissions", headers=headers,
        json={"permission_code": "rbac:manage"},
    ).status_code == 409
    assert client.post(
        f"/api/v1/users/{uuid.uuid4()}/roles", headers=headers,
        json={"role_id": str(rbac_client['user_role_id'])},
    ).status_code == 404
    assert client.post(
        f"/api/v1/users/{rbac_client['member_id']}/roles", headers=headers,
        json={"role_id": "not-a-uuid"},
    ).status_code == 422


def test_last_active_admin_cannot_be_removed_or_renamed(rbac_client) -> None:
    client = rbac_client["client"]
    token = _token(client, "rbac-admin@example.com", rbac_client["password"])
    headers = {"Authorization": f"Bearer {token}"}
    response = client.delete(
        f"/api/v1/users/{rbac_client['admin_id']}/roles/{rbac_client['admin_role_id']}",
        headers=headers,
    )
    assert response.status_code == 409
    renamed = client.put(
        f"/api/v1/roles/{rbac_client['admin_role_id']}", headers=headers,
        json={"name": "former-admin", "description": "changed"},
    )
    assert renamed.status_code == 409
    revoked = client.request(
        "DELETE", f"/api/v1/roles/{rbac_client['admin_role_id']}/permissions",
        headers=headers, json={"permission_code": "rbac:manage"},
    )
    assert revoked.status_code == 409


def test_admin_role_removal_allowed_when_another_active_admin_remains(rbac_client) -> None:
    client = rbac_client["client"]
    with rbac_client["factory"]() as session, session.begin():
        second_admin = User(email="second-admin@example.com", hashed_password=hash_password("x"))
        session.add(second_admin)
        session.flush()
        session.add(UserRole(user_id=second_admin.id, role_id=rbac_client["admin_role_id"]))
        second_admin_id = second_admin.id
    token = _token(client, "rbac-admin@example.com", rbac_client["password"])
    response = client.delete(
        f"/api/v1/users/{second_admin_id}/roles/{rbac_client['admin_role_id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
