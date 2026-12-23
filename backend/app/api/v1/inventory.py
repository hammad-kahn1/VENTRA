"""Authenticated inventory reads and permission-controlled stock movements."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import require_permission
from app.database.session import get_db_session
from app.models.catalog import Product
from app.models.identity import User
from app.models.inventory import InventoryBalance, InventoryTransaction
from app.schemas.inventory import (
    InventoryBalanceRead,
    InventoryMovementCreate,
    InventoryTransactionRead,
)
from app.services.inventory import post_stock_movement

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
    _principal=Depends(require_permission("inventory:read")),
    session: Session = Depends(get_db_session, scope="function"),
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
    _principal=Depends(require_permission("inventory:read")),
    session: Session = Depends(get_db_session, scope="function"),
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
    transaction = post_stock_movement(
        session,
        actor=actor,
        product_id=payload.product_id,
        quantity=payload.quantity,
        transaction_type=transaction_type,
        transaction_date=payload.transaction_date,
        reference=payload.reference,
        notes=payload.notes,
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
    session: Session = Depends(get_db_session, scope="function"),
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
    session: Session = Depends(get_db_session, scope="function"),
) -> InventoryTransactionRead:
    return _post_movement(session, administrator, payload, "stock_out")


@router.get("/transactions", response_model=list[InventoryTransactionRead])
def list_inventory_transactions(
    _principal=Depends(require_permission("inventory:read")),
    session: Session = Depends(get_db_session, scope="function"),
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
    _principal=Depends(require_permission("inventory:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> InventoryTransactionRead:
    record = session.get(InventoryTransaction, transaction_id)
    if record is None:
        raise _not_found()
    return InventoryTransactionRead.model_validate(record)
