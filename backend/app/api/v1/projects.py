"""Projects and project tasks."""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedPrincipal, get_current_principal, require_permission
from app.database.session import get_db_session
from app.models.customer import Customer
from app.models.identity import User
from app.models.projects import Project, ProjectTask
from app.schemas.projects import (
    MyTaskRead,
    ProjectInput,
    ProjectRead,
    ProjectStatus,
    TaskInput,
    TaskRead,
    TaskStatusUpdate,
)
from app.services.audit import record_audit_event
from app.services.notifications import notify_users

router = APIRouter()


def _audit(session: Session, actor: User, action: str, entity_type: str, entity_id: UUID, fields=None) -> None:
    record_audit_event(
        session,
        actor_id=actor.id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        metadata={"changed_fields": list(fields)} if fields is not None else None,
    )


def _with_counts(session: Session, projects: list[Project]) -> list[ProjectRead]:
    if not projects:
        return []
    counts = {
        row.project_id: (row.total, row.done)
        for row in session.execute(
            select(
                ProjectTask.project_id,
                func.count(ProjectTask.id).label("total"),
                func.sum(case((ProjectTask.status == "done", 1), else_=0)).label("done"),
            )
            .where(ProjectTask.project_id.in_([project.id for project in projects]))
            .group_by(ProjectTask.project_id)
        ).all()
    }
    return [
        ProjectRead.model_validate(project).model_copy(
            update={
                "task_count": counts.get(project.id, (0, 0))[0] or 0,
                "completed_task_count": counts.get(project.id, (0, 0))[1] or 0,
            }
        )
        for project in projects
    ]


def _active_user(session: Session, user_id: UUID | None, label: str) -> None:
    if user_id is None:
        return
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=422, detail=f"Choose an active user as the {label}.")


def _validate_project(session: Session, payload: ProjectInput, current: Project | None) -> None:
    if payload.customer_id is not None:
        customer = session.get(Customer, payload.customer_id)
        unchanged = current is not None and current.customer_id == payload.customer_id
        if customer is None or (not customer.is_active and not unchanged):
            raise HTTPException(status_code=422, detail="Choose an active customer.")
    if current is None or current.manager_id != payload.manager_id:
        _active_user(session, payload.manager_id, "project manager")


def _project_or_404(session: Session, project_id: UUID, lock: bool = False) -> Project:
    statement = select(Project).where(Project.id == project_id)
    project = session.scalar(statement.with_for_update() if lock else statement)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


def _conflict() -> HTTPException:
    return HTTPException(status_code=409, detail="A project with this code already exists.")


@router.get("", response_model=list[ProjectRead])
def list_projects(
    _user: User = Depends(require_permission("projects:read")),
    session: Session = Depends(get_db_session, scope="function"),
    q: str | None = Query(default=None, min_length=1, max_length=100),
    project_status: ProjectStatus | None = Query(default=None, alias="status"),
    customer_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ProjectRead]:
    statement = select(Project)
    if q:
        pattern = f"%{q.strip()}%"
        statement = statement.where(or_(Project.name.ilike(pattern), Project.code.ilike(pattern)))
    if project_status is not None:
        statement = statement.where(Project.status == project_status)
    if customer_id is not None:
        statement = statement.where(Project.customer_id == customer_id)
    projects = list(
        session.scalars(
            statement.order_by(Project.created_at.desc(), Project.id).limit(limit).offset(offset)
        ).all()
    )
    return _with_counts(session, projects)


def _my_task_view(task: ProjectTask, project: Project) -> MyTaskRead:
    return MyTaskRead(
        **TaskRead.model_validate(task).model_dump(),
        project_code=project.code,
        project_name=project.name,
        project_status=project.status,
    )


@router.get("/my-tasks", response_model=list[MyTaskRead])
def my_tasks(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
    include_done: bool = False,
) -> list[MyTaskRead]:
    """Tasks assigned to the caller, whatever their project permissions."""
    statement = (
        select(ProjectTask, Project)
        .join(Project, Project.id == ProjectTask.project_id)
        .where(ProjectTask.assignee_id == principal.user.id)
    )
    if not include_done:
        statement = statement.where(ProjectTask.status != "done")
    rows = session.execute(
        statement.order_by(ProjectTask.due_date.is_(None), ProjectTask.due_date, ProjectTask.created_at).limit(100)
    ).all()
    return [_my_task_view(task, project) for task, project in rows]


@router.post("/my-tasks/{task_id}/status", response_model=MyTaskRead)
def update_my_task_status(
    task_id: UUID,
    payload: TaskStatusUpdate,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> MyTaskRead:
    """Lets the assignee move their own task along; every other change needs projects:manage."""
    project_id = session.scalar(
        select(ProjectTask.project_id).where(
            ProjectTask.id == task_id, ProjectTask.assignee_id == principal.user.id
        )
    )
    if project_id is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    # Same lock order as update_task: the project first, then the task.
    project = _editable_project(session, project_id)
    task = _task_or_404(session, project_id, task_id)
    if task.assignee_id != principal.user.id:
        raise HTTPException(status_code=404, detail="Task not found.")
    if task.status != payload.status:
        task.status = payload.status
        task.completed_at = datetime.now(timezone.utc) if payload.status == "done" else None
        session.flush()
        _audit(session, principal.user, "project_task.updated", "project_task", task.id, ["status"])
        if payload.status == "done" and project.manager_id is not None:
            notify_users(
                session, [project.manager_id], category="projects",
                title=f"Task completed: {task.title}",
                body=f"Project {project.code} {project.name}.",
                link="/projects",
                exclude_user_id=principal.user.id,
            )
    return _my_task_view(task, project)


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: UUID,
    _user: User = Depends(require_permission("projects:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> ProjectRead:
    return _with_counts(session, [_project_or_404(session, project_id)])[0]


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectInput,
    actor: User = Depends(require_permission("projects:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> ProjectRead:
    _validate_project(session, payload, None)
    project = Project(**payload.model_dump())
    try:
        with session.begin_nested():
            session.add(project)
            session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc
    _audit(session, actor, "project.created", "project", project.id, payload.model_fields_set)
    if project.manager_id is not None:
        notify_users(
            session, [project.manager_id], category="projects",
            title=f"You manage {project.code} {project.name}", link="/projects",
            exclude_user_id=actor.id,
        )
    return _with_counts(session, [project])[0]


@router.put("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: UUID,
    payload: ProjectInput,
    actor: User = Depends(require_permission("projects:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> ProjectRead:
    project = _project_or_404(session, project_id, lock=True)
    _validate_project(session, payload, project)
    values = payload.model_dump()
    changed = [field for field, value in values.items() if getattr(project, field) != value]
    previous_manager = project.manager_id
    try:
        with session.begin_nested():
            for field in changed:
                setattr(project, field, values[field])
            session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc
    if changed:
        _audit(session, actor, "project.updated", "project", project.id, changed)
    if project.manager_id is not None and project.manager_id != previous_manager:
        notify_users(
            session, [project.manager_id], category="projects",
            title=f"You manage {project.code} {project.name}", link="/projects",
            exclude_user_id=actor.id,
        )
    return _with_counts(session, [project])[0]


@router.get("/{project_id}/tasks", response_model=list[TaskRead])
def list_tasks(
    project_id: UUID,
    _user: User = Depends(require_permission("projects:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> list[TaskRead]:
    _project_or_404(session, project_id)
    rows = session.scalars(
        select(ProjectTask)
        .where(ProjectTask.project_id == project_id)
        .order_by(ProjectTask.created_at, ProjectTask.id)
        .limit(500)
    ).all()
    return [TaskRead.model_validate(row) for row in rows]


def _apply_task(task: ProjectTask, payload: TaskInput) -> list[str]:
    values = payload.model_dump()
    changed = [field for field, value in values.items() if getattr(task, field, None) != value]
    for field in changed:
        setattr(task, field, values[field])
    if payload.status == "done" and task.completed_at is None:
        task.completed_at = datetime.now(timezone.utc)
    elif payload.status != "done":
        task.completed_at = None
    return changed


def _notify_assignee(session: Session, actor: User, project: Project, task: ProjectTask) -> None:
    if task.assignee_id is None:
        return
    notify_users(
        session, [task.assignee_id], category="projects",
        title=f"Task assigned: {task.title}",
        body=f"Project {project.code} {project.name}"
        + (f", due {task.due_date.isoformat()}" if task.due_date else "") + ".",
        link="/projects?tab=my-tasks",
        exclude_user_id=actor.id,
    )


def _editable_project(session: Session, project_id: UUID) -> Project:
    project = _project_or_404(session, project_id, lock=True)
    if project.status in {"completed", "cancelled"}:
        raise HTTPException(status_code=409, detail="Tasks of a closed project cannot be changed.")
    return project


@router.post("/{project_id}/tasks", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(
    project_id: UUID,
    payload: TaskInput,
    actor: User = Depends(require_permission("projects:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> TaskRead:
    project = _editable_project(session, project_id)
    _active_user(session, payload.assignee_id, "assignee")
    task = ProjectTask(project_id=project.id)
    _apply_task(task, payload)
    session.add(task)
    session.flush()
    _audit(session, actor, "project_task.created", "project_task", task.id, payload.model_fields_set)
    _notify_assignee(session, actor, project, task)
    return TaskRead.model_validate(task)


def _task_or_404(session: Session, project_id: UUID, task_id: UUID) -> ProjectTask:
    task = session.scalar(
        select(ProjectTask)
        .where(ProjectTask.id == task_id, ProjectTask.project_id == project_id)
        .with_for_update()
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    return task


@router.put("/{project_id}/tasks/{task_id}", response_model=TaskRead)
def update_task(
    project_id: UUID,
    task_id: UUID,
    payload: TaskInput,
    actor: User = Depends(require_permission("projects:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> TaskRead:
    project = _editable_project(session, project_id)
    task = _task_or_404(session, project_id, task_id)
    previous_assignee = task.assignee_id
    if payload.assignee_id != previous_assignee:
        _active_user(session, payload.assignee_id, "assignee")
    changed = _apply_task(task, payload)
    session.flush()
    if changed:
        _audit(session, actor, "project_task.updated", "project_task", task.id, changed)
    if task.assignee_id != previous_assignee:
        _notify_assignee(session, actor, project, task)
    return TaskRead.model_validate(task)


@router.delete("/{project_id}/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    project_id: UUID,
    task_id: UUID,
    actor: User = Depends(require_permission("projects:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> Response:
    _editable_project(session, project_id)
    task = _task_or_404(session, project_id, task_id)
    task_id_value = task.id
    session.delete(task)
    session.flush()
    _audit(session, actor, "project_task.deleted", "project_task", task_id_value)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
