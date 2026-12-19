"""Authenticated read and permission-controlled product catalog endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import get_current_principal, require_permission
from app.database.session import get_db_session
from app.models.catalog import Product, ProductCategory, UnitOfMeasure
from app.models.inventory import InventoryBalance, InventoryTransaction
from app.models.identity import User
from app.models.purchasing import PurchaseOrder, PurchaseOrderLine
from app.models.sales import SalesOrder, SalesOrderLine
from app.schemas.catalog import (
    ProductCategoryCreate,
    ProductCategoryRead,
    ProductCreate,
    ProductRead,
    ProductType,
    UnitOfMeasureCreate,
    UnitOfMeasureRead,
)
from app.services.audit import record_audit_event

categories_router = APIRouter()
units_router = APIRouter()
products_router = APIRouter()


def _missing(entity: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{entity} not found.")


def _conflict() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Catalog value conflicts with an existing record or is in use.",
    )


def _audit(
    session: Session,
    actor: User,
    *,
    action: str,
    entity_type: str,
    entity_id: UUID,
    changed_fields: list[str] | None = None,
) -> None:
    metadata = {"changed_fields": changed_fields} if changed_fields is not None else None
    record_audit_event(
        session,
        actor_id=actor.id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        metadata=metadata,
    )


def _write_with_conflict(session: Session, record: object) -> None:
    try:
        with session.begin_nested():
            session.add(record)
            session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc


def _delete_with_conflict(session: Session, record: object) -> None:
    try:
        with session.begin_nested():
            session.delete(record)
            session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc


@categories_router.get("", response_model=list[ProductCategoryRead])
def list_categories(
    _principal=Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> list[ProductCategoryRead]:
    return [
        ProductCategoryRead.model_validate(row)
        for row in session.scalars(select(ProductCategory).order_by(ProductCategory.name)).all()
    ]


@categories_router.get("/{category_id}", response_model=ProductCategoryRead)
def get_category(
    category_id: UUID,
    _principal=Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> ProductCategoryRead:
    category = session.get(ProductCategory, category_id)
    if category is None:
        raise _missing("Product category")
    return ProductCategoryRead.model_validate(category)


@categories_router.post("", response_model=ProductCategoryRead, status_code=201)
def create_category(
    payload: ProductCategoryCreate,
    administrator: User = Depends(require_permission("product_categories:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> ProductCategoryRead:
    category = ProductCategory(**payload.model_dump())
    _write_with_conflict(session, category)
    _audit(
        session,
        administrator,
        action="product_category.created",
        entity_type="product_category",
        entity_id=category.id,
        changed_fields=list(payload.model_dump()),
    )
    return ProductCategoryRead.model_validate(category)


@categories_router.put("/{category_id}", response_model=ProductCategoryRead)
def update_category(
    category_id: UUID,
    payload: ProductCategoryCreate,
    administrator: User = Depends(require_permission("product_categories:update")),
    session: Session = Depends(get_db_session, scope="function"),
) -> ProductCategoryRead:
    category = session.get(ProductCategory, category_id)
    if category is None:
        raise _missing("Product category")
    values = payload.model_dump()
    changed = [key for key, value in values.items() if getattr(category, key) != value]
    try:
        with session.begin_nested():
            for key, value in values.items():
                setattr(category, key, value)
            session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc
    if changed:
        _audit(
            session,
            administrator,
            action="product_category.updated",
            entity_type="product_category",
            entity_id=category.id,
            changed_fields=changed,
        )
    return ProductCategoryRead.model_validate(category)


@categories_router.delete("/{category_id}", status_code=204)
def delete_category(
    category_id: UUID,
    administrator: User = Depends(require_permission("product_categories:delete")),
    session: Session = Depends(get_db_session, scope="function"),
) -> None:
    category = session.get(ProductCategory, category_id)
    if category is None:
        raise _missing("Product category")
    _delete_with_conflict(session, category)
    _audit(
        session,
        administrator,
        action="product_category.deleted",
        entity_type="product_category",
        entity_id=category_id,
    )


@units_router.get("", response_model=list[UnitOfMeasureRead])
def list_units(
    _principal=Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> list[UnitOfMeasureRead]:
    return [
        UnitOfMeasureRead.model_validate(row)
        for row in session.scalars(select(UnitOfMeasure).order_by(UnitOfMeasure.code)).all()
    ]


@units_router.get("/{unit_id}", response_model=UnitOfMeasureRead)
def get_unit(
    unit_id: UUID,
    _principal=Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> UnitOfMeasureRead:
    unit = session.get(UnitOfMeasure, unit_id)
    if unit is None:
        raise _missing("Unit of measure")
    return UnitOfMeasureRead.model_validate(unit)


@units_router.post("", response_model=UnitOfMeasureRead, status_code=201)
def create_unit(
    payload: UnitOfMeasureCreate,
    administrator: User = Depends(require_permission("units:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> UnitOfMeasureRead:
    unit = UnitOfMeasure(**payload.model_dump())
    _write_with_conflict(session, unit)
    _audit(
        session,
        administrator,
        action="unit_of_measure.created",
        entity_type="unit_of_measure",
        entity_id=unit.id,
        changed_fields=list(payload.model_dump()),
    )
    return UnitOfMeasureRead.model_validate(unit)


@units_router.put("/{unit_id}", response_model=UnitOfMeasureRead)
def update_unit(
    unit_id: UUID,
    payload: UnitOfMeasureCreate,
    administrator: User = Depends(require_permission("units:update")),
    session: Session = Depends(get_db_session, scope="function"),
) -> UnitOfMeasureRead:
    unit = session.get(UnitOfMeasure, unit_id)
    if unit is None:
        raise _missing("Unit of measure")
    values = payload.model_dump()
    changed = [key for key, value in values.items() if getattr(unit, key) != value]
    try:
        with session.begin_nested():
            for key, value in values.items():
                setattr(unit, key, value)
            session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc
    if changed:
        _audit(
            session,
            administrator,
            action="unit_of_measure.updated",
            entity_type="unit_of_measure",
            entity_id=unit.id,
            changed_fields=changed,
        )
    return UnitOfMeasureRead.model_validate(unit)


@units_router.delete("/{unit_id}", status_code=204)
def delete_unit(
    unit_id: UUID,
    administrator: User = Depends(require_permission("units:delete")),
    session: Session = Depends(get_db_session, scope="function"),
) -> None:
    unit = session.get(UnitOfMeasure, unit_id)
    if unit is None:
        raise _missing("Unit of measure")
    _delete_with_conflict(session, unit)
    _audit(
        session,
        administrator,
        action="unit_of_measure.deleted",
        entity_type="unit_of_measure",
        entity_id=unit_id,
    )


@products_router.get("", response_model=list[ProductRead])
def list_products(
    _principal=Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
    category_id: UUID | None = None,
    product_type: ProductType | None = None,
    is_active: bool | None = None,
    q: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ProductRead]:
    statement = select(Product)
    if category_id is not None:
        statement = statement.where(Product.category_id == category_id)
    if product_type is not None:
        statement = statement.where(Product.product_type == product_type)
    if is_active is not None:
        statement = statement.where(Product.is_active == is_active)
    if q:
        pattern = f"%{q.strip()}%"
        statement = statement.where(or_(Product.sku.ilike(pattern), Product.name.ilike(pattern)))
    statement = statement.order_by(Product.name, Product.sku).limit(limit).offset(offset)
    return [ProductRead.model_validate(row) for row in session.scalars(statement).all()]


@products_router.get("/{product_id}", response_model=ProductRead)
def get_product(
    product_id: UUID,
    _principal=Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> ProductRead:
    product = session.get(Product, product_id)
    if product is None:
        raise _missing("Product")
    return ProductRead.model_validate(product)


def _validate_product_references(
    session: Session, category_id: UUID | None, unit_id: UUID
) -> None:
    if category_id is not None and session.get(ProductCategory, category_id) is None:
        raise HTTPException(status_code=422, detail="Product category does not exist.")
    if session.get(UnitOfMeasure, unit_id) is None:
        raise HTTPException(status_code=422, detail="Unit of measure does not exist.")


@products_router.post("", response_model=ProductRead, status_code=201)
def create_product(
    payload: ProductCreate,
    administrator: User = Depends(require_permission("products:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> ProductRead:
    _validate_product_references(session, payload.category_id, payload.unit_id)
    product = Product(**payload.model_dump())
    _write_with_conflict(session, product)
    if product.tracks_inventory:
        session.add(InventoryBalance(product_id=product.id))
        session.flush()
    _audit(
        session,
        administrator,
        action="product.created",
        entity_type="product",
        entity_id=product.id,
        changed_fields=list(payload.model_dump()),
    )
    return ProductRead.model_validate(product)


@products_router.put("/{product_id}", response_model=ProductRead)
def update_product(
    product_id: UUID,
    payload: ProductCreate,
    administrator: User = Depends(require_permission("products:update")),
    session: Session = Depends(get_db_session, scope="function"),
) -> ProductRead:
    product = session.scalar(
        select(Product).where(Product.id == product_id).with_for_update()
    )
    if product is None:
        raise _missing("Product")
    _validate_product_references(session, payload.category_id, payload.unit_id)
    values = payload.model_dump()
    changed = [key for key, value in values.items() if getattr(product, key) != value]
    balance = session.get(InventoryBalance, product.id)
    if not payload.tracks_inventory and balance is not None and balance.quantity > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A product with positive inventory cannot stop tracking inventory.",
        )
    if not payload.tracks_inventory:
        outstanding_sales_order = session.scalar(
            select(SalesOrderLine.id)
            .join(SalesOrder, SalesOrder.id == SalesOrderLine.sales_order_id)
            .where(
                SalesOrderLine.product_id == product.id,
                SalesOrder.status.in_(["pending", "confirmed"]),
            )
            .limit(1)
        )
        if outstanding_sales_order is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A product on an open sales order must keep tracking inventory.",
            )
        outstanding_sales_fulfilment = session.scalar(
            select(InventoryTransaction.id)
            .join(SalesOrder, SalesOrder.id == InventoryTransaction.sales_order_id)
            .where(
                InventoryTransaction.product_id == product.id,
                InventoryTransaction.transaction_type == "stock_out",
                SalesOrder.status == "completed",
            )
            .limit(1)
        )
        if outstanding_sales_fulfilment is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A product on a fulfilled sales order must keep tracking inventory until the order is cancelled.",
            )
        outstanding_purchase_line = session.scalar(
            select(PurchaseOrderLine.id)
            .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderLine.purchase_order_id)
            .where(
                PurchaseOrderLine.product_id == product.id,
                PurchaseOrder.status.in_(["submitted", "approved", "partially_received"]),
                PurchaseOrderLine.quantity_received < PurchaseOrderLine.quantity_ordered,
            )
            .limit(1)
        )
        if outstanding_purchase_line is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A product with outstanding purchase quantities must keep tracking inventory.",
            )
    try:
        with session.begin_nested():
            for key, value in values.items():
                setattr(product, key, value)
            if payload.tracks_inventory and balance is None:
                session.add(InventoryBalance(product_id=product.id))
            elif not payload.tracks_inventory and balance is not None:
                session.delete(balance)
            session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc
    if changed:
        _audit(
            session,
            administrator,
            action="product.updated",
            entity_type="product",
            entity_id=product.id,
            changed_fields=changed,
        )
    return ProductRead.model_validate(product)


@products_router.delete("/{product_id}", status_code=204)
def delete_product(
    product_id: UUID,
    administrator: User = Depends(require_permission("products:delete")),
    session: Session = Depends(get_db_session, scope="function"),
) -> None:
    product = session.scalar(
        select(Product).where(Product.id == product_id).with_for_update()
    )
    if product is None:
        raise _missing("Product")
    balance = session.get(InventoryBalance, product.id)
    if balance is not None and balance.quantity > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A product with positive inventory cannot be deleted.",
        )
    try:
        with session.begin_nested():
            if balance is not None:
                session.delete(balance)
                session.flush()
            session.delete(product)
            session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc
    _audit(
        session,
        administrator,
        action="product.deleted",
        entity_type="product",
        entity_id=product_id,
    )
