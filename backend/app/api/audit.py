from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.dependencies import AuthContext, DbSession, require_roles
from app.models import AuditLog
from app.schemas import AuditLogRead


router = APIRouter(prefix="/audit-logs", tags=["audit logging"])
AuditAuth = Annotated[
    AuthContext, Depends(require_roles("organization_admin", "support_manager"))
]


def log_audit_event(
    db: Session,
    organization_id: str,
    action: str,
    user_id: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    details: dict | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        organization_id=organization_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


@router.get("", response_model=list[AuditLogRead])
def list_audit_logs(
    auth: AuditAuth,
    db: DbSession,
    action: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[AuditLog]:
    statement = select(AuditLog).where(AuditLog.organization_id == auth.organization_id)
    if action:
        statement = statement.where(AuditLog.action == action)
    return list(
        db.scalars(
            statement.order_by(AuditLog.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )


@router.get("/{log_id}", response_model=AuditLogRead)
def get_audit_log(
    log_id: str,
    auth: AuditAuth,
    db: DbSession,
) -> AuditLog:
    entry = db.scalar(
        select(AuditLog).where(
            AuditLog.id == log_id,
            AuditLog.organization_id == auth.organization_id,
        )
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="Audit log entry not found")
    return entry
