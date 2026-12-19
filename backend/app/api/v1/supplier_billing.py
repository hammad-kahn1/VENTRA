"""RBAC-protected supplier bill and outgoing payment APIs."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.auth import require_permission
from app.database.session import get_db_session
from app.models.identity import User
from app.models.supplier_billing import SupplierBill, SupplierPayment
from app.schemas.supplier_billing import (
    SupplierBillCreate,
    SupplierBillRead,
    SupplierBillStatus,
    SupplierPaymentCreate,
    SupplierPaymentRead,
)
from app.services.supplier_billing import (
    cancel_supplier_bill,
    create_supplier_bill,
    issue_supplier_bill,
    record_supplier_payment,
    supplier_bill_read,
)

supplier_bills_router = APIRouter()
supplier_payments_router = APIRouter()


@supplier_bills_router.post("", response_model=SupplierBillRead, status_code=201)
def create_bill(
    payload: SupplierBillCreate,
    actor: User = Depends(require_permission("supplier_bills:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SupplierBillRead:
    return supplier_bill_read(create_supplier_bill(session, actor=actor, payload=payload))


@supplier_bills_router.get("", response_model=list[SupplierBillRead])
def list_bills(
    _principal: User = Depends(require_permission("supplier_bills:read")),
    session: Session = Depends(get_db_session, scope="function"),
    supplier_id: UUID | None = None,
    bill_status: SupplierBillStatus | None = Query(default=None, alias="status"),
    purchase_order_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[SupplierBillRead]:
    statement = select(SupplierBill).options(selectinload(SupplierBill.lines))
    if supplier_id is not None:
        statement = statement.where(SupplierBill.supplier_id == supplier_id)
    if bill_status is not None:
        statement = statement.where(SupplierBill.status == bill_status)
    if purchase_order_id is not None:
        statement = statement.where(SupplierBill.purchase_order_id == purchase_order_id)
    bills = session.scalars(
        statement.order_by(SupplierBill.bill_date.desc(), SupplierBill.bill_number.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [supplier_bill_read(bill) for bill in bills]


@supplier_bills_router.get("/{bill_id}", response_model=SupplierBillRead)
def get_bill(
    bill_id: UUID,
    _principal: User = Depends(require_permission("supplier_bills:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SupplierBillRead:
    bill = session.scalar(
        select(SupplierBill)
        .options(selectinload(SupplierBill.lines))
        .where(SupplierBill.id == bill_id)
    )
    if bill is None:
        raise HTTPException(status_code=404, detail="Supplier bill not found.")
    return supplier_bill_read(bill)


@supplier_bills_router.post("/{bill_id}/issue", response_model=SupplierBillRead)
def issue_bill(
    bill_id: UUID,
    actor: User = Depends(require_permission("supplier_bills:issue")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SupplierBillRead:
    return supplier_bill_read(issue_supplier_bill(session, actor=actor, bill_id=bill_id))


@supplier_bills_router.post("/{bill_id}/cancel", response_model=SupplierBillRead)
def cancel_bill(
    bill_id: UUID,
    actor: User = Depends(require_permission("supplier_bills:cancel")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SupplierBillRead:
    return supplier_bill_read(cancel_supplier_bill(session, actor=actor, bill_id=bill_id))


@supplier_bills_router.get("/{bill_id}/payments", response_model=list[SupplierPaymentRead])
def list_bill_payments(
    bill_id: UUID,
    _principal: User = Depends(require_permission("supplier_payments:read")),
    session: Session = Depends(get_db_session, scope="function"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[SupplierPaymentRead]:
    if session.get(SupplierBill, bill_id) is None:
        raise HTTPException(status_code=404, detail="Supplier bill not found.")
    payments = session.scalars(
        select(SupplierPayment)
        .where(SupplierPayment.bill_id == bill_id)
        .order_by(SupplierPayment.payment_date.desc(), SupplierPayment.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [SupplierPaymentRead.model_validate(payment) for payment in payments]


@supplier_bills_router.post(
    "/{bill_id}/payments",
    response_model=SupplierPaymentRead,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"description": "Idempotent replay of a previously recorded payment."}},
)
def create_payment(
    bill_id: UUID,
    payload: SupplierPaymentCreate,
    response: Response,
    idempotency_key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=8, max_length=128)
    ],
    actor: User = Depends(require_permission("supplier_payments:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SupplierPaymentRead:
    payment, replayed = record_supplier_payment(
        session,
        actor=actor,
        bill_id=bill_id,
        payload=payload,
        idempotency_key=idempotency_key,
    )
    if replayed:
        response.status_code = status.HTTP_200_OK
    return SupplierPaymentRead.model_validate(payment)


@supplier_payments_router.get("", response_model=list[SupplierPaymentRead])
def list_payments(
    _principal: User = Depends(require_permission("supplier_payments:read")),
    session: Session = Depends(get_db_session, scope="function"),
    bill_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[SupplierPaymentRead]:
    statement = select(SupplierPayment)
    if bill_id is not None:
        statement = statement.where(SupplierPayment.bill_id == bill_id)
    payments = session.scalars(
        statement.order_by(SupplierPayment.payment_date.desc(), SupplierPayment.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [SupplierPaymentRead.model_validate(payment) for payment in payments]


@supplier_payments_router.get("/{payment_id}", response_model=SupplierPaymentRead)
def get_payment(
    payment_id: UUID,
    _principal: User = Depends(require_permission("supplier_payments:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SupplierPaymentRead:
    payment = session.get(SupplierPayment, payment_id)
    if payment is None:
        raise HTTPException(status_code=404, detail="Supplier payment not found.")
    return SupplierPaymentRead.model_validate(payment)
