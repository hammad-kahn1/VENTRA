"""Validated identity request and response schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.company_profile import CompanyProfileCreate, CompanyProfileRead


class CredentialsBase(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class LoginRequest(CredentialsBase):
    """Credentials submitted to the login endpoint."""


class UserCreate(CredentialsBase):
    """Administrator-created account; users cannot select their own role."""

    password: str = Field(min_length=12, max_length=128)


class UserRead(BaseModel):
    """Public user fields; never includes password hashes or tokens."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    is_active: bool
    created_at: datetime


class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class LogoutResponse(BaseModel):
    status: Literal["logged_out"] = "logged_out"


class PasswordChangeRequest(BaseModel):
    """Self-service password change; the current password is always required."""

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class PasswordChangeResponse(BaseModel):
    status: Literal["password_changed"] = "password_changed"


class InitialSetupRequest(BaseModel):
    """The one-time company and first administrator setup payload."""

    model_config = ConfigDict(extra="forbid")

    company: CompanyProfileCreate
    administrator_email: EmailStr
    administrator_password: str = Field(min_length=12, max_length=128)


class SetupStatusResponse(BaseModel):
    setup_required: bool
    company_profile_configured: bool


class InitialSetupResponse(BaseModel):
    """Company and administrator created by the one-time setup operation."""

    company: CompanyProfileRead
    administrator: UserRead
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
