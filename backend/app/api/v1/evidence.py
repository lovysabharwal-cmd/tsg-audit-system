"""Evidence library and data export."""
import csv
import io
import uuid
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from app.api.deps import DB, has_perm, require
from app.models import (Audit, AuditAuditor, AuditResponse, AuditScore, Brand, Client, Location, Media, Region,
                        TemplateQuestion, TemplateSection, User)

router = APIRouter(tags=["evidence & export"])


def _scope(stmt, user, client_id):
    """Client admins only ever see their own client's approved audits."""
    if user.client_id and not has_perm(user, "audits.view_all"):
        return stmt.where(Audit.client_id == user.client_id, Audit.status == "approved")
    if client_id:
        stmt = stmt.where(Audit.client_id == client_id)
    return stmt


def _day_range(stmt, col, date_from, date_to):
    if date_from:
        stmt = stmt.where(col >= datetime.combine(date_from, time.min, timezone.utc))
    if date_to:
        stmt = stmt.where(col < datetime.combine(date_to + timedelta(days=1), time.min, timezone.utc))
    return stmt


@router.get("/evidence")
def evidence_library(db: DB, user=Depends(require("audits.view_all", "reports.view", any_of=True)),
                     kind: str | None = Query(None, pattern="^(photo|audio)$"), client_id: uuid.UUID | None = None,
                     location_id: uuid.UUID | None = None, auditor_id: uuid.UUID | None = None,
                     audit_id: uuid.UUID | None = None, question_code: str | None = None, source: str | None = None,
                     date_from: date | None = None, date_to: date | None = None,
                     page: int = Query(1, ge=1), page_size: int = Query(48, ge=1, le=200)):
    """Every photo and recording across audits, with the context needed to judge it."""
    stmt = (select(Media, Audit, Location, TemplateQuestion, User)
            .join(Audit, Audit.id == Media.audit_id).join(Location, Location.id == Audit.location_id)
            .outerjoin(TemplateQuestion, TemplateQuestion.id == Media.question_id)
            .join(User, User.id == Media.uploaded_by_id)
            .where(Media.deleted_at.is_(None)))
    stmt = _scope(stmt, user, client_id)
    if kind:
        stmt = stmt.where(Media.kind == kind)
    if location_id:
        stmt = stmt.where(Audit.location_id == location_id)
    if auditor_id:
        stmt = stmt.where(Media.uploaded_by_id == auditor_id)
    if audit_id:
        stmt = stmt.where(Media.audit_id == audit_id)
    if question_code:
        stmt = stmt.where(TemplateQuestion.code == question_code)
    if source:
        stmt = stmt.where(Media.source == source)
    stmt = _day_range(stmt, Media.captured_at, date_from, date_to)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.execute(stmt.order_by(Media.captured_at.desc().nulls_last()).offset((page - 1) * page_size).limit(page_size)).all()
    items = [{
        "id": m.id, "kind": m.kind, "mime_type": m.mime_type, "size_bytes": m.size_bytes, "sha256": m.sha256,
        "source": m.source, "captured_at": m.captured_at, "uploaded_at": m.uploaded_at, "latitude": m.latitude,
        "longitude": m.longitude, "gps_accuracy_m": m.gps_accuracy_m, "duration_sec": m.duration_sec,
        "language": m.language, "remarks": m.remarks, "exif": (m.device_meta or {}).get("exif"),
        "audit_id": a.id, "audit_code": a.audit_code, "audit_status": a.status,
        "client_name": a.client.name, "location_name": l.name, "location_code": l.code,
        "question_code": q.code if q else None, "question_text": q.text if q else None,
        "auditor": u.full_name,
    } for m, a, l, q, u in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


# ---------------------------------------------------------------- exports
def _audit_rows(db, user, client_id, status, date_from, date_to):
    stmt = select(Audit).join(Location, Location.id == Audit.location_id)
    stmt = _scope(stmt, user, client_id)
    if status:
        stmt = stmt.where(Audit.status.in_(status.split(",")))
    if date_from:
        stmt = stmt.where(Audit.scheduled_date >= date_from)
    if date_to:
        stmt = stmt.where(Audit.scheduled_date <= date_to)
    return db.scalars(stmt.order_by(Audit.scheduled_date, Audit.audit_code)).unique().all()


AUDIT_COLS = ["Audit ID", "Status", "Client", "Brand", "Store code", "Store", "City", "State", "Region", "Audit type",
              "Template", "Template version", "Auditors", "Scheduled", "Deadline", "Started", "Submitted", "Overdue",
              "Location exception", "Score %", "Compliance %", "Result", "Critical failures"]


def _audit_table(db, audits):
    scores = {s.audit_id: s for s in db.scalars(select(AuditScore).where(AuditScore.audit_id.in_([a.id for a in audits])))}
    brands = {b.id: b.name for b in db.scalars(select(Brand))}
    regions = {r.id: r.name for r in db.scalars(select(Region))}
    now = datetime.now(timezone.utc)
    out = []
    for a in audits:
        s = scores.get(a.id)
        loc = a.location
        out.append([
            a.audit_code, a.status, a.client.name, brands.get(a.brand_id, ""), loc.code, loc.name, loc.city or "",
            loc.state or "", regions.get(loc.region_id, ""), a.template.audit_type, a.template.name, a.template.version,
            ", ".join(x.user.full_name for x in a.auditors), a.scheduled_date, a.due_at, a.started_at, a.submitted_at,
            "Yes" if a.status in ("assigned", "in_progress", "returned") and a.due_at < now else "No",
            "Yes" if a.has_location_exception else "No",
            s.percentage if s else None, s.compliance_pct if s else None, s.result if s else "",
            "; ".join(c["code"] for c in s.critical_failures) if s else "",
        ])
    return out


RESP_COLS = ["Audit ID", "Client", "Store", "Section", "Question code", "Question", "Type", "Answer", "Not applicable",
             "Remarks", "Score", "Max score", "Passed", "Critical", "Photos", "Recordings", "Answered at"]


def _response_table(db, audits):
    ids = [a.id for a in audits]
    by_audit = {a.id: a for a in audits}
    resp = {(r.audit_id, r.question_id): r for r in db.scalars(select(AuditResponse).where(AuditResponse.audit_id.in_(ids)))}
    media = {}
    for aid, qid, kind, n in db.execute(select(Media.audit_id, Media.question_id, Media.kind, func.count())
                                        .where(Media.audit_id.in_(ids), Media.deleted_at.is_(None))
                                        .group_by(Media.audit_id, Media.question_id, Media.kind)):
        media.setdefault((aid, qid), {})[kind] = n
    scores = {s.audit_id: {q["question_id"]: q for q in s.question_scores}
              for s in db.scalars(select(AuditScore).where(AuditScore.audit_id.in_(ids)))}
    out = []
    for a in audits:
        for sec in a.template.sections:
            for q in sec.questions:
                r = resp.get((a.id, q.id))
                v = (r.value or {}) if r else {}
                ans = v.get("v")
                if isinstance(ans, list):
                    ans = ", ".join(map(str, ans))
                if q.type in ("multiple_choice", "dropdown") and ans is not None:
                    labels = {str(o.get("value")): o.get("label") for o in (q.config or {}).get("options", [])}
                    ans = ", ".join(labels.get(x.strip(), x.strip()) for x in str(ans).split(","))
                sc = scores.get(a.id, {}).get(str(q.id), {})
                m = media.get((a.id, q.id), {})
                out.append([a.audit_code, a.client.name, a.location.name, sec.title, q.code, q.text, q.type,
                            "" if ans is None else ans, "Yes" if v.get("na") else "", r.remarks if r else "",
                            sc.get("score"), sc.get("max_score"),
                            {True: "Yes", False: "No"}.get(sc.get("passed"), ""), "Yes" if q.is_critical else "",
                            m.get("photo", 0), m.get("audio", 0), r.answered_at if r else None])
    return out


def _fmt(v):
    if isinstance(v, datetime):
        return v.astimezone(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d %H:%M")
    return v


@router.get("/exports/audits")
def export_audits(db: DB, user=Depends(require("data.export")), fmt: str = Query("xlsx", pattern="^(xlsx|csv)$"),
                  client_id: uuid.UUID | None = None, status: str | None = None,
                  date_from: date | None = None, date_to: date | None = None, include_responses: bool = True):
    """Excel workbook (Audits + Responses sheets) or a CSV of audits. Times are in IST."""
    audits = _audit_rows(db, user, client_id, status, date_from, date_to)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(AUDIT_COLS)
        for row in _audit_table(db, audits):
            w.writerow([_fmt(x) for x in row])
        return StreamingResponse(iter(["\ufeff" + buf.getvalue()]), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="tsg-audits-{stamp}.csv"'})
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    sheets = [("Audits", AUDIT_COLS, _audit_table(db, audits))]
    if include_responses:
        sheets.append(("Responses", RESP_COLS, _response_table(db, audits)))
    for i, (name, cols, rows) in enumerate(sheets):
        ws = wb.active if i == 0 else wb.create_sheet()
        ws.title = name
        ws.append(cols)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="0B3D91")
        for row in rows:
            ws.append([_fmt(x) if not isinstance(x, date) or isinstance(x, datetime) else x for x in row])
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for j, col in enumerate(cols, 1):
            ws.column_dimensions[get_column_letter(j)].width = min(45, max(12, len(col) + 2))
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return StreamingResponse(out, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="tsg-audits-{stamp}.xlsx"'})
