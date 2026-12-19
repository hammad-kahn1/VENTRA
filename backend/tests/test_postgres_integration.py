"""PostgreSQL-only verification: migrations, row locking, idempotency, and triggers.

Skipped unless VENTRA_TEST_DATABASE_URL points at a disposable test database.
VENTRA_TEST_DATABASE_URL_UNPOOLED, if set, is used for schema resets and
migrations (mirroring DATABASE_URL_UNPOOLED); application traffic then goes
through VENTRA_TEST_DATABASE_URL, which may be a PgBouncer pooler. The app
engine honours DATABASE_DISABLE_PREPARED_STATEMENTS like production.
The suite DROPS AND RECREATES the public schema of that database, so it refuses
to run against Neon hosts, non-local hosts (unless explicitly allowed), any
database whose name lacks "test", or the application's configured URLs.

Example (local throwaway cluster):
    VENTRA_TEST_DATABASE_URL=postgresql+psycopg://ventra_test@127.0.0.1:55432/ventra_test \\
        python -m pytest tests/test_postgres_integration.py
"""

import os
import secrets
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Barrier

import pytest
from pydantic import SecretStr
from fastapi import Depends, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.passwords import hash_password
from app.database import session as database_session
from app.database.session import get_db_session
from app.main import app, create_app
from app.models.identity import Role, User, UserRole
from app.models.inventory import InventoryBalance, InventoryTransaction
from app.models.invoicing import CustomerInvoice, CustomerPayment
from app.models.purchasing import GoodsReceipt
from app.models.supplier_billing import SupplierBill, SupplierPayment
from app.schemas.invoicing import PaymentCreate
from app.schemas.purchasing import GoodsReceiptCreate
from app.schemas.supplier_billing import SupplierPaymentCreate

BACKEND_DIR = Path(__file__).resolve().parents[1]
TODAY = date.today()
_URL = os.environ.get("VENTRA_TEST_DATABASE_URL")
_UNPOOLED_URL = os.environ.get("VENTRA_TEST_DATABASE_URL_UNPOOLED")

pytestmark = pytest.mark.skipif(
    not _URL, reason="VENTRA_TEST_DATABASE_URL is not set; PostgreSQL verification skipped."
)


def _guarded_url(raw: str | None = None) -> str:
    raw = raw or _URL
    assert raw
    url = make_url(raw)
    host = (url.host or "").lower()
    if url.get_backend_name() != "postgresql":
        pytest.fail("VENTRA_TEST_DATABASE_URL must be a PostgreSQL URL.")
    if "neon" in host:
        pytest.fail("Refusing to run destructive PostgreSQL tests against a Neon host.")
    if host not in {"localhost", "127.0.0.1", "::1"} and os.environ.get(
        "VENTRA_TEST_DATABASE_ALLOW_REMOTE"
    ) != "1":
        pytest.fail("Refusing a non-local test database without VENTRA_TEST_DATABASE_ALLOW_REMOTE=1.")
    if "test" not in (url.database or "").lower():
        pytest.fail("The test database name must contain 'test'.")
    settings = get_settings()
    for configured in (settings.database_url, settings.database_url_unpooled):
        if configured is not None and make_url(configured.get_secret_value()).set(
            drivername="postgresql"
        ) == url.set(drivername="postgresql"):
            pytest.fail("VENTRA_TEST_DATABASE_URL must not equal the application's database URL.")
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")
    return url.render_as_string(hide_password=False)


def _alembic(url: str, action: str, revision: str) -> None:
    from alembic import command
    from alembic.config import Config

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.attributes["database_url"] = url
    getattr(command, action)(config, revision)


@pytest.fixture(scope="module")
def pg_engine():
    url = _guarded_url()
    migration_url = _guarded_url(_UNPOOLED_URL) if _UNPOOLED_URL else url
    direct = create_engine(migration_url, hide_parameters=True)
    with direct.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    direct.dispose()
    # Full round trip on an empty schema: every downgrade must be reversible.
    _alembic(migration_url, "upgrade", "head")
    _alembic(migration_url, "downgrade", "base")
    _alembic(migration_url, "upgrade", "head")
    # Application traffic uses the production engine configuration.
    settings = get_settings().model_copy(update={"database_url": SecretStr(url)})
    engine = database_session.create_database_engine(settings)
    yield engine, url, migration_url
    engine.dispose()


@pytest.fixture(scope="module")
def pg(pg_engine):
    engine, url, migration_url = pg_engine
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    admin_password = secrets.token_urlsafe(24)
    with factory() as session, session.begin():
        admin_role = session.scalar(select(Role).where(Role.name == "admin"))
        admin = User(email="pg-admin@example.com", hashed_password=hash_password(admin_password))
        session.add(admin)
        session.flush()
        session.add(UserRole(user_id=admin.id, role_id=admin_role.id))
        admin_id = admin.id

    def override_session():
        with factory() as session, session.begin():
            yield session

    app.dependency_overrides[get_db_session] = override_session
    client = TestClient(app)
    login = client.post("/api/v1/auth/login", json={"email": "pg-admin@example.com", "password": admin_password})
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    yield {"client": client, "factory": factory, "headers": headers, "admin_id": admin_id,
           "engine": engine, "url": url, "migration_url": migration_url}
    app.dependency_overrides.clear()


def _ok(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    return response.json()


def _product(pg, stock: str) -> str:
    client, headers = pg["client"], pg["headers"]
    suffix = uuid.uuid4().hex[:8].upper()
    unit = _ok(client.post("/api/v1/units", json={"code": f"U{suffix}", "name": "Each"}, headers=headers), 201)
    product = _ok(client.post("/api/v1/products", json={
        "sku": f"PG-{suffix}", "name": "PG product", "unit_id": unit["id"],
        "product_type": "inventory", "tracks_inventory": True}, headers=headers), 201)
    if Decimal(stock) > 0:
        _ok(client.post("/api/v1/inventory/stock-in", json={"product_id": product["id"], "quantity": stock}, headers=headers), 201)
    return product["id"]


def _confirmed_order(pg, product_id: str, quantity: str, price: str = "10.00") -> str:
    client, headers = pg["client"], pg["headers"]
    customer = _ok(client.post("/api/v1/customers", json={"name": f"PG Customer {uuid.uuid4().hex[:6]}"}, headers=headers), 201)
    quotation = _ok(client.post("/api/v1/quotations", json={
        "customer_id": customer["id"],
        "lines": [{"product_id": product_id, "quantity": quantity, "unit_price": price}]}, headers=headers), 201)
    for status in ("sent", "accepted"):
        _ok(client.patch(f"/api/v1/quotations/{quotation['id']}/status", json={"status": status}, headers=headers))
    order = _ok(client.post(f"/api/v1/quotations/{quotation['id']}/convert", headers=headers), 201)
    _ok(client.patch(f"/api/v1/sales-orders/{order['id']}/status", json={"status": "confirmed"}, headers=headers))
    return order["id"]


def _issued_invoice(pg, total_quantity: str = "10.000") -> str:
    client, headers = pg["client"], pg["headers"]
    product_id = _product(pg, total_quantity)
    order_id = _confirmed_order(pg, product_id, total_quantity)
    _ok(client.post(f"/api/v1/sales-orders/{order_id}/fulfil", headers=headers))
    invoice = _ok(client.post(f"/api/v1/invoices/from-sales-order/{order_id}",
                              json={"due_date": str(TODAY + timedelta(days=30))}, headers=headers), 201)
    _ok(client.post(f"/api/v1/invoices/{invoice['id']}/issue", headers=headers))
    return invoice["id"]


def _issued_bill(pg, amount: str = "100.00") -> str:
    client, headers = pg["client"], pg["headers"]
    supplier = _ok(client.post("/api/v1/suppliers", json={"name": f"PG Supplier {uuid.uuid4().hex[:6]}"}, headers=headers), 201)
    bill = _ok(client.post("/api/v1/supplier-bills", json={
        "supplier_id": supplier["id"], "due_date": str(TODAY + timedelta(days=30)),
        "lines": [{"description": "Services", "quantity": "1.000", "unit_price": amount}]}, headers=headers), 201)
    _ok(client.post(f"/api/v1/supplier-bills/{bill['id']}/issue", headers=headers))
    return bill["id"]


def _race(pg, calls: list[Callable[[Session, User], object]]) -> list[object]:
    """Run calls concurrently, each in its own transaction, released together."""
    barrier = Barrier(len(calls))
    factory = pg["factory"]

    def run(call):
        with factory() as session:
            try:
                with session.begin():
                    actor = session.get(User, pg["admin_id"])
                    session.execute(text("SET LOCAL lock_timeout = '10s'"))
                    barrier.wait(timeout=15)
                    result = call(session, actor)
                return ("ok", result)
            except HTTPException as exc:
                return ("http", exc.status_code)

    with ThreadPoolExecutor(max_workers=len(calls)) as executor:
        return list(executor.map(run, calls))


# --- Migrations ---------------------------------------------------------------


def test_migrations_reach_the_code_head_and_readiness_is_ok(pg, monkeypatch) -> None:
    head = database_session.expected_migration_head()
    with pg["engine"].connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalars().all() == [head]
    monkeypatch.setattr(database_session, "get_engine", lambda: pg["engine"])
    assert database_session.check_database_readiness() == "ok"


def test_seeded_permissions_cover_every_enforced_route_permission(pg) -> None:
    from support import all_permission_codes

    with pg["factory"]() as session:
        admin_codes = set(session.scalars(text(
            "SELECT p.code FROM permissions p JOIN role_permissions rp ON rp.permission_id = p.id "
            "JOIN roles r ON r.id = rp.role_id WHERE r.name = 'admin'")).all())
    assert all_permission_codes(app) <= admin_codes


def test_downgrade_refuses_to_discard_financial_history(pg) -> None:
    _issued_bill(pg, "5.00")
    with pytest.raises(DBAPIError):
        _alembic(pg["migration_url"], "downgrade", "20261219_13")
    with pg["engine"].connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == \
            database_session.expected_migration_head()


# --- Concurrency and row locking ----------------------------------------------


def test_concurrent_invoice_payments_cannot_overpay(pg) -> None:
    from app.services.invoicing import record_payment

    invoice_id = uuid.UUID(_issued_invoice(pg))  # total 100.00

    def pay(amount: str, key: str):
        return lambda session, actor: record_payment(
            session, actor=actor, invoice_id=invoice_id,
            payload=PaymentCreate(amount=Decimal(amount), payment_date=TODAY), idempotency_key=key)

    outcomes = _race(pg, [pay("70.00", "pg-invoice-race-70"), pay("50.00", "pg-invoice-race-50")])
    assert sorted(kind for kind, _ in outcomes) == ["http", "ok"]
    assert [value for kind, value in outcomes if kind == "http"] == [409]
    with pg["factory"]() as session:
        invoice = session.get(CustomerInvoice, invoice_id)
        paid = session.scalar(select(func.sum(CustomerPayment.amount)).where(CustomerPayment.invoice_id == invoice_id))
    assert invoice.amount_paid == paid and paid in {Decimal("70.00"), Decimal("50.00")}
    assert invoice.status == "partially_paid"


def test_concurrent_duplicate_payment_requests_record_once(pg) -> None:
    from app.services.invoicing import record_payment

    invoice_id = uuid.UUID(_issued_invoice(pg))
    call = lambda session, actor: record_payment(  # noqa: E731
        session, actor=actor, invoice_id=invoice_id,
        payload=PaymentCreate(amount=Decimal("30.00"), payment_date=TODAY), idempotency_key="pg-same-key-0001")
    outcomes = _race(pg, [call, call, call])
    assert all(kind == "ok" for kind, _ in outcomes)
    replay_flags = sorted(result[1] for _, result in outcomes)
    assert replay_flags == [False, True, True]
    with pg["factory"]() as session:
        assert session.scalar(select(func.count()).select_from(CustomerPayment)
                              .where(CustomerPayment.invoice_id == invoice_id)) == 1
        assert session.get(CustomerInvoice, invoice_id).amount_paid == Decimal("30.00")


def test_concurrent_supplier_payments_cannot_overpay(pg) -> None:
    from app.services.supplier_billing import record_supplier_payment

    bill_id = uuid.UUID(_issued_bill(pg, "100.00"))

    def pay(amount: str, key: str):
        return lambda session, actor: record_supplier_payment(
            session, actor=actor, bill_id=bill_id,
            payload=SupplierPaymentCreate(amount=Decimal(amount), payment_date=TODAY), idempotency_key=key)

    outcomes = _race(pg, [pay("60.00", "pg-bill-race-60"), pay("60.00", "pg-bill-race-61")])
    assert sorted(kind for kind, _ in outcomes) == ["http", "ok"]
    with pg["factory"]() as session:
        bill = session.get(SupplierBill, bill_id)
        paid = session.scalar(select(func.sum(SupplierPayment.amount)).where(SupplierPayment.bill_id == bill_id))
    assert bill.amount_paid == paid == Decimal("60.00")


def test_concurrent_fulfilment_cannot_oversell_stock(pg) -> None:
    from app.services.sales_fulfillment import fulfil_sales_order

    product_id = _product(pg, "5.000")
    first = uuid.UUID(_confirmed_order(pg, product_id, "4.000"))
    second = uuid.UUID(_confirmed_order(pg, product_id, "4.000"))
    outcomes = _race(pg, [
        lambda session, actor: fulfil_sales_order(session, actor=actor, sales_order_id=first).id,
        lambda session, actor: fulfil_sales_order(session, actor=actor, sales_order_id=second).id,
    ])
    assert sorted(kind for kind, _ in outcomes) == ["http", "ok"]
    with pg["factory"]() as session:
        balance = session.get(InventoryBalance, uuid.UUID(product_id)).quantity
        stock_outs = session.scalars(select(InventoryTransaction.quantity).where(
            InventoryTransaction.product_id == uuid.UUID(product_id),
            InventoryTransaction.transaction_type == "stock_out")).all()
    assert balance == Decimal("1.000")
    assert stock_outs == [Decimal("4.000")]


def test_concurrent_stock_outs_never_go_negative(pg) -> None:
    from app.services.inventory import post_stock_movement

    product_id = uuid.UUID(_product(pg, "5.000"))
    call = lambda session, actor: post_stock_movement(  # noqa: E731
        session, actor=actor, product_id=product_id, quantity=Decimal("1.000"), transaction_type="stock_out").id
    outcomes = _race(pg, [call] * 8)
    assert sum(1 for kind, _ in outcomes if kind == "ok") == 5
    assert all(value == 409 for kind, value in outcomes if kind == "http")
    with pg["factory"]() as session:
        assert session.get(InventoryBalance, product_id).quantity == Decimal("0.000")


def test_concurrent_goods_receipts_with_one_idempotency_key_post_stock_once(pg) -> None:
    from app.services.purchasing import create_goods_receipt

    client, headers = pg["client"], pg["headers"]
    product_id = _product(pg, "0")
    supplier = _ok(client.post("/api/v1/suppliers", json={"name": "PG Receipt Supplier"}, headers=headers), 201)
    po = _ok(client.post("/api/v1/purchase-orders", json={
        "supplier_id": supplier["id"],
        "lines": [{"product_id": product_id, "quantity_ordered": "10.000", "unit_cost": "2.00"}]}, headers=headers), 201)
    _ok(client.post(f"/api/v1/purchase-orders/{po['id']}/submit", headers=headers))
    _ok(client.post(f"/api/v1/purchase-orders/{po['id']}/approve", headers=headers))
    payload = GoodsReceiptCreate(lines=[{"purchase_order_line_id": po["lines"][0]["id"], "quantity": "6.000"}])
    call = lambda session, actor: create_goods_receipt(  # noqa: E731
        session, actor=actor, purchase_order_id=uuid.UUID(po["id"]),
        idempotency_key="pg-receipt-key-0001", payload=payload)[0].id
    outcomes = _race(pg, [call, call])
    assert all(kind == "ok" for kind, _ in outcomes)
    assert outcomes[0][1] == outcomes[1][1]
    with pg["factory"]() as session:
        assert session.scalar(select(func.count()).select_from(GoodsReceipt)
                              .where(GoodsReceipt.purchase_order_id == uuid.UUID(po["id"]))) == 1
        assert session.get(InventoryBalance, uuid.UUID(product_id)).quantity == Decimal("6.000")


# --- Database-enforced integrity -----------------------------------------------


def _expect_database_error(engine: Engine, statement: str) -> None:
    with pytest.raises(DBAPIError):
        with engine.begin() as connection:
            connection.execute(text(statement))


def test_payment_history_and_bills_are_immutable(pg) -> None:
    engine, client, headers = pg["engine"], pg["client"], pg["headers"]
    invoice_id = _issued_invoice(pg)
    _ok(client.post(f"/api/v1/invoices/{invoice_id}/payments", json={"amount": "10.00", "payment_date": str(TODAY)},
                    headers={**headers, "Idempotency-Key": "pg-immutable-001"}), 201)
    bill_id = _issued_bill(pg, "45.00")
    _ok(client.post(f"/api/v1/supplier-bills/{bill_id}/payments", json={"amount": "20.00", "payment_date": str(TODAY)},
                    headers={**headers, "Idempotency-Key": "pg-immutable-002"}), 201)

    _expect_database_error(engine, f"UPDATE customer_payments SET amount = amount WHERE invoice_id = '{invoice_id}'")
    _expect_database_error(engine, f"DELETE FROM customer_payments WHERE invoice_id = '{invoice_id}'")
    _expect_database_error(engine, f"UPDATE supplier_payments SET reference = 'x' WHERE bill_id = '{bill_id}'")
    _expect_database_error(engine, f"DELETE FROM supplier_bills WHERE id = '{bill_id}'")
    _expect_database_error(engine, "TRUNCATE supplier_payments")
    # Deferred integrity triggers reject a paid balance that disagrees with history.
    _expect_database_error(engine, f"UPDATE supplier_bills SET amount_paid = 21.00 WHERE id = '{bill_id}'")
    _expect_database_error(engine, f"UPDATE customer_invoices SET amount_paid = 11.00 WHERE id = '{invoice_id}'")
    # Check constraints reject impossible balances outright.
    _expect_database_error(engine, f"UPDATE supplier_bills SET amount_paid = 999.00 WHERE id = '{bill_id}'")
    with pg["factory"]() as session:
        assert session.get(SupplierBill, uuid.UUID(bill_id)).amount_paid == Decimal("20.00")


def test_api_commit_failure_from_deferred_trigger_returns_500_and_persists_nothing(pg) -> None:
    """End to end on PostgreSQL: a COMMIT-time trigger failure is never reported as success."""
    bill_id = uuid.UUID(_issued_bill(pg, "30.00"))
    probe_app = create_app(get_settings())

    @probe_app.post("/probe/corrupt-bill", status_code=201)
    def corrupt_bill(session: Session = Depends(get_db_session, scope="function")) -> dict:
        # Passes the row's CHECK constraints but violates the deferred trigger.
        session.execute(text("UPDATE supplier_bills SET amount_paid = 1.00, status = 'partially_paid' "
                             "WHERE id = :id"), {"id": bill_id})
        return {"status": "created"}

    probe_app.dependency_overrides = dict(app.dependency_overrides)
    response = TestClient(probe_app, raise_server_exceptions=False).post("/probe/corrupt-bill")
    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred."}
    with pg["factory"]() as session:
        bill = session.get(SupplierBill, bill_id)
    assert bill.amount_paid == Decimal("0.00") and bill.status == "issued"


def test_concurrent_admin_deactivations_keep_one_active_administrator(pg) -> None:
    from app.api.v1.users import deactivate_user

    with pg["factory"]() as session, session.begin():
        admin_role = session.scalar(select(Role).where(Role.name == "admin"))
        others = session.scalars(select(User).join(UserRole, UserRole.user_id == User.id).where(
            UserRole.role_id == admin_role.id, User.id != pg["admin_id"])).all()
        for other in others:
            other.is_active = False
        second = User(email=f"pg-admin-{uuid.uuid4().hex[:6]}@example.com", hashed_password=hash_password("x" * 16))
        session.add(second)
        session.flush()
        session.add(UserRole(user_id=second.id, role_id=admin_role.id))
        second_id, first_id = second.id, pg["admin_id"]

    barrier = Barrier(2)

    def deactivate(actor_id, target_id):
        with pg["factory"]() as session:
            try:
                with session.begin():
                    actor = session.get(User, actor_id)
                    barrier.wait(timeout=15)
                    deactivate_user(user_id=target_id, administrator=actor, session=session)
                return 200
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = sorted(executor.map(lambda pair: deactivate(*pair), [(first_id, second_id), (second_id, first_id)]))
    assert results == [200, 409]
    with pg["factory"]() as session:
        active = session.scalar(select(func.count()).select_from(User).join(UserRole, UserRole.user_id == User.id)
                                .join(Role, Role.id == UserRole.role_id)
                                .where(Role.name == "admin", User.is_active.is_(True)))
    assert active == 1


def test_engine_works_with_prepared_statements_disabled(pg, monkeypatch) -> None:
    """The pooler escape hatch produces a working Psycopg connection."""
    settings = get_settings().model_copy(update={
        "database_url": SecretStr(pg["url"]),
        "database_disable_prepared_statements": True,
    })
    monkeypatch.setattr(database_session, "get_settings", lambda: settings)
    database_session.get_engine.cache_clear()
    try:
        engine = database_session.get_engine()
        with engine.connect() as connection:
            assert connection.connection.dbapi_connection.prepare_threshold is None
            for _ in range(10):  # well past Psycopg's default threshold of 5
                assert connection.execute(text("SELECT count(*) FROM permissions")).scalar_one() > 0
        engine.dispose()
    finally:
        database_session.get_engine.cache_clear()
