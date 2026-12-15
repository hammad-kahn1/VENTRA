"""Add single-location inventory balances, movement history, and permissions.

Revision ID: 20261216_05
Revises: 20261216_04
Create Date: 2026-12-16
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261216_05"
down_revision: str | None = "20261216_04"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
PERMISSIONS = (
    (uuid.UUID("00000000-0000-4000-8000-000000000026"), "inventory:stock_in", "Record stock-in movements"),
    (uuid.UUID("00000000-0000-4000-8000-000000000027"), "inventory:stock_out", "Record stock-out movements"),
)
PERMISSION_AUDIT_EVENT_IDS = (
    uuid.UUID("00000000-0000-4000-8000-000000000028"),
    uuid.UUID("00000000-0000-4000-8000-000000000029"),
)


def upgrade() -> None:
    op.create_table(
        "inventory_balances",
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=3), server_default=sa.text("0"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("quantity >= 0", name="ck_inventory_balances_quantity_nonnegative"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("product_id"),
    )
    op.create_table(
        "inventory_transactions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("transaction_type", sa.String(length=16), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("transaction_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reference", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "transaction_type IN ('stock_in', 'stock_out')",
            name="ck_inventory_transactions_type",
        ),
        sa.CheckConstraint("quantity > 0", name="ck_inventory_transactions_quantity_positive"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_inventory_transactions_product_date",
        "inventory_transactions",
        ["product_id", "transaction_date"],
    )
    op.create_index(
        "ix_inventory_transactions_type_date",
        "inventory_transactions",
        ["transaction_type", "transaction_date"],
    )

    # Existing catalog rows gain a zero balance without changing product records.
    op.execute(
        "INSERT INTO inventory_balances (product_id, quantity) "
        "SELECT id, 0 FROM products WHERE tracks_inventory IS TRUE"
    )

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
            {"id": permission_id, "code": code, "description": description}
            for permission_id, code, description in PERMISSIONS
        ],
    )
    op.bulk_insert(
        role_permissions,
        [
            {"role_id": ADMIN_ROLE_ID, "permission_id": permission_id}
            for permission_id, _, _ in PERMISSIONS
        ],
    )
    for event_id, (_, code, _) in zip(PERMISSION_AUDIT_EVENT_IDS, PERMISSIONS):
        op.execute(
            "INSERT INTO audit_logs "
            "(id, actor_id, action, entity_type, entity_id, event_metadata) VALUES "
            f"('{event_id}', NULL, 'role.permission_assigned', 'role', "
            f"'{ADMIN_ROLE_ID}', '{{\"permission\":\"{code}\"}}'::json)"
        )


def downgrade() -> None:
    for permission_id, _, _ in reversed(PERMISSIONS):
        op.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_id = :permission_id")
            .bindparams(sa.bindparam("permission_id", type_=sa.Uuid()))
            .params(permission_id=permission_id)
        )
        op.execute(
            sa.text("DELETE FROM permissions WHERE id = :permission_id")
            .bindparams(sa.bindparam("permission_id", type_=sa.Uuid()))
            .params(permission_id=permission_id)
        )
    op.drop_index("ix_inventory_transactions_type_date", table_name="inventory_transactions")
    op.drop_index("ix_inventory_transactions_product_date", table_name="inventory_transactions")
    op.drop_table("inventory_transactions")
    op.drop_table("inventory_balances")
