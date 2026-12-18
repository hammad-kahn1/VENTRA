"""Concurrent fulfilment and reversal serialize to one stock movement each."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app.core.passwords import hash_password
from app.database.base import Base
from app.models.audit_log import AuditLog
from app.models.catalog import Product, UnitOfMeasure
from app.models.customer import Customer
from app.models.identity import User
from app.models.inventory import InventoryBalance, InventoryTransaction
from app.models.sales import Quotation, SalesOrder, SalesOrderLine
from app.services.sales_fulfillment import cancel_sales_order, fulfil_sales_order


def test_competing_fulfil_and_cancel_requests_move_stock_once(tmp_path) -> None:
    database_path = tmp_path / "fulfilment.sqlite"
    engine = create_engine(
        f"sqlite+pysqlite:///{database_path}",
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
        actor = User(email="concurrent-admin@example.com", hashed_password=hash_password("test"))
        customer = Customer(name="Concurrency Customer")
        unit = UnitOfMeasure(code="EA", name="Each")
        session.add_all([actor, customer, unit])
        session.flush()
        product = Product(
            sku="CONCURRENT-001",
            name="Concurrent tracked product",
            unit_id=unit.id,
            product_type="inventory",
            tracks_inventory=True,
        )
        session.add(product)
        session.flush()
        quotation = Quotation(
            quote_number="QUO-CONCURRENT",
            customer_id=customer.id,
            status="accepted",
            total_amount=Decimal("12.00"),
        )
        session.add(quotation)
        session.flush()
        order = SalesOrder(
            order_number="SO-CONCURRENT",
            quotation_id=quotation.id,
            customer_id=customer.id,
            status="confirmed",
            total_amount=Decimal("12.00"),
        )
        session.add(order)
        session.flush()
        competing_quote = Quotation(
            quote_number="QUO-COMPETING",
            customer_id=customer.id,
            status="accepted",
            total_amount=Decimal("12.00"),
        )
        session.add(competing_quote)
        session.flush()
        competing_order = SalesOrder(
            order_number="SO-COMPETING",
            quotation_id=competing_quote.id,
            customer_id=customer.id,
            status="confirmed",
            total_amount=Decimal("12.00"),
        )
        session.add(competing_order)
        session.flush()
        session.add_all(
            [
                SalesOrderLine(
                    sales_order_id=order.id,
                    line_number=1,
                    product_id=product.id,
                    quantity=Decimal("6.000"),
                    unit_price=Decimal("2.00"),
                    line_total=Decimal("12.00"),
                ),
                InventoryBalance(product_id=product.id, quantity=Decimal("10.000")),
                SalesOrderLine(
                    sales_order_id=competing_order.id,
                    line_number=1,
                    product_id=product.id,
                    quantity=Decimal("6.000"),
                    unit_price=Decimal("2.00"),
                    line_total=Decimal("12.00"),
                ),
            ]
        )
        actor_id, order_id, competing_order_id, product_id = (
            actor.id, order.id, competing_order.id, product.id
        )

    def compete(operation, order_ids: list) -> list[tuple[int, object]]:
        barrier = Barrier(2)

        def invoke(sales_order_id) -> tuple[int, object]:
            with factory() as session:
                try:
                    with session.begin():
                        actor = session.get(User, actor_id)
                        barrier.wait(timeout=5)
                        operation(session, actor, sales_order_id)
                    return 200, sales_order_id
                except HTTPException as exc:
                    return exc.status_code, sales_order_id

        with ThreadPoolExecutor(max_workers=2) as executor:
            return list(executor.map(invoke, order_ids))

    fulfil_results = compete(
        lambda session, actor, sales_order_id: fulfil_sales_order(
            session, actor=actor, sales_order_id=sales_order_id
        ),
        [order_id, competing_order_id],
    )
    assert sorted(code for code, _ in fulfil_results) == [200, 409]
    fulfilled_order_id = next(order_id for code, order_id in fulfil_results if code == 200)
    cancel_results = compete(
        lambda session, actor, sales_order_id: cancel_sales_order(
            session, actor=actor, sales_order_id=sales_order_id
        ),
        [fulfilled_order_id, fulfilled_order_id],
    )
    assert sorted(code for code, _ in cancel_results) == [200, 409]

    with factory() as session:
        assert session.get(SalesOrder, fulfilled_order_id).status == "cancelled"
        remaining_order_id = competing_order_id if fulfilled_order_id == order_id else order_id
        assert session.get(SalesOrder, remaining_order_id).status == "confirmed"
        assert session.get(InventoryBalance, product_id).quantity == Decimal("10.000")
        movements = session.scalars(
            select(InventoryTransaction).where(
                InventoryTransaction.sales_order_id == fulfilled_order_id
            )
        ).all()
        assert len(movements) == 2
        assert {movement.transaction_type for movement in movements} == {"stock_out", "stock_in"}
        assert session.scalar(
            select(AuditLog.action).where(
                AuditLog.action == "sales_order.fulfilled",
                AuditLog.entity_id == str(fulfilled_order_id),
            )
        ) == "sales_order.fulfilled"
        assert session.scalar(
            select(AuditLog.action).where(
                AuditLog.action == "sales_order.cancelled",
                AuditLog.entity_id == str(fulfilled_order_id),
            )
        ) == "sales_order.cancelled"
    engine.dispose()
