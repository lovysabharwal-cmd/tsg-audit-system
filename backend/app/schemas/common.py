import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel):
    items: list[Any]
    total: int
    page: int
    page_size: int


# ---------- auth ----------
class LoginIn(BaseModel):
    identifier: str = Field(description="Email, mobile number or user code")
    password: str
    device: dict = {}


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: "MeOut"


class RefreshIn(BaseModel):
    refresh_token: str


class ForgotIn(BaseModel):
    identifier: str


class ResetIn(BaseModel):
    token: str
    new_password: str


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str


# ---------- org ----------
class RoleOut(ORM):
    id: uuid.UUID
    code: str
    name: str
    is_system: bool
    permissions: list[str] = []


class RoleIn(BaseModel):
    code: str = Field(pattern=r"^[a-z_]{3,50}$")
    name: str
    permissions: list[str]


class RegionIn(BaseModel):
    code: str
    name: str


class RegionOut(ORM):
    id: uuid.UUID
    code: str
    name: str


class UserBase(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str | None = Field(None, pattern=r"^\+?[0-9]{10,15}$")
    role_code: str
    region_id: uuid.UUID | None = None
    client_id: uuid.UUID | None = None
    profile: dict = {}


class UserCreate(UserBase):
    password: str
    user_code: str | None = None  # generated when omitted


class UserUpdate(BaseModel):
    full_name: str | None = None
    email: EmailStr | None = None
    phone: str | None = Field(None, pattern=r"^\+?[0-9]{10,15}$")
    role_code: str | None = None
    region_id: uuid.UUID | None = None
    client_id: uuid.UUID | None = None
    profile: dict | None = None
    is_active: bool | None = None
    password: str | None = None


class UserOut(ORM):
    id: uuid.UUID
    user_code: str
    full_name: str
    email: str
    phone: str | None
    role_code: str
    role_name: str
    region_id: uuid.UUID | None
    region_name: str | None
    client_id: uuid.UUID | None
    is_active: bool
    last_login_at: datetime | None
    profile: dict
    created_at: datetime


class MeOut(UserOut):
    permissions: list[str]


class ClientIn(BaseModel):
    code: str
    name: str
    industry: str | None = None
    contact_name: str | None = None
    contact_email: EmailStr | None = None
    contact_phone: str | None = None
    is_active: bool = True
    branding: dict = {}
    requirements: dict = {}


class BrandIn(BaseModel):
    name: str
    is_active: bool = True


class BrandOut(ORM):
    id: uuid.UUID
    client_id: uuid.UUID
    name: str
    is_active: bool


class ClientOut(ORM):
    id: uuid.UUID
    code: str
    name: str
    industry: str | None
    contact_name: str | None
    contact_email: str | None
    contact_phone: str | None
    is_active: bool
    branding: dict
    requirements: dict
    brands: list[BrandOut] = []


class LocationIn(BaseModel):
    client_id: uuid.UUID
    brand_id: uuid.UUID | None = None
    region_id: uuid.UUID | None = None
    code: str
    name: str
    location_type: str = "store"
    address: str | None = None
    city: str | None = None
    state: str | None = None
    pincode: str | None = None
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    geofence_radius_m: int | None = Field(None, ge=10, le=50_000)
    contact_name: str | None = None
    contact_phone: str | None = None
    is_active: bool = True


class LocationOut(LocationIn, ORM):
    id: uuid.UUID
    client_name: str | None = None
    brand_name: str | None = None
    region_name: str | None = None


# ---------- templates ----------
QUESTION_TYPES = "multiple_choice|yes_no|rating|numeric|text|dropdown|datetime|photo|voice|multi_photo|observation"


class QuestionIn(BaseModel):
    id: uuid.UUID | None = None
    code: str
    text: str
    help_text: str | None = None
    type: str = Field(pattern=f"^({QUESTION_TYPES})$")
    is_mandatory: bool = True
    allow_na: bool = False
    config: dict = {}
    weight: float = Field(1.0, ge=0)
    max_score: float = Field(0.0, ge=0)
    scoring: dict = {}
    pass_condition: dict = {}
    is_critical: bool = False
    negative_marks: float = Field(0.0, ge=0)
    evidence: dict = {}
    ai_guidance: str | None = None


class QuestionOut(QuestionIn, ORM):
    id: uuid.UUID
    order: int


class SectionIn(BaseModel):
    id: uuid.UUID | None = None
    title: str
    description: str | None = None
    weight: float = Field(1.0, ge=0)
    questions: list[QuestionIn] = []


class SectionOut(ORM):
    id: uuid.UUID
    title: str
    description: str | None
    order: int
    weight: float
    questions: list[QuestionOut]


class TemplateIn(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z0-9_-]{2,50}$")
    name: str
    description: str | None = None
    audit_type: str = "Store Audit"
    client_id: uuid.UUID | None = None
    instructions: str | None = None
    settings: dict = {}
    sections: list[SectionIn] = []


class TemplateSummary(ORM):
    id: uuid.UUID
    code: str
    version: int
    name: str
    audit_type: str
    client_id: uuid.UUID | None
    status: str
    published_at: datetime | None
    updated_at: datetime
    question_count: int = 0


class TemplateOut(TemplateSummary):
    description: str | None
    instructions: str | None
    settings: dict
    sections: list[SectionOut]


# ---------- audits ----------
class AuditCreate(BaseModel):
    location_id: uuid.UUID
    template_id: uuid.UUID
    auditor_ids: list[uuid.UUID] = Field(min_length=1)
    lead_auditor_id: uuid.UUID | None = None
    scheduled_date: date
    due_at: datetime
    instructions: str | None = None
    priority: str = Field("normal", pattern="^(low|normal|high|urgent)$")


class AuditUpdate(BaseModel):
    auditor_ids: list[uuid.UUID] | None = None
    lead_auditor_id: uuid.UUID | None = None
    scheduled_date: date | None = None
    due_at: datetime | None = None
    instructions: str | None = None
    priority: str | None = Field(None, pattern="^(low|normal|high|urgent)$")


class AuditorRef(BaseModel):
    id: uuid.UUID
    user_code: str
    full_name: str
    phone: str | None
    is_lead: bool


class AuditCard(BaseModel):
    id: uuid.UUID
    audit_code: str
    status: str
    priority: str
    audit_type: str
    client_id: uuid.UUID
    client_name: str
    brand_name: str | None
    location_id: uuid.UUID
    location_name: str
    location_code: str
    city: str | None
    region_name: str | None
    scheduled_date: date
    due_at: datetime
    is_overdue: bool
    started_at: datetime | None
    submitted_at: datetime | None
    last_sync_at: datetime | None
    has_location_exception: bool
    auditors: list[AuditorRef]
    score_pct: float | None = None
    result: str | None = None


class GPSFix(BaseModel):
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    accuracy_m: float | None = Field(None, ge=0)
    address: str | None = None
    recorded_at: datetime | None = None


class StartAuditIn(BaseModel):
    gps: GPSFix
    started_at: datetime | None = None  # device time (audits may be started offline)
    device: dict = {}
    exception_reason: str | None = None  # auditor's explanation when outside the geofence


class ResponseIn(BaseModel):
    question_id: uuid.UUID
    value: dict  # {"v": ...} or {"na": true}
    remarks: str | None = None
    answered_at: datetime | None = None


class ResponsesIn(BaseModel):
    responses: list[ResponseIn] = []
    section_notes: list[dict] = []  # [{"section_id":..., "text":...}]


class SubmitIn(BaseModel):
    client_uuid: uuid.UUID
    gps: GPSFix
    submitted_at: datetime | None = None
    device: dict = {}


class ReviewActionIn(BaseModel):
    comment: str | None = Field(None, max_length=5000)


class FindingIn(BaseModel):
    category: str
    severity: str = Field("medium", pattern="^(low|medium|high|critical)$")
    title: str
    description: str
    recommendation: str | None = None
    question_id: uuid.UUID | None = None
    media_id: uuid.UUID | None = None
    is_positive: bool = False


class FindingUpdate(BaseModel):
    status: str | None = Field(None, pattern="^(accepted|edited|dismissed)$")
    category: str | None = None
    severity: str | None = Field(None, pattern="^(low|medium|high|critical)$")
    title: str | None = None
    description: str | None = None
    recommendation: str | None = None


TokenOut.model_rebuild()
