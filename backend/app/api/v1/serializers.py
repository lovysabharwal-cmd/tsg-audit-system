from app.core.security import utcnow
from app.models import Audit, User
from app.schemas.common import AuditCard, AuditorRef, MeOut, UserOut


def user_out(u: User) -> UserOut:
    return UserOut(
        id=u.id, user_code=u.user_code, full_name=u.full_name, email=u.email, phone=u.phone,
        role_code=u.role.code, role_name=u.role.name, region_id=u.region_id,
        region_name=u.region.name if u.region else None, client_id=u.client_id, is_active=u.is_active,
        last_login_at=u.last_login_at, profile=u.profile or {}, created_at=u.created_at,
    )


def me_out(u: User) -> MeOut:
    return MeOut(**user_out(u).model_dump(), permissions=sorted(u.role.permission_codes))


def audit_card(a: Audit, score=None) -> AuditCard:
    loc = a.location
    return AuditCard(
        id=a.id, audit_code=a.audit_code, status=a.status, priority=a.priority, audit_type=a.template.audit_type,
        client_id=a.client_id, client_name=a.client.name, brand_name=loc.brand.name if loc.brand else None,
        location_id=loc.id, location_name=loc.name, location_code=loc.code, city=loc.city,
        region_name=loc.region.name if loc.region else None, scheduled_date=a.scheduled_date, due_at=a.due_at,
        is_overdue=a.status in ("assigned", "in_progress", "returned") and a.due_at < utcnow(),
        started_at=a.started_at, submitted_at=a.submitted_at, last_sync_at=a.last_sync_at,
        has_location_exception=a.has_location_exception,
        auditors=[AuditorRef(id=x.user.id, user_code=x.user.user_code, full_name=x.user.full_name,
                             phone=x.user.phone, is_lead=x.is_lead) for x in a.auditors],
        score_pct=score.percentage if score else None, result=score.result if score else None,
    )
