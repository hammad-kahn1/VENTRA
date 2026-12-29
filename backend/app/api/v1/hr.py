"""Departments, employee records and leave requests.

HR staff manage records with ``hr:read``/``hr:manage``; ``leave:approve``
decides requests. An employee whose HR record is linked to their login can
view that record and request or cancel their own leave without HR permissions.
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedPrincipal, get_current_principal, require_permission
from app.database.session import get_db_session
from app.models.hr import Department, Employee, LeaveRequest
from app.models.identity import User
from app.schemas.hr import (
    DepartmentInput,
    DepartmentRead,
    EmployeeInput,
    EmployeeRead,
    EmployeeStatus,
    LeaveDecision,
    LeaveRequestCreate,
    LeaveRequestForEmployee,
    LeaveRequestRead,
    LeaveStatus,
)
from app.services.audit import record_audit_event
from app.services.notifications import notify_permission_holders, notify_users

router = APIRouter()

_LEAVE_LABELS = {
    "annual": "annual leave",
    "sick": "sick leave",
    "unpaid": "unpaid leave",
    "parental": "parental leave",
    "other": "leave",
}


def _audit(session: Session, actor: User, action: str, entity_type: str, entity_id: UUID, fields) -> None:
    record_audit_event(
        session,
        actor_id=actor.id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        metadata={"changed_fields": list(fields)},
    )


# --- Departments -------------------------------------------------------------


def _department_read(session: Session, department: Department) -> DepartmentRead:
    count = session.scalar(
        select(func.count(Employee.id)).where(
            Employee.department_id == department.id, Employee.status != "terminated"
        )
    )
    return DepartmentRead.model_validate(department).model_copy(update={"employee_count": count or 0})


@router.get("/departments", response_model=list[DepartmentRead])
def list_departments(
    _user: User = Depends(require_permission("hr:read")),
    session: Session = Depends(get_db_session, scope="function"),
    is_active: bool | None = None,
) -> list[DepartmentRead]:
    statement = select(Department)
    if is_active is not None:
        statement = statement.where(Department.is_active.is_(is_active))
    departments = session.scalars(statement.order_by(Department.name)).all()
    # One grouped query instead of one count per department.
    rows = session.execute(
        select(Employee.department_id, func.count(Employee.id))
        .where(Employee.department_id.is_not(None), Employee.status != "terminated")
        .group_by(Employee.department_id)
    ).all()
    counts = {department_id: count for department_id, count in rows}
    return [
        DepartmentRead.model_validate(department).model_copy(
            update={"employee_count": counts.get(department.id, 0)}
        )
        for department in departments
    ]


@router.post("/departments", response_model=DepartmentRead, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentInput,
    actor: User = Depends(require_permission("hr:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> DepartmentRead:
    department = Department(**payload.model_dump())
    try:
        with session.begin_nested():
            session.add(department)
            session.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A department with this name already exists.") from exc
    _audit(session, actor, "department.created", "department", department.id, payload.model_dump())
    return _department_read(session, department)


@router.put("/departments/{department_id}", response_model=DepartmentRead)
def update_department(
    department_id: UUID,
    payload: DepartmentInput,
    actor: User = Depends(require_permission("hr:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> DepartmentRead:
    department = session.scalar(
        select(Department).where(Department.id == department_id).with_for_update()
    )
    if department is None:
        raise HTTPException(status_code=404, detail="Department not found.")
    values = payload.model_dump()
    changed = [field for field, value in values.items() if getattr(department, field) != value]
    try:
        with session.begin_nested():
            for field in changed:
                setattr(department, field, values[field])
            session.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A department with this name already exists.") from exc
    if changed:
        _audit(session, actor, "department.updated", "department", department.id, changed)
    return _department_read(session, department)


# --- Employees ---------------------------------------------------------------


def _validate_employee_links(
    session: Session, payload: EmployeeInput, employee_id: UUID | None = None
) -> None:
    if payload.department_id is not None:
        department = session.get(Department, payload.department_id)
        if department is None:
            raise HTTPException(status_code=422, detail="Department not found.")
        current = session.get(Employee, employee_id) if employee_id else None
        if not department.is_active and (current is None or current.department_id != department.id):
            raise HTTPException(status_code=422, detail="Choose an active department.")
    if payload.user_id is not None:
        if session.get(User, payload.user_id) is None:
            raise HTTPException(status_code=422, detail="Linked user account not found.")
        linked = session.scalar(
            select(Employee.id).where(Employee.user_id == payload.user_id, Employee.id != employee_id)
            if employee_id
            else select(Employee.id).where(Employee.user_id == payload.user_id)
        )
        if linked is not None:
            raise HTTPException(
                status_code=409, detail="That user account is already linked to another employee."
            )


def _employee_conflict(exc: IntegrityError) -> HTTPException:
    return HTTPException(status_code=409, detail="An employee with this employee number already exists.")


@router.get("/employees", response_model=list[EmployeeRead])
def list_employees(
    _user: User = Depends(require_permission("hr:read")),
    session: Session = Depends(get_db_session, scope="function"),
    q: str | None = Query(default=None, min_length=1, max_length=100),
    department_id: UUID | None = None,
    employee_status: EmployeeStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[EmployeeRead]:
    statement = select(Employee)
    if q:
        pattern = f"%{q.strip()}%"
        statement = statement.where(
            or_(
                Employee.full_name.ilike(pattern),
                Employee.employee_number.ilike(pattern),
                Employee.email.ilike(pattern),
                Employee.job_title.ilike(pattern),
            )
        )
    if department_id is not None:
        statement = statement.where(Employee.department_id == department_id)
    if employee_status is not None:
        statement = statement.where(Employee.status == employee_status)
    rows = session.scalars(
        statement.order_by(Employee.full_name, Employee.id).limit(limit).offset(offset)
    ).all()
    return [EmployeeRead.model_validate(row) for row in rows]


@router.get("/employees/{employee_id}", response_model=EmployeeRead)
def get_employee(
    employee_id: UUID,
    _user: User = Depends(require_permission("hr:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> EmployeeRead:
    employee = session.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found.")
    return EmployeeRead.model_validate(employee)


@router.post("/employees", response_model=EmployeeRead, status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeInput,
    actor: User = Depends(require_permission("hr:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> EmployeeRead:
    _validate_employee_links(session, payload)
    employee = Employee(**payload.model_dump())
    try:
        with session.begin_nested():
            session.add(employee)
            session.flush()
    except IntegrityError as exc:
        raise _employee_conflict(exc) from exc
    _audit(session, actor, "employee.created", "employee", employee.id, payload.model_fields_set)
    return EmployeeRead.model_validate(employee)


@router.put("/employees/{employee_id}", response_model=EmployeeRead)
def update_employee(
    employee_id: UUID,
    payload: EmployeeInput,
    actor: User = Depends(require_permission("hr:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> EmployeeRead:
    employee = session.scalar(select(Employee).where(Employee.id == employee_id).with_for_update())
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found.")
    _validate_employee_links(session, payload, employee.id)
    values = payload.model_dump()
    changed = [field for field, value in values.items() if getattr(employee, field) != value]
    try:
        with session.begin_nested():
            for field in changed:
                setattr(employee, field, values[field])
            session.flush()
    except IntegrityError as exc:
        raise _employee_conflict(exc) from exc
    if changed:
        _audit(session, actor, "employee.updated", "employee", employee.id, changed)
    return EmployeeRead.model_validate(employee)


# --- Leave requests ----------------------------------------------------------


def _create_leave(
    session: Session, actor: User, employee: Employee, payload: LeaveRequestCreate
) -> LeaveRequest:
    if employee.status == "terminated":
        raise HTTPException(status_code=409, detail="Terminated employees cannot request leave.")
    overlapping = session.scalar(
        select(LeaveRequest.id)
        .where(
            LeaveRequest.employee_id == employee.id,
            LeaveRequest.status.in_(["pending", "approved"]),
            LeaveRequest.start_date <= payload.end_date,
            LeaveRequest.end_date >= payload.start_date,
        )
        .limit(1)
    )
    if overlapping is not None:
        raise HTTPException(
            status_code=409, detail="These dates overlap another pending or approved leave request."
        )
    request = LeaveRequest(
        employee_id=employee.id,
        leave_type=payload.leave_type,
        start_date=payload.start_date,
        end_date=payload.end_date,
        days=Decimal((payload.end_date - payload.start_date).days + 1).quantize(Decimal("0.1")),
        reason=payload.reason,
        requested_by=actor.id,
    )
    session.add(request)
    session.flush()
    _audit(
        session, actor, "leave_request.created", "leave_request", request.id,
        ["employee_id", "leave_type", "start_date", "end_date", "days", "reason"],
    )
    notify_permission_holders(
        session,
        "leave:approve",
        category="hr",
        title=f"Leave request from {employee.full_name}",
        body=(
            f"{_LEAVE_LABELS[payload.leave_type].capitalize()}: {payload.start_date.isoformat()} "
            f"to {payload.end_date.isoformat()} ({request.days} days)."
        ),
        link="/hr?tab=leave",
        exclude_user_id=actor.id,
    )
    return request


def _locked_leave(session: Session, leave_id: UUID) -> LeaveRequest:
    request = session.scalar(select(LeaveRequest).where(LeaveRequest.id == leave_id).with_for_update())
    if request is None:
        raise HTTPException(status_code=404, detail="Leave request not found.")
    return request


@router.get("/leave-requests", response_model=list[LeaveRequestRead])
def list_leave_requests(
    _user: User = Depends(require_permission("hr:read")),
    session: Session = Depends(get_db_session, scope="function"),
    employee_id: UUID | None = None,
    leave_status: LeaveStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[LeaveRequestRead]:
    statement = select(LeaveRequest)
    if employee_id is not None:
        statement = statement.where(LeaveRequest.employee_id == employee_id)
    if leave_status is not None:
        statement = statement.where(LeaveRequest.status == leave_status)
    rows = session.scalars(
        statement.order_by(LeaveRequest.start_date.desc(), LeaveRequest.id).limit(limit).offset(offset)
    ).all()
    return [LeaveRequestRead.model_validate(row) for row in rows]


@router.post("/leave-requests", response_model=LeaveRequestRead, status_code=status.HTTP_201_CREATED)
def create_leave_request(
    payload: LeaveRequestForEmployee,
    actor: User = Depends(require_permission("hr:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> LeaveRequestRead:
    """Record a leave request on an employee's behalf."""
    employee = session.scalar(select(Employee).where(Employee.id == payload.employee_id).with_for_update())
    if employee is None:
        raise HTTPException(status_code=422, detail="Employee not found.")
    return LeaveRequestRead.model_validate(_create_leave(session, actor, employee, payload))


def _decide(
    session: Session, actor: User, leave_id: UUID, decision: str, payload: LeaveDecision
) -> LeaveRequest:
    request = _locked_leave(session, leave_id)
    if request.status != "pending":
        raise HTTPException(status_code=409, detail="Only pending leave requests can be decided.")
    employee = session.get(Employee, request.employee_id)
    if actor.id in {request.requested_by, employee.user_id}:
        raise HTTPException(status_code=409, detail="You cannot decide your own leave request.")
    request.status = decision
    request.decided_by = actor.id
    request.decided_at = datetime.now(timezone.utc)
    request.decision_note = payload.decision_note
    if decision == "approved" and employee.status == "active" and request.start_date <= date.today() <= request.end_date:
        employee.status = "on_leave"
    session.flush()
    _audit(
        session, actor, f"leave_request.{decision}", "leave_request", request.id,
        ["status", "decision_note"],
    )
    notify_users(
        session,
        [user_id for user_id in (employee.user_id, request.requested_by) if user_id is not None],
        category="hr",
        title=f"Leave request {decision}",
        body=(
            f"{_LEAVE_LABELS[request.leave_type].capitalize()} from {request.start_date.isoformat()} "
            f"to {request.end_date.isoformat()} was {decision}."
            + (f" Note: {payload.decision_note}" if payload.decision_note else "")
        ),
        link="/hr?tab=leave",
        exclude_user_id=actor.id,
    )
    return request


@router.post("/leave-requests/{leave_id}/approve", response_model=LeaveRequestRead)
def approve_leave_request(
    leave_id: UUID,
    payload: LeaveDecision,
    actor: User = Depends(require_permission("leave:approve")),
    session: Session = Depends(get_db_session, scope="function"),
) -> LeaveRequestRead:
    return LeaveRequestRead.model_validate(_decide(session, actor, leave_id, "approved", payload))


@router.post("/leave-requests/{leave_id}/reject", response_model=LeaveRequestRead)
def reject_leave_request(
    leave_id: UUID,
    payload: LeaveDecision,
    actor: User = Depends(require_permission("leave:approve")),
    session: Session = Depends(get_db_session, scope="function"),
) -> LeaveRequestRead:
    return LeaveRequestRead.model_validate(_decide(session, actor, leave_id, "rejected", payload))


def _cancel(session: Session, actor: User, request: LeaveRequest) -> LeaveRequest:
    if request.status not in {"pending", "approved"}:
        raise HTTPException(status_code=409, detail="This leave request can no longer be cancelled.")
    if request.status == "approved" and request.start_date <= date.today():
        raise HTTPException(status_code=409, detail="Leave that has already started cannot be cancelled.")
    request.status = "cancelled"
    session.flush()
    _audit(session, actor, "leave_request.cancelled", "leave_request", request.id, ["status"])
    return request


@router.post("/leave-requests/{leave_id}/cancel", response_model=LeaveRequestRead)
def cancel_leave_request(
    leave_id: UUID,
    actor: User = Depends(require_permission("hr:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> LeaveRequestRead:
    return LeaveRequestRead.model_validate(_cancel(session, actor, _locked_leave(session, leave_id)))


# --- Self service ------------------------------------------------------------


def _own_employee(session: Session, principal: AuthenticatedPrincipal, lock: bool = False) -> Employee:
    statement = select(Employee).where(Employee.user_id == principal.user.id)
    employee = session.scalar(statement.with_for_update() if lock else statement)
    if employee is None:
        raise HTTPException(status_code=404, detail="No employee record is linked to your account.")
    return employee


@router.get("/me", response_model=EmployeeRead)
def my_employee_record(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> EmployeeRead:
    return EmployeeRead.model_validate(_own_employee(session, principal))


@router.get("/me/leave-requests", response_model=list[LeaveRequestRead])
def my_leave_requests(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> list[LeaveRequestRead]:
    employee = _own_employee(session, principal)
    rows = session.scalars(
        select(LeaveRequest)
        .where(LeaveRequest.employee_id == employee.id)
        .order_by(LeaveRequest.start_date.desc())
        .limit(100)
    ).all()
    return [LeaveRequestRead.model_validate(row) for row in rows]


@router.post("/me/leave-requests", response_model=LeaveRequestRead, status_code=status.HTTP_201_CREATED)
def request_my_leave(
    payload: LeaveRequestCreate,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> LeaveRequestRead:
    employee = _own_employee(session, principal, lock=True)
    return LeaveRequestRead.model_validate(_create_leave(session, principal.user, employee, payload))


@router.post("/me/leave-requests/{leave_id}/cancel", response_model=LeaveRequestRead)
def cancel_my_leave(
    leave_id: UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> LeaveRequestRead:
    employee = _own_employee(session, principal)
    request = _locked_leave(session, leave_id)
    if request.employee_id != employee.id:
        raise HTTPException(status_code=404, detail="Leave request not found.")
    return LeaveRequestRead.model_validate(_cancel(session, principal.user, request))
