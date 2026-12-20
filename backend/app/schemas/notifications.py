"""Validated per-user notification preference payloads."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificationPreferencesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email_enabled: bool
    in_app_enabled: bool


class NotificationPreferencesRead(NotificationPreferencesUpdate):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    updated_at: datetime | None
