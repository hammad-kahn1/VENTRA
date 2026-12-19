"""Transactional invoice generation, state changes, and payment recording."""

import hashlib
import json
import re
from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.catalog import Product
from app.models.identity import User
from app.models.invoicing import (
    CustomerInvoice,
    CustomerInvoiceLine,
    CustomerPayment,
    InvoiceDocumentCounter,
)
from app.models.sales import SalesOrder, SalesOrderLine
from app.schemas.invoicing import InvoiceGenerate, InvoiceRead, PaymentCreate
from app.services.audit import record_audit_event

_KEY_FORMAT = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=409, detail=detail)


def _lock_invoice(session: Session, invoice_id: UUID) -> CustomerInvoice:
    locked_id = session.execute(
        update(CustomerInvoice)
        .where(CustomerInvoice.id == invoice_id)
        .values(updated_at=func.now())
        .returning(CustomerInvoice.id)
    ).scalar_one_or_none()
    if locked_id is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    invoice = session.scalar(
        select(CustomerInvoice)
        .options(selectinload(CustomerInvoice.lines))
        .where(CustomerInvoice.id == invoice_id)
        .with_for_update()
    )
    assert invoice is not None
    return invoice


def invoice_read(invoice: CustomerInvoice) -> InvoiceRead:
    """Create a response with a derived balance rather than a second balance cache."""
    return InvoiceRead(
        id=invoice.id,
        invoice_number=invoice.invoice_number,
        sales_order_id=invoice.sales_order_id,
        customer_id=invoice.customer_id,
        status=invoice.status,
        invoice_date=invoice.invoice_date,
        due_date=invoice.due_date,
        total_amount=invoice.total_amount,
        amount_paid=invoice.amount_paid,
        outstanding_amount=invoice.total_amount - invoice.amount_paid,
        lines=invoice.lines,
        created_at=invoice.created_at,
        updated_at=invoice.updated_at,
    )


def generate_invoice(
    session: Session,
    *,
    actor: User,
    sales_order_id: UUID,
    payload: InvoiceGenerate,
) -> CustomerInvoice:
    """Snapshot one completed sales order as a unique draft invoice."""
    # Write-lock the order without changing it: the sales report dates
    # revenue by the order's last change (its fulfilment), so invoicing must
    # not move updated_at. A self-assignment still takes the row lock.
    locked_order_id = session.execute(
        update(SalesOrder)
        .where(SalesOrder.id == sales_order_id)
        .values(updated_at=SalesOrder.updated_at)
        .returning(SalesOrder.id)
    ).scalar_one_or_none()
    if locked_order_id is None:
        raise HTTPException(status_code=404, detail="Sales order not found.")
    order = session.scalar(
        select(SalesOrder).where(SalesOrder.id == sales_order_id).with_for_update()
    )
    assert order is not None
    existing = session.scalar(
        select(CustomerInvoice.id).where(CustomerInvoice.sales_order_id == sales_order_id)
    )
    if existing is not None:
        raise _conflict("A customer invoice already exists for this sales order.")
    if order.status != "completed":
        raise _conflict("Only fulfilled sales orders can be invoiced.")
    if payload.due_date < payload.invoice_date:
        raise HTTPException(status_code=422, detail="Due date cannot precede invoice date.")

    counter_value = session.execute(
        update(InvoiceDocumentCounter)
        .where(InvoiceDocumentCounter.document_type == "invoice")
        .values(next_value=InvoiceDocumentCounter.next_value + 1)
        .returning(InvoiceDocumentCounter.next_value)
    ).scalar_one_or_none()
    if counter_value is None:
        raise HTTPException(status_code=503, detail="Invoice numbering is not configured.")
    invoice_number = f"INV-{counter_value - 1:06d}"

    rows = session.execute(
        select(SalesOrderLine, Product)
        .join(Product, Product.id == SalesOrderLine.product_id)
        .where(SalesOrderLine.sales_order_id == order.id)
        .order_by(SalesOrderLine.line_number)
        .with_for_update()
    ).all()
    if not rows:
        raise _conflict("Sales order has no line items to invoice.")
    line_total = sum((line.line_total for line, _ in rows), Decimal("0.00"))
    if line_total != order.total_amount:
        raise _conflict("Sales-order total does not match its line items.")
    invoice = CustomerInvoice(
        invoice_number=invoice_number,
        sales_order_id=order.id,
        customer_id=order.customer_id,
        status="draft",
        invoice_date=payload.invoice_date,
        due_date=payload.due_date,
        total_amount=line_total,
        amount_paid=Decimal("0.00"),
    )
    try:
        with session.begin_nested():
            session.add(invoice)
            session.flush()
            session.add_all(
                [
                    CustomerInvoiceLine(
                        invoice_id=invoice.id,
                        line_number=sales_line.line_number,
                        product_id=product.id,
                        sku=product.sku,
                        product_name=product.name,
                        description=product.description,
                        quantity=sales_line.quantity,
                        unit_price=sales_line.unit_price,
                        line_total=sales_line.line_total,
                    )
                    for sales_line, product in rows
                ]
            )
            session.flush()
    except IntegrityError as exc:
        raise _conflict("Invoice number or sales order conflicts with existing data.") from exc

    record_audit_event(
        session,
        actor_id=actor.id,
        action="invoice.created",
        entity_type="invoice",
        entity_id=invoice.id,
        metadata={"changed_fields": ["sales_order_id", "invoice_date", "due_date", "lines"]},
    )
    return invoice


def issue_invoice(session: Session, *, actor: User, invoice_id: UUID) -> CustomerInvoice:
    invoice = _lock_invoice(session, invoice_id)
    if invoice.status != "draft":
        raise _conflict("Only draft invoices can be issued.")
    invoice.status = "issued"
    session.flush()
    record_audit_event(
        session,
        actor_id=actor.id,
        action="invoice.issued",
        entity_type="invoice",
        entity_id=invoice.id,
        metadata={"changed_fields": ["status"]},
    )
    return invoice


def cancel_invoice(session: Session, *, actor: User, invoice_id: UUID) -> CustomerInvoice:
    invoice = _lock_invoice(session, invoice_id)
    if invoice.status not in {"draft", "issued"} or invoice.amount_paid != Decimal("0.00"):
        raise _conflict("Only unpaid draft or issued invoices can be cancelled.")
    invoice.status = "cancelled"
    session.flush()
    record_audit_event(
        session,
        actor_id=actor.id,
        action="invoice.cancelled",
        entity_type="invoice",
        entity_id=invoice.id,
        metadata={"changed_fields": ["status"]},
    )
    return invoice


def _payment_fingerprint(invoice_id: UUID, payload: PaymentCreate) -> str:
    canonical = {
        "invoice_id": str(invoice_id),
        "amount": format(payload.amount.quantize(Decimal("0.01")), ".2f"),
        "payment_date": payload.payment_date.isoformat(),
        "reference": payload.reference,
    }
    serialized = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def record_payment(
    session: Session,
    *,
    actor: User,
    invoice_id: UUID,
    payload: PaymentCreate,
    idempotency_key: str,
) -> tuple[CustomerPayment, bool]:
    """Record a payment once and atomically advance the invoice paid balance."""
    key = idempotency_key.strip()
    if not _KEY_FORMAT.fullmatch(key):
        raise HTTPException(status_code=422, detail="Idempotency-Key format is invalid.")
    fingerprint = _payment_fingerprint(invoice_id, payload)
    invoice = _lock_invoice(session, invoice_id)

    existing = session.scalar(
        select(CustomerPayment).where(CustomerPayment.idempotency_key == key)
    )
    if existing is not None:
        if existing.invoice_id != invoice_id or existing.request_fingerprint != fingerprint:
            raise _conflict("Idempotency key was already used for a different payment.")
        return existing, True
    if invoice.status not in {"issued", "partially_paid"}:
        raise _conflict("Payments can only be recorded against issued invoices with a balance due.")
    if payload.amount > invoice.total_amount - invoice.amount_paid:
        raise _conflict("Payment exceeds the invoice outstanding balance.")

    next_paid = invoice.amount_paid + payload.amount
    next_status = "paid" if next_paid == invoice.total_amount else "partially_paid"
    payment = CustomerPayment(
        invoice_id=invoice.id,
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
                update(CustomerInvoice)
                .where(
                    CustomerInvoice.id == invoice.id,
                    CustomerInvoice.status.in_(["issued", "partially_paid"]),
                    CustomerInvoice.amount_paid + payload.amount <= CustomerInvoice.total_amount,
                )
                .values(amount_paid=CustomerInvoice.amount_paid + payload.amount, status=next_status)
                .returning(CustomerInvoice.amount_paid)
                .execution_options(synchronize_session=False)
            ).scalar_one_or_none()
            if updated_paid is None:
                raise _conflict("Payment exceeds the invoice outstanding balance.")
            session.add(payment)
            session.flush()
    except IntegrityError as exc:
        existing = session.scalar(
            select(CustomerPayment).where(CustomerPayment.idempotency_key == key)
        )
        if existing is not None:
            if existing.invoice_id == invoice_id and existing.request_fingerprint == fingerprint:
                return existing, True
            raise _conflict("Idempotency key was already used for a different payment.") from exc
        raise _conflict("Payment conflicts with existing records.") from exc

    invoice.amount_paid = updated_paid
    invoice.status = next_status
    record_audit_event(
        session,
        actor_id=actor.id,
        action="payment.recorded",
        entity_type="payment",
        entity_id=payment.id,
        metadata={},
    )
    return payment, False
