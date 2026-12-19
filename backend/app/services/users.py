"""User account state changes that must preserve administrator access."""

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.identity import Role, User, UserRole


def lock_admin_role(session: Session) -> Role | None:
    """Lock the administrator role row; all admin-membership changes serialize on it."""
    return session.scalar(
        select(Role).where(func.lower(Role.name) == "admin").with_for_update()
    )


def user_is_admin(session: Session, user: User, admin_role: Role) -> bool:
    return session.get(UserRole, (user.id, admin_role.id)) is not None


def ensure_other_active_admin(session: Session, user: User) -> None:
    """Refuse a change that would leave no active administrator.

    Callers must hold the administrator role lock (``lock_admin_role``) so two
    concurrent removals cannot each observe the other administrator.
    """
    admin_role = lock_admin_role(session)
    if admin_role is None or not user.is_active or not user_is_admin(session, user, admin_role):
        return
    other_active_admins = session.scalar(
        select(func.count(UserRole.user_id))
        .join(User, User.id == UserRole.user_id)
        .where(
            UserRole.role_id == admin_role.id,
            User.is_active.is_(True),
            User.id != user.id,
        )
    ) or 0
    if other_active_admins < 1:
        raise HTTPException(
            status_code=409, detail="The last active administrator cannot be removed."
        )
