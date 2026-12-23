"""End-to-end business workflows through the public API on isolated SQLite data.

These tests drive complete order-to-cash, procure-to-pay, and inventory flows
with an administrator and an ordinary user, then reconcile reports, ledgers,
and audit history against the underlying records.
"""

import json
import re
import secrets
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.main import app
from app.models.audit_log import AuditLog
from app.models.identity import Permission, RolePermission
from app.models.inventory import InventoryBalance, InventoryTransaction
from app.models.invoicing import CustomerInvoice, CustomerPayment
from app.models.sales import SalesOrder
from app.models.supplier_billing import SupplierBill, SupplierPayment
from support import (
    ApiHarness,
    build_harness,
    iter_api_routes_with_paths,
    route_permissions,
    route_requires_authentication,
)

TODAY = date.today()


@pytest.fixture
def harness(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_urlsafe(48))
    get_settings.cache_clear()
    built, engine = build_harness(app)
    yield built
    app.dependency_overrides.clear()
    engine.dispose()
    get_settings.cache_clear()


def _ok(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    return response.json()


def _setup_catalog(h: ApiHarness, headers: dict, *, sku: str = "WF-001") -> dict:
    unit = _ok(h.client.post("/api/v1/units", json={"code": f"U{sku[-3:]}", "name": "Each"}, headers=headers), 201)
    product = _ok(
        h.client.post(
            "/api/v1/products",
            json={
                "sku": sku, "name": f"Workflow product {sku}", "unit_id": unit["id"],
                "product_type": "inventory", "tracks_inventory": True, "reorder_level": "5.000",
            },
            headers=headers,
        ),
        201,
    )
    return product


def _balance(h: ApiHarness, headers: dict, product_id: str) -> Decimal:
    return Decimal(_ok(h.client.get(f"/api/v1/inventory/balances/{product_id}", headers=headers))["quantity"])


def _ledger_balance(h: ApiHarness, product_id: str) -> Decimal:
    with h.factory() as session:
        rows = session.execute(
            select(InventoryTransaction.transaction_type, func.sum(InventoryTransaction.quantity))
            .where(InventoryTransaction.product_id == uuid.UUID(product_id))
            .group_by(InventoryTransaction.transaction_type)
        ).all()
    totals = {kind: Decimal(total) for kind, total in rows}
    return totals.get("stock_in", Decimal("0")) - totals.get("stock_out", Decimal("0"))


def _confirmed_sales_order(h: ApiHarness, headers: dict, customer_id: str, product_id: str,
                           quantity: str, unit_price: str) -> dict:
    quotation = _ok(
        h.client.post(
            "/api/v1/quotations",
            json={
                "customer_id": customer_id,
                "lines": [{"product_id": product_id, "quantity": quantity, "unit_price": unit_price}],
            },
            headers=headers,
        ),
        201,
    )
    for next_status in ("sent", "accepted"):
        _ok(h.client.patch(f"/api/v1/quotations/{quotation['id']}/status", json={"status": next_status}, headers=headers))
    order = _ok(h.client.post(f"/api/v1/quotations/{quotation['id']}/convert", headers=headers), 201)
    duplicate = h.client.post(f"/api/v1/quotations/{quotation['id']}/convert", headers=headers)
    assert duplicate.status_code == 409
    assert order["status"] == "pending"
    return _ok(h.client.patch(f"/api/v1/sales-orders/{order['id']}/status", json={"status": "confirmed"}, headers=headers))


# --- 1. Order to cash -------------------------------------------------------


def test_customer_quotation_order_fulfilment_invoice_and_payments(harness) -> None:
    h = harness
    admin = h.admin_headers()
    product = _setup_catalog(h, admin)
    _ok(h.client.post("/api/v1/inventory/stock-in", json={"product_id": product["id"], "quantity": "10.000"}, headers=admin), 201)
    customer = _ok(h.client.post("/api/v1/customers", json={"name": "Workflow Customer Ltd"}, headers=admin), 201)

    order = _confirmed_sales_order(h, admin, customer["id"], product["id"], "4.000", "25.50")
    assert Decimal(order["total_amount"]) == Decimal("102.00")

    # Invoicing before fulfilment is an invalid state transition.
    early = h.client.post(f"/api/v1/invoices/from-sales-order/{order['id']}", json={"due_date": str(TODAY + timedelta(days=30))}, headers=admin)
    assert early.status_code == 409

    fulfilled = _ok(h.client.post(f"/api/v1/sales-orders/{order['id']}/fulfil", headers=admin))
    assert fulfilled["status"] == "completed"
    assert _balance(h, admin, product["id"]) == Decimal("6.000")
    assert h.client.post(f"/api/v1/sales-orders/{order['id']}/fulfil", headers=admin).status_code == 409
    assert _balance(h, admin, product["id"]) == Decimal("6.000")

    invoice = _ok(
        h.client.post(
            f"/api/v1/invoices/from-sales-order/{order['id']}",
            json={"invoice_date": str(TODAY), "due_date": str(TODAY + timedelta(days=30))},
            headers=admin,
        ),
        201,
    )
    assert invoice["status"] == "draft" and Decimal(invoice["total_amount"]) == Decimal("102.00")
    second_invoice = h.client.post(
        f"/api/v1/invoices/from-sales-order/{order['id']}", json={"due_date": str(TODAY + timedelta(days=30))}, headers=admin
    )
    assert second_invoice.status_code == 409

    payment_url = f"/api/v1/invoices/{invoice['id']}/payments"
    draft_payment = h.client.post(payment_url, json={"amount": "1.00", "payment_date": str(TODAY)},
                                  headers={**admin, "Idempotency-Key": "draft-payment-0001"})
    assert draft_payment.status_code == 409
    _ok(h.client.post(f"/api/v1/invoices/{invoice['id']}/issue", headers=admin))

    partial_body = {"amount": "40.00", "payment_date": str(TODAY), "reference": "BANK-1"}
    partial_headers = {**admin, "Idempotency-Key": "customer-payment-0001"}
    first = _ok(h.client.post(payment_url, json=partial_body, headers=partial_headers), 201)
    replay = _ok(h.client.post(payment_url, json=partial_body, headers=partial_headers), 200)
    assert replay["id"] == first["id"]
    conflicting = h.client.post(payment_url, json={**partial_body, "amount": "41.00"}, headers=partial_headers)
    assert conflicting.status_code == 409
    state = _ok(h.client.get(f"/api/v1/invoices/{invoice['id']}", headers=admin))
    assert state["status"] == "partially_paid"
    assert Decimal(state["outstanding_amount"]) == Decimal("62.00")

    overpay = h.client.post(payment_url, json={"amount": "62.01", "payment_date": str(TODAY)},
                            headers={**admin, "Idempotency-Key": "customer-payment-over"})
    assert overpay.status_code == 409
    cancel_paid = h.client.post(f"/api/v1/invoices/{invoice['id']}/cancel", headers=admin)
    assert cancel_paid.status_code == 409

    _ok(h.client.post(payment_url, json={"amount": "62.00", "payment_date": str(TODAY)},
                      headers={**admin, "Idempotency-Key": "customer-payment-0002"}), 201)
    final = _ok(h.client.get(f"/api/v1/invoices/{invoice['id']}", headers=admin))
    assert final["status"] == "paid"
    assert Decimal(final["amount_paid"]) == Decimal("102.00")
    after_paid = h.client.post(payment_url, json={"amount": "0.01", "payment_date": str(TODAY)},
                               headers={**admin, "Idempotency-Key": "customer-payment-0003"})
    assert after_paid.status_code == 409

    with h.factory() as session:
        payments = session.scalars(select(CustomerPayment).where(CustomerPayment.invoice_id == uuid.UUID(invoice["id"]))).all()
    assert sorted(p.amount for p in payments) == [Decimal("40.00"), Decimal("62.00")]

    # An invoiced (here fully paid) order cannot be cancelled: that would return
    # stock while leaving a receivable for a cancelled order.
    blocked = h.client.post(f"/api/v1/sales-orders/{order['id']}/cancel", headers=admin)
    assert blocked.status_code == 409
    assert _balance(h, admin, product["id"]) == Decimal("6.000")
    assert _balance(h, admin, product["id"]) == _ledger_balance(h, product["id"])


def test_order_with_cancelled_invoice_can_be_cancelled_and_restocked(harness) -> None:
    h = harness
    admin = h.admin_headers()
    product = _setup_catalog(h, admin, sku="WF-CAN")
    _ok(h.client.post("/api/v1/inventory/stock-in", json={"product_id": product["id"], "quantity": "2.000"}, headers=admin), 201)
    customer = _ok(h.client.post("/api/v1/customers", json={"name": "Cancelling Customer"}, headers=admin), 201)
    order = _confirmed_sales_order(h, admin, customer["id"], product["id"], "2.000", "5.00")
    _ok(h.client.post(f"/api/v1/sales-orders/{order['id']}/fulfil", headers=admin))
    invoice = _ok(h.client.post(f"/api/v1/invoices/from-sales-order/{order['id']}",
                                json={"due_date": str(TODAY + timedelta(days=7))}, headers=admin), 201)
    _ok(h.client.post(f"/api/v1/invoices/{invoice['id']}/issue", headers=admin))
    assert h.client.post(f"/api/v1/sales-orders/{order['id']}/cancel", headers=admin).status_code == 409
    via_status = h.client.patch(f"/api/v1/sales-orders/{order['id']}/status", json={"status": "cancelled"}, headers=admin)
    assert via_status.status_code == 409
    _ok(h.client.post(f"/api/v1/invoices/{invoice['id']}/cancel", headers=admin))
    _ok(h.client.post(f"/api/v1/sales-orders/{order['id']}/cancel", headers=admin))
    assert _balance(h, admin, product["id"]) == Decimal("2.000")


# --- 2. Procure to pay ------------------------------------------------------


def test_supplier_purchase_order_receipt_bill_and_payments(harness) -> None:
    h = harness
    admin = h.admin_headers()
    product = _setup_catalog(h, admin, sku="WF-PO1")
    supplier = _ok(h.client.post("/api/v1/suppliers", json={"name": "Workflow Supplier GmbH"}, headers=admin), 201)

    po = _ok(
        h.client.post(
            "/api/v1/purchase-orders",
            json={"supplier_id": supplier["id"],
                  "lines": [{"product_id": product["id"], "quantity_ordered": "10.000", "unit_cost": "7.50"}]},
            headers=admin,
        ),
        201,
    )
    receipt_url = f"/api/v1/purchase-orders/{po['id']}/receipts"
    line_id = po["lines"][0]["id"]
    receive_early = h.client.post(receipt_url, json={"lines": [{"purchase_order_line_id": line_id, "quantity": "1.000"}]},
                                  headers={**admin, "Idempotency-Key": "receipt-too-early"})
    assert receive_early.status_code == 409
    assert h.client.post(f"/api/v1/purchase-orders/{po['id']}/approve", headers=admin).status_code == 409
    _ok(h.client.post(f"/api/v1/purchase-orders/{po['id']}/submit", headers=admin))
    approved = _ok(h.client.post(f"/api/v1/purchase-orders/{po['id']}/approve", headers=admin))
    assert approved["status"] == "approved"

    receipt_body = {"reference": "DELIVERY-77", "lines": [{"purchase_order_line_id": line_id, "quantity": "6.000"}]}
    receipt_headers = {**admin, "Idempotency-Key": "receipt-workflow-001"}
    receipt = _ok(h.client.post(receipt_url, json=receipt_body, headers=receipt_headers), 201)
    replay = _ok(h.client.post(receipt_url, json=receipt_body, headers=receipt_headers), 200)
    assert replay["id"] == receipt["id"]
    assert _balance(h, admin, product["id"]) == Decimal("6.000")
    over_receipt = h.client.post(receipt_url, json={"lines": [{"purchase_order_line_id": line_id, "quantity": "4.001"}]},
                                 headers={**admin, "Idempotency-Key": "receipt-workflow-over"})
    assert over_receipt.status_code == 409
    assert _balance(h, admin, product["id"]) == Decimal("6.000")
    assert _ok(h.client.get(f"/api/v1/purchase-orders/{po['id']}", headers=admin))["status"] == "partially_received"

    bill = _ok(
        h.client.post(
            "/api/v1/supplier-bills",
            json={"supplier_id": supplier["id"], "goods_receipt_id": receipt["id"],
                  "supplier_invoice_reference": "SUP-INV-9001", "bill_date": str(TODAY),
                  "due_date": str(TODAY + timedelta(days=14)),
                  "lines": [{"description": "6 units received", "quantity": "6.000", "unit_price": "7.50"}]},
            headers=admin,
        ),
        201,
    )
    assert bill["purchase_order_id"] == po["id"]
    assert Decimal(bill["total_amount"]) == Decimal("45.00")
    duplicate_reference = h.client.post(
        "/api/v1/supplier-bills",
        json={"supplier_id": supplier["id"], "supplier_invoice_reference": "sup-inv-9001",
              "due_date": str(TODAY + timedelta(days=14)),
              "lines": [{"description": "dup", "quantity": "1.000", "unit_price": "1.00"}]},
        headers=admin,
    )
    assert duplicate_reference.status_code == 409

    pay_url = f"/api/v1/supplier-bills/{bill['id']}/payments"
    assert h.client.post(pay_url, json={"amount": "1.00", "payment_date": str(TODAY)},
                         headers={**admin, "Idempotency-Key": "supplier-pay-draft"}).status_code == 409
    _ok(h.client.post(f"/api/v1/supplier-bills/{bill['id']}/issue", headers=admin))
    assert h.client.post(f"/api/v1/supplier-bills/{bill['id']}/issue", headers=admin).status_code == 409

    partial = {"amount": "20.00", "payment_date": str(TODAY), "reference": "WIRE-1"}
    partial_headers = {**admin, "Idempotency-Key": "supplier-pay-0001"}
    first = _ok(h.client.post(pay_url, json=partial, headers=partial_headers), 201)
    assert _ok(h.client.post(pay_url, json=partial, headers=partial_headers), 200)["id"] == first["id"]
    assert h.client.post(pay_url, json={**partial, "reference": "WIRE-X"}, headers=partial_headers).status_code == 409
    assert h.client.post(pay_url, json={"amount": "25.01", "payment_date": str(TODAY)},
                         headers={**admin, "Idempotency-Key": "supplier-pay-over"}).status_code == 409
    assert h.client.post(f"/api/v1/supplier-bills/{bill['id']}/cancel", headers=admin).status_code == 409
    _ok(h.client.post(pay_url, json={"amount": "25.00", "payment_date": str(TODAY)},
                      headers={**admin, "Idempotency-Key": "supplier-pay-0002"}), 201)
    final = _ok(h.client.get(f"/api/v1/supplier-bills/{bill['id']}", headers=admin))
    assert final["status"] == "paid" and Decimal(final["outstanding_amount"]) == Decimal("0.00")

    with h.factory() as session:
        paid = session.scalar(select(func.sum(SupplierPayment.amount)).where(SupplierPayment.bill_id == uuid.UUID(bill["id"])))
    assert paid == Decimal("45.00")
    assert _balance(h, admin, product["id"]) == _ledger_balance(h, product["id"])


# --- 3. Inventory consistency, rollback, and cancellation --------------------


def test_inventory_movements_fulfilment_rollback_and_cancellation(harness) -> None:
    h = harness
    admin = h.admin_headers()
    product = _setup_catalog(h, admin, sku="WF-INV")
    pid = product["id"]
    customer = _ok(h.client.post("/api/v1/customers", json={"name": "Inventory Customer"}, headers=admin), 201)

    _ok(h.client.post("/api/v1/inventory/stock-in", json={"product_id": pid, "quantity": "5.000", "reference": "OPEN"}, headers=admin), 201)
    _ok(h.client.post("/api/v1/inventory/stock-out", json={"product_id": pid, "quantity": "2.000"}, headers=admin), 201)
    assert _balance(h, admin, pid) == Decimal("3.000")

    insufficient = h.client.post("/api/v1/inventory/stock-out", json={"product_id": pid, "quantity": "3.001"}, headers=admin)
    assert insufficient.status_code == 409
    assert _balance(h, admin, pid) == Decimal("3.000")

    # A fulfilment that cannot be satisfied rolls back atomically: the order
    # stays confirmed and no ledger row, balance change, or audit event remains.
    big_order = _confirmed_sales_order(h, admin, customer["id"], pid, "4.000", "1.00")
    with h.factory() as session:
        audit_before = session.scalar(select(func.count()).select_from(AuditLog))
        ledger_before = session.scalar(select(func.count()).select_from(InventoryTransaction))
    failed = h.client.post(f"/api/v1/sales-orders/{big_order['id']}/fulfil", headers=admin)
    assert failed.status_code == 409
    with h.factory() as session:
        assert session.scalar(select(func.count()).select_from(AuditLog)) == audit_before
        assert session.scalar(select(func.count()).select_from(InventoryTransaction)) == ledger_before
        assert session.get(SalesOrder, uuid.UUID(big_order["id"])).status == "confirmed"
    assert _balance(h, admin, pid) == Decimal("3.000")

    small_order = _confirmed_sales_order(h, admin, customer["id"], pid, "3.000", "1.00")
    _ok(h.client.post(f"/api/v1/sales-orders/{small_order['id']}/fulfil", headers=admin))
    assert _balance(h, admin, pid) == Decimal("0.000")
    report = _ok(h.client.get("/api/v1/reports/inventory?low_stock_only=true", headers=admin))
    assert report["out_of_stock_products"] == 1 and report["low_stock_products"] == 1

    cancelled = _ok(h.client.post(f"/api/v1/sales-orders/{small_order['id']}/cancel", headers=admin))
    assert cancelled["status"] == "cancelled"
    assert _balance(h, admin, pid) == Decimal("3.000")
    assert h.client.post(f"/api/v1/sales-orders/{small_order['id']}/cancel", headers=admin).status_code == 409
    assert h.client.post(f"/api/v1/sales-orders/{small_order['id']}/fulfil", headers=admin).status_code == 409
    assert _balance(h, admin, pid) == Decimal("3.000")

    _ok(h.client.post(f"/api/v1/sales-orders/{big_order['id']}/cancel", headers=admin))
    assert _balance(h, admin, pid) == _ledger_balance(h, pid) == Decimal("3.000")
    with h.factory() as session:
        stored = session.get(InventoryBalance, uuid.UUID(pid)).quantity
    assert stored == Decimal("3.000")


# --- 4. RBAC across every route ---------------------------------------------


def _concrete_path(path: str) -> str:
    return re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)


# Routes that must work without a session: first-run setup, sign-in, and
# completing an administrator-issued password reset link.
PUBLIC_API_PATHS = {
    "/api/v1/auth/login",
    "/api/v1/auth/setup",
    "/api/v1/auth/setup-status",
    "/api/v1/auth/reset-password",
}


def test_every_protected_route_rejects_anonymous_and_unprivileged_callers(harness) -> None:
    h = harness
    member = h.member_headers()
    checked_permissions = 0
    for path, route in iter_api_routes_with_paths(app):
        if path in PUBLIC_API_PATHS or "/health" in path:
            continue
        assert route_requires_authentication(route), f"{path} is not authenticated"
        for method in route.methods:
            anonymous = h.client.request(method, _concrete_path(path), json={})
            assert anonymous.status_code == 401, (method, path, anonymous.status_code)
            permissions = route_permissions(route)
            if not permissions or permissions == ["users:read:self"]:
                continue
            forbidden = h.client.request(
                method, _concrete_path(path), json={}, headers={**member, "Idempotency-Key": "rbac-check-key"}
            )
            assert forbidden.status_code == 403, (method, path, forbidden.status_code)
            checked_permissions += 1
    assert checked_permissions > 60


def test_ordinary_user_needs_read_permissions_for_business_records(harness) -> None:
    """Signing in grants no business data; each role must be granted reads."""
    h = harness
    admin = h.admin_headers()
    member = h.member_headers()
    _ok(h.client.post("/api/v1/customers", json={"name": "Visible Customer"}, headers=admin), 201)
    for denied in ("/api/v1/customers", "/api/v1/suppliers", "/api/v1/quotations",
                   "/api/v1/sales-orders", "/api/v1/purchase-orders", "/api/v1/goods-receipts",
                   "/api/v1/inventory/balances", "/api/v1/inventory/transactions",
                   "/api/v1/invoices", "/api/v1/payments", "/api/v1/supplier-bills",
                   "/api/v1/supplier-payments", "/api/v1/audit-logs", "/api/v1/reports/dashboard",
                   "/api/v1/users", "/api/v1/roles", "/api/v1/hr/employees", "/api/v1/projects"):
        assert h.client.get(denied, headers=member).status_code == 403, denied
    # Catalog reference data stays readable by every signed-in employee.
    assert h.client.get("/api/v1/products", headers=member).status_code == 200

    with h.factory() as session, session.begin():
        reader = session.scalar(select(Permission).where(Permission.code == "customers:read"))
        session.add(RolePermission(role_id=h.ids["member_role_id"], permission_id=reader.id))
    assert h.client.get("/api/v1/customers", headers=member).status_code == 200
    assert h.client.get("/api/v1/invoices", headers=member).status_code == 403
    assert h.client.post("/api/v1/customers", json={"name": "Nope"}, headers=member).status_code == 403


# --- 5 & 6. Audit privacy and report reconciliation -------------------------


def test_reports_reconcile_and_audit_log_excludes_sensitive_data(harness) -> None:
    h = harness
    admin = h.admin_headers()
    product = _setup_catalog(h, admin, sku="WF-REP")
    _ok(h.client.post("/api/v1/inventory/stock-in", json={"product_id": product["id"], "quantity": "50.000"}, headers=admin), 201)
    customer = _ok(h.client.post("/api/v1/customers", json={"name": "Report Customer", "email": "billing@customer.example", "tax_id": "TAX-SECRET-123"}, headers=admin), 201)
    supplier = _ok(h.client.post("/api/v1/suppliers", json={"name": "Report Supplier"}, headers=admin), 201)

    invoice_ids = []
    for index, (qty, price, paid) in enumerate([("2.000", "10.00", "5.00"), ("1.000", "99.99", "99.99"), ("3.000", "3.33", None)]):
        order = _confirmed_sales_order(h, admin, customer["id"], product["id"], qty, price)
        _ok(h.client.post(f"/api/v1/sales-orders/{order['id']}/fulfil", headers=admin))
        invoice = _ok(h.client.post(f"/api/v1/invoices/from-sales-order/{order['id']}",
                                    json={"invoice_date": str(TODAY - timedelta(days=40)), "due_date": str(TODAY - timedelta(days=10 - index))},
                                    headers=admin), 201)
        _ok(h.client.post(f"/api/v1/invoices/{invoice['id']}/issue", headers=admin))
        if paid:
            _ok(h.client.post(f"/api/v1/invoices/{invoice['id']}/payments",
                              json={"amount": paid, "payment_date": str(TODAY), "reference": f"PAYREF-SECRET-{index}"},
                              headers={**admin, "Idempotency-Key": f"report-payment-{index:04d}"}), 201)
        invoice_ids.append(invoice["id"])
    for index, amount in enumerate(["100.00", "40.00"]):
        bill = _ok(h.client.post("/api/v1/supplier-bills",
                                 json={"supplier_id": supplier["id"], "bill_date": str(TODAY), "due_date": str(TODAY + timedelta(days=5)),
                                       "lines": [{"description": "Services", "quantity": "1.000", "unit_price": amount}]},
                                 headers=admin), 201)
        _ok(h.client.post(f"/api/v1/supplier-bills/{bill['id']}/issue", headers=admin))
        if index == 0:
            _ok(h.client.post(f"/api/v1/supplier-bills/{bill['id']}/payments",
                              json={"amount": "30.00", "payment_date": str(TODAY)},
                              headers={**admin, "Idempotency-Key": "report-supplier-pay-1"}), 201)

    with h.factory() as session:
        invoices = session.scalars(select(CustomerInvoice).where(CustomerInvoice.status.in_(["issued", "partially_paid", "paid"]))).all()
        bills = session.scalars(select(SupplierBill).where(SupplierBill.status.in_(["issued", "partially_paid", "paid"]))).all()
        completed_total = session.scalar(select(func.sum(SalesOrder.total_amount)).where(SalesOrder.status == "completed"))

    receivables = _ok(h.client.get("/api/v1/reports/accounts-receivable", headers=admin))
    assert Decimal(receivables["invoiced"]) == sum(i.total_amount for i in invoices)
    assert Decimal(receivables["paid"]) == sum(i.amount_paid for i in invoices)
    assert Decimal(receivables["outstanding"]) == sum(i.total_amount - i.amount_paid for i in invoices)
    assert Decimal(receivables["overdue"]) == sum(i.total_amount - i.amount_paid for i in invoices if i.due_date < TODAY)
    assert receivables["document_count"] == 3

    payables = _ok(h.client.get("/api/v1/reports/accounts-payable", headers=admin))
    assert Decimal(payables["invoiced"]) == sum(b.total_amount for b in bills) == Decimal("140.00")
    assert Decimal(payables["outstanding"]) == Decimal("110.00")
    assert Decimal(payables["overdue"]) == Decimal("0.00")

    sales = _ok(h.client.get("/api/v1/reports/sales", headers=admin))
    assert Decimal(sales["revenue"]) == completed_total
    assert Decimal(sales["invoice_total"]) == sum(i.total_amount for i in invoices)
    dashboard = _ok(h.client.get("/api/v1/reports/dashboard", headers=admin))
    assert Decimal(dashboard["receivables_outstanding"]) == Decimal(receivables["outstanding"])
    assert Decimal(dashboard["payables_outstanding"]) == Decimal(payables["outstanding"])
    assert dashboard["tracked_products"] == 1

    inventory = _ok(h.client.get("/api/v1/reports/inventory", headers=admin))
    item = inventory["stock_items"][0]
    assert Decimal(item["quantity"]) == _ledger_balance(h, product["id"])
    movement = inventory["movements"][0]
    assert Decimal(movement["stock_in_quantity"]) - Decimal(movement["stock_out_quantity"]) == Decimal(item["quantity"])

    # A member password change and a failed login add identity events too.
    member = h.member_headers()
    _ok(h.client.post("/api/v1/auth/change-password",
                      json={"current_password": h.member_password, "new_password": "Correct-Horse-Battery-9"},
                      headers=member))
    h.client.post("/api/v1/auth/login", json={"email": h.admin_email, "password": "Wrong-Password-Value"})

    logs = []
    offset = 0
    while True:
        page = _ok(h.client.get(f"/api/v1/audit-logs?limit=100&offset={offset}", headers=admin))
        logs.extend(page)
        if len(page) < 100:
            break
        offset += 100
    actions = {log["action"] for log in logs}
    for expected in ("auth.login", "auth.login_failed", "customer.created", "sales_order.fulfilled",
                     "invoice.created", "invoice.issued", "payment.recorded", "supplier_bill.created",
                     "supplier_bill.issued", "supplier_payment.recorded", "inventory.stock_in",
                     "inventory.stock_out", "user.password_changed"):
        assert expected in actions, expected
    serialized = json.dumps(logs)
    for sensitive in (h.admin_password, h.member_password, "Correct-Horse-Battery-9", "Wrong-Password-Value",
                      "TAX-SECRET-123", "billing@customer.example", "PAYREF-SECRET", "report-payment-0000",
                      "Bearer ", h.admin_email, "hashed_password", "$argon2"):
        assert sensitive not in serialized, sensitive


def test_invoicing_does_not_move_an_orders_fulfilment_date_in_sales_reports(harness) -> None:
    """The sales report dates revenue by the order's fulfilment (last change) time."""
    from datetime import datetime, timezone

    h = harness
    admin = h.admin_headers()
    product = _setup_catalog(h, admin, sku="WF-DAT")
    _ok(h.client.post("/api/v1/inventory/stock-in", json={"product_id": product["id"], "quantity": "1.000"}, headers=admin), 201)
    customer = _ok(h.client.post("/api/v1/customers", json={"name": "Dated Customer"}, headers=admin), 201)
    order = _confirmed_sales_order(h, admin, customer["id"], product["id"], "1.000", "80.00")
    _ok(h.client.post(f"/api/v1/sales-orders/{order['id']}/fulfil", headers=admin))
    fulfilled_on = TODAY - timedelta(days=20)
    with h.factory() as session, session.begin():
        stored = session.get(SalesOrder, uuid.UUID(order["id"]))
        stored.updated_at = datetime(fulfilled_on.year, fulfilled_on.month, fulfilled_on.day, 12, tzinfo=timezone.utc)

    _ok(h.client.post(f"/api/v1/invoices/from-sales-order/{order['id']}",
                      json={"due_date": str(TODAY + timedelta(days=30))}, headers=admin), 201)

    report = _ok(h.client.get("/api/v1/reports/sales", headers=admin))
    revenue_days = {row["date"]: Decimal(row["fulfilled_order_revenue"]) for row in report["by_date"]
                    if Decimal(row["fulfilled_order_revenue"])}
    assert revenue_days == {str(fulfilled_on): Decimal("80.00")}
    window = _ok(h.client.get(f"/api/v1/reports/sales?start_date={TODAY}&end_date={TODAY}", headers=admin))
    assert Decimal(window["revenue"]) == Decimal("0")
