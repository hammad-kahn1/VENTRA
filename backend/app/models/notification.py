"""In-app notifications delivered to individual employee accounts."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Uuid,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

NOTIFICATION_CATEGORIES = ("inventory", "sales", "purchasing", "finance", "hr", "projects", "account")


class Notification(Base):
    """One message for one recipient, created by a real business event."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "category IN ('inventory', 'sales', 'purchasing', 'finance', 'hr', 'projects', 'account')",
            name="ck_notifications_category",
        ),
        CheckConstraint("length(trim(title)) > 0", name="ck_notifications_title_nonempty"),
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index("ix_notifications_user_unread", "user_id", "is_read"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str | None] = mapped_column(String(1000))
    # A relative in-app path such as /inventory; never an external URL.
    link: Mapped[str | None] = mapped_column(String(300))
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
