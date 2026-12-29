"""Administrator-only role and permission management."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import require_permission
from app.database.session import get_db_session
from app.models.identity import Permission, Role, RolePermission, User, UserRole
from app.schemas.rbac import (
    PermissionAssignment,
    PermissionRead,
    RoleCreate,
    RoleMutationResult,
    RoleRead,
    RoleUpdate,
    UserRoleAssignment,
    UserRolesRead,
)
from app.services.audit import record_audit_event, record_role_permission_change

router = APIRouter()

# Every account holds this role; users.register_user looks it up by name.
BASE_ROLE_NAME = "user"


def _role_read(session: Session, role: Role) -> RoleRead:
    codes = session.scalars(
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role.id)
        .order_by(Permission.code)
    ).all()
    return RoleRead(id=role.id, name=role.name, description=role.description, permission_codes=codes)


def _role_or_404(session: Session, role_id: UUID) -> Role:
    role = session.get(Role, role_id)
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found.")
    return role


def _user_or_404(session: Session, user_id: UUID) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    return user


@router.get("/roles", response_model=list[RoleRead])
def list_roles(
    _: User = Depends(require_permission("rbac:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> list[RoleRead]:
    roles = session.scalars(select(Role).order_by(Role.name)).all()
    # Role.permissions is loaded for all roles in one batched query.
    return [
        RoleRead(
            id=role.id,
            name=role.name,
            description=role.description,
            permission_codes=sorted(permission.code for permission in role.permissions),
        )
        for role in roles
    ]


@router.get("/permissions", response_model=list[PermissionRead])
def list_permissions(
    _: User = Depends(require_permission("rbac:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> list[PermissionRead]:
    return list(session.scalars(select(Permission).order_by(Permission.code)).all())


@router.post("/roles", response_model=RoleRead, status_code=status.HTTP_201_CREATED)
def create_role(
    payload: RoleCreate,
    actor: User = Depends(require_permission("rbac:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> RoleRead:
    if payload.name.casefold() == "admin":
        raise HTTPException(status_code=409, detail="The administrator role name is reserved.")
    if payload.name.casefold() == BASE_ROLE_NAME:
        raise HTTPException(status_code=409, detail="The standard user role name is reserved.")
    if session.scalar(select(Role.id).where(func.lower(Role.name) == payload.name.casefold())):
        raise HTTPException(status_code=409, detail="A role with this name already exists.")
    role = Role(name=payload.name, description=payload.description)
    try:
        with session.begin_nested():
            session.add(role)
            session.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A role with this name already exists.") from exc
    record_audit_event(
        session, actor_id=actor.id, action="role.created", entity_type="role",
        entity_id=role.id, metadata={"changed_fields": ["name", "description"]},
    )
    return _role_read(session, role)


@router.get("/roles/{role_id}", response_model=RoleRead)
def get_role(
    role_id: UUID,
    _: User = Depends(require_permission("rbac:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> RoleRead:
    return _role_read(session, _role_or_404(session, role_id))


@router.put("/roles/{role_id}", response_model=RoleRead)
def update_role(
    role_id: UUID,
    payload: RoleUpdate,
    actor: User = Depends(require_permission("rbac:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> RoleRead:
    role = _role_or_404(session, role_id)
    if role.name.casefold() == "admin" and payload.name != role.name:
        raise HTTPException(status_code=409, detail="The administrator role cannot be renamed.")
    if payload.name.casefold() == "admin" and role.name.casefold() != "admin":
        raise HTTPException(status_code=409, detail="The administrator role name is reserved.")
    # Account provisioning finds the base role by name, so it must keep it.
    if role.name == BASE_ROLE_NAME and payload.name != role.name:
        raise HTTPException(status_code=409, detail="The standard user role cannot be renamed.")
    if payload.name.casefold() == BASE_ROLE_NAME and role.name != BASE_ROLE_NAME:
        raise HTTPException(status_code=409, detail="The standard user role name is reserved.")
    duplicate = session.scalar(
        select(Role.id).where(func.lower(Role.name) == payload.name.casefold(), Role.id != role.id)
    )
    if duplicate:
        raise HTTPException(status_code=409, detail="A role with this name already exists.")
    changed = []
    if role.name != payload.name:
        role.name = payload.name
        changed.append("name")
    if role.description != payload.description:
        role.description = payload.description
        changed.append("description")
    if changed:
        record_audit_event(
            session, actor_id=actor.id, action="role.updated", entity_type="role",
            entity_id=role.id, metadata={"changed_fields": changed},
        )
    return _role_read(session, role)


@router.post(
    "/roles/{role_id}/permissions", response_model=RoleMutationResult,
    status_code=status.HTTP_201_CREATED,
)
def grant_role_permission(
    role_id: UUID,
    payload: PermissionAssignment,
    actor: User = Depends(require_permission("rbac:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> RoleMutationResult:
    role = _role_or_404(session, role_id)
    permission = session.scalar(select(Permission).where(Permission.code == payload.permission_code))
    if permission is None:
        raise HTTPException(status_code=404, detail="Permission not found.")
    if payload.permission_code == "rbac:manage" and role.name.casefold() != "admin":
        raise HTTPException(status_code=409, detail="RBAC management is reserved for administrators.")
    if session.get(RolePermission, (role.id, permission.id)) is not None:
        raise HTTPException(status_code=409, detail="Permission is already assigned to this role.")
    try:
        with session.begin_nested():
            session.add(RolePermission(role_id=role.id, permission_id=permission.id))
            session.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Permission is already assigned to this role.") from exc
    record_role_permission_change(
        session, actor_id=actor.id, role_id=role.id,
        permission_code=payload.permission_code, granted=True,
    )
    return RoleMutationResult(status="assigned")


@router.delete("/roles/{role_id}/permissions", response_model=RoleMutationResult)
def revoke_role_permission(
    role_id: UUID,
    payload: PermissionAssignment,
    actor: User = Depends(require_permission("rbac:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> RoleMutationResult:
    role = _role_or_404(session, role_id)
    permission = session.scalar(select(Permission).where(Permission.code == payload.permission_code))
    if permission is None:
        raise HTTPException(status_code=404, detail="Permission not found.")
    if payload.permission_code == "rbac:manage" and role.name.casefold() == "admin":
        raise HTTPException(status_code=409, detail="Administrator RBAC management cannot be revoked.")
    assignment = session.scalar(
        select(RolePermission)
        .where(RolePermission.role_id == role.id, RolePermission.permission_id == permission.id)
        .with_for_update()
    )
    if assignment is None:
        raise HTTPException(status_code=404, detail="Permission is not assigned to this role.")
    session.delete(assignment)
    session.flush()
    record_role_permission_change(
        session, actor_id=actor.id, role_id=role.id,
        permission_code=payload.permission_code, granted=False,
    )
    return RoleMutationResult(status="revoked")


@router.get("/users/{user_id}/roles", response_model=UserRolesRead)
def list_user_roles(
    user_id: UUID,
    _: User = Depends(require_permission("rbac:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> UserRolesRead:
    _user_or_404(session, user_id)
    rows = session.execute(
        select(Role.id, Role.name).join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id).order_by(Role.name)
    ).all()
    return UserRolesRead(user_id=user_id, role_ids=[row.id for row in rows], role_names=[row.name for row in rows])


@router.post(
    "/users/{user_id}/roles", response_model=RoleMutationResult,
    status_code=status.HTTP_201_CREATED,
)
def assign_user_role(
    user_id: UUID,
    payload: UserRoleAssignment,
    actor: User = Depends(require_permission("rbac:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> RoleMutationResult:
    user = _user_or_404(session, user_id)
    role = _role_or_404(session, payload.role_id)
    if session.get(UserRole, (user.id, role.id)) is not None:
        raise HTTPException(status_code=409, detail="Role is already assigned to this user.")
    try:
        with session.begin_nested():
            session.add(UserRole(user_id=user.id, role_id=role.id))
            session.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Role is already assigned to this user.") from exc
    record_audit_event(
        session, actor_id=actor.id, action="user.role_assigned", entity_type="user",
        entity_id=user.id, metadata={"changed_fields": ["roles"]},
    )
    return RoleMutationResult(status="assigned")


@router.delete("/users/{user_id}/roles/{role_id}", response_model=RoleMutationResult)
def remove_user_role(
    user_id: UUID,
    role_id: UUID,
    actor: User = Depends(require_permission("rbac:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> RoleMutationResult:
    user = _user_or_404(session, user_id)
    role = _role_or_404(session, role_id)
    assignment = session.scalar(
        select(UserRole)
        .where(UserRole.user_id == user.id, UserRole.role_id == role.id)
        .with_for_update()
    )
    if assignment is None:
        raise HTTPException(status_code=404, detail="Role is not assigned to this user.")
    if role.name.casefold() == "admin" and user.is_active:
        # Serialize administrator removals on the stable role row, then count active members.
        locked_admin_role = session.scalar(
            select(Role).where(Role.id == role.id).with_for_update()
        )
        count = session.scalar(
            select(func.count(UserRole.user_id))
            .join(User, User.id == UserRole.user_id)
            .where(UserRole.role_id == locked_admin_role.id, User.is_active.is_(True))
        ) or 0
        if count <= 1:
            raise HTTPException(status_code=409, detail="The last active administrator cannot be removed.")
    session.delete(assignment)
    session.flush()
    record_audit_event(
        session, actor_id=actor.id, action="user.role_removed", entity_type="user",
        entity_id=user.id, metadata={"changed_fields": ["roles"]},
    )
    return RoleMutationResult(status="removed")
