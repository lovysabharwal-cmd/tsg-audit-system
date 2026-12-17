import uuid
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import Audit, AuditAuditor, User

bearer = HTTPBearer(auto_error=False)
DB = Annotated[Session, Depends(get_db)]


def get_current_user(db: DB, creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", {"WWW-Authenticate": "Bearer"})
    if not creds:
        raise unauthorized
    try:
        payload = decode_access_token(creds.credentials)
        user = db.get(User, uuid.UUID(payload["sub"]))
    except (jwt.PyJWTError, ValueError, KeyError):
        raise unauthorized
    if not user or not user.is_active or user.token_version != payload.get("tv"):
        raise unauthorized
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def has_perm(user: User, perm: str) -> bool:
    return perm in user.role.permission_codes


def require(*perms: str, any_of: bool = False):
    """Dependency: user must hold all (or any, with any_of) of the given permissions."""

    def checker(user: CurrentUser) -> User:
        held = user.role.permission_codes
        ok = any(p in held for p in perms) if any_of else all(p in held for p in perms)
        if not ok:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to do this")
        return user

    return checker


def is_auditor_on(db: Session, audit_id, user_id) -> bool:
    return db.execute(
        select(AuditAuditor).where(AuditAuditor.audit_id == audit_id, AuditAuditor.user_id == user_id)
    ).first() is not None


def get_visible_audit(db: Session, audit_id: uuid.UUID, user: User) -> Audit:
    """Loads an audit the user may see: staff with audits.view_all, assigned auditors,
    or client admins for their own client's approved audits. 404 otherwise (no existence leak)."""
    audit = db.get(Audit, audit_id)
    if audit:
        if has_perm(user, "audits.view_all"):
            return audit
        if has_perm(user, "audits.execute") and is_auditor_on(db, audit.id, user.id):
            return audit
        if user.client_id and audit.client_id == user.client_id and audit.status == "approved":
            return audit
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Audit not found")
