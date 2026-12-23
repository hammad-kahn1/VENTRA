"""Employee profiles, password reset links, read permissions and standard roles.

Adds optional profile fields to user accounts, single-use password reset
tokens (stored as digests), explicit read permissions for operational records,
and the standard VENTRA roles. Existing roles with the same names are reused
rather than duplicated, and existing grants are left untouched.

Revision ID: 20261223_19
Revises: 20261220_18
Create Date: 2026-12-23
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261223_19"
down_revision: str | None = "20261220_18"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
_NAMESPACE = uuid.UUID("6f1d3c52-6a0e-4c43-9d5b-1f0f5f6a0019")

READ_PERMISSIONS = (
    ("customers:read", "View customers"),
    ("suppliers:read", "View suppliers"),
    ("quotations:read", "View quotations"),
    ("sales_orders:read", "View sales orders"),
    ("purchase_orders:read", "View purchase orders"),
    ("goods_receipts:read", "View goods receipts"),
    ("inventory:read", "View inventory balances and movements"),
)

# Copied from app.core.role_catalog at the time of this revision.
STANDARD_ROLES = {
    "salesperson": "Customers, quotations and sales orders",
    "accountant": "Invoices, supplier bills, payments and financial reports",
    "inventory_manager": "Catalog, stock movements, fulfilment and goods receipts",
    "purchasing_officer": "Suppliers, purchase orders and goods receipts",
    "hr_manager": "Employee records, departments and leave approvals",
}
ROLE_GRANTS = {
    "salesperson": (
        "users:read:self", "customers:read", "quotations:read", "sales_orders:read",
        "customers:create", "customers:update", "quotations:create", "quotations:update",
        "quotations:change_status", "quotations:convert", "sales_orders:create",
        "sales_orders:change_status", "inventory:read", "reports:sales:read",
        "reports:dashboard:read",
    ),
    "accountant": (
        "users:read:self", "customers:read", "quotations:read", "sales_orders:read",
        "suppliers:read", "purchase_orders:read", "goods_receipts:read", "invoices:read",
        "invoices:create", "invoices:issue", "invoices:cancel", "payments:read",
        "payments:create", "supplier_bills:read", "supplier_bills:create",
        "supplier_bills:issue", "supplier_bills:cancel", "supplier_payments:read",
        "supplier_payments:create", "reports:sales:read", "reports:purchases:read",
        "reports:receivables:read", "reports:payables:read", "reports:dashboard:read",
    ),
    "inventory_manager": (
        "users:read:self", "product_categories:create", "product_categories:update",
        "product_categories:delete", "units:create", "units:update", "units:delete",
        "products:create", "products:update", "products:delete", "inventory:read",
        "inventory:stock_in", "inventory:stock_out", "customers:read", "sales_orders:read",
        "sales_orders:fulfil", "suppliers:read", "purchase_orders:read", "goods_receipts:read",
        "goods_receipts:create", "reports:inventory:read", "reports:dashboard:read",
    ),
    "purchasing_officer": (
        "users:read:self", "suppliers:read", "suppliers:create", "suppliers:update",
        "suppliers:deactivate", "purchase_orders:read", "purchase_orders:create",
        "purchase_orders:update", "purchase_orders:submit", "purchase_orders:cancel",
        "goods_receipts:read", "goods_receipts:create", "inventory:read",
        "reports:purchases:read", "reports:dashboard:read",
    ),
    "hr_manager": ("users:read:self", "users:read"),
}


def _id(name: str) -> uuid.UUID:
    return uuid.uuid5(_NAMESPACE, name)


def _permission_id(connection, code: str):
    return connection.execute(
        sa.text("SELECT id FROM permissions WHERE code = :code"), {"code": code}
    ).scalar()


def _grant(connection, role_id, code: str) -> None:
    permission_id = _permission_id(connection, code)
    if permission_id is None:
        return
    exists = connection.execute(
        sa.text(
            "SELECT 1 FROM role_permissions WHERE role_id = :role_id AND permission_id = :pid"
        ),
        {"role_id": role_id, "pid": permission_id},
    ).scalar()
    if not exists:
        connection.execute(
            sa.text("INSERT INTO role_permissions (role_id, permission_id) VALUES (:role_id, :pid)"),
            {"role_id": role_id, "pid": permission_id},
        )


def upgrade() -> None:
    op.add_column("users", sa.Column("full_name", sa.String(length=200), nullable=True))
    op.add_column("users", sa.Column("job_title", sa.String(length=120), nullable=True))
    op.add_column("users", sa.Column("phone", sa.String(length=50), nullable=True))

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_password_reset_tokens_token_hash"),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])

    connection = op.get_bind()
    for code, description in READ_PERMISSIONS:
        if _permission_id(connection, code) is None:
            connection.execute(
                sa.text("INSERT INTO permissions (id, code, description) VALUES (:id, :code, :d)"),
                {"id": _id(f"permission:{code}"), "code": code, "d": description},
            )
        _grant(connection, ADMIN_ROLE_ID, code)

    for name, description in STANDARD_ROLES.items():
        role_id = connection.execute(
            sa.text("SELECT id FROM roles WHERE lower(name) = :name"), {"name": name}
        ).scalar()
        if role_id is None:
            role_id = _id(f"role:{name}")
            connection.execute(
                sa.text("INSERT INTO roles (id, name, description) VALUES (:id, :name, :d)"),
                {"id": role_id, "name": name, "d": description},
            )
            for code in ROLE_GRANTS[name]:
                _grant(connection, role_id, code)


def downgrade() -> None:
    connection = op.get_bind()
    for name in STANDARD_ROLES:
        connection.execute(sa.text("DELETE FROM roles WHERE id = :id"), {"id": _id(f"role:{name}")})
    for code, _ in READ_PERMISSIONS:
        connection.execute(
            sa.text("DELETE FROM permissions WHERE id = :id"), {"id": _id(f"permission:{code}")}
        )
    op.drop_index("ix_password_reset_tokens_user_id", table_name="password_reset_tokens")
    op.drop_table("password_reset_tokens")
    op.drop_column("users", "phone")
    op.drop_column("users", "job_title")
    op.drop_column("users", "full_name")
