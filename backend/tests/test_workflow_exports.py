"""Runs after test_workflow.py, which leaves one approved FreshMart audit with evidence."""
import io

from openpyxl import load_workbook

API = "/api/v1"


def test_evidence_library_filters_and_scoping(client, tokens):
    r = client.get(f"{API}/evidence", headers=tokens["admin"]).json()
    assert r["total"] == 8 and {i["kind"] for i in r["items"]} == {"photo", "audio"}
    photos = client.get(f"{API}/evidence", headers=tokens["admin"], params={"kind": "photo", "question_code": "CLN-01"}).json()
    assert photos["total"] == 2 and all(i["question_code"] == "CLN-01" for i in photos["items"])
    assert client.get(f"{API}/evidence", headers=tokens["a1"]).status_code == 403
    # client admin: own client's approved audits only
    c = client.get(f"{API}/evidence", headers=tokens["client"]).json()
    assert c["total"] == 8 and all(i["client_name"].startswith("FreshMart") for i in c["items"])


def test_excel_and_csv_export(client, tokens):
    r = client.get(f"{API}/exports/audits", headers=tokens["manager"])
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Audits", "Responses"]
    audits = list(wb["Audits"].values)
    assert audits[0][0] == "Audit ID" and len(audits) >= 9
    approved = [row for row in audits[1:] if row[1] == "approved"]
    assert approved and approved[0][21] == "pass"
    resp = list(wb["Responses"].values)
    mer = next(row for row in resp if row[0] == approved[0][0] and row[4] == "MER-01")
    assert mer[7] == "Fully compliant"
    csv = client.get(f"{API}/exports/audits", headers=tokens["manager"], params={"fmt": "csv", "status": "approved"})
    assert csv.status_code == 200 and csv.text.count("\n") == 2
    assert client.get(f"{API}/exports/audits", headers=tokens["reviewer"]).status_code == 403


def test_trends_intelligence_and_actions(client, tokens):
    t = client.get(f"{API}/dashboard/trends", headers=tokens["admin"]).json()
    assert len(t) == 12 and sum(w["submitted"] for w in t) >= 1
    ov = client.get(f"{API}/intelligence/overview", headers=tokens["admin"]).json()
    assert ov["ai_enabled"] is False and ov["audits_submitted"] >= 1 and ov["photos"] == 7
    f = client.get(f"{API}/findings", headers=tokens["reviewer"]).json()
    assert f and f[0]["is_ai"] is False
    audits = client.get(f"{API}/audits", headers=tokens["reviewer"], params={"status": "approved"}).json()["items"]
    aid = audits[0]["id"]
    r = client.post(f"{API}/actions", headers=tokens["reviewer"], json={"audit_id": aid, "title": "Replace faded promo standee",
                                                                          "priority": "low", "owner_name": "Store manager"})
    assert r.status_code == 201
    act = r.json()
    u = client.patch(f"{API}/actions/{act['id']}", headers=tokens["reviewer"], json={"status": "done", "resolution_note": "Replaced"}).json()
    assert u["status"] == "done" and u["completed_at"]
    assert client.post(f"{API}/actions", headers=tokens["a1"], json={"audit_id": aid, "title": "nope"}).status_code == 403
    lst = client.get(f"{API}/actions", headers=tokens["client"]).json()
    assert len(lst) == 1
