from datetime import datetime

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.models import ActivityLog, AuditEvent, Counter


def next_code(db: Session, prefix: str, width: int = 6, yearly: bool = True) -> str:
    """e.g. next_code(db, "TSG-A") -> TSG-A-2026-000001. Row lock keeps it gap-free under concurrency."""
    name = f"{prefix}-{utcnow().year}" if yearly else prefix
    row = db.execute(select(Counter).where(Counter.name == name).with_for_update()).scalar_one_or_none()
    if row is None:
        row = Counter(name=name, value=0)
        db.add(row)
        db.flush()
        row = db.execute(select(Counter).where(Counter.name == name).with_for_update()).scalar_one()
    row.value += 1
    return f"{name}-{row.value:0{width}d}"


def log_activity(db: Session, actor, action: str, entity_type=None, entity_id=None, data=None, request: Request | None = None):
    db.add(
        ActivityLog(
            actor_id=getattr(actor, "id", None),
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id else None,
            data=data or {},
            ip_address=request.client.host if request and request.client else None,
            created_at=utcnow(),
        )
    )


def audit_event(db: Session, audit, actor, event: str, to_status: str | None = None, comment=None, data=None,
                at: datetime | None = None):
    from_status = audit.status
    if to_status:
        audit.status = to_status
    db.add(
        AuditEvent(
            audit_id=audit.id,
            actor_id=getattr(actor, "id", None),
            event=event,
            from_status=from_status if to_status else None,
            to_status=to_status,
            comment=comment,
            data=data or {},
            created_at=at or utcnow(),
        )
    )


def next_user_code(db: Session, prefix: str) -> str:
    from app.models import User
    while True:
        code = next_code(db, prefix, 4, yearly=False)
        if not db.scalar(select(User.id).where(User.user_code == code)):
            return code
