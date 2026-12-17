"""Admin dashboard metrics. Advanced analytics (trends, repeated failures, exports) arrive in Phase 4."""
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.api.deps import DB, require
from app.core.security import utcnow
from app.models import ActivityLog, Audit, AuditAuditor, AuditScore, Client, Role, User

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/summary")
def summary(db: DB, _=Depends(require("audits.view_all")), date_from: date | None = None, date_to: date | None = None):
    base = select(Audit)
    if date_from:
        base = base.where(Audit.scheduled_date >= date_from)
    if date_to:
        base = base.where(Audit.scheduled_date <= date_to)
    sub = base.subquery()
    by_status = dict(db.execute(select(sub.c.status, func.count()).group_by(sub.c.status)).all())
    overdue = db.scalar(select(func.count()).select_from(sub).where(
        sub.c.status.in_(["assigned", "in_progress", "returned"]), sub.c.due_at < utcnow()))
    avg = db.scalar(select(func.avg(AuditScore.percentage)).join(sub, sub.c.id == AuditScore.audit_id)
                    .where(sub.c.status == "approved"))
    auditors = db.scalar(select(func.count(func.distinct(AuditAuditor.user_id))).join(sub, sub.c.id == AuditAuditor.audit_id))
    active_auditors = db.scalar(select(func.count()).select_from(User).join(Role).where(Role.code == "auditor", User.is_active.is_(True)))
    client_perf = db.execute(
        select(Client.name, func.count(sub.c.id), func.avg(AuditScore.percentage))
        .join(sub, sub.c.client_id == Client.id).outerjoin(AuditScore, AuditScore.audit_id == sub.c.id)
        .group_by(Client.name).order_by(Client.name)).all()
    auditor_perf = db.execute(
        select(User.full_name, User.user_code, func.count(sub.c.id), func.avg(AuditScore.percentage))
        .join(AuditAuditor, AuditAuditor.user_id == User.id).join(sub, sub.c.id == AuditAuditor.audit_id)
        .outerjoin(AuditScore, AuditScore.audit_id == sub.c.id)
        .group_by(User.full_name, User.user_code).order_by(func.count(sub.c.id).desc())).all()
    return {
        "total": sum(by_status.values()),
        "by_status": by_status,
        "assigned_auditors": auditors,
        "active_auditors": active_auditors,
        "in_progress": by_status.get("in_progress", 0),
        "pending": by_status.get("assigned", 0) + by_status.get("returned", 0),
        "submitted": by_status.get("submitted", 0) + by_status.get("under_review", 0),
        "approved": by_status.get("approved", 0),
        "rejected": by_status.get("rejected", 0),
        "overdue": overdue,
        "average_score_pct": round(avg, 2) if avg is not None else None,
        "client_performance": [{"client": c, "audits": n, "avg_score_pct": round(s, 2) if s is not None else None}
                               for c, n, s in client_perf],
        "auditor_performance": [{"auditor": n, "user_code": code, "audits": c,
                                 "avg_score_pct": round(s, 2) if s is not None else None}
                                for n, code, c, s in auditor_perf],
    }


@router.get("/activity")
def activity(db: DB, _=Depends(require("activity.view")), limit: int = 100, action: str | None = None):
    stmt = select(ActivityLog, User.full_name).outerjoin(User, User.id == ActivityLog.actor_id)
    if action:
        stmt = stmt.where(ActivityLog.action.like(f"{action}%"))
    rows = db.execute(stmt.order_by(ActivityLog.created_at.desc()).limit(min(limit, 500))).all()
    return [{"at": a.created_at, "actor": name, "action": a.action, "entity_type": a.entity_type,
             "entity_id": a.entity_id, "data": a.data, "ip": a.ip_address} for a, name in rows]
