"""Seed permission for server-side role and permission administration.

Revision ID: 20261218_11
Revises: 20261218_10
Create Date: 2026-12-18
"""

from typing import Sequence
import uuid

import sqlalchemy as sa
from alembic import op

revision: str = "20261218_11"
down_revision: str | None = "20261218_10"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
RBAC_PERMISSION_ID = uuid.UUID("00000000-0000-4000-8000-000000000066")
AUDIT_EVENT_ID = uuid.UUID("00000000-0000-4000-8000-000000000067")


def upgrade() -> None:
    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("code", sa.String(length=128)),
        sa.column("description", sa.String(length=255)),
    )
    op.bulk_insert(
        permissions,
        [{
            "id": RBAC_PERMISSION_ID,
            "code": "rbac:manage",
            "description": "Manage roles, permissions, and user role assignments",
        }],
    )
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid(as_uuid=True)),
        sa.column("permission_id", sa.Uuid(as_uuid=True)),
    )
    op.bulk_insert(
        role_permissions,
        [{"role_id": ADMIN_ROLE_ID, "permission_id": RBAC_PERMISSION_ID}],
    )
    op.execute(
        sa.text(
            "INSERT INTO audit_logs "
            "(id, actor_id, action, entity_type, entity_id, event_metadata) "
            "VALUES (:id, NULL, 'role.permission_assigned', 'role', :entity_id, "
            "CAST(:event_metadata AS json))"
        ).bindparams(
            id=AUDIT_EVENT_ID,
            entity_id=str(ADMIN_ROLE_ID),
            event_metadata='{"permission":"rbac:manage"}',
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM audit_logs WHERE id = :id").bindparams(id=AUDIT_EVENT_ID))
    op.execute(
        sa.text("DELETE FROM role_permissions WHERE role_id = :role_id AND permission_id = :permission_id")
        .bindparams(role_id=ADMIN_ROLE_ID, permission_id=RBAC_PERMISSION_ID)
    )
    op.execute(sa.text("DELETE FROM permissions WHERE id = :id").bindparams(id=RBAC_PERMISSION_ID))
