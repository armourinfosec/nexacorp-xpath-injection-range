"""Baseline data queries (/v1/data/<query>): always the safe implementation."""
from __future__ import annotations

from conftest import ALL_LABS, LAB_PASSWORD


def test_employee_header_visibility(svc):
    reply = svc.data("employee", id="E1104")
    header = reply["result"]["employee"]
    assert header["display"] == "Jordan Reyes" and header["department_code"] == "OPS"
    assert header["manager"] == {"id": "E1077", "display": "Nina Patel"}
    assert header["site"] == "MAN" and header["start"] == "2022-09-12"
    assert svc.data("employee", id="E1199")["error"]["kind"] == "not_found"             # unlisted
    assert svc.data("employee", id="E0871")["error"]["kind"] == "not_found"             # leaver
    assert svc.data("employee", id="E1199", viewer_employee="E1199")["ok"]              # own record
    assert svc.data("employee", id="E1104' or '1'='1")["error"]["kind"] == "not_found"


def test_org_tree(svc):
    units = svc.data("org_tree")["result"]["units"]
    assert [u["code"] for u in units] == ["EXEC"]

    def walk(unit):
        yield unit["code"]
        for child in unit["children"]:
            yield from walk(child)
    codes = list(walk(units[0]))
    assert len(codes) == 14 and "governance" not in str(units)
    assert units[0]["head"] == {"id": "E1001", "display": "Victoria Ashdown"}


def test_users_and_roles(svc):
    users = svc.data("users")["result"]["users"]
    assert len(users) == 145
    assert any(u["username"] == "svc.backup" and u["roles"] == ["service"] for u in users)
    assert all("password" not in key for u in users for key in u)
    roles = svc.data("roles")["result"]["roles"]
    assert len(roles) == 11
    assert next(r for r in roles if r["id"] == "hr-director")["permissions"] == \
        ["people.read.confidential", "onboarding.approve"]


def test_stats(svc):
    stats = svc.data("stats")["result"]
    assert stats["employees"] == 127 and stats["departments"] == 14 and stats["onboarding"] == 4
    assert {s["code"] for s in stats["sites"]} == {"LDN-CW", "MAN", "TOR"}
    assert sum(s["employees"] for s in stats["sites"]) == 127


def test_audit_read_and_append(svc, monkeypatch):
    events = svc.data("audit", limit=5)["result"]["events"]
    assert [e["seq"] for e in events] == [200, 199, 198, 197, 196]
    assert len(svc.data("audit", limit=5000)["result"]["events"]) == 200
    appended = svc.data("audit_append", action="signin.success", actor="U1104", ip="10.20.4.17",
                        detail="Signed in from the portal")["result"]["event"]
    assert appended["seq"] == 201 and appended["detail"] == "Signed in from the portal"
    assert svc.data("audit", limit=1)["result"]["events"][0]["seq"] == 201
    assert svc.data("audit_append", action="", actor="U1104")["error"]["kind"] == "validation"
    assert svc.data("audit_append", action="x", detail="bad\x01")["error"]["kind"] == "validation"
    from directory_service import data
    monkeypatch.setattr(data, "MAX_AUDIT_EVENTS", 205)
    for _ in range(10):
        svc.data("audit_append", action="profile.view", actor="U1104", ip="10.20.4.17", detail="")
    assert len(svc.data("audit", limit=200)["result"]["events"]) == 200
    root = svc.app.config["STORE"].baseline["audit"].getroot()
    assert len(root.findall("event")) == 205 and root.find("event").get("seq") == "7"


def test_api_token_request_is_always_safe(svc):
    def token(username, password):
        return svc.data("api_token_request", body=f"<tokenRequest><username>{username}</username>"
                                                  f"<password>{password}</password></tokenRequest>")
    for lab in ALL_LABS:          # not a lab: the mode of the labs never matters
        svc.mode(lab, "vulnerable")
    ok = token("jordan.reyes", LAB_PASSWORD)
    assert ok["ok"] and ok["result"]["account"]["id"] == "U1104"
    for username, password in (("jordan.reyes", "wrong"), ("amelia.hart", ""), ("' or '1'='1", "x"),
                               ("amelia.hart' or 'a'='b", "x"), ("svc.backup", "x")):
        reply = token(username, password)
        assert reply["error"]["kind"] == "invalid_credentials", username
    wrong_root = svc.data("api_token_request", body="<other/>")
    assert wrong_root["error"]["kind"] == "bad_request"


def test_api_headcount(svc):
    reply = svc.data("api_headcount", body="<headcountRequest><department>FIN</department></headcountRequest>")
    assert reply["result"] == {"status": 200, "content_type": "application/xml",
                               "body": '<headcountResponse department="FIN" headcount="7"/>'}
    unknown = svc.data("api_headcount", body="<headcountRequest><department>FIN' or '1'='1</department>"
                                             "</headcountRequest>")
    assert unknown["result"]["status"] == 404
    assert svc.data("api_headcount", body="<x/>")["result"]["status"] == 400


def test_data_accepts_flat_bodies(svc):
    r = svc.http.post("/v1/data/employee", json={"id": "E1104"}, headers={"X-NexaCorp-Service-Key": "test-service-key"})
    assert r.get_json()["result"]["employee"]["id"] == "E1104"
