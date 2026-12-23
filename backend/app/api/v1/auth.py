"""Login, logout, and authenticated profile routes."""

import hashlib
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import (
    AuthenticatedPrincipal,
    get_current_principal,
    permission_codes_for,
    require_permission,
)
from app.core.config import get_settings
from app.core.passwords import dummy_password_hash, hash_password, verify_password
from app.core.rate_limit import login_throttle
from app.core.tokens import TokenConfigurationError, create_access_token
from app.database.session import get_db_session
from app.models.company_profile import CompanyProfile
from app.models.identity import PasswordResetToken, RevokedToken, Role, User, UserRole
from app.schemas.company_profile import CompanyProfileRead
from app.schemas.identity import (
    AccessTokenResponse,
    CurrentUserRead,
    InitialSetupRequest,
    InitialSetupResponse,
    LoginRequest,
    LogoutResponse,
    PasswordChangeRequest,
    PasswordChangeResponse,
    PasswordResetRequest,
    PasswordResetResponse,
    SelfProfileUpdate,
    SetupStatusResponse,
    UserRead,
)
from app.services.audit import record_audit_event

router = APIRouter()
_INITIAL_SETUP_LOCK_ID = 0x56454E545241


def _initial_setup_is_required(session: Session) -> bool:
    """Close public setup once either the company or any account exists."""
    company_exists = session.get(CompanyProfile, 1) is not None
    user_exists = session.scalar(select(User.id).limit(1)) is not None
    return not company_exists and not user_exists


@router.get("/setup-status", response_model=SetupStatusResponse)
def setup_status(
    session: Session = Depends(get_db_session, scope="function"),
) -> SetupStatusResponse:
    """Expose whether the single-company installation still needs first-run setup."""
    company_configured = session.get(CompanyProfile, 1) is not None
    return SetupStatusResponse(
        setup_required=_initial_setup_is_required(session),
        company_profile_configured=company_configured,
    )


@router.post(
    "/setup",
    response_model=InitialSetupResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {"description": "Initial setup has already been completed."},
        503: {"description": "Identity or token signing is not configured."},
    },
)
def initial_setup(
    payload: InitialSetupRequest,
    session: Session = Depends(get_db_session, scope="function"),
) -> InitialSetupResponse:
    """Create the one company and its first administrator in one guarded transaction."""
    # Share the bootstrap lock with the existing command-line administrator setup.
    # The fixed profile key is also a database-enforced final guard against races.
    if session.get_bind().dialect.name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)"),
            {"lock_id": _INITIAL_SETUP_LOCK_ID},
        )

    admin_role = session.scalar(
        select(Role).where(Role.name == "admin").with_for_update()
    )
    if admin_role is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Identity setup is not configured.",
        )
    if not _initial_setup_is_required(session):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Initial setup has already been completed.",
        )

    email = str(payload.administrator_email).strip().casefold()
    if session.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Initial setup has already been completed.",
        )

    company = CompanyProfile(id=1, **payload.company.model_dump(mode="json"))
    administrator = User(
        email=email,
        full_name=payload.administrator_full_name,
        hashed_password=hash_password(payload.administrator_password),
    )
    try:
        # Roll back all three records if another request wins the singleton insert.
        with session.begin_nested():
            session.add_all([company, administrator])
            session.flush()
            session.add(UserRole(user_id=administrator.id, role_id=admin_role.id))
            session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Initial setup has already been completed.",
        ) from exc

    record_audit_event(
        session,
        actor_id=None,
        action="company_profile.created",
        entity_type="company_profile",
        entity_id="1",
        metadata={"changed_fields": list(payload.company.model_fields_set)},
    )
    record_audit_event(
        session,
        actor_id=administrator.id,
        action="user.created",
        entity_type="user",
        entity_id=administrator.id,
        metadata={"source": "initial_setup"},
    )
    record_audit_event(
        session,
        actor_id=administrator.id,
        action="user.role_assigned",
        entity_type="user",
        entity_id=administrator.id,
        metadata={"role": "admin", "source": "initial_setup"},
    )
    try:
        token = create_access_token(administrator.id, administrator.token_version)
    except TokenConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured.",
        ) from exc

    return InitialSetupResponse(
        company=CompanyProfileRead.model_validate(company),
        administrator=UserRead.model_validate(administrator),
        access_token=token.token,
        expires_in=token.expires_in,
    )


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


def _current_user_read(session: Session, user: User) -> CurrentUserRead:
    return CurrentUserRead(
        **UserRead.model_validate(user).model_dump(),
        permissions=permission_codes_for(session, user.id),
    )


@router.get("/me", response_model=CurrentUserRead)
def current_user(
    user: User = Depends(require_permission("users:read:self")),
    session: Session = Depends(get_db_session, scope="function"),
) -> CurrentUserRead:
    """Return the caller's non-sensitive profile and effective permission codes.

    The permission list lets the web client hide actions the API would refuse;
    every route still checks permissions itself.
    """
    return _current_user_read(session, user)


@router.put("/me", response_model=CurrentUserRead)
def update_current_user(
    payload: SelfProfileUpdate,
    user: User = Depends(require_permission("users:read:self")),
    session: Session = Depends(get_db_session, scope="function"),
) -> CurrentUserRead:
    """Let an employee update their own display name and phone number."""
    changed = [field for field, value in payload.model_dump().items() if getattr(user, field) != value]
    for field in changed:
        setattr(user, field, getattr(payload, field))
    if changed:
        session.flush()
        record_audit_event(
            session,
            actor_id=user.id,
            action="user.profile_updated",
            entity_type="user",
            entity_id=user.id,
            metadata={"changed_fields": changed},
        )
    return _current_user_read(session, user)


@router.post("/refresh", response_model=AccessTokenResponse)
def refresh_access_token(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> AccessTokenResponse:
    """Exchange a still-valid token for a new one and revoke the old token.

    Deactivation, password changes and logout still end the session, because
    the presented token must pass every normal validation check first.
    """
    user = principal.user
    try:
        token = create_access_token(user.id, user.token_version)
    except TokenConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured.",
        ) from exc
    _purge_expired_revocations(session)
    session.add(
        RevokedToken(jti=principal.token_id, user_id=user.id, expires_at=principal.expires_at)
    )
    return AccessTokenResponse(access_token=token.token, expires_in=token.expires_in)


_INVALID_RESET = "This password reset link is invalid or has expired."


def reset_token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@router.post(
    "/reset-password",
    response_model=PasswordResetResponse,
    responses={400: {"description": "The reset link is invalid, used, or expired."}},
)
def reset_password(
    payload: PasswordResetRequest,
    session: Session = Depends(get_db_session, scope="function"),
) -> PasswordResetResponse:
    """Set a new password using a single-use link created by an administrator."""
    record = session.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == reset_token_digest(payload.token))
        .with_for_update()
    )
    now = datetime.now(timezone.utc)
    if record is None or record.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=_INVALID_RESET)
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    user = session.scalar(select(User).where(User.id == record.user_id).with_for_update())
    if expires_at <= now or user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=_INVALID_RESET)
    user.hashed_password = hash_password(payload.new_password)
    user.token_version += 1
    record.used_at = now
    # Any other outstanding links for this account are no longer needed.
    session.execute(
        delete(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.id != record.id)
        .execution_options(synchronize_session=False)
    )
    session.flush()
    record_audit_event(
        session,
        actor_id=user.id,
        action="user.password_reset",
        entity_type="user",
        entity_id=user.id,
        metadata={"source": "reset_link"},
    )
    return PasswordResetResponse()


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
