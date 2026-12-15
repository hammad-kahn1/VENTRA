"""Login, logout, and authenticated profile routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedPrincipal, get_current_principal, require_permission
from app.core.passwords import dummy_password_hash, verify_password
from app.core.tokens import TokenConfigurationError, create_access_token
from app.database.session import get_db_session
from app.models.identity import RevokedToken, User
from app.schemas.identity import (
    AccessTokenResponse,
    LoginRequest,
    LogoutResponse,
    UserRead,
)
from app.services.audit import record_audit_event

router = APIRouter()


@router.post(
    "/login",
    response_model=AccessTokenResponse,
    responses={401: {"description": "Invalid email or password."}},
)
def login(
    credentials: LoginRequest,
    session: Session = Depends(get_db_session),
) -> AccessTokenResponse | JSONResponse:
    """Authenticate an account and issue a short-lived bearer token."""
    email = str(credentials.email).strip().casefold()
    user = session.scalar(select(User).where(User.email == email))
    stored_hash = user.hashed_password if user is not None else dummy_password_hash()
    password_matches = verify_password(credentials.password, stored_hash)
    if user is None or not user.is_active or not password_matches:
        record_audit_event(
            session,
            actor_id=None,
            action="auth.login_failed",
            entity_type="authentication_attempt",
            entity_id=None,
            metadata={"reason": "invalid_credentials"},
        )
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "Invalid email or password."},
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        token = create_access_token(user.id)
    except TokenConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured.",
        ) from exc
    record_audit_event(
        session,
        actor_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        metadata={"method": "local"},
    )
    return AccessTokenResponse(
        access_token=token.token,
        expires_in=token.expires_in,
    )


@router.post("/logout", response_model=LogoutResponse)
def logout(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session),
) -> LogoutResponse:
    """Revoke this access token until its expiry."""
    session.add(
        RevokedToken(
            jti=principal.token_id,
            user_id=principal.user.id,
            expires_at=principal.expires_at,
        )
    )
    record_audit_event(
        session,
        actor_id=principal.user.id,
        action="auth.logout",
        entity_type="user",
        entity_id=principal.user.id,
        metadata={"mechanism": "bearer"},
    )
    return LogoutResponse()


@router.get("/me", response_model=UserRead)
def current_user(
    user: User = Depends(require_permission("users:read:self")),
) -> UserRead:
    """Return only the authenticated user's non-sensitive profile fields."""
    return UserRead.model_validate(user)
