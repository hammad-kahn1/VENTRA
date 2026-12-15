"""Add append-only audit events and administrator read permission.

Revision ID: 20261216_03
Revises: 20261216_02
Create Date: 2026-12-16
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261216_03"
down_revision: str | None = "20261216_02"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
AUDIT_READ_PERMISSION_ID = uuid.UUID("00000000-0000-4000-8000-000000000006")
MIGRATION_AUDIT_EVENT_ID = uuid.UUID("00000000-0000-4000-8000-000000000007")


def upgrade() -> None:
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=128), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("event_metadata", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_logs_occurred_at", "audit_logs", ["occurred_at"])
    op.create_index("ix_audit_logs_actor_occurred", "audit_logs", ["actor_id", "occurred_at"])
    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"])

    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("code", sa.String()),
        sa.column("description", sa.String()),
    )
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid(as_uuid=True)),
        sa.column("permission_id", sa.Uuid(as_uuid=True)),
    )
    op.bulk_insert(
        permissions,
        [
            {
                "id": AUDIT_READ_PERMISSION_ID,
                "code": "audit_logs:read",
                "description": "Read audit events",
            }
        ],
    )
    op.bulk_insert(
        role_permissions,
        [{"role_id": ADMIN_ROLE_ID, "permission_id": AUDIT_READ_PERMISSION_ID}],
    )
    op.execute(
        "INSERT INTO audit_logs "
        "(id, actor_id, action, entity_type, entity_id, event_metadata) VALUES "
        f"('{MIGRATION_AUDIT_EVENT_ID}', NULL, 'role.permission_assigned', 'role', "
        f"'{ADMIN_ROLE_ID}', '{{\"permission\":\"audit_logs:read\"}}'::json)"
    )


def downgrade() -> None:
    op.execute(
        sa.text("DELETE FROM role_permissions WHERE permission_id = :permission_id").bindparams(
            sa.bindparam("permission_id", type_=sa.Uuid()),
        ).params(permission_id=AUDIT_READ_PERMISSION_ID)
    )
    op.execute(
        sa.text("DELETE FROM permissions WHERE id = :permission_id")
        .bindparams(sa.bindparam("permission_id", type_=sa.Uuid()))
        .params(permission_id=AUDIT_READ_PERMISSION_ID)
    )
    op.drop_index("ix_audit_logs_entity", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor_occurred", table_name="audit_logs")
    op.drop_index("ix_audit_logs_occurred_at", table_name="audit_logs")
    op.drop_table("audit_logs")
