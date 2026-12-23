"""Supplier CRUD, validation, authorization, and audit coverage."""

import json
import secrets
from uuid import UUID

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
from app.models.supplier import Supplier


@pytest.fixture
def supplier_client(monkeypatch: pytest.MonkeyPatch):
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
    permission_codes = [
        "audit_logs:read",
        "suppliers:create",
        "suppliers:update",
        "suppliers:deactivate",
    ]
    with factory() as session, session.begin():
        admin_role = Role(name="admin", description="supplier administrator")
        user_role = Role(name="user", description="supplier reader")
        permissions = [Permission(code=code) for code in permission_codes]
        read_self = Permission(code="users:read:self")
        # Reading records needs an explicit permission; both roles may read.
        readers = [Permission(code=code) for code in ("suppliers:read",)]
        session.add_all([admin_role, user_role, *permissions, read_self, *readers])
        session.flush()
        session.add_all(
            [RolePermission(role_id=admin_role.id, permission_id=p.id) for p in [*permissions, *readers]]
            + [RolePermission(role_id=user_role.id, permission_id=p.id) for p in [read_self, *readers]]
        )
        admin = User(
            email="supplier-admin@example.com", hashed_password=hash_password(admin_password)
        )
        user = User(
            email="supplier-user@example.com", hashed_password=hash_password(user_password)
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


def login(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def supplier_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "name": "  Northwind Components  ",
        "contact_person": " Jordan Lee ",
        "email": " SALES@NORTHWIND.EXAMPLE ",
        "phone": "+1 555 010 2000",
        "address": "10 Market Street",
        "tax_id": "TAX-SECRET-721",
        "registration_number": "REG-2026-88",
        "notes": "Confidential supplier note",
    }
    payload.update(overrides)
    return payload


def test_supplier_crud_soft_deactivation_and_audit(supplier_client) -> None:
    client, factory, admin_password, user_password = supplier_client
    admin_headers = {
        "Authorization": f"Bearer {login(client, 'supplier-admin@example.com', admin_password)}"
    }
    user_headers = {
        "Authorization": f"Bearer {login(client, 'supplier-user@example.com', user_password)}"
    }

    assert client.get("/api/v1/suppliers").status_code == 401
    created_response = client.post(
        "/api/v1/suppliers", headers=admin_headers, json=supplier_payload()
    )
    assert created_response.status_code == 201
    created = created_response.json()
    supplier_id = created["id"]
    assert created["name"] == "Northwind Components"
    assert created["email"] == "sales@northwind.example"
    assert created["is_active"] is True

    assert client.get(f"/api/v1/suppliers/{supplier_id}", headers=user_headers).status_code == 200
    listed = client.get("/api/v1/suppliers", headers=user_headers, params={"q": "Northwind"})
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    updated_payload = supplier_payload(
        name="Northwind Components",
        contact_person="Alex Morgan",
        email="vendor@northwind.example",
        notes="Updated private note",
    )
    updated_response = client.put(
        f"/api/v1/suppliers/{supplier_id}",
        headers=admin_headers,
        json=updated_payload,
    )
    assert updated_response.status_code == 200
    assert updated_response.json()["contact_person"] == "Alex Morgan"
    assert updated_response.json()["is_active"] is True

    deactivated_response = client.patch(
        f"/api/v1/suppliers/{supplier_id}/deactivate", headers=admin_headers
    )
    assert deactivated_response.status_code == 200
    assert deactivated_response.json()["is_active"] is False
    assert client.get(
        "/api/v1/suppliers", headers=user_headers, params={"is_active": "false"}
    ).json()[0]["id"] == supplier_id
    assert client.get(
        "/api/v1/suppliers", headers=user_headers, params={"is_active": "true"}
    ).json() == []

    # DELETE is a soft-delete alias and is idempotent for an inactive supplier.
    assert client.delete(f"/api/v1/suppliers/{supplier_id}", headers=admin_headers).status_code == 204
    with factory() as session:
        saved = session.get(Supplier, UUID(supplier_id))
        assert saved is not None
        assert saved.is_active is False
        audit_events = session.scalars(
            select(AuditLog).where(
                AuditLog.action.in_(
                    ["supplier.created", "supplier.updated", "supplier.deactivated"]
                )
            )
        ).all()
        assert [event.action for event in audit_events].count("supplier.created") == 1
        assert [event.action for event in audit_events].count("supplier.updated") == 1
        assert [event.action for event in audit_events].count("supplier.deactivated") == 1
        created_event = next(e for e in audit_events if e.action == "supplier.created")
        updated_event = next(e for e in audit_events if e.action == "supplier.updated")
        deactivated_event = next(e for e in audit_events if e.action == "supplier.deactivated")
        assert set(created_event.event_metadata["changed_fields"]) == set(supplier_payload())
        assert updated_event.event_metadata == {
            "changed_fields": ["contact_person", "email", "notes"]
        }
        assert deactivated_event.event_metadata == {"changed_fields": ["is_active"]}

        safe_audit_output = json.dumps(
            [
                {
                    "action": record.action,
                    "metadata": record.event_metadata,
                    "entity_id": record.entity_id,
                }
                for record in audit_events
            ]
        )
        for supplier_value in (
            "Northwind Components",
            "Jordan Lee",
            "sales@northwind.example",
            "vendor@northwind.example",
            "+1 555 010 2000",
            "10 Market Street",
            "TAX-SECRET-721",
            "REG-2026-88",
            "Confidential supplier note",
            "Updated private note",
        ):
            assert supplier_value not in safe_audit_output


def test_supplier_permissions_gate_all_mutations(supplier_client) -> None:
    client, _, admin_password, user_password = supplier_client
    user_headers = {
        "Authorization": f"Bearer {login(client, 'supplier-user@example.com', user_password)}"
    }
    admin_headers = {
        "Authorization": f"Bearer {login(client, 'supplier-admin@example.com', admin_password)}"
    }
    created = client.post(
        "/api/v1/suppliers", headers=admin_headers, json=supplier_payload()
    )
    assert created.status_code == 201
    supplier_id = created.json()["id"]

    assert client.post(
        "/api/v1/suppliers", headers=user_headers, json=supplier_payload(name="Another Supplier")
    ).status_code == 403
    assert client.put(
        f"/api/v1/suppliers/{supplier_id}",
        headers=user_headers,
        json=supplier_payload(name="Updated Supplier"),
    ).status_code == 403
    assert client.patch(
        f"/api/v1/suppliers/{supplier_id}/deactivate", headers=user_headers
    ).status_code == 403
    assert client.delete(f"/api/v1/suppliers/{supplier_id}", headers=user_headers).status_code == 403


def test_supplier_validates_fields_and_case_insensitive_unique_name(supplier_client) -> None:
    client, _, admin_password, _ = supplier_client
    admin_headers = {
        "Authorization": f"Bearer {login(client, 'supplier-admin@example.com', admin_password)}"
    }
    assert client.post(
        "/api/v1/suppliers", headers=admin_headers, json=supplier_payload(name="   ")
    ).status_code == 422
    assert client.post(
        "/api/v1/suppliers", headers=admin_headers, json=supplier_payload(email="not-an-email")
    ).status_code == 422
    assert client.post(
        "/api/v1/suppliers", headers=admin_headers, json=supplier_payload(unexpected="value")
    ).status_code == 422

    first = client.post(
        "/api/v1/suppliers", headers=admin_headers, json=supplier_payload(name="Northwind")
    )
    assert first.status_code == 201
    duplicate = client.post(
        "/api/v1/suppliers", headers=admin_headers, json=supplier_payload(name=" northwind ")
    )
    assert duplicate.status_code == 409
