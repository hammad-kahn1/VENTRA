"""Read-only, administrator-authorized audit log API."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import require_permission
from app.database.session import get_db_session
from app.models.audit_log import AuditLog
from app.models.identity import User
from app.schemas.audit import AuditLogRead

router = APIRouter()


@router.get("", response_model=list[AuditLogRead])
def list_audit_logs(
    _administrator: User = Depends(require_permission("audit_logs:read")),
    session: Session = Depends(get_db_session, scope="function"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[AuditLogRead]:
    """List audit events newest-first; no mutation routes are exposed."""
    records = session.scalars(
        select(AuditLog)
        .order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [AuditLogRead.model_validate(record) for record in records]
