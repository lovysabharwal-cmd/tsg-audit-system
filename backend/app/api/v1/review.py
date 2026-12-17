"""Audit review and approval, plus the full audit detail used by the portal."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.api.deps import DB, CurrentUser, get_visible_audit, has_perm, require
from app.api.v1.field import _media_out
from app.api.v1.serializers import audit_card
from app.api.v1.templates import _out as template_out
from app.core.security import utcnow
from app.models import (AuditAuditor, AuditEvent, AuditResponse, AuditScore, AuditSummary, Finding, LocationEvent,
                        Media, Notification, Report, SectionNote, Submission, Transcription)
from app.schemas.common import FindingIn, FindingUpdate, ReviewActionIn
from app.services.audit_data import compute_and_store_score
from app.services.common import audit_event, log_activity

router = APIRouter(prefix="/audits", tags=["review"])


def _finding_out(f: Finding) -> dict:
    return {"id": f.id, "source": f.source, "is_ai": f.source.endswith("_ai"), "status": f.status,
            "media_id": f.media_id, "question_id": f.question_id, "category": f.category, "severity": f.severity,
            "title": f.title, "description": f.description, "recommendation": f.recommendation,
            "evidence_quote": f.evidence_quote, "confidence": f.confidence, "is_positive": f.is_positive,
            "ai_original": f.ai_original, "edited": f.ai_original is not None and f.status == "edited",
            "updated_at": f.updated_at}


@router.get("/{audit_id}/detail")
def audit_detail(audit_id: uuid.UUID, db: DB, user: CurrentUser):
    a = get_visible_audit(db, audit_id, user)
    client_view = not has_perm(user, "audits.view_all") and not has_perm(user, "audits.execute")
    score = db.scalar(select(AuditScore).where(AuditScore.audit_id == a.id))
    summary = db.scalar(select(AuditSummary).where(AuditSummary.audit_id == a.id))
    findings = db.scalars(select(Finding).where(Finding.audit_id == a.id).order_by(Finding.created_at)).all()
    if client_view:
        findings = [f for f in findings if f.status != "dismissed"]
    out = {
        "audit": audit_card(a, score),
        "template": template_out(a.template),
        "instructions": a.instructions,
        "responses": [{"question_id": r.question_id, "value": r.value, "remarks": r.remarks, "answered_at": r.answered_at}
                      for r in db.scalars(select(AuditResponse).where(AuditResponse.audit_id == a.id))],
        "section_notes": [{"section_id": n.section_id, "text": n.text}
                          for n in db.scalars(select(SectionNote).where(SectionNote.audit_id == a.id))],
        "media": [_media_out(m) for m in db.scalars(select(Media).where(Media.audit_id == a.id, Media.deleted_at.is_(None))
                                                    .order_by(Media.captured_at))],
        "transcriptions": [{"media_id": t.media_id, "language": t.language, "text": t.text,
                            "translated_text": t.translated_text, "provider": t.provider}
                           for t in db.scalars(select(Transcription).where(Transcription.audit_id == a.id))],
        "score": None if not score else {k: getattr(score, k) for k in (
            "total_score", "max_score", "percentage", "compliance_pct", "result", "critical_failures",
            "section_scores", "question_scores", "computed_at", "engine_version")},
        "summary": None if not summary else {"content": summary.content, "is_ai_generated": summary.is_ai_generated,
                                             "edited": summary.edited_by_id is not None, "updated_at": summary.updated_at},
        "findings": [_finding_out(f) for f in findings],
        "reports": [{"id": r.id, "version": r.version, "status": r.status, "generated_at": r.generated_at}
                    for r in db.scalars(select(Report).where(Report.audit_id == a.id).order_by(Report.version.desc()))],
    }
    if not client_view:
        out["location_events"] = [{"event": e.event, "latitude": e.latitude, "longitude": e.longitude,
                                   "accuracy_m": e.accuracy_m, "address": e.address, "distance_m": e.distance_m,
                                   "within_geofence": e.within_geofence, "is_exception": e.is_exception,
                                   "exception_reason": e.exception_reason, "recorded_at": e.recorded_at}
                                  for e in db.scalars(select(LocationEvent).where(LocationEvent.audit_id == a.id)
                                                      .order_by(LocationEvent.recorded_at))]
        out["submissions"] = [{"submission_code": s.submission_code, "attempt": s.attempt, "submitted_at": s.submitted_at,
                               "received_at": s.received_at, "summary": s.summary}
                              for s in db.scalars(select(Submission).where(Submission.audit_id == a.id).order_by(Submission.attempt))]
        out["history"] = [{"event": e.event, "from_status": e.from_status, "to_status": e.to_status,
                           "comment": e.comment, "at": e.created_at, "actor": e.actor.full_name if e.actor else "System"}
                          for e in db.scalars(select(AuditEvent).where(AuditEvent.audit_id == a.id).order_by(AuditEvent.created_at))]
        out["start_device"] = a.start_device
    return out


def _load_for_review(db, audit_id, user, allowed: set[str]):
    a = get_visible_audit(db, audit_id, user)
    if a.status not in allowed:
        raise HTTPException(409, f"Not possible while the audit is {a.status}")
    return a


def _notify_auditors(db, a, title, body):
    for x in a.auditors:
        db.add(Notification(user_id=x.user_id, title=title, body=body, link=f"/audits/{a.id}", created_at=utcnow()))


@router.post("/{audit_id}/comment")
def comment(audit_id: uuid.UUID, body: ReviewActionIn, db: DB, user=Depends(require("audits.review"))):
    a = get_visible_audit(db, audit_id, user)
    if not body.comment:
        raise HTTPException(422, "Comment is empty")
    audit_event(db, a, user, "comment", comment=body.comment)
    db.commit()
    return {"ok": True}


@router.post("/{audit_id}/start-review")
def start_review(audit_id: uuid.UUID, db: DB, user=Depends(require("audits.review"))):
    a = _load_for_review(db, audit_id, user, {"submitted"})
    audit_event(db, a, user, "review_started", "under_review")
    db.commit()
    return audit_card(a)


@router.post("/{audit_id}/approve")
def approve(audit_id: uuid.UUID, body: ReviewActionIn, db: DB, user=Depends(require("audits.approve"))):
    a = _load_for_review(db, audit_id, user, {"submitted", "under_review"})
    compute_and_store_score(db, a)  # make sure the official score reflects the final responses
    a.reviewed_at, a.reviewed_by_id = utcnow(), user.id
    audit_event(db, a, user, "approved", "approved", body.comment)
    _notify_auditors(db, a, f"Audit {a.audit_code} approved", body.comment or "")
    log_activity(db, user, "audit.approve", "audit", a.id)
    db.commit()
    return audit_card(a)


@router.post("/{audit_id}/reject")
def reject(audit_id: uuid.UUID, body: ReviewActionIn, db: DB, user=Depends(require("audits.approve"))):
    if not body.comment:
        raise HTTPException(422, "Give a reason for rejecting")
    a = _load_for_review(db, audit_id, user, {"submitted", "under_review"})
    a.reviewed_at, a.reviewed_by_id = utcnow(), user.id
    audit_event(db, a, user, "rejected", "rejected", body.comment)
    _notify_auditors(db, a, f"Audit {a.audit_code} rejected", body.comment)
    log_activity(db, user, "audit.reject", "audit", a.id)
    db.commit()
    return audit_card(a)


@router.post("/{audit_id}/return")
def return_for_correction(audit_id: uuid.UUID, body: ReviewActionIn, db: DB, user=Depends(require("audits.approve"))):
    """Unlocks the audit so the auditor can correct it and submit again."""
    if not body.comment:
        raise HTTPException(422, "Tell the auditor what to correct")
    a = _load_for_review(db, audit_id, user, {"submitted", "under_review"})
    audit_event(db, a, user, "returned", "returned", body.comment)
    _notify_auditors(db, a, f"Audit {a.audit_code} returned for correction", body.comment)
    log_activity(db, user, "audit.return", "audit", a.id)
    db.commit()
    return audit_card(a)


@router.post("/{audit_id}/reopen")
def reopen(audit_id: uuid.UUID, body: ReviewActionIn, db: DB, user=Depends(require("audits.approve"))):
    """Reopen an approved or rejected audit and send it back to the auditor."""
    if not body.comment:
        raise HTTPException(422, "Give a reason for reopening")
    a = _load_for_review(db, audit_id, user, {"approved", "rejected"})
    audit_event(db, a, user, "reopened", "returned", body.comment)
    _notify_auditors(db, a, f"Audit {a.audit_code} reopened", body.comment)
    log_activity(db, user, "audit.reopen", "audit", a.id)
    db.commit()
    return audit_card(a)


@router.post("/{audit_id}/rescore")
def rescore(audit_id: uuid.UUID, db: DB, user=Depends(require("audits.review"))):
    a = get_visible_audit(db, audit_id, user)
    s = compute_and_store_score(db, a)
    db.commit()
    return {"percentage": s.percentage, "result": s.result}


# ---------------- findings (AI and reviewer) ----------------
@router.post("/{audit_id}/findings", status_code=201)
def add_finding(audit_id: uuid.UUID, body: FindingIn, db: DB, user=Depends(require("audits.review"))):
    a = get_visible_audit(db, audit_id, user)
    f = Finding(audit_id=a.id, source="reviewer", status="accepted", edited_by_id=user.id, **body.model_dump())
    db.add(f)
    db.commit()
    return _finding_out(f)


@router.patch("/{audit_id}/findings/{finding_id}")
def edit_finding(audit_id: uuid.UUID, finding_id: uuid.UUID, body: FindingUpdate, db: DB,
                 user=Depends(require("audits.review"))):
    a = get_visible_audit(db, audit_id, user)
    if a.status == "approved":
        raise HTTPException(409, "Reopen the audit to change findings")
    f = db.get(Finding, finding_id)
    if not f or f.audit_id != a.id:
        raise HTTPException(404, "Finding not found")
    data = body.model_dump(exclude_unset=True)
    content_change = {k for k in data if k != "status"}
    if content_change and f.source.endswith("_ai") and f.ai_original is None:
        f.ai_original = {k: getattr(f, k) for k in ("category", "severity", "title", "description", "recommendation")}
    for k, v in data.items():
        setattr(f, k, v)
    if content_change and "status" not in data:
        f.status = "edited"
    f.edited_by_id = user.id
    db.commit()
    return _finding_out(f)


@router.put("/{audit_id}/summary")
def edit_summary(audit_id: uuid.UUID, content: dict, db: DB, user=Depends(require("audits.review"))):
    a = get_visible_audit(db, audit_id, user)
    if a.status == "approved":
        raise HTTPException(409, "Reopen the audit to change the summary")
    s = db.scalar(select(AuditSummary).where(AuditSummary.audit_id == a.id))
    if not s:
        s = AuditSummary(audit_id=a.id, is_ai_generated=False)
        db.add(s)
    elif s.is_ai_generated and s.ai_original is None:
        s.ai_original = s.content
    s.content = content
    s.edited_by_id = user.id
    db.commit()
    return {"content": s.content, "is_ai_generated": s.is_ai_generated, "edited": True}
