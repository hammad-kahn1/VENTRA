"""JWT authentication and database-backed role permission checks."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, lazyload

from app.core.tokens import TokenConfigurationError, decode_access_token
from app.database.session import get_db_session
from app.models.identity import Permission, RevokedToken, RolePermission, User, UserRole

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    user: User
    token_id: str
    expires_at: datetime


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    session: Session = Depends(get_db_session, scope="function"),
) -> AuthenticatedPrincipal:
    """Validate a bearer token and confirm its user and revocation state."""
    if credentials is None:
        raise _unauthorized()
    try:
        claims = decode_access_token(credentials.credentials)
    except TokenConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise _unauthorized() from exc

    try:
        user_id = uuid.UUID(str(claims["sub"]))
        token_id = str(claims["jti"])
        expires_at = datetime.fromtimestamp(int(claims["exp"]), tz=timezone.utc)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise _unauthorized() from exc

    if session.get(RevokedToken, token_id) is not None:
        raise _unauthorized()
    # Permissions are checked with their own query, so skip eagerly loading every
    # role and permission row on each request; ``user.roles`` still loads on use.
    user = session.get(User, user_id, options=[lazyload(User.roles)])
    if user is None or not user.is_active or claims.get("ver") != user.token_version:
        raise _unauthorized()
    return AuthenticatedPrincipal(user, token_id, expires_at)


def require_permission(permission_code: str) -> Callable[..., User]:
    """Create a dependency that checks a permission against live database rows."""

    def permission_dependency(
        principal: AuthenticatedPrincipal = Depends(get_current_principal),
        session: Session = Depends(get_db_session, scope="function"),
    ) -> User:
        permission = session.scalar(
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(UserRole, UserRole.role_id == RolePermission.role_id)
            .where(
                UserRole.user_id == principal.user.id,
                Permission.code == permission_code,
            )
            .limit(1)
        )
        if permission is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return principal.user

    return permission_dependency


def permission_codes_for(session: Session, user_id: uuid.UUID) -> list[str]:
    """Every permission code granted to a user through any of their roles."""
    return list(
        session.scalars(
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(UserRole, UserRole.role_id == RolePermission.role_id)
            .where(UserRole.user_id == user_id)
            .distinct()
            .order_by(Permission.code)
        ).all()
    )


def has_permission(session: Session, user_id: uuid.UUID, permission_code: str) -> bool:
    return (
        session.scalar(
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(UserRole, UserRole.role_id == RolePermission.role_id)
            .where(UserRole.user_id == user_id, Permission.code == permission_code)
            .limit(1)
        )
        is not None
    )
