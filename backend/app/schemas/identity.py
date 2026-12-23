"""Validated identity request and response schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.company_profile import CompanyProfileCreate, CompanyProfileRead


class CredentialsBase(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class LoginRequest(CredentialsBase):
    """Credentials submitted to the login endpoint."""


def _trim_optional(value: object) -> object:
    return value.strip() or None if isinstance(value, str) else value


class SelfProfileUpdate(BaseModel):
    """Fields an employee may change on their own account."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=50)

    @field_validator("full_name", "phone", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        return _trim_optional(value)


class UserProfileUpdate(SelfProfileUpdate):
    """Administrator-managed employee profile; a full replacement."""

    job_title: str | None = Field(default=None, max_length=120)

    @field_validator("job_title", mode="before")
    @classmethod
    def trim_job_title(cls, value: object) -> object:
        return _trim_optional(value)


class UserCreate(CredentialsBase, UserProfileUpdate):
    """Administrator-created account; users cannot select their own role.

    Every account receives the standard ``user`` role. Additional roles may be
    assigned at creation only by a caller who may manage roles.
    """

    password: str = Field(min_length=12, max_length=128)
    role_ids: list[UUID] = Field(default_factory=list, max_length=20)


class UserRead(BaseModel):
    """Public user fields; never includes password hashes or tokens."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    full_name: str | None = None
    job_title: str | None = None
    phone: str | None = None
    is_active: bool
    role_names: list[str] = Field(default_factory=list)
    created_at: datetime


class CurrentUserRead(UserRead):
    """The signed-in account with the permission codes the API will honour."""

    permissions: list[str]


class PasswordResetLinkResponse(BaseModel):
    """A single-use reset token, shown once to the administrator who created it."""

    token: str
    expires_at: datetime


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=12, max_length=128)


class PasswordResetResponse(BaseModel):
    status: Literal["password_reset"] = "password_reset"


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
    administrator_full_name: str | None = Field(default=None, max_length=200)

    @field_validator("administrator_full_name", mode="before")
    @classmethod
    def trim_full_name(cls, value: object) -> object:
        return _trim_optional(value)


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
