"""Users, roles, regions, clients, brands and locations."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import DB, CurrentUser, require
from app.api.v1.serializers import user_out
from app.core.permissions import PERMISSIONS
from app.core.security import hash_password, validate_password_strength
from app.models import Audit, AuditAuditor, AuditScore, Brand, Client, Location, Permission, Region, Role, User
from app.schemas.common import (BrandIn, BrandOut, ClientIn, ClientOut, LocationIn, LocationOut, Page, RegionIn,
                                RegionOut, RoleIn, RoleOut, UserCreate, UserOut, UserUpdate)
from app.services.common import log_activity, next_user_code

router = APIRouter(tags=["administration"])


def _commit(db, what="record"):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"A {what} with the same unique value (code, email or phone) already exists")


# ---------------- roles & permissions ----------------
def _role_out(r: Role) -> RoleOut:
    return RoleOut(id=r.id, code=r.code, name=r.name, is_system=r.is_system, permissions=sorted(r.permission_codes))


@router.get("/permissions")
def list_permissions(_=Depends(require("roles.manage", "users.view", any_of=True))):
    return [{"code": k, "description": v} for k, v in PERMISSIONS.items()]


@router.get("/roles", response_model=list[RoleOut])
def list_roles(db: DB, _=Depends(require("users.view"))):
    return [_role_out(r) for r in db.scalars(select(Role).order_by(Role.name))]


@router.post("/roles", response_model=RoleOut, status_code=201)
def create_role(body: RoleIn, db: DB, user=Depends(require("roles.manage"))):
    perms = db.scalars(select(Permission).where(Permission.code.in_(body.permissions))).all()
    role = Role(code=body.code, name=body.name, is_system=False, permissions=list(perms))
    db.add(role)
    log_activity(db, user, "role.create", "role", body.code, {"permissions": body.permissions})
    _commit(db, "role")
    return _role_out(role)


@router.put("/roles/{role_id}", response_model=RoleOut)
def update_role(role_id: uuid.UUID, body: RoleIn, db: DB, user=Depends(require("roles.manage"))):
    role = db.get(Role, role_id) or _404("Role")
    if role.code == "super_admin" and not set(PERMISSIONS) <= set(body.permissions):
        raise HTTPException(400, "Super Admin must keep every permission")
    role.name = body.name
    role.permissions = list(db.scalars(select(Permission).where(Permission.code.in_(body.permissions))))
    log_activity(db, user, "role.update", "role", role.code, {"permissions": body.permissions})
    db.commit()
    return _role_out(role)


def _404(what):
    raise HTTPException(404, f"{what} not found")


# ---------------- regions ----------------
@router.get("/regions", response_model=list[RegionOut])
def list_regions(db: DB, _: CurrentUser):
    return db.scalars(select(Region).order_by(Region.name)).all()


@router.post("/regions", response_model=RegionOut, status_code=201)
def create_region(body: RegionIn, db: DB, _=Depends(require("regions.manage"))):
    r = Region(**body.model_dump())
    db.add(r)
    _commit(db, "region")
    return r


# ---------------- users ----------------
@router.get("/users", response_model=Page)
def list_users(db: DB, _=Depends(require("users.view")), q: str | None = None, role: str | None = None,
               region_id: uuid.UUID | None = None, active: bool | None = None,
               page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200)):
    stmt = select(User).join(Role)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(User.full_name).like(like), func.lower(User.email).like(like),
                              User.phone.like(like), func.lower(User.user_code).like(like)))
    if role:
        stmt = stmt.where(Role.code == role)
    if region_id:
        stmt = stmt.where(User.region_id == region_id)
    if active is not None:
        stmt = stmt.where(User.is_active == active)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(User.full_name).offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=[user_out(u) for u in rows], total=total, page=page, page_size=page_size)


def _role_by_code(db, code) -> Role:
    role = db.scalar(select(Role).where(Role.code == code))
    if not role:
        raise HTTPException(422, f"Unknown role '{code}'")
    return role


def _guard_role_assignment(actor: User, role: Role):
    if role.code == "super_admin" and actor.role.code != "super_admin":
        raise HTTPException(403, "Only a Super Admin can grant the Super Admin role")


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, db: DB, request: Request, actor=Depends(require("users.manage"))):
    role = _role_by_code(db, body.role_code)
    _guard_role_assignment(actor, role)
    try:
        validate_password_strength(body.password)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if role.code == "client_admin" and not body.client_id:
        raise HTTPException(422, "Client admins must be linked to a client")
    prefix = {"auditor": "AUD"}.get(role.code, "TSG")
    if db.scalar(select(User.id).where(or_(User.email == body.email.lower(),
                                           User.phone == body.phone if body.phone else False))):
        raise HTTPException(409, "A user with this email or mobile number already exists")
    u = User(user_code=body.user_code or next_user_code(db, prefix), full_name=body.full_name, email=body.email.lower(),
             phone=body.phone, password_hash=hash_password(body.password), role=role, region_id=body.region_id,
             client_id=body.client_id, profile=body.profile)
    db.add(u)
    _commit(db, "user")
    log_activity(db, actor, "user.create", "user", u.id, {"role": role.code}, request)
    db.commit()
    db.refresh(u)
    return user_out(u)


@router.get("/users/{user_id}", response_model=UserOut)
def get_user(user_id: uuid.UUID, db: DB, _=Depends(require("users.view"))):
    return user_out(db.get(User, user_id) or _404("User"))


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: uuid.UUID, body: UserUpdate, db: DB, request: Request, actor=Depends(require("users.manage"))):
    u = db.get(User, user_id) or _404("User")
    if u.role.code == "super_admin" and actor.role.code != "super_admin":
        raise HTTPException(403, "Only a Super Admin can edit a Super Admin")
    data = body.model_dump(exclude_unset=True)
    if "role_code" in data:
        role = _role_by_code(db, data.pop("role_code"))
        _guard_role_assignment(actor, role)
        u.role = role
    if "password" in data:
        pw = data.pop("password")
        if pw:
            try:
                validate_password_strength(pw)
            except ValueError as e:
                raise HTTPException(422, str(e))
            u.password_hash = hash_password(pw)
            u.token_version += 1
    if data.get("is_active") is False:
        if u.id == actor.id:
            raise HTTPException(400, "You cannot deactivate your own account")
        u.token_version += 1  # kill sessions immediately
    if "email" in data and data["email"]:
        data["email"] = data["email"].lower()
    for k, v in data.items():
        setattr(u, k, v)
    log_activity(db, actor, "user.update", "user", u.id, {"fields": sorted(body.model_dump(exclude_unset=True).keys() - {"password"})}, request)
    _commit(db, "user")
    db.refresh(u)
    return user_out(u)


@router.get("/users/{user_id}/performance")
def user_performance(user_id: uuid.UUID, db: DB, _=Depends(require("users.view"))):
    u = db.get(User, user_id) or _404("User")
    by_status = dict(db.execute(
        select(Audit.status, func.count()).join(AuditAuditor, AuditAuditor.audit_id == Audit.id)
        .where(AuditAuditor.user_id == u.id).group_by(Audit.status)).all())
    avg = db.scalar(select(func.avg(AuditScore.percentage)).join(Audit, Audit.id == AuditScore.audit_id)
                    .join(AuditAuditor, AuditAuditor.audit_id == Audit.id).where(AuditAuditor.user_id == u.id))
    on_time = db.scalar(select(func.count()).select_from(Audit).join(AuditAuditor, AuditAuditor.audit_id == Audit.id)
                        .where(AuditAuditor.user_id == u.id, Audit.submitted_at.is_not(None),
                               Audit.submitted_at <= Audit.due_at))
    submitted = db.scalar(select(func.count()).select_from(Audit).join(AuditAuditor, AuditAuditor.audit_id == Audit.id)
                          .where(AuditAuditor.user_id == u.id, Audit.submitted_at.is_not(None)))
    exceptions = db.scalar(select(func.count()).select_from(Audit).join(AuditAuditor, AuditAuditor.audit_id == Audit.id)
                           .where(AuditAuditor.user_id == u.id, Audit.has_location_exception.is_(True)))
    returned = db.scalar(select(func.count()).select_from(Audit).join(AuditAuditor, AuditAuditor.audit_id == Audit.id)
                         .where(AuditAuditor.user_id == u.id, Audit.status.in_(["returned", "rejected"])))
    return {"user": user_out(u), "by_status": by_status, "total": sum(by_status.values()),
            "average_score_pct": round(avg, 2) if avg is not None else None,
            "on_time_pct": round(on_time / submitted * 100, 1) if submitted else None,
            "location_exceptions": exceptions, "returned_or_rejected": returned}


# ---------------- clients & brands ----------------
@router.get("/clients", response_model=list[ClientOut])
def list_clients(db: DB, user=Depends(require("clients.view")), active: bool | None = None):
    stmt = select(Client).order_by(Client.name)
    if user.client_id:  # client admins only see their own client
        stmt = stmt.where(Client.id == user.client_id)
    if active is not None:
        stmt = stmt.where(Client.is_active == active)
    return db.scalars(stmt).all()


@router.post("/clients", response_model=ClientOut, status_code=201)
def create_client(body: ClientIn, db: DB, actor=Depends(require("clients.manage"))):
    c = Client(**body.model_dump())
    db.add(c)
    db.flush()
    log_activity(db, actor, "client.create", "client", c.id)
    _commit(db, "client")
    return c


@router.get("/clients/{client_id}", response_model=ClientOut)
def get_client(client_id: uuid.UUID, db: DB, user=Depends(require("clients.view"))):
    if user.client_id and user.client_id != client_id:
        _404("Client")
    return db.get(Client, client_id) or _404("Client")


@router.put("/clients/{client_id}", response_model=ClientOut)
def update_client(client_id: uuid.UUID, body: ClientIn, db: DB, actor=Depends(require("clients.manage"))):
    c = db.get(Client, client_id) or _404("Client")
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    log_activity(db, actor, "client.update", "client", c.id)
    _commit(db, "client")
    return c


@router.post("/clients/{client_id}/brands", response_model=BrandOut, status_code=201)
def create_brand(client_id: uuid.UUID, body: BrandIn, db: DB, _=Depends(require("clients.manage"))):
    db.get(Client, client_id) or _404("Client")
    b = Brand(client_id=client_id, **body.model_dump())
    db.add(b)
    _commit(db, "brand")
    return b


@router.put("/brands/{brand_id}", response_model=BrandOut)
def update_brand(brand_id: uuid.UUID, body: BrandIn, db: DB, _=Depends(require("clients.manage"))):
    b = db.get(Brand, brand_id) or _404("Brand")
    b.name, b.is_active = body.name, body.is_active
    _commit(db, "brand")
    return b


# ---------------- locations ----------------
def _loc_out(l: Location) -> LocationOut:
    return LocationOut.model_validate(l).model_copy(update={
        "client_name": l.client.name, "brand_name": l.brand.name if l.brand else None,
        "region_name": l.region.name if l.region else None})


@router.get("/locations", response_model=Page)
def list_locations(db: DB, user=Depends(require("clients.view")), client_id: uuid.UUID | None = None,
                   brand_id: uuid.UUID | None = None, region_id: uuid.UUID | None = None, q: str | None = None,
                   page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=500)):
    stmt = select(Location)
    if user.client_id:
        client_id = user.client_id
    if client_id:
        stmt = stmt.where(Location.client_id == client_id)
    if brand_id:
        stmt = stmt.where(Location.brand_id == brand_id)
    if region_id:
        stmt = stmt.where(Location.region_id == region_id)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Location.name).like(like), func.lower(Location.code).like(like),
                              func.lower(Location.city).like(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Location.name).offset((page - 1) * page_size).limit(page_size)).unique().all()
    return Page(items=[_loc_out(l) for l in rows], total=total, page=page, page_size=page_size)


def _check_location_refs(db, body: LocationIn):
    if body.brand_id:
        b = db.get(Brand, body.brand_id)
        if not b or b.client_id != body.client_id:
            raise HTTPException(422, "Brand does not belong to this client")


@router.post("/locations", response_model=LocationOut, status_code=201)
def create_location(body: LocationIn, db: DB, _=Depends(require("clients.manage"))):
    db.get(Client, body.client_id) or _404("Client")
    _check_location_refs(db, body)
    l = Location(**body.model_dump())
    db.add(l)
    _commit(db, "location")
    db.refresh(l)
    return _loc_out(l)


@router.put("/locations/{location_id}", response_model=LocationOut)
def update_location(location_id: uuid.UUID, body: LocationIn, db: DB, _=Depends(require("clients.manage"))):
    l = db.get(Location, location_id) or _404("Location")
    _check_location_refs(db, body)
    for k, v in body.model_dump().items():
        setattr(l, k, v)
    _commit(db, "location")
    db.refresh(l)
    return _loc_out(l)
