"""Add the single-company profile and its administrator permission.

Revision ID: 20261216_02
Revises: 20261216_01
Create Date: 2026-12-16
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261216_02"
down_revision: str | None = "20261216_01"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
MANAGE_COMPANY_PROFILE_PERMISSION_ID = uuid.UUID("00000000-0000-4000-8000-000000000005")


def upgrade() -> None:
    op.create_table(
        "company_profile",
        sa.Column("id", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("company_name", sa.String(length=200), nullable=False),
        sa.Column("legal_name", sa.String(length=250), nullable=True),
        sa.Column("registration_number", sa.String(length=100), nullable=True),
        sa.Column("tax_id", sa.String(length=100), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("phone", sa.String(length=50), nullable=True),
        sa.Column("website", sa.String(length=2048), nullable=True),
        sa.Column("business_address", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_company_profile_singleton"),
        sa.PrimaryKeyConstraint("id"),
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
            {
                "id": MANAGE_COMPANY_PROFILE_PERMISSION_ID,
                "code": "company_profile:manage",
                "description": "Create, update, and delete the company profile",
            }
        ],
    )
    op.bulk_insert(
        role_permissions,
        [
            {
                "role_id": ADMIN_ROLE_ID,
                "permission_id": MANAGE_COMPANY_PROFILE_PERMISSION_ID,
            }
        ],
    )


def downgrade() -> None:
    op.drop_table("company_profile")
    op.execute(
        sa.text(
            "DELETE FROM role_permissions "
            "WHERE permission_id = :permission_id"
        ).bindparams(permission_id=MANAGE_COMPANY_PROFILE_PERMISSION_ID)
    )
    op.execute(
        sa.text("DELETE FROM permissions WHERE id = :permission_id").bindparams(
            permission_id=MANAGE_COMPANY_PROFILE_PERMISSION_ID
        )
    )
