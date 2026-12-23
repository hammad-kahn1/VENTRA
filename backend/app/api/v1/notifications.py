"""Authenticated notification preference endpoints."""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedPrincipal, get_current_principal
from app.database.session import get_db_session
from app.models.notification import Notification
from app.models.notification_preferences import UserNotificationPreferences
from app.schemas.notifications import (
    MarkAllReadResult,
    NotificationPreferencesRead,
    NotificationPreferencesUpdate,
    NotificationRead,
    UnreadCountRead,
)
from app.services.audit import record_audit_event

router = APIRouter()


@router.get("/preferences", response_model=NotificationPreferencesRead)
def read_preferences(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> NotificationPreferencesRead:
    """Read only the authenticated account's notification channel preferences."""
    preferences = session.get(UserNotificationPreferences, principal.user.id)
    if preferences is None:
        return NotificationPreferencesRead(
            email_enabled=False,
            in_app_enabled=True,
            updated_at=None,
        )
    return NotificationPreferencesRead.model_validate(preferences)


@router.put("/preferences", response_model=NotificationPreferencesRead)
def update_preferences(
    payload: NotificationPreferencesUpdate,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> NotificationPreferencesRead:
    """Save notification preferences for the authenticated account only."""
    preferences = session.scalar(
        select(UserNotificationPreferences)
        .where(UserNotificationPreferences.user_id == principal.user.id)
        .with_for_update()
    )
    if preferences is None:
        preferences = UserNotificationPreferences(user_id=principal.user.id)
        try:
            with session.begin_nested():
                session.add(preferences)
                session.flush()
        except IntegrityError:
            preferences = session.scalar(
                select(UserNotificationPreferences)
                .where(UserNotificationPreferences.user_id == principal.user.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if preferences is None:
                raise

    changed_fields = []
    for field, value in payload.model_dump().items():
        if getattr(preferences, field) != value:
            setattr(preferences, field, value)
            changed_fields.append(field)
    if changed_fields:
        session.flush()
        record_audit_event(
            session,
            actor_id=principal.user.id,
            action="user.notification_preferences_updated",
            entity_type="user",
            entity_id=principal.user.id,
            metadata={"changed_fields": changed_fields},
        )
    session.refresh(preferences)
    return NotificationPreferencesRead.model_validate(preferences)


@router.get("", response_model=list[NotificationRead])
def list_notifications(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
    unread_only: bool = False,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[NotificationRead]:
    """List the caller's own notifications, newest first."""
    statement = select(Notification).where(Notification.user_id == principal.user.id)
    if unread_only:
        statement = statement.where(Notification.is_read.is_(False))
    rows = session.scalars(
        statement.order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [NotificationRead.model_validate(row) for row in rows]


@router.get("/unread-count", response_model=UnreadCountRead)
def unread_count(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> UnreadCountRead:
    count = session.scalar(
        select(func.count(Notification.id)).where(
            Notification.user_id == principal.user.id, Notification.is_read.is_(False)
        )
    )
    return UnreadCountRead(unread=count or 0)


@router.post("/read-all", response_model=MarkAllReadResult)
def mark_all_read(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> MarkAllReadResult:
    result = session.execute(
        update(Notification)
        .where(Notification.user_id == principal.user.id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=datetime.now(timezone.utc))
        .execution_options(synchronize_session=False)
    )
    return MarkAllReadResult(updated=result.rowcount or 0)


@router.post("/{notification_id}/read", response_model=NotificationRead)
def mark_read(
    notification_id: UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> NotificationRead:
    """Mark one of the caller's notifications read; others' are reported as missing."""
    notification = session.scalar(
        select(Notification)
        .where(Notification.id == notification_id, Notification.user_id == principal.user.id)
        .with_for_update()
    )
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = datetime.now(timezone.utc)
        session.flush()
    return NotificationRead.model_validate(notification)
