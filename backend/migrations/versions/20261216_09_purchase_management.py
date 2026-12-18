"""Add purchase orders, goods receipts, and receiving permissions.

Revision ID: 20261216_09
Revises: 20261216_08
Create Date: 2026-12-16
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261216_09"
down_revision: str | None = "20261216_08"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
PERMISSIONS = (
    (uuid.UUID("00000000-0000-4000-8000-000000000054"), "purchase_orders:create", "Create purchase orders"),
    (uuid.UUID("00000000-0000-4000-8000-000000000055"), "purchase_orders:update", "Update draft purchase orders"),
    (uuid.UUID("00000000-0000-4000-8000-000000000056"), "purchase_orders:submit", "Submit purchase orders"),
    (uuid.UUID("00000000-0000-4000-8000-000000000057"), "purchase_orders:approve", "Approve purchase orders"),
    (uuid.UUID("00000000-0000-4000-8000-000000000058"), "purchase_orders:cancel", "Cancel purchase orders"),
    (uuid.UUID("00000000-0000-4000-8000-000000000059"), "goods_receipts:create", "Receive purchase-order goods"),
)
PERMISSION_AUDIT_EVENT_IDS = (
    uuid.UUID("00000000-0000-4000-8000-000000000060"),
    uuid.UUID("00000000-0000-4000-8000-000000000061"),
    uuid.UUID("00000000-0000-4000-8000-000000000062"),
    uuid.UUID("00000000-0000-4000-8000-000000000063"),
    uuid.UUID("00000000-0000-4000-8000-000000000064"),
    uuid.UUID("00000000-0000-4000-8000-000000000065"),
)


def upgrade() -> None:
    op.create_table(
        "purchase_document_counters",
        sa.Column("document_type", sa.String(length=24), nullable=False),
        sa.Column("next_value", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "document_type IN ('purchase_order', 'goods_receipt')",
            name="ck_purchase_document_counters_type",
        ),
        sa.CheckConstraint("next_value > 0", name="ck_purchase_document_counters_next_value"),
        sa.PrimaryKeyConstraint("document_type"),
    )
    counters = sa.table(
        "purchase_document_counters",
        sa.column("document_type", sa.String()),
        sa.column("next_value", sa.BigInteger()),
    )
    op.bulk_insert(
        counters,
        [
            {"document_type": "purchase_order", "next_value": 1},
            {"document_type": "goods_receipt", "next_value": 1},
        ],
    )

    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_number", sa.String(length=32), nullable=False),
        sa.Column("supplier_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=24), server_default=sa.text("'draft'"), nullable=False),
        sa.Column("order_date", sa.Date(), server_default=sa.text("CURRENT_DATE"), nullable=False),
        sa.Column("expected_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("total_amount", sa.Numeric(precision=31, scale=2), server_default=sa.text("0"), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'submitted', 'approved', 'partially_received', 'received', 'cancelled')",
            name="ck_purchase_orders_status",
        ),
        sa.CheckConstraint("total_amount >= 0", name="ck_purchase_orders_total_nonnegative"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_number", name="uq_purchase_orders_order_number"),
    )
    op.create_index(
        "ix_purchase_orders_supplier_created", "purchase_orders", ["supplier_id", "created_at"]
    )
    op.create_index("ix_purchase_orders_status", "purchase_orders", ["status"])

    op.create_table(
        "purchase_order_lines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("line_number", sa.BigInteger(), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity_ordered", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("quantity_received", sa.Numeric(precision=18, scale=3), server_default=sa.text("0"), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=29, scale=2), nullable=False),
        sa.CheckConstraint("line_number > 0", name="ck_purchase_order_lines_line_number_positive"),
        sa.CheckConstraint("quantity_ordered > 0", name="ck_purchase_order_lines_quantity_positive"),
        sa.CheckConstraint("quantity_received >= 0", name="ck_purchase_order_lines_received_nonnegative"),
        sa.CheckConstraint(
            "quantity_received <= quantity_ordered",
            name="ck_purchase_order_lines_received_not_over_ordered",
        ),
        sa.CheckConstraint("unit_cost >= 0", name="ck_purchase_order_lines_unit_cost_nonnegative"),
        sa.CheckConstraint("line_total >= 0", name="ck_purchase_order_lines_total_nonnegative"),
        sa.CheckConstraint(
            "line_total = round(quantity_ordered * unit_cost, 2)",
            name="ck_purchase_order_lines_total_matches_cost",
        ),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["purchase_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("purchase_order_id", "line_number", name="uq_purchase_order_lines_number"),
        sa.UniqueConstraint("id", "purchase_order_id", name="uq_purchase_order_lines_id_order"),
    )
    op.create_index("ix_purchase_order_lines_product_id", "purchase_order_lines", ["product_id"])

    op.create_table(
        "goods_receipts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("receipt_number", sa.String(length=32), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reference", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["purchase_orders.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("receipt_number", name="uq_goods_receipts_receipt_number"),
        sa.UniqueConstraint("idempotency_key", name="uq_goods_receipts_idempotency_key"),
        sa.UniqueConstraint("id", "purchase_order_id", name="uq_goods_receipts_id_order"),
    )
    op.create_index(
        "ix_goods_receipts_order_received", "goods_receipts", ["purchase_order_id", "received_at"]
    )

    op.create_table(
        "goods_receipt_lines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("receipt_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("purchase_order_line_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("inventory_transaction_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_goods_receipt_lines_quantity_positive"),
        sa.ForeignKeyConstraint(
            ["receipt_id", "purchase_order_id"],
            ["goods_receipts.id", "goods_receipts.purchase_order_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["purchase_order_line_id", "purchase_order_id"],
            ["purchase_order_lines.id", "purchase_order_lines.purchase_order_id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["inventory_transaction_id"], ["inventory_transactions.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "receipt_id", "purchase_order_line_id", name="uq_goods_receipt_lines_order_line"
        ),
        sa.UniqueConstraint(
            "inventory_transaction_id", name="uq_goods_receipt_lines_inventory_tx"
        ),
    )
    op.create_index(
        "ix_goods_receipt_lines_po_line", "goods_receipt_lines", ["purchase_order_line_id"]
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
    op.drop_index("ix_goods_receipt_lines_po_line", table_name="goods_receipt_lines")
    op.drop_table("goods_receipt_lines")
    op.drop_index("ix_goods_receipts_order_received", table_name="goods_receipts")
    op.drop_table("goods_receipts")
    op.drop_index("ix_purchase_order_lines_product_id", table_name="purchase_order_lines")
    op.drop_table("purchase_order_lines")
    op.drop_index("ix_purchase_orders_status", table_name="purchase_orders")
    op.drop_index("ix_purchase_orders_supplier_created", table_name="purchase_orders")
    op.drop_table("purchase_orders")
    op.drop_table("purchase_document_counters")
