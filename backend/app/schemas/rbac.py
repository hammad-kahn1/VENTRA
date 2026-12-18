"""Role and permission management request and response schemas."""

import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


_PERMISSION_CODE = re.compile(r"^[a-z][a-z0-9_]*:[a-z][a-z0-9_]*$")


class RoleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value or any(character.isspace() for character in value):
            raise ValueError("Role name must be a non-empty word.")
        return value


class RoleUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value or any(character.isspace() for character in value):
            raise ValueError("Role name must be a non-empty word.")
        return value


class RoleRead(BaseModel):
    id: UUID
    name: str
    description: str | None
    permission_codes: list[str]


class PermissionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    description: str | None


class PermissionAssignment(BaseModel):
    permission_code: str = Field(min_length=3, max_length=128)

    @field_validator("permission_code")
    @classmethod
    def validate_code(cls, value: str) -> str:
        value = value.strip()
        if not _PERMISSION_CODE.fullmatch(value):
            raise ValueError("Permission code has an invalid format.")
        return value


class UserRoleAssignment(BaseModel):
    role_id: UUID


class UserRolesRead(BaseModel):
    user_id: UUID
    role_ids: list[UUID]
    role_names: list[str]


class RoleMutationResult(BaseModel):
    status: str

