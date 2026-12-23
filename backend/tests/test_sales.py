"""Quotation and sales-order validation, RBAC, conversion, and audit tests."""

from datetime import date, timedelta
from decimal import Decimal
import json
import secrets
from uuid import UUID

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
from app.models.customer import Customer
from app.models.identity import Permission, Role, RolePermission, User, UserRole
from app.models.inventory import InventoryBalance, InventoryTransaction
from app.models.sales import (
    Quotation,
    SalesDocumentCounter,
    SalesOrder,
    SalesOrderLine,
)


@pytest.fixture
def sales_client(monkeypatch: pytest.MonkeyPatch):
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
        "quotations:create",
        "quotations:update",
        "quotations:change_status",
        "quotations:convert",
        "sales_orders:create",
        "sales_orders:change_status",
        "sales_orders:fulfil",
        "sales_orders:cancel",
        "products:update",
    ]
    with factory() as session, session.begin():
        admin_role = Role(name="admin", description="sales administrator")
        user_role = Role(name="user", description="sales reader")
        permissions = [Permission(code=code) for code in permission_codes]
        read_self = Permission(code="users:read:self")
        # Reading records needs an explicit permission; both roles may read.
        readers = [Permission(code=code) for code in ("quotations:read", "sales_orders:read", "customers:read",)]
        session.add_all([admin_role, user_role, *permissions, read_self, *readers])
        session.flush()
        session.add_all(
            [RolePermission(role_id=admin_role.id, permission_id=p.id) for p in [*permissions, *readers]]
            + [RolePermission(role_id=user_role.id, permission_id=p.id) for p in [read_self, *readers]]
        )
        admin = User(email="sales-admin@example.com", hashed_password=hash_password(admin_password))
        user = User(email="sales-user@example.com", hashed_password=hash_password(user_password))
        session.add_all([admin, user])
        session.flush()
        session.add_all(
            [
                UserRole(user_id=admin.id, role_id=admin_role.id),
                UserRole(user_id=user.id, role_id=user_role.id),
            ]
        )
        customer = Customer(name="Example Customer", email="customer@example.com")
        inactive_customer = Customer(
            name="Inactive Customer", email="inactive@example.com", is_active=False
        )
        unit = UnitOfMeasure(code="EA", name="Each")
        session.add_all([customer, inactive_customer, unit])
        session.flush()
        product = Product(
            sku="SALE-001",
            name="Tracked catalog product",
            unit_id=unit.id,
            product_type="inventory",
            is_active=True,
            tracks_inventory=True,
        )
        inactive_product = Product(
            sku="SALE-002",
            name="Inactive catalog product",
            unit_id=unit.id,
            product_type="inventory",
            is_active=False,
            tracks_inventory=True,
        )
        session.add_all([product, inactive_product])
        session.flush()
        session.add(InventoryBalance(product_id=product.id, quantity=Decimal("17.000")))
        session.add_all(
            [
                SalesDocumentCounter(document_type="quotation", next_value=1),
                SalesDocumentCounter(document_type="sales_order", next_value=1),
            ]
        )

    def override_database_session():
        with factory() as session, session.begin():
            yield session

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db_session] = override_database_session
    with TestClient(app) as client:
        yield (
            client,
            factory,
            admin_password,
            user_password,
            customer.id,
            inactive_customer.id,
            product.id,
            inactive_product.id,
        )
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous_overrides)
    engine.dispose()
    get_settings.cache_clear()


def token(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def quotation_payload(customer_id: UUID | str, product_id: UUID | str, **overrides) -> dict:
    payload = {
        "customer_id": str(customer_id),
        "valid_until": "2030-12-31",
        "notes": "Private negotiation notes",
        "lines": [
            {"product_id": str(product_id), "quantity": "2.500", "unit_price": "3.25"},
            {"product_id": str(product_id), "quantity": "3", "unit_price": "2.10"},
        ],
    }
    payload.update(overrides)
    return payload


def test_quotation_conversion_and_fulfilment_inventory_audit(sales_client) -> None:
    client, factory, admin_password, user_password, customer_id, _, product_id, _ = sales_client
    admin_headers = {
        "Authorization": f"Bearer {token(client, 'sales-admin@example.com', admin_password)}"
    }
    user_headers = {
        "Authorization": f"Bearer {token(client, 'sales-user@example.com', user_password)}"
    }
    assert client.get("/api/v1/quotations").status_code == 401
    created = client.post(
        "/api/v1/quotations",
        headers=admin_headers,
        json=quotation_payload(customer_id, product_id),
    )
    assert created.status_code == 201
    quotation = created.json()
    quote_id = quotation["id"]
    assert quotation["quote_number"] == "QUO-000001"
    assert quotation["status"] == "draft"
    assert quotation["total_amount"] == "14.43"
    assert [line["line_total"] for line in quotation["lines"]] == ["8.13", "6.30"]
    assert client.get(f"/api/v1/quotations/{quote_id}", headers=user_headers).status_code == 200
    assert client.get("/api/v1/quotations", headers=user_headers).status_code == 200

    next_quote = client.post(
        "/api/v1/quotations",
        headers=admin_headers,
        json=quotation_payload(customer_id, product_id, notes=None),
    )
    assert next_quote.status_code == 201
    assert next_quote.json()["quote_number"] == "QUO-000002"
    assert client.patch(
        f"/api/v1/quotations/{quote_id}/status",
        headers=admin_headers,
        json={"status": "accepted"},
    ).status_code == 409

    updated = client.put(
        f"/api/v1/quotations/{quote_id}",
        headers=admin_headers,
        json=quotation_payload(
            customer_id,
            product_id,
            notes="Updated private negotiation notes",
            lines=[
                {"product_id": str(product_id), "quantity": "4", "unit_price": "4.25"}
            ],
        ),
    )
    assert updated.status_code == 200
    assert updated.json()["total_amount"] == "17.00"
    assert client.patch(
        f"/api/v1/quotations/{quote_id}/status", headers=admin_headers, json={"status": "sent"}
    ).status_code == 200
    assert client.patch(
        f"/api/v1/quotations/{quote_id}/status",
        headers=admin_headers,
        json={"status": "accepted"},
    ).status_code == 200

    converted = client.post(f"/api/v1/quotations/{quote_id}/convert", headers=admin_headers)
    assert converted.status_code == 201
    order = converted.json()
    order_id = order["id"]
    assert order["order_number"] == "SO-000001"
    assert order["quotation_id"] == quote_id
    assert order["status"] == "pending"
    assert order["total_amount"] == "17.00"
    assert len(order["lines"]) == 1
    assert client.post(f"/api/v1/quotations/{quote_id}/convert", headers=admin_headers).status_code == 409
    with factory() as session:
        assert session.get(InventoryBalance, product_id).quantity == Decimal("17.000")
    assert client.get(f"/api/v1/sales-orders/{order_id}", headers=user_headers).status_code == 200
    assert client.get("/api/v1/sales-orders", headers=user_headers).status_code == 200

    assert client.patch(
        f"/api/v1/sales-orders/{order_id}/status",
        headers=admin_headers,
        json={"status": "confirmed"},
    ).status_code == 200
    completed = client.patch(
        f"/api/v1/sales-orders/{order_id}/status",
        headers=admin_headers,
        json={"status": "completed"},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    duplicate_fulfil = client.post(
        f"/api/v1/sales-orders/{order_id}/fulfil", headers=admin_headers
    )
    assert duplicate_fulfil.status_code == 409
    with factory() as session:
        assert session.get(InventoryBalance, product_id).quantity == Decimal("13.000")
        movements = session.scalars(
            select(InventoryTransaction).where(InventoryTransaction.sales_order_id == UUID(order_id))
        ).all()
        assert len(movements) == 1
        assert movements[0].transaction_type == "stock_out"
        assert movements[0].quantity == Decimal("4.000")

    cancelled = client.patch(
        f"/api/v1/sales-orders/{order_id}/status",
        headers=admin_headers,
        json={"status": "cancelled"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    duplicate_cancel = client.post(
        f"/api/v1/sales-orders/{order_id}/cancel", headers=admin_headers
    )
    assert duplicate_cancel.status_code == 409

    with factory() as session:
        balance = session.get(InventoryBalance, product_id)
        assert balance.quantity == Decimal("17.000")
        movements = session.scalars(
            select(InventoryTransaction).where(InventoryTransaction.sales_order_id == UUID(order_id))
        ).all()
        assert {movement.transaction_type for movement in movements} == {"stock_out", "stock_in"}
        assert len(movements) == 2
        assert session.scalar(select(func.count()).select_from(SalesOrder)) == 1
        assert session.scalar(select(func.count()).select_from(SalesOrderLine)) == 1
        audit_events = session.scalars(
            select(AuditLog).where(
                AuditLog.action.in_(
                    [
                        "quotation.created",
                        "quotation.updated",
                        "quotation.status_changed",
                        "quotation.converted",
                        "sales_order.created",
                        "sales_order.status_changed",
                        "sales_order.fulfilled",
                        "sales_order.cancelled",
                        "inventory.stock_out",
                        "inventory.stock_in",
                    ]
                )
            )
        ).all()
        actions = {event.action for event in audit_events}
        assert {
            "quotation.created",
            "quotation.updated",
            "quotation.status_changed",
            "quotation.converted",
            "sales_order.created",
            "sales_order.status_changed",
            "sales_order.fulfilled",
            "sales_order.cancelled",
            "inventory.stock_out",
            "inventory.stock_in",
        } <= actions
        metadata = json.dumps([event.event_metadata for event in audit_events])
        for sensitive_or_business_value in (
            "Private negotiation notes",
            "Updated private negotiation notes",
            "3.25",
            "4.25",
            "14.43",
            "17.00",
        ):
            assert sensitive_or_business_value not in metadata


def test_sales_permissions_gate_writes_and_reads_are_authenticated(sales_client) -> None:
    client, _, admin_password, user_password, customer_id, _, product_id, _ = sales_client
    admin_headers = {
        "Authorization": f"Bearer {token(client, 'sales-admin@example.com', admin_password)}"
    }
    user_headers = {
        "Authorization": f"Bearer {token(client, 'sales-user@example.com', user_password)}"
    }
    quotation = client.post(
        "/api/v1/quotations",
        headers=admin_headers,
        json=quotation_payload(customer_id, product_id),
    ).json()
    quote_id = quotation["id"]
    assert client.post(
        "/api/v1/quotations",
        headers=user_headers,
        json=quotation_payload(customer_id, product_id),
    ).status_code == 403
    assert client.put(
        f"/api/v1/quotations/{quote_id}",
        headers=user_headers,
        json=quotation_payload(customer_id, product_id),
    ).status_code == 403
    assert client.patch(
        f"/api/v1/quotations/{quote_id}/status",
        headers=user_headers,
        json={"status": "sent"},
    ).status_code == 403
    assert client.post(f"/api/v1/quotations/{quote_id}/convert", headers=user_headers).status_code == 403
    client.patch(
        f"/api/v1/quotations/{quote_id}/status", headers=admin_headers, json={"status": "sent"}
    )
    client.patch(
        f"/api/v1/quotations/{quote_id}/status", headers=admin_headers, json={"status": "accepted"}
    )
    order = client.post(f"/api/v1/quotations/{quote_id}/convert", headers=admin_headers).json()
    assert client.patch(
        f"/api/v1/sales-orders/{order['id']}/status",
        headers=user_headers,
        json={"status": "confirmed"},
    ).status_code == 403
    assert client.get("/api/v1/quotations", headers=user_headers).status_code == 200
    assert client.get("/api/v1/sales-orders", headers=user_headers).status_code == 200


def test_conversion_requires_quotation_and_sales_order_permissions(sales_client) -> None:
    client, factory, admin_password, user_password, customer_id, _, product_id, _ = sales_client
    admin_headers = {
        "Authorization": f"Bearer {token(client, 'sales-admin@example.com', admin_password)}"
    }
    user_headers = {
        "Authorization": f"Bearer {token(client, 'sales-user@example.com', user_password)}"
    }
    quotation = client.post(
        "/api/v1/quotations",
        headers=admin_headers,
        json=quotation_payload(customer_id, product_id),
    ).json()
    quotation_id = quotation["id"]
    client.patch(
        f"/api/v1/quotations/{quotation_id}/status", headers=admin_headers, json={"status": "sent"}
    )
    client.patch(
        f"/api/v1/quotations/{quotation_id}/status", headers=admin_headers, json={"status": "accepted"}
    )

    with factory() as session, session.begin():
        user = session.scalar(select(User).where(User.email == "sales-user@example.com"))
        user_role_id = session.scalar(select(UserRole.role_id).where(UserRole.user_id == user.id))
        convert_permission_id = session.scalar(
            select(Permission.id).where(Permission.code == "quotations:convert")
        )
        order_permission_id = session.scalar(
            select(Permission.id).where(Permission.code == "sales_orders:create")
        )
        assert user_role_id and convert_permission_id and order_permission_id
        session.add(RolePermission(role_id=user_role_id, permission_id=convert_permission_id))

    assert client.post(
        f"/api/v1/quotations/{quotation_id}/convert", headers=user_headers
    ).status_code == 403

    with factory() as session, session.begin():
        user = session.scalar(select(User).where(User.email == "sales-user@example.com"))
        user_role_id = session.scalar(select(UserRole.role_id).where(UserRole.user_id == user.id))
        order_permission_id = session.scalar(
            select(Permission.id).where(Permission.code == "sales_orders:create")
        )
        assert user_role_id and order_permission_id
        session.add(RolePermission(role_id=user_role_id, permission_id=order_permission_id))
    assert client.post(
        f"/api/v1/quotations/{quotation_id}/convert", headers=user_headers
    ).status_code == 201


def test_sales_rejects_inactive_references_and_invalid_line_values(sales_client) -> None:
    client, _, admin_password, _, customer_id, inactive_customer_id, product_id, inactive_product_id = sales_client
    admin_headers = {
        "Authorization": f"Bearer {token(client, 'sales-admin@example.com', admin_password)}"
    }
    assert client.post(
        "/api/v1/quotations",
        headers=admin_headers,
        json=quotation_payload(inactive_customer_id, product_id),
    ).status_code == 422
    assert client.post(
        "/api/v1/quotations",
        headers=admin_headers,
        json=quotation_payload(customer_id, inactive_product_id),
    ).status_code == 422
    for line in (
        {"product_id": str(product_id), "quantity": "0", "unit_price": "1.00"},
        {"product_id": str(product_id), "quantity": "1.0001", "unit_price": "1.00"},
        {"product_id": str(product_id), "quantity": "1", "unit_price": "-0.01"},
        {"product_id": str(product_id), "quantity": "1", "unit_price": "1.001"},
    ):
        assert client.post(
            "/api/v1/quotations",
            headers=admin_headers,
            json=quotation_payload(customer_id, product_id, lines=[line]),
        ).status_code == 422
    assert client.post(
        "/api/v1/quotations",
        headers=admin_headers,
        json=quotation_payload(customer_id, product_id, lines=[]),
    ).status_code == 422


@pytest.mark.parametrize("deactivate_target", ["customer", "product"])
def test_conversion_revalidates_customer_and_products(sales_client, deactivate_target: str) -> None:
    client, factory, admin_password, _, customer_id, _, product_id, _ = sales_client
    admin_headers = {
        "Authorization": f"Bearer {token(client, 'sales-admin@example.com', admin_password)}"
    }
    quote = client.post(
        "/api/v1/quotations",
        headers=admin_headers,
        json=quotation_payload(customer_id, product_id),
    ).json()
    quote_id = quote["id"]
    client.patch(
        f"/api/v1/quotations/{quote_id}/status", headers=admin_headers, json={"status": "sent"}
    )
    client.patch(
        f"/api/v1/quotations/{quote_id}/status", headers=admin_headers, json={"status": "accepted"}
    )
    with factory() as session, session.begin():
        if deactivate_target == "customer":
            session.get(Customer, customer_id).is_active = False
        else:
            session.get(Product, product_id).is_active = False
    assert client.post(f"/api/v1/quotations/{quote_id}/convert", headers=admin_headers).status_code == 422
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(SalesOrder)) == 0


def test_accepted_expired_quotation_cannot_be_converted(sales_client) -> None:
    client, factory, admin_password, _, customer_id, _, product_id, _ = sales_client
    admin_headers = {
        "Authorization": f"Bearer {token(client, 'sales-admin@example.com', admin_password)}"
    }
    quote = client.post(
        "/api/v1/quotations",
        headers=admin_headers,
        json=quotation_payload(customer_id, product_id),
    ).json()
    quote_id = quote["id"]
    assert client.patch(
        f"/api/v1/quotations/{quote_id}/status", headers=admin_headers, json={"status": "sent"}
    ).status_code == 200
    assert client.patch(
        f"/api/v1/quotations/{quote_id}/status",
        headers=admin_headers,
        json={"status": "accepted"},
    ).status_code == 200

    with factory() as session, session.begin():
        quotation = session.get(Quotation, UUID(quote_id))
        quotation.valid_until = date.today() - timedelta(days=1)

    response = client.post(f"/api/v1/quotations/{quote_id}/convert", headers=admin_headers)
    assert response.status_code == 409
    assert response.json()["detail"] == "An expired quotation cannot be converted."
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(SalesOrder)) == 0


def test_fulfilment_failure_rolls_back_prior_stock_movements(sales_client) -> None:
    client, factory, admin_password, _, customer_id, _, product_id, _ = sales_client
    admin_headers = {
        "Authorization": f"Bearer {token(client, 'sales-admin@example.com', admin_password)}"
    }
    with factory() as session, session.begin():
        existing = session.get(Product, product_id)
        scarce = Product(
            id=UUID(int=(2**128 - 1)),
            sku="SALE-999",
            name="Scarce tracked product",
            unit_id=existing.unit_id,
            product_type="inventory",
            tracks_inventory=True,
        )
        session.add(scarce)
        session.flush()
        session.add(InventoryBalance(product_id=scarce.id, quantity=Decimal("1.000")))
        scarce_id = scarce.id

    quotation = client.post(
        "/api/v1/quotations", headers=admin_headers,
        json=quotation_payload(
            customer_id,
            product_id,
            lines=[
                {"product_id": str(product_id), "quantity": "1", "unit_price": "2.00"},
                {"product_id": str(scarce_id), "quantity": "2", "unit_price": "2.00"},
            ],
        ),
    ).json()
    quote_id = quotation["id"]
    assert client.patch(
        f"/api/v1/quotations/{quote_id}/status", headers=admin_headers, json={"status": "sent"}
    ).status_code == 200
    assert client.patch(
        f"/api/v1/quotations/{quote_id}/status", headers=admin_headers, json={"status": "accepted"}
    ).status_code == 200
    order = client.post(f"/api/v1/quotations/{quote_id}/convert", headers=admin_headers).json()
    order_id = UUID(order["id"])
    assert client.patch(
        f"/api/v1/sales-orders/{order_id}/status", headers=admin_headers,
        json={"status": "confirmed"},
    ).status_code == 200

    failed = client.post(f"/api/v1/sales-orders/{order_id}/fulfil", headers=admin_headers)
    assert failed.status_code == 409
    assert client.get(f"/api/v1/sales-orders/{order_id}", headers=admin_headers).json()["status"] == "confirmed"
    with factory() as session:
        assert session.get(InventoryBalance, product_id).quantity == Decimal("17.000")
        assert session.get(InventoryBalance, scarce_id).quantity == Decimal("1.000")
        assert session.scalar(
            select(func.count()).select_from(InventoryTransaction)
            .where(InventoryTransaction.sales_order_id == order_id)
        ) == 0
        assert session.scalar(
            select(func.count()).select_from(AuditLog)
            .where(AuditLog.action == "sales_order.fulfilled", AuditLog.entity_id == str(order_id))
        ) == 0


def test_cancel_before_fulfilment_does_not_move_inventory_and_write_permissions_are_separate(sales_client) -> None:
    client, factory, admin_password, user_password, customer_id, _, product_id, _ = sales_client
    admin_headers = {
        "Authorization": f"Bearer {token(client, 'sales-admin@example.com', admin_password)}"
    }
    user_headers = {
        "Authorization": f"Bearer {token(client, 'sales-user@example.com', user_password)}"
    }
    quotation = client.post(
        "/api/v1/quotations", headers=admin_headers,
        json=quotation_payload(customer_id, product_id),
    ).json()
    quote_id = quotation["id"]
    for status_value in ("sent", "accepted"):
        assert client.patch(
            f"/api/v1/quotations/{quote_id}/status", headers=admin_headers,
            json={"status": status_value},
        ).status_code == 200
    order = client.post(f"/api/v1/quotations/{quote_id}/convert", headers=admin_headers).json()
    order_id = order["id"]
    assert client.post(f"/api/v1/sales-orders/{order_id}/fulfil", headers=user_headers).status_code == 403
    assert client.post(f"/api/v1/sales-orders/{order_id}/cancel", headers=user_headers).status_code == 403
    cancelled = client.post(f"/api/v1/sales-orders/{order_id}/cancel", headers=admin_headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    with factory() as session:
        assert session.get(InventoryBalance, product_id).quantity == Decimal("17.000")
        assert session.scalar(
            select(func.count()).select_from(InventoryTransaction)
            .where(InventoryTransaction.sales_order_id == UUID(order_id))
        ) == 0


def test_product_inventory_tracking_cannot_be_disabled_before_fulfilled_order_is_cancelled(sales_client) -> None:
    client, factory, admin_password, _, customer_id, _, product_id, _ = sales_client
    headers = {
        "Authorization": f"Bearer {token(client, 'sales-admin@example.com', admin_password)}"
    }
    with factory() as session:
        product = session.get(Product, product_id)
        payload = {
            "sku": product.sku,
            "name": product.name,
            "description": product.description,
            "category_id": str(product.category_id) if product.category_id else None,
            "unit_id": str(product.unit_id),
            "product_type": product.product_type,
            "is_active": product.is_active,
            "tracks_inventory": False,
        }
    quotation = client.post(
        "/api/v1/quotations", headers=headers,
        json=quotation_payload(
            customer_id, product_id,
            lines=[{"product_id": str(product_id), "quantity": "17", "unit_price": "1.00"}],
        ),
    ).json()
    quote_id = quotation["id"]
    for status_value in ("sent", "accepted"):
        assert client.patch(
            f"/api/v1/quotations/{quote_id}/status", headers=headers,
            json={"status": status_value},
        ).status_code == 200
    order = client.post(f"/api/v1/quotations/{quote_id}/convert", headers=headers).json()
    assert client.patch(
        f"/api/v1/sales-orders/{order['id']}/status", headers=headers,
        json={"status": "confirmed"},
    ).status_code == 200
    assert client.post(f"/api/v1/sales-orders/{order['id']}/fulfil", headers=headers).status_code == 200
    disabled = client.put(f"/api/v1/products/{product_id}", headers=headers, json=payload)
    assert disabled.status_code == 409
    assert "fulfilled sales order" in disabled.json()["detail"]
