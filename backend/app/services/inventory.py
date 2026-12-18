"""Transactional inventory movement primitives shared by inventory and purchasing."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.catalog import Product
from app.models.identity import User
from app.models.inventory import InventoryBalance, InventoryTransaction
from app.services.audit import record_audit_event


def post_stock_movement(
    session: Session,
    *,
    actor: User,
    product_id: UUID,
    quantity: Decimal,
    transaction_type: Literal["stock_in", "stock_out"],
    transaction_date: datetime | None = None,
    reference: str | None = None,
    notes: str | None = None,
    sales_order_id: UUID | None = None,
) -> InventoryTransaction:
    """Update one tracked balance and append its immutable inventory ledger row.

    Callers own the surrounding request transaction. A failure after the balance
    update therefore rolls back both the balance and the ledger record.
    """
    product = session.scalar(
        select(Product).where(Product.id == product_id).with_for_update()
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Inventory record not found.")
    if not product.tracks_inventory or product.product_type != "inventory":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Product is not configured for inventory tracking.",
        )

    balance = session.get(InventoryBalance, product.id)
    if balance is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Inventory balance is not initialized for this product.",
        )

    conditions = [InventoryBalance.product_id == product.id]
    if transaction_type == "stock_in":
        values: dict[str, object] = {
            "quantity": InventoryBalance.quantity + quantity,
            "updated_at": func.now(),
        }
    else:
        conditions.append(InventoryBalance.quantity >= quantity)
        values = {
            "quantity": InventoryBalance.quantity - quantity,
            "updated_at": func.now(),
        }

    new_quantity = session.execute(
        update(InventoryBalance)
        .where(*conditions)
        .values(**values)
        .returning(InventoryBalance.quantity)
        .execution_options(synchronize_session=False)
    ).scalar_one_or_none()
    if new_quantity is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Insufficient inventory for this stock-out.",
        )

    transaction = InventoryTransaction(
        product_id=product.id,
        actor_id=actor.id,
        sales_order_id=sales_order_id,
        transaction_type=transaction_type,
        quantity=quantity,
        transaction_date=transaction_date or datetime.now(timezone.utc),
        reference=reference,
        notes=notes,
    )
    session.add(transaction)
    session.flush()
    record_audit_event(
        session,
        actor_id=actor.id,
        action=f"inventory.{transaction_type}",
        entity_type="inventory_transaction",
        entity_id=transaction.id,
    )
    return transaction
