"""Supplier bills and append-only outgoing payment history."""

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


class SupplierBillCounter(Base):
    """Database-updated sequence for unique supplier bill numbers."""

    __tablename__ = "supplier_bill_counters"
    __table_args__ = (
        CheckConstraint("document_type = 'supplier_bill'", name="ck_supplier_bill_counter_type"),
        CheckConstraint("next_value > 0", name="ck_supplier_bill_counter_next_value"),
    )

    document_type: Mapped[str] = mapped_column(String(24), primary_key=True)
    next_value: Mapped[int] = mapped_column(BigInteger, nullable=False)


class SupplierBill(Base):
    """A supplier liability with frozen line details and an accounted balance."""

    __tablename__ = "supplier_bills"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'issued', 'partially_paid', 'paid', 'cancelled')",
            name="ck_supplier_bills_status",
        ),
        CheckConstraint("total_amount >= 0", name="ck_supplier_bills_total_nonnegative"),
        CheckConstraint(
            "amount_paid >= 0 AND amount_paid <= total_amount",
            name="ck_supplier_bills_amount_paid_range",
        ),
        CheckConstraint("due_date >= bill_date", name="ck_supplier_bills_due_date"),
        CheckConstraint(
            "goods_receipt_id IS NULL OR purchase_order_id IS NOT NULL",
            name="ck_supplier_bills_receipt_requires_order",
        ),
        CheckConstraint(
            "status NOT IN ('draft', 'issued', 'cancelled') OR amount_paid = 0",
            name="ck_supplier_bills_unpaid_states",
        ),
        CheckConstraint(
            "status <> 'partially_paid' OR (amount_paid > 0 AND amount_paid < total_amount)",
            name="ck_supplier_bills_partial_balance",
        ),
        CheckConstraint(
            "status <> 'paid' OR amount_paid = total_amount",
            name="ck_supplier_bills_paid_balance",
        ),
        UniqueConstraint("bill_number", name="uq_supplier_bills_bill_number"),
        ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(
            ["purchase_order_id", "supplier_id"],
            ["purchase_orders.id", "purchase_orders.supplier_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["goods_receipt_id", "purchase_order_id"],
            ["goods_receipts.id", "goods_receipts.purchase_order_id"],
            ondelete="RESTRICT",
        ),
        Index("ix_supplier_bills_supplier_date", "supplier_id", "bill_date"),
        Index("ix_supplier_bills_status_due_date", "status", "due_date"),
        Index(
            "uq_supplier_bills_supplier_reference_ci",
            "supplier_id",
            func.lower(text("supplier_invoice_reference")),
            unique=True,
            postgresql_where=text("supplier_invoice_reference IS NOT NULL"),
            sqlite_where=text("supplier_invoice_reference IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    bill_number: Mapped[str] = mapped_column(String(32), nullable=False)
    supplier_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    goods_receipt_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    supplier_invoice_reference: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'draft'"))
    bill_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(31, 2), nullable=False)
    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(31, 2), nullable=False, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    lines: Mapped[list["SupplierBillLine"]] = relationship(
        order_by="SupplierBillLine.line_number"
    )


class SupplierBillLine(Base):
    """Description and Decimal amounts frozen on a supplier bill."""

    __tablename__ = "supplier_bill_lines"
    __table_args__ = (
        CheckConstraint("line_number > 0", name="ck_supplier_bill_lines_number_positive"),
        CheckConstraint("length(trim(description)) > 0", name="ck_supplier_bill_lines_description"),
        CheckConstraint("quantity > 0", name="ck_supplier_bill_lines_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_supplier_bill_lines_price_nonnegative"),
        CheckConstraint("line_total >= 0", name="ck_supplier_bill_lines_total_nonnegative"),
        CheckConstraint(
            "line_total = round(quantity * unit_price, 2)",
            name="ck_supplier_bill_lines_total_matches_price",
        ),
        UniqueConstraint("bill_id", "line_number", name="uq_supplier_bill_lines_number"),
        ForeignKeyConstraint(["bill_id"], ["supplier_bills.id"], ondelete="RESTRICT"),
        Index("ix_supplier_bill_lines_bill_id", "bill_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    bill_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    line_number: Mapped[int] = mapped_column(BigInteger, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(29, 2), nullable=False)


class SupplierPayment(Base):
    """Immutable outgoing payment recorded against one issued supplier bill."""

    __tablename__ = "supplier_payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_supplier_payments_amount_positive"),
        CheckConstraint(
            "length(trim(idempotency_key)) > 0",
            name="ck_supplier_payments_idempotency_key_nonempty",
        ),
        UniqueConstraint("idempotency_key", name="uq_supplier_payments_idempotency_key"),
        UniqueConstraint("bill_id", "reference", name="uq_supplier_payments_bill_reference"),
        ForeignKeyConstraint(["bill_id"], ["supplier_bills.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        Index("ix_supplier_payments_bill_date", "bill_id", "payment_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    bill_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    reference: Mapped[str | None] = mapped_column(String(120))
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
