"""Login, logout, and authenticated profile routes."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedPrincipal, get_current_principal, require_permission
from app.core.config import get_settings
from app.core.passwords import dummy_password_hash, hash_password, verify_password
from app.core.rate_limit import login_throttle
from app.core.tokens import TokenConfigurationError, create_access_token
from app.database.session import get_db_session
from app.models.identity import RevokedToken, User
from app.schemas.identity import (
    AccessTokenResponse,
    LoginRequest,
    LogoutResponse,
    PasswordChangeRequest,
    PasswordChangeResponse,
    UserRead,
)
from app.services.audit import record_audit_event

router = APIRouter()


def _purge_expired_revocations(session: Session) -> None:
    """Drop revocation records for tokens that have expired and can never validate."""
    session.execute(
        delete(RevokedToken)
        .where(RevokedToken.expires_at < datetime.now(timezone.utc))
        .execution_options(synchronize_session=False)
    )


@router.post(
    "/login",
    response_model=AccessTokenResponse,
    responses={
        401: {"description": "Invalid email or password."},
        429: {"description": "Too many failed attempts for this account; retry later."},
    },
)
def login(
    credentials: LoginRequest,
    session: Session = Depends(get_db_session, scope="function"),
) -> AccessTokenResponse | JSONResponse:
    """Authenticate an account and issue a short-lived bearer token."""
    settings = get_settings()
    email = str(credentials.email).strip().casefold()
    throttle_key = f"login:{email}"
    retry_after = login_throttle.retry_after(
        throttle_key,
        limit=settings.login_rate_limit_attempts,
        window_seconds=settings.login_rate_limit_window_seconds,
    )
    if retry_after:
        # Checked before password hashing so throttled requests stay cheap.
        record_audit_event(
            session,
            actor_id=None,
            action="auth.login_throttled",
            entity_type="authentication_attempt",
            entity_id=None,
            metadata={"reason": "too_many_attempts"},
        )
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": "Too many failed login attempts. Try again later."},
            headers={"Retry-After": str(retry_after)},
        )
    user = session.scalar(select(User).where(User.email == email))
    stored_hash = user.hashed_password if user is not None else dummy_password_hash()
    password_matches = verify_password(credentials.password, stored_hash)
    if user is None or not user.is_active or not password_matches:
        login_throttle.record_failure(throttle_key, limit=settings.login_rate_limit_attempts)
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
        token = create_access_token(user.id, user.token_version)
    except TokenConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured.",
        ) from exc
    login_throttle.reset(throttle_key)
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
    session: Session = Depends(get_db_session, scope="function"),
) -> LogoutResponse:
    """Revoke this access token until its expiry."""
    _purge_expired_revocations(session)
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


@router.post(
    "/change-password",
    response_model=PasswordChangeResponse,
    responses={
        400: {"description": "Current password is incorrect or unchanged."},
        429: {"description": "Too many failed attempts; retry later."},
    },
)
def change_password(
    payload: PasswordChangeRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> PasswordChangeResponse | JSONResponse:
    """Change the caller's password and invalidate all of their access tokens."""
    settings = get_settings()
    user = principal.user
    throttle_key = f"password-change:{user.id}"
    retry_after = login_throttle.retry_after(
        throttle_key,
        limit=settings.login_rate_limit_attempts,
        window_seconds=settings.login_rate_limit_window_seconds,
    )
    if retry_after:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": "Too many failed attempts. Try again later."},
            headers={"Retry-After": str(retry_after)},
        )
    if not verify_password(payload.current_password, user.hashed_password):
        login_throttle.record_failure(throttle_key, limit=settings.login_rate_limit_attempts)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must differ from the current password.",
        )
    login_throttle.reset(throttle_key)
    user.hashed_password = hash_password(payload.new_password)
    user.token_version += 1
    _purge_expired_revocations(session)
    session.add(
        RevokedToken(
            jti=principal.token_id,
            user_id=user.id,
            expires_at=principal.expires_at,
        )
    )
    session.flush()
    record_audit_event(
        session,
        actor_id=user.id,
        action="user.password_changed",
        entity_type="user",
        entity_id=user.id,
    )
    return PasswordChangeResponse()
