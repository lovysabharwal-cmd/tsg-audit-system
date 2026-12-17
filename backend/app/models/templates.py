import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, Timestamps, UUIDPk


class AuditTemplate(UUIDPk, Timestamps, Base):
    """A questionnaire. Published templates are immutable; edits create a new version."""

    __tablename__ = "audit_templates"
    code: Mapped[str] = mapped_column(String(50), index=True)  # stable across versions
    version: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    audit_type: Mapped[str] = mapped_column(String(80), default="Store Audit")
    client_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("clients.id"))  # None = reusable by all
    status: Mapped[str] = mapped_column(String(20), default="draft")
    instructions: Mapped[str | None] = mapped_column(Text)
    # {"geofence_enabled": true, "geofence_radius_m": 200, "geofence_block_start": false,
    #  "camera_only": false, "expected_duration_min": 60, "pass_threshold_pct": 75,
    #  "critical_failure_fails_audit": true, "languages": ["en", "hi"]}
    settings: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    previous_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("audit_templates.id"))

    sections: Mapped[list["TemplateSection"]] = relationship(
        back_populates="template", order_by="TemplateSection.order", cascade="all, delete-orphan", lazy="selectin"
    )


class TemplateSection(UUIDPk, Base):
    __tablename__ = "template_sections"
    template_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audit_templates.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    order: Mapped[int] = mapped_column(Integer, default=0)
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    template: Mapped[AuditTemplate] = relationship(back_populates="sections")
    questions: Mapped[list["TemplateQuestion"]] = relationship(
        back_populates="section", order_by="TemplateQuestion.order", cascade="all, delete-orphan", lazy="selectin"
    )


class TemplateQuestion(UUIDPk, Base):
    __tablename__ = "template_questions"
    section_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("template_sections.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(50))  # e.g. Q1.3, stable for analytics across versions
    text: Mapped[str] = mapped_column(Text)
    help_text: Mapped[str | None] = mapped_column(Text)
    type: Mapped[str] = mapped_column(String(30))
    order: Mapped[int] = mapped_column(Integer, default=0)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    allow_na: Mapped[bool] = mapped_column(Boolean, default=False)
    # type config: {"options":[{"value","label","score"}], "multi": false, "min":1, "max":5, "unit":"..."}
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    max_score: Mapped[float] = mapped_column(Float, default=0.0)  # 0 = not scored
    # {"ranges":[{"min":0,"max":10,"score":5}]} or {"yes_score":..,"no_score":..}
    scoring: Mapped[dict] = mapped_column(JSONB, default=dict)
    # {"equals":"yes"} | {"in":["a","b"]} | {"min":3} | {"max":10} | {"min":1,"max":5}
    pass_condition: Mapped[dict] = mapped_column(JSONB, default=dict)
    is_critical: Mapped[bool] = mapped_column(Boolean, default=False)
    negative_marks: Mapped[float] = mapped_column(Float, default=0.0)  # deducted when the question fails
    # {"photo_required": bool, "min_photos": int, "max_photos": int, "voice_required": bool,
    #  "camera_only": bool, "remarks_required": bool, "photo_on_fail": bool}
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)
    ai_guidance: Mapped[str | None] = mapped_column(Text)  # what the photo AI should check for
    section: Mapped[TemplateSection] = relationship(back_populates="questions")
