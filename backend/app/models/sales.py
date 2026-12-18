"""Quotation and sales-order documents with line-item snapshots."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class SalesDocumentCounter(Base):
    """Transactional counter rows used to generate unique document numbers."""

    __tablename__ = "sales_document_counters"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('quotation', 'sales_order')",
            name="ck_sales_document_counters_type",
        ),
        CheckConstraint("next_value > 0", name="ck_sales_document_counters_next_value"),
    )

    document_type: Mapped[str] = mapped_column(String(24), primary_key=True)
    next_value: Mapped[int] = mapped_column(BigInteger, nullable=False)


class Quotation(Base):
    """A quotation for one active customer, initially created as a draft."""

    __tablename__ = "quotations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'sent', 'accepted', 'rejected', 'expired')",
            name="ck_quotations_status",
        ),
        CheckConstraint("total_amount >= 0", name="ck_quotations_total_nonnegative"),
        UniqueConstraint("quote_number", name="uq_quotations_quote_number"),
        Index("ix_quotations_customer_created", "customer_id", "created_at"),
        Index("ix_quotations_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    quote_number: Mapped[str] = mapped_column(String(32), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'draft'"))
    valid_until: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(25, 2), nullable=False, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    lines: Mapped[list["QuotationLine"]] = relationship(
        cascade="all, delete-orphan", order_by="QuotationLine.line_number"
    )


class QuotationLine(Base):
    """A quotation line with a copied unit price and computed line total."""

    __tablename__ = "quotation_lines"
    __table_args__ = (
        CheckConstraint("line_number > 0", name="ck_quotation_lines_line_number_positive"),
        CheckConstraint("quantity > 0", name="ck_quotation_lines_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_quotation_lines_unit_price_nonnegative"),
        CheckConstraint("line_total >= 0", name="ck_quotation_lines_total_nonnegative"),
        CheckConstraint(
            "line_total = round(quantity * unit_price, 2)",
            name="ck_quotation_lines_total_matches_price",
        ),
        UniqueConstraint("quotation_id", "line_number", name="uq_quotation_lines_number"),
        Index("ix_quotation_lines_product_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    quotation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False
    )
    line_number: Mapped[int] = mapped_column(BigInteger, nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(24, 2), nullable=False)


class SalesOrder(Base):
    """An order generated from one accepted quotation."""

    __tablename__ = "sales_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled', 'completed')",
            name="ck_sales_orders_status",
        ),
        CheckConstraint("total_amount >= 0", name="ck_sales_orders_total_nonnegative"),
        UniqueConstraint("order_number", name="uq_sales_orders_order_number"),
        UniqueConstraint("quotation_id", name="uq_sales_orders_quotation_id"),
        Index("ix_sales_orders_customer_created", "customer_id", "created_at"),
        Index("ix_sales_orders_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_number: Mapped[str] = mapped_column(String(32), nullable=False)
    quotation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quotations.id", ondelete="RESTRICT"), nullable=False
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'pending'"))
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(25, 2), nullable=False, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    lines: Mapped[list["SalesOrderLine"]] = relationship(
        cascade="all, delete-orphan", order_by="SalesOrderLine.line_number"
    )


class SalesOrderLine(Base):
    """A line copied from an accepted quotation into its order."""

    __tablename__ = "sales_order_lines"
    __table_args__ = (
        CheckConstraint("line_number > 0", name="ck_sales_order_lines_line_number_positive"),
        CheckConstraint("quantity > 0", name="ck_sales_order_lines_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_sales_order_lines_unit_price_nonnegative"),
        CheckConstraint("line_total >= 0", name="ck_sales_order_lines_total_nonnegative"),
        CheckConstraint(
            "line_total = round(quantity * unit_price, 2)",
            name="ck_sales_order_lines_total_matches_price",
        ),
        UniqueConstraint("sales_order_id", "line_number", name="uq_sales_order_lines_number"),
        Index("ix_sales_order_lines_product_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sales_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sales_orders.id", ondelete="CASCADE"), nullable=False
    )
    line_number: Mapped[int] = mapped_column(BigInteger, nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(24, 2), nullable=False)
