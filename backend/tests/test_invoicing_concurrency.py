"""Concurrent invoice payments cannot exceed the locked outstanding balance."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from threading import Barrier

from fastapi import HTTPException
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker

from app.core.passwords import hash_password
from app.database.base import Base
from app.models.catalog import Product, UnitOfMeasure
from app.models.audit_log import AuditLog
from app.models.customer import Customer
from app.models.identity import User
from app.models.invoicing import CustomerInvoice, CustomerPayment
from app.models.sales import Quotation, SalesOrder
from app.services.invoicing import record_payment
from app.schemas.invoicing import PaymentCreate


def test_competing_payments_cannot_overpay_invoice(tmp_path) -> None:
    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'payments.sqlite'}",
        connect_args={"check_same_thread": False, "timeout": 15},
    )

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    with factory() as session, session.begin():
        actor = User(email="payment-concurrency@example.com", hashed_password=hash_password("test"))
        customer = Customer(name="Concurrency Invoice Customer")
        session.add_all([actor, customer])
        session.flush()
        # Invoice sales-order links are required; create the minimal retained source document.
        unit = UnitOfMeasure(code="EA", name="Each")
        session.add(unit)
        session.flush()
        product = Product(
            sku="PAY-CONCURRENT-1", name="Payment product", unit_id=unit.id,
            product_type="inventory", tracks_inventory=True,
        )
        session.add(product)
        session.flush()
        quotation = Quotation(
            quote_number="QUO-PAY-CONCURRENT", customer_id=customer.id,
            status="accepted", total_amount=Decimal("100.00"),
        )
        session.add(quotation)
        session.flush()
        order = SalesOrder(
            order_number="SO-PAY-CONCURRENT", quotation_id=quotation.id,
            customer_id=customer.id, status="completed", total_amount=Decimal("100.00"),
        )
        session.add(order)
        session.flush()
        invoice = CustomerInvoice(
            invoice_number="INV-CONCURRENT-1",
            sales_order_id=order.id,
            customer_id=customer.id,
            status="issued",
            invoice_date=date(2026, 12, 19),
            due_date=date(2027, 1, 19),
            total_amount=Decimal("100.00"),
            amount_paid=Decimal("0.00"),
        )
        session.add(invoice)
        session.flush()
        actor_id, invoice_id = actor.id, invoice.id

    barrier = Barrier(2)
    requests = [
        (Decimal("70.00"), "concurrent-payment-70"),
        (Decimal("50.00"), "concurrent-payment-50"),
    ]

    def record_one(request) -> int:
        amount, key = request
        with factory() as session:
            try:
                with session.begin():
                    actor = session.get(User, actor_id)
                    barrier.wait(timeout=5)
                    record_payment(
                        session,
                        actor=actor,
                        invoice_id=invoice_id,
                        payload=PaymentCreate(amount=amount, payment_date=date(2026, 12, 19)),
                        idempotency_key=key,
                    )
                return 201
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = sorted(executor.map(record_one, requests))
    assert statuses == [201, 409]

    with factory() as session:
        invoice = session.get(CustomerInvoice, invoice_id)
        assert invoice.amount_paid in {Decimal("50.00"), Decimal("70.00")}
        assert invoice.amount_paid < invoice.total_amount
        assert invoice.status == "partially_paid"
        assert session.scalar(
            select(func.count()).select_from(CustomerPayment).where(CustomerPayment.invoice_id == invoice_id)
        ) == 1
        audit_event = session.scalar(
            select(AuditLog).where(AuditLog.action == "payment.recorded")
        )
        assert audit_event is not None and audit_event.event_metadata == {}
    engine.dispose()
