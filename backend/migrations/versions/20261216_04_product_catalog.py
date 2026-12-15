"""Add product categories, units, products, and catalog permissions.

Revision ID: 20261216_04
Revises: 20261216_03
Create Date: 2026-12-16
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261216_04"
down_revision: str | None = "20261216_03"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
PERMISSIONS = (
    (
        uuid.UUID("00000000-0000-4000-8000-000000000008"),
        "product_categories:create",
        "Create product categories",
    ),
    (
        uuid.UUID("00000000-0000-4000-8000-000000000009"),
        "product_categories:update",
        "Update product categories",
    ),
    (
        uuid.UUID("00000000-0000-4000-8000-000000000010"),
        "product_categories:delete",
        "Delete product categories",
    ),
    (uuid.UUID("00000000-0000-4000-8000-000000000011"), "units:create", "Create units of measure"),
    (uuid.UUID("00000000-0000-4000-8000-000000000012"), "units:update", "Update units of measure"),
    (uuid.UUID("00000000-0000-4000-8000-000000000013"), "units:delete", "Delete units of measure"),
    (uuid.UUID("00000000-0000-4000-8000-000000000014"), "products:create", "Create products"),
    (uuid.UUID("00000000-0000-4000-8000-000000000015"), "products:update", "Update products"),
    (uuid.UUID("00000000-0000-4000-8000-000000000016"), "products:delete", "Delete products"),
)


def upgrade() -> None:
    op.create_table(
        "product_categories",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_product_categories_name_nonempty"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_product_categories_name"),
    )
    op.create_table(
        "units_of_measure",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("symbol", sa.String(length=16), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(trim(code)) > 0", name="ck_units_of_measure_code_nonempty"),
        sa.CheckConstraint("code = upper(code)", name="ck_units_of_measure_code_uppercase"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_units_of_measure_name_nonempty"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_units_of_measure_code"),
    )
    op.create_table(
        "products",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("unit_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_type", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("tracks_inventory", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(trim(sku)) > 0", name="ck_products_sku_nonempty"),
        sa.CheckConstraint("sku = upper(sku)", name="ck_products_sku_uppercase"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_products_name_nonempty"),
        sa.CheckConstraint(
            "product_type IN ('inventory', 'non_inventory', 'service')",
            name="ck_products_product_type",
        ),
        sa.CheckConstraint(
            "product_type = 'inventory' OR tracks_inventory = false",
            name="ck_products_inventory_tracking_type",
        ),
        sa.ForeignKeyConstraint(["category_id"], ["product_categories.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["unit_id"], ["units_of_measure.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sku", name="uq_products_sku"),
    )
    op.create_index("ix_products_category_id", "products", ["category_id"])
    op.create_index("ix_products_unit_id", "products", ["unit_id"])
    op.create_index("ix_products_is_active", "products", ["is_active"])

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
    for index, (_, code, _) in enumerate(PERMISSIONS, start=17):
        event_id = uuid.UUID(f"00000000-0000-4000-8000-{index:012d}")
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
    op.drop_index("ix_products_is_active", table_name="products")
    op.drop_index("ix_products_unit_id", table_name="products")
    op.drop_index("ix_products_category_id", table_name="products")
    op.drop_table("products")
    op.drop_table("units_of_measure")
    op.drop_table("product_categories")
