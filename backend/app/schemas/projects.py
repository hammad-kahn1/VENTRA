"""Request and response schemas for projects and tasks."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ProjectStatus = Literal["planned", "active", "on_hold", "completed", "cancelled"]
TaskStatus = Literal["todo", "in_progress", "done"]
TaskPriority = Literal["low", "medium", "high"]


def _trim(value: object) -> object:
    return value.strip() or None if isinstance(value, str) else value


class ProjectInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    customer_id: UUID | None = None
    manager_id: UUID | None = None
    status: ProjectStatus = "planned"
    start_date: date | None = None
    due_date: date | None = None
    budget: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)

    @field_validator("code", "name", "description", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        return _trim(value)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.upper()

    @model_validator(mode="after")
    def validate_dates(self) -> "ProjectInput":
        if self.start_date and self.due_date and self.due_date < self.start_date:
            raise ValueError("Due date cannot be before the start date.")
        return self


class ProjectRead(ProjectInput):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    task_count: int = 0
    completed_task_count: int = 0
    created_at: datetime
    updated_at: datetime


class TaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    status: TaskStatus = "todo"
    priority: TaskPriority = "medium"
    assignee_id: UUID | None = None
    due_date: date | None = None

    @field_validator("title", "description", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        return _trim(value)


class TaskRead(TaskInput):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class MyTaskRead(TaskRead):
    """A task assigned to the caller, with enough project context to show it alone."""

    project_code: str
    project_name: str
    project_status: ProjectStatus


class TaskStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TaskStatus
