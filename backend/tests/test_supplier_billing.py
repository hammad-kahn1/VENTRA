"""Supplier bill generation, payment accounting, permissions, and audit safety."""

from datetime import date, datetime, timezone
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
from app.models.identity import Permission, Role, RolePermission, User, UserRole
from app.models.inventory import InventoryTransaction
from app.models.purchasing import (
    GoodsReceipt,
    GoodsReceiptLine,
    PurchaseOrder,
    PurchaseOrderLine,
)
from app.models.supplier import Supplier
from app.models.supplier_billing import SupplierBillCounter, SupplierPayment


@pytest.fixture
def supplier_billing_client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_urlsafe(48))
    get_settings.cache_clear()
    admin_password = secrets.token_urlsafe(24)
    member_password = secrets.token_urlsafe(24)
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
        admin_role = Role(name="admin")
        member_role = Role(name="user")
        permission_codes = [
            "supplier_bills:read", "supplier_bills:create", "supplier_bills:issue",
            "supplier_bills:cancel", "supplier_payments:read", "supplier_payments:create",
        ]
        permissions = [Permission(code=code) for code in permission_codes]
        admin = User(email="supplier-bill-admin@example.com", hashed_password=hash_password(admin_password))
        member = User(email="supplier-bill-member@example.com", hashed_password=hash_password(member_password))
        supplier = Supplier(name="Bill Supplier")
        other_supplier = Supplier(name="Other Bill Supplier")
        unit = UnitOfMeasure(code="EA", name="Each")
        session.add_all([admin_role, member_role, *permissions, admin, member, supplier, other_supplier, unit])
        session.flush()
        session.add_all(
            [RolePermission(role_id=admin_role.id, permission_id=permission.id) for permission in permissions]
            + [
                UserRole(user_id=admin.id, role_id=admin_role.id),
                UserRole(user_id=member.id, role_id=member_role.id),
            ]
        )
        product = Product(
            sku="SUP-BILL-001", name="Received stock", unit_id=unit.id,
            product_type="inventory", tracks_inventory=True,
        )
        session.add(product)
        session.flush()
        order = PurchaseOrder(
            order_number="PO-SUP-BILL-001",
            supplier_id=supplier.id,
            status="received",
            order_date=date(2026, 12, 1),
            total_amount=Decimal("12.00"),
        )
        alternate_order = PurchaseOrder(
            order_number="PO-SUP-BILL-002",
            supplier_id=supplier.id,
            status="received",
            order_date=date(2026, 12, 1),
            total_amount=Decimal("0.00"),
        )
        session.add_all([order, alternate_order])
        session.flush()
        order_line = PurchaseOrderLine(
            purchase_order_id=order.id,
            line_number=1,
            product_id=product.id,
            quantity_ordered=Decimal("3.000"),
            quantity_received=Decimal("3.000"),
            unit_cost=Decimal("4.00"),
            line_total=Decimal("12.00"),
        )
        session.add(order_line)
        session.flush()
        inventory_transaction = InventoryTransaction(
            product_id=product.id,
            actor_id=admin.id,
            transaction_type="stock_in",
            quantity=Decimal("3.000"),
            transaction_date=datetime(2026, 12, 2, tzinfo=timezone.utc),
            reference="GR-SUP-BILL-001",
        )
        session.add(inventory_transaction)
        session.flush()
        receipt = GoodsReceipt(
            receipt_number="GR-SUP-BILL-001",
            purchase_order_id=order.id,
            idempotency_key="fixture-goods-receipt-001",
            request_fingerprint="a" * 64,
            actor_id=admin.id,
            received_at=datetime(2026, 12, 2, tzinfo=timezone.utc),
            reference="DELIVERY-001",
        )
        session.add(receipt)
        session.flush()
        session.add(
            GoodsReceiptLine(
                receipt_id=receipt.id,
                purchase_order_id=order.id,
                purchase_order_line_id=order_line.id,
                inventory_transaction_id=inventory_transaction.id,
                quantity=Decimal("3.000"),
            )
        )
        session.add(SupplierBillCounter(document_type="supplier_bill", next_value=1))
        admin_id, member_id, supplier_id, other_supplier_id = (
            admin.id, member.id, supplier.id, other_supplier.id
        )
        purchase_order_id, alternate_purchase_order_id, receipt_id = (
            order.id, alternate_order.id, receipt.id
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
            "admin_password": admin_password,
            "member_password": member_password,
            "admin_id": admin_id,
            "member_id": member_id,
            "supplier_id": supplier_id,
            "other_supplier_id": other_supplier_id,
            "purchase_order_id": purchase_order_id,
            "alternate_purchase_order_id": alternate_purchase_order_id,
            "receipt_id": receipt_id,
        }
    app.dependency_overrides.clear()
    app.dependency_overrides.update(prior_overrides)
    engine.dispose()
    get_settings.cache_clear()


def _token(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def _headers(client: TestClient, password: str, email: str = "supplier-bill-admin@example.com") -> dict:
    return {"Authorization": f"Bearer {_token(client, email, password)}"}


def _bill_payload(supplier_id, **overrides) -> dict:
    payload = {
        "supplier_id": str(supplier_id),
        "bill_date": "2026-12-19",
        "due_date": "2027-01-18",
        "supplier_invoice_reference": "Vendor-2026-001",
        "lines": [
            {"description": "Replacement part", "quantity": "2", "unit_price": "15.25"},
            {"description": "Delivery service", "quantity": "1", "unit_price": "10.00"},
        ],
    }
    payload.update(overrides)
    return payload


def test_bill_creation_links_supplier_order_and_receipt_and_rejects_duplicate_references(
    supplier_billing_client,
) -> None:
    client = supplier_billing_client["client"]
    headers = _headers(client, supplier_billing_client["admin_password"])
    mismatch = client.post(
        "/api/v1/supplier-bills",
        headers=headers,
        json=_bill_payload(
            supplier_billing_client["other_supplier_id"],
            purchase_order_id=str(supplier_billing_client["purchase_order_id"]),
        ),
    )
    assert mismatch.status_code == 422
    bad_dates = client.post(
        "/api/v1/supplier-bills",
        headers=headers,
        json=_bill_payload(
            supplier_billing_client["supplier_id"],
            bill_date="2027-02-01",
            due_date="2027-01-01",
        ),
    )
    assert bad_dates.status_code == 422
    mismatch_receipt = client.post(
        "/api/v1/supplier-bills",
        headers=headers,
        json=_bill_payload(
            supplier_billing_client["supplier_id"],
            purchase_order_id=str(supplier_billing_client["alternate_purchase_order_id"]),
            goods_receipt_id=str(supplier_billing_client["receipt_id"]),
        ),
    )
    assert mismatch_receipt.status_code == 422
    bad_line = client.post(
        "/api/v1/supplier-bills",
        headers=headers,
        json=_bill_payload(
            supplier_billing_client["supplier_id"],
            lines=[{"description": "   ", "quantity": "1", "unit_price": "1.00"}],
        ),
    )
    assert bad_line.status_code == 422

    payload = _bill_payload(
        supplier_billing_client["supplier_id"],
        purchase_order_id=str(supplier_billing_client["purchase_order_id"]),
        goods_receipt_id=str(supplier_billing_client["receipt_id"]),
    )
    created = client.post("/api/v1/supplier-bills", headers=headers, json=payload)
    assert created.status_code == 201, created.text
    bill = created.json()
    assert bill["bill_number"] == "SB-000001"
    assert bill["status"] == "draft"
    assert bill["total_amount"] == "40.50"
    assert bill["amount_paid"] == "0.00"
    assert bill["outstanding_amount"] == "40.50"
    assert bill["purchase_order_id"] == str(supplier_billing_client["purchase_order_id"])
    assert bill["goods_receipt_id"] == str(supplier_billing_client["receipt_id"])
    assert [line["line_total"] for line in bill["lines"]] == ["30.50", "10.00"]

    duplicate_reference = client.post(
        "/api/v1/supplier-bills",
        headers=headers,
        json=_bill_payload(
            supplier_billing_client["supplier_id"],
            supplier_invoice_reference="vendor-2026-001",
        ),
    )
    assert duplicate_reference.status_code == 409
    same_reference_other_supplier = client.post(
        "/api/v1/supplier-bills",
        headers=headers,
        json=_bill_payload(
            supplier_billing_client["other_supplier_id"],
            supplier_invoice_reference="vendor-2026-001",
        ),
    )
    assert same_reference_other_supplier.status_code == 201

    receipt_only = client.post(
        "/api/v1/supplier-bills",
        headers=headers,
        json=_bill_payload(
            supplier_billing_client["supplier_id"],
            supplier_invoice_reference="Vendor-Receipt-Only",
            goods_receipt_id=str(supplier_billing_client["receipt_id"]),
        ),
    )
    assert receipt_only.status_code == 201
    assert receipt_only.json()["purchase_order_id"] == str(supplier_billing_client["purchase_order_id"])
    assert client.get("/api/v1/supplier-bills", headers=headers).status_code == 200
    assert client.get(f"/api/v1/supplier-bills/{bill['id']}", headers=headers).status_code == 200


def test_supplier_partial_full_payments_idempotency_and_audit_safety(supplier_billing_client) -> None:
    client = supplier_billing_client["client"]
    factory = supplier_billing_client["factory"]
    headers = _headers(client, supplier_billing_client["admin_password"])
    bill = client.post(
        "/api/v1/supplier-bills",
        headers=headers,
        json=_bill_payload(supplier_billing_client["supplier_id"]),
    ).json()
    bill_id = bill["id"]
    payment_body = {
        "amount": "15.00",
        "payment_date": "2026-12-19",
        "reference": "BANK-OUT-PRIVATE-001",
    }
    assert client.post(
        f"/api/v1/supplier-bills/{bill_id}/payments",
        headers={**headers, "Idempotency-Key": "draft-supplier-pay-01"},
        json=payment_body,
    ).status_code == 409
    assert client.post(f"/api/v1/supplier-bills/{bill_id}/issue", headers=headers).json()["status"] == "issued"
    assert client.post(f"/api/v1/supplier-bills/{bill_id}/issue", headers=headers).status_code == 409

    payment_headers = {**headers, "Idempotency-Key": "supplier-payment-retry-001"}
    first = client.post(
        f"/api/v1/supplier-bills/{bill_id}/payments", headers=payment_headers, json=payment_body
    )
    assert first.status_code == 201, first.text
    assert "idempotency_key" not in first.json()
    replay = client.post(
        f"/api/v1/supplier-bills/{bill_id}/payments", headers=payment_headers, json=payment_body
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == first.json()["id"]
    assert client.post(
        f"/api/v1/supplier-bills/{bill_id}/payments",
        headers={**headers, "Idempotency-Key": "supplier-reference-duplicate"},
        json=payment_body,
    ).status_code == 409
    assert client.post(
        f"/api/v1/supplier-bills/{bill_id}/payments",
        headers={**headers, "Idempotency-Key": "supplier-overpay-001"},
        json={"amount": "25.51", "payment_date": "2026-12-20"},
    ).status_code == 409

    partial = client.get(f"/api/v1/supplier-bills/{bill_id}", headers=headers).json()
    assert partial["status"] == "partially_paid"
    assert partial["amount_paid"] == "15.00"
    assert partial["outstanding_amount"] == "25.50"
    second = client.post(
        f"/api/v1/supplier-bills/{bill_id}/payments",
        headers={**headers, "Idempotency-Key": "supplier-payment-final-001"},
        json={"amount": "25.50", "payment_date": "2026-12-20", "reference": "BANK-OUT-PRIVATE-002"},
    )
    assert second.status_code == 201
    paid = client.get(f"/api/v1/supplier-bills/{bill_id}", headers=headers).json()
    assert paid["status"] == "paid"
    assert paid["outstanding_amount"] == "0.00"
    assert client.post(f"/api/v1/supplier-bills/{bill_id}/cancel", headers=headers).status_code == 409
    assert client.get(f"/api/v1/supplier-bills/{bill_id}/payments", headers=headers).status_code == 200
    assert client.get("/api/v1/supplier-payments", headers=headers).status_code == 200
    assert client.put(f"/api/v1/supplier-payments/{first.json()['id']}", headers=headers, json={}).status_code == 405
    assert client.delete(f"/api/v1/supplier-payments/{first.json()['id']}", headers=headers).status_code == 405

    with factory() as session:
        assert session.scalar(
            select(func.count()).select_from(SupplierPayment).where(SupplierPayment.bill_id == UUID(bill_id))
        ) == 2
        events = session.scalars(
            select(AuditLog).where(
                AuditLog.action.in_(
                    ["supplier_bill.created", "supplier_bill.issued", "supplier_payment.recorded"]
                )
            )
        ).all()
        metadata = json.dumps([event.event_metadata for event in events])
        for sensitive_value in (
            "15.00", "25.50", "BANK-OUT-PRIVATE-001", "BANK-OUT-PRIVATE-002",
            "supplier-payment-retry-001", "supplier-payment-final-001",
        ):
            assert sensitive_value not in metadata
        payment_events = [event for event in events if event.action == "supplier_payment.recorded"]
        assert len(payment_events) == 2
        assert all(event.event_metadata == {} for event in payment_events)


def test_supplier_bill_cancel_and_all_endpoints_require_permissions(supplier_billing_client) -> None:
    client = supplier_billing_client["client"]
    admin_headers = _headers(client, supplier_billing_client["admin_password"])
    member_headers = _headers(
        client, supplier_billing_client["member_password"], "supplier-bill-member@example.com"
    )
    bill = client.post(
        "/api/v1/supplier-bills",
        headers=admin_headers,
        json=_bill_payload(supplier_billing_client["supplier_id"], supplier_invoice_reference="CANCEL-ME"),
    ).json()
    bill_id = bill["id"]
    assert client.post(f"/api/v1/supplier-bills/{bill_id}/cancel", headers=admin_headers).json()["status"] == "cancelled"
    assert client.post(
        f"/api/v1/supplier-bills/{bill_id}/payments",
        headers={**admin_headers, "Idempotency-Key": "cancelled-supplier-bill"},
        json={"amount": "1.00", "payment_date": "2026-12-19"},
    ).status_code == 409
    assert client.post(f"/api/v1/supplier-bills/{bill_id}/issue", headers=admin_headers).status_code == 409
    with supplier_billing_client["factory"]() as session:
        cancelled_event = session.scalar(
            select(AuditLog).where(
                AuditLog.action == "supplier_bill.cancelled",
                AuditLog.entity_id == bill_id,
            )
        )
        assert cancelled_event is not None
        assert cancelled_event.event_metadata == {"changed_fields": ["status"]}

    assert client.get("/api/v1/supplier-bills", headers=member_headers).status_code == 403
    assert client.get(f"/api/v1/supplier-bills/{bill_id}", headers=member_headers).status_code == 403
    assert client.post(
        "/api/v1/supplier-bills",
        headers=member_headers,
        json=_bill_payload(supplier_billing_client["supplier_id"], supplier_invoice_reference="DENIED"),
    ).status_code == 403
    assert client.post(f"/api/v1/supplier-bills/{bill_id}/issue", headers=member_headers).status_code == 403
    assert client.post(f"/api/v1/supplier-bills/{bill_id}/cancel", headers=member_headers).status_code == 403
    assert client.post(
        f"/api/v1/supplier-bills/{bill_id}/payments",
        headers={**member_headers, "Idempotency-Key": "member-supplier-pay"},
        json={"amount": "1.00", "payment_date": "2026-12-19"},
    ).status_code == 403
    assert client.get("/api/v1/supplier-payments", headers=member_headers).status_code == 403
    assert client.get(f"/api/v1/supplier-bills/{bill_id}/payments", headers=member_headers).status_code == 403
