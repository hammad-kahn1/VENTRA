"""Product catalog CRUD, validation, RBAC, and audit coverage."""

import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from uuid import UUID

from app.core.config import get_settings
from app.core.passwords import hash_password
from app.database.base import Base
from app.database.session import get_db_session
from app.main import app
from app.models.audit_log import AuditLog
from app.models.catalog import Product, ProductCategory, UnitOfMeasure
from app.models.identity import Permission, Role, RolePermission, User, UserRole
from app.models.inventory import InventoryBalance


@pytest.fixture
def catalog_client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_urlsafe(48))
    get_settings.cache_clear()
    admin_password = secrets.token_urlsafe(24)
    user_password = secrets.token_urlsafe(24)
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    permission_codes = [
        "audit_logs:read",
        "product_categories:create",
        "product_categories:update",
        "product_categories:delete",
        "units:create",
        "units:update",
        "units:delete",
        "products:create",
        "products:update",
        "products:delete",
    ]
    with factory() as session, session.begin():
        admin_role = Role(name="admin", description="test administrator")
        user_role = Role(name="user", description="test user")
        permissions = [Permission(code=code) for code in permission_codes]
        session.add_all([admin_role, user_role, *permissions])
        session.flush()
        session.add_all(
            [RolePermission(role_id=admin_role.id, permission_id=p.id) for p in permissions]
        )
        admin = User(
            email="catalog-admin@example.com", hashed_password=hash_password(admin_password)
        )
        user = User(
            email="catalog-user@example.com", hashed_password=hash_password(user_password)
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


def token(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def test_catalog_crud_authorization_and_audit(catalog_client) -> None:
    client, factory, admin_password, user_password = catalog_client
    admin_headers = {
        "Authorization": f"Bearer {token(client, 'catalog-admin@example.com', admin_password)}"
    }
    user_headers = {
        "Authorization": f"Bearer {token(client, 'catalog-user@example.com', user_password)}"
    }

    assert client.get("/api/v1/products").status_code == 401
    assert client.get("/api/v1/products", headers=user_headers).status_code == 200
    category_payload = {"name": "  Hardware  ", "description": "Tools and fixtures"}
    assert client.post(
        "/api/v1/product-categories", headers=user_headers, json=category_payload
    ).status_code == 403
    category_response = client.post(
        "/api/v1/product-categories", headers=admin_headers, json=category_payload
    )
    assert category_response.status_code == 201
    category = category_response.json()
    assert category["name"] == "Hardware"
    category_update = client.put(
        f"/api/v1/product-categories/{category['id']}",
        headers=admin_headers,
        json={"name": "Hardware", "description": "Fasteners", "is_active": True},
    )
    assert category_update.status_code == 200
    assert client.put(
        f"/api/v1/product-categories/{category['id']}",
        headers=user_headers,
        json={"name": "Hardware", "description": "Fasteners", "is_active": True},
    ).status_code == 403

    unit_response = client.post(
        "/api/v1/units",
        headers=admin_headers,
        json={"code": " ea ", "name": "Each", "symbol": "ea"},
    )
    assert unit_response.status_code == 201
    unit = unit_response.json()
    assert unit["code"] == "EA"
    unit_update = client.put(
        f"/api/v1/units/{unit['id']}",
        headers=admin_headers,
        json={"code": "EA", "name": "Each", "symbol": "each"},
    )
    assert unit_update.status_code == 200
    assert client.put(
        f"/api/v1/units/{unit['id']}",
        headers=user_headers,
        json={"code": "EA", "name": "Each", "symbol": "each"},
    ).status_code == 403

    payload = {
        "sku": "  bolt-001 ",
        "name": "Hex bolt",
        "description": "M8 fastener",
        "category_id": category["id"],
        "unit_id": unit["id"],
        "product_type": "inventory",
        "is_active": True,
        "tracks_inventory": True,
    }
    assert client.post("/api/v1/products", headers=user_headers, json=payload).status_code == 403
    created = client.post("/api/v1/products", headers=admin_headers, json=payload)
    assert created.status_code == 201
    product = created.json()
    assert product["sku"] == "BOLT-001"
    with factory() as session:
        balance = session.get(InventoryBalance, UUID(product["id"]))
        assert balance is not None
        assert str(balance.quantity) == "0.000"
    assert client.get(f"/api/v1/products/{product['id']}", headers=user_headers).status_code == 200
    listed = client.get("/api/v1/products", headers=user_headers, params={"q": "BOLT"})
    assert listed.json()[0]["id"] == product["id"]

    duplicate_sku = client.post(
        "/api/v1/products", headers=admin_headers, json={**payload, "sku": "bolt-001"}
    )
    assert duplicate_sku.status_code == 409
    assert client.delete(
        f"/api/v1/product-categories/{category['id']}", headers=admin_headers
    ).status_code == 409
    assert client.delete(
        f"/api/v1/units/{unit['id']}", headers=admin_headers
    ).status_code == 409

    changed = {**payload, "name": "Hex bolt M8"}
    updated = client.put(
        f"/api/v1/products/{product['id']}", headers=admin_headers, json=changed
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Hex bolt M8"
    assert client.put(
        f"/api/v1/products/{product['id']}", headers=user_headers, json=changed
    ).status_code == 403

    assert client.delete(f"/api/v1/products/{product['id']}", headers=admin_headers).status_code == 204
    assert client.delete(
        f"/api/v1/product-categories/{category['id']}", headers=admin_headers
    ).status_code == 204
    assert client.delete(f"/api/v1/units/{unit['id']}", headers=admin_headers).status_code == 204

    with factory() as session:
        records = session.scalars(select(AuditLog)).all()
        actions = {record.action for record in records}
        assert {
            "product_category.created",
            "product_category.updated",
            "product_category.deleted",
            "unit_of_measure.created",
            "unit_of_measure.updated",
            "unit_of_measure.deleted",
            "product.created",
            "product.updated",
            "product.deleted",
        } <= actions
        product_update = next(record for record in records if record.action == "product.updated")
        assert product_update.event_metadata == {"changed_fields": ["name"]}
        category_change = next(
            record for record in records if record.action == "product_category.updated"
        )
        unit_change = next(
            record for record in records if record.action == "unit_of_measure.updated"
        )
        assert category_change.event_metadata == {"changed_fields": ["description"]}
        assert unit_change.event_metadata == {"changed_fields": ["symbol"]}
        serialized_metadata = str([record.event_metadata for record in records])
        for sensitive_or_entity_value in (
            admin_password,
            user_password,
            admin_headers["Authorization"],
            "BOLT-001",
            "Hex bolt M8",
            "M8 fastener",
            "Hardware",
            "Tools and fixtures",
            "Fasteners",
            "each",
        ):
            assert sensitive_or_entity_value not in serialized_metadata


def test_catalog_validates_inputs_references_and_uniqueness(catalog_client) -> None:
    client, _, admin_password, _ = catalog_client
    headers = {
        "Authorization": f"Bearer {token(client, 'catalog-admin@example.com', admin_password)}"
    }
    invalid_category = client.post(
        "/api/v1/product-categories", headers=headers, json={"name": "   "}
    )
    assert invalid_category.status_code == 422
    assert client.post(
        "/api/v1/product-categories", headers=headers, json={"name": "Hardware"}
    ).status_code == 201
    assert client.post(
        "/api/v1/product-categories", headers=headers, json={"name": "Hardware"}
    ).status_code == 409

    unit = client.post(
        "/api/v1/units", headers=headers, json={"code": "EA", "name": "Each"}
    )
    assert unit.status_code == 201
    assert client.post(
        "/api/v1/units", headers=headers, json={"code": "ea", "name": "Each"}
    ).status_code == 409
    invalid_type = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "sku": "SVC-1",
            "name": "Service",
            "unit_id": unit.json()["id"],
            "product_type": "service",
            "tracks_inventory": True,
        },
    )
    assert invalid_type.status_code == 422
    missing_unit = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "sku": "ITEM-1",
            "name": "Item",
            "unit_id": "00000000-0000-4000-8000-000000000000",
            "product_type": "inventory",
            "tracks_inventory": True,
        },
    )
    assert missing_unit.status_code == 422


def test_catalog_delete_permissions_are_separate(catalog_client) -> None:
    client, _, _, user_password = catalog_client
    headers = {
        "Authorization": f"Bearer {token(client, 'catalog-user@example.com', user_password)}"
    }
    for path, payload in (
        ("/api/v1/product-categories", {"name": "Unauthorized"}),
        ("/api/v1/units", {"code": "EA", "name": "Each"}),
    ):
        assert client.post(path, headers=headers, json=payload).status_code == 403
    assert client.delete(
        "/api/v1/product-categories/00000000-0000-4000-8000-000000000000", headers=headers
    ).status_code == 403
    assert client.delete(
        "/api/v1/units/00000000-0000-4000-8000-000000000000", headers=headers
    ).status_code == 403
    assert client.delete(
        "/api/v1/products/00000000-0000-4000-8000-000000000000", headers=headers
    ).status_code == 403
