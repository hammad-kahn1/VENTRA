"""Validation and response schemas for the product catalog."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ProductType = Literal["inventory", "non_inventory", "service"]


class CatalogInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProductCategoryCreate(CatalogInput):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool = True

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("description", mode="before")
    @classmethod
    def trim_description(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value


class ProductCategoryRead(ProductCategoryCreate):
    model_config = ConfigDict(from_attributes=True, extra="forbid")
    id: UUID
    created_at: datetime
    updated_at: datetime


class UnitOfMeasureCreate(CatalogInput):
    code: str = Field(min_length=1, max_length=16)
    name: str = Field(min_length=1, max_length=80)
    symbol: str | None = Field(default=None, max_length=16)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool = True

    @field_validator("code", mode="before")
    @classmethod
    def normalize_code(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("name", "symbol", "description", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value


class UnitOfMeasureRead(UnitOfMeasureCreate):
    model_config = ConfigDict(from_attributes=True, extra="forbid")
    id: UUID
    created_at: datetime
    updated_at: datetime


class ProductCreate(CatalogInput):
    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    category_id: UUID | None = None
    unit_id: UUID
    product_type: ProductType
    is_active: bool = True
    tracks_inventory: bool = False
    reorder_level: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=3)

    @field_validator("sku", mode="before")
    @classmethod
    def normalize_sku(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("name", "description", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("name")
    @classmethod
    def require_name(cls, value: str) -> str:
        if not value:
            raise ValueError("Name cannot be blank.")
        return value

    @model_validator(mode="after")
    def validate_inventory_tracking(self) -> "ProductCreate":
        if self.product_type != "inventory" and self.tracks_inventory:
            raise ValueError("Only inventory products can track inventory.")
        if self.reorder_level is not None and not self.tracks_inventory:
            raise ValueError("A reorder level requires inventory tracking.")
        return self


class ProductRead(ProductCreate):
    model_config = ConfigDict(from_attributes=True, extra="forbid")
    id: UUID
    created_at: datetime
    updated_at: datetime
