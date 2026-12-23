"""Purchase order, receipt, inventory, authorization, and concurrency tests."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json
import secrets
import threading
from uuid import UUID

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.passwords import hash_password
from app.database.base import Base
from app.database.session import get_db_session
from app.main import app
from app.models.audit_log import AuditLog
from app.models.catalog import Product, UnitOfMeasure
from app.models.identity import Permission, Role, RolePermission, User, UserRole
from app.models.inventory import InventoryBalance, InventoryTransaction
from app.models.purchasing import (
    GoodsReceipt,
    GoodsReceiptLine,
    PurchaseDocumentCounter,
    PurchaseOrder,
    PurchaseOrderLine,
)
from app.models.supplier import Supplier
from app.schemas.purchasing import GoodsReceiptCreate, GoodsReceiptLineCreate
from app.services.audit import record_role_permission_change
from app.services.purchasing import create_goods_receipt

PURCHASE_PERMISSIONS = [
    "purchase_orders:create",
    "purchase_orders:update",
    "purchase_orders:submit",
    "purchase_orders:approve",
    "purchase_orders:cancel",
    "goods_receipts:create",
    "products:update",
]


@pytest.fixture
def purchasing_client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_urlsafe(48))
    get_settings.cache_clear()
    admin_password = secrets.token_urlsafe(24)
    user_password = secrets.token_urlsafe(24)
    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'purchasing.db'}",
        connect_args={"check_same_thread": False, "timeout": 15},
    )

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=15000")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    with factory() as session, session.begin():
        admin_role = Role(name="admin", description="purchase administrator")
        user_role = Role(name="user", description="purchase reader")
        permissions = [Permission(code=code) for code in PURCHASE_PERMISSIONS]
        read_self = Permission(code="users:read:self")
        # Reading records needs an explicit permission; both roles may read.
        readers = [Permission(code=code) for code in ("purchase_orders:read", "goods_receipts:read",)]
        session.add_all([admin_role, user_role, *permissions, read_self, *readers])
        session.flush()
        session.add_all(
            [RolePermission(role_id=admin_role.id, permission_id=p.id) for p in [*permissions, *readers]]
            + [RolePermission(role_id=user_role.id, permission_id=p.id) for p in [read_self, *readers]]
        )
        admin = User(
            email="purchase-admin@example.com", hashed_password=hash_password(admin_password)
        )
        user = User(
            email="purchase-user@example.com", hashed_password=hash_password(user_password)
        )
        session.add_all([admin, user])
        session.flush()
        session.add_all(
            [
                UserRole(user_id=admin.id, role_id=admin_role.id),
                UserRole(user_id=user.id, role_id=user_role.id),
            ]
        )
        supplier = Supplier(name="Active Supplier", email="supplier@example.com")
        inactive_supplier = Supplier(name="Inactive Supplier", is_active=False)
        unit = UnitOfMeasure(code="EA", name="Each")
        session.add_all([supplier, inactive_supplier, unit])
        session.flush()
        products = [
            Product(
                sku="PUR-001",
                name="Tracked product one",
                unit_id=unit.id,
                product_type="inventory",
                is_active=True,
                tracks_inventory=True,
            ),
            Product(
                sku="PUR-002",
                name="Tracked product two",
                unit_id=unit.id,
                product_type="inventory",
                is_active=True,
                tracks_inventory=True,
            ),
            Product(
                sku="PUR-003",
                name="Inactive product",
                unit_id=unit.id,
                product_type="inventory",
                is_active=False,
                tracks_inventory=True,
            ),
            Product(
                sku="PUR-004",
                name="Non-stock service",
                unit_id=unit.id,
                product_type="service",
                is_active=True,
                tracks_inventory=False,
            ),
        ]
        session.add_all(products)
        session.flush()
        session.add_all(
            [
                InventoryBalance(product_id=products[0].id, quantity=Decimal("10.000")),
                InventoryBalance(product_id=products[1].id, quantity=Decimal("20.000")),
                InventoryBalance(product_id=products[2].id, quantity=Decimal("0.000")),
            ]
        )

        session.add_all(
            [
                # One counter row per kind; document numbers are transactionally allocated.
                PurchaseDocumentCounter(document_type="purchase_order", next_value=1),
                PurchaseDocumentCounter(document_type="goods_receipt", next_value=1),
            ]
        )

    def override_database_session():
        with factory() as session, session.begin():
            yield session

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db_session] = override_database_session
    with TestClient(app) as client:
        yield {
            "client": client,
            "factory": factory,
            "admin_password": admin_password,
            "user_password": user_password,
            "supplier_id": supplier.id,
            "inactive_supplier_id": inactive_supplier.id,
            "product_ids": [product.id for product in products],
            "admin_id": admin.id,
        }
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous_overrides)
    engine.dispose()
    get_settings.cache_clear()


def _token(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def _headers(client: TestClient, password: str, email: str = "purchase-admin@example.com") -> dict:
    return {"Authorization": f"Bearer {_token(client, email, password)}"}


def _order_payload(supplier_id: UUID, product_ids: list[UUID], **overrides) -> dict:
    payload = {
        "supplier_id": str(supplier_id),
        "order_date": "2026-12-16",
        "expected_date": "2026-12-30",
        "notes": "Confidential procurement note",
        "lines": [
            {"product_id": str(product_ids[0]), "quantity_ordered": "5.000", "unit_cost": "4.50"},
            {"product_id": str(product_ids[1]), "quantity_ordered": "2.500", "unit_cost": "2.00"},
        ],
    }
    payload.update(overrides)
    return payload


def _create_and_approve(client: TestClient, headers: dict, supplier_id: UUID, product_ids: list[UUID], lines=None):
    payload = _order_payload(supplier_id, product_ids)
    if lines is not None:
        payload["lines"] = lines
    response = client.post("/api/v1/purchase-orders", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    order = response.json()
    assert order["order_number"].startswith("PO-")
    submitted = client.post(
        f"/api/v1/purchase-orders/{order['id']}/submit", headers=headers
    )
    assert submitted.status_code == 200, submitted.text
    approved = client.post(
        f"/api/v1/purchase-orders/{order['id']}/approve", headers=headers
    )
    assert approved.status_code == 200, approved.text
    return approved.json()


def _receipt_payload(lines: list[tuple[str, str]], **overrides) -> dict:
    payload = {
        "received_at": "2026-12-16T10:30:00Z",
        "reference": "DELIVERY-REF-42",
        "notes": "Dock receipt note",
        "lines": [
            {"purchase_order_line_id": line_id, "quantity": quantity}
            for line_id, quantity in lines
        ],
    }
    payload.update(overrides)
    return payload


def _receive(client: TestClient, headers: dict, order_id: str, key: str, payload: dict):
    return client.post(
        f"/api/v1/purchase-orders/{order_id}/receipts",
        headers={**headers, "Idempotency-Key": key},
        json=payload,
    )


def test_purchase_workflow_receipts_and_inventory_are_consistent(purchasing_client) -> None:
    client = purchasing_client["client"]
    factory = purchasing_client["factory"]
    headers = _headers(client, purchasing_client["admin_password"])
    order = _create_and_approve(
        client,
        headers,
        purchasing_client["supplier_id"],
        purchasing_client["product_ids"],
    )
    assert order["status"] == "approved"
    assert order["total_amount"] == "27.50"
    first_line, second_line = order["lines"]

    partial = _receive(
        client,
        headers,
        order["id"],
        "receipt-retry-key-0001",
        _receipt_payload([(first_line["id"], "3.000")]),
    )
    assert partial.status_code == 201, partial.text
    receipt = partial.json()
    assert receipt["receipt_number"] == "GR-000001"
    assert client.get(
        f"/api/v1/purchase-orders/{order['id']}", headers=headers
    ).json()["status"] == "partially_received"
    retry = _receive(
        client,
        headers,
        order["id"],
        "receipt-retry-key-0001",
        _receipt_payload([(first_line["id"], "3.000")]),
    )
    assert retry.status_code == 200
    assert retry.json()["id"] == receipt["id"]
    mismatched_retry = _receive(
        client,
        headers,
        order["id"],
        "receipt-retry-key-0001",
        _receipt_payload([(first_line["id"], "2.000")]),
    )
    assert mismatched_retry.status_code == 409

    complete = _receive(
        client,
        headers,
        order["id"],
        "receipt-retry-key-0002",
        _receipt_payload(
            [(first_line["id"], "2.000"), (second_line["id"], "2.500")],
            reference="DELIVERY-REF-43",
        ),
    )
    assert complete.status_code == 201, complete.text
    current = client.get(f"/api/v1/purchase-orders/{order['id']}", headers=headers).json()
    assert current["status"] == "received"
    assert [line["quantity_received"] for line in current["lines"]] == ["5.000", "2.500"]
    assert client.post(
        f"/api/v1/purchase-orders/{order['id']}/cancel", headers=headers
    ).status_code == 409

    with factory() as session:
        assert session.get(InventoryBalance, purchasing_client["product_ids"][0]).quantity == Decimal("15.000")
        assert session.get(InventoryBalance, purchasing_client["product_ids"][1]).quantity == Decimal("22.500")
        assert session.scalar(select(func.count()).select_from(GoodsReceipt)) == 2
        assert session.scalar(select(func.count()).select_from(GoodsReceiptLine)) == 3
        assert session.scalar(
            select(func.count()).select_from(InventoryTransaction).where(
                InventoryTransaction.transaction_type == "stock_in"
            )
        ) == 3
        for receipt_line in session.scalars(select(GoodsReceiptLine)).all():
            order_line = session.get(PurchaseOrderLine, receipt_line.purchase_order_line_id)
            inventory_transaction = session.get(
                InventoryTransaction, receipt_line.inventory_transaction_id
            )
            assert inventory_transaction.transaction_type == "stock_in"
            assert inventory_transaction.product_id == order_line.product_id
            assert inventory_transaction.quantity == receipt_line.quantity
        purchase_events = session.scalars(
            select(AuditLog).where(
                AuditLog.action.in_(
                    ["purchase_order.created", "purchase_order.status_changed", "goods_receipt.created"]
                )
            )
        ).all()
        metadata = json.dumps([event.event_metadata for event in purchase_events])
        for secret_business_value in (
            "Confidential procurement note",
            "Dock receipt note",
            "DELIVERY-REF-42",
            "4.50",
            "27.50",
            "3.000",
        ):
            assert secret_business_value not in metadata


def test_receiving_rejects_over_receipts_and_cancelled_orders(purchasing_client) -> None:
    client = purchasing_client["client"]
    factory = purchasing_client["factory"]
    headers = _headers(client, purchasing_client["admin_password"])
    order = _create_and_approve(
        client,
        headers,
        purchasing_client["supplier_id"],
        purchasing_client["product_ids"],
        lines=[
            {
                "product_id": str(purchasing_client["product_ids"][0]),
                "quantity_ordered": "5.000",
                "unit_cost": "3.25",
            }
        ],
    )
    line_id = order["lines"][0]["id"]
    assert _receive(client, headers, order["id"], "over-receive-001", _receipt_payload([(line_id, "4.000")])).status_code == 201
    over = _receive(client, headers, order["id"], "over-receive-002", _receipt_payload([(line_id, "2.000")]))
    assert over.status_code == 409

    cancelled = client.post(f"/api/v1/purchase-orders/{order['id']}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    after_cancel = _receive(
        client, headers, order["id"], "over-receive-003", _receipt_payload([(line_id, "1.000")])
    )
    assert after_cancel.status_code == 409
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(GoodsReceipt)) == 1
        assert session.get(PurchaseOrderLine, UUID(line_id)).quantity_received == Decimal("4.000")
        assert session.get(InventoryBalance, purchasing_client["product_ids"][0]).quantity == Decimal("14.000")


def test_purchase_status_transitions_permissions_and_authenticated_reads(purchasing_client) -> None:
    client = purchasing_client["client"]
    headers = _headers(client, purchasing_client["admin_password"])
    user_headers = _headers(
        client, purchasing_client["user_password"], "purchase-user@example.com"
    )
    order_response = client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json=_order_payload(purchasing_client["supplier_id"], purchasing_client["product_ids"]),
    )
    assert order_response.status_code == 201
    order_id = order_response.json()["id"]
    line_id = order_response.json()["lines"][0]["id"]
    assert client.get("/api/v1/purchase-orders", headers=user_headers).status_code == 200
    assert client.get("/api/v1/goods-receipts", headers=user_headers).status_code == 200
    assert client.get("/api/v1/purchase-orders").status_code == 401
    assert client.post(f"/api/v1/purchase-orders/{order_id}/approve", headers=headers).status_code == 409
    assert client.post(f"/api/v1/purchase-orders/{order_id}/submit", headers=user_headers).status_code == 403
    assert _receive(
        client,
        user_headers,
        order_id,
        "permission-check-key",
        _receipt_payload([(line_id, "1")]),
    ).status_code == 403
    assert client.post(f"/api/v1/purchase-orders/{order_id}/submit", headers=headers).status_code == 200
    assert client.put(
        f"/api/v1/purchase-orders/{order_id}",
        headers=headers,
        json=_order_payload(purchasing_client["supplier_id"], purchasing_client["product_ids"]),
    ).status_code == 409
    assert client.post(f"/api/v1/purchase-orders/{order_id}/approve", headers=headers).status_code == 200
    assert client.post(f"/api/v1/purchase-orders/{order_id}/cancel", headers=user_headers).status_code == 403


def test_goods_receipt_openapi_documents_created_and_idempotent_response_codes(
    purchasing_client,
) -> None:
    schema = purchasing_client["client"].get("/openapi.json").json()
    responses = schema["paths"][
        "/api/v1/purchase-orders/{purchase_order_id}/receipts"
    ]["post"]["responses"]
    assert "200" in responses
    assert "201" in responses
    assert "Idempotent replay" in responses["200"]["description"]


def test_only_active_suppliers_and_active_inventory_products_are_allowed(purchasing_client) -> None:
    client = purchasing_client["client"]
    headers = _headers(client, purchasing_client["admin_password"])
    product_ids = purchasing_client["product_ids"]
    inactive_supplier = client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json=_order_payload(purchasing_client["inactive_supplier_id"], product_ids),
    )
    assert inactive_supplier.status_code == 422
    for invalid_product_id in (product_ids[2], product_ids[3]):
        response = client.post(
            "/api/v1/purchase-orders",
            headers=headers,
            json=_order_payload(
                purchasing_client["supplier_id"],
                product_ids,
                lines=[
                    {"product_id": str(invalid_product_id), "quantity_ordered": "1", "unit_cost": "2"}
                ],
            ),
        )
        assert response.status_code == 422
    invalid_dates = client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json=_order_payload(
            purchasing_client["supplier_id"],
            product_ids,
            order_date="2026-12-16",
            expected_date="2026-12-15",
        ),
    )
    assert invalid_dates.status_code == 422


def test_purchase_permissions_are_accepted_by_safe_audit_service(purchasing_client) -> None:
    factory = purchasing_client["factory"]
    codes = [
        "purchase_orders:create",
        "purchase_orders:update",
        "purchase_orders:submit",
        "purchase_orders:approve",
        "purchase_orders:cancel",
        "goods_receipts:create",
    ]
    with factory() as session, session.begin():
        role = session.scalar(select(Role).where(Role.name == "admin"))
        for code in codes:
            event = record_role_permission_change(
                session,
                actor_id=purchasing_client["admin_id"],
                role_id=role.id,
                permission_code=code,
                granted=True,
            )
            assert event.event_metadata == {"permission": code}


def test_receipt_failure_rolls_back_receipt_order_and_inventory(purchasing_client, monkeypatch) -> None:
    client = purchasing_client["client"]
    factory = purchasing_client["factory"]
    headers = _headers(client, purchasing_client["admin_password"])
    order = _create_and_approve(
        client,
        headers,
        purchasing_client["supplier_id"],
        purchasing_client["product_ids"],
        lines=[
            {"product_id": str(purchasing_client["product_ids"][0]), "quantity_ordered": "2", "unit_cost": "1"},
            {"product_id": str(purchasing_client["product_ids"][1]), "quantity_ordered": "2", "unit_cost": "1"},
        ],
    )
    import app.services.purchasing as purchasing_service

    original = purchasing_service.post_stock_movement
    calls = 0

    def fail_on_second_movement(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise HTTPException(status_code=503, detail="Simulated inventory service failure.")
        return original(*args, **kwargs)

    monkeypatch.setattr(purchasing_service, "post_stock_movement", fail_on_second_movement)
    response = _receive(
        client,
        headers,
        order["id"],
        "rollback-key-0001",
        _receipt_payload([(line["id"], "1") for line in order["lines"]]),
    )
    assert response.status_code == 503
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(GoodsReceipt)) == 0
        assert session.scalar(select(func.count()).select_from(InventoryTransaction)) == 0
        assert session.get(InventoryBalance, purchasing_client["product_ids"][0]).quantity == Decimal("10.000")
        assert session.get(InventoryBalance, purchasing_client["product_ids"][1]).quantity == Decimal("20.000")
        db_order = session.get(PurchaseOrder, UUID(order["id"]))
        assert db_order.status == "approved"
        assert all(line.quantity_received == Decimal("0.000") for line in db_order.lines)
        assert session.scalar(
            select(func.count()).where(AuditLog.action == "goods_receipt.created")
        ) == 0
        assert session.scalar(
            select(func.count()).where(AuditLog.action == "inventory.stock_in")
        ) == 0


def test_catalog_cannot_disable_tracking_with_outstanding_purchase_quantity(purchasing_client) -> None:
    client = purchasing_client["client"]
    headers = _headers(client, purchasing_client["admin_password"])
    order = _create_and_approve(
        client,
        headers,
        purchasing_client["supplier_id"],
        purchasing_client["product_ids"],
        lines=[
            {"product_id": str(purchasing_client["product_ids"][0]), "quantity_ordered": "2", "unit_cost": "1"}
        ],
    )
    product = client.get(
        f"/api/v1/products/{purchasing_client['product_ids'][0]}", headers=headers
    ).json()
    product_payload = {
        key: product[key]
        for key in (
            "sku",
            "name",
            "description",
            "category_id",
            "unit_id",
            "product_type",
            "is_active",
            "tracks_inventory",
        )
    }
    product_payload["tracks_inventory"] = False
    response = client.put(
        f"/api/v1/products/{purchasing_client['product_ids'][0]}",
        headers=headers,
        json=product_payload,
    )
    assert response.status_code == 409
    assert order["status"] == "approved"


def _run_concurrent_receipt(
    factory,
    admin_id: UUID,
    order_id: UUID,
    key: str,
    payload: GoodsReceiptCreate,
    barrier: threading.Barrier,
):
    from app.services.purchasing import create_goods_receipt

    barrier.wait(timeout=10)
    with factory() as session:
        try:
            with session.begin():
                receipt, replay = create_goods_receipt(
                    session,
                    actor=User(id=admin_id),
                    purchase_order_id=order_id,
                    idempotency_key=key,
                    payload=payload,
                )
                receipt_id = receipt.id
            return ("ok", receipt_id, replay)
        except HTTPException as exc:
            return ("error", exc.status_code, False)


def test_concurrent_receipts_cannot_over_receive(purchasing_client) -> None:
    client = purchasing_client["client"]
    factory = purchasing_client["factory"]
    headers = _headers(client, purchasing_client["admin_password"])
    order = _create_and_approve(
        client,
        headers,
        purchasing_client["supplier_id"],
        purchasing_client["product_ids"],
        lines=[
            {"product_id": str(purchasing_client["product_ids"][0]), "quantity_ordered": "5", "unit_cost": "1"}
        ],
    )
    order_id = UUID(order["id"])
    line_id = order["lines"][0]["id"]
    payload = GoodsReceiptCreate(
        lines=[GoodsReceiptLineCreate(purchase_order_line_id=UUID(line_id), quantity=Decimal("4"))]
    )
    barrier = threading.Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                lambda args: _run_concurrent_receipt(factory, *args),
                [
                    (purchasing_client["admin_id"], order_id, "concurrent-key-a", payload, barrier),
                    (purchasing_client["admin_id"], order_id, "concurrent-key-b", payload, barrier),
                ],
            )
        )
    assert sorted(result[0] for result in results) == ["error", "ok"]
    assert next(result for result in results if result[0] == "error")[1] == 409
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(GoodsReceipt)) == 1
        assert session.get(InventoryBalance, purchasing_client["product_ids"][0]).quantity == Decimal("14.000")
        line = session.get(PurchaseOrderLine, UUID(line_id))
        assert line.quantity_received == Decimal("4.000")


def test_concurrent_idempotency_key_returns_one_original_receipt(purchasing_client) -> None:
    client = purchasing_client["client"]
    factory = purchasing_client["factory"]
    headers = _headers(client, purchasing_client["admin_password"])
    order = _create_and_approve(
        client,
        headers,
        purchasing_client["supplier_id"],
        purchasing_client["product_ids"],
        lines=[
            {"product_id": str(purchasing_client["product_ids"][0]), "quantity_ordered": "5", "unit_cost": "1"}
        ],
    )
    payload = GoodsReceiptCreate(
        lines=[
            GoodsReceiptLineCreate(
                purchase_order_line_id=UUID(order["lines"][0]["id"]), quantity=Decimal("4")
            )
        ]
    )
    barrier = threading.Barrier(2)
    args = (purchasing_client["admin_id"], UUID(order["id"]), "same-concurrent-key", payload, barrier)
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: _run_concurrent_receipt(factory, *args), range(2)))
    assert all(result[0] == "ok" for result in results)
    assert len({result[1] for result in results}) == 1
    assert sorted(result[2] for result in results) == [False, True]
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(GoodsReceipt)) == 1
        assert session.scalar(select(func.count()).select_from(InventoryTransaction)) == 1
        assert session.get(InventoryBalance, purchasing_client["product_ids"][0]).quantity == Decimal("14.000")
