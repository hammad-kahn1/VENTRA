"""Inventory balance, stock movement, authorization, and audit tests."""

from decimal import Decimal
import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.passwords import hash_password
from app.database.base import Base
from app.database.session import get_db_session
from app.main import app
from app.models.audit_log import AuditLog
from app.models.catalog import Product, UnitOfMeasure
from app.models.identity import Permission, Role, RolePermission, User, UserRole
from app.models.inventory import InventoryBalance, InventoryTransaction


@pytest.fixture
def inventory_client(monkeypatch: pytest.MonkeyPatch):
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
    with factory() as session, session.begin():
        admin_role = Role(name="admin", description="inventory administrator")
        user_role = Role(name="user", description="read-only inventory user")
        permissions = [
            Permission(code="inventory:stock_in"),
            Permission(code="inventory:stock_out"),
            Permission(code="products:update"),
        ]
        inventory_read = Permission(code="inventory:read")
        session.add_all([admin_role, user_role, *permissions, inventory_read])
        session.flush()
        session.add_all(
            [RolePermission(role_id=admin_role.id, permission_id=p.id) for p in [*permissions, inventory_read]]
            + [RolePermission(role_id=user_role.id, permission_id=inventory_read.id)]
        )
        admin = User(
            email="inventory-admin@example.com", hashed_password=hash_password(admin_password)
        )
        user = User(
            email="inventory-user@example.com", hashed_password=hash_password(user_password)
        )
        session.add_all([admin, user])
        session.flush()
        session.add_all(
            [
                UserRole(user_id=admin.id, role_id=admin_role.id),
                UserRole(user_id=user.id, role_id=user_role.id),
            ]
        )
        unit = UnitOfMeasure(code="EA", name="Each")
        session.add(unit)
        session.flush()
        product = Product(
            sku="INV-001",
            name="Tracked item",
            unit_id=unit.id,
            product_type="inventory",
            tracks_inventory=True,
        )
        service = Product(
            sku="SVC-001",
            name="Non-stock service",
            unit_id=unit.id,
            product_type="service",
            tracks_inventory=False,
        )
        session.add_all([product, service])
        session.flush()
        session.add(InventoryBalance(product_id=product.id, quantity=Decimal("5.000")))

    def override_database_session():
        with factory() as session, session.begin():
            yield session

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db_session] = override_database_session
    with TestClient(app) as client:
        yield client, factory, admin_password, user_password, product.id, service.id
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous_overrides)
    engine.dispose()
    get_settings.cache_clear()


def access_token(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def test_stock_movements_update_balance_and_audit_safely(inventory_client) -> None:
    client, factory, admin_password, user_password, product_id, _ = inventory_client
    admin_headers = {
        "Authorization": f"Bearer {access_token(client, 'inventory-admin@example.com', admin_password)}"
    }
    user_headers = {
        "Authorization": f"Bearer {access_token(client, 'inventory-user@example.com', user_password)}"
    }
    assert client.get("/api/v1/inventory/balances").status_code == 401
    initial = client.get(f"/api/v1/inventory/balances/{product_id}", headers=user_headers)
    assert initial.status_code == 200
    assert initial.json()["quantity"] == "5.000"
    assert client.get("/api/v1/inventory/transactions", headers=user_headers).status_code == 200

    movement = {
        "product_id": str(product_id),
        "quantity": "2.500",
        "transaction_date": "2026-12-01T09:30:00Z",
        "reference": "COUNT-2026-12",
        "notes": "Cycle count adjustment note",
    }
    assert client.post("/api/v1/inventory/stock-in", headers=user_headers, json=movement).status_code == 403
    assert client.post("/api/v1/inventory/stock-out", headers=user_headers, json=movement).status_code == 403

    stock_in = client.post("/api/v1/inventory/stock-in", headers=admin_headers, json=movement)
    assert stock_in.status_code == 201
    assert stock_in.json()["transaction_type"] == "stock_in"
    stock_out = client.post(
        "/api/v1/inventory/stock-out",
        headers=admin_headers,
        json={**movement, "quantity": "1.250", "reference": "ISSUE-2026-12"},
    )
    assert stock_out.status_code == 201
    assert stock_out.json()["transaction_type"] == "stock_out"

    current = client.get(f"/api/v1/inventory/balances/{product_id}", headers=user_headers)
    assert current.json()["quantity"] == "6.250"
    history = client.get(
        "/api/v1/inventory/transactions",
        headers=user_headers,
        params={"product_id": str(product_id)},
    )
    assert history.status_code == 200
    assert len(history.json()) == 2
    assert history.json()[0]["reference"] in {"COUNT-2026-12", "ISSUE-2026-12"}

    with factory() as session:
        events = session.scalars(
            select(AuditLog).where(AuditLog.action.in_(["inventory.stock_in", "inventory.stock_out"]))
        ).all()
        assert {record.action for record in events} == {"inventory.stock_in", "inventory.stock_out"}
        assert all(record.event_metadata == {} for record in events)
        serialized_metadata = repr([record.event_metadata for record in events])
        assert "COUNT-2026-12" not in serialized_metadata
        assert "ISSUE-2026-12" not in serialized_metadata
        assert "Cycle count adjustment note" not in serialized_metadata
        assert session.scalar(select(func.count()).select_from(InventoryTransaction)) == 2


def test_stock_out_cannot_overdraw_and_failed_request_is_atomic(inventory_client) -> None:
    client, factory, admin_password, _, product_id, _ = inventory_client
    headers = {
        "Authorization": f"Bearer {access_token(client, 'inventory-admin@example.com', admin_password)}"
    }
    response = client.post(
        "/api/v1/inventory/stock-out",
        headers=headers,
        json={"product_id": str(product_id), "quantity": "5.001"},
    )
    assert response.status_code == 409

    with factory() as session:
        assert session.get(InventoryBalance, product_id).quantity == Decimal("5.000")
        assert session.scalar(select(func.count()).select_from(InventoryTransaction)) == 0
        assert session.scalar(
            select(func.count()).where(AuditLog.action == "inventory.stock_out")
        ) == 0


def test_stock_in_and_stock_out_permissions_are_independent(inventory_client) -> None:
    client, factory, _, user_password, product_id, _ = inventory_client
    with factory() as session, session.begin():
        user = session.scalar(select(User).where(User.email == "inventory-user@example.com"))
        role_id = session.scalar(select(UserRole.role_id).where(UserRole.user_id == user.id))
        permission_id = session.scalar(
            select(Permission.id).where(Permission.code == "inventory:stock_in")
        )
        assert role_id is not None and permission_id is not None
        session.add(RolePermission(role_id=role_id, permission_id=permission_id))

    headers = {
        "Authorization": f"Bearer {access_token(client, 'inventory-user@example.com', user_password)}"
    }
    body = {"product_id": str(product_id), "quantity": "1"}
    assert client.post("/api/v1/inventory/stock-in", headers=headers, json=body).status_code == 201
    assert client.post("/api/v1/inventory/stock-out", headers=headers, json=body).status_code == 403


@pytest.mark.parametrize("quantity", ["0", "-1", "1.0001", "9999999999999999"])
def test_stock_movement_rejects_invalid_quantity(inventory_client, quantity: str) -> None:
    client, _, admin_password, _, product_id, _ = inventory_client
    headers = {
        "Authorization": f"Bearer {access_token(client, 'inventory-admin@example.com', admin_password)}"
    }
    response = client.post(
        "/api/v1/inventory/stock-in",
        headers=headers,
        json={"product_id": str(product_id), "quantity": quantity},
    )
    assert response.status_code == 422


def test_only_inventory_tracked_products_can_move_stock(inventory_client) -> None:
    client, _, admin_password, _, _, service_id = inventory_client
    headers = {
        "Authorization": f"Bearer {access_token(client, 'inventory-admin@example.com', admin_password)}"
    }
    response = client.post(
        "/api/v1/inventory/stock-in",
        headers=headers,
        json={"product_id": str(service_id), "quantity": "1"},
    )
    assert response.status_code == 422


def test_inventory_tracking_cannot_be_disabled_while_balance_is_positive(inventory_client) -> None:
    client, factory, admin_password, _, product_id, _ = inventory_client
    headers = {
        "Authorization": f"Bearer {access_token(client, 'inventory-admin@example.com', admin_password)}"
    }
    with factory() as session:
        product = session.get(Product, product_id)
        unit_id = product.unit_id
        payload = {
            "sku": product.sku,
            "name": product.name,
            "description": product.description,
            "category_id": None,
            "unit_id": str(unit_id),
            "product_type": product.product_type,
            "is_active": product.is_active,
            "tracks_inventory": False,
        }
    response = client.put(f"/api/v1/products/{product_id}", headers=headers, json=payload)
    assert response.status_code == 409


def test_balance_follows_inventory_tracking_flag_when_zero(inventory_client) -> None:
    client, factory, admin_password, _, product_id, _ = inventory_client
    headers = {
        "Authorization": f"Bearer {access_token(client, 'inventory-admin@example.com', admin_password)}"
    }
    stock_out = client.post(
        "/api/v1/inventory/stock-out",
        headers=headers,
        json={"product_id": str(product_id), "quantity": "5"},
    )
    assert stock_out.status_code == 201
    with factory() as session:
        product = session.get(Product, product_id)
        payload = {
            "sku": product.sku,
            "name": product.name,
            "unit_id": str(product.unit_id),
            "product_type": product.product_type,
            "is_active": product.is_active,
            "tracks_inventory": False,
        }
    assert client.put(f"/api/v1/products/{product_id}", headers=headers, json=payload).status_code == 200
    assert client.get(f"/api/v1/inventory/balances/{product_id}", headers=headers).status_code == 404
    payload["tracks_inventory"] = True
    assert client.put(f"/api/v1/products/{product_id}", headers=headers, json=payload).status_code == 200
    balance = client.get(f"/api/v1/inventory/balances/{product_id}", headers=headers)
    assert balance.status_code == 200
    assert balance.json()["quantity"] == "0.000"
