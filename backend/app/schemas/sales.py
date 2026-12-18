"""Validation and response schemas for quotations and sales orders."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

QuotationStatus = Literal["draft", "sent", "accepted", "rejected", "expired"]
SalesOrderStatus = Literal["pending", "confirmed", "cancelled", "completed"]


class SalesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SalesLineCreate(SalesInput):
    product_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    unit_price: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class SalesLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    line_number: int
    product_id: UUID
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


class QuotationCreate(SalesInput):
    customer_id: UUID
    valid_until: date | None = None
    notes: str | None = Field(default=None, max_length=4000)
    lines: list[SalesLineCreate] = Field(min_length=1, max_length=100)

    @field_validator("notes", mode="before")
    @classmethod
    def trim_notes(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value


class QuotationUpdate(QuotationCreate):
    """Full draft replacement; status remains separately controlled."""


class QuotationStatusUpdate(SalesInput):
    status: QuotationStatus


class QuotationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    quote_number: str
    customer_id: UUID
    status: QuotationStatus
    valid_until: date | None
    notes: str | None
    total_amount: Decimal
    lines: list[SalesLineRead]
    created_at: datetime
    updated_at: datetime


class SalesOrderStatusUpdate(SalesInput):
    status: SalesOrderStatus


class SalesOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    order_number: str
    quotation_id: UUID
    customer_id: UUID
    status: SalesOrderStatus
    total_amount: Decimal
    lines: list[SalesLineRead]
    created_at: datetime
    updated_at: datetime
