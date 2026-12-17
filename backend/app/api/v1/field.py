"""Endpoints used by the auditor Android app. Every write is idempotent so offline sync can retry safely."""
import hashlib
import io
import json
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, select

from app.api.deps import DB, CurrentUser, get_visible_audit, is_auditor_on, require
from app.api.v1.serializers import audit_card
from app.api.v1.templates import _out as template_out
from app.core.config import get_settings
from app.core.security import utcnow
from app.models import (Audit, AuditAuditor, AuditResponse, AuditScore, LocationEvent, Media, Notification, Role,
                        SectionNote, Submission, TemplateQuestion, TemplateSection, User)
from app.models.enums import AUDITOR_EDITABLE
from app.schemas.common import ResponsesIn, StartAuditIn, SubmitIn
from app.services.audit_data import compute_and_store_score, evidence_map, responses_map
from app.services.common import audit_event, log_activity, next_code
from app.services.geo import check_geofence
from app.services.scoring import validate_submission
from app.services.storage import get_storage

router = APIRouter(prefix="/field", tags=["auditor app"])

PHOTO_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/heic": "heic", "image/heif": "heif"}
AUDIO_TYPES = {"audio/mp4": "m4a", "audio/m4a": "m4a", "audio/x-m4a": "m4a", "audio/aac": "aac", "audio/mpeg": "mp3",
               "audio/wav": "wav", "audio/x-wav": "wav", "audio/ogg": "ogg", "audio/webm": "webm", "audio/3gpp": "3gp"}
FUTURE_SKEW = timedelta(minutes=10)


def _my_audit(db, audit_id, user) -> Audit:
    a = db.get(Audit, audit_id)
    if not a or not is_auditor_on(db, a.id, user.id):
        raise HTTPException(404, "Audit not found")
    return a


def _editable(a: Audit):
    if a.status not in AUDITOR_EDITABLE:
        msg = {"assigned": "Start the audit first",
               "submitted": "This audit has been submitted and is locked"}.get(a.status, f"Audit is {a.status} and cannot be edited")
        raise HTTPException(409, msg)


def _device_time(t: datetime | None) -> datetime:
    """Accept device timestamps (offline work) but never from the future."""
    now = utcnow()
    if not t:
        return now
    if t.tzinfo is None:
        raise HTTPException(422, "Timestamps must include a timezone offset")
    return min(t, now + FUTURE_SKEW)


def _gps_event(db, a, user, event, gps, reason=None) -> LocationEvent:
    dist, within, why = check_geofence(a.location, a.template.settings or {}, gps.latitude, gps.longitude, gps.accuracy_m)
    exc = within is False
    le = LocationEvent(audit_id=a.id, user_id=user.id, event=event, latitude=gps.latitude, longitude=gps.longitude,
                       accuracy_m=gps.accuracy_m, address=gps.address, distance_m=dist, within_geofence=within,
                       is_exception=exc, exception_reason=(f"{why}. Auditor note: {reason}" if reason else why) if exc else None,
                       recorded_at=_device_time(gps.recorded_at), received_at=utcnow())
    db.add(le)
    if exc:
        a.has_location_exception = True
    return le


# ------------------------------------------------------------------ dashboard
@router.get("/dashboard")
def dashboard(db: DB, user=Depends(require("audits.execute"))):
    mine = select(Audit).join(AuditAuditor, AuditAuditor.audit_id == Audit.id).where(AuditAuditor.user_id == user.id)
    audits = db.scalars(mine.order_by(Audit.due_at)).unique().all()
    now = utcnow()
    counts = {"total": len(audits), "pending": 0, "in_progress": 0, "submitted": 0, "completed": 0, "returned": 0,
              "rejected": 0, "overdue": 0}
    for a in audits:
        if a.status == "assigned":
            counts["pending"] += 1
        elif a.status == "in_progress":
            counts["in_progress"] += 1
        elif a.status in ("submitted", "under_review"):
            counts["submitted"] += 1
        elif a.status == "approved":
            counts["completed"] += 1
        elif a.status == "returned":
            counts["returned"] += 1
        elif a.status == "rejected":
            counts["rejected"] += 1
        if a.status in ("assigned", "in_progress", "returned") and a.due_at < now:
            counts["overdue"] += 1
    upcoming = [audit_card(a) for a in audits if a.status in ("assigned", "in_progress", "returned")][:10]
    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == user.id,
                                                                             Notification.read_at.is_(None)))
    return {"counts": counts, "upcoming": upcoming, "unread_notifications": unread}


@router.get("/audits")
def my_audits(db: DB, user=Depends(require("audits.execute")), status: str | None = None):
    stmt = select(Audit).join(AuditAuditor, AuditAuditor.audit_id == Audit.id).where(AuditAuditor.user_id == user.id)
    if status:
        stmt = stmt.where(Audit.status.in_(status.split(",")))
    rows = db.scalars(stmt.order_by(Audit.due_at)).unique().all()
    scores = {s.audit_id: s for s in db.scalars(select(AuditScore).where(AuditScore.audit_id.in_([a.id for a in rows])))}
    return [audit_card(a, scores.get(a.id) if a.status == "approved" else None) for a in rows]


@router.get("/audits/{audit_id}/package")
def audit_package(audit_id: uuid.UUID, db: DB, user=Depends(require("audits.execute"))):
    """Everything the app needs to run the audit offline: details, instructions, questionnaire,
    and any answers/evidence already synced (e.g. after a return for correction)."""
    a = _my_audit(db, audit_id, user)
    loc = a.location
    media = db.scalars(select(Media).where(Media.audit_id == a.id, Media.deleted_at.is_(None))).all()
    notes = db.scalars(select(SectionNote).where(SectionNote.audit_id == a.id)).all()
    from app.models import AuditEvent
    return_comment = db.scalar(select(AuditEvent.comment).where(AuditEvent.audit_id == a.id, AuditEvent.event == "returned")
                               .order_by(AuditEvent.created_at.desc()).limit(1))
    return {
        "audit": audit_card(a),
        "instructions": "\n\n".join(x for x in [a.template.instructions, a.instructions] if x),
        "return_comment": return_comment if a.status == "returned" else None,
        "location": {"name": loc.name, "code": loc.code, "address": loc.address, "city": loc.city, "state": loc.state,
                     "pincode": loc.pincode, "latitude": loc.latitude, "longitude": loc.longitude,
                     "geofence_radius_m": loc.geofence_radius_m or (a.template.settings or {}).get("geofence_radius_m"),
                     "contact_name": loc.contact_name, "contact_phone": loc.contact_phone},
        "client": {"name": a.client.name, "requirements": a.client.requirements},
        "template": template_out(a.template),
        "responses": [{"question_id": str(r.question_id), "value": r.value, "remarks": r.remarks,
                       "answered_at": r.answered_at} for r in db.scalars(select(AuditResponse).where(AuditResponse.audit_id == a.id))],
        "section_notes": [{"section_id": str(n.section_id), "text": n.text} for n in notes],
        "media": [_media_out(m) for m in media],
        "server_time": utcnow(),
    }


def _media_out(m: Media) -> dict:
    return {"id": m.id, "client_uuid": m.client_uuid, "kind": m.kind, "question_id": m.question_id,
            "section_id": m.section_id, "mime_type": m.mime_type, "size_bytes": m.size_bytes, "sha256": m.sha256,
            "source": m.source, "captured_at": m.captured_at, "latitude": m.latitude, "longitude": m.longitude,
            "gps_accuracy_m": m.gps_accuracy_m, "duration_sec": m.duration_sec, "language": m.language,
            "remarks": m.remarks, "uploaded_at": m.uploaded_at}


# ------------------------------------------------------------------ execution
@router.post("/audits/{audit_id}/start")
def start_audit(audit_id: uuid.UUID, body: StartAuditIn, db: DB, user=Depends(require("audits.execute"))):
    a = _my_audit(db, audit_id, user)
    if a.status == "in_progress":  # retry from an offline queue
        return {"status": a.status, "started_at": a.started_at, "already_started": True}
    if a.status != "assigned":
        raise HTTPException(409, f"Audit is {a.status} and cannot be started")
    dist, within, why = check_geofence(a.location, a.template.settings or {}, body.gps.latitude, body.gps.longitude,
                                       body.gps.accuracy_m)
    if within is False and (a.template.settings or {}).get("geofence_block_start"):
        raise HTTPException(403, f"{why}. Move closer to the location to start this audit.")
    le = _gps_event(db, a, user, "start", body.gps, body.exception_reason)
    a.started_at = _device_time(body.started_at)
    a.started_by_id = user.id
    a.start_device = body.device
    a.last_sync_at = utcnow()
    audit_event(db, a, user, "started", "in_progress",
                data={"distance_m": dist, "within_geofence": within, "device": body.device})
    db.commit()
    return {"status": a.status, "started_at": a.started_at, "distance_m": le.distance_m,
            "within_geofence": le.within_geofence, "location_exception": le.is_exception,
            "warning": le.exception_reason}


@router.put("/audits/{audit_id}/responses")
def save_responses(audit_id: uuid.UUID, body: ResponsesIn, db: DB, user=Depends(require("audits.execute"))):
    """Upsert answers. Later device timestamps win, so a stale offline copy never overwrites a newer answer."""
    a = _my_audit(db, audit_id, user)
    _editable(a)
    qids = {q.id: q for s in a.template.sections for q in s.questions}
    sids = {s.id for s in a.template.sections}
    existing = {r.question_id: r for r in db.scalars(select(AuditResponse).where(AuditResponse.audit_id == a.id))}
    saved = skipped = 0
    for r in body.responses:
        if r.question_id not in qids:
            raise HTTPException(422, f"Question {r.question_id} is not part of this audit")
        q = qids[r.question_id]
        if r.value.get("na") and not q.allow_na:
            raise HTTPException(422, f"Question {q.code} cannot be marked Not Applicable")
        t = _device_time(r.answered_at)
        cur = existing.get(r.question_id)
        if cur and cur.answered_at and cur.answered_at > t:
            skipped += 1
            continue
        if not cur:
            cur = AuditResponse(audit_id=a.id, question_id=r.question_id)
            db.add(cur)
            existing[r.question_id] = cur
        cur.value, cur.remarks, cur.answered_by_id, cur.answered_at = r.value, r.remarks, user.id, t
        saved += 1
    for n in body.section_notes:
        sid = uuid.UUID(str(n.get("section_id")))
        if sid not in sids:
            raise HTTPException(422, "Section is not part of this audit")
        note = db.scalar(select(SectionNote).where(SectionNote.audit_id == a.id, SectionNote.section_id == sid))
        if not note:
            note = SectionNote(audit_id=a.id, section_id=sid, author_id=user.id, text="")
            db.add(note)
        note.text = str(n.get("text") or "")
    a.last_sync_at = utcnow()
    db.commit()
    return {"saved": saved, "skipped_stale": skipped, "last_sync_at": a.last_sync_at}


@router.post("/audits/{audit_id}/media", status_code=201)
async def upload_media(
    audit_id: uuid.UUID, db: DB, user=Depends(require("audits.execute")),
    file: UploadFile = File(...), client_uuid: uuid.UUID = Form(...), kind: str = Form(..., pattern="^(photo|audio)$"),
    question_id: uuid.UUID | None = Form(None), section_id: uuid.UUID | None = Form(None),
    captured_at: datetime | None = Form(None), latitude: float | None = Form(None), longitude: float | None = Form(None),
    gps_accuracy_m: float | None = Form(None), source: str = Form("camera", pattern="^(camera|gallery|recorder)$"),
    remarks: str | None = Form(None), duration_sec: float | None = Form(None), language: str | None = Form(None),
    device_meta: str | None = Form(None), sha256: str | None = Form(None, description="Optional client-side hash"),
):
    a = _my_audit(db, audit_id, user)
    dup = db.scalar(select(Media).where(Media.client_uuid == client_uuid))
    if dup:  # retry of an upload that already landed
        if dup.audit_id != a.id:
            raise HTTPException(409, "client_uuid already used")
        return {**_media_out(dup), "duplicate": True}
    _editable(a)
    q = None
    if question_id:
        q = db.get(TemplateQuestion, question_id)
        if not q or db.get(TemplateSection, q.section_id).template_id != a.template_id:
            raise HTTPException(422, "Question is not part of this audit")
        section_id = q.section_id
    settings = a.template.settings or {}
    if kind == "photo" and source == "gallery":
        camera_only = settings.get("camera_only") or (a.client.requirements or {}).get("camera_only") or \
            (q and (q.evidence or {}).get("camera_only")) or settings.get("allow_gallery") is False
        if camera_only:
            raise HTTPException(422, "This audit only accepts photos taken with the camera")
    ctype = (file.content_type or "").lower()
    allowed = PHOTO_TYPES if kind == "photo" else AUDIO_TYPES
    if ctype not in allowed:
        raise HTTPException(415, f"Unsupported {kind} type '{ctype}'")
    data = await file.read()
    limit = get_settings().MAX_UPLOAD_MB * 1024 * 1024
    if not data or len(data) > limit:
        raise HTTPException(413, f"File must be between 1 byte and {get_settings().MAX_UPLOAD_MB} MB")
    digest = hashlib.sha256(data).hexdigest()
    if sha256 and sha256.lower() != digest:
        raise HTTPException(422, "File was corrupted in transit (checksum mismatch); please retry")
    exif = {}
    if kind == "photo" and ctype in ("image/jpeg", "image/png", "image/webp"):
        try:
            from PIL import Image
            with Image.open(io.BytesIO(data)) as im:
                im.verify()
            with Image.open(io.BytesIO(data)) as im:
                exif = {"width": im.width, "height": im.height}
                raw = im.getexif()
                for tag, name in ((306, "datetime"), (271, "make"), (272, "model"), (305, "software")):
                    if raw.get(tag):
                        exif[name] = str(raw.get(tag))
        except Exception:
            raise HTTPException(422, "File is not a valid image")
    meta = {}
    if device_meta:
        try:
            meta = json.loads(device_meta)
        except ValueError:
            raise HTTPException(422, "device_meta must be JSON")
    if exif:
        meta["exif"] = exif
    key = f"audits/{a.id}/{kind}/{client_uuid}.{allowed[ctype]}"
    get_storage().put(key, data, ctype)  # stored exactly as received
    m = Media(audit_id=a.id, question_id=question_id, section_id=section_id, client_uuid=client_uuid, kind=kind,
              storage_key=key, mime_type=ctype, size_bytes=len(data), sha256=digest,
              original_filename=(file.filename or "")[:255], source=source,
              captured_at=_device_time(captured_at) if captured_at else None, latitude=latitude, longitude=longitude,
              gps_accuracy_m=gps_accuracy_m, duration_sec=duration_sec, language=language, remarks=remarks,
              device_meta=meta, uploaded_by_id=user.id, uploaded_at=utcnow())
    db.add(m)
    if latitude is not None and longitude is not None:
        from app.schemas.common import GPSFix
        _gps_event(db, a, user, "evidence", GPSFix(latitude=latitude, longitude=longitude, accuracy_m=gps_accuracy_m,
                                                    recorded_at=captured_at))
    a.last_sync_at = utcnow()
    db.commit()
    return {**_media_out(m), "duplicate": False}


@router.patch("/audits/{audit_id}/media/{media_id}")
def update_media_remarks(audit_id: uuid.UUID, media_id: uuid.UUID, remarks: str, db: DB,
                         user=Depends(require("audits.execute"))):
    a = _my_audit(db, audit_id, user)
    _editable(a)
    m = db.get(Media, media_id)
    if not m or m.audit_id != a.id or m.deleted_at:
        raise HTTPException(404, "Evidence not found")
    m.remarks = remarks
    db.commit()
    return _media_out(m)


@router.delete("/audits/{audit_id}/media/{media_id}", status_code=204)
def delete_media(audit_id: uuid.UUID, media_id: uuid.UUID, db: DB, user=Depends(require("audits.execute"))):
    """Before submission an auditor may discard a photo or recording (e.g. to re-record).
    It is soft-deleted so the file and the fact it existed are retained for audit trail."""
    a = _my_audit(db, audit_id, user)
    _editable(a)
    m = db.get(Media, media_id)
    if not m or m.audit_id != a.id:
        raise HTTPException(404, "Evidence not found")
    if not m.deleted_at:
        m.deleted_at = utcnow()
        log_activity(db, user, "media.discard", "media", m.id, {"audit": a.audit_code})
    db.commit()


@router.get("/audits/{audit_id}/validate")
def validate(audit_id: uuid.UUID, db: DB, user=Depends(require("audits.execute"))):
    """Pre-submission check and summary (the app also runs the same rules offline)."""
    a = _my_audit(db, audit_id, user)
    return _validation(db, a)


def _validation(db, a: Audit):
    resp = responses_map(db, a.id)
    ev = evidence_map(db, a.id)
    problems = validate_submission(a.template, resp, ev)
    questions = [q for s in a.template.sections for q in s.questions]
    unanswered_sections = [s.title for s in a.template.sections
                           if s.questions and not any(str(q.id) in resp or ev.get(str(q.id)) for q in s.questions)]
    photos = db.scalar(select(func.count()).select_from(Media).where(Media.audit_id == a.id, Media.kind == "photo", Media.deleted_at.is_(None)))
    audio = db.scalar(select(func.count()).select_from(Media).where(Media.audit_id == a.id, Media.kind == "audio", Media.deleted_at.is_(None)))
    return {"ok": not problems, "problems": problems, "unanswered_sections": unanswered_sections,
            "summary": {"questions": len(questions), "answered": len(resp), "photos": photos, "recordings": audio,
                        "mandatory_missing": sum(1 for p in problems if p["problem"].startswith("Mandatory"))}}


@router.post("/audits/{audit_id}/submit")
def submit_audit(audit_id: uuid.UUID, body: SubmitIn, db: DB, user=Depends(require("audits.execute"))):
    a = _my_audit(db, audit_id, user)
    prior = db.scalar(select(Submission).where(Submission.client_uuid == body.client_uuid))
    if prior:  # duplicate tap or offline retry
        if prior.audit_id != a.id:
            raise HTTPException(409, "client_uuid already used")
        return {"submission_code": prior.submission_code, "submitted_at": prior.submitted_at, "status": a.status,
                "duplicate": True}
    _editable(a)
    check = _validation(db, a)
    if not check["ok"]:
        raise HTTPException(422, {"message": "Audit is incomplete", **check})
    attempt = (db.scalar(select(func.count()).select_from(Submission).where(Submission.audit_id == a.id)) or 0) + 1
    le = _gps_event(db, a, user, "submit", body.gps)
    sub = Submission(audit_id=a.id, submission_code=next_code(db, "TSG-S"), client_uuid=body.client_uuid,
                     attempt=attempt, submitted_by_id=user.id, submitted_at=_device_time(body.submitted_at),
                     received_at=utcnow(), summary=check["summary"], device_info=body.device)
    db.add(sub)
    a.submitted_at = sub.submitted_at
    a.last_sync_at = utcnow()
    audit_event(db, a, user, "submitted", "submitted",
                data={"submission_code": sub.submission_code, "attempt": attempt, "within_geofence": le.within_geofence})
    compute_and_store_score(db, a)
    reviewers = db.scalars(select(User).join(Role).where(User.is_active.is_(True))).all()
    for r in reviewers:
        if "audits.review" in r.role.permission_codes:
            db.add(Notification(user_id=r.id, title=f"Audit {a.audit_code} submitted",
                                body=f"{a.location.name} by {user.full_name}", link=f"/review/{a.id}", created_at=utcnow()))
    log_activity(db, user, "audit.submit", "audit", a.id, {"submission": sub.submission_code})
    db.commit()
    from app.services.pipeline import enqueue_analysis
    enqueue_analysis(a.id)
    return {"submission_code": sub.submission_code, "submitted_at": sub.submitted_at, "status": a.status,
            "duplicate": False, "location_exception": le.is_exception}


# ------------------------------------------------------------------ notifications & files
@router.get("/notifications")
def notifications(db: DB, user: CurrentUser, unread_only: bool = False):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    return [{"id": n.id, "title": n.title, "body": n.body, "link": n.link, "read": n.read_at is not None,
             "created_at": n.created_at} for n in db.scalars(stmt.order_by(Notification.created_at.desc()).limit(100))]


@router.post("/notifications/read-all", status_code=204)
def read_all(db: DB, user: CurrentUser):
    db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at.is_(None)).update(
        {Notification.read_at: utcnow()})
    db.commit()


media_router = APIRouter(tags=["files"])


@media_router.get("/media/{media_id}/file")
def download_media(media_id: uuid.UUID, db: DB, user: CurrentUser):
    """Evidence is only served through this permission-checked endpoint."""
    m = db.get(Media, media_id)
    if not m:
        raise HTTPException(404, "Not found")
    get_visible_audit(db, m.audit_id, user)
    try:
        data = get_storage().get(m.storage_key)
    except (FileNotFoundError, KeyError):
        raise HTTPException(404, "The evidence file is missing from storage")
    return Response(data, media_type=m.mime_type, headers={"Cache-Control": "private, max-age=3600",
                                                          "X-Content-SHA256": m.sha256})
