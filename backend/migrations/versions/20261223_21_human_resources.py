"""Departments, employee records and leave requests, with HR permissions.

Revision ID: 20261223_21
Revises: 20261223_20
Create Date: 2026-12-23
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261223_21"
down_revision: str | None = "20261223_20"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
_NAMESPACE = uuid.UUID("6f1d3c52-6a0e-4c43-9d5b-1f0f5f6a0019")
PERMISSIONS = (
    ("hr:read", "View departments, employee records and leave requests"),
    ("hr:manage", "Create and update departments, employee records and leave requests"),
    ("leave:approve", "Approve or reject leave requests"),
)
# Standard roles (created in 20261223_19) that receive these permissions.
ROLE_GRANTS = {"hr_manager": ("hr:read", "hr:manage", "leave:approve")}


def _id(name: str) -> uuid.UUID:
    return uuid.uuid5(_NAMESPACE, name)


def _seed_permissions(connection) -> None:
    for code, description in PERMISSIONS:
        permission_id = connection.execute(
            sa.text("SELECT id FROM permissions WHERE code = :code"), {"code": code}
        ).scalar()
        if permission_id is None:
            permission_id = _id(f"permission:{code}")
            connection.execute(
                sa.text("INSERT INTO permissions (id, code, description) VALUES (:id, :code, :d)"),
                {"id": permission_id, "code": code, "d": description},
            )
        targets = [ADMIN_ROLE_ID]
        for role_name, codes in ROLE_GRANTS.items():
            if code in codes:
                role_id = connection.execute(
                    sa.text("SELECT id FROM roles WHERE id = :id"), {"id": _id(f"role:{role_name}")}
                ).scalar()
                if role_id is not None:
                    targets.append(role_id)
        for role_id in targets:
            exists = connection.execute(
                sa.text("SELECT 1 FROM role_permissions WHERE role_id = :r AND permission_id = :p"),
                {"r": role_id, "p": permission_id},
            ).scalar()
            if not exists:
                connection.execute(
                    sa.text("INSERT INTO role_permissions (role_id, permission_id) VALUES (:r, :p)"),
                    {"r": role_id, "p": permission_id},
                )


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "departments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_departments_name_nonempty"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("uq_departments_name_ci", "departments", [sa.text("lower(name)")], unique=True)

    op.create_table(
        "employees",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("employee_number", sa.String(length=32), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("phone", sa.String(length=50), nullable=True),
        sa.Column("job_title", sa.String(length=120), nullable=True),
        sa.Column("department_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("employment_type", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("hire_date", sa.Date(), nullable=False),
        sa.Column("termination_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("length(trim(full_name)) > 0", name="ck_employees_full_name_nonempty"),
        sa.CheckConstraint(
            "employment_type IN ('full_time', 'part_time', 'contractor', 'intern')",
            name="ck_employees_employment_type",
        ),
        sa.CheckConstraint("status IN ('active', 'on_leave', 'terminated')", name="ck_employees_status"),
        sa.CheckConstraint(
            "termination_date IS NULL OR termination_date >= hire_date",
            name="ck_employees_termination_after_hire",
        ),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="uq_employees_user_id"),
    )
    op.create_index("uq_employees_number_ci", "employees", [sa.text("lower(employee_number)")], unique=True)
    op.create_index("ix_employees_department_id", "employees", ["department_id"])
    op.create_index("ix_employees_status", "employees", ["status"])

    op.create_table(
        "leave_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("employee_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("leave_type", sa.String(length=16), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("days", sa.Numeric(6, 1), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("requested_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("decided_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "leave_type IN ('annual', 'sick', 'unpaid', 'parental', 'other')", name="ck_leave_requests_type"
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'cancelled')", name="ck_leave_requests_status"
        ),
        sa.CheckConstraint("end_date >= start_date", name="ck_leave_requests_date_order"),
        sa.CheckConstraint("days > 0", name="ck_leave_requests_days_positive"),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["decided_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_leave_requests_employee_id", "leave_requests", ["employee_id"])
    op.create_index("ix_leave_requests_status", "leave_requests", ["status"])

    _seed_permissions(op.get_bind())


def downgrade() -> None:
    connection = op.get_bind()
    for code, _ in PERMISSIONS:
        connection.execute(sa.text("DELETE FROM permissions WHERE id = :id"), {"id": _id(f"permission:{code}")})
    op.drop_index("ix_leave_requests_status", table_name="leave_requests")
    op.drop_index("ix_leave_requests_employee_id", table_name="leave_requests")
    op.drop_table("leave_requests")
    op.drop_index("ix_employees_status", table_name="employees")
    op.drop_index("ix_employees_department_id", table_name="employees")
    op.drop_index("uq_employees_number_ci", table_name="employees")
    op.drop_table("employees")
    op.drop_index("uq_departments_name_ci", table_name="departments")
    op.drop_table("departments")
