"""Authenticated inventory reads and permission-controlled stock movements."""

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.auth import get_current_principal, require_permission
from app.database.session import get_db_session
from app.models.catalog import Product
from app.models.identity import User
from app.models.inventory import InventoryBalance, InventoryTransaction
from app.schemas.inventory import (
    InventoryBalanceRead,
    InventoryMovementCreate,
    InventoryTransactionRead,
)
from app.services.audit import record_audit_event

router = APIRouter()


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Inventory record not found.")


def _balance_view(session: Session, product_id: UUID) -> InventoryBalanceRead | None:
    row = session.execute(
        select(InventoryBalance, Product.sku, Product.name)
        .join(Product, Product.id == InventoryBalance.product_id)
        .where(Product.id == product_id, Product.tracks_inventory.is_(True))
    ).one_or_none()
    if row is None:
        return None
    balance, sku, product_name = row
    return InventoryBalanceRead(
        product_id=balance.product_id,
        sku=sku,
        product_name=product_name,
        quantity=balance.quantity,
        updated_at=balance.updated_at,
    )


@router.get("/balances", response_model=list[InventoryBalanceRead])
def list_inventory_balances(
    _principal=Depends(get_current_principal),
    session: Session = Depends(get_db_session),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[InventoryBalanceRead]:
    rows = session.execute(
        select(InventoryBalance, Product.sku, Product.name)
        .join(Product, Product.id == InventoryBalance.product_id)
        .where(Product.tracks_inventory.is_(True))
        .order_by(Product.sku)
        .limit(limit)
        .offset(offset)
    ).all()
    return [
        InventoryBalanceRead(
            product_id=balance.product_id,
            sku=sku,
            product_name=product_name,
            quantity=balance.quantity,
            updated_at=balance.updated_at,
        )
        for balance, sku, product_name in rows
    ]


@router.get("/balances/{product_id}", response_model=InventoryBalanceRead)
def get_inventory_balance(
    product_id: UUID,
    _principal=Depends(get_current_principal),
    session: Session = Depends(get_db_session),
) -> InventoryBalanceRead:
    balance = _balance_view(session, product_id)
    if balance is None:
        raise _not_found()
    return balance


def _post_movement(
    session: Session,
    actor: User,
    payload: InventoryMovementCreate,
    transaction_type: Literal["stock_in", "stock_out"],
) -> InventoryTransactionRead:
    # Product-row locking serializes movements with each other and with changes to
    # the product's inventory-tracking flag. The balance update is also conditional
    # so stock-out cannot take the balance below zero on databases without row locks.
    product = session.scalar(
        select(Product)
        .where(Product.id == payload.product_id)
        .with_for_update()
    )
    if product is None:
        raise _not_found()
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

    values: dict[str, object]
    conditions = [InventoryBalance.product_id == product.id]
    if transaction_type == "stock_in":
        values = {
            "quantity": InventoryBalance.quantity + payload.quantity,
            "updated_at": func.now(),
        }
    else:
        conditions.append(InventoryBalance.quantity >= payload.quantity)
        values = {
            "quantity": InventoryBalance.quantity - payload.quantity,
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
        transaction_type=transaction_type,
        quantity=payload.quantity,
        transaction_date=payload.transaction_date or datetime.now(timezone.utc),
        reference=payload.reference,
        notes=payload.notes,
    )
    session.add(transaction)
    session.flush()

    # Reference, notes, and quantity remain in the inventory ledger only. Audit
    # metadata is empty to prevent free-form text or operational details leaking.
    record_audit_event(
        session,
        actor_id=actor.id,
        action=f"inventory.{transaction_type}",
        entity_type="inventory_transaction",
        entity_id=transaction.id,
    )
    return InventoryTransactionRead.model_validate(transaction)


@router.post(
    "/stock-in",
    response_model=InventoryTransactionRead,
    status_code=status.HTTP_201_CREATED,
)
def stock_in(
    payload: InventoryMovementCreate,
    administrator: User = Depends(require_permission("inventory:stock_in")),
    session: Session = Depends(get_db_session),
) -> InventoryTransactionRead:
    return _post_movement(session, administrator, payload, "stock_in")


@router.post(
    "/stock-out",
    response_model=InventoryTransactionRead,
    status_code=status.HTTP_201_CREATED,
)
def stock_out(
    payload: InventoryMovementCreate,
    administrator: User = Depends(require_permission("inventory:stock_out")),
    session: Session = Depends(get_db_session),
) -> InventoryTransactionRead:
    return _post_movement(session, administrator, payload, "stock_out")


@router.get("/transactions", response_model=list[InventoryTransactionRead])
def list_inventory_transactions(
    _principal=Depends(get_current_principal),
    session: Session = Depends(get_db_session),
    product_id: UUID | None = None,
    transaction_type: Literal["stock_in", "stock_out"] | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[InventoryTransactionRead]:
    statement = select(InventoryTransaction)
    if product_id is not None:
        statement = statement.where(InventoryTransaction.product_id == product_id)
    if transaction_type is not None:
        statement = statement.where(InventoryTransaction.transaction_type == transaction_type)
    statement = statement.order_by(
        InventoryTransaction.transaction_date.desc(),
        InventoryTransaction.created_at.desc(),
        InventoryTransaction.id.desc(),
    ).limit(limit).offset(offset)
    records = session.scalars(statement).all()
    return [InventoryTransactionRead.model_validate(record) for record in records]


@router.get("/transactions/{transaction_id}", response_model=InventoryTransactionRead)
def get_inventory_transaction(
    transaction_id: UUID,
    _principal=Depends(get_current_principal),
    session: Session = Depends(get_db_session),
) -> InventoryTransactionRead:
    record = session.get(InventoryTransaction, transaction_id)
    if record is None:
        raise _not_found()
    return InventoryTransactionRead.model_validate(record)
