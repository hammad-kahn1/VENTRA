"""Request and response validation for inventory balances and movements."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class InventoryMovementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    transaction_date: AwareDatetime | None = None
    reference: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("reference", "notes", mode="before")
    @classmethod
    def trim_optional_text(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value


class InventoryBalanceRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID
    sku: str
    product_name: str
    quantity: Decimal
    updated_at: datetime


class InventoryTransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    product_id: UUID
    actor_id: UUID | None
    sales_order_id: UUID | None = None
    transaction_type: str
    quantity: Decimal
    transaction_date: datetime
    reference: str | None
    notes: str | None
    created_at: datetime
