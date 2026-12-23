"""Create in-app notifications for real business events.

Notifications are written in the same transaction as the event that caused
them, so a rolled-back operation never leaves a stray message behind. Users who
switched in-app notifications off receive nothing. Email delivery is not
implemented: the email preference is stored but no messages are sent by email.
"""

from collections.abc import Iterable
from decimal import Decimal
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.identity import Permission, RolePermission, User, UserRole
from app.models.notification import NOTIFICATION_CATEGORIES, Notification
from app.models.notification_preferences import UserNotificationPreferences

_MAX_TITLE = 200
_MAX_BODY = 1000


def _clip(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _in_app_recipients(session: Session, user_ids: Iterable[UUID]) -> list[UUID]:
    ids = list(dict.fromkeys(user_ids))
    if not ids:
        return []
    rows = session.execute(
        select(User.id)
        .outerjoin(UserNotificationPreferences, UserNotificationPreferences.user_id == User.id)
        .where(
            User.id.in_(ids),
            User.is_active.is_(True),
            or_(
                UserNotificationPreferences.user_id.is_(None),
                UserNotificationPreferences.in_app_enabled.is_(True),
            ),
        )
    ).all()
    return [row.id for row in rows]


def format_pkr(amount: Decimal) -> str:
    """Pakistani rupees as shown in the web client, e.g. "Rs 1,250,000.50"."""
    return f"Rs {Decimal(amount).quantize(Decimal('0.01')):,}"


def notify_users(
    session: Session,
    user_ids: Iterable[UUID],
    *,
    category: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    exclude_user_id: UUID | None = None,
) -> int:
    """Notify specific accounts; returns how many notifications were created."""
    if category not in NOTIFICATION_CATEGORIES:
        raise ValueError("Unsupported notification category.")
    if link is not None and (not link.startswith("/") or link.startswith("//")):
        raise ValueError("Notification links must be relative in-app paths.")
    recipients = [
        user_id for user_id in _in_app_recipients(session, user_ids) if user_id != exclude_user_id
    ]
    for user_id in recipients:
        session.add(
            Notification(
                user_id=user_id,
                category=category,
                title=_clip(title, _MAX_TITLE),
                body=_clip(body, _MAX_BODY),
                link=link,
            )
        )
    if recipients:
        session.flush()
    return len(recipients)


def notify_permission_holders(
    session: Session,
    permission_code: str,
    *,
    category: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    exclude_user_id: UUID | None = None,
) -> int:
    """Notify every active account whose roles grant ``permission_code``."""
    holders = session.scalars(
        select(UserRole.user_id)
        .join(RolePermission, RolePermission.role_id == UserRole.role_id)
        .join(Permission, Permission.id == RolePermission.permission_id)
        .where(Permission.code == permission_code)
        .distinct()
    ).all()
    return notify_users(
        session,
        holders,
        category=category,
        title=title,
        body=body,
        link=link,
        exclude_user_id=exclude_user_id,
    )
