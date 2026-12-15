"""Administrator-only user provisioning routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import require_permission
from app.core.passwords import hash_password
from app.database.session import get_db_session
from app.models.identity import Role, User, UserRole
from app.services.audit import record_audit_event
from app.schemas.identity import UserCreate, UserRead

router = APIRouter()


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: UserCreate,
    administrator: User = Depends(require_permission("users:create")),
    session: Session = Depends(get_db_session),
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
