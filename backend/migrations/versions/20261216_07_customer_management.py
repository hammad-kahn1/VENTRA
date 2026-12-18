"""Add customer master data and customer-management permissions.

Revision ID: 20261216_07
Revises: 20261216_06
Create Date: 2026-12-16
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261216_07"
down_revision: str | None = "20261216_06"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
PERMISSIONS = (
    (uuid.UUID("00000000-0000-4000-8000-000000000036"), "customers:create", "Create customers"),
    (uuid.UUID("00000000-0000-4000-8000-000000000037"), "customers:update", "Update customers"),
    (
        uuid.UUID("00000000-0000-4000-8000-000000000038"),
        "customers:deactivate",
        "Deactivate customers",
    ),
)
PERMISSION_AUDIT_EVENT_IDS = (
    uuid.UUID("00000000-0000-4000-8000-000000000039"),
    uuid.UUID("00000000-0000-4000-8000-000000000040"),
    uuid.UUID("00000000-0000-4000-8000-000000000041"),
)


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("contact_person", sa.String(length=200), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("phone", sa.String(length=50), nullable=True),
        sa.Column("billing_address", sa.Text(), nullable=True),
        sa.Column("shipping_address", sa.Text(), nullable=True),
        sa.Column("tax_id", sa.String(length=100), nullable=True),
        sa.Column("registration_number", sa.String(length=100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_customers_name_nonempty"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("uq_customers_name_ci", "customers", [sa.text("lower(name)")], unique=True)
    op.create_index("ix_customers_is_active", "customers", ["is_active"])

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
    op.drop_index("ix_customers_is_active", table_name="customers")
    op.drop_index("uq_customers_name_ci", table_name="customers")
    op.drop_table("customers")
