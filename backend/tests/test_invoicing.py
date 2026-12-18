"""Invoice generation, payment accounting, permissions, and audit safety."""

from datetime import date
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
from app.models.invoicing import (
    CustomerInvoice,
    CustomerInvoiceLine,
    CustomerPayment,
    InvoiceDocumentCounter,
)
from app.models.sales import SalesOrder, SalesOrderLine, Quotation


@pytest.fixture
def invoicing_client(monkeypatch: pytest.MonkeyPatch):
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
            "invoices:read", "invoices:create", "invoices:issue", "invoices:cancel",
            "payments:read", "payments:create",
        ]
        permissions = [Permission(code=code) for code in permission_codes]
        admin = User(email="invoice-admin@example.com", hashed_password=hash_password(admin_password))
        member = User(email="invoice-member@example.com", hashed_password=hash_password(member_password))
        customer = Customer(name="Invoice Customer", email="customer@example.com")
        unit = UnitOfMeasure(code="EA", name="Each")
        session.add_all([admin_role, member_role, *permissions, admin, member, customer, unit])
        session.flush()
        session.add_all(
            [RolePermission(role_id=admin_role.id, permission_id=permission.id) for permission in permissions]
            + [
                UserRole(user_id=admin.id, role_id=admin_role.id),
                UserRole(user_id=member.id, role_id=member_role.id),
            ]
        )
        product = Product(
            sku="INV-100",
            name="Catalog Name",
            description="Snapshot product description",
            unit_id=unit.id,
            product_type="inventory",
            tracks_inventory=True,
        )
        session.add(product)
        session.flush()
        quotation = Quotation(
            quote_number="QUO-INVOICE-001",
            customer_id=customer.id,
            status="accepted",
            total_amount=Decimal("40.50"),
        )
        pending_quote = Quotation(
            quote_number="QUO-INVOICE-002",
            customer_id=customer.id,
            status="accepted",
            total_amount=Decimal("0.00"),
        )
        session.add_all([quotation, pending_quote])
        session.flush()
        fulfilled_order = SalesOrder(
            order_number="SO-INVOICE-001",
            quotation_id=quotation.id,
            customer_id=customer.id,
            status="completed",
            total_amount=Decimal("40.50"),
        )
        unfulfilled_order = SalesOrder(
            order_number="SO-INVOICE-002",
            quotation_id=pending_quote.id,
            customer_id=customer.id,
            status="confirmed",
            total_amount=Decimal("0.00"),
        )
        session.add_all([fulfilled_order, unfulfilled_order])
        session.flush()
        session.add_all(
            [
                SalesOrderLine(
                    sales_order_id=fulfilled_order.id,
                    line_number=1,
                    product_id=product.id,
                    quantity=Decimal("2.000"),
                    unit_price=Decimal("15.25"),
                    line_total=Decimal("30.50"),
                ),
                SalesOrderLine(
                    sales_order_id=fulfilled_order.id,
                    line_number=2,
                    product_id=product.id,
                    quantity=Decimal("1.000"),
                    unit_price=Decimal("10.00"),
                    line_total=Decimal("10.00"),
                ),
                InvoiceDocumentCounter(document_type="invoice", next_value=1),
            ]
        )
        admin_id, member_id, customer_id, product_id = admin.id, member.id, customer.id, product.id
        fulfilled_order_id, unfulfilled_order_id = fulfilled_order.id, unfulfilled_order.id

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
            "customer_id": customer_id,
            "product_id": product_id,
            "fulfilled_order_id": fulfilled_order_id,
            "unfulfilled_order_id": unfulfilled_order_id,
        }
    app.dependency_overrides.clear()
    app.dependency_overrides.update(prior_overrides)
    engine.dispose()
    get_settings.cache_clear()


def _token(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def _invoice_payload(**overrides) -> dict:
    return {"invoice_date": "2026-12-19", "due_date": "2027-01-18", **overrides}


def _generate(client, headers, order_id, **overrides):
    return client.post(
        f"/api/v1/invoices/from-sales-order/{order_id}",
        headers=headers,
        json=_invoice_payload(**overrides),
    )


def test_invoice_generation_snapshots_lines_and_prevents_duplicate_order_invoice(invoicing_client) -> None:
    client = invoicing_client["client"]
    headers = {
        "Authorization": f"Bearer {_token(client, 'invoice-admin@example.com', invoicing_client['admin_password'])}"
    }
    not_fulfilled = _generate(client, headers, invoicing_client["unfulfilled_order_id"])
    assert not_fulfilled.status_code == 409
    generated = _generate(client, headers, invoicing_client["fulfilled_order_id"])
    assert generated.status_code == 201, generated.text
    invoice = generated.json()
    assert invoice["invoice_number"] == "INV-000001"
    assert invoice["status"] == "draft"
    assert invoice["total_amount"] == "40.50"
    assert invoice["amount_paid"] == "0.00"
    assert invoice["outstanding_amount"] == "40.50"
    assert [line["line_total"] for line in invoice["lines"]] == ["30.50", "10.00"]
    assert invoice["lines"][0]["product_name"] == "Catalog Name"
    assert invoice["lines"][0]["description"] == "Snapshot product description"
    assert _generate(client, headers, invoicing_client["fulfilled_order_id"]).status_code == 409

    with invoicing_client["factory"]() as session, session.begin():
        product = session.get(Product, invoicing_client["product_id"])
        product.name = "Renamed catalog product"
        product.description = "Changed catalog description"
    fetched = client.get(f"/api/v1/invoices/{invoice['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["lines"][0]["product_name"] == "Catalog Name"
    assert fetched.json()["lines"][0]["description"] == "Snapshot product description"
    assert client.get("/api/v1/invoices", headers=headers).status_code == 200


def test_partial_full_payment_replay_and_audit_exclude_payment_details(invoicing_client) -> None:
    client = invoicing_client["client"]
    headers = {
        "Authorization": f"Bearer {_token(client, 'invoice-admin@example.com', invoicing_client['admin_password'])}"
    }
    invoice = _generate(client, headers, invoicing_client["fulfilled_order_id"]).json()
    invoice_id = invoice["id"]
    payment_payload = {"amount": "15.00", "payment_date": "2026-12-19", "reference": "BANK-PRIVATE-001"}
    assert client.post(
        f"/api/v1/invoices/{invoice_id}/payments",
        headers={**headers, "Idempotency-Key": "draft-payment-001"},
        json=payment_payload,
    ).status_code == 409  # Draft invoices cannot accept payment.
    assert client.post(f"/api/v1/invoices/{invoice_id}/issue", headers=headers).json()["status"] == "issued"
    assert client.post(f"/api/v1/invoices/{invoice_id}/issue", headers=headers).status_code == 409

    payment_headers = {**headers, "Idempotency-Key": "payment-retry-0001"}
    first = client.post(
        f"/api/v1/invoices/{invoice_id}/payments", headers=payment_headers, json=payment_payload
    )
    assert first.status_code == 201, first.text
    assert "idempotency_key" not in first.json()
    replay = client.post(
        f"/api/v1/invoices/{invoice_id}/payments", headers=payment_headers, json=payment_payload
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == first.json()["id"]
    duplicate_reference = client.post(
        f"/api/v1/invoices/{invoice_id}/payments",
        headers={**headers, "Idempotency-Key": "payment-ref-duplicate"},
        json=payment_payload,
    )
    assert duplicate_reference.status_code == 409
    changed_retry = client.post(
        f"/api/v1/invoices/{invoice_id}/payments", headers=payment_headers,
        json={**payment_payload, "amount": "16.00"},
    )
    assert changed_retry.status_code == 409
    too_much = client.post(
        f"/api/v1/invoices/{invoice_id}/payments",
        headers={**headers, "Idempotency-Key": "payment-over-0001"},
        json={"amount": "25.51", "payment_date": "2026-12-19"},
    )
    assert too_much.status_code == 409

    invoice_after_partial = client.get(f"/api/v1/invoices/{invoice_id}", headers=headers).json()
    assert invoice_after_partial["status"] == "partially_paid"
    assert invoice_after_partial["amount_paid"] == "15.00"
    assert invoice_after_partial["outstanding_amount"] == "25.50"
    second = client.post(
        f"/api/v1/invoices/{invoice_id}/payments",
        headers={**headers, "Idempotency-Key": "payment-final-0001"},
        json={"amount": "25.50", "payment_date": "2026-12-20", "reference": "BANK-PRIVATE-002"},
    )
    assert second.status_code == 201
    paid = client.get(f"/api/v1/invoices/{invoice_id}", headers=headers).json()
    assert paid["status"] == "paid"
    assert paid["outstanding_amount"] == "0.00"
    assert client.post(f"/api/v1/invoices/{invoice_id}/cancel", headers=headers).status_code == 409
    assert client.get(f"/api/v1/invoices/{invoice_id}/payments", headers=headers).status_code == 200
    assert client.get("/api/v1/payments", headers=headers).status_code == 200
    assert client.put(f"/api/v1/payments/{first.json()['id']}", headers=headers, json={}).status_code == 405
    assert client.delete(f"/api/v1/payments/{first.json()['id']}", headers=headers).status_code == 405

    with invoicing_client["factory"]() as session:
        assert session.scalar(
            select(func.count()).select_from(CustomerPayment).where(CustomerPayment.invoice_id == UUID(invoice_id))
        ) == 2
        events = session.scalars(
            select(AuditLog).where(
                AuditLog.action.in_(
                    ["invoice.created", "invoice.issued", "payment.recorded"]
                )
            )
        ).all()
        metadata = json.dumps([event.event_metadata for event in events])
        for sensitive_value in (
            "15.00", "25.50", "BANK-PRIVATE-001", "BANK-PRIVATE-002",
            "payment-retry-0001", "payment-final-0001",
        ):
            assert sensitive_value not in metadata
        assert sum(event.action == "payment.recorded" for event in events) == 2
        assert all(event.event_metadata == {} for event in events if event.action == "payment.recorded")


def test_cancelled_invoice_cannot_be_paid_and_input_dates_and_amounts_are_validated(invoicing_client) -> None:
    client = invoicing_client["client"]
    headers = {
        "Authorization": f"Bearer {_token(client, 'invoice-admin@example.com', invoicing_client['admin_password'])}"
    }
    assert _generate(
        client, headers, invoicing_client["fulfilled_order_id"],
        invoice_date="2027-02-01", due_date="2027-01-01",
    ).status_code == 422
    invoice = _generate(client, headers, invoicing_client["fulfilled_order_id"]).json()
    assert client.post(f"/api/v1/invoices/{invoice['id']}/cancel", headers=headers).json()["status"] == "cancelled"
    assert client.post(
        f"/api/v1/invoices/{invoice['id']}/payments",
        headers={**headers, "Idempotency-Key": "payment-cancel-01"},
        json={"amount": "1.00", "payment_date": "2026-12-19"},
    ).status_code == 409
    assert client.post(f"/api/v1/invoices/{invoice['id']}/issue", headers=headers).status_code == 409
    assert client.post(
        f"/api/v1/invoices/{invoice['id']}/payments",
        headers={**headers, "Idempotency-Key": "payment-invalid-01"},
        json={"amount": "0", "payment_date": "2026-12-19"},
    ).status_code == 422
    with invoicing_client["factory"]() as session:
        cancellation_event = session.scalar(
            select(AuditLog).where(
                AuditLog.action == "invoice.cancelled",
                AuditLog.entity_id == invoice["id"],
            )
        )
        assert cancellation_event is not None
        assert cancellation_event.event_metadata == {"changed_fields": ["status"]}


def test_invoice_and_payment_permissions_are_required(invoicing_client) -> None:
    client = invoicing_client["client"]
    admin_headers = {
        "Authorization": f"Bearer {_token(client, 'invoice-admin@example.com', invoicing_client['admin_password'])}"
    }
    member_headers = {
        "Authorization": f"Bearer {_token(client, 'invoice-member@example.com', invoicing_client['member_password'])}"
    }
    invoice = _generate(client, admin_headers, invoicing_client["fulfilled_order_id"]).json()
    invoice_id = invoice["id"]
    assert client.get("/api/v1/invoices", headers=member_headers).status_code == 403
    assert client.get(f"/api/v1/invoices/{invoice_id}", headers=member_headers).status_code == 403
    assert client.post(
        f"/api/v1/invoices/{invoicing_client['fulfilled_order_id']}/issue", headers=member_headers
    ).status_code == 403
    assert client.post(f"/api/v1/invoices/{invoice_id}/cancel", headers=member_headers).status_code == 403
    assert client.post(
        f"/api/v1/invoices/{invoice_id}/payments",
        headers={**member_headers, "Idempotency-Key": "payment-member-01"},
        json={"amount": "1.00", "payment_date": "2026-12-19"},
    ).status_code == 403
    assert client.get("/api/v1/payments", headers=member_headers).status_code == 403
    assert client.get(f"/api/v1/invoices/{invoice_id}/payments", headers=member_headers).status_code == 403
