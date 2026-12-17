"""End-to-end: assignment -> field execution (offline-style retries) -> submission -> review -> approval."""
import io
import uuid
from datetime import date, datetime, timedelta, timezone

from PIL import Image

from tests.conftest import login

API = "/api/v1"


def jpeg():
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (200, 30, 30)).save(buf, "JPEG")
    return buf.getvalue()


def now():
    return datetime.now(timezone.utc).isoformat()


def test_auth_rules(client, tokens):
    assert client.post(f"{API}/auth/login", json={"identifier": "auditor1@tsg.demo", "password": "wrong"}).status_code == 401
    assert client.get(f"{API}/auth/me").status_code == 401
    me = client.get(f"{API}/auth/me", headers=tokens["a1"]).json()
    assert me["role_code"] == "auditor" and me["permissions"] == ["audits.execute"]
    # login by phone and by user code
    login(client, "9000000011")
    login(client, "aud-0001")
    # auditors cannot reach admin APIs
    assert client.get(f"{API}/users", headers=tokens["a1"]).status_code == 403
    assert client.get(f"{API}/dashboard/summary", headers=tokens["a1"]).status_code == 403
    # admin cannot grant super admin
    r = client.post(f"{API}/users", headers=tokens["admin"], json={
        "full_name": "Xavier", "email": "x@tsg.demo", "role_code": "super_admin", "password": "Abcdef12"})
    assert r.status_code == 403


def test_refresh_rotation_and_password_reset(client):
    r = client.post(f"{API}/auth/login", json={"identifier": "auditor3@tsg.demo", "password": "Demo@1234"}).json()
    r2 = client.post(f"{API}/auth/refresh", json={"refresh_token": r["refresh_token"]})
    assert r2.status_code == 200
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": r["refresh_token"]}).status_code == 401  # rotated
    fp = client.post(f"{API}/auth/forgot-password", json={"identifier": "auditor3@tsg.demo"}).json()
    assert client.post(f"{API}/auth/reset-password", json={"token": fp["dev_reset_token"], "new_password": "short"}).status_code == 422
    assert client.post(f"{API}/auth/reset-password", json={"token": fp["dev_reset_token"], "new_password": "Demo@1234"}).status_code == 200
    # old access token is revoked after a reset
    old = {"Authorization": f"Bearer {r2.json()['access_token']}"}
    assert client.get(f"{API}/auth/me", headers=old).status_code == 401
    # unknown accounts get the same answer
    assert "dev_reset_token" not in client.post(f"{API}/auth/forgot-password", json={"identifier": "nobody@x.com"}).json()


def test_admin_crud(client, tokens):
    h = tokens["admin"]
    c = client.post(f"{API}/clients", headers=h, json={"code": "TESTCO", "name": "Test Co"}).json()
    b = client.post(f"{API}/clients/{c['id']}/brands", headers=h, json={"name": "Test Brand"}).json()
    loc = client.post(f"{API}/locations", headers=h, json={
        "client_id": c["id"], "brand_id": b["id"], "code": "T-1", "name": "Test Store", "latitude": 19.0, "longitude": 72.8}).json()
    assert loc["brand_name"] == "Test Brand"
    u = client.post(f"{API}/users", headers=h, json={
        "full_name": "New Auditor", "email": "new.aud@tsg.demo", "phone": "9111111111", "role_code": "auditor",
        "password": "Field2026"}).json()
    assert u["user_code"].startswith("AUD-")
    assert client.post(f"{API}/users", headers=h, json={
        "full_name": "Dup", "email": "new.aud@tsg.demo", "role_code": "auditor", "password": "Field2026"}).status_code == 409
    # deactivate -> cannot log in
    client.patch(f"{API}/users/{u['id']}", headers=h, json={"is_active": False})
    assert client.post(f"{API}/auth/login", json={"identifier": "new.aud@tsg.demo", "password": "Field2026"}).status_code == 403


def test_template_builder_versioning(client, tokens):
    h = tokens["manager"]
    body = {"code": "MINI", "name": "Mini", "sections": [{"title": "S", "questions": [
        {"code": "Q1", "text": "Clean?", "type": "yes_no", "max_score": 10}]}]}
    t = client.post(f"{API}/templates", headers=h, json=body).json()
    assert t["status"] == "draft"
    bad = {**body, "sections": [{"title": "S", "questions": [{"code": "Q1", "text": "x", "type": "dropdown"}]}]}
    assert client.put(f"{API}/templates/{t['id']}", headers=h, json=bad).status_code == 422
    p = client.post(f"{API}/templates/{t['id']}/publish", headers=h).json()
    assert p["status"] == "published"
    assert client.put(f"{API}/templates/{t['id']}", headers=h, json=body).status_code == 409
    v2 = client.post(f"{API}/templates/{t['id']}/new-version", headers=h).json()
    assert v2["version"] == 2 and v2["status"] == "draft" and v2["question_count"] == 1


def _retail_audit_for(client, tokens, who="a1"):
    audits = client.get(f"{API}/field/audits", headers=tokens[who]).json()
    return next(a for a in audits if a["location_code"] == "FM-MUM-001")


def test_full_audit_lifecycle(client, tokens):
    h = tokens["a1"]
    dash = client.get(f"{API}/field/dashboard", headers=h).json()
    assert dash["counts"]["pending"] >= 1
    card = _retail_audit_for(client, tokens)
    aid = card["id"]
    # another auditor cannot see it
    assert client.get(f"{API}/field/audits/{aid}/package", headers=tokens["a2"]).status_code == 404
    pkg = client.get(f"{API}/field/audits/{aid}/package", headers=h).json()
    qs = {q["code"]: q for s in pkg["template"]["sections"] for q in s["questions"]}
    # cannot answer before starting
    assert client.put(f"{API}/field/audits/{aid}/responses", headers=h, json={"responses": []}).status_code == 409

    # start 2 km away -> allowed but flagged
    st = client.post(f"{API}/field/audits/{aid}/start", headers=h, json={
        "gps": {"latitude": 19.1544, "longitude": 72.8296, "accuracy_m": 15}, "started_at": now(),
        "device": {"model": "Pixel 7", "app_version": "1.0.0"}, "exception_reason": "Store relocated nearby"}).json()
    assert st["location_exception"] is True and st["distance_m"] > 1900
    # retrying start is harmless
    assert client.post(f"{API}/field/audits/{aid}/start", headers=h, json={"gps": {}}).json()["already_started"]

    yes = {"v": "yes"}
    answers = {"EXT-02": yes, "EXT-03": yes, "CLN-01": {"v": 4}, "CLN-02": yes, "CLN-03": yes,
               "MER-01": {"v": "full"}, "MER-02": yes, "MER-03": {"v": 1}, "MER-04": {"v": "no"},
               "SRV-01": yes, "SRV-02": {"v": 4}, "SRV-03": {"v": "full"}, "DOC-01": {"v": "Mr. Kulkarni"}}
    t1 = datetime.now(timezone.utc)
    r = client.put(f"{API}/field/audits/{aid}/responses", headers=h, json={"responses": [
        {"question_id": qs[c]["id"], "value": v, "answered_at": t1.isoformat()} for c, v in answers.items()],
        "section_notes": [{"section_id": pkg["template"]["sections"][0]["id"], "text": "Signage bulb flickering"}]}).json()
    assert r["saved"] == len(answers)
    # stale offline copy does not overwrite newer answer
    stale = (t1 - timedelta(minutes=5)).isoformat()
    r = client.put(f"{API}/field/audits/{aid}/responses", headers=h, json={"responses": [
        {"question_id": qs["SRV-01"]["id"], "value": {"v": "no"}, "answered_at": stale}]}).json()
    assert r["skipped_stale"] == 1

    v = client.get(f"{API}/field/audits/{aid}/validate", headers=h).json()
    assert not v["ok"]
    codes = {p["code"] for p in v["problems"]}
    assert {"EXT-01", "CLN-01", "SRV-04", "MER-04"} <= codes  # missing photos, voice, photo-on-fail

    def up(qcode, kind="photo", data=None, ctype="image/jpeg", source="camera", cu=None):
        return client.post(f"{API}/field/audits/{aid}/media", headers=h,
                           files={"file": ("e.jpg" if kind == "photo" else "v.m4a", data or jpeg(), ctype)},
                           data={"client_uuid": cu or str(uuid.uuid4()), "kind": kind, "question_id": qs[qcode]["id"],
                                 "captured_at": now(), "latitude": "19.1365", "longitude": "72.8297",
                                 "gps_accuracy_m": "8", "source": source, "remarks": "evidence"})

    # camera-only template rejects gallery photos; non-images rejected
    assert up("EXT-01", source="gallery").status_code == 422
    assert up("EXT-01", data=b"not an image").status_code == 422
    cu = str(uuid.uuid4())
    first = up("EXT-01", cu=cu)
    assert first.status_code == 201
    again = up("EXT-01", cu=cu)  # retry after flaky network
    assert again.json()["duplicate"] is True and again.json()["id"] == first.json()["id"]
    for code in ["CLN-01", "CLN-01", "CLN-03", "MER-01", "MER-02", "MER-04"]:
        assert up(code).status_code == 201
    bad_audio = up("SRV-04", kind="audio", data=b"\x00" * 100, ctype="text/plain")
    assert bad_audio.status_code == 415
    rec = up("SRV-04", kind="audio", data=b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 500, ctype="audio/mp4")
    assert rec.status_code == 201
    # delete & re-record
    assert client.delete(f"{API}/field/audits/{aid}/media/{rec.json()['id']}", headers=h).status_code == 204
    assert up("SRV-04", kind="audio", data=b"\x00\x00\x00\x18ftypM4A " + b"\x01" * 500, ctype="audio/mp4").status_code == 201

    v = client.get(f"{API}/field/audits/{aid}/validate", headers=h).json()
    assert v["ok"], v["problems"]
    sub_id = str(uuid.uuid4())
    s = client.post(f"{API}/field/audits/{aid}/submit", headers=h, json={
        "client_uuid": sub_id, "gps": {"latitude": 19.1365, "longitude": 72.8297, "accuracy_m": 10}}).json()
    assert s["status"] == "submitted" and s["submission_code"].startswith("TSG-S-")
    dup = client.post(f"{API}/field/audits/{aid}/submit", headers=h, json={"client_uuid": sub_id, "gps": {}}).json()
    assert dup["duplicate"] and dup["submission_code"] == s["submission_code"]
    # locked after submission
    assert client.put(f"{API}/field/audits/{aid}/responses", headers=h, json={"responses": []}).status_code == 409

    # reviewer side
    rh = tokens["reviewer"]
    notes = client.get(f"{API}/field/notifications", headers=rh).json()
    assert any(card["audit_code"] in n["title"] for n in notes)
    d = client.get(f"{API}/audits/{aid}/detail", headers=rh).json()
    assert d["score"]["result"] == "pass" and 75 <= d["score"]["percentage"] < 100
    assert d["audit"]["has_location_exception"] is True
    assert {e["event"] for e in d["location_events"]} == {"start", "evidence", "submit"}
    assert len(d["media"]) == 8  # discarded recording excluded
    photo_id = next(m["id"] for m in d["media"] if m["kind"] == "photo")
    f = client.get(f"{API}/media/{photo_id}/file", headers=rh)
    assert f.status_code == 200 and f.headers["content-type"] == "image/jpeg"
    assert client.get(f"{API}/media/{photo_id}/file", headers=tokens["a2"]).status_code == 404
    # client admin cannot see it before approval
    assert client.get(f"{API}/audits/{aid}/detail", headers=tokens["client"]).status_code == 404

    # return for correction -> auditor edits -> resubmit -> approve
    assert client.post(f"{API}/audits/{aid}/return", headers=rh, json={}).status_code == 422
    assert client.post(f"{API}/audits/{aid}/return", headers=rh, json={"comment": "Fix price tags answer"}).json()["status"] == "returned"
    pkg = client.get(f"{API}/field/audits/{aid}/package", headers=h).json()
    assert pkg["return_comment"] == "Fix price tags answer"
    client.put(f"{API}/field/audits/{aid}/responses", headers=h, json={"responses": [
        {"question_id": qs["MER-04"]["id"], "value": {"v": "yes"}, "answered_at": now()}]})
    s2 = client.post(f"{API}/field/audits/{aid}/submit", headers=h, json={"client_uuid": str(uuid.uuid4()), "gps": {}}).json()
    assert s2["submission_code"] != s["submission_code"]
    client.post(f"{API}/audits/{aid}/start-review", headers=rh)
    client.post(f"{API}/audits/{aid}/findings", headers=rh, json={
        "category": "merchandising", "severity": "low", "title": "Promo standee slightly faded",
        "description": "Replace standee before the weekend.", "question_id": qs["MER-02"]["id"]})
    ap = client.post(f"{API}/audits/{aid}/approve", headers=rh, json={"comment": "Good audit"}).json()
    assert ap["status"] == "approved"
    d = client.get(f"{API}/audits/{aid}/detail", headers=tokens["client"]).json()
    assert d["audit"]["status"] == "approved" and "location_events" not in d
    hist = [e["event"] for e in client.get(f"{API}/audits/{aid}/history", headers=tokens["manager"]).json()]
    assert hist == ["created", "started", "submitted", "returned", "submitted", "review_started", "approved"]


def test_assignment_and_dashboard(client, tokens):
    h = tokens["manager"]
    locs = client.get(f"{API}/locations", headers=h, params={"q": "Bandra"}).json()["items"]
    tpls = client.get(f"{API}/templates", headers=h, params={"status": "published"}).json()
    retail = next(t for t in tpls if t["code"] == "RETAIL-STD")
    auditors = client.get(f"{API}/users", headers=h, params={"role": "auditor"}).json()["items"]
    a2 = next(u for u in auditors if u["user_code"] == "AUD-0002")
    body = {"location_id": locs[0]["id"], "template_id": retail["id"], "auditor_ids": [a2["id"]],
            "scheduled_date": str(date.today()), "due_at": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()}
    r = client.post(f"{API}/audits", headers=h, json=body)
    assert r.status_code == 201 and r.json()["auditors"][0]["is_lead"]
    # reviewer has no assign permission
    assert client.post(f"{API}/audits", headers=tokens["reviewer"], json=body).status_code == 403
    # dealer template is restricted to its client
    dealer = next(t for t in tpls if t["code"] == "AUTO-DEALER")
    assert client.post(f"{API}/audits", headers=h, json={**body, "template_id": dealer["id"]}).status_code == 422
    s = client.get(f"{API}/dashboard/summary", headers=tokens["admin"]).json()
    assert s["total"] >= 8 and s["overdue"] >= 1 and s["approved"] >= 1
    live = client.get(f"{API}/audits/monitor/live", headers=h).json()
    assert all("location_lat" in x for x in live)
    lst = client.get(f"{API}/audits", headers=h, params={"overdue": True}).json()
    assert lst["total"] >= 1
