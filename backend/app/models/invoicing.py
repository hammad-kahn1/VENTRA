"""Customer invoices and immutable payment history."""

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


class InvoiceDocumentCounter(Base):
    """Database-locked invoice number sequence."""

    __tablename__ = "invoice_document_counters"
    __table_args__ = (
        CheckConstraint("document_type = 'invoice'", name="ck_invoice_document_counter_type"),
        CheckConstraint("next_value > 0", name="ck_invoice_document_counter_next_value"),
    )

    document_type: Mapped[str] = mapped_column(String(24), primary_key=True)
    next_value: Mapped[int] = mapped_column(BigInteger, nullable=False)


class CustomerInvoice(Base):
    """An immutable line snapshot and tracked balance for one sales order."""

    __tablename__ = "customer_invoices"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'issued', 'partially_paid', 'paid', 'cancelled')",
            name="ck_customer_invoices_status",
        ),
        CheckConstraint("total_amount >= 0", name="ck_customer_invoices_total_nonnegative"),
        CheckConstraint(
            "amount_paid >= 0 AND amount_paid <= total_amount",
            name="ck_customer_invoices_amount_paid_range",
        ),
        CheckConstraint("due_date >= invoice_date", name="ck_customer_invoices_due_date"),
        CheckConstraint(
            "status NOT IN ('draft', 'issued', 'cancelled') OR amount_paid = 0",
            name="ck_customer_invoices_unpaid_states",
        ),
        CheckConstraint(
            "status <> 'partially_paid' OR (amount_paid > 0 AND amount_paid < total_amount)",
            name="ck_customer_invoices_partial_balance",
        ),
        CheckConstraint(
            "status <> 'paid' OR amount_paid = total_amount",
            name="ck_customer_invoices_paid_balance",
        ),
        UniqueConstraint("invoice_number", name="uq_customer_invoices_invoice_number"),
        UniqueConstraint("sales_order_id", name="uq_customer_invoices_sales_order_id"),
        Index("ix_customer_invoices_customer_date", "customer_id", "invoice_date"),
        Index("ix_customer_invoices_status_due_date", "status", "due_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    invoice_number: Mapped[str] = mapped_column(String(32), nullable=False)
    sales_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sales_orders.id", ondelete="RESTRICT"), nullable=False
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'draft'"))
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(25, 2), nullable=False)
    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(25, 2), nullable=False, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    lines: Mapped[list["CustomerInvoiceLine"]] = relationship(
        order_by="CustomerInvoiceLine.line_number"
    )


class CustomerInvoiceLine(Base):
    """Product and price information frozen when the invoice is generated."""

    __tablename__ = "customer_invoice_lines"
    __table_args__ = (
        CheckConstraint("line_number > 0", name="ck_customer_invoice_lines_number_positive"),
        CheckConstraint("quantity > 0", name="ck_customer_invoice_lines_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_customer_invoice_lines_price_nonnegative"),
        CheckConstraint("line_total >= 0", name="ck_customer_invoice_lines_total_nonnegative"),
        CheckConstraint(
            "line_total = round(quantity * unit_price, 2)",
            name="ck_customer_invoice_lines_total_matches_price",
        ),
        UniqueConstraint("invoice_id", "line_number", name="uq_customer_invoice_lines_number"),
        Index("ix_customer_invoice_lines_product_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_invoices.id", ondelete="RESTRICT"), nullable=False
    )
    line_number: Mapped[int] = mapped_column(BigInteger, nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(24, 2), nullable=False)


class CustomerPayment(Base):
    """Append-only receipt against a customer invoice."""

    __tablename__ = "customer_payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_customer_payments_amount_positive"),
        CheckConstraint(
            "length(trim(idempotency_key)) > 0",
            name="ck_customer_payments_idempotency_key_nonempty",
        ),
        UniqueConstraint("idempotency_key", name="uq_customer_payments_idempotency_key"),
        UniqueConstraint("invoice_id", "reference", name="uq_customer_payments_invoice_reference"),
        Index("ix_customer_payments_invoice_date", "invoice_id", "payment_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_invoices.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    reference: Mapped[str | None] = mapped_column(String(120))
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
