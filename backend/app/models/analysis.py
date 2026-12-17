import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Timestamps, UUIDPk


class AuditScore(UUIDPk, Base):
    """Deterministic, rule-based score. AI never writes here."""

    __tablename__ = "audit_scores"
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), unique=True)
    total_score: Mapped[float] = mapped_column(Float)
    max_score: Mapped[float] = mapped_column(Float)
    percentage: Mapped[float] = mapped_column(Float)
    compliance_pct: Mapped[float | None] = mapped_column(Float)
    result: Mapped[str] = mapped_column(String(10))  # pass | fail
    critical_failures: Mapped[list] = mapped_column(JSONB, default=list)
    section_scores: Mapped[list] = mapped_column(JSONB, default=list)
    question_scores: Mapped[list] = mapped_column(JSONB, default=list)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    engine_version: Mapped[str] = mapped_column(String(20))


class AIJob(UUIDPk, Timestamps, Base):
    __tablename__ = "ai_jobs"
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), index=True)
    media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("media.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))  # photo | transcribe | voice | summary | report
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|running|done|failed
    provider: Mapped[str | None] = mapped_column(String(50))
    model: Mapped[str | None] = mapped_column(String(100))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Transcription(UUIDPk, Base):
    __tablename__ = "transcriptions"
    media_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("media.id", ondelete="CASCADE"), unique=True)
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), index=True)
    language: Mapped[str | None] = mapped_column(String(10))
    text: Mapped[str] = mapped_column(Text)
    translated_text: Mapped[str | None] = mapped_column(Text)  # English rendering of a Hindi recording
    segments: Mapped[list] = mapped_column(JSONB, default=list)
    provider: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Finding(UUIDPk, Timestamps, Base):
    """An observation. `source` keeps AI output distinguishable from reviewer-written findings;
    `ai_original` preserves the untouched AI text even after a reviewer edits it."""

    __tablename__ = "findings"
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="suggested")
    media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("media.id"))
    question_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("template_questions.id"))
    category: Mapped[str] = mapped_column(String(40))  # cleanliness|merchandising|compliance|service|complaint|positive|operational|other
    severity: Mapped[str] = mapped_column(String(10), default="medium")  # low|medium|high|critical
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    recommendation: Mapped[str | None] = mapped_column(Text)
    evidence_quote: Mapped[str | None] = mapped_column(Text)  # transcript excerpt or visual description
    confidence: Mapped[float | None] = mapped_column(Float)
    is_positive: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_original: Mapped[dict | None] = mapped_column(JSONB)
    edited_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class AuditSummary(UUIDPk, Timestamps, Base):
    __tablename__ = "audit_summaries"
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), unique=True)
    # {"executive_summary": str, "key_findings": [..], "critical_observations": [..], "positive_observations": [..],
    #  "non_compliance": [..], "operational_gaps": [..], "recommendations": [..], "corrective_actions": [..],
    #  "conclusion": str}
    content: Mapped[dict] = mapped_column(JSONB, default=dict)
    ai_original: Mapped[dict | None] = mapped_column(JSONB)
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, default=True)
    edited_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    provider: Mapped[str | None] = mapped_column(String(50))


class Report(UUIDPk, Base):
    __tablename__ = "reports"
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="draft")  # draft | final
    storage_key: Mapped[str] = mapped_column(String(500))
    size_bytes: Mapped[int] = mapped_column(Integer)
    generated_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ActivityLog(UUIDPk, Base):
    """Append-only security and data audit trail."""

    __tablename__ = "activity_log"
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Notification(UUIDPk, Base):
    __tablename__ = "notifications"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(300))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Counter(Base):
    """Gap-free yearly sequences for human-readable codes (audit codes, submission codes)."""

    __tablename__ = "counters"
    name: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[int] = mapped_column(Integer, default=0)


class CorrectiveAction(UUIDPk, Timestamps, Base):
    """A follow-up task raised from an audit (from a failed question, a finding, or manually)."""

    __tablename__ = "corrective_actions"
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), index=True)
    finding_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("findings.id", ondelete="SET NULL"))
    question_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("template_questions.id"))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(10), default="medium")  # low|medium|high|critical
    status: Mapped[str] = mapped_column(String(15), default="open", index=True)  # open|in_progress|done|verified|cancelled
    owner_name: Mapped[str | None] = mapped_column(String(150))  # store-side owner (e.g. store manager)
    owner_contact: Mapped[str | None] = mapped_column(String(150))
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(15), default="manual")  # manual | failed_question | finding | ai
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
