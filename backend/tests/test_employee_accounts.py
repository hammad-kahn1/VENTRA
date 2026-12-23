"""Employee profiles, role assignment at creation, reset links and session refresh."""

import importlib.util
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select

from app.api.v1.auth import reset_token_digest
from app.core.role_catalog import STANDARD_ROLE_PERMISSIONS
from app.models.audit_log import AuditLog
from app.models.identity import PasswordResetToken
from support import create_role_user, ok

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations" / "versions"


def test_me_reports_profile_roles_and_permissions(api) -> None:
    admin = api.admin_headers()
    me = ok(api.client.get("/api/v1/auth/me", headers=admin))
    assert me["role_names"] == ["admin"]
    assert "customers:read" in me["permissions"] and "rbac:manage" in me["permissions"]

    member = api.member_headers()
    member_me = ok(api.client.get("/api/v1/auth/me", headers=member))
    assert member_me["permissions"] == ["users:read:self"]

    updated = ok(api.client.put(
        "/api/v1/auth/me", json={"full_name": "  Mina Patel ", "phone": "+1 555 0100"}, headers=member
    ))
    assert updated["full_name"] == "Mina Patel" and updated["phone"] == "+1 555 0100"
    # Job titles are administrator-managed, not self-service.
    rejected = api.client.put("/api/v1/auth/me", json={"job_title": "CEO"}, headers=member)
    assert rejected.status_code == 422


def test_admin_creates_employee_with_roles_and_edits_profile(api) -> None:
    admin = api.admin_headers()
    role = ok(api.client.post("/api/v1/roles", json={"name": "accountant"}, headers=admin), 201)
    password = secrets.token_urlsafe(18)
    created = ok(api.client.post("/api/v1/users", json={
        "email": "Ana.Lopez@Example.com", "password": password, "full_name": "Ana Lopez",
        "job_title": "Accountant", "role_ids": [role["id"]],
    }, headers=admin), 201)
    assert created["email"] == "ana.lopez@example.com"
    assert created["role_names"] == ["accountant", "user"]

    edited = ok(api.client.put(f"/api/v1/users/{created['id']}", json={
        "full_name": "Ana López", "job_title": "Senior Accountant", "phone": None,
    }, headers=admin))
    assert edited["job_title"] == "Senior Accountant"
    found = ok(api.client.get("/api/v1/users", params={"q": "senior"}, headers=admin))
    assert [row["id"] for row in found] == [created["id"]]

    member = api.member_headers()
    assert api.client.put(f"/api/v1/users/{created['id']}", json={}, headers=member).status_code == 403
    with api.factory() as session:
        actions = set(session.scalars(select(AuditLog.action)).all())
    assert {"user.created", "user.role_assigned", "user.updated"} <= actions


def test_roles_at_creation_require_rbac_permission(api) -> None:
    admin = api.admin_headers()
    role = ok(api.client.post("/api/v1/roles", json={"name": "salesperson"}, headers=admin), 201)
    _, creator = create_role_user(
        api, admin, role_name="people_ops", permissions=["users:create"], email="ops@example.com"
    )
    denied = api.client.post("/api/v1/users", json={
        "email": "new@example.com", "password": secrets.token_urlsafe(18), "role_ids": [role["id"]],
    }, headers=creator)
    assert denied.status_code == 403
    plain = api.client.post("/api/v1/users", json={
        "email": "new@example.com", "password": secrets.token_urlsafe(18),
    }, headers=creator)
    assert plain.status_code == 201 and plain.json()["role_names"] == ["user"]


def test_password_reset_link_is_single_use_and_ends_sessions(api) -> None:
    admin = api.admin_headers()
    member = api.member_headers()
    member_id = str(api.ids["member_id"])
    assert api.client.post(f"/api/v1/users/{member_id}/password-reset-link", headers=member).status_code == 403

    first = ok(api.client.post(f"/api/v1/users/{member_id}/password-reset-link", headers=admin), 201)
    second = ok(api.client.post(f"/api/v1/users/{member_id}/password-reset-link", headers=admin), 201)
    with api.factory() as session:
        stored = session.scalars(select(PasswordResetToken.token_hash)).all()
    # Only a digest of the newest link is stored; the earlier link was replaced.
    assert stored == [reset_token_digest(second["token"])]

    new_password = secrets.token_urlsafe(18)
    stale = api.client.post("/api/v1/auth/reset-password", json={"token": first["token"], "new_password": new_password})
    assert stale.status_code == 400
    ok(api.client.post("/api/v1/auth/reset-password", json={"token": second["token"], "new_password": new_password}))
    assert api.client.get("/api/v1/auth/me", headers=member).status_code == 401
    replay = api.client.post("/api/v1/auth/reset-password", json={"token": second["token"], "new_password": new_password})
    assert replay.status_code == 400
    api.login(api.member_email, new_password)
    with api.factory() as session:
        audit = session.scalar(select(AuditLog).where(AuditLog.action == "user.password_reset"))
    assert audit.event_metadata == {"source": "reset_link"}
    assert second["token"] not in str(audit.event_metadata)


def test_expired_reset_link_and_inactive_account_are_refused(api) -> None:
    admin = api.admin_headers()
    member_id = str(api.ids["member_id"])
    link = ok(api.client.post(f"/api/v1/users/{member_id}/password-reset-link", headers=admin), 201)
    with api.factory() as session, session.begin():
        record = session.scalar(select(PasswordResetToken))
        record.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    body = {"token": link["token"], "new_password": secrets.token_urlsafe(18)}
    assert api.client.post("/api/v1/auth/reset-password", json=body).status_code == 400

    ok(api.client.post(f"/api/v1/users/{member_id}/deactivate", headers=admin))
    assert api.client.post(f"/api/v1/users/{member_id}/password-reset-link", headers=admin).status_code == 409


def test_refresh_issues_new_token_and_revokes_old(api) -> None:
    member = api.member_headers()
    refreshed = ok(api.client.post("/api/v1/auth/refresh", headers=member))
    assert api.client.get("/api/v1/auth/me", headers=member).status_code == 401
    new_headers = {"Authorization": f"Bearer {refreshed['access_token']}"}
    assert api.client.get("/api/v1/auth/me", headers=new_headers).status_code == 200
    assert api.client.post("/api/v1/auth/refresh").status_code == 401


def _load_migration(name: str):
    path = next(MIGRATIONS.glob(f"{name}*.py"))
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_migrations_seed_the_role_catalog() -> None:
    """Seeded roles must match app.core.role_catalog, the documented source of truth."""
    seeded = {name: set(codes) for name, codes in _load_migration("20261223_19").ROLE_GRANTS.items()}
    for later in ("20261223_21", "20261223_22"):
        for name, codes in _load_migration(later).ROLE_GRANTS.items():
            seeded[name] |= set(codes)
    assert seeded == {name: set(codes) for name, codes in STANDARD_ROLE_PERMISSIONS.items()}


def test_standard_user_role_name_is_reserved(api) -> None:
    admin = api.admin_headers()
    roles = ok(api.client.get("/api/v1/roles", headers=admin))
    base = next(role for role in roles if role.get("name") == "user")
    renamed = api.client.put(f"/api/v1/roles/{base['id']}", json={"name": "staff"}, headers=admin)
    assert renamed.status_code == 409
    described = ok(api.client.put(f"/api/v1/roles/{base['id']}", json={"name": "user", "description": "Everyone"}, headers=admin))
    assert described["description"] == "Everyone"
    assert api.client.post("/api/v1/roles", json={"name": "USER"}, headers=admin).status_code == 409
    other = ok(api.client.post("/api/v1/roles", json={"name": "auditor"}, headers=admin), 201)
    assert api.client.put(f"/api/v1/roles/{other['id']}", json={"name": "User"}, headers=admin).status_code == 409
    # Provisioning still works because the base role kept its name.
    ok(api.client.post("/api/v1/users", json={"email": "new@example.com", "password": "a-long-password-123"}, headers=admin), 201)
