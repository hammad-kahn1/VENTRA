"""Purchase orders and goods receipts for single-location inventory."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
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


class PurchaseDocumentCounter(Base):
    """Transactionally locked counters for purchase orders and receipts."""

    __tablename__ = "purchase_document_counters"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('purchase_order', 'goods_receipt')",
            name="ck_purchase_document_counters_type",
        ),
        CheckConstraint("next_value > 0", name="ck_purchase_document_counters_next_value"),
    )

    document_type: Mapped[str] = mapped_column(String(24), primary_key=True)
    next_value: Mapped[int] = mapped_column(BigInteger, nullable=False)


class PurchaseOrder(Base):
    """A supplier order whose receiving lifecycle is recorded separately."""

    __tablename__ = "purchase_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'submitted', 'approved', 'partially_received', 'received', 'cancelled')",
            name="ck_purchase_orders_status",
        ),
        CheckConstraint("total_amount >= 0", name="ck_purchase_orders_total_nonnegative"),
        UniqueConstraint("order_number", name="uq_purchase_orders_order_number"),
        UniqueConstraint("id", "supplier_id", name="uq_purchase_orders_id_supplier"),
        ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="RESTRICT"),
        Index("ix_purchase_orders_supplier_created", "supplier_id", "created_at"),
        Index("ix_purchase_orders_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_number: Mapped[str] = mapped_column(String(32), nullable=False)
    supplier_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default=text("'draft'"))
    order_date: Mapped[date] = mapped_column(Date, nullable=False, server_default=func.current_date())
    expected_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(31, 2), nullable=False, server_default=text("0")
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    lines: Mapped[list["PurchaseOrderLine"]] = relationship(
        cascade="all, delete-orphan", order_by="PurchaseOrderLine.line_number"
    )


class PurchaseOrderLine(Base):
    """Ordered quantity, received aggregate, and price snapshot for one product."""

    __tablename__ = "purchase_order_lines"
    __table_args__ = (
        CheckConstraint("line_number > 0", name="ck_purchase_order_lines_line_number_positive"),
        CheckConstraint("quantity_ordered > 0", name="ck_purchase_order_lines_quantity_positive"),
        CheckConstraint("quantity_received >= 0", name="ck_purchase_order_lines_received_nonnegative"),
        CheckConstraint(
            "quantity_received <= quantity_ordered",
            name="ck_purchase_order_lines_received_not_over_ordered",
        ),
        CheckConstraint("unit_cost >= 0", name="ck_purchase_order_lines_unit_cost_nonnegative"),
        CheckConstraint("line_total >= 0", name="ck_purchase_order_lines_total_nonnegative"),
        CheckConstraint(
            "line_total = round(quantity_ordered * unit_cost, 2)",
            name="ck_purchase_order_lines_total_matches_cost",
        ),
        UniqueConstraint("purchase_order_id", "line_number", name="uq_purchase_order_lines_number"),
        UniqueConstraint("id", "purchase_order_id", name="uq_purchase_order_lines_id_order"),
        ForeignKeyConstraint(
            ["purchase_order_id"], ["purchase_orders.id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        Index("ix_purchase_order_lines_product_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    line_number: Mapped[int] = mapped_column(BigInteger, nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    quantity_ordered: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    quantity_received: Mapped[Decimal] = mapped_column(
        Numeric(18, 3), nullable=False, server_default=text("0")
    )
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(29, 2), nullable=False)


class GoodsReceipt(Base):
    """An idempotently submitted receipt event for a purchase order."""

    __tablename__ = "goods_receipts"
    __table_args__ = (
        UniqueConstraint("receipt_number", name="uq_goods_receipts_receipt_number"),
        UniqueConstraint("idempotency_key", name="uq_goods_receipts_idempotency_key"),
        UniqueConstraint("id", "purchase_order_id", name="uq_goods_receipts_id_order"),
        ForeignKeyConstraint(
            ["purchase_order_id"], ["purchase_orders.id"], ondelete="RESTRICT"
        ),
        ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        Index("ix_goods_receipts_order_received", "purchase_order_id", "received_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    receipt_number: Mapped[str] = mapped_column(String(32), nullable=False)
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    lines: Mapped[list["GoodsReceiptLine"]] = relationship(
        cascade="all, delete-orphan", order_by="GoodsReceiptLine.id"
    )


class GoodsReceiptLine(Base):
    """A received quantity linked to its order line and stock-in ledger entry."""

    __tablename__ = "goods_receipt_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_goods_receipt_lines_quantity_positive"),
        UniqueConstraint(
            "receipt_id", "purchase_order_line_id", name="uq_goods_receipt_lines_order_line"
        ),
        UniqueConstraint("inventory_transaction_id", name="uq_goods_receipt_lines_inventory_tx"),
        ForeignKeyConstraint(
            ["receipt_id", "purchase_order_id"],
            ["goods_receipts.id", "goods_receipts.purchase_order_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["purchase_order_line_id", "purchase_order_id"],
            ["purchase_order_lines.id", "purchase_order_lines.purchase_order_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["inventory_transaction_id"],
            ["inventory_transactions.id"],
            ondelete="RESTRICT",
        ),
        Index("ix_goods_receipt_lines_po_line", "purchase_order_line_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    receipt_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    purchase_order_line_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    inventory_transaction_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
