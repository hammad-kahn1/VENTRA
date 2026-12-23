"""RBAC-protected customer invoice and payment APIs."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.auth import require_permission
from app.database.session import get_db_session
from app.models.identity import User
from app.models.invoicing import CustomerInvoice, CustomerPayment
from app.services.notifications import format_pkr, notify_permission_holders
from app.schemas.invoicing import (
    InvoiceGenerate,
    InvoiceRead,
    InvoiceStatus,
    PaymentCreate,
    PaymentRead,
)
from app.services.invoicing import (
    cancel_invoice,
    generate_invoice,
    invoice_read,
    issue_invoice,
    record_payment,
)

invoices_router = APIRouter()
payments_router = APIRouter()


@invoices_router.get("", response_model=list[InvoiceRead])
def list_invoices(
    _principal: User = Depends(require_permission("invoices:read")),
    session: Session = Depends(get_db_session, scope="function"),
    customer_id: UUID | None = None,
    invoice_status: InvoiceStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[InvoiceRead]:
    statement = select(CustomerInvoice).options(selectinload(CustomerInvoice.lines))
    if customer_id is not None:
        statement = statement.where(CustomerInvoice.customer_id == customer_id)
    if invoice_status is not None:
        statement = statement.where(CustomerInvoice.status == invoice_status)
    invoices = session.scalars(
        statement.order_by(CustomerInvoice.invoice_date.desc(), CustomerInvoice.invoice_number.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [invoice_read(invoice) for invoice in invoices]


@invoices_router.post(
    "/from-sales-order/{sales_order_id}",
    response_model=InvoiceRead,
    status_code=status.HTTP_201_CREATED,
)
def create_invoice_from_sales_order(
    sales_order_id: UUID,
    payload: InvoiceGenerate,
    actor: User = Depends(require_permission("invoices:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> InvoiceRead:
    invoice = generate_invoice(
        session, actor=actor, sales_order_id=sales_order_id, payload=payload
    )
    return invoice_read(invoice)


@invoices_router.get("/{invoice_id}", response_model=InvoiceRead)
def get_invoice(
    invoice_id: UUID,
    _principal: User = Depends(require_permission("invoices:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> InvoiceRead:
    invoice = session.scalar(
        select(CustomerInvoice)
        .options(selectinload(CustomerInvoice.lines))
        .where(CustomerInvoice.id == invoice_id)
    )
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    return invoice_read(invoice)


@invoices_router.post("/{invoice_id}/issue", response_model=InvoiceRead)
def issue_invoice_endpoint(
    invoice_id: UUID,
    actor: User = Depends(require_permission("invoices:issue")),
    session: Session = Depends(get_db_session, scope="function"),
) -> InvoiceRead:
    return invoice_read(issue_invoice(session, actor=actor, invoice_id=invoice_id))


@invoices_router.post("/{invoice_id}/cancel", response_model=InvoiceRead)
def cancel_invoice_endpoint(
    invoice_id: UUID,
    actor: User = Depends(require_permission("invoices:cancel")),
    session: Session = Depends(get_db_session, scope="function"),
) -> InvoiceRead:
    return invoice_read(cancel_invoice(session, actor=actor, invoice_id=invoice_id))


@invoices_router.get("/{invoice_id}/payments", response_model=list[PaymentRead])
def list_invoice_payments(
    invoice_id: UUID,
    _principal: User = Depends(require_permission("payments:read")),
    session: Session = Depends(get_db_session, scope="function"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[PaymentRead]:
    if session.get(CustomerInvoice, invoice_id) is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    payments = session.scalars(
        select(CustomerPayment)
        .where(CustomerPayment.invoice_id == invoice_id)
        .order_by(CustomerPayment.payment_date.desc(), CustomerPayment.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [PaymentRead.model_validate(payment) for payment in payments]


@invoices_router.post(
    "/{invoice_id}/payments",
    response_model=PaymentRead,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"description": "Idempotent replay of a previously recorded payment."}},
)
def create_invoice_payment(
    invoice_id: UUID,
    payload: PaymentCreate,
    response: Response,
    idempotency_key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=8, max_length=128)
    ],
    actor: User = Depends(require_permission("payments:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> PaymentRead:
    payment, replayed = record_payment(
        session,
        actor=actor,
        invoice_id=invoice_id,
        payload=payload,
        idempotency_key=idempotency_key,
    )
    if replayed:
        response.status_code = status.HTTP_200_OK
    else:
        invoice = session.get(CustomerInvoice, invoice_id)
        notify_permission_holders(
            session,
            "invoices:read",
            category="finance",
            title=f"Payment received for {invoice.invoice_number}",
            body=(
                f"{format_pkr(payload.amount)} recorded on {payload.payment_date.isoformat()}; "
                f"status is now {invoice.status.replace('_', ' ')}."
            ),
            link="/accounting?tab=invoices",
            exclude_user_id=actor.id,
        )
    return PaymentRead.model_validate(payment)


@payments_router.get("", response_model=list[PaymentRead])
def list_payments(
    _principal: User = Depends(require_permission("payments:read")),
    session: Session = Depends(get_db_session, scope="function"),
    invoice_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[PaymentRead]:
    statement = select(CustomerPayment)
    if invoice_id is not None:
        statement = statement.where(CustomerPayment.invoice_id == invoice_id)
    payments = session.scalars(
        statement.order_by(CustomerPayment.payment_date.desc(), CustomerPayment.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [PaymentRead.model_validate(payment) for payment in payments]


@payments_router.get("/{payment_id}", response_model=PaymentRead)
def get_payment(
    payment_id: UUID,
    _principal: User = Depends(require_permission("payments:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> PaymentRead:
    payment = session.get(CustomerPayment, payment_id)
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment not found.")
    return PaymentRead.model_validate(payment)
