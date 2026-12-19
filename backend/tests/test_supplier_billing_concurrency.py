"""Concurrent supplier payments cannot exceed an issued bill's balance."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from threading import Barrier

from fastapi import HTTPException
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker

from app.core.passwords import hash_password
from app.database.base import Base
from app.models.audit_log import AuditLog
from app.models.identity import User
from app.models.supplier import Supplier
from app.models.supplier_billing import SupplierBill, SupplierBillLine, SupplierPayment
from app.schemas.supplier_billing import SupplierPaymentCreate
from app.services.supplier_billing import record_supplier_payment


def test_competing_payments_cannot_overpay_supplier_bill(tmp_path) -> None:
    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'supplier-payments.sqlite'}",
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
        actor = User(email="supplier-payment-race@example.com", hashed_password=hash_password("test"))
        supplier = Supplier(name="Supplier Payment Race")
        session.add_all([actor, supplier])
        session.flush()
        bill = SupplierBill(
            bill_number="SB-RACE-001",
            supplier_id=supplier.id,
            status="issued",
            bill_date=date(2026, 12, 19),
            due_date=date(2027, 1, 19),
            total_amount=Decimal("100.00"),
            amount_paid=Decimal("0.00"),
        )
        session.add(bill)
        session.flush()
        session.add(
            SupplierBillLine(
                bill_id=bill.id,
                line_number=1,
                description="Concurrent bill line",
                quantity=Decimal("1.000"),
                unit_price=Decimal("100.00"),
                line_total=Decimal("100.00"),
            )
        )
        actor_id, bill_id = actor.id, bill.id

    barrier = Barrier(2)
    requests = [
        (Decimal("70.00"), "supplier-payment-race-70"),
        (Decimal("50.00"), "supplier-payment-race-50"),
    ]

    def record_one(request) -> int:
        amount, key = request
        with factory() as session:
            try:
                with session.begin():
                    actor = session.get(User, actor_id)
                    barrier.wait(timeout=5)
                    record_supplier_payment(
                        session,
                        actor=actor,
                        bill_id=bill_id,
                        payload=SupplierPaymentCreate(
                            amount=amount, payment_date=date(2026, 12, 19)
                        ),
                        idempotency_key=key,
                    )
                return 201
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = sorted(executor.map(record_one, requests))
    assert statuses == [201, 409]

    with factory() as session:
        bill = session.get(SupplierBill, bill_id)
        assert bill.amount_paid in {Decimal("50.00"), Decimal("70.00")}
        assert bill.amount_paid < bill.total_amount
        assert bill.status == "partially_paid"
        assert session.scalar(
            select(func.count()).select_from(SupplierPayment).where(SupplierPayment.bill_id == bill_id)
        ) == 1
        audit_event = session.scalar(
            select(AuditLog).where(AuditLog.action == "supplier_payment.recorded")
        )
        assert audit_event is not None
        assert audit_event.event_metadata == {}
    engine.dispose()
