"""Purchase-order workflow and goods-receipt APIs."""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.auth import require_permission
from app.database.session import get_db_session
from app.models.catalog import Product
from app.models.identity import User
from app.models.purchasing import (
    GoodsReceipt,
    PurchaseDocumentCounter,
    PurchaseOrder,
    PurchaseOrderLine,
)
from app.models.supplier import Supplier
from app.schemas.purchasing import (
    GoodsReceiptCreate,
    GoodsReceiptRead,
    PurchaseOrderCreate,
    PurchaseOrderLineInput,
    PurchaseOrderRead,
    PurchaseOrderStatus,
    PurchaseOrderUpdate,
)
from app.services.audit import record_audit_event
from app.services.notifications import format_pkr, notify_permission_holders
from app.services.purchasing import create_goods_receipt

purchase_orders_router = APIRouter()
goods_receipts_router = APIRouter()


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Purchase order not found.")


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _line_total(line: PurchaseOrderLineInput) -> Decimal:
    with localcontext() as context:
        context.prec = 40
        return (line.quantity_ordered * line.unit_cost).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )


def _total_amount(lines: list[Decimal]) -> Decimal:
    with localcontext() as context:
        context.prec = 40
        return sum(lines, Decimal("0.00"))


def _next_order_number(session: Session) -> str:
    counter = session.scalar(
        select(PurchaseDocumentCounter)
        .where(PurchaseDocumentCounter.document_type == "purchase_order")
        .with_for_update()
    )
    if counter is None:
        raise HTTPException(status_code=503, detail="Purchase-order numbering is not configured.")
    value = counter.next_value
    counter.next_value += 1
    return f"PO-{value:06d}"


def _validate_references(
    session: Session,
    supplier_id: UUID,
    product_ids: set[UUID],
) -> None:
    supplier = session.scalar(
        select(Supplier).where(Supplier.id == supplier_id).with_for_update()
    )
    if supplier is None or not supplier.is_active:
        raise HTTPException(status_code=422, detail="Supplier is not active or does not exist.")
    products = session.scalars(
        select(Product)
        .where(Product.id.in_(product_ids))
        .order_by(Product.id)
        .with_for_update()
    ).all()
    product_map = {product.id: product for product in products}
    if any(
        product_id not in product_map
        or not product_map[product_id].is_active
        or not product_map[product_id].tracks_inventory
        or product_map[product_id].product_type != "inventory"
        for product_id in product_ids
    ):
        raise HTTPException(
            status_code=422,
            detail="Every purchase product must be active and inventory-tracked.",
        )


def _new_lines(
    purchase_order_id: UUID,
    lines: list[PurchaseOrderLineInput],
) -> list[PurchaseOrderLine]:
    return [
        PurchaseOrderLine(
            purchase_order_id=purchase_order_id,
            line_number=index,
            product_id=line.product_id,
            quantity_ordered=line.quantity_ordered,
            quantity_received=Decimal("0.000"),
            unit_cost=line.unit_cost,
            line_total=_line_total(line),
        )
        for index, line in enumerate(lines, start=1)
    ]


def _audit(
    session: Session,
    actor: User,
    *,
    action: str,
    entity_type: str,
    entity_id: UUID,
    changed_fields: list[str],
) -> None:
    record_audit_event(
        session,
        actor_id=actor.id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        metadata={"changed_fields": changed_fields},
    )


def _locked_purchase_order(session: Session, purchase_order_id: UUID) -> PurchaseOrder:
    order = session.scalar(
        select(PurchaseOrder)
        .options(selectinload(PurchaseOrder.lines))
        .where(PurchaseOrder.id == purchase_order_id)
        .with_for_update()
    )
    if order is None:
        raise _not_found()
    return order


@purchase_orders_router.post("", response_model=PurchaseOrderRead, status_code=201)
def create_purchase_order(
    payload: PurchaseOrderCreate,
    administrator: User = Depends(require_permission("purchase_orders:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> PurchaseOrderRead:
    _validate_references(
        session, payload.supplier_id, {line.product_id for line in payload.lines}
    )
    total = _total_amount([_line_total(line) for line in payload.lines])
    order = PurchaseOrder(
        order_number=_next_order_number(session),
        supplier_id=payload.supplier_id,
        status="draft",
        order_date=payload.order_date,
        expected_date=payload.expected_date,
        notes=payload.notes,
        total_amount=total,
    )
    try:
        with session.begin_nested():
            session.add(order)
            session.flush()
            order.lines = _new_lines(order.id, payload.lines)
            session.flush()
    except IntegrityError as exc:
        raise _conflict("Purchase-order number or referenced record conflicts with existing data.") from exc
    _audit(
        session,
        administrator,
        action="purchase_order.created",
        entity_type="purchase_order",
        entity_id=order.id,
        changed_fields=["supplier_id", "order_date", "expected_date", "notes", "lines"],
    )
    return PurchaseOrderRead.model_validate(order)


@purchase_orders_router.get("", response_model=list[PurchaseOrderRead])
def list_purchase_orders(
    _principal=Depends(require_permission("purchase_orders:read")),
    session: Session = Depends(get_db_session, scope="function"),
    supplier_id: UUID | None = None,
    order_status: PurchaseOrderStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[PurchaseOrderRead]:
    statement = select(PurchaseOrder).options(selectinload(PurchaseOrder.lines))
    if supplier_id is not None:
        statement = statement.where(PurchaseOrder.supplier_id == supplier_id)
    if order_status is not None:
        statement = statement.where(PurchaseOrder.status == order_status)
    records = session.scalars(
        statement.order_by(PurchaseOrder.created_at.desc(), PurchaseOrder.order_number.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [PurchaseOrderRead.model_validate(order) for order in records]


@purchase_orders_router.get("/{purchase_order_id}", response_model=PurchaseOrderRead)
def get_purchase_order(
    purchase_order_id: UUID,
    _principal=Depends(require_permission("purchase_orders:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> PurchaseOrderRead:
    order = session.scalar(
        select(PurchaseOrder)
        .options(selectinload(PurchaseOrder.lines))
        .where(PurchaseOrder.id == purchase_order_id)
    )
    if order is None:
        raise _not_found()
    return PurchaseOrderRead.model_validate(order)


@purchase_orders_router.put("/{purchase_order_id}", response_model=PurchaseOrderRead)
def update_purchase_order(
    purchase_order_id: UUID,
    payload: PurchaseOrderUpdate,
    administrator: User = Depends(require_permission("purchase_orders:update")),
    session: Session = Depends(get_db_session, scope="function"),
) -> PurchaseOrderRead:
    order = _locked_purchase_order(session, purchase_order_id)
    if order.status != "draft":
        raise _conflict("Only draft purchase orders can be edited.")
    _validate_references(
        session, payload.supplier_id, {line.product_id for line in payload.lines}
    )
    old_lines = [
        (line.product_id, line.quantity_ordered, line.unit_cost) for line in order.lines
    ]
    new_line_values = [
        (line.product_id, line.quantity_ordered, line.unit_cost) for line in payload.lines
    ]
    changed_fields = [
        field
        for field, value in (
            ("supplier_id", payload.supplier_id),
            ("order_date", payload.order_date),
            ("expected_date", payload.expected_date),
            ("notes", payload.notes),
        )
        if getattr(order, field) != value
    ]
    if old_lines != new_line_values:
        changed_fields.append("lines")
    if changed_fields:
        replacement = _new_lines(order.id, payload.lines)
        order.total_amount = _total_amount([line.line_total for line in replacement])
        try:
            with session.begin_nested():
                order.supplier_id = payload.supplier_id
                order.order_date = payload.order_date
                order.expected_date = payload.expected_date
                order.notes = payload.notes
                order.lines.clear()
                session.flush()
                order.lines.extend(replacement)
                session.flush()
        except IntegrityError as exc:
            raise _conflict("Purchase-order update conflicts with existing data.") from exc
        _audit(
            session,
            administrator,
            action="purchase_order.updated",
            entity_type="purchase_order",
            entity_id=order.id,
            changed_fields=changed_fields,
        )
    return PurchaseOrderRead.model_validate(order)


@purchase_orders_router.post("/{purchase_order_id}/submit", response_model=PurchaseOrderRead)
def submit_purchase_order(
    purchase_order_id: UUID,
    administrator: User = Depends(require_permission("purchase_orders:submit")),
    session: Session = Depends(get_db_session, scope="function"),
) -> PurchaseOrderRead:
    order = _locked_purchase_order(session, purchase_order_id)
    if order.status != "draft":
        raise _conflict("Only draft purchase orders can be submitted.")
    if not order.lines:
        raise _conflict("A purchase order needs at least one line before submission.")
    _validate_references(session, order.supplier_id, {line.product_id for line in order.lines})
    order.status = "submitted"
    order.submitted_at = datetime.now(timezone.utc)
    session.flush()
    notify_permission_holders(
        session,
        "purchase_orders:approve",
        category="purchasing",
        title=f"{order.order_number} is awaiting approval",
        body=f"Submitted purchase order totalling {format_pkr(order.total_amount)}.",
        link="/purchases?tab=orders",
        exclude_user_id=administrator.id,
    )
    _audit(
        session,
        administrator,
        action="purchase_order.status_changed",
        entity_type="purchase_order",
        entity_id=order.id,
        changed_fields=["status"],
    )
    return PurchaseOrderRead.model_validate(order)


@purchase_orders_router.post("/{purchase_order_id}/approve", response_model=PurchaseOrderRead)
def approve_purchase_order(
    purchase_order_id: UUID,
    administrator: User = Depends(require_permission("purchase_orders:approve")),
    session: Session = Depends(get_db_session, scope="function"),
) -> PurchaseOrderRead:
    order = _locked_purchase_order(session, purchase_order_id)
    if order.status != "submitted":
        raise _conflict("Only submitted purchase orders can be approved.")
    _validate_references(session, order.supplier_id, {line.product_id for line in order.lines})
    order.status = "approved"
    order.approved_at = datetime.now(timezone.utc)
    session.flush()
    _audit(
        session,
        administrator,
        action="purchase_order.status_changed",
        entity_type="purchase_order",
        entity_id=order.id,
        changed_fields=["status"],
    )
    return PurchaseOrderRead.model_validate(order)


@purchase_orders_router.post("/{purchase_order_id}/cancel", response_model=PurchaseOrderRead)
def cancel_purchase_order(
    purchase_order_id: UUID,
    administrator: User = Depends(require_permission("purchase_orders:cancel")),
    session: Session = Depends(get_db_session, scope="function"),
) -> PurchaseOrderRead:
    order = _locked_purchase_order(session, purchase_order_id)
    if order.status == "cancelled":
        return PurchaseOrderRead.model_validate(order)
    if order.status == "received":
        raise _conflict("A fully received purchase order cannot be cancelled.")
    if order.status not in {"draft", "submitted", "approved", "partially_received"}:
        raise _conflict("Purchase-order status transition is not allowed.")
    order.status = "cancelled"
    order.cancelled_at = datetime.now(timezone.utc)
    session.flush()
    _audit(
        session,
        administrator,
        action="purchase_order.status_changed",
        entity_type="purchase_order",
        entity_id=order.id,
        changed_fields=["status"],
    )
    return PurchaseOrderRead.model_validate(order)


@purchase_orders_router.post(
    "/{purchase_order_id}/receipts",
    response_model=GoodsReceiptRead,
    status_code=201,
    responses={
        200: {
            "model": GoodsReceiptRead,
            "description": "Idempotent replay; returns the original goods receipt.",
        }
    },
)
def receive_goods(
    purchase_order_id: UUID,
    payload: GoodsReceiptCreate,
    response: Response,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=128),
    administrator: User = Depends(require_permission("goods_receipts:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> GoodsReceiptRead:
    normalized_key = idempotency_key.strip()
    if not normalized_key:
        raise HTTPException(status_code=422, detail="Idempotency-Key cannot be blank.")
    receipt, replay = create_goods_receipt(
        session,
        actor=administrator,
        purchase_order_id=purchase_order_id,
        idempotency_key=normalized_key,
        payload=payload,
    )
    if replay:
        response.status_code = status.HTTP_200_OK
    else:
        order = session.get(PurchaseOrder, purchase_order_id)
        notify_permission_holders(
            session,
            "supplier_bills:create",
            category="purchasing",
            title=f"Goods received for {order.order_number}",
            body=f"Receipt {receipt.receipt_number} was posted to inventory and can now be billed.",
            link="/accounting?tab=bills",
            exclude_user_id=administrator.id,
        )
    return GoodsReceiptRead.model_validate(receipt)


@goods_receipts_router.get("", response_model=list[GoodsReceiptRead])
def list_goods_receipts(
    _principal=Depends(require_permission("goods_receipts:read")),
    session: Session = Depends(get_db_session, scope="function"),
    purchase_order_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[GoodsReceiptRead]:
    statement = select(GoodsReceipt).options(selectinload(GoodsReceipt.lines))
    if purchase_order_id is not None:
        statement = statement.where(GoodsReceipt.purchase_order_id == purchase_order_id)
    receipts = session.scalars(
        statement.order_by(GoodsReceipt.received_at.desc(), GoodsReceipt.receipt_number.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [GoodsReceiptRead.model_validate(receipt) for receipt in receipts]


@goods_receipts_router.get("/{receipt_id}", response_model=GoodsReceiptRead)
def get_goods_receipt(
    receipt_id: UUID,
    _principal=Depends(require_permission("goods_receipts:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> GoodsReceiptRead:
    receipt = session.scalar(
        select(GoodsReceipt)
        .options(selectinload(GoodsReceipt.lines))
        .where(GoodsReceipt.id == receipt_id)
    )
    if receipt is None:
        raise HTTPException(status_code=404, detail="Goods receipt not found.")
    return GoodsReceiptRead.model_validate(receipt)
