"""Request and response schemas for supplier orders and goods receipts."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

PurchaseOrderStatus = Literal[
    "draft", "submitted", "approved", "partially_received", "received", "cancelled"
]


class PurchasingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PurchaseOrderLineInput(PurchasingInput):
    product_id: UUID
    quantity_ordered: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    unit_cost: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class PurchaseOrderCreate(PurchasingInput):
    supplier_id: UUID
    order_date: date = Field(default_factory=date.today)
    expected_date: date | None = None
    notes: str | None = Field(default=None, max_length=4000)
    lines: list[PurchaseOrderLineInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_expected_date(self) -> "PurchaseOrderCreate":
        if self.expected_date is not None and self.expected_date < self.order_date:
            raise ValueError("Expected date cannot be before the order date.")
        return self

    @field_validator("notes", mode="before")
    @classmethod
    def trim_notes(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value


class PurchaseOrderUpdate(PurchaseOrderCreate):
    """Full replacement fields for a draft purchase order."""


class PurchaseOrderLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    line_number: int
    product_id: UUID
    quantity_ordered: Decimal
    quantity_received: Decimal
    unit_cost: Decimal
    line_total: Decimal


class PurchaseOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    order_number: str
    supplier_id: UUID
    status: PurchaseOrderStatus
    order_date: date
    expected_date: date | None
    notes: str | None
    total_amount: Decimal
    submitted_at: datetime | None
    approved_at: datetime | None
    cancelled_at: datetime | None
    lines: list[PurchaseOrderLineRead]
    created_at: datetime
    updated_at: datetime


class GoodsReceiptLineCreate(PurchasingInput):
    purchase_order_line_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=3)


class GoodsReceiptCreate(PurchasingInput):
    received_at: AwareDatetime | None = None
    reference: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    lines: list[GoodsReceiptLineCreate] = Field(min_length=1, max_length=100)

    @field_validator("reference", "notes", mode="before")
    @classmethod
    def trim_optional_text(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value

    @model_validator(mode="after")
    def require_unique_order_lines(self) -> "GoodsReceiptCreate":
        line_ids = [line.purchase_order_line_id for line in self.lines]
        if len(set(line_ids)) != len(line_ids):
            raise ValueError("A purchase-order line can appear only once in a receipt.")
        return self


class GoodsReceiptLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    purchase_order_line_id: UUID
    inventory_transaction_id: UUID
    quantity: Decimal


class GoodsReceiptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    receipt_number: str
    purchase_order_id: UUID
    actor_id: UUID | None
    received_at: datetime
    reference: str | None
    notes: str | None
    lines: list[GoodsReceiptLineRead]
    created_at: datetime

