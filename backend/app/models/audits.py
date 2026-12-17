import uuid
from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, Timestamps, UUIDPk
from app.models.org import Client, Location, User
from app.models.templates import AuditTemplate


class Audit(UUIDPk, Timestamps, Base):
    """An audit assignment and its execution record."""

    __tablename__ = "audits"
    audit_code: Mapped[str] = mapped_column(String(30), unique=True, index=True)  # TSG-A-2026-000001
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clients.id"), index=True)
    brand_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("brands.id"))
    location_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("locations.id"), index=True)
    template_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audit_templates.id"))
    status: Mapped[str] = mapped_column(String(20), default="assigned", index=True)
    priority: Mapped[str] = mapped_column(String(10), default="normal")
    scheduled_date: Mapped[date] = mapped_column(Date)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    instructions: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    start_device: Mapped[dict] = mapped_column(JSONB, default=dict)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    has_location_exception: Mapped[bool] = mapped_column(Boolean, default=False)

    client: Mapped[Client] = relationship(lazy="joined", foreign_keys=[client_id])
    location: Mapped[Location] = relationship(lazy="joined")
    template: Mapped[AuditTemplate] = relationship(lazy="joined")
    auditors: Mapped[list["AuditAuditor"]] = relationship(
        back_populates="audit", cascade="all, delete-orphan", lazy="selectin"
    )


class AuditAuditor(Base):
    __tablename__ = "audit_auditors"
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    is_lead: Mapped[bool] = mapped_column(Boolean, default=False)
    audit: Mapped[Audit] = relationship(back_populates="auditors")
    user: Mapped[User] = relationship(lazy="joined")


class AuditResponse(UUIDPk, Timestamps, Base):
    """The auditor's own answer. Never modified by AI."""

    __tablename__ = "audit_responses"
    __table_args__ = (UniqueConstraint("audit_id", "question_id"),)
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("template_questions.id"))
    value: Mapped[dict] = mapped_column(JSONB, default=dict)  # {"v": <answer>} or {"na": true}
    remarks: Mapped[str | None] = mapped_column(Text)
    answered_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # device time of the answer


class SectionNote(UUIDPk, Timestamps, Base):
    __tablename__ = "audit_section_notes"
    __table_args__ = (UniqueConstraint("audit_id", "section_id"),)
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), index=True)
    section_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("template_sections.id"))
    text: Mapped[str] = mapped_column(Text)
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))


class Media(UUIDPk, Base):
    """Photo or audio evidence. The original file is kept unaltered; sha256 detects tampering/duplicates."""

    __tablename__ = "media"
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("template_questions.id"))
    section_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("template_sections.id"))
    client_uuid: Mapped[uuid.UUID] = mapped_column(unique=True)  # generated on the device; makes uploads idempotent
    kind: Mapped[str] = mapped_column(String(10))
    storage_key: Mapped[str] = mapped_column(String(500))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(String(10), default="camera")  # camera | gallery | recorder
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    gps_accuracy_m: Mapped[float | None] = mapped_column(Float)
    duration_sec: Mapped[float | None] = mapped_column(Float)
    language: Mapped[str | None] = mapped_column(String(10))  # audio language hint, e.g. en, hi
    remarks: Mapped[str | None] = mapped_column(Text)
    device_meta: Mapped[dict] = mapped_column(JSONB, default=dict)  # EXIF, device model, app version
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # soft delete before submission


class LocationEvent(UUIDPk, Base):
    """GPS fixes recorded only during an active audit (start, evidence, submit)."""

    __tablename__ = "location_events"
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    event: Mapped[str] = mapped_column(String(20))  # start | submit | evidence
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    accuracy_m: Mapped[float | None] = mapped_column(Float)
    address: Mapped[str | None] = mapped_column(Text)
    distance_m: Mapped[float | None] = mapped_column(Float)
    within_geofence: Mapped[bool | None] = mapped_column(Boolean)
    is_exception: Mapped[bool] = mapped_column(Boolean, default=False)
    exception_reason: Mapped[str | None] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # device time
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Submission(UUIDPk, Base):
    __tablename__ = "submissions"
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), index=True)
    submission_code: Mapped[str] = mapped_column(String(40), unique=True)
    client_uuid: Mapped[uuid.UUID] = mapped_column(unique=True)  # device-generated; blocks duplicate submits
    attempt: Mapped[int] = mapped_column(Integer, default=1)  # >1 after a return-for-correction
    submitted_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # device time
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    summary: Mapped[dict] = mapped_column(JSONB, default=dict)  # counts of answers/photos/audio
    device_info: Mapped[dict] = mapped_column(JSONB, default=dict)


class AuditEvent(UUIDPk, Base):
    """Full status and review history of an audit: assignment, start, submit, comments, approvals."""

    __tablename__ = "audit_events"
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    event: Mapped[str] = mapped_column(String(30))  # created|assigned|started|submitted|comment|approved|...
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str | None] = mapped_column(String(20))
    comment: Mapped[str | None] = mapped_column(Text)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor: Mapped[User | None] = relationship(lazy="joined")
