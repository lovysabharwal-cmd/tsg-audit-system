"""Audit assignment management, listing and live monitoring (admin side)."""
import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select

from app.api.deps import DB, CurrentUser, has_perm, require
from app.api.v1.serializers import audit_card
from app.core.security import utcnow
from app.models import (Audit, AuditAuditor, AuditEvent, AuditScore, AuditTemplate, Location, LocationEvent, Media,
                        Notification, Role, User)
from app.schemas.common import AuditCreate, AuditUpdate, Page
from app.services.common import audit_event, log_activity, next_code

router = APIRouter(prefix="/audits", tags=["audit assignments"])
OPEN = ("assigned", "in_progress", "returned")


def _auditors(db, ids: list[uuid.UUID]) -> list[User]:
    users = db.scalars(select(User).join(Role).where(User.id.in_(ids))).all()
    if len(users) != len(set(ids)):
        raise HTTPException(422, "One or more auditors were not found")
    for u in users:
        if not u.is_active or "audits.execute" not in u.role.permission_codes:
            raise HTTPException(422, f"{u.full_name} is not an active auditor")
    return users


def _set_auditors(db, audit: Audit, ids, lead_id):
    users = _auditors(db, ids)
    lead_id = lead_id or ids[0]
    audit.auditors = [AuditAuditor(user_id=u.id, is_lead=(u.id == lead_id)) for u in users]
    return users


def _notify(db, users, title, body, link):
    for u in users:
        db.add(Notification(user_id=u.id, title=title, body=body, link=link, created_at=utcnow()))


def _filtered(db, user, status, client_id, brand_id, location_id, auditor_id, region_id, date_from, date_to,
              overdue, q):
    stmt = select(Audit).join(Location, Location.id == Audit.location_id)
    if user.client_id and not has_perm(user, "audits.view_all"):
        stmt = stmt.where(Audit.client_id == user.client_id, Audit.status == "approved")
    if status:
        stmt = stmt.where(Audit.status.in_(status.split(",")))
    if client_id:
        stmt = stmt.where(Audit.client_id == client_id)
    if brand_id:
        stmt = stmt.where(Location.brand_id == brand_id)
    if location_id:
        stmt = stmt.where(Audit.location_id == location_id)
    if region_id:
        stmt = stmt.where(Location.region_id == region_id)
    if auditor_id:
        stmt = stmt.where(Audit.id.in_(select(AuditAuditor.audit_id).where(AuditAuditor.user_id == auditor_id)))
    if date_from:
        stmt = stmt.where(Audit.scheduled_date >= date_from)
    if date_to:
        stmt = stmt.where(Audit.scheduled_date <= date_to)
    if overdue:
        stmt = stmt.where(Audit.status.in_(OPEN), Audit.due_at < utcnow())
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Audit.audit_code).like(like), func.lower(Location.name).like(like),
                              func.lower(Location.code).like(like)))
    return stmt


@router.get("", response_model=Page)
def list_audits(db: DB, user=Depends(require("audits.view_all", "reports.view", any_of=True)),
                status: str | None = None, client_id: uuid.UUID | None = None, brand_id: uuid.UUID | None = None,
                location_id: uuid.UUID | None = None, auditor_id: uuid.UUID | None = None,
                region_id: uuid.UUID | None = None, date_from: date | None = None, date_to: date | None = None,
                overdue: bool = False, q: str | None = None,
                page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200)):
    stmt = _filtered(db, user, status, client_id, brand_id, location_id, auditor_id, region_id, date_from, date_to,
                     overdue, q)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Audit.scheduled_date.desc(), Audit.audit_code.desc())
                      .offset((page - 1) * page_size).limit(page_size)).unique().all()
    scores = {s.audit_id: s for s in db.scalars(select(AuditScore).where(AuditScore.audit_id.in_([a.id for a in rows])))}
    return Page(items=[audit_card(a, scores.get(a.id)) for a in rows], total=total, page=page, page_size=page_size)


@router.post("", status_code=201)
def create_audit(body: AuditCreate, db: DB, request: Request, user=Depends(require("audits.assign"))):
    loc = db.get(Location, body.location_id)
    if not loc or not loc.is_active:
        raise HTTPException(422, "Location not found or inactive")
    tpl = db.get(AuditTemplate, body.template_id)
    if not tpl or tpl.status != "published":
        raise HTTPException(422, "Choose a published template")
    if tpl.client_id and tpl.client_id != loc.client_id:
        raise HTTPException(422, "This template belongs to a different client")
    if body.due_at.date() < body.scheduled_date:
        raise HTTPException(422, "Deadline cannot be before the scheduled date")
    a = Audit(audit_code=next_code(db, "TSG-A"), client_id=loc.client_id, brand_id=loc.brand_id, location_id=loc.id,
              template_id=tpl.id, scheduled_date=body.scheduled_date, due_at=body.due_at,
              instructions=body.instructions, priority=body.priority, created_by_id=user.id, status="assigned")
    db.add(a)
    db.flush()
    users = _set_auditors(db, a, body.auditor_ids, body.lead_auditor_id)
    audit_event(db, a, user, "created", data={"auditors": [u.user_code for u in users]})
    _notify(db, users, f"New audit {a.audit_code}", f"{loc.name} on {body.scheduled_date:%d %b %Y}", f"/audits/{a.id}")
    log_activity(db, user, "audit.create", "audit", a.id, request=request)
    db.commit()
    db.refresh(a)
    return audit_card(a)


@router.post("/bulk", status_code=201)
def bulk_create(items: list[AuditCreate], db: DB, request: Request, user=Depends(require("audits.assign"))):
    """Assign many audits at once (e.g. one template across all stores of a brand)."""
    return [create_audit(i, db, request, user) for i in items]


@router.patch("/{audit_id}")
def update_audit(audit_id: uuid.UUID, body: AuditUpdate, db: DB, user=Depends(require("audits.assign"))):
    a = db.get(Audit, audit_id)
    if not a:
        raise HTTPException(404, "Audit not found")
    if a.status not in OPEN:
        raise HTTPException(409, "Only open audits can be changed")
    data = body.model_dump(exclude_unset=True)
    changes = {k: str(v) for k, v in data.items()}
    if body.auditor_ids is not None:
        users = _set_auditors(db, a, body.auditor_ids, body.lead_auditor_id)
        _notify(db, users, f"Audit {a.audit_code} assigned to you", a.location.name, f"/audits/{a.id}")
    for k in ("scheduled_date", "due_at", "instructions", "priority"):
        if k in data:
            setattr(a, k, data[k])
    audit_event(db, a, user, "updated", data=changes)
    db.commit()
    db.refresh(a)
    return audit_card(a)


@router.post("/{audit_id}/cancel")
def cancel_audit(audit_id: uuid.UUID, db: DB, user=Depends(require("audits.assign")), reason: str | None = None):
    a = db.get(Audit, audit_id)
    if not a:
        raise HTTPException(404, "Audit not found")
    if a.status not in OPEN:
        raise HTTPException(409, "Only open audits can be cancelled")
    audit_event(db, a, user, "cancelled", "cancelled", reason)
    db.commit()
    return audit_card(a)


@router.get("/{audit_id}/history")
def audit_history(audit_id: uuid.UUID, db: DB, _=Depends(require("audits.view_all"))):
    rows = db.scalars(select(AuditEvent).where(AuditEvent.audit_id == audit_id).order_by(AuditEvent.created_at)).all()
    return [{"event": e.event, "from_status": e.from_status, "to_status": e.to_status, "comment": e.comment,
             "data": e.data, "at": e.created_at, "actor": e.actor.full_name if e.actor else "System"} for e in rows]


@router.get("/monitor/live")
def live_monitor(db: DB, _=Depends(require("audits.monitor")), client_id: uuid.UUID | None = None):
    """Open and recently submitted audits with GPS, sync and evidence status, for the map view."""
    stmt = select(Audit).where(Audit.status.in_(["assigned", "in_progress", "returned", "submitted"]))
    if client_id:
        stmt = stmt.where(Audit.client_id == client_id)
    audits = db.scalars(stmt.order_by(Audit.due_at)).unique().all()
    ids = [a.id for a in audits]
    ev = {}
    for e in db.scalars(select(LocationEvent).where(LocationEvent.audit_id.in_(ids), LocationEvent.event.in_(["start", "submit"]))):
        ev.setdefault(e.audit_id, {})[e.event] = {"lat": e.latitude, "lng": e.longitude, "accuracy_m": e.accuracy_m,
                                                  "distance_m": e.distance_m, "within_geofence": e.within_geofence,
                                                  "at": e.recorded_at}
    media = dict(db.execute(select(Media.audit_id, func.count()).where(Media.audit_id.in_(ids), Media.deleted_at.is_(None))
                            .group_by(Media.audit_id)).all())
    out = []
    for a in audits:
        c = audit_card(a).model_dump()
        c.update({"location_lat": a.location.latitude, "location_lng": a.location.longitude,
                  "start_gps": ev.get(a.id, {}).get("start"), "submit_gps": ev.get(a.id, {}).get("submit"),
                  "evidence_uploaded": media.get(a.id, 0)})
        out.append(c)
    return out
