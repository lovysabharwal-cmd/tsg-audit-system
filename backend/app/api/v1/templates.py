"""Audit template builder. Drafts are edited freely; publishing freezes a version."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select

from app.api.deps import DB, require
from app.core.security import utcnow
from app.models import Audit, AuditTemplate, TemplateQuestion, TemplateSection
from app.schemas.common import TemplateIn, TemplateOut, TemplateSummary
from app.services.common import log_activity

router = APIRouter(prefix="/templates", tags=["templates"])

DEFAULT_SETTINGS = {
    "geofence_enabled": True, "geofence_radius_m": 200, "geofence_block_start": False, "camera_only": False,
    "allow_gallery": True, "expected_duration_min": 60, "pass_threshold_pct": 75,
    "critical_failure_fails_audit": True, "languages": ["en", "hi"],
}


def _qcount(t: AuditTemplate) -> int:
    return sum(len(s.questions) for s in t.sections)


def _summary(t):
    return TemplateSummary.model_validate(t).model_copy(update={"question_count": _qcount(t)})


def _out(t):
    return TemplateOut.model_validate(t).model_copy(update={"question_count": _qcount(t)})


def _validate(body: TemplateIn):
    codes = [q.code for s in body.sections for q in s.questions]
    if len(codes) != len(set(codes)):
        raise HTTPException(422, "Question codes must be unique within a template")
    for s in body.sections:
        for q in s.questions:
            if q.type in ("multiple_choice", "dropdown") and not q.config.get("options"):
                raise HTTPException(422, f"Question {q.code}: add at least one option")
            if q.type == "rating":
                lo, hi = q.config.get("min", 1), q.config.get("max", 5)
                if hi <= lo:
                    raise HTTPException(422, f"Question {q.code}: rating max must be above min")


def _apply(t: AuditTemplate, body: TemplateIn):
    t.name, t.description, t.audit_type = body.name, body.description, body.audit_type
    t.client_id, t.instructions = body.client_id, body.instructions
    t.settings = {**DEFAULT_SETTINGS, **body.settings}
    t.sections.clear()
    for si, s in enumerate(body.sections):
        sec = TemplateSection(title=s.title, description=s.description, weight=s.weight, order=si)
        for qi, q in enumerate(s.questions):
            sec.questions.append(TemplateQuestion(order=qi, **q.model_dump(exclude={"id"})))
        t.sections.append(sec)


@router.get("", response_model=list[TemplateSummary])
def list_templates(db: DB, _=Depends(require("templates.view")), status: str | None = None,
                   client_id: uuid.UUID | None = None, latest_only: bool = True):
    stmt = select(AuditTemplate)
    if status:
        stmt = stmt.where(AuditTemplate.status == status)
    if client_id:
        stmt = stmt.where(or_(AuditTemplate.client_id == client_id, AuditTemplate.client_id.is_(None)))
    rows = db.scalars(stmt.order_by(AuditTemplate.code, AuditTemplate.version.desc())).all()
    if latest_only:
        seen, out = set(), []
        for t in rows:
            if t.code not in seen:
                seen.add(t.code)
                out.append(t)
        rows = out
    return [_summary(t) for t in rows]


@router.post("", response_model=TemplateOut, status_code=201)
def create_template(body: TemplateIn, db: DB, user=Depends(require("templates.manage"))):
    _validate(body)
    if db.scalar(select(AuditTemplate).where(AuditTemplate.code == body.code)):
        raise HTTPException(409, "A template with this code exists; create a new version instead")
    t = AuditTemplate(code=body.code, version=1, status="draft", created_by_id=user.id)
    _apply(t, body)
    db.add(t)
    db.flush()
    log_activity(db, user, "template.create", "template", t.id)
    db.commit()
    return _out(t)


@router.get("/{template_id}", response_model=TemplateOut)
def get_template(template_id: uuid.UUID, db: DB, _=Depends(require("templates.view", "audits.execute", any_of=True))):
    t = db.get(AuditTemplate, template_id)
    if not t:
        raise HTTPException(404, "Template not found")
    return _out(t)


@router.put("/{template_id}", response_model=TemplateOut)
def update_template(template_id: uuid.UUID, body: TemplateIn, db: DB, user=Depends(require("templates.manage"))):
    t = db.get(AuditTemplate, template_id)
    if not t:
        raise HTTPException(404, "Template not found")
    if t.status != "draft":
        raise HTTPException(409, "Published templates cannot be changed. Create a new version.")
    _validate(body)
    _apply(t, body)
    log_activity(db, user, "template.update", "template", t.id)
    db.commit()
    db.refresh(t)
    return _out(t)


@router.post("/{template_id}/publish", response_model=TemplateOut)
def publish_template(template_id: uuid.UUID, db: DB, user=Depends(require("templates.manage"))):
    t = db.get(AuditTemplate, template_id)
    if not t:
        raise HTTPException(404, "Template not found")
    if t.status != "draft":
        raise HTTPException(409, "Only drafts can be published")
    if _qcount(t) == 0:
        raise HTTPException(422, "Add at least one question before publishing")
    # archive earlier published versions of the same template code
    for old in db.scalars(select(AuditTemplate).where(AuditTemplate.code == t.code, AuditTemplate.id != t.id,
                                                      AuditTemplate.status == "published")):
        old.status = "archived"
    t.status, t.published_at = "published", utcnow()
    log_activity(db, user, "template.publish", "template", t.id, {"version": t.version})
    db.commit()
    return _out(t)


@router.post("/{template_id}/new-version", response_model=TemplateOut, status_code=201)
def new_version(template_id: uuid.UUID, db: DB, user=Depends(require("templates.manage"))):
    src = db.get(AuditTemplate, template_id)
    if not src:
        raise HTTPException(404, "Template not found")
    if db.scalar(select(AuditTemplate).where(AuditTemplate.code == src.code, AuditTemplate.status == "draft")):
        raise HTTPException(409, "A draft version already exists for this template")
    latest = db.scalar(select(func.max(AuditTemplate.version)).where(AuditTemplate.code == src.code))
    body = TemplateIn.model_validate(_out(src).model_dump())
    t = AuditTemplate(code=src.code, version=latest + 1, status="draft", created_by_id=user.id,
                      previous_version_id=src.id)
    _apply(t, body)
    db.add(t)
    db.commit()
    return _out(t)


@router.post("/{template_id}/duplicate", response_model=TemplateOut, status_code=201)
def duplicate(template_id: uuid.UUID, new_code: str, db: DB, user=Depends(require("templates.manage")),
              client_id: uuid.UUID | None = None):
    """Reuse a template for another client or purpose under a new code."""
    src = db.get(AuditTemplate, template_id)
    if not src:
        raise HTTPException(404, "Template not found")
    body = TemplateIn.model_validate({**_out(src).model_dump(), "code": new_code, "client_id": client_id})
    return create_template(body, db, user)


@router.delete("/{template_id}", status_code=204)
def delete_or_archive(template_id: uuid.UUID, db: DB, user=Depends(require("templates.manage"))):
    t = db.get(AuditTemplate, template_id)
    if not t:
        raise HTTPException(404, "Template not found")
    used = db.scalar(select(func.count()).select_from(Audit).where(Audit.template_id == t.id))
    if t.status == "draft" and not used:
        db.delete(t)
    else:
        t.status = "archived"
    log_activity(db, user, "template.archive", "template", t.id)
    db.commit()
