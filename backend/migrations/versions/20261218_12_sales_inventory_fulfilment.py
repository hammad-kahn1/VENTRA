"""Link sales fulfilment inventory movements and seed fulfilment permissions.

Revision ID: 20261218_12
Revises: 20261218_11
Create Date: 2026-12-18
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261218_12"
down_revision: str | None = "20261218_11"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
PERMISSIONS = (
    (uuid.UUID("00000000-0000-4000-8000-000000000068"), "sales_orders:fulfil", "Fulfil confirmed sales orders"),
    (uuid.UUID("00000000-0000-4000-8000-000000000069"), "sales_orders:cancel", "Cancel sales orders and reverse fulfilment"),
)
AUDIT_EVENT_IDS = (
    uuid.UUID("00000000-0000-4000-8000-000000000070"),
    uuid.UUID("00000000-0000-4000-8000-000000000071"),
)


def upgrade() -> None:
    op.add_column(
        "inventory_transactions",
        sa.Column("sales_order_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_inventory_transactions_sales_order_id_sales_orders",
        "inventory_transactions",
        "sales_orders",
        ["sales_order_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_inventory_transactions_sales_order_product_type",
        "inventory_transactions",
        ["sales_order_id", "product_id", "transaction_type"],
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
    for event_id in AUDIT_EVENT_IDS:
        op.execute(sa.text("DELETE FROM audit_logs WHERE id = :id").bindparams(id=event_id))
    for permission_id, _, _ in PERMISSIONS:
        op.execute(
            sa.text(
                "DELETE FROM role_permissions WHERE permission_id = :permission_id"
            ).bindparams(permission_id=permission_id)
        )
        op.execute(sa.text("DELETE FROM permissions WHERE id = :id").bindparams(id=permission_id))
    op.drop_constraint(
        "uq_inventory_transactions_sales_order_product_type",
        "inventory_transactions",
        type_="unique",
    )
    op.drop_constraint(
        "fk_inventory_transactions_sales_order_id_sales_orders",
        "inventory_transactions",
        type_="foreignkey",
    )
    op.drop_column("inventory_transactions", "sales_order_id")
