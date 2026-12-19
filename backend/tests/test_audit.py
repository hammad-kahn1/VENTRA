"""Audit recording, read authorization, append-only API, and metadata safety."""

import json
import secrets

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
from app.services.audit import record_audit_event, record_role_permission_change


@pytest.fixture
def audit_client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_urlsafe(48))
    get_settings.cache_clear()
    admin_password = secrets.token_urlsafe(24)
    member_password = secrets.token_urlsafe(24)

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

    with factory() as session, session.begin():
        admin_role = Role(name="admin", description="test administrator")
        member_role = Role(name="user", description="test user")
        permissions = [
            Permission(code="audit_logs:read"),
            Permission(code="users:create"),
            Permission(code="users:read:self"),
            Permission(code="company_profile:manage"),
        ]
        session.add_all([admin_role, member_role, *permissions])
        session.flush()
        session.add_all(
            [
                RolePermission(role_id=admin_role.id, permission_id=permission.id)
                for permission in permissions
            ]
            + [
                RolePermission(role_id=member_role.id, permission_id=permissions[2].id)
            ]
        )
        admin = User(
            email="audit-admin@example.com", hashed_password=hash_password(admin_password)
        )
        member = User(
            email="audit-member@example.com", hashed_password=hash_password(member_password)
        )
        session.add_all([admin, member])
        session.flush()
        session.add_all(
            [
                UserRole(user_id=admin.id, role_id=admin_role.id),
                UserRole(user_id=member.id, role_id=member_role.id),
            ]
        )

    def override_database_session():
        with factory() as session, session.begin():
            yield session

    prior_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db_session] = override_database_session
    with TestClient(app) as client:
        yield client, factory, admin_password, member_password
    app.dependency_overrides.clear()
    app.dependency_overrides.update(prior_overrides)
    engine.dispose()
    get_settings.cache_clear()


def login(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def test_records_auth_user_and_company_actions_without_secrets(audit_client) -> None:
    client, _, admin_password, member_password = audit_client
    admin_token = login(client, "audit-admin@example.com", admin_password)
    headers = {"Authorization": f"Bearer {admin_token}"}

    new_password = secrets.token_urlsafe(24)
    failed_password = secrets.token_urlsafe(24)
    failed_login = client.post(
        "/api/v1/auth/login",
        json={"email": "not-recorded@example.com", "password": failed_password},
    )
    assert failed_login.status_code == 401
    created_user = client.post(
        "/api/v1/users",
        headers=headers,
        json={"email": "created@example.com", "password": new_password},
    )
    assert created_user.status_code == 201

    member_token = login(client, "audit-member@example.com", member_password)
    logout = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert logout.status_code == 200

    company = {
        "company_name": "Ventra Trading",
        "email": "office@example.com",
        "business_address": "10 Market Street",
    }
    create_profile = client.post("/api/v1/company-profile", headers=headers, json=company)
    update_profile = client.put(
        "/api/v1/company-profile",
        headers=headers,
        json={**company, "company_name": "Ventra Group"},
    )
    assert create_profile.status_code == 201
    assert update_profile.status_code == 200

    logs_response = client.get("/api/v1/audit-logs", headers=headers)
    assert logs_response.status_code == 200
    logs = logs_response.json()
    actions = {record["action"] for record in logs}
    assert {
        "auth.login",
        "auth.login_failed",
        "auth.logout",
        "user.created",
        "user.role_assigned",
        "company_profile.created",
        "company_profile.updated",
    } <= actions
    failed_login_event = next(
        record for record in logs if record["action"] == "auth.login_failed"
    )
    assert failed_login_event["actor_id"] is None
    assert failed_login_event["entity_id"] is None
    assert failed_login_event["metadata"] == {"reason": "invalid_credentials"}

    new_user_id = created_user.json()["id"]
    creation_event = next(
        record
        for record in logs
        if record["action"] == "user.created" and record["entity_id"] == new_user_id
    )
    assert creation_event["actor_id"] is not None
    assert creation_event["metadata"] == {"source": "administrator_api"}
    company_update = next(
        record for record in logs if record["action"] == "company_profile.updated"
    )
    assert company_update["metadata"] == {"changed_fields": ["company_name"]}

    serialized_logs = json.dumps(logs)
    sensitive_values = [
        admin_password,
        member_password,
        new_password,
        failed_password,
        admin_token,
        member_token,
    ]
    if any(value in serialized_logs for value in sensitive_values):
        pytest.fail("Audit records included a password or access token.")
    if any(
        sensitive_value in serialized_logs
        for sensitive_value in (
            "office@example.com",
            "created@example.com",
            "not-recorded@example.com",
            "Ventra Trading",
            "Ventra Group",
            "10 Market Street",
        )
    ):
        pytest.fail("Audit metadata included contact, account, or business field values.")


def test_audit_reads_require_admin_permission_and_are_read_only(audit_client) -> None:
    client, _, admin_password, member_password = audit_client
    anonymous = client.get("/api/v1/audit-logs")
    member_token = login(client, "audit-member@example.com", member_password)
    member_headers = {"Authorization": f"Bearer {member_token}"}
    denied = client.get("/api/v1/audit-logs", headers=member_headers)

    admin_token = login(client, "audit-admin@example.com", admin_password)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    read = client.get("/api/v1/audit-logs", headers=admin_headers)
    post = client.post("/api/v1/audit-logs", headers=admin_headers, json={})
    put = client.put("/api/v1/audit-logs", headers=admin_headers, json={})
    delete = client.delete("/api/v1/audit-logs", headers=admin_headers)

    assert anonymous.status_code == 401
    assert denied.status_code == 403
    assert read.status_code == 200
    assert post.status_code == put.status_code == delete.status_code == 405


def test_role_permission_change_is_audited(audit_client) -> None:
    _, factory, _, _ = audit_client
    with factory() as session, session.begin():
        role_id = session.scalar(select(Role.id).where(Role.name == "admin"))
        actor_id = session.scalar(select(User.id).where(User.email == "audit-admin@example.com"))
        assert role_id is not None and actor_id is not None
        record_role_permission_change(
            session,
            actor_id=actor_id,
            role_id=role_id,
            permission_code="audit_logs:read",
            granted=True,
        )

    with factory() as session:
        event = session.scalar(
            select(AuditLog).where(AuditLog.action == "role.permission_assigned")
        )
        assert event is not None
        assert event.event_metadata == {"permission": "audit_logs:read"}


@pytest.mark.parametrize(
    "permission_code",
    [
        "suppliers:create", "suppliers:update", "suppliers:deactivate",
        "sales_orders:fulfil", "sales_orders:cancel",
        "invoices:read", "invoices:create", "invoices:issue", "invoices:cancel",
        "payments:read", "payments:create",
        "supplier_bills:read", "supplier_bills:create", "supplier_bills:issue",
        "supplier_bills:cancel", "supplier_payments:read", "supplier_payments:create",
        "reports:sales:read", "reports:purchases:read", "reports:receivables:read",
        "reports:payables:read", "reports:inventory:read", "reports:dashboard:read",
    ],
)
@pytest.mark.parametrize("granted", [True, False])
def test_supplier_role_permission_changes_are_audited(
    audit_client, permission_code: str, granted: bool
) -> None:
    _, factory, _, _ = audit_client
    with factory() as session, session.begin():
        role_id = session.scalar(select(Role.id).where(Role.name == "admin"))
        actor_id = session.scalar(select(User.id).where(User.email == "audit-admin@example.com"))
        assert role_id is not None and actor_id is not None
        event = record_role_permission_change(
            session,
            actor_id=actor_id,
            role_id=role_id,
            permission_code=permission_code,
            granted=granted,
        )
        expected_action = "role.permission_assigned" if granted else "role.permission_revoked"
        assert event.action == expected_action
        assert event.event_metadata == {"permission": permission_code}


def test_company_profile_deletion_and_permission_revocation_are_audited(audit_client) -> None:
    client, factory, admin_password, _ = audit_client
    admin_token = login(client, "audit-admin@example.com", admin_password)
    headers = {"Authorization": f"Bearer {admin_token}"}
    company = {
        "company_name": "Temporary Test Company",
        "email": "temporary@example.com",
        "business_address": "Test address",
    }
    assert client.post("/api/v1/company-profile", headers=headers, json=company).status_code == 201
    assert client.delete("/api/v1/company-profile", headers=headers).status_code == 204

    with factory() as session, session.begin():
        role_id = session.scalar(select(Role.id).where(Role.name == "admin"))
        actor_id = session.scalar(select(User.id).where(User.email == "audit-admin@example.com"))
        assert role_id is not None and actor_id is not None
        record_role_permission_change(
            session,
            actor_id=actor_id,
            role_id=role_id,
            permission_code="audit_logs:read",
            granted=False,
        )

    with factory() as session:
        deleted_event = session.scalar(
            select(AuditLog).where(AuditLog.action == "company_profile.deleted")
        )
        revoked_event = session.scalar(
            select(AuditLog).where(AuditLog.action == "role.permission_revoked")
        )
        assert deleted_event is not None
        assert deleted_event.event_metadata == {}
        assert revoked_event is not None
        assert revoked_event.event_metadata == {"permission": "audit_logs:read"}


def test_audit_writer_rejects_sensitive_metadata(audit_client) -> None:
    _, factory, _, _ = audit_client
    secret = secrets.token_urlsafe(24)
    with factory() as session, session.begin():
        actor_id = session.scalar(select(User.id).where(User.email == "audit-admin@example.com"))
        assert actor_id is not None
        with pytest.raises(ValueError):
            record_audit_event(
                session,
                actor_id=actor_id,
                action="auth.login",
                entity_type="user",
                entity_id=actor_id,
                metadata={"method": "local", "access_token": secret},
            )

    with factory() as session:
        assert session.scalar(select(AuditLog.id)) is None
