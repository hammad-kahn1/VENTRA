"""Quotation and sales-order endpoints, including fulfilment integration."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.auth import require_permission
from app.database.session import get_db_session
from app.models.catalog import Product
from app.models.customer import Customer
from app.models.identity import Permission, RolePermission, User, UserRole
from app.models.sales import (
    Quotation,
    QuotationLine,
    SalesDocumentCounter,
    SalesOrder,
    SalesOrderLine,
)
from app.schemas.sales import (
    QuotationCreate,
    QuotationRead,
    QuotationStatus,
    QuotationStatusUpdate,
    QuotationUpdate,
    SalesLineCreate,
    SalesOrderRead,
    SalesOrderStatus,
    SalesOrderStatusUpdate,
)
from app.services.audit import record_audit_event
from app.services.notifications import notify_permission_holders
from app.services.sales_fulfillment import cancel_sales_order, fulfil_sales_order

quotations_router = APIRouter()
sales_orders_router = APIRouter()


def _not_found(document: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{document} not found.")


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _line_total(line: SalesLineCreate) -> Decimal:
    return (line.quantity * line.unit_price).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def _next_number(session: Session, document_type: str) -> str:
    counter = session.scalar(
        select(SalesDocumentCounter)
        .where(SalesDocumentCounter.document_type == document_type)
        .with_for_update()
    )
    if counter is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Sales document numbering is not configured.",
        )
    value = counter.next_value
    counter.next_value += 1
    prefix = "QUO" if document_type == "quotation" else "SO"
    return f"{prefix}-{value:06d}"


def _require_active_customer(session: Session, customer_id: UUID) -> Customer:
    customer = session.scalar(
        select(Customer).where(Customer.id == customer_id).with_for_update()
    )
    if customer is None or not customer.is_active:
        raise HTTPException(status_code=422, detail="Customer is not active or does not exist.")
    return customer


def _require_active_products(session: Session, product_ids: set[UUID]) -> dict[UUID, Product]:
    products = session.scalars(
        select(Product)
        .where(Product.id.in_(product_ids))
        .order_by(Product.id)
        .with_for_update()
    ).all()
    product_map = {product.id: product for product in products}
    if any(
        product_id not in product_map or not product_map[product_id].is_active
        for product_id in product_ids
    ):
        raise HTTPException(status_code=422, detail="Every product must exist and be active.")
    return product_map


def _validate_quote_references(
    session: Session, customer_id: UUID, lines: list[SalesLineCreate]
) -> None:
    _require_active_customer(session, customer_id)
    _require_active_products(session, {line.product_id for line in lines})


def _make_quotation_lines(
    quotation_id: UUID, lines: list[SalesLineCreate]
) -> list[QuotationLine]:
    return [
        QuotationLine(
            quotation_id=quotation_id,
            line_number=index,
            product_id=line.product_id,
            quantity=line.quantity,
            unit_price=line.unit_price,
            line_total=_line_total(line),
        )
        for index, line in enumerate(lines, start=1)
    ]


def _audit(
    session: Session,
    actor: User,
    action: str,
    entity_type: str,
    entity_id: UUID,
    fields: list[str],
) -> None:
    record_audit_event(
        session,
        actor_id=actor.id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        metadata={"changed_fields": fields},
    )


def _require_sales_order_permission(session: Session, user: User, code: str) -> None:
    permission_id = session.scalar(
        select(Permission.id)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .where(UserRole.user_id == user.id, Permission.code == code)
        .limit(1)
    )
    if permission_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to perform this action.",
        )


@quotations_router.post("", response_model=QuotationRead, status_code=201)
def create_quotation(
    payload: QuotationCreate,
    administrator: User = Depends(require_permission("quotations:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> QuotationRead:
    _validate_quote_references(session, payload.customer_id, payload.lines)
    total = sum((_line_total(line) for line in payload.lines), Decimal("0.00"))
    quotation = Quotation(
        quote_number=_next_number(session, "quotation"),
        customer_id=payload.customer_id,
        status="draft",
        valid_until=payload.valid_until,
        notes=payload.notes,
        total_amount=total,
    )
    try:
        with session.begin_nested():
            session.add(quotation)
            session.flush()
            quotation.lines = _make_quotation_lines(quotation.id, payload.lines)
            session.flush()
    except IntegrityError as exc:
        raise _conflict("Quotation number or referenced record conflicts with existing data.") from exc
    _audit(
        session,
        administrator,
        "quotation.created",
        "quotation",
        quotation.id,
        ["customer_id", "valid_until", "notes", "lines"],
    )
    return QuotationRead.model_validate(quotation)


@quotations_router.get("", response_model=list[QuotationRead])
def list_quotations(
    _principal=Depends(require_permission("quotations:read")),
    session: Session = Depends(get_db_session, scope="function"),
    customer_id: UUID | None = None,
    quote_status: QuotationStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[QuotationRead]:
    statement = select(Quotation).options(selectinload(Quotation.lines))
    if customer_id is not None:
        statement = statement.where(Quotation.customer_id == customer_id)
    if quote_status is not None:
        statement = statement.where(Quotation.status == quote_status)
    records = session.scalars(
        statement.order_by(Quotation.created_at.desc(), Quotation.quote_number.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [QuotationRead.model_validate(record) for record in records]


@quotations_router.get("/{quotation_id}", response_model=QuotationRead)
def get_quotation(
    quotation_id: UUID,
    _principal=Depends(require_permission("quotations:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> QuotationRead:
    quotation = session.scalar(
        select(Quotation)
        .options(selectinload(Quotation.lines))
        .where(Quotation.id == quotation_id)
    )
    if quotation is None:
        raise _not_found("Quotation")
    return QuotationRead.model_validate(quotation)


@quotations_router.put("/{quotation_id}", response_model=QuotationRead)
def update_quotation(
    quotation_id: UUID,
    payload: QuotationUpdate,
    administrator: User = Depends(require_permission("quotations:update")),
    session: Session = Depends(get_db_session, scope="function"),
) -> QuotationRead:
    quotation = session.scalar(
        select(Quotation)
        .options(selectinload(Quotation.lines))
        .where(Quotation.id == quotation_id)
        .with_for_update()
    )
    if quotation is None:
        raise _not_found("Quotation")
    if quotation.status != "draft":
        raise _conflict("Only draft quotations can be edited.")
    _validate_quote_references(session, payload.customer_id, payload.lines)

    old_lines = [
        (line.product_id, line.quantity, line.unit_price) for line in quotation.lines
    ]
    new_lines = [(line.product_id, line.quantity, line.unit_price) for line in payload.lines]
    changed_fields = [
        field
        for field, value in (("customer_id", payload.customer_id), ("valid_until", payload.valid_until), ("notes", payload.notes))
        if getattr(quotation, field) != value
    ]
    if old_lines != new_lines:
        changed_fields.append("lines")
    if changed_fields:
        line_records = _make_quotation_lines(quotation.id, payload.lines)
        total = sum((line.line_total for line in line_records), Decimal("0.00"))
        try:
            with session.begin_nested():
                quotation.customer_id = payload.customer_id
                quotation.valid_until = payload.valid_until
                quotation.notes = payload.notes
                quotation.total_amount = total
                quotation.lines.clear()
                session.flush()
                quotation.lines.extend(line_records)
                session.flush()
        except IntegrityError as exc:
            raise _conflict("Quotation update conflicts with existing data.") from exc
        _audit(
            session,
            administrator,
            "quotation.updated",
            "quotation",
            quotation.id,
            changed_fields,
        )
    return QuotationRead.model_validate(quotation)


@quotations_router.patch("/{quotation_id}/status", response_model=QuotationRead)
def update_quotation_status(
    quotation_id: UUID,
    payload: QuotationStatusUpdate,
    administrator: User = Depends(require_permission("quotations:change_status")),
    session: Session = Depends(get_db_session, scope="function"),
) -> QuotationRead:
    quotation = session.scalar(
        select(Quotation)
        .options(selectinload(Quotation.lines))
        .where(Quotation.id == quotation_id)
        .with_for_update()
    )
    if quotation is None:
        raise _not_found("Quotation")
    if payload.status == quotation.status:
        return QuotationRead.model_validate(quotation)
    allowed = {
        "draft": {"sent"},
        "sent": {"accepted", "rejected", "expired"},
        "accepted": set(),
        "rejected": set(),
        "expired": set(),
    }
    if payload.status not in allowed[quotation.status]:
        raise _conflict("Quotation status transition is not allowed.")
    if (
        payload.status == "accepted"
        and quotation.valid_until is not None
        and quotation.valid_until < date.today()
    ):
        raise _conflict("An expired quotation cannot be accepted.")
    quotation.status = payload.status
    session.flush()
    _audit(
        session,
        administrator,
        "quotation.status_changed",
        "quotation",
        quotation.id,
        ["status"],
    )
    return QuotationRead.model_validate(quotation)


@quotations_router.post("/{quotation_id}/convert", response_model=SalesOrderRead, status_code=201)
def convert_quotation(
    quotation_id: UUID,
    _quotation_operator: User = Depends(require_permission("quotations:convert")),
    administrator: User = Depends(require_permission("sales_orders:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SalesOrderRead:
    quotation = session.scalar(
        select(Quotation)
        .options(selectinload(Quotation.lines))
        .where(Quotation.id == quotation_id)
        .with_for_update()
    )
    if quotation is None:
        raise _not_found("Quotation")
    if quotation.status != "accepted":
        raise _conflict("Only accepted quotations can be converted.")
    if quotation.valid_until is not None and quotation.valid_until < date.today():
        raise _conflict("An expired quotation cannot be converted.")
    existing_order = session.scalar(
        select(SalesOrder.id).where(SalesOrder.quotation_id == quotation.id)
    )
    if existing_order is not None:
        raise _conflict("Quotation has already been converted.")
    if not quotation.lines:
        raise _conflict("Quotation has no line items to convert.")

    _require_active_customer(session, quotation.customer_id)
    _require_active_products(session, {line.product_id for line in quotation.lines})
    sales_order = SalesOrder(
        order_number=_next_number(session, "sales_order"),
        quotation_id=quotation.id,
        customer_id=quotation.customer_id,
        status="pending",
        total_amount=quotation.total_amount,
    )
    try:
        with session.begin_nested():
            session.add(sales_order)
            session.flush()
            sales_order.lines = [
                SalesOrderLine(
                    sales_order_id=sales_order.id,
                    line_number=line.line_number,
                    product_id=line.product_id,
                    quantity=line.quantity,
                    unit_price=line.unit_price,
                    line_total=line.line_total,
                )
                for line in quotation.lines
            ]
            session.flush()
    except IntegrityError as exc:
        raise _conflict("Quotation has already been converted or order data conflicts.") from exc

    _audit(
        session,
        administrator,
        "quotation.converted",
        "quotation",
        quotation.id,
        ["sales_order_id"],
    )
    _audit(
        session,
        administrator,
        "sales_order.created",
        "sales_order",
        sales_order.id,
        ["quotation_id", "customer_id", "line_items"],
    )
    return SalesOrderRead.model_validate(sales_order)


@sales_orders_router.get("", response_model=list[SalesOrderRead])
def list_sales_orders(
    _principal=Depends(require_permission("sales_orders:read")),
    session: Session = Depends(get_db_session, scope="function"),
    customer_id: UUID | None = None,
    order_status: SalesOrderStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[SalesOrderRead]:
    statement = select(SalesOrder).options(selectinload(SalesOrder.lines))
    if customer_id is not None:
        statement = statement.where(SalesOrder.customer_id == customer_id)
    if order_status is not None:
        statement = statement.where(SalesOrder.status == order_status)
    records = session.scalars(
        statement.order_by(SalesOrder.created_at.desc(), SalesOrder.order_number.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [SalesOrderRead.model_validate(record) for record in records]


@sales_orders_router.get("/{sales_order_id}", response_model=SalesOrderRead)
def get_sales_order(
    sales_order_id: UUID,
    _principal=Depends(require_permission("sales_orders:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SalesOrderRead:
    sales_order = session.scalar(
        select(SalesOrder)
        .options(selectinload(SalesOrder.lines))
        .where(SalesOrder.id == sales_order_id)
    )
    if sales_order is None:
        raise _not_found("Sales order")
    return SalesOrderRead.model_validate(sales_order)


@sales_orders_router.patch("/{sales_order_id}/status", response_model=SalesOrderRead)
def update_sales_order_status(
    sales_order_id: UUID,
    payload: SalesOrderStatusUpdate,
    administrator: User = Depends(require_permission("sales_orders:change_status")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SalesOrderRead:
    sales_order = session.scalar(
        select(SalesOrder)
        .options(selectinload(SalesOrder.lines))
        .where(SalesOrder.id == sales_order_id)
        .with_for_update()
    )
    if sales_order is None:
        raise _not_found("Sales order")
    if payload.status == sales_order.status:
        return SalesOrderRead.model_validate(sales_order)
    if payload.status == "completed":
        _require_sales_order_permission(session, administrator, "sales_orders:fulfil")
        sales_order = fulfil_sales_order(session, actor=administrator, sales_order_id=sales_order.id)
        return SalesOrderRead.model_validate(sales_order)
    if payload.status == "cancelled":
        _require_sales_order_permission(session, administrator, "sales_orders:cancel")
        sales_order = cancel_sales_order(session, actor=administrator, sales_order_id=sales_order.id)
        return SalesOrderRead.model_validate(sales_order)
    allowed = {
        "pending": {"confirmed"},
        "confirmed": set(),
        "cancelled": set(),
        "completed": set(),
    }
    if payload.status not in allowed[sales_order.status]:
        raise _conflict("Sales-order status transition is not allowed.")
    sales_order.status = payload.status
    session.flush()
    if payload.status == "confirmed":
        notify_permission_holders(
            session,
            "sales_orders:fulfil",
            category="sales",
            title=f"{sales_order.order_number} is ready for fulfilment",
            body="The sales order was confirmed and its stock can be picked.",
            link="/sales?tab=orders",
            exclude_user_id=administrator.id,
        )
    _audit(
        session,
        administrator,
        "sales_order.status_changed",
        "sales_order",
        sales_order.id,
        ["status"],
    )
    return SalesOrderRead.model_validate(sales_order)


@sales_orders_router.post("/{sales_order_id}/fulfil", response_model=SalesOrderRead)
def fulfil_sales_order_endpoint(
    sales_order_id: UUID,
    administrator: User = Depends(require_permission("sales_orders:fulfil")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SalesOrderRead:
    order = fulfil_sales_order(session, actor=administrator, sales_order_id=sales_order_id)
    return SalesOrderRead.model_validate(order)


@sales_orders_router.post("/{sales_order_id}/cancel", response_model=SalesOrderRead)
def cancel_sales_order_endpoint(
    sales_order_id: UUID,
    administrator: User = Depends(require_permission("sales_orders:cancel")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SalesOrderRead:
    order = cancel_sales_order(session, actor=administrator, sales_order_id=sales_order_id)
    return SalesOrderRead.model_validate(order)
