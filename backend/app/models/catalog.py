"""Product catalog categories, units of measure, and products."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class ProductCategory(Base):
    """A named grouping for catalog products."""

    __tablename__ = "product_categories"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_product_categories_name_nonempty"),
        UniqueConstraint("name", name="uq_product_categories_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class UnitOfMeasure(Base):
    """A unit used to describe product quantities."""

    __tablename__ = "units_of_measure"
    __table_args__ = (
        CheckConstraint("length(trim(code)) > 0", name="ck_units_of_measure_code_nonempty"),
        CheckConstraint("code = upper(code)", name="ck_units_of_measure_code_uppercase"),
        CheckConstraint("length(trim(name)) > 0", name="ck_units_of_measure_name_nonempty"),
        UniqueConstraint("code", name="uq_units_of_measure_code"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    symbol: Mapped[str | None] = mapped_column(String(16))
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Product(Base):
    """A catalog item; stock movements and warehouse quantities are out of scope."""

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("length(trim(sku)) > 0", name="ck_products_sku_nonempty"),
        CheckConstraint("sku = upper(sku)", name="ck_products_sku_uppercase"),
        CheckConstraint("length(trim(name)) > 0", name="ck_products_name_nonempty"),
        CheckConstraint(
            "product_type IN ('inventory', 'non_inventory', 'service')",
            name="ck_products_product_type",
        ),
        CheckConstraint(
            "product_type = 'inventory' OR tracks_inventory = false",
            name="ck_products_inventory_tracking_type",
        ),
        CheckConstraint(
            "reorder_level IS NULL OR (reorder_level >= 0 AND tracks_inventory = true)",
            name="ck_products_reorder_level_nonnegative",
        ),
        UniqueConstraint("sku", name="uq_products_sku"),
        Index("ix_products_category_id", "category_id"),
        Index("ix_products_unit_id", "unit_id"),
        Index("ix_products_is_active", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_categories.id", ondelete="RESTRICT")
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="RESTRICT"), nullable=False
    )
    product_type: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    tracks_inventory: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    reorder_level: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
