"""Read-only audit record schema."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AuditLogRead(BaseModel):
    """Public audit fields; metadata is restricted by the audit writer."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_id: UUID | None
    action: str
    entity_type: str
    entity_id: str | None
    occurred_at: datetime
    metadata: dict[str, Any] = Field(validation_alias="event_metadata")
