"""Business report calculations, filters, RBAC, and inventory thresholds."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.passwords import hash_password
from app.database.base import Base
from app.database.session import get_db_session
from app.main import app
from app.models.catalog import Product, UnitOfMeasure
from app.models.customer import Customer
from app.models.identity import Permission, Role, RolePermission, User, UserRole
from app.models.inventory import InventoryBalance, InventoryTransaction
from app.models.invoicing import CustomerInvoice
from app.models.purchasing import PurchaseOrder
from app.models.sales import Quotation, SalesOrder
from app.models.supplier import Supplier
from app.models.supplier_billing import SupplierBill
from app.schemas.catalog import ProductCreate

REPORT_PERMISSIONS = [
    "reports:sales:read",
    "reports:purchases:read",
    "reports:receivables:read",
    "reports:payables:read",
    "reports:inventory:read",
    "reports:dashboard:read",
]


@pytest.fixture
def reports_client(monkeypatch: pytest.MonkeyPatch):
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
    today = date.today()
    old_day = today - timedelta(days=10)
    overdue_date = old_day - timedelta(days=30)
    future_day = today + timedelta(days=2)
    today_timestamp = datetime.combine(today, datetime.min.time(), timezone.utc)
    with factory() as session, session.begin():
        admin_role = Role(name="report-admin")
        member_role = Role(name="report-member")
        permissions = [Permission(code=code) for code in REPORT_PERMISSIONS]
        admin = User(email="reports-admin@example.com", hashed_password=hash_password(admin_password))
        member = User(email="reports-member@example.com", hashed_password=hash_password(member_password))
        customer = Customer(name="Report Customer")
        supplier = Supplier(name="Report Supplier")
        unit = UnitOfMeasure(code="EA", name="Each")
        session.add_all([admin_role, member_role, *permissions, admin, member, customer, supplier, unit])
        session.flush()
        session.add_all(
            [RolePermission(role_id=admin_role.id, permission_id=p.id) for p in permissions]
            + [UserRole(user_id=admin.id, role_id=admin_role.id), UserRole(user_id=member.id, role_id=member_role.id)]
        )
        tracked_low = Product(
            sku="REPORT-LOW", name="Low stock", unit_id=unit.id,
            product_type="inventory", tracks_inventory=True, reorder_level=Decimal("3.000"),
        )
        tracked_empty = Product(
            sku="REPORT-EMPTY", name="No threshold", unit_id=unit.id,
            product_type="inventory", tracks_inventory=True,
        )
        tracked_ok = Product(
            sku="REPORT-OK", name="Healthy stock", unit_id=unit.id,
            product_type="inventory", tracks_inventory=True, reorder_level=Decimal("2.000"),
        )
        session.add_all([tracked_low, tracked_empty, tracked_ok])
        session.flush()
        session.add_all([
            InventoryBalance(product_id=tracked_low.id, quantity=Decimal("2.000")),
            InventoryBalance(product_id=tracked_empty.id, quantity=Decimal("0.000")),
            InventoryBalance(product_id=tracked_ok.id, quantity=Decimal("9.000")),
        ])
        session.add_all([
            InventoryTransaction(
                product_id=tracked_low.id, actor_id=admin.id, transaction_type="stock_in",
                quantity=Decimal("10.000"), transaction_date=datetime.combine(old_day, datetime.min.time(), timezone.utc),
            ),
            InventoryTransaction(
                product_id=tracked_low.id, actor_id=admin.id, transaction_type="stock_out",
                quantity=Decimal("8.000"), transaction_date=datetime.combine(today, datetime.min.time(), timezone.utc),
            ),
            InventoryTransaction(
                product_id=tracked_ok.id, actor_id=admin.id, transaction_type="stock_in",
                quantity=Decimal("9.000"), transaction_date=datetime.combine(today, datetime.min.time(), timezone.utc),
            ),
        ])

        invoice_values = [
            ("issued", Decimal("100.00"), Decimal("0.00"), overdue_date, old_day - timedelta(days=1)),
            ("partially_paid", Decimal("50.00"), Decimal("20.00"), today, future_day),
            ("paid", Decimal("25.00"), Decimal("25.00"), today, today),
            ("cancelled", Decimal("500.00"), Decimal("0.00"), today, today),
            ("draft", Decimal("900.00"), Decimal("0.00"), today, future_day),
        ]
        for index, (status, total, paid, invoice_day, due_day) in enumerate(invoice_values, 1):
            quotation = Quotation(
                quote_number=f"REPORT-Q-{index}", customer_id=customer.id, status="accepted",
                total_amount=total,
            )
            session.add(quotation)
            session.flush()
            order = SalesOrder(
                order_number=f"REPORT-SO-{index}", quotation_id=quotation.id,
                customer_id=customer.id, status="completed", total_amount=total,
                created_at=today_timestamp, updated_at=today_timestamp,
            )
            session.add(order)
            session.flush()
            session.add(CustomerInvoice(
                invoice_number=f"REPORT-INV-{index}", sales_order_id=order.id,
                customer_id=customer.id, status=status, invoice_date=invoice_day,
                due_date=due_day, total_amount=total, amount_paid=paid,
            ))

        po_values = [
            ("received", Decimal("80.00"), old_day),
            ("approved", Decimal("20.00"), today),
            ("cancelled", Decimal("700.00"), today),
            ("draft", Decimal("900.00"), today),
        ]
        for index, (status, total, order_day) in enumerate(po_values, 1):
            session.add(PurchaseOrder(
                order_number=f"REPORT-PO-{index}", supplier_id=supplier.id,
                status=status, order_date=order_day, total_amount=total,
            ))

        bill_values = [
            ("issued", Decimal("60.00"), Decimal("0.00"), overdue_date, old_day - timedelta(days=1)),
            ("partially_paid", Decimal("40.00"), Decimal("10.00"), today, future_day),
            ("paid", Decimal("20.00"), Decimal("20.00"), today, today),
            ("cancelled", Decimal("800.00"), Decimal("0.00"), today, today),
            ("draft", Decimal("900.00"), Decimal("0.00"), today, future_day),
        ]
        for index, (status, total, paid, bill_day, due_day) in enumerate(bill_values, 1):
            session.add(SupplierBill(
                bill_number=f"REPORT-BILL-{index}", supplier_id=supplier.id,
                status=status, bill_date=bill_day, due_date=due_day,
                total_amount=total, amount_paid=paid,
            ))

    def override_database_session():
        with factory() as session, session.begin():
            yield session

    prior_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db_session] = override_database_session
    with TestClient(app) as client:
        yield {
            "client": client,
            "admin_password": admin_password,
            "member_password": member_password,
            "today": today,
            "old_day": old_day,
            "future_day": future_day,
        }
    app.dependency_overrides.clear()
    app.dependency_overrides.update(prior_overrides)
    engine.dispose()
    get_settings.cache_clear()


def _token(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(client, email, password)}"}


def test_sales_and_purchase_reports_filter_dates_and_exclude_cancelled_drafts(reports_client) -> None:
    client = reports_client["client"]
    headers = _headers(client, "reports-admin@example.com", reports_client["admin_password"])
    start = reports_client["today"].isoformat()
    end = reports_client["today"].isoformat()
    sales = client.get(f"/api/v1/reports/sales?start_date={start}&end_date={end}", headers=headers)
    assert sales.status_code == 200, sales.text
    sales_data = sales.json()
    assert sales_data["revenue"] == "1575.00"
    assert sales_data["fulfilled_orders"] == 5
    assert sales_data["invoice_total"] == "75.00"
    assert sales_data["invoice_count"] == 2
    assert len(sales_data["by_date"]) == 1

    purchases = client.get(
        f"/api/v1/reports/purchases?start_date={start}&end_date={end}", headers=headers
    )
    assert purchases.status_code == 200, purchases.text
    purchase_data = purchases.json()
    assert purchase_data["purchase_order_total"] == "20.00"
    assert purchase_data["purchase_order_count"] == 1
    assert purchase_data["supplier_bill_total"] == "60.00"
    assert purchase_data["supplier_bill_count"] == 2
    assert client.get(
        f"/api/v1/reports/sales?start_date={end}&end_date={reports_client['old_day']}",
        headers=headers,
    ).status_code == 422


def test_receivables_and_payables_compute_partial_outstanding_and_overdue(reports_client) -> None:
    client = reports_client["client"]
    headers = _headers(client, "reports-admin@example.com", reports_client["admin_password"])
    receivables = client.get("/api/v1/reports/accounts-receivable", headers=headers)
    payables = client.get("/api/v1/reports/accounts-payable", headers=headers)
    assert receivables.status_code == payables.status_code == 200
    ar = receivables.json()
    ap = payables.json()
    assert (ar["document_count"], ar["invoiced"], ar["paid"], ar["outstanding"], ar["overdue"]) == (
        3, "175.00", "45.00", "130.00", "100.00"
    )
    assert (ap["document_count"], ap["invoiced"], ap["paid"], ap["outstanding"], ap["overdue"]) == (
        3, "120.00", "30.00", "90.00", "60.00"
    )
    today = reports_client["today"].isoformat()
    assert client.get(
        f"/api/v1/reports/accounts-receivable?start_date={today}&end_date={today}", headers=headers
    ).json()["outstanding"] == "30.00"


def test_inventory_report_uses_configured_reorder_levels_and_paginates(reports_client) -> None:
    client = reports_client["client"]
    headers = _headers(client, "reports-admin@example.com", reports_client["admin_password"])
    response = client.get("/api/v1/reports/inventory?limit=1", headers=headers)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total_products"] == 3
    assert data["low_stock_products"] == 1
    assert data["out_of_stock_products"] == 1
    assert len(data["stock_items"]) == 1
    assert len(data["movements"]) == 1
    low = client.get("/api/v1/reports/inventory?low_stock_only=true", headers=headers).json()
    assert [item["sku"] for item in low["stock_items"]] == ["REPORT-LOW"]
    assert low["stock_items"][0]["is_low_stock"] is True
    today = reports_client["today"].isoformat()
    movement = client.get(
        f"/api/v1/reports/inventory?start_date={today}&end_date={today}", headers=headers
    ).json()["movements"]
    assert next(item for item in movement if item["sku"] == "REPORT-LOW")["stock_out_quantity"] == "8.000"


def test_dashboard_and_dedicated_report_permissions(reports_client) -> None:
    client = reports_client["client"]
    member_headers = _headers(client, "reports-member@example.com", reports_client["member_password"])
    admin_headers = _headers(client, "reports-admin@example.com", reports_client["admin_password"])
    for path in (
        "/sales", "/purchases", "/accounts-receivable", "/accounts-payable", "/inventory", "/dashboard"
    ):
        assert client.get(f"/api/v1/reports{path}", headers=member_headers).status_code == 403
    dashboard = client.get("/api/v1/reports/dashboard", headers=admin_headers)
    assert dashboard.status_code == 200, dashboard.text
    data = dashboard.json()
    assert data["sales_revenue"] == "1575.00"
    assert data["receivables_outstanding"] == "130.00"
    assert data["payables_overdue"] == "60.00"
    assert data["tracked_products"] == 3
    assert client.get("/api/v1/reports/dashboard").status_code == 401


def test_reorder_level_requires_tracked_inventory() -> None:
    with pytest.raises(ValueError, match="requires inventory tracking"):
        ProductCreate(
            sku="NO-TRACK", name="No tracking", unit_id="d533b846-e4a2-4a9f-a563-14420ea76fe6",
            product_type="inventory", tracks_inventory=False, reorder_level="2.000",
        )
