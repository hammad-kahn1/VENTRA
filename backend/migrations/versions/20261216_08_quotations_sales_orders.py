"""Add quotations, converted sales orders, and sales permissions.

Revision ID: 20261216_08
Revises: 20261216_07
Create Date: 2026-12-16
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261216_08"
down_revision: str | None = "20261216_07"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
PERMISSIONS = (
    (uuid.UUID("00000000-0000-4000-8000-000000000042"), "quotations:create", "Create quotations"),
    (uuid.UUID("00000000-0000-4000-8000-000000000043"), "quotations:update", "Update draft quotations"),
    (uuid.UUID("00000000-0000-4000-8000-000000000044"), "quotations:change_status", "Change quotation status"),
    (uuid.UUID("00000000-0000-4000-8000-000000000045"), "quotations:convert", "Convert accepted quotations"),
    (uuid.UUID("00000000-0000-4000-8000-000000000046"), "sales_orders:change_status", "Change sales-order status"),
    (uuid.UUID("00000000-0000-4000-8000-000000000047"), "sales_orders:create", "Create sales orders from quotations"),
)
PERMISSION_AUDIT_EVENT_IDS = (
    uuid.UUID("00000000-0000-4000-8000-000000000048"),
    uuid.UUID("00000000-0000-4000-8000-000000000049"),
    uuid.UUID("00000000-0000-4000-8000-000000000050"),
    uuid.UUID("00000000-0000-4000-8000-000000000051"),
    uuid.UUID("00000000-0000-4000-8000-000000000052"),
    uuid.UUID("00000000-0000-4000-8000-000000000053"),
)


def upgrade() -> None:
    op.create_table(
        "sales_document_counters",
        sa.Column("document_type", sa.String(length=24), nullable=False),
        sa.Column("next_value", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "document_type IN ('quotation', 'sales_order')",
            name="ck_sales_document_counters_type",
        ),
        sa.CheckConstraint("next_value > 0", name="ck_sales_document_counters_next_value"),
        sa.PrimaryKeyConstraint("document_type"),
    )
    counters = sa.table(
        "sales_document_counters",
        sa.column("document_type", sa.String()),
        sa.column("next_value", sa.BigInteger()),
    )
    op.bulk_insert(
        counters,
        [
            {"document_type": "quotation", "next_value": 1},
            {"document_type": "sales_order", "next_value": 1},
        ],
    )

    op.create_table(
        "quotations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quote_number", sa.String(length=32), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'draft'"), nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("total_amount", sa.Numeric(precision=25, scale=2), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'sent', 'accepted', 'rejected', 'expired')",
            name="ck_quotations_status",
        ),
        sa.CheckConstraint("total_amount >= 0", name="ck_quotations_total_nonnegative"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("quote_number", name="uq_quotations_quote_number"),
    )
    op.create_index(
        "ix_quotations_customer_created", "quotations", ["customer_id", "created_at"]
    )
    op.create_index("ix_quotations_status", "quotations", ["status"])

    op.create_table(
        "quotation_lines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quotation_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("line_number", sa.BigInteger(), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=24, scale=2), nullable=False),
        sa.CheckConstraint("line_number > 0", name="ck_quotation_lines_line_number_positive"),
        sa.CheckConstraint("quantity > 0", name="ck_quotation_lines_quantity_positive"),
        sa.CheckConstraint("unit_price >= 0", name="ck_quotation_lines_unit_price_nonnegative"),
        sa.CheckConstraint("line_total >= 0", name="ck_quotation_lines_total_nonnegative"),
        sa.CheckConstraint(
            "line_total = round(quantity * unit_price, 2)",
            name="ck_quotation_lines_total_matches_price",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["quotation_id"], ["quotations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("quotation_id", "line_number", name="uq_quotation_lines_number"),
    )
    op.create_index("ix_quotation_lines_product_id", "quotation_lines", ["product_id"])

    op.create_table(
        "sales_orders",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_number", sa.String(length=32), nullable=False),
        sa.Column("quotation_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=25, scale=2), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled', 'completed')",
            name="ck_sales_orders_status",
        ),
        sa.CheckConstraint("total_amount >= 0", name="ck_sales_orders_total_nonnegative"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["quotation_id"], ["quotations.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_number", name="uq_sales_orders_order_number"),
        sa.UniqueConstraint("quotation_id", name="uq_sales_orders_quotation_id"),
    )
    op.create_index(
        "ix_sales_orders_customer_created", "sales_orders", ["customer_id", "created_at"]
    )
    op.create_index("ix_sales_orders_status", "sales_orders", ["status"])

    op.create_table(
        "sales_order_lines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sales_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("line_number", sa.BigInteger(), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=24, scale=2), nullable=False),
        sa.CheckConstraint("line_number > 0", name="ck_sales_order_lines_line_number_positive"),
        sa.CheckConstraint("quantity > 0", name="ck_sales_order_lines_quantity_positive"),
        sa.CheckConstraint("unit_price >= 0", name="ck_sales_order_lines_unit_price_nonnegative"),
        sa.CheckConstraint("line_total >= 0", name="ck_sales_order_lines_total_nonnegative"),
        sa.CheckConstraint(
            "line_total = round(quantity * unit_price, 2)",
            name="ck_sales_order_lines_total_matches_price",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["sales_order_id"], ["sales_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sales_order_id", "line_number", name="uq_sales_order_lines_number"),
    )
    op.create_index("ix_sales_order_lines_product_id", "sales_order_lines", ["product_id"])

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
    op.drop_index("ix_sales_order_lines_product_id", table_name="sales_order_lines")
    op.drop_table("sales_order_lines")
    op.drop_index("ix_sales_orders_status", table_name="sales_orders")
    op.drop_index("ix_sales_orders_customer_created", table_name="sales_orders")
    op.drop_table("sales_orders")
    op.drop_index("ix_quotation_lines_product_id", table_name="quotation_lines")
    op.drop_table("quotation_lines")
    op.drop_index("ix_quotations_status", table_name="quotations")
    op.drop_index("ix_quotations_customer_created", table_name="quotations")
    op.drop_table("quotations")
    op.drop_table("sales_document_counters")
