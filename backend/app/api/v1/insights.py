"""Trends, AI-status overview, cross-audit findings and corrective actions."""
import uuid
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import DB, get_visible_audit, has_perm, require
from app.core.security import utcnow
from app.models import (AIJob, Audit, AuditScore, AuditSummary, CorrectiveAction, Finding, Location, Media,
                        TemplateQuestion, Transcription)
from app.services.common import log_activity

router = APIRouter(tags=["insights"])


@router.get("/dashboard/trends")
def trends(db: DB, _=Depends(require("audits.view_all")), weeks: int = Query(12, ge=4, le=52)):
    """Weekly audit volume (by scheduled date), submissions and average score (approved + submitted audits)."""
    start = date.today() - timedelta(weeks=weeks - 1, days=date.today().weekday())
    wk = func.date_trunc("week", Audit.scheduled_date)
    sched = dict(db.execute(select(wk, func.count()).where(Audit.scheduled_date >= start).group_by(wk)).all())
    swk = func.date_trunc("week", Audit.submitted_at)
    subm = dict(db.execute(select(swk, func.count()).where(Audit.submitted_at >= datetime.combine(start, datetime.min.time()))
                           .group_by(swk)).all())
    scores = dict(db.execute(select(swk, func.avg(AuditScore.percentage)).join(AuditScore, AuditScore.audit_id == Audit.id)
                             .where(Audit.submitted_at >= datetime.combine(start, datetime.min.time())).group_by(swk)).all())

    def key(d):
        return d.date() if isinstance(d, datetime) else d

    sched = {key(k): v for k, v in sched.items()}
    subm = {key(k): v for k, v in subm.items()}
    scores = {key(k): v for k, v in scores.items()}
    out = []
    for i in range(weeks):
        d = start + timedelta(weeks=i)
        out.append({"week": d.isoformat(), "scheduled": sched.get(d, 0), "submitted": subm.get(d, 0),
                    "avg_score_pct": round(scores[d], 1) if d in scores and scores[d] is not None else None})
    return out


@router.get("/intelligence/overview")
def intelligence_overview(db: DB, _=Depends(require("audits.view_all"))):
    """Truthful status of the AI pipeline: what has been analysed and what is waiting."""
    from app.services.ai import ai_enabled

    jobs = dict(db.execute(select(AIJob.status, func.count()).group_by(AIJob.status)).all())
    submitted = db.scalar(select(func.count()).select_from(Audit).where(Audit.submitted_at.is_not(None)))
    analysed = db.scalar(select(func.count(func.distinct(AuditSummary.audit_id))))
    photos = db.scalar(select(func.count()).select_from(Media).where(Media.kind == "photo", Media.deleted_at.is_(None)))
    audio = db.scalar(select(func.count()).select_from(Media).where(Media.kind == "audio", Media.deleted_at.is_(None)))
    transcribed = db.scalar(select(func.count()).select_from(Transcription))
    photo_analysed = db.scalar(select(func.count(func.distinct(Finding.media_id))).where(Finding.source == "photo_ai"))
    by_sev = dict(db.execute(select(Finding.severity, func.count()).where(Finding.status != "dismissed").group_by(Finding.severity)).all())
    by_cat = dict(db.execute(select(Finding.category, func.count()).where(Finding.status != "dismissed").group_by(Finding.category)).all())
    ai_findings = db.scalar(select(func.count()).select_from(Finding).where(Finding.source.like("%_ai")))
    critical_q = db.execute(select(AuditScore.critical_failures).where(func.jsonb_array_length(AuditScore.critical_failures) > 0)).scalars().all()
    crit_codes: dict[str, dict] = {}
    for lst in critical_q:
        for c in lst:
            e = crit_codes.setdefault(c["code"], {"code": c["code"], "text": c["text"], "count": 0})
            e["count"] += 1
    return {
        "ai_enabled": ai_enabled(),
        "jobs": jobs,
        "audits_submitted": submitted, "audits_analysed": analysed,
        "photos": photos, "photos_analysed": photo_analysed,
        "recordings": audio, "recordings_transcribed": transcribed,
        "findings_total": sum(by_sev.values()), "ai_findings": ai_findings,
        "findings_by_severity": by_sev, "findings_by_category": by_cat,
        "rule_based_critical_failures": sorted(crit_codes.values(), key=lambda x: -x["count"])[:10],
    }


@router.get("/findings")
def list_findings(db: DB, user=Depends(require("audits.view_all", "reports.view", any_of=True)),
                  source: str | None = None, severity: str | None = None, client_id: uuid.UUID | None = None,
                  status: str | None = None, limit: int = Query(100, le=500)):
    stmt = select(Finding, Audit, Location).join(Audit, Audit.id == Finding.audit_id).join(Location, Location.id == Audit.location_id)
    if user.client_id and not has_perm(user, "audits.view_all"):
        stmt = stmt.where(Audit.client_id == user.client_id, Audit.status == "approved", Finding.status != "dismissed")
    elif client_id:
        stmt = stmt.where(Audit.client_id == client_id)
    if source == "ai":
        stmt = stmt.where(Finding.source.like("%_ai"))
    elif source:
        stmt = stmt.where(Finding.source == source)
    if severity:
        stmt = stmt.where(Finding.severity.in_(severity.split(",")))
    if status:
        stmt = stmt.where(Finding.status.in_(status.split(",")))
    rows = db.execute(stmt.order_by(Finding.created_at.desc()).limit(limit)).all()
    return [{"id": f.id, "audit_id": a.id, "audit_code": a.audit_code, "location_name": l.name, "client_name": a.client.name,
             "source": f.source, "is_ai": f.source.endswith("_ai"), "status": f.status, "category": f.category,
             "severity": f.severity, "title": f.title, "description": f.description, "recommendation": f.recommendation,
             "confidence": f.confidence, "media_id": f.media_id, "created_at": f.created_at} for f, a, l in rows]


# ------------------------------------------------------------- corrective actions
class ActionIn(BaseModel):
    audit_id: uuid.UUID
    title: str = Field(min_length=3, max_length=300)
    description: str | None = None
    priority: str = Field("medium", pattern="^(low|medium|high|critical)$")
    owner_name: str | None = None
    owner_contact: str | None = None
    due_date: datetime | None = None
    question_id: uuid.UUID | None = None
    finding_id: uuid.UUID | None = None


class ActionUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    priority: str | None = Field(None, pattern="^(low|medium|high|critical)$")
    status: str | None = Field(None, pattern="^(open|in_progress|done|verified|cancelled)$")
    owner_name: str | None = None
    owner_contact: str | None = None
    due_date: datetime | None = None
    resolution_note: str | None = None


def _action_out(c: CorrectiveAction, a: Audit, l: Location, q: TemplateQuestion | None):
    return {"id": c.id, "audit_id": a.id, "audit_code": a.audit_code, "client_name": a.client.name, "location_name": l.name,
            "question_code": q.code if q else None, "question_text": q.text if q else None, "finding_id": c.finding_id,
            "title": c.title, "description": c.description, "priority": c.priority, "status": c.status,
            "owner_name": c.owner_name, "owner_contact": c.owner_contact, "due_date": c.due_date,
            "is_overdue": c.status in ("open", "in_progress") and c.due_date is not None and c.due_date < utcnow(),
            "completed_at": c.completed_at, "resolution_note": c.resolution_note, "source": c.source,
            "created_at": c.created_at}


@router.get("/actions")
def list_actions(db: DB, user=Depends(require("audits.view_all", "reports.view", any_of=True)),
                 status: str | None = None, client_id: uuid.UUID | None = None, audit_id: uuid.UUID | None = None):
    stmt = (select(CorrectiveAction, Audit, Location, TemplateQuestion).join(Audit, Audit.id == CorrectiveAction.audit_id)
            .join(Location, Location.id == Audit.location_id)
            .outerjoin(TemplateQuestion, TemplateQuestion.id == CorrectiveAction.question_id))
    if user.client_id and not has_perm(user, "audits.view_all"):
        stmt = stmt.where(Audit.client_id == user.client_id)
    elif client_id:
        stmt = stmt.where(Audit.client_id == client_id)
    if status:
        stmt = stmt.where(CorrectiveAction.status.in_(status.split(",")))
    if audit_id:
        stmt = stmt.where(CorrectiveAction.audit_id == audit_id)
    rows = db.execute(stmt.order_by(CorrectiveAction.due_date.asc().nulls_last(), CorrectiveAction.created_at)).all()
    return [_action_out(*r) for r in rows]


@router.post("/actions", status_code=201)
def create_action(body: ActionIn, db: DB, user=Depends(require("audits.review"))):
    a = get_visible_audit(db, body.audit_id, user)
    c = CorrectiveAction(**body.model_dump(), created_by_id=user.id,
                         source="finding" if body.finding_id else "failed_question" if body.question_id else "manual")
    db.add(c)
    log_activity(db, user, "action.create", "audit", a.id, {"title": body.title})
    db.commit()
    return _action_out(c, a, a.location, db.get(TemplateQuestion, c.question_id) if c.question_id else None)


@router.patch("/actions/{action_id}")
def update_action(action_id: uuid.UUID, body: ActionUpdate, db: DB, user=Depends(require("audits.review"))):
    c = db.get(CorrectiveAction, action_id)
    if not c:
        raise HTTPException(404, "Action not found")
    a = get_visible_audit(db, c.audit_id, user)
    data = body.model_dump(exclude_unset=True)
    if data.get("status") in ("done", "verified") and not c.completed_at:
        c.completed_at = utcnow()
    if data.get("status") in ("open", "in_progress"):
        c.completed_at = None
    for k, v in data.items():
        setattr(c, k, v)
    db.commit()
    return _action_out(c, a, a.location, db.get(TemplateQuestion, c.question_id) if c.question_id else None)


@router.post("/audits/{audit_id}/actions/from-failures", status_code=201)
def actions_from_failures(audit_id: uuid.UUID, db: DB, user=Depends(require("audits.review")),
                          due_in_days: int = Query(7, ge=1, le=90)):
    """Rule-based: one action per failed question in the official score (critical ones first). No AI involved."""
    a = get_visible_audit(db, audit_id, user)
    s = db.scalar(select(AuditScore).where(AuditScore.audit_id == a.id))
    if not s:
        raise HTTPException(409, "The audit has not been scored yet")
    existing = {c.question_id for c in db.scalars(select(CorrectiveAction).where(CorrectiveAction.audit_id == a.id))}
    created = 0
    for qs in sorted(s.question_scores, key=lambda x: not x["is_critical"]):
        if qs["passed"] is not False:
            continue
        qid = uuid.UUID(qs["question_id"])
        if qid in existing:
            continue
        q = db.get(TemplateQuestion, qid)
        db.add(CorrectiveAction(audit_id=a.id, question_id=qid, title=f"Fix: {q.text}"[:300],
                                description=f"Failed in audit {a.audit_code} ({q.code}).",
                                priority="critical" if q.is_critical else "medium", source="failed_question",
                                due_date=utcnow() + timedelta(days=due_in_days), created_by_id=user.id))
        created += 1
    db.commit()
    return {"created": created}
