"""Projects and project tasks, with project permissions.

Revision ID: 20261223_22
Revises: 20261223_21
Create Date: 2026-12-23
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261223_22"
down_revision: str | None = "20261223_21"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
_NAMESPACE = uuid.UUID("6f1d3c52-6a0e-4c43-9d5b-1f0f5f6a0019")
PERMISSIONS = (
    ("projects:read", "View projects and tasks"),
    ("projects:manage", "Create and update projects and tasks"),
)
# Standard roles (created in 20261223_19) that receive these permissions.
ROLE_GRANTS = {"salesperson": ("projects:read",), "hr_manager": ("projects:read",)}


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
        "projects",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("manager_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="planned", nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("budget", sa.Numeric(14, 2), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_projects_name_nonempty"),
        sa.CheckConstraint(
            "status IN ('planned', 'active', 'on_hold', 'completed', 'cancelled')", name="ck_projects_status"
        ),
        sa.CheckConstraint("budget IS NULL OR budget >= 0", name="ck_projects_budget_nonnegative"),
        sa.CheckConstraint(
            "due_date IS NULL OR start_date IS NULL OR due_date >= start_date", name="ck_projects_date_order"
        ),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["manager_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("uq_projects_code_ci", "projects", [sa.text("lower(code)")], unique=True)
    op.create_index("ix_projects_status", "projects", ["status"])
    op.create_index("ix_projects_customer_id", "projects", ["customer_id"])

    op.create_table(
        "project_tasks",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="todo", nullable=False),
        sa.Column("priority", sa.String(length=8), server_default="medium", nullable=False),
        sa.Column("assignee_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_project_tasks_title_nonempty"),
        sa.CheckConstraint("status IN ('todo', 'in_progress', 'done')", name="ck_project_tasks_status"),
        sa.CheckConstraint("priority IN ('low', 'medium', 'high')", name="ck_project_tasks_priority"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assignee_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_project_tasks_project_id", "project_tasks", ["project_id"])
    op.create_index("ix_project_tasks_assignee_id", "project_tasks", ["assignee_id"])

    _seed_permissions(op.get_bind())


def downgrade() -> None:
    connection = op.get_bind()
    for code, _ in PERMISSIONS:
        connection.execute(sa.text("DELETE FROM permissions WHERE id = :id"), {"id": _id(f"permission:{code}")})
    op.drop_index("ix_project_tasks_assignee_id", table_name="project_tasks")
    op.drop_index("ix_project_tasks_project_id", table_name="project_tasks")
    op.drop_table("project_tasks")
    op.drop_index("ix_projects_customer_id", table_name="projects")
    op.drop_index("ix_projects_status", table_name="projects")
    op.drop_index("uq_projects_code_ci", table_name="projects")
    op.drop_table("projects")
