"""Validation and response schemas for invoices and customer payments."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator


InvoiceStatus = Literal["draft", "issued", "partially_paid", "paid", "cancelled"]


class InvoiceGenerate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_date: date = Field(default_factory=date.today)
    due_date: date

    @model_validator(mode="after")
    def validate_dates(self) -> "InvoiceGenerate":
        if self.due_date < self.invoice_date:
            raise ValueError("Due date cannot precede invoice date.")
        return self


class InvoiceLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    line_number: int
    product_id: UUID
    sku: str
    product_name: str
    description: str | None
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


class InvoiceRead(BaseModel):
    id: UUID
    invoice_number: str
    sales_order_id: UUID
    customer_id: UUID
    status: InvoiceStatus
    invoice_date: date
    due_date: date
    total_amount: Decimal
    amount_paid: Decimal
    outstanding_amount: Decimal
    lines: list[InvoiceLineRead]
    created_at: datetime
    updated_at: datetime


class PaymentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    payment_date: date
    reference: str | None = Field(default=None, max_length=120)

    @field_validator("reference", mode="before")
    @classmethod
    def trim_reference(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    invoice_id: UUID
    amount: Decimal
    payment_date: date
    reference: str | None
    created_at: datetime

