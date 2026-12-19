"""Transactional supplier bill creation, state changes, and outgoing payments."""

import hashlib
import json
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.identity import User
from app.models.purchasing import GoodsReceipt, PurchaseOrder
from app.models.supplier import Supplier
from app.models.supplier_billing import (
    SupplierBill,
    SupplierBillCounter,
    SupplierBillLine,
    SupplierPayment,
)
from app.schemas.supplier_billing import SupplierBillCreate, SupplierBillRead, SupplierPaymentCreate
from app.services.audit import record_audit_event

_KEY_FORMAT = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=409, detail=detail)


def _money_total(quantity: Decimal, unit_price: Decimal) -> Decimal:
    with localcontext() as context:
        context.prec = 40
        return (quantity * unit_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _lock_bill(session: Session, bill_id: UUID) -> SupplierBill:
    locked_id = session.execute(
        update(SupplierBill)
        .where(SupplierBill.id == bill_id)
        .values(updated_at=func.now())
        .returning(SupplierBill.id)
    ).scalar_one_or_none()
    if locked_id is None:
        raise HTTPException(status_code=404, detail="Supplier bill not found.")
    bill = session.scalar(
        select(SupplierBill)
        .options(selectinload(SupplierBill.lines))
        .where(SupplierBill.id == bill_id)
        .with_for_update()
    )
    assert bill is not None
    return bill


def supplier_bill_read(bill: SupplierBill) -> SupplierBillRead:
    return SupplierBillRead(
        id=bill.id,
        bill_number=bill.bill_number,
        supplier_id=bill.supplier_id,
        purchase_order_id=bill.purchase_order_id,
        goods_receipt_id=bill.goods_receipt_id,
        supplier_invoice_reference=bill.supplier_invoice_reference,
        status=bill.status,
        bill_date=bill.bill_date,
        due_date=bill.due_date,
        total_amount=bill.total_amount,
        amount_paid=bill.amount_paid,
        outstanding_amount=bill.total_amount - bill.amount_paid,
        lines=bill.lines,
        created_at=bill.created_at,
        updated_at=bill.updated_at,
    )


def create_supplier_bill(
    session: Session,
    *,
    actor: User,
    payload: SupplierBillCreate,
) -> SupplierBill:
    supplier = session.scalar(
        select(Supplier).where(Supplier.id == payload.supplier_id).with_for_update()
    )
    if supplier is None:
        raise HTTPException(status_code=422, detail="Supplier does not exist.")

    purchase_order_id = payload.purchase_order_id
    receipt: GoodsReceipt | None = None
    if payload.goods_receipt_id is not None:
        receipt = session.scalar(
            select(GoodsReceipt)
            .where(GoodsReceipt.id == payload.goods_receipt_id)
            .with_for_update()
        )
        if receipt is None:
            raise HTTPException(status_code=422, detail="Goods receipt does not exist.")
        if purchase_order_id is not None and receipt.purchase_order_id != purchase_order_id:
            raise HTTPException(
                status_code=422,
                detail="Goods receipt does not belong to the selected purchase order.",
            )
        purchase_order_id = receipt.purchase_order_id

    if purchase_order_id is not None:
        purchase_order = session.scalar(
            select(PurchaseOrder)
            .where(PurchaseOrder.id == purchase_order_id)
            .with_for_update()
        )
        if purchase_order is None:
            raise HTTPException(status_code=422, detail="Purchase order does not exist.")
        if purchase_order.supplier_id != supplier.id:
            raise HTTPException(
                status_code=422,
                detail="Supplier does not match the linked purchase order.",
            )

    if payload.supplier_invoice_reference is not None:
        duplicate_reference = session.scalar(
            select(SupplierBill.id).where(
                SupplierBill.supplier_id == supplier.id,
                func.lower(SupplierBill.supplier_invoice_reference)
                == payload.supplier_invoice_reference.lower(),
            )
        )
        if duplicate_reference is not None:
            raise _conflict("Supplier invoice reference is already recorded for this supplier.")

    counter_value = session.execute(
        update(SupplierBillCounter)
        .where(SupplierBillCounter.document_type == "supplier_bill")
        .values(next_value=SupplierBillCounter.next_value + 1)
        .returning(SupplierBillCounter.next_value)
    ).scalar_one_or_none()
    if counter_value is None:
        raise HTTPException(status_code=503, detail="Supplier bill numbering is not configured.")

    totals = [_money_total(line.quantity, line.unit_price) for line in payload.lines]
    with localcontext() as context:
        context.prec = 40
        total_amount = sum(totals, Decimal("0.00"))
    bill = SupplierBill(
        bill_number=f"SB-{counter_value - 1:06d}",
        supplier_id=supplier.id,
        purchase_order_id=purchase_order_id,
        goods_receipt_id=receipt.id if receipt is not None else None,
        supplier_invoice_reference=payload.supplier_invoice_reference,
        status="draft",
        bill_date=payload.bill_date,
        due_date=payload.due_date,
        total_amount=total_amount,
        amount_paid=Decimal("0.00"),
    )
    try:
        with session.begin_nested():
            session.add(bill)
            session.flush()
            session.add_all(
                [
                    SupplierBillLine(
                        bill_id=bill.id,
                        line_number=index,
                        description=line.description,
                        quantity=line.quantity,
                        unit_price=line.unit_price,
                        line_total=totals[index - 1],
                    )
                    for index, line in enumerate(payload.lines, start=1)
                ]
            )
            session.flush()
    except IntegrityError as exc:
        raise _conflict("Bill number or supplier invoice reference conflicts with existing data.") from exc

    record_audit_event(
        session,
        actor_id=actor.id,
        action="supplier_bill.created",
        entity_type="supplier_bill",
        entity_id=bill.id,
        metadata={
            "changed_fields": [
                "supplier_id",
                "purchase_order_id",
                "goods_receipt_id",
                "supplier_invoice_reference",
                "bill_date",
                "due_date",
                "lines",
            ]
        },
    )
    return bill


def issue_supplier_bill(session: Session, *, actor: User, bill_id: UUID) -> SupplierBill:
    bill = _lock_bill(session, bill_id)
    if bill.status != "draft":
        raise _conflict("Only draft supplier bills can be issued.")
    bill.status = "issued"
    session.flush()
    record_audit_event(
        session,
        actor_id=actor.id,
        action="supplier_bill.issued",
        entity_type="supplier_bill",
        entity_id=bill.id,
        metadata={"changed_fields": ["status"]},
    )
    return bill


def cancel_supplier_bill(session: Session, *, actor: User, bill_id: UUID) -> SupplierBill:
    bill = _lock_bill(session, bill_id)
    if bill.status not in {"draft", "issued"} or bill.amount_paid != Decimal("0.00"):
        raise _conflict("Only unpaid draft or issued supplier bills can be cancelled.")
    bill.status = "cancelled"
    session.flush()
    record_audit_event(
        session,
        actor_id=actor.id,
        action="supplier_bill.cancelled",
        entity_type="supplier_bill",
        entity_id=bill.id,
        metadata={"changed_fields": ["status"]},
    )
    return bill


def _payment_fingerprint(bill_id: UUID, payload: SupplierPaymentCreate) -> str:
    canonical = {
        "bill_id": str(bill_id),
        "amount": format(payload.amount.quantize(Decimal("0.01")), ".2f"),
        "payment_date": payload.payment_date.isoformat(),
        "reference": payload.reference,
    }
    return hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def record_supplier_payment(
    session: Session,
    *,
    actor: User,
    bill_id: UUID,
    payload: SupplierPaymentCreate,
    idempotency_key: str,
) -> tuple[SupplierPayment, bool]:
    key = idempotency_key.strip()
    if not _KEY_FORMAT.fullmatch(key):
        raise HTTPException(status_code=422, detail="Idempotency-Key format is invalid.")
    fingerprint = _payment_fingerprint(bill_id, payload)
    bill = _lock_bill(session, bill_id)
    existing = session.scalar(
        select(SupplierPayment).where(SupplierPayment.idempotency_key == key)
    )
    if existing is not None:
        if existing.bill_id != bill_id or existing.request_fingerprint != fingerprint:
            raise _conflict("Idempotency key was already used for a different payment.")
        return existing, True
    if bill.status not in {"issued", "partially_paid"}:
        raise _conflict("Payments can only be recorded against issued bills with a balance due.")
    if payload.amount > bill.total_amount - bill.amount_paid:
        raise _conflict("Payment exceeds the supplier bill outstanding balance.")

    next_paid = bill.amount_paid + payload.amount
    next_status = "paid" if next_paid == bill.total_amount else "partially_paid"
    payment = SupplierPayment(
        bill_id=bill.id,
        amount=payload.amount,
        payment_date=payload.payment_date,
        reference=payload.reference,
        idempotency_key=key,
        request_fingerprint=fingerprint,
        created_by=actor.id,
    )
    try:
        with session.begin_nested():
            updated_paid = session.execute(
                update(SupplierBill)
                .where(
                    SupplierBill.id == bill.id,
                    SupplierBill.status.in_(["issued", "partially_paid"]),
                    SupplierBill.amount_paid + payload.amount <= SupplierBill.total_amount,
                )
                .values(amount_paid=SupplierBill.amount_paid + payload.amount, status=next_status)
                .returning(SupplierBill.amount_paid)
                .execution_options(synchronize_session=False)
            ).scalar_one_or_none()
            if updated_paid is None:
                raise _conflict("Payment exceeds the supplier bill outstanding balance.")
            session.add(payment)
            session.flush()
    except IntegrityError as exc:
        existing = session.scalar(
            select(SupplierPayment).where(SupplierPayment.idempotency_key == key)
        )
        if existing is not None:
            if existing.bill_id == bill_id and existing.request_fingerprint == fingerprint:
                return existing, True
            raise _conflict("Idempotency key was already used for a different payment.") from exc
        raise _conflict("Payment conflicts with existing records.") from exc

    bill.amount_paid = updated_paid
    bill.status = next_status
    record_audit_event(
        session,
        actor_id=actor.id,
        action="supplier_payment.recorded",
        entity_type="supplier_payment",
        entity_id=payment.id,
        metadata={},
    )
    return payment, False
