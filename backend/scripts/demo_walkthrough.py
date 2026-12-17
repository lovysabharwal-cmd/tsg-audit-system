"""Drives a complete field audit through the live API, the way the Android app does.

    python scripts/demo_walkthrough.py [--api http://localhost:8000]

Leaves one audit submitted (ready for review in the portal) and one in progress.
"""
import argparse
import io
import uuid
from datetime import datetime, timezone

import httpx
from PIL import Image, ImageDraw

p = argparse.ArgumentParser()
p.add_argument("--api", default="http://localhost:8000")
p.add_argument("--password", default="Demo@1234")
args = p.parse_args()
API = args.api + "/api/v1"
now = lambda: datetime.now(timezone.utc).isoformat()


def login(ident):
    r = httpx.post(f"{API}/auth/login", json={"identifier": ident, "password": args.password})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def photo(label, color):
    im = Image.new("RGB", (800, 600), color)
    d = ImageDraw.Draw(im)
    d.rectangle([40, 40, 760, 560], outline="white", width=6)
    d.text((70, 70), f"DEMO EVIDENCE: {label}", fill="white")
    b = io.BytesIO()
    im.save(b, "JPEG", quality=80)
    return b.getvalue()


def run(ident, location_code, submit, lat, lng):
    h = login(ident)
    card = next(a for a in httpx.get(f"{API}/field/audits", headers=h).json() if a["location_code"] == location_code)
    aid = card["id"]
    if card["status"] not in ("assigned", "in_progress"):
        print(f"{card['audit_code']} is already {card['status']}; skipping")
        return
    pkg = httpx.get(f"{API}/field/audits/{aid}/package", headers=h).json()
    qs = {q["code"]: q for s in pkg["template"]["sections"] for q in s["questions"]}
    st = httpx.post(f"{API}/field/audits/{aid}/start", headers=h, json={
        "gps": {"latitude": lat, "longitude": lng, "accuracy_m": 12}, "device": {"model": "Samsung Galaxy M34", "os": "Android 14", "app_version": "1.0.0"}}).json()
    print(card["audit_code"], "started", st)
    ans = {"EXT-02": "yes", "EXT-03": "yes", "CLN-01": 4, "CLN-02": "yes", "CLN-03": "yes", "MER-01": "partial",
           "MER-02": "yes", "MER-03": 2, "MER-04": "no", "SRV-01": "yes", "SRV-02": 3, "SRV-03": "no_badge",
           "DOC-01": "Mr. Suresh Kulkarni", "DOC-03": "Store busy at time of visit; staff cooperative."}
    httpx.put(f"{API}/field/audits/{aid}/responses", headers=h, json={"responses": [
        {"question_id": qs[c]["id"], "value": {"v": v}, "answered_at": now(),
         "remarks": "Two SKUs had old price labels" if c == "MER-04" else None} for c, v in ans.items() if c in qs]}).raise_for_status()
    for code, label, color in [("EXT-01", "Store front", (30, 80, 160)), ("CLN-01", "Sales floor aisle 1", (40, 120, 80)),
                               ("CLN-01", "Sales floor aisle 2", (60, 110, 90)), ("CLN-03", "Fire exit", (160, 40, 40)),
                               ("MER-01", "Main display", (140, 90, 20)), ("MER-02", "Promo standee", (120, 40, 140)),
                               ("MER-04", "Price tags", (90, 90, 90))]:
        httpx.post(f"{API}/field/audits/{aid}/media", headers=h, files={"file": (f"{label}.jpg", photo(label, color), "image/jpeg")},
                   data={"client_uuid": str(uuid.uuid4()), "kind": "photo", "question_id": qs[code]["id"], "captured_at": now(),
                         "latitude": str(lat), "longitude": str(lng), "gps_accuracy_m": "9", "source": "camera",
                         "remarks": label}).raise_for_status()
    if not submit:
        return
    httpx.post(f"{API}/field/audits/{aid}/media", headers=h, files={"file": ("obs.m4a", b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 2000, "audio/mp4")},
               data={"client_uuid": str(uuid.uuid4()), "kind": "audio", "question_id": qs["SRV-04"]["id"], "captured_at": now(),
                     "source": "recorder", "duration_sec": "42", "language": "hi"}).raise_for_status()
    r = httpx.post(f"{API}/field/audits/{aid}/submit", headers=h, json={"client_uuid": str(uuid.uuid4()),
                   "gps": {"latitude": lat, "longitude": lng, "accuracy_m": 10}})
    print(card["audit_code"], "submit", r.status_code, r.json())


run("auditor1@tsg.demo", "FM-MUM-001", True, 19.1366, 72.8299)
run("auditor3@tsg.demo", "FM-BLR-001", False, 12.9850, 77.6408)  # ~730 m away: location exception
