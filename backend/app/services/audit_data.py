"""Helpers that gather an audit's responses and evidence in the shapes the scoring engine expects."""
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Audit, AuditResponse, Media


def responses_map(db: Session, audit_id) -> dict:
    out = {}
    for r in db.scalars(select(AuditResponse).where(AuditResponse.audit_id == audit_id)):
        out[str(r.question_id)] = {**(r.value or {}), "remarks": r.remarks}
    return out


def evidence_map(db: Session, audit_id) -> dict:
    """{question_id: {"photo": n, "audio": n}} for live (not deleted) media."""
    out: dict = defaultdict(lambda: {"photo": 0, "audio": 0})
    rows = db.execute(select(Media.question_id, Media.kind, func.count()).where(
        Media.audit_id == audit_id, Media.deleted_at.is_(None), Media.question_id.is_not(None)
    ).group_by(Media.question_id, Media.kind)).all()
    for qid, kind, n in rows:
        out[str(qid)][kind] = n
    return dict(out)


def evidence_counts_for_scoring(template, ev: dict) -> dict:
    counts = {}
    for s in template.sections:
        for q in s.questions:
            e = ev.get(str(q.id), {})
            counts[str(q.id)] = e.get("audio", 0) if q.type == "voice" else e.get("photo", 0)
    return counts


def compute_and_store_score(db: Session, audit: Audit):
    from app.core.security import utcnow
    from app.models import AuditScore
    from app.services.scoring import ENGINE_VERSION, score_audit

    resp = responses_map(db, audit.id)
    ev = evidence_map(db, audit.id)
    res = score_audit(audit.template, resp, evidence_counts_for_scoring(audit.template, ev))
    row = db.scalar(select(AuditScore).where(AuditScore.audit_id == audit.id)) or AuditScore(audit_id=audit.id)
    row.total_score, row.max_score, row.percentage = res.total_score, res.max_score, res.percentage
    row.compliance_pct, row.result = res.compliance_pct, res.result
    row.critical_failures, row.section_scores, row.question_scores = (
        res.critical_failures, res.section_scores, res.question_scores)
    row.computed_at, row.engine_version = utcnow(), ENGINE_VERSION
    db.add(row)
    return row
