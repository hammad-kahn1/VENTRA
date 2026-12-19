"""Transactional sales-order fulfilment and cancellation with inventory posting."""

from collections import defaultdict
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.models.catalog import Product
from app.models.identity import User
from app.models.inventory import InventoryTransaction
from app.models.invoicing import CustomerInvoice
from app.models.sales import SalesOrder
from app.services.audit import record_audit_event
from app.services.inventory import post_stock_movement


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=409, detail=detail)


def _lock_order(session: Session, sales_order_id: UUID) -> SalesOrder:
    """Take a write lock before inspecting status and line items.

    The UPDATE is also a compare-and-write lock for SQLite, where SELECT FOR
    UPDATE is ignored. PostgreSQL serializes competing requests on this row.
    """
    locked_id = session.execute(
        update(SalesOrder)
        .where(SalesOrder.id == sales_order_id)
        .values(updated_at=func.now())
        .returning(SalesOrder.id)
    ).scalar_one_or_none()
    if locked_id is None:
        raise HTTPException(status_code=404, detail="Sales order not found.")
    order = session.scalar(
        select(SalesOrder)
        .options(selectinload(SalesOrder.lines))
        .where(SalesOrder.id == sales_order_id)
        .with_for_update()
    )
    assert order is not None
    return order


def _tracked_product_ids(session: Session, product_ids: set[UUID]) -> set[UUID]:
    if not product_ids:
        return set()
    products = session.scalars(
        select(Product)
        .where(Product.id.in_(product_ids))
        .order_by(Product.id)
        .with_for_update()
    ).all()
    return {
        product.id
        for product in products
        if product.product_type == "inventory" and product.tracks_inventory
    }


def fulfil_sales_order(
    session: Session, *, actor: User, sales_order_id: UUID
) -> SalesOrder:
    """Deduct tracked stock once and complete the order atomically."""
    order = _lock_order(session, sales_order_id)
    if order.status != "confirmed":
        if order.status == "completed":
            raise _conflict("Sales order has already been fulfilled.")
        raise _conflict("Only confirmed sales orders can be fulfilled.")

    quantities: dict[UUID, Decimal] = defaultdict(lambda: Decimal("0"))
    for line in order.lines:
        quantities[line.product_id] += line.quantity
    tracked_ids = _tracked_product_ids(session, set(quantities))

    # Stable product ordering avoids lock-order inversions between multi-line
    # orders. The balance UPDATE in post_stock_movement is an atomic >= check.
    for product_id in sorted(tracked_ids, key=str):
        post_stock_movement(
            session,
            actor=actor,
            product_id=product_id,
            quantity=quantities[product_id],
            transaction_type="stock_out",
            reference=order.order_number,
            sales_order_id=order.id,
        )

    order.status = "completed"
    session.flush()
    record_audit_event(
        session,
        actor_id=actor.id,
        action="sales_order.fulfilled",
        entity_type="sales_order",
        entity_id=order.id,
        metadata={"changed_fields": ["status", "inventory"]},
    )
    return order


def cancel_sales_order(
    session: Session, *, actor: User, sales_order_id: UUID
) -> SalesOrder:
    """Cancel an open order or reverse its one-time fulfilment stock-outs."""
    order = _lock_order(session, sales_order_id)
    if order.status == "cancelled":
        raise _conflict("Sales order has already been cancelled.")
    if order.status not in {"pending", "confirmed", "completed"}:
        raise _conflict("Sales order cannot be cancelled from its current status.")
    # Invoice generation locks the same order row, so this check cannot race it.
    active_invoice = session.scalar(
        select(CustomerInvoice.id).where(
            CustomerInvoice.sales_order_id == order.id,
            CustomerInvoice.status != "cancelled",
        )
    )
    if active_invoice is not None:
        raise _conflict("Cancel the sales order's invoice before cancelling the order.")

    reversed_inventory = False
    if order.status == "completed":
        stock_outs = session.scalars(
            select(InventoryTransaction)
            .where(
                InventoryTransaction.sales_order_id == order.id,
                InventoryTransaction.transaction_type == "stock_out",
            )
            .order_by(InventoryTransaction.product_id)
            .with_for_update()
        ).all()
        # Completed orders from before fulfilment integration have no linked
        # movements. Their historical completion did not deduct stock, so do
        # not manufacture a reversal for them.
        for transaction in stock_outs:
            post_stock_movement(
                session,
                actor=actor,
                product_id=transaction.product_id,
                quantity=transaction.quantity,
                transaction_type="stock_in",
                reference=order.order_number,
                notes="Reversal of fulfilled sales order",
                sales_order_id=order.id,
            )
            reversed_inventory = True

    order.status = "cancelled"
    session.flush()
    record_audit_event(
        session,
        actor_id=actor.id,
        action="sales_order.cancelled",
        entity_type="sales_order",
        entity_id=order.id,
        metadata={
            "changed_fields": ["status", "inventory"] if reversed_inventory else ["status"]
        },
    )
    return order
