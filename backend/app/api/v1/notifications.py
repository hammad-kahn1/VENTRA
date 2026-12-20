"""Authenticated notification preference endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedPrincipal, get_current_principal
from app.database.session import get_db_session
from app.models.notification_preferences import UserNotificationPreferences
from app.schemas.notifications import NotificationPreferencesRead, NotificationPreferencesUpdate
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
