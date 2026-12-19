"""Add access-token versioning and user administration permissions.

Revision ID: 20261219_16
Revises: 20261219_15
Create Date: 2026-12-19
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261219_16"
down_revision: str | None = "20261219_15"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
PERMISSIONS = (
    (uuid.UUID("00000000-0000-4000-8000-000000000108"), "users:read", "List and view user accounts"),
    (uuid.UUID("00000000-0000-4000-8000-000000000109"), "users:manage", "Activate and deactivate user accounts"),
)
AUDIT_EVENT_IDS = tuple(
    uuid.UUID(f"00000000-0000-4000-8000-{value:012d}") for value in range(110, 112)
)


def upgrade() -> None:
    # Existing rows receive 0, matching the implicit version of tokens issued by
    # this release; tokens issued before it lack iss/aud/ver and are rejected.
    op.add_column(
        "users",
        sa.Column("token_version", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.create_check_constraint(
        "ck_users_token_version_nonnegative", "users", "token_version >= 0"
    )

    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("code", sa.String(length=128)),
        sa.column("description", sa.String(length=255)),
    )
    op.bulk_insert(
        permissions,
        [
            {"id": permission_id, "code": code, "description": description}
            for permission_id, code, description in PERMISSIONS
        ],
    )
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid(as_uuid=True)),
        sa.column("permission_id", sa.Uuid(as_uuid=True)),
    )
    op.bulk_insert(
        role_permissions,
        [
            {"role_id": ADMIN_ROLE_ID, "permission_id": permission_id}
            for permission_id, _, _ in PERMISSIONS
        ],
    )
    for event_id, (_, code, _) in zip(AUDIT_EVENT_IDS, PERMISSIONS):
        op.execute(
            sa.text(
                "INSERT INTO audit_logs "
                "(id, actor_id, action, entity_type, entity_id, event_metadata) "
                "VALUES (:id, NULL, 'role.permission_assigned', 'role', :entity_id, "
                "CAST(:event_metadata AS json))"
            ).bindparams(
                id=event_id,
                entity_id=str(ADMIN_ROLE_ID),
                event_metadata=f'{{"permission":"{code}"}}',
            )
        )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM role_permissions rp
                JOIN permissions p ON p.id = rp.permission_id
                WHERE p.code IN ('users:read', 'users:manage')
                  AND rp.role_id <> '00000000-0000-4000-8000-000000000001'
            ) THEN
                RAISE EXCEPTION 'Custom user administration permission assignments must be removed before downgrade.';
            END IF;
        END
        $$;
        """
    )
    for event_id in AUDIT_EVENT_IDS:
        op.execute(sa.text("DELETE FROM audit_logs WHERE id = :id").bindparams(id=event_id))
    for permission_id, _, _ in PERMISSIONS:
        op.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_id = :permission_id")
            .bindparams(permission_id=permission_id)
        )
        op.execute(sa.text("DELETE FROM permissions WHERE id = :id").bindparams(id=permission_id))
    op.drop_constraint("ck_users_token_version_nonnegative", "users", type_="check")
    op.drop_column("users", "token_version")
