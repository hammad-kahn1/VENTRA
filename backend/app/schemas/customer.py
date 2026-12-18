"""Customer request and response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class CustomerInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    contact_person: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)
    billing_address: str | None = Field(default=None, max_length=2000)
    shipping_address: str | None = Field(default=None, max_length=2000)
    tax_id: str | None = Field(default=None, max_length=100)
    registration_number: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator(
        "name",
        "contact_person",
        "email",
        "phone",
        "billing_address",
        "shipping_address",
        "tax_id",
        "registration_number",
        "notes",
        mode="before",
    )
    @classmethod
    def trim_text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip()
        return normalized or None if not normalized else normalized

    @field_validator("name")
    @classmethod
    def require_name(cls, value: str) -> str:
        if not value:
            raise ValueError("Customer name cannot be blank.")
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> EmailStr | None:
        return value.lower() if value is not None else None


class CustomerCreate(CustomerInput):
    """Fields accepted when creating an active customer."""


class CustomerUpdate(CustomerInput):
    """Full replacement fields; active status is managed by deactivation."""


class CustomerRead(CustomerInput):
    """Customer response with lifecycle fields."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime
