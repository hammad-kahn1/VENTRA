"""Add reporting permissions and configurable product reorder levels.

Revision ID: 20261219_15
Revises: 20261219_14
Create Date: 2026-12-19
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261219_15"
down_revision: str | None = "20261219_14"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
PERMISSIONS = (
    (uuid.UUID("00000000-0000-4000-8000-000000000096"), "reports:sales:read", "View sales reports"),
    (uuid.UUID("00000000-0000-4000-8000-000000000097"), "reports:purchases:read", "View purchase reports"),
    (uuid.UUID("00000000-0000-4000-8000-000000000098"), "reports:receivables:read", "View accounts receivable reports"),
    (uuid.UUID("00000000-0000-4000-8000-000000000099"), "reports:payables:read", "View accounts payable reports"),
    (uuid.UUID("00000000-0000-4000-8000-000000000100"), "reports:inventory:read", "View inventory reports"),
    (uuid.UUID("00000000-0000-4000-8000-000000000101"), "reports:dashboard:read", "View consolidated dashboard"),
)
AUDIT_EVENT_IDS = tuple(
    uuid.UUID(f"00000000-0000-4000-8000-{value:012d}") for value in range(102, 108)
)


def upgrade() -> None:
    op.add_column("products", sa.Column("reorder_level", sa.Numeric(18, 3), nullable=True))
    op.create_check_constraint(
        "ck_products_reorder_level_nonnegative",
        "products",
        "reorder_level IS NULL OR (reorder_level >= 0 AND tracks_inventory = true)",
    )

    permission_table = sa.table(
        "permissions",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("code", sa.String(length=128)),
        sa.column("description", sa.String(length=255)),
    )
    op.bulk_insert(
        permission_table,
        [
            {"id": permission_id, "code": code, "description": description}
            for permission_id, code, description in PERMISSIONS
        ],
    )
    role_permission_table = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid(as_uuid=True)),
        sa.column("permission_id", sa.Uuid(as_uuid=True)),
    )
    op.bulk_insert(
        role_permission_table,
        [
            {"role_id": ADMIN_ROLE_ID, "permission_id": permission_id}
            for permission_id, _, _ in PERMISSIONS
        ],
    )
    for event_id, (permission_id, code, _) in zip(AUDIT_EVENT_IDS, PERMISSIONS):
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
            IF EXISTS (SELECT 1 FROM products WHERE reorder_level IS NOT NULL) THEN
                RAISE EXCEPTION 'Configured product reorder levels must be exported before downgrade.';
            END IF;
            IF EXISTS (
                SELECT 1 FROM role_permissions rp
                JOIN permissions p ON p.id = rp.permission_id
                WHERE p.code LIKE 'reports:%' AND rp.role_id <> '00000000-0000-4000-8000-000000000001'
            ) THEN
                RAISE EXCEPTION 'Custom report permission assignments must be removed before downgrade.';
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
    op.drop_constraint("ck_products_reorder_level_nonnegative", "products", type_="check")
    op.drop_column("products", "reorder_level")
