"""Customer master data endpoints with soft-deactivation semantics."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import require_permission
from app.database.session import get_db_session
from app.models.customer import Customer
from app.models.identity import User
from app.schemas.customer import CustomerCreate, CustomerRead, CustomerUpdate
from app.services.audit import record_audit_event

router = APIRouter()


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Customer not found.")


def _conflict() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="A customer with this name already exists.",
    )


def _audit(
    session: Session,
    actor: User,
    customer: Customer,
    action: str,
    changed_fields: list[str],
) -> None:
    record_audit_event(
        session,
        actor_id=actor.id,
        action=action,
        entity_type="customer",
        entity_id=customer.id,
        metadata={"changed_fields": changed_fields},
    )


@router.post("", response_model=CustomerRead, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    administrator: User = Depends(require_permission("customers:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> CustomerRead:
    customer = Customer(**payload.model_dump())
    try:
        with session.begin_nested():
            session.add(customer)
            session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc
    _audit(
        session,
        administrator,
        customer,
        "customer.created",
        list(payload.model_dump()),
    )
    return CustomerRead.model_validate(customer)


@router.get("", response_model=list[CustomerRead])
def list_customers(
    _principal=Depends(require_permission("customers:read")),
    session: Session = Depends(get_db_session, scope="function"),
    is_active: bool | None = None,
    q: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[CustomerRead]:
    statement = select(Customer)
    if is_active is not None:
        statement = statement.where(Customer.is_active.is_(is_active))
    if q:
        pattern = f"%{q.strip()}%"
        statement = statement.where(
            or_(
                Customer.name.ilike(pattern),
                Customer.contact_person.ilike(pattern),
                Customer.email.ilike(pattern),
            )
        )
    records = session.scalars(
        statement.order_by(Customer.name).limit(limit).offset(offset)
    ).all()
    return [CustomerRead.model_validate(record) for record in records]


@router.get("/{customer_id}", response_model=CustomerRead)
def get_customer(
    customer_id: UUID,
    _principal=Depends(require_permission("customers:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> CustomerRead:
    customer = session.get(Customer, customer_id)
    if customer is None:
        raise _not_found()
    return CustomerRead.model_validate(customer)


@router.put("/{customer_id}", response_model=CustomerRead)
def update_customer(
    customer_id: UUID,
    payload: CustomerUpdate,
    administrator: User = Depends(require_permission("customers:update")),
    session: Session = Depends(get_db_session, scope="function"),
) -> CustomerRead:
    customer = session.scalar(
        select(Customer).where(Customer.id == customer_id).with_for_update()
    )
    if customer is None:
        raise _not_found()
    values = payload.model_dump()
    changed_fields = [
        field for field, value in values.items() if getattr(customer, field) != value
    ]
    try:
        with session.begin_nested():
            for field, value in values.items():
                setattr(customer, field, value)
            session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc
    if changed_fields:
        _audit(
            session,
            administrator,
            customer,
            "customer.updated",
            changed_fields,
        )
    return CustomerRead.model_validate(customer)


def _deactivate_customer(
    session: Session, administrator: User, customer_id: UUID
) -> Customer:
    customer = session.scalar(
        select(Customer).where(Customer.id == customer_id).with_for_update()
    )
    if customer is None:
        raise _not_found()
    if customer.is_active:
        customer.is_active = False
        session.flush()
        _audit(session, administrator, customer, "customer.deactivated", ["is_active"])
    return customer


@router.patch("/{customer_id}/deactivate", response_model=CustomerRead)
def deactivate_customer(
    customer_id: UUID,
    administrator: User = Depends(require_permission("customers:deactivate")),
    session: Session = Depends(get_db_session, scope="function"),
) -> CustomerRead:
    customer = _deactivate_customer(session, administrator, customer_id)
    return CustomerRead.model_validate(customer)


@router.delete("/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_customer(
    customer_id: UUID,
    administrator: User = Depends(require_permission("customers:deactivate")),
    session: Session = Depends(get_db_session, scope="function"),
) -> Response:
    """DELETE is a soft delete: retain the customer and audit history."""
    _deactivate_customer(session, administrator, customer_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
