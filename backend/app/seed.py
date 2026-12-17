"""Seed roles/permissions (always) and demo data (development only).

    python -m app.seed              # roles + permissions only (safe in production)
    python -m app.seed --demo       # + demo clients, locations, templates, users, audits

Demo account passwords come from DEMO_PASSWORD (default Demo@1234) and must never be used in production.
"""
import os
import sys
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select

from app.core.config import get_settings
from app.core.permissions import DEFAULT_ROLES, PERMISSIONS
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import (Audit, AuditAuditor, AuditTemplate, Brand, Client, Location, Permission, Region, Role,
                        TemplateQuestion, TemplateSection, User)
from app.services.common import audit_event, next_code

IST = timezone(timedelta(hours=5, minutes=30))


def seed_roles(db):
    for code, desc in PERMISSIONS.items():
        if not db.get(Permission, code):
            db.add(Permission(code=code, description=desc))
    db.flush()
    for code, spec in DEFAULT_ROLES.items():
        role = db.scalar(select(Role).where(Role.code == code))
        if not role:
            role = Role(code=code, name=spec["name"], is_system=True)
            role.permissions = list(db.scalars(select(Permission).where(Permission.code.in_(spec["permissions"]))))
            db.add(role)
        elif code == "super_admin":  # super admin always gets newly added permissions
            role.permissions = list(db.scalars(select(Permission)))
    db.flush()


def yn(code, text, max_score=10, critical=False, photo=False, photo_on_fail=False, neg=0, guidance=None, mandatory=True):
    return dict(code=code, text=text, type="yes_no", max_score=max_score, is_critical=critical, negative_marks=neg,
                is_mandatory=mandatory, evidence={"photo_required": photo, "photo_on_fail": photo_on_fail},
                ai_guidance=guidance)


RETAIL_TEMPLATE = {
    "code": "RETAIL-STD", "name": "Retail Store Standards Audit", "audit_type": "Retail Store Audit",
    "description": "Standard operating, merchandising and customer-experience audit for retail outlets.",
    "instructions": "Arrive during business hours. Introduce yourself to the store manager with your TSG ID. "
                    "Photograph the store front first. Do not photograph customers' faces.",
    "settings": {"geofence_enabled": True, "geofence_radius_m": 200, "camera_only": True, "allow_gallery": False,
                 "expected_duration_min": 60, "pass_threshold_pct": 75, "critical_failure_fails_audit": True,
                 "languages": ["en", "hi"]},
    "sections": [
        {"title": "Store Exterior", "weight": 1.0, "questions": [
            dict(code="EXT-01", text="Photograph the store front including the signage", type="photo", max_score=0,
                 evidence={"photo_required": True, "min_photos": 1, "camera_only": True},
                 ai_guidance="Check signage is lit, undamaged and shows the current brand logo; entrance clear."),
            yn("EXT-02", "Is the signage clean, undamaged and illuminated?", photo_on_fail=True),
            yn("EXT-03", "Is the entrance free of obstruction and litter?", photo_on_fail=True),
        ]},
        {"title": "Cleanliness & Hygiene", "weight": 1.5, "questions": [
            dict(code="CLN-01", text="Rate the overall cleanliness of the sales floor", type="rating",
                 config={"min": 1, "max": 5}, max_score=10, pass_condition={"min": 3},
                 evidence={"photo_required": True, "min_photos": 2},
                 ai_guidance="Look for dust, litter, stains, spills, overflowing bins and clutter."),
            yn("CLN-02", "Are washrooms (if any) clean and stocked?", mandatory=False),
            yn("CLN-03", "Are fire exits clear and fire extinguishers within expiry?", critical=True, photo=True,
               neg=5, guidance="Verify exit route is unobstructed and extinguisher tag is visible."),
        ]},
        {"title": "Merchandising & Display", "weight": 1.5, "questions": [
            dict(code="MER-01", text="Planogram compliance of the main display", type="multiple_choice",
                 config={"options": [{"value": "full", "label": "Fully compliant", "score": 10},
                                     {"value": "partial", "label": "Partially compliant", "score": 5},
                                     {"value": "none", "label": "Not compliant", "score": 0}]},
                 max_score=10, pass_condition={"in": ["full", "partial"]},
                 evidence={"photo_required": True, "min_photos": 1},
                 ai_guidance="Check shelves are fully stocked, facings aligned, no gaps or wrong products."),
            yn("MER-02", "Is current promotional material displayed as briefed?", photo=True),
            dict(code="MER-03", text="Number of out-of-stock SKUs on the focus shelf", type="numeric",
                 config={"min": 0, "unit": "SKUs"}, max_score=10,
                 scoring={"ranges": [{"max": 0, "score": 10}, {"min": 1, "max": 2, "score": 6},
                                     {"min": 3, "max": 5, "score": 2}, {"min": 6, "score": 0}]},
                 pass_condition={"max": 2}),
            yn("MER-04", "Are price tags present and correct on all displayed items?", photo_on_fail=True),
        ]},
        {"title": "Customer Service", "weight": 2.0, "questions": [
            yn("SRV-01", "Was the customer greeted within 30 seconds of entry?"),
            dict(code="SRV-02", text="Staff product knowledge", type="rating", config={"min": 1, "max": 5},
                 max_score=10, pass_condition={"min": 3}),
            dict(code="SRV-03", text="Staff uniform standard", type="dropdown",
                 config={"options": [{"value": "full", "label": "Full uniform with name badge", "score": 10},
                                     {"value": "no_badge", "label": "Uniform, no name badge", "score": 6},
                                     {"value": "none", "label": "No uniform", "score": 0}]},
                 max_score=10, pass_condition={"not_in": ["none"]}),
            dict(code="SRV-04", text="Record your voice observations on the customer experience", type="voice",
                 max_score=0, evidence={"voice_required": True}),
        ]},
        {"title": "Documentation & Closing", "weight": 1.0, "questions": [
            dict(code="DOC-01", text="Store manager name", type="text", max_score=0),
            dict(code="DOC-02", text="Time the store manager was briefed", type="datetime", max_score=0,
                 is_mandatory=False),
            dict(code="DOC-03", text="General observations", type="observation", max_score=0, is_mandatory=False),
        ]},
    ],
}

DEALER_TEMPLATE = {
    "code": "AUTO-DEALER", "name": "Automobile Dealership Audit", "audit_type": "Dealer Audit",
    "description": "Showroom and service-workshop audit for two-wheeler and car dealers.",
    "instructions": "Cover the showroom first, then the workshop. Record a voice note for each area.",
    "settings": {"geofence_enabled": True, "geofence_radius_m": 300, "camera_only": False, "allow_gallery": True,
                 "expected_duration_min": 90, "pass_threshold_pct": 70, "critical_failure_fails_audit": True},
    "sections": [
        {"title": "Showroom", "weight": 1.0, "questions": [
            dict(code="SHW-01", text="Showroom photographs (display vehicles and branding)", type="multi_photo",
                 max_score=0, evidence={"photo_required": True, "min_photos": 3, "max_photos": 10}),
            yn("SHW-02", "Are all display vehicles clean and with price boards?", photo_on_fail=True),
            dict(code="SHW-03", text="Test drive vehicle availability", type="yes_no", max_score=10,
                 config={}, scoring={"yes_score": 10, "no_score": 0}),
        ]},
        {"title": "Service Workshop", "weight": 1.5, "questions": [
            yn("WRK-01", "Are safety signages and PPE in use in the workshop?", critical=True, photo=True),
            dict(code="WRK-02", text="Average job-card turnaround (hours)", type="numeric", max_score=10,
                 scoring={"ranges": [{"max": 4, "score": 10}, {"min": 4, "max": 8, "score": 6}, {"min": 8, "score": 2}]}),
            dict(code="WRK-03", text="Voice observations on the workshop", type="voice", max_score=0,
                 evidence={"voice_required": True}),
        ]},
    ],
}


def build_template(db, spec, client_id=None, creator=None):
    t = db.scalar(select(AuditTemplate).where(AuditTemplate.code == spec["code"]))
    if t:
        return t
    t = AuditTemplate(code=spec["code"], version=1, name=spec["name"], description=spec.get("description"),
                      audit_type=spec["audit_type"], client_id=client_id, status="published",
                      instructions=spec.get("instructions"), settings=spec["settings"],
                      created_by_id=creator.id if creator else None, published_at=datetime.now(timezone.utc))
    for si, s in enumerate(spec["sections"]):
        sec = TemplateSection(title=s["title"], weight=s.get("weight", 1.0), order=si)
        for qi, q in enumerate(s["questions"]):
            sec.questions.append(TemplateQuestion(order=qi, **q))
        t.sections.append(sec)
    db.add(t)
    db.flush()
    return t


def seed_demo(db):
    pw = hash_password(os.environ.get("DEMO_PASSWORD", "Demo@1234"))
    roles = {r.code: r for r in db.scalars(select(Role))}
    regions = {}
    for code, name in [("NORTH", "North"), ("WEST", "West"), ("SOUTH", "South"), ("EAST", "East")]:
        regions[code] = db.scalar(select(Region).where(Region.code == code)) or Region(code=code, name=name)
        db.add(regions[code])
    db.flush()

    def user(code, name, email, phone, role, region=None, client=None):
        u = db.scalar(select(User).where(User.email == email))
        if not u:
            u = User(user_code=code, full_name=name, email=email, phone=phone, password_hash=pw, role=roles[role],
                     region_id=regions[region].id if region else None, client_id=client.id if client else None)
            db.add(u)
            db.flush()
        return u

    sa = user("TSG-0001", "Super Admin", "superadmin@tsg.demo", "9000000001", "super_admin")
    user("TSG-0002", "Priya Sharma", "admin@tsg.demo", "9000000002", "admin")
    mgr = user("TSG-0003", "Rahul Mehta", "manager@tsg.demo", "9000000003", "audit_manager", "WEST")
    user("TSG-0004", "Anjali Verma", "reviewer@tsg.demo", "9000000004", "reviewer")
    a1 = user("AUD-0001", "Vikram Singh", "auditor1@tsg.demo", "9000000011", "auditor", "WEST")
    a2 = user("AUD-0002", "Neha Patil", "auditor2@tsg.demo", "9000000012", "auditor", "WEST")
    a3 = user("AUD-0003", "Arjun Reddy", "auditor3@tsg.demo", "9000000013", "auditor", "SOUTH")

    def client(code, name, industry, brands, branding):
        c = db.scalar(select(Client).where(Client.code == code))
        if not c:
            c = Client(code=code, name=name, industry=industry, contact_name="Client SPOC",
                       contact_email=f"spoc@{code.lower()}.demo", branding=branding)
            db.add(c)
            db.flush()
            for b in brands:
                db.add(Brand(client_id=c.id, name=b))
            db.flush()
            db.refresh(c)
        return c

    fresh = client("FRESHMART", "FreshMart Retail Pvt Ltd", "Retail", ["FreshMart", "FreshMart Express"],
                   {"primary_color": "#1B7F3B", "show_tsg_branding": True})
    zoom = client("ZOOMAUTO", "Zoom Motors Ltd", "Automobile", ["Zoom Bikes", "Zoom Cars"],
                  {"primary_color": "#C62828", "show_tsg_branding": True})
    user("CLI-0001", "FreshMart Client Admin", "client@freshmart.demo", "9000000021", "client_admin", client=fresh)

    def loc(c, brand_name, code, name, city, state, region, lat, lng, ltype="store"):
        l = db.scalar(select(Location).where(Location.client_id == c.id, Location.code == code))
        if not l:
            brand = next(b for b in c.brands if b.name == brand_name)
            l = Location(client_id=c.id, brand_id=brand.id, region_id=regions[region].id, code=code, name=name,
                         location_type=ltype, address=f"{name}, {city}", city=city, state=state, latitude=lat,
                         longitude=lng, contact_name="Store Manager", contact_phone="9800000000")
            db.add(l)
            db.flush()
        return l

    locs = [
        loc(fresh, "FreshMart", "FM-MUM-001", "FreshMart Andheri West", "Mumbai", "Maharashtra", "WEST", 19.1364, 72.8296),
        loc(fresh, "FreshMart", "FM-MUM-002", "FreshMart Bandra", "Mumbai", "Maharashtra", "WEST", 19.0596, 72.8295),
        loc(fresh, "FreshMart Express", "FMX-PUN-001", "FreshMart Express Koregaon Park", "Pune", "Maharashtra", "WEST", 18.5362, 73.8940),
        loc(fresh, "FreshMart", "FM-BLR-001", "FreshMart Indiranagar", "Bengaluru", "Karnataka", "SOUTH", 12.9784, 77.6408),
        loc(fresh, "FreshMart", "FM-DEL-001", "FreshMart Connaught Place", "New Delhi", "Delhi", "NORTH", 28.6315, 77.2167),
    ]
    dealers = [
        loc(zoom, "Zoom Bikes", "ZB-MUM-001", "Zoom Bikes Powai Dealer", "Mumbai", "Maharashtra", "WEST", 19.1176, 72.9060, "dealer"),
        loc(zoom, "Zoom Cars", "ZC-HYD-001", "Zoom Cars Hitech City Dealer", "Hyderabad", "Telangana", "SOUTH", 17.4435, 78.3772, "dealer"),
    ]
    retail = build_template(db, RETAIL_TEMPLATE, creator=sa)
    dealer = build_template(db, DEALER_TEMPLATE, client_id=zoom.id, creator=sa)

    if not db.scalar(select(Audit).limit(1)):
        today = date.today()

        def assign(l, t, auditors, days, due_days, prio="normal"):
            a = Audit(audit_code=next_code(db, "TSG-A"), client_id=l.client_id, brand_id=l.brand_id, location_id=l.id,
                      template_id=t.id, scheduled_date=today + timedelta(days=days),
                      due_at=datetime.combine(today + timedelta(days=due_days), time(18, 0), IST),
                      instructions="Focus on the new festive promotion display.", priority=prio,
                      created_by_id=mgr.id, status="assigned")
            db.add(a)
            db.flush()
            a.auditors = [AuditAuditor(user_id=u.id, is_lead=i == 0) for i, u in enumerate(auditors)]
            audit_event(db, a, mgr, "created")

        assign(locs[0], retail, [a1], 0, 1, "high")
        assign(locs[1], retail, [a1], 1, 3)
        assign(locs[2], retail, [a2], 2, 4)
        assign(locs[3], retail, [a3], 0, 2)
        assign(locs[4], retail, [a1, a2], 3, 6)
        assign(dealers[0], dealer, [a2], 1, 3)
        assign(dealers[1], dealer, [a3], -3, -1, "urgent")  # overdue example


def main():
    demo = "--demo" in sys.argv
    if demo and not get_settings().is_dev and "--force" not in sys.argv:
        sys.exit("Refusing to load demo data outside development (pass --force to override).")
    with SessionLocal() as db:
        seed_roles(db)
        if demo and "--if-empty" in sys.argv and db.scalar(select(Client.id).limit(1)):
            print("Demo data already present, skipping")
            demo = False
        if demo:
            seed_demo(db)
        db.commit()
    print("Seed complete" + (" (with demo data)" if demo else ""))


if __name__ == "__main__":
    main()
