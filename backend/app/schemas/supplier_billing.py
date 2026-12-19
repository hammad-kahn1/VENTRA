"""Validation and response schemas for supplier bills and payments."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


SupplierBillStatus = Literal["draft", "issued", "partially_paid", "paid", "cancelled"]


class SupplierBillLineCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1, max_length=2000)
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    unit_price: Decimal = Field(ge=0, max_digits=14, decimal_places=2)

    @field_validator("description", mode="before")
    @classmethod
    def trim_description(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("description")
    @classmethod
    def require_description(cls, value: str) -> str:
        if not value:
            raise ValueError("Line description cannot be blank.")
        return value


class SupplierBillCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_id: UUID
    purchase_order_id: UUID | None = None
    goods_receipt_id: UUID | None = None
    supplier_invoice_reference: str | None = Field(default=None, max_length=120)
    bill_date: date = Field(default_factory=date.today)
    due_date: date
    lines: list[SupplierBillLineCreate] = Field(min_length=1, max_length=100)

    @field_validator("supplier_invoice_reference", mode="before")
    @classmethod
    def trim_invoice_reference(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_dates(self) -> "SupplierBillCreate":
        if self.due_date < self.bill_date:
            raise ValueError("Due date cannot precede bill date.")
        return self


class SupplierBillLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    line_number: int
    description: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


class SupplierBillRead(BaseModel):
    id: UUID
    bill_number: str
    supplier_id: UUID
    purchase_order_id: UUID | None
    goods_receipt_id: UUID | None
    supplier_invoice_reference: str | None
    status: SupplierBillStatus
    bill_date: date
    due_date: date
    total_amount: Decimal
    amount_paid: Decimal
    outstanding_amount: Decimal
    lines: list[SupplierBillLineRead]
    created_at: datetime
    updated_at: datetime


class SupplierPaymentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    payment_date: date
    reference: str | None = Field(default=None, max_length=120)

    @field_validator("reference", mode="before")
    @classmethod
    def trim_reference(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value


class SupplierPaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    bill_id: UUID
    amount: Decimal
    payment_date: date
    reference: str | None
    created_at: datetime
