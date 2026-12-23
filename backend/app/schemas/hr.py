"""Request and response schemas for departments, employees and leave."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

EmploymentType = Literal["full_time", "part_time", "contractor", "intern"]
EmployeeStatus = Literal["active", "on_leave", "terminated"]
LeaveType = Literal["annual", "sick", "unpaid", "parental", "other"]
LeaveStatus = Literal["pending", "approved", "rejected", "cancelled"]


def _trim(value: object) -> object:
    return value.strip() or None if isinstance(value, str) else value


class HrInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DepartmentInput(HrInput):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool = True

    @field_validator("name", "description", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        return _trim(value)


class DepartmentRead(DepartmentInput):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    employee_count: int = 0
    created_at: datetime
    updated_at: datetime


class EmployeeInput(HrInput):
    employee_number: str = Field(min_length=1, max_length=32)
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)
    job_title: str | None = Field(default=None, max_length=120)
    department_id: UUID | None = None
    user_id: UUID | None = None
    employment_type: EmploymentType = "full_time"
    status: EmployeeStatus = "active"
    hire_date: date
    termination_date: date | None = None
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator(
        "employee_number", "full_name", "email", "phone", "job_title", "notes", mode="before"
    )
    @classmethod
    def trim_text(cls, value: object) -> object:
        return _trim(value)

    @field_validator("employee_number")
    @classmethod
    def normalize_number(cls, value: str) -> str:
        return value.upper()

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> EmailStr | None:
        return value.lower() if value is not None else None

    @model_validator(mode="after")
    def validate_dates(self) -> "EmployeeInput":
        if self.status == "terminated" and self.termination_date is None:
            raise ValueError("A terminated employee needs a termination date.")
        if self.status != "terminated" and self.termination_date is not None:
            raise ValueError("Only terminated employees can have a termination date.")
        if self.termination_date is not None and self.termination_date < self.hire_date:
            raise ValueError("Termination date cannot be before the hire date.")
        return self


class EmployeeRead(EmployeeInput):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime


class LeaveRequestCreate(HrInput):
    leave_type: LeaveType
    start_date: date
    end_date: date
    reason: str | None = Field(default=None, max_length=2000)

    @field_validator("reason", mode="before")
    @classmethod
    def trim_reason(cls, value: object) -> object:
        return _trim(value)

    @model_validator(mode="after")
    def validate_range(self) -> "LeaveRequestCreate":
        if self.end_date < self.start_date:
            raise ValueError("End date cannot be before the start date.")
        if (self.end_date - self.start_date).days >= 366:
            raise ValueError("A leave request cannot exceed one year.")
        return self


class LeaveRequestForEmployee(LeaveRequestCreate):
    employee_id: UUID


class LeaveDecision(HrInput):
    decision_note: str | None = Field(default=None, max_length=2000)

    @field_validator("decision_note", mode="before")
    @classmethod
    def trim_note(cls, value: object) -> object:
        return _trim(value)


class LeaveRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    employee_id: UUID
    leave_type: LeaveType
    start_date: date
    end_date: date
    days: Decimal
    reason: str | None
    status: LeaveStatus
    requested_by: UUID | None
    decided_by: UUID | None
    decided_at: datetime | None
    decision_note: str | None
    created_at: datetime
    updated_at: datetime
