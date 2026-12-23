"""Customer CRUD, validation, permission, and audit coverage."""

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
from app.models.customer import Customer
from app.models.identity import Permission, Role, RolePermission, User, UserRole


@pytest.fixture
def customer_client(monkeypatch: pytest.MonkeyPatch):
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
        "customers:create",
        "customers:update",
        "customers:deactivate",
    ]
    with factory() as session, session.begin():
        admin_role = Role(name="admin", description="customer administrator")
        user_role = Role(name="user", description="customer reader")
        permissions = [Permission(code=code) for code in permission_codes]
        read_self = Permission(code="users:read:self")
        # Reading records needs an explicit permission; both roles may read.
        readers = [Permission(code=code) for code in ("customers:read",)]
        session.add_all([admin_role, user_role, *permissions, read_self, *readers])
        session.flush()
        session.add_all(
            [RolePermission(role_id=admin_role.id, permission_id=p.id) for p in [*permissions, *readers]]
            + [RolePermission(role_id=user_role.id, permission_id=p.id) for p in [read_self, *readers]]
        )
        admin = User(
            email="customer-admin@example.com", hashed_password=hash_password(admin_password)
        )
        user = User(
            email="customer-user@example.com", hashed_password=hash_password(user_password)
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

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db_session] = override_database_session
    with TestClient(app) as client:
        yield client, factory, admin_password, user_password
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous_overrides)
    engine.dispose()
    get_settings.cache_clear()


def login(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def customer_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "name": "  Contoso Manufacturing  ",
        "contact_person": " Jamie Chen ",
        "email": " BILLING@CONTOSO.EXAMPLE ",
        "phone": "+1 555 010 4100",
        "billing_address": "11 Finance Avenue",
        "shipping_address": "22 Distribution Road",
        "tax_id": "CUSTOMER-TAX-SECRET-42",
        "registration_number": "CUSTOMER-REG-910",
        "notes": "Private customer account note",
    }
    payload.update(overrides)
    return payload


def test_customer_crud_soft_deactivation_and_audit(customer_client) -> None:
    client, factory, admin_password, user_password = customer_client
    admin_headers = {
        "Authorization": f"Bearer {login(client, 'customer-admin@example.com', admin_password)}"
    }
    user_headers = {
        "Authorization": f"Bearer {login(client, 'customer-user@example.com', user_password)}"
    }

    assert client.get("/api/v1/customers").status_code == 401
    created_response = client.post(
        "/api/v1/customers", headers=admin_headers, json=customer_payload()
    )
    assert created_response.status_code == 201
    created = created_response.json()
    customer_id = created["id"]
    assert created["name"] == "Contoso Manufacturing"
    assert created["email"] == "billing@contoso.example"
    assert created["is_active"] is True
    assert client.get(f"/api/v1/customers/{customer_id}", headers=user_headers).status_code == 200
    listed = client.get("/api/v1/customers", headers=user_headers, params={"q": "Contoso"})
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    update_payload = customer_payload(
        name="Contoso Manufacturing",
        contact_person="Taylor Brooks",
        email="ar@contoso.example",
        notes="Updated private customer note",
    )
    updated_response = client.put(
        f"/api/v1/customers/{customer_id}",
        headers=admin_headers,
        json=update_payload,
    )
    assert updated_response.status_code == 200
    assert updated_response.json()["contact_person"] == "Taylor Brooks"
    assert updated_response.json()["is_active"] is True

    deactivated = client.patch(
        f"/api/v1/customers/{customer_id}/deactivate", headers=admin_headers
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False
    assert client.get(
        "/api/v1/customers", headers=user_headers, params={"is_active": "false"}
    ).json()[0]["id"] == customer_id
    assert client.get(
        "/api/v1/customers", headers=user_headers, params={"is_active": "true"}
    ).json() == []

    # DELETE is a soft-delete alias and repeated deactivation is idempotent.
    assert client.delete(f"/api/v1/customers/{customer_id}", headers=admin_headers).status_code == 204
    with factory() as session:
        saved = session.get(Customer, UUID(customer_id))
        assert saved is not None
        assert saved.is_active is False
        audit_events = session.scalars(
            select(AuditLog).where(
                AuditLog.action.in_(
                    ["customer.created", "customer.updated", "customer.deactivated"]
                )
            )
        ).all()
        assert [event.action for event in audit_events].count("customer.created") == 1
        assert [event.action for event in audit_events].count("customer.updated") == 1
        assert [event.action for event in audit_events].count("customer.deactivated") == 1
        created_event = next(e for e in audit_events if e.action == "customer.created")
        updated_event = next(e for e in audit_events if e.action == "customer.updated")
        deactivated_event = next(e for e in audit_events if e.action == "customer.deactivated")
        assert set(created_event.event_metadata["changed_fields"]) == set(customer_payload())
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
        for customer_value in (
            "Contoso Manufacturing",
            "Jamie Chen",
            "billing@contoso.example",
            "ar@contoso.example",
            "+1 555 010 4100",
            "11 Finance Avenue",
            "22 Distribution Road",
            "CUSTOMER-TAX-SECRET-42",
            "CUSTOMER-REG-910",
            "Private customer account note",
            "Updated private customer note",
        ):
            assert customer_value not in safe_audit_output


def test_customer_permissions_gate_mutations(customer_client) -> None:
    client, _, admin_password, user_password = customer_client
    user_headers = {
        "Authorization": f"Bearer {login(client, 'customer-user@example.com', user_password)}"
    }
    admin_headers = {
        "Authorization": f"Bearer {login(client, 'customer-admin@example.com', admin_password)}"
    }
    created = client.post(
        "/api/v1/customers", headers=admin_headers, json=customer_payload()
    )
    assert created.status_code == 201
    customer_id = created.json()["id"]

    assert client.post(
        "/api/v1/customers", headers=user_headers, json=customer_payload(name="Other Customer")
    ).status_code == 403
    assert client.put(
        f"/api/v1/customers/{customer_id}",
        headers=user_headers,
        json=customer_payload(name="Updated Customer"),
    ).status_code == 403
    assert client.patch(
        f"/api/v1/customers/{customer_id}/deactivate", headers=user_headers
    ).status_code == 403
    assert client.delete(f"/api/v1/customers/{customer_id}", headers=user_headers).status_code == 403


def test_customer_validation_and_case_insensitive_name_uniqueness(customer_client) -> None:
    client, _, admin_password, _ = customer_client
    admin_headers = {
        "Authorization": f"Bearer {login(client, 'customer-admin@example.com', admin_password)}"
    }
    assert client.post(
        "/api/v1/customers", headers=admin_headers, json=customer_payload(name="   ")
    ).status_code == 422
    assert client.post(
        "/api/v1/customers", headers=admin_headers, json=customer_payload(email="bad-email")
    ).status_code == 422
    assert client.post(
        "/api/v1/customers", headers=admin_headers, json=customer_payload(extra_field="no")
    ).status_code == 422

    first = client.post(
        "/api/v1/customers", headers=admin_headers, json=customer_payload(name="Contoso")
    )
    assert first.status_code == 201
    duplicate = client.post(
        "/api/v1/customers", headers=admin_headers, json=customer_payload(name=" contoso ")
    )
    assert duplicate.status_code == 409
