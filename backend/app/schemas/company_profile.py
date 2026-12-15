"""Validated company profile request and response schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl, field_validator


class CompanyProfileFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: str = Field(min_length=1, max_length=200)
    legal_name: str | None = Field(default=None, max_length=250)
    registration_number: str | None = Field(default=None, max_length=100)
    tax_id: str | None = Field(default=None, max_length=100)
    email: EmailStr | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)
    website: HttpUrl | None = Field(default=None, max_length=2048)
    business_address: str | None = Field(default=None, max_length=2000)

    @field_validator("company_name", mode="before")
    @classmethod
    def trim_company_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator(
        "legal_name",
        "registration_number",
        "tax_id",
        "email",
        "phone",
        "website",
        "business_address",
        mode="before",
    )
    @classmethod
    def trim_optional_fields(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value


class CompanyProfileCreate(CompanyProfileFields):
    """Fields for creating the one company profile."""


class CompanyProfileUpdate(CompanyProfileFields):
    """Full replacement fields for updating the company profile."""


class CompanyProfileRead(CompanyProfileFields):
    """Public company details with database-managed timestamps."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: int
    created_at: datetime
    updated_at: datetime
