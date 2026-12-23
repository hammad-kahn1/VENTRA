"""Supplier master data endpoints with soft-deactivation semantics."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import require_permission
from app.database.session import get_db_session
from app.models.identity import User
from app.models.supplier import Supplier
from app.schemas.supplier import SupplierCreate, SupplierRead, SupplierUpdate
from app.services.audit import record_audit_event

router = APIRouter()


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Supplier not found.")


def _conflict() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="A supplier with this name already exists.",
    )


def _audit(
    session: Session,
    actor: User,
    supplier: Supplier,
    action: str,
    changed_fields: list[str],
) -> None:
    record_audit_event(
        session,
        actor_id=actor.id,
        action=action,
        entity_type="supplier",
        entity_id=supplier.id,
        metadata={"changed_fields": changed_fields},
    )


@router.post("", response_model=SupplierRead, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreate,
    administrator: User = Depends(require_permission("suppliers:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SupplierRead:
    supplier = Supplier(**payload.model_dump())
    try:
        with session.begin_nested():
            session.add(supplier)
            session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc
    _audit(
        session,
        administrator,
        supplier,
        "supplier.created",
        list(payload.model_dump()),
    )
    return SupplierRead.model_validate(supplier)


@router.get("", response_model=list[SupplierRead])
def list_suppliers(
    _principal=Depends(require_permission("suppliers:read")),
    session: Session = Depends(get_db_session, scope="function"),
    is_active: bool | None = None,
    q: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[SupplierRead]:
    statement = select(Supplier)
    if is_active is not None:
        statement = statement.where(Supplier.is_active.is_(is_active))
    if q:
        pattern = f"%{q.strip()}%"
        statement = statement.where(
            or_(
                Supplier.name.ilike(pattern),
                Supplier.contact_person.ilike(pattern),
                Supplier.email.ilike(pattern),
            )
        )
    records = session.scalars(
        statement.order_by(Supplier.name).limit(limit).offset(offset)
    ).all()
    return [SupplierRead.model_validate(record) for record in records]


@router.get("/{supplier_id}", response_model=SupplierRead)
def get_supplier(
    supplier_id: UUID,
    _principal=Depends(require_permission("suppliers:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SupplierRead:
    supplier = session.get(Supplier, supplier_id)
    if supplier is None:
        raise _not_found()
    return SupplierRead.model_validate(supplier)


@router.put("/{supplier_id}", response_model=SupplierRead)
def update_supplier(
    supplier_id: UUID,
    payload: SupplierUpdate,
    administrator: User = Depends(require_permission("suppliers:update")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SupplierRead:
    supplier = session.scalar(
        select(Supplier).where(Supplier.id == supplier_id).with_for_update()
    )
    if supplier is None:
        raise _not_found()
    values = payload.model_dump()
    changed_fields = [
        field for field, value in values.items() if getattr(supplier, field) != value
    ]
    try:
        with session.begin_nested():
            for field, value in values.items():
                setattr(supplier, field, value)
            session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc
    if changed_fields:
        _audit(
            session,
            administrator,
            supplier,
            "supplier.updated",
            changed_fields,
        )
    return SupplierRead.model_validate(supplier)


def _deactivate_supplier(
    session: Session, administrator: User, supplier_id: UUID
) -> Supplier:
    supplier = session.scalar(
        select(Supplier).where(Supplier.id == supplier_id).with_for_update()
    )
    if supplier is None:
        raise _not_found()
    if supplier.is_active:
        supplier.is_active = False
        session.flush()
        _audit(session, administrator, supplier, "supplier.deactivated", ["is_active"])
    return supplier


@router.patch("/{supplier_id}/deactivate", response_model=SupplierRead)
def deactivate_supplier(
    supplier_id: UUID,
    administrator: User = Depends(require_permission("suppliers:deactivate")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SupplierRead:
    supplier = _deactivate_supplier(session, administrator, supplier_id)
    return SupplierRead.model_validate(supplier)


@router.delete("/{supplier_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_supplier(
    supplier_id: UUID,
    administrator: User = Depends(require_permission("suppliers:deactivate")),
    session: Session = Depends(get_db_session, scope="function"),
) -> Response:
    """DELETE is a soft delete: retain the supplier and audit history."""
    _deactivate_supplier(session, administrator, supplier_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
