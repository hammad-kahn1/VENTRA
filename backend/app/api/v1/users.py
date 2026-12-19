"""Administrator user provisioning, listing, and account status routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import require_permission
from app.core.passwords import hash_password
from app.database.session import get_db_session
from app.models.identity import Role, User, UserRole
from app.services.audit import record_audit_event
from app.schemas.identity import UserCreate, UserRead
from app.services.users import ensure_other_active_admin

router = APIRouter()


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: UserCreate,
    administrator: User = Depends(require_permission("users:create")),
    session: Session = Depends(get_db_session, scope="function"),
) -> UserRead:
    """Create a regular user; only users with the database permission can do so."""
    email = str(payload.email).strip().casefold()
    if session.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists.",
        )

    role = session.scalar(select(Role).where(Role.name == "user"))
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="User provisioning is not configured.",
        )
    user = User(email=email, hashed_password=hash_password(payload.password))
    try:
        # Keep the outer request transaction usable if a concurrent insert wins.
        with session.begin_nested():
            session.add(user)
            session.flush()
            session.add(UserRole(user_id=user.id, role_id=role.id))
            session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists.",
        ) from exc
    record_audit_event(
        session,
        actor_id=administrator.id,
        action="user.created",
        entity_type="user",
        entity_id=user.id,
        metadata={"source": "administrator_api"},
    )
    record_audit_event(
        session,
        actor_id=administrator.id,
        action="user.role_assigned",
        entity_type="user",
        entity_id=user.id,
        metadata={"role": "user", "source": "administrator_api"},
    )
    return UserRead.model_validate(user)


@router.get("", response_model=list[UserRead])
def list_users(
    _administrator: User = Depends(require_permission("users:read")),
    session: Session = Depends(get_db_session, scope="function"),
    is_active: bool | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[UserRead]:
    """List accounts without password hashes or token state."""
    statement = select(User)
    if is_active is not None:
        statement = statement.where(User.is_active.is_(is_active))
    users = session.scalars(
        statement.order_by(User.email, User.id).limit(limit).offset(offset)
    ).all()
    return [UserRead.model_validate(user) for user in users]


@router.get("/{user_id}", response_model=UserRead)
def get_user(
    user_id: UUID,
    _administrator: User = Depends(require_permission("users:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> UserRead:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    return UserRead.model_validate(user)


def _locked_user(session: Session, user_id: UUID) -> User:
    user = session.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    return user


@router.post("/{user_id}/deactivate", response_model=UserRead)
def deactivate_user(
    user_id: UUID,
    administrator: User = Depends(require_permission("users:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> UserRead:
    """Disable sign-in and invalidate all tokens; the last active admin is protected."""
    if user_id == administrator.id:
        raise HTTPException(status_code=409, detail="You cannot deactivate your own account.")
    # Lock order: administrator role (inside the guard), then the user row.
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    ensure_other_active_admin(session, user)
    user = _locked_user(session, user_id)
    if not user.is_active:
        raise HTTPException(status_code=409, detail="User is already inactive.")
    user.is_active = False
    user.token_version += 1
    session.flush()
    record_audit_event(
        session,
        actor_id=administrator.id,
        action="user.deactivated",
        entity_type="user",
        entity_id=user.id,
        metadata={"changed_fields": ["is_active"]},
    )
    return UserRead.model_validate(user)


@router.post("/{user_id}/activate", response_model=UserRead)
def activate_user(
    user_id: UUID,
    administrator: User = Depends(require_permission("users:manage")),
    session: Session = Depends(get_db_session, scope="function"),
) -> UserRead:
    """Re-enable sign-in; tokens issued before deactivation stay invalid."""
    user = _locked_user(session, user_id)
    if user.is_active:
        raise HTTPException(status_code=409, detail="User is already active.")
    user.is_active = True
    session.flush()
    record_audit_event(
        session,
        actor_id=administrator.id,
        action="user.activated",
        entity_type="user",
        entity_id=user.id,
        metadata={"changed_fields": ["is_active"]},
    )
    return UserRead.model_validate(user)
