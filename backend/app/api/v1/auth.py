from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import func, or_, select

from app.api.deps import DB, CurrentUser
from app.api.v1.serializers import me_out, user_out
from app.core.config import get_settings
from app.core.security import (create_access_token, hash_password, hash_token, new_opaque_token, utcnow,
                               validate_password_strength, verify_password)
from app.models import PasswordResetToken, User, UserSession
from app.schemas.common import (ChangePasswordIn, ForgotIn, LoginIn, MeOut, RefreshIn, ResetIn, TokenOut, UserUpdate)
from app.services.common import log_activity

router = APIRouter(prefix="/auth", tags=["auth"])
MAX_FAILED = 5
LOCK_MINUTES = 15


def _find_user(db, identifier: str) -> User | None:
    ident = identifier.strip()
    phone = ident.replace(" ", "")
    return db.execute(
        select(User).where(or_(func.lower(User.email) == ident.lower(), User.phone == phone,
                               func.upper(User.user_code) == ident.upper()))
    ).scalar_one_or_none()


def _issue(db, user: User, device: dict, ip: str | None) -> TokenOut:
    s = get_settings()
    now = utcnow()
    refresh = new_opaque_token()
    db.add(UserSession(user_id=user.id, refresh_token_hash=hash_token(refresh), device_info=device or {},
                       ip_address=ip, created_at=now, last_used_at=now,
                       expires_at=now + timedelta(days=s.REFRESH_TOKEN_DAYS)))
    return TokenOut(access_token=create_access_token(user.id, user.role.code, user.token_version),
                    refresh_token=refresh, expires_in=s.ACCESS_TOKEN_MINUTES * 60, user=me_out(user))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: DB, request: Request):
    user = _find_user(db, body.identifier)
    bad = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    now = utcnow()
    if not user:
        verify_password(body.password, "$2b$12$" + "x" * 53)  # equalise timing
        raise bad
    if user.locked_until and user.locked_until > now:
        raise HTTPException(status.HTTP_423_LOCKED, "Account temporarily locked after repeated failed logins")
    if not verify_password(body.password, user.password_hash):
        user.failed_logins += 1
        if user.failed_logins >= MAX_FAILED:
            user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
            user.failed_logins = 0
        log_activity(db, user, "auth.login_failed", "user", user.id, request=request)
        db.commit()
        raise bad
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is deactivated")
    user.failed_logins = 0
    user.locked_until = None
    user.last_login_at = now
    out = _issue(db, user, body.device, request.client.host if request.client else None)
    log_activity(db, user, "auth.login", "user", user.id, {"device": body.device}, request)
    db.commit()
    return out


@router.post("/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, db: DB, request: Request):
    """Rotates the refresh token: the old one stops working immediately."""
    sess = db.execute(select(UserSession).where(UserSession.refresh_token_hash == hash_token(body.refresh_token))
                      ).scalar_one_or_none()
    now = utcnow()
    if not sess or sess.revoked_at or sess.expires_at < now:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please log in again")
    user = db.get(User, sess.user_id)
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please log in again")
    sess.revoked_at = now
    out = _issue(db, user, sess.device_info, request.client.host if request.client else None)
    db.commit()
    return out


@router.post("/logout", status_code=204)
def logout(body: RefreshIn, db: DB, user: CurrentUser):
    sess = db.execute(select(UserSession).where(UserSession.refresh_token_hash == hash_token(body.refresh_token),
                                                UserSession.user_id == user.id)).scalar_one_or_none()
    if sess and not sess.revoked_at:
        sess.revoked_at = utcnow()
    log_activity(db, user, "auth.logout", "user", user.id)
    db.commit()


@router.post("/logout-all", status_code=204)
def logout_all(db: DB, user: CurrentUser):
    user.token_version += 1
    db.query(UserSession).filter(UserSession.user_id == user.id, UserSession.revoked_at.is_(None)).update(
        {UserSession.revoked_at: utcnow()})
    db.commit()


@router.post("/forgot-password")
def forgot_password(body: ForgotIn, db: DB, request: Request):
    """Always answers the same way so it cannot be used to discover accounts.
    Delivery of the token (email/SMS) plugs in here; in development the token is returned."""
    user = _find_user(db, body.identifier)
    resp = {"message": "If the account exists, password reset instructions have been sent."}
    if user and user.is_active:
        token = new_opaque_token()
        db.add(PasswordResetToken(user_id=user.id, token_hash=hash_token(token),
                                  expires_at=utcnow() + timedelta(minutes=get_settings().RESET_TOKEN_MINUTES)))
        log_activity(db, user, "auth.reset_requested", "user", user.id, request=request)
        db.commit()
        if get_settings().is_dev:
            resp["dev_reset_token"] = token
    return resp


@router.post("/reset-password")
def reset_password(body: ResetIn, db: DB):
    row = db.execute(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(body.token))
                     ).scalar_one_or_none()
    if not row or row.used_at or row.expires_at < utcnow():
        raise HTTPException(400, "Reset link is invalid or has expired")
    try:
        validate_password_strength(body.new_password)
    except ValueError as e:
        raise HTTPException(422, str(e))
    user = db.get(User, row.user_id)
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # log out everywhere
    row.used_at = utcnow()
    log_activity(db, user, "auth.password_reset", "user", user.id)
    db.commit()
    return {"message": "Password updated. Please log in."}


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser):
    return me_out(user)


@router.patch("/me", response_model=MeOut)
def update_me(body: UserUpdate, db: DB, user: CurrentUser):
    """Users may change their own name, phone and profile only."""
    if body.full_name:
        user.full_name = body.full_name
    if body.phone is not None:
        user.phone = body.phone
    if body.profile is not None:
        user.profile = {**(user.profile or {}), **body.profile}
    db.commit()
    return me_out(user)


@router.post("/change-password", status_code=204)
def change_password(body: ChangePasswordIn, db: DB, user: CurrentUser):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    try:
        validate_password_strength(body.new_password)
    except ValueError as e:
        raise HTTPException(422, str(e))
    user.password_hash = hash_password(body.new_password)
    log_activity(db, user, "auth.password_changed", "user", user.id)
    db.commit()
