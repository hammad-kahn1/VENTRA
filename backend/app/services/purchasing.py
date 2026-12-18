"""Transactional receipt processing for purchase orders."""

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.catalog import Product
from app.models.identity import User
from app.models.inventory import InventoryTransaction
from app.models.purchasing import (
    GoodsReceipt,
    GoodsReceiptLine,
    PurchaseDocumentCounter,
    PurchaseOrder,
    PurchaseOrderLine,
)
from app.schemas.purchasing import GoodsReceiptCreate
from app.services.audit import record_audit_event
from app.services.inventory import post_stock_movement


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=409, detail=detail)


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Purchase order not found.")


def _canonical_decimal(value: Decimal) -> str:
    return format(value.normalize(), "f")


def receipt_fingerprint(purchase_order_id: UUID, payload: GoodsReceiptCreate) -> str:
    """Hash normalized receipt inputs for safe idempotent retries."""
    normalized = {
        "purchase_order_id": str(purchase_order_id),
        "received_at": payload.received_at.isoformat() if payload.received_at else None,
        "reference": payload.reference,
        "notes": payload.notes,
        "lines": sorted(
            [
                {
                    "purchase_order_line_id": str(line.purchase_order_line_id),
                    "quantity": _canonical_decimal(line.quantity),
                }
                for line in payload.lines
            ],
            key=lambda item: item["purchase_order_line_id"],
        ),
    }
    serialized = json.dumps(normalized, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _existing_receipt(
    session: Session,
    idempotency_key: str,
    purchase_order_id: UUID,
    fingerprint: str,
) -> GoodsReceipt | None:
    receipt = session.scalar(
        select(GoodsReceipt)
        .options(selectinload(GoodsReceipt.lines))
        .where(GoodsReceipt.idempotency_key == idempotency_key)
    )
    if receipt is None:
        return None
    if (
        receipt.purchase_order_id != purchase_order_id
        or receipt.request_fingerprint != fingerprint
    ):
        raise _conflict("Idempotency key was already used for a different receipt payload.")
    return receipt


def _next_receipt_number(session: Session) -> str:
    counter = session.scalar(
        select(PurchaseDocumentCounter)
        .where(PurchaseDocumentCounter.document_type == "goods_receipt")
        .with_for_update()
    )
    if counter is None:
        raise HTTPException(status_code=503, detail="Goods-receipt numbering is not configured.")
    value = counter.next_value
    counter.next_value += 1
    return f"GR-{value:06d}"


def create_goods_receipt(
    session: Session,
    *,
    actor: User,
    purchase_order_id: UUID,
    idempotency_key: str,
    payload: GoodsReceiptCreate,
) -> tuple[GoodsReceipt, bool]:
    """Receive goods and post inventory in one transaction.

    Returns the receipt and whether the request was an idempotent replay. The
    caller's request-scoped transaction commits all receipt, ledger, balance,
    order-line, status, and audit changes together.
    """
    fingerprint = receipt_fingerprint(purchase_order_id, payload)

    # A write lock serializes receipts for the same order. FOR UPDATE provides
    # row locking on PostgreSQL; the timestamp update also makes SQLite tests
    # serialize writers, where SELECT FOR UPDATE is ignored.
    locked_order_id = session.execute(
        update(PurchaseOrder)
        .where(PurchaseOrder.id == purchase_order_id)
        .values(updated_at=func.now())
        .returning(PurchaseOrder.id)
    ).scalar_one_or_none()
    if locked_order_id is None:
        raise _not_found()

    order = session.scalar(
        select(PurchaseOrder)
        .options(selectinload(PurchaseOrder.lines))
        .where(PurchaseOrder.id == purchase_order_id)
        .with_for_update()
    )
    existing = _existing_receipt(session, idempotency_key, purchase_order_id, fingerprint)
    if existing is not None:
        return existing, True
    if order.status not in {"approved", "partially_received"}:
        raise _conflict("Goods can only be received against an approved open order.")

    requested_ids = {line.purchase_order_line_id for line in payload.lines}
    order_lines = session.scalars(
        select(PurchaseOrderLine)
        .where(
            PurchaseOrderLine.purchase_order_id == order.id,
            PurchaseOrderLine.id.in_(requested_ids),
        )
        .order_by(PurchaseOrderLine.product_id, PurchaseOrderLine.id)
        .with_for_update()
    ).all()
    line_map = {line.id: line for line in order_lines}
    if len(line_map) != len(requested_ids):
        raise HTTPException(status_code=422, detail="Receipt lines must belong to this purchase order.")

    products = session.scalars(
        select(Product)
        .where(Product.id.in_({line.product_id for line in order_lines}))
        .order_by(Product.id)
        .with_for_update()
    ).all()
    product_map = {product.id: product for product in products}
    if any(
        line.product_id not in product_map
        or not product_map[line.product_id].tracks_inventory
        or product_map[line.product_id].product_type != "inventory"
        for line in order_lines
    ):
        raise HTTPException(
            status_code=409,
            detail="A purchase-order product is no longer configured for inventory tracking.",
        )

    # Reserve the idempotency key and allocate the receipt number under a
    # savepoint. A concurrent unique-key loser rolls back only this savepoint,
    # then reads and returns the winner's receipt if the payload matches.
    receipt: GoodsReceipt | None = None
    try:
        with session.begin_nested():
            receipt = GoodsReceipt(
                receipt_number=_next_receipt_number(session),
                purchase_order_id=order.id,
                idempotency_key=idempotency_key,
                request_fingerprint=fingerprint,
                actor_id=actor.id,
                received_at=(
                    payload.received_at
                    or datetime.now(timezone.utc)
                ),
                reference=payload.reference,
                notes=payload.notes,
            )
            session.add(receipt)
            session.flush()
    except IntegrityError:
        replay = _existing_receipt(session, idempotency_key, purchase_order_id, fingerprint)
        if replay is not None:
            return replay, True
        raise _conflict("Receipt number or idempotency key conflicts with existing data.")

    assert receipt is not None
    order_status_before = order.status
    payload_lines = {line.purchase_order_line_id: line for line in payload.lines}
    for order_line in order_lines:
        requested = payload_lines[order_line.id].quantity
        new_received = session.execute(
            update(PurchaseOrderLine)
            .where(
                PurchaseOrderLine.id == order_line.id,
                PurchaseOrderLine.quantity_received + requested
                <= PurchaseOrderLine.quantity_ordered,
            )
            .values(quantity_received=PurchaseOrderLine.quantity_received + requested)
            .returning(PurchaseOrderLine.quantity_received)
            .execution_options(synchronize_session=False)
        ).scalar_one_or_none()
        if new_received is None:
            raise _conflict("Receipt quantity exceeds the remaining quantity on the order.")
        order_line.quantity_received = new_received

        inventory_transaction = post_stock_movement(
            session,
            actor=actor,
            product_id=order_line.product_id,
            quantity=requested,
            transaction_type="stock_in",
            transaction_date=receipt.received_at,
            reference=receipt.receipt_number,
            notes=None,
        )
        assert isinstance(inventory_transaction, InventoryTransaction)
        receipt.lines.append(
            GoodsReceiptLine(
                purchase_order_id=order.id,
                purchase_order_line_id=order_line.id,
                inventory_transaction_id=inventory_transaction.id,
                quantity=requested,
            )
        )

    totals = session.execute(
        select(
            func.sum(PurchaseOrderLine.quantity_ordered),
            func.sum(PurchaseOrderLine.quantity_received),
        ).where(PurchaseOrderLine.purchase_order_id == order.id)
    ).one()
    quantity_ordered = totals[0] or Decimal("0")
    quantity_received = totals[1] or Decimal("0")
    order.status = "received" if quantity_received >= quantity_ordered else "partially_received"
    session.flush()

    if order.status != order_status_before:
        record_audit_event(
            session,
            actor_id=actor.id,
            action="purchase_order.status_changed",
            entity_type="purchase_order",
            entity_id=order.id,
            metadata={"changed_fields": ["status"]},
        )
    record_audit_event(
        session,
        actor_id=actor.id,
        action="goods_receipt.created",
        entity_type="goods_receipt",
        entity_id=receipt.id,
        metadata={"changed_fields": ["purchase_order_id", "received_at", "reference", "receipt_lines"]},
    )
    return receipt, False
