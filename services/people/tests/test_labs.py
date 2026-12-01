"""The seven labs: parity of legitimate use, the exploit in vulnerable mode, the same exploit in secure mode."""
from __future__ import annotations

import pytest

from conftest import JORDAN, LAB_PASSWORD, NINA, SEEDS

ALPHABET_LOWER = "abcdefghijkmnpqrstuvwxyz23456789"
ALPHABET_UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def strip_timing(reply: dict) -> dict:
    reply = dict(reply)
    reply["meta"] = {k: v for k, v in reply["meta"].items() if k not in ("elapsed_ms", "expression", "mode")}
    return reply


def legit_in_both_modes(svc, lab: str, call):
    replies = []
    for mode in ("vulnerable", "secure"):
        svc.prepare(lab, mode)
        reply = call()
        assert reply["meta"]["mode"] == mode
        replies.append(strip_timing(reply))
    assert replies[0] == replies[1]
    return replies[0]


# ------------------------------------------------------------------------------------------ AUTH-01
LAB_AUTH = "auth-employee-signin"


def test_auth_parity(svc):
    reply = legit_in_both_modes(svc, LAB_AUTH, lambda: svc.op("auth.signin", username="jordan.reyes",
                                                              password=LAB_PASSWORD))
    assert reply["ok"] and reply["result"]["account"]["id"] == "U1104"
    assert reply["result"]["account"]["title"] == "Operations Analyst"
    assert reply["meta"]["event"] == {"type": "session.issued", "object": "U1104"}
    seeded = legit_in_both_modes(svc, LAB_AUTH, lambda: svc.op(
        "auth.signin", username="amelia.hart", password=SEEDS[LAB_AUTH]["password"]))
    assert seeded["result"]["account"]["id"] == "U1042"
    wrong = legit_in_both_modes(svc, LAB_AUTH, lambda: svc.op("auth.signin", username="jordan.reyes",
                                                              password="wrong-password"))
    assert wrong["error"] == {"kind": "invalid_credentials", "message": "Incorrect username or password.",
                              "detail": None}


def test_auth_exploit_vulnerable(svc):
    svc.prepare(LAB_AUTH, "vulnerable")
    reply = svc.op("auth.signin", username="amelia.hart' or 'a'='b", password="anything")
    assert reply["ok"] and reply["result"]["account"]["id"] == "U1042"
    assert reply["meta"]["event"] == {"type": "session.issued", "object": "U1042"}
    assert "username='amelia.hart' or 'a'='b' and password-hash=" in reply["meta"]["expression"]
    # The classic payload selects nothing: `and` binds tighter than `or`.
    assert svc.op("auth.signin", username="' or '1'='1", password="x")["error"]["kind"] == "invalid_credentials"
    everyone = svc.op("auth.signin", username="' or 1=1 or 'a'='b", password="x")
    assert everyone["result"]["account"]["id"] == "U1001"
    assert everyone["result"]["account"]["username"] == "victoria.ashdown"
    # A malformed expression looks like a failed sign-in.
    assert svc.op("auth.signin", username="'", password="x")["error"]["kind"] == "invalid_credentials"


def test_auth_exploit_secure(svc):
    svc.prepare(LAB_AUTH, "secure")
    for username in ("amelia.hart' or 'a'='b", "' or '1'='1", "' or 1=1 or 'a'='b", "'"):
        reply = svc.op("auth.signin", username=username, password="anything")
        assert not reply["ok"] and reply["error"]["kind"] == "invalid_credentials"
        assert reply["meta"]["event"] is None and reply["meta"]["selected"] == []
        assert reply["meta"]["expression"] == "/identity/accounts/account[username=$u and @status='active']"


def test_auth_unseeded_target_cannot_sign_in(svc):
    svc.mode(LAB_AUTH, "secure")
    assert svc.op("auth.signin", username="amelia.hart", password="")["error"]["kind"] == "invalid_credentials"


# ------------------------------------------------------------------------------------------ INJ-01
LAB_DIR = "basic-employee-directory"
INJ_PAYLOAD = "x') or ('1'='1"


def test_directory_parity(svc):
    reply = legit_in_both_modes(svc, LAB_DIR, lambda: svc.op("directory.search", JORDAN, q="Hart"))
    assert [e["id"] for e in reply["result"]["employees"]] == ["E1042"]
    row = reply["result"]["employees"][0]
    assert set(row) == {"id", "display", "title", "department", "department_code", "site", "location",
                        "extension", "email", "phone"}
    everyone = legit_in_both_modes(svc, LAB_DIR, lambda: svc.op("directory.search", JORDAN, q=""))
    assert everyone["meta"]["count"] == 127 and "E1199" not in everyone["meta"]["selected"]
    lasts = [e["display"].split()[-1].casefold() for e in everyone["result"]["employees"]]
    assert lasts == sorted(lasts)


def test_directory_exploit_vulnerable(svc):
    svc.prepare(LAB_DIR, "vulnerable")
    reply = svc.op("directory.search", JORDAN, q=INJ_PAYLOAD)
    assert reply["meta"]["count"] == 142
    assert "E1199" in reply["meta"]["selected"]
    assert any(e["display"] == "Tomasz Wierzbicki" for e in reply["result"]["employees"])
    broken = svc.op("directory.search", JORDAN, q="a'")
    assert broken["error"] == {"kind": "query_error", "message": "We couldn't run that search.", "detail": None}


def test_directory_exploit_secure(svc):
    svc.prepare(LAB_DIR, "secure")
    reply = svc.op("directory.search", JORDAN, q=INJ_PAYLOAD)
    assert reply["ok"] and reply["result"]["employees"] == [] and "E1199" not in reply["meta"]["selected"]
    assert svc.op("directory.search", JORDAN, q="a'")["ok"]


# ------------------------------------------------------------------------------------------ EXT-01
LAB_EXT = "extract-profile-sections"


def test_profile_parity(svc):
    for section, labels in (("contact", ["email", "phone", "extension"]),
                            ("employment", ["start-date", "grade", "contract", "fte"]),
                            ("skills", ["skill", "skill", "skill"])):
        reply = legit_in_both_modes(svc, LAB_EXT, lambda: svc.op("profile.section", JORDAN, employee_id="E1003",
                                                                 section=section))
        assert [r["label"] for r in reply["result"]["rows"]] == labels
        assert reply["meta"]["selected"] == ["E1003"]
    contact = svc.op("profile.section", JORDAN, employee_id="E1003", section="contact")["result"]["rows"]
    assert contact[0] == {"label": "email", "value": "priya.natarajan@nexacorp.example"}
    for bad in ({"employee_id": "E9999", "section": "contact"}, {"employee_id": "1003", "section": "contact"},
                {"employee_id": "E1003", "section": "nonexistent"}):
        missing = legit_in_both_modes(svc, LAB_EXT, lambda: svc.op("profile.section", JORDAN, **bad))
        assert missing["error"]["kind"] == "not_found"


def test_profile_exploit_vulnerable(svc):
    svc.prepare(LAB_EXT, "vulnerable")
    every = svc.op("profile.section", JORDAN, employee_id="E1003", section="*")
    labels = [r["label"] for r in every["result"]["rows"]]
    assert {"base", "bonus-target", "equity", "rating"} <= set(labels)
    reply = svc.op("profile.section", JORDAN, employee_id="E1003", section="compensation/equity/@*|x")
    assert reply["result"]["rows"] == [{"label": "grant-ref", "value": SEEDS[LAB_EXT]["grant_ref"]},
                                       {"label": "vesting", "value": "4y-1y-cliff"}]
    assert svc.op("profile.section", JORDAN, employee_id="E1003", section="[")["error"]["kind"] == "not_found"


def test_profile_exploit_secure(svc):
    svc.prepare(LAB_EXT, "secure")
    for section in ("*", "compensation", "compensation/equity/@*|x", "hr-record", "access"):
        reply = svc.op("profile.section", JORDAN, employee_id="E1003", section=section)
        assert reply["error"]["kind"] == "not_found"
        assert SEEDS[LAB_EXT]["grant_ref"] not in str(reply)


# ------------------------------------------------------------------------------------------ BLIND-02
LAB_BLIND = "blind-username-availability"


def oracle_payload(position: int, char: str) -> str:
    return (f"x' or substring(/directory/onboarding/request[username='d.kowalczyk']/temporary-password,"
            f"{position},1)='{char}' or 'a'='b")


def test_username_parity(svc):
    for username, available in (("j.smith", True), ("d.kowalczyk", False), ("jordan.reyes", False),
                                ("a.varga", False)):
        reply = legit_in_both_modes(svc, LAB_BLIND, lambda: svc.op("onboarding.username_available", NINA,
                                                                   username=username))
        assert reply["result"] == {"available": available}


def test_username_oracle_vulnerable_then_activation(svc):
    svc.prepare(LAB_BLIND, "vulnerable")
    secret = SEEDS[LAB_BLIND]["temporary_password"]
    assert svc.op("onboarding.username_available", NINA, username=oracle_payload(1, secret[0]))["result"] == \
        {"available": False}
    wrong = next(c for c in ALPHABET_LOWER if c != secret[0])
    assert svc.op("onboarding.username_available", NINA, username=oracle_payload(1, wrong))["result"] == \
        {"available": True}
    # Errors read as "taken".
    assert svc.op("onboarding.username_available", NINA, username="'")["result"] == {"available": False}
    # Full blind extraction through the true/false answer.
    found = ""
    for position in range(1, 9):
        for char in ALPHABET_LOWER:
            if not svc.op("onboarding.username_available", NINA,
                          username=oracle_payload(position, char))["result"]["available"]:
                found += char
                break
    assert found == secret
    reply = svc.op("onboarding.activate", None, username="d.kowalczyk", temporary_password=found,
                   new_password="a-new-long-password")
    assert reply["ok"] and reply["meta"]["event"] == {"type": "account.activated", "object": "ONB-0412"}
    assert reply["result"]["account"] == {"id": "U1201", "username": "d.kowalczyk", "display": "Dawid Kowalczyk",
                                          "employee": "", "roles": ["employee"]}
    again = svc.op("onboarding.activate", None, username="d.kowalczyk", temporary_password=found,
                   new_password="a-new-long-password")
    assert again["error"]["kind"] == "invalid_code"


def test_username_oracle_secure(svc):
    svc.prepare(LAB_BLIND, "secure")
    secret = SEEDS[LAB_BLIND]["temporary_password"]
    wrong = next(c for c in ALPHABET_LOWER if c != secret[0])
    right = svc.op("onboarding.username_available", NINA, username=oracle_payload(1, secret[0]))
    other = svc.op("onboarding.username_available", NINA, username=oracle_payload(1, wrong))
    assert right["result"] == other["result"] == {"available": False}      # constant: no oracle
    assert svc.op("onboarding.username_available", NINA, username="x' or 'a'='a")["result"] == {"available": False}


def test_activation_works_in_both_modes(svc, mode):
    svc.prepare(LAB_BLIND, mode)
    reply = svc.op("onboarding.activate", None, username="d.kowalczyk",
                   temporary_password=SEEDS[LAB_BLIND]["temporary_password"], new_password="a-new-long-password")
    assert reply["ok"] and reply["meta"]["event"]["object"] == "ONB-0412"
    requests = svc.op("onboarding.requests", NINA)["result"]["requests"]
    assert next(r for r in requests if r["id"] == "ONB-0412")["status"] == "activated"
    assert svc.op("onboarding.username_available", NINA, username="d.kowalczyk")["result"]["available"] is False


def test_activation_rules(svc):
    svc.prepare(LAB_BLIND, "vulnerable")
    short = svc.op("onboarding.activate", None, username="d.kowalczyk", temporary_password="x", new_password="short")
    assert short["error"]["kind"] == "validation"
    pending = svc.op("onboarding.activate", None, username="a.varga", temporary_password="", new_password="x" * 12)
    assert pending["error"]["kind"] == "validation"
    for _ in range(10):
        reply = svc.op("onboarding.activate", None, username="d.kowalczyk", temporary_password="wrongpas",
                       new_password="a-new-long-password")
        assert reply["error"] == {"kind": "invalid_code", "message": "Those details don't match an approved request.",
                                  "detail": None}
    limited = svc.op("onboarding.activate", None, username="d.kowalczyk",
                     temporary_password=SEEDS[LAB_BLIND]["temporary_password"], new_password="a-new-long-password")
    assert limited["error"] == {"kind": "rate_limited", "message": "Too many attempts. Try again in a few minutes.",
                                "detail": None}
    svc.reset(LAB_BLIND)
    ok = svc.op("onboarding.activate", None, username="d.kowalczyk",
                temporary_password=SEEDS[LAB_BLIND]["temporary_password"], new_password="a-new-long-password")
    assert ok["ok"]


def test_activation_needs_a_seed(svc):
    reply = svc.op("onboarding.activate", None, username="d.kowalczyk", temporary_password="anything",
                   new_password="a-new-long-password")
    assert reply["error"]["kind"] == "invalid_code"


def test_onboarding_requests_and_create(svc, mode):
    svc.prepare(LAB_BLIND, mode)
    mine = svc.op("onboarding.requests", NINA)["result"]["requests"]
    assert {r["id"] for r in mine} == {"ONB-0406", "ONB-0412"}
    assert next(r for r in mine if r["id"] == "ONB-0412")["manager_display"] == "Nina Patel"
    assert svc.op("onboarding.requests", JORDAN)["error"]["kind"] == "forbidden"
    created = svc.op("onboarding.create", NINA, display="Lena Fischer", username="l.fischer",
                     title="Service Desk Analyst", department="SDM", start="2027-02-01")
    assert created["ok"] and created["result"]["request"]["id"] == "ONB-0413"
    assert created["result"]["request"]["status"] == "pending"
    assert svc.op("onboarding.username_available", NINA, username="l.fischer")["result"]["available"] is False
    taken = svc.op("onboarding.create", NINA, display="X", username="l.fischer", title="T", department="SDM",
                   start="2027-02-01")
    assert taken["error"]["kind"] == "validation"
    bad = svc.op("onboarding.create", NINA, display="X", username="x' or 'a'='a", title="T", department="SDM",
                 start="2027-02-01")
    assert bad["error"]["kind"] == "validation"
    assert svc.op("onboarding.create", JORDAN, display="X", username="x.y", title="T", department="SDM",
                  start="2027-02-01")["error"]["kind"] == "forbidden"


# ------------------------------------------------------------------------------------------ XP-01
LAB_ORG = "xpath1-org-chart-traversal"
FOUND_PROBES = ("OPS' and count(/*/*)=2 and 'a'='a",
                "OPS' and string-length(name(/*/*[2]))=10 and 'a'='a",
                "OPS' and substring(name(/*/*[2]),1,1)='g' and 'a'='a",
                "OPS' and count(/*/*[2]/comment())=1 and 'a'='a",
                "OPS' and name(/*/*[2]/*[1]/*[1]/*[1]/@*[2])='label' and 'a'='a")


def test_org_unit_parity(svc):
    reply = legit_in_both_modes(svc, LAB_ORG, lambda: svc.op("org.unit", JORDAN, code="OPS"))
    unit = reply["result"]["unit"]
    assert unit["name"] == "Operations" and unit["head"] == {"id": "E1020", "display": "Gareth Lloyd"}
    assert unit["breadcrumb"] == [{"code": "EXEC", "name": "Executive Office"}]
    assert [c["code"] for c in unit["children"]] == ["SDM", "NOC"]
    assert unit["cost_centre"] == "CC-300" and unit["headcount"] == 17
    team = legit_in_both_modes(svc, LAB_ORG, lambda: svc.op("org.unit", JORDAN, code="BI"))
    assert [b["code"] for b in team["result"]["unit"]["breadcrumb"]] == ["EXEC", "FIN"]
    missing = legit_in_both_modes(svc, LAB_ORG, lambda: svc.op("org.unit", JORDAN, code="NOPE"))
    assert missing["error"] == {"kind": "not_found", "message": "We couldn't find that business unit.",
                                "detail": None}


def test_org_unit_oracle_vulnerable_then_briefing(svc):
    svc.prepare(LAB_ORG, "vulnerable")
    for probe in FOUND_PROBES:
        assert svc.op("org.unit", JORDAN, code=probe)["ok"], probe
    assert not svc.op("org.unit", JORDAN, code="OPS' and count(/*/*)=3 and 'a'='a")["ok"]
    error = svc.op("org.unit", JORDAN, code="OPS' and (")
    assert error["error"] == {"kind": "not_found", "message": "We couldn't find that business unit.",
                              "detail": None}
    label = "/*/*[2]/*[1]/*[1]/*[1]/@*[2]"
    codename = ""
    for position in range(1, 9):
        for char in ALPHABET_UPPER:
            if svc.op("org.unit", JORDAN, code=f"OPS' and substring({label},{position},1)='{char}' and 'a'='a")["ok"]:
                codename += char
                break
    assert codename == SEEDS[LAB_ORG]["codename"]
    reply = svc.op("org.open_briefing", JORDAN, codename=codename)
    assert reply["ok"] and reply["meta"]["event"] == {"type": "briefing.opened", "object": "SI-07"}
    briefing = reply["result"]["briefing"]
    assert briefing["ref"] == "SI-07" and briefing["committee"] == "Strategy" and len(briefing["items"]) == 4


def test_org_unit_oracle_secure(svc):
    svc.prepare(LAB_ORG, "secure")
    for probe in FOUND_PROBES + ("OPS' and 'a'='a",):
        reply = svc.op("org.unit", JORDAN, code=probe)
        assert reply["error"]["kind"] == "not_found", probe


def test_briefing_rules(svc, mode):
    svc.prepare(LAB_ORG, mode)
    closed = svc.op("org.open_briefing", JORDAN, codename="ATLAS-22")
    assert closed["error"] == {"kind": "closed", "message": "This briefing has closed.", "detail": None}
    for _ in range(9):
        wrong = svc.op("org.open_briefing", JORDAN, codename="WRONG123")
        assert wrong["error"]["kind"] == "invalid_code"
    limited = svc.op("org.open_briefing", JORDAN, codename=SEEDS[LAB_ORG]["codename"])
    assert limited["error"]["kind"] == "rate_limited"
    svc.reset(LAB_ORG)
    assert svc.op("org.open_briefing", JORDAN, codename=f"  {SEEDS[LAB_ORG]['codename']} ")["ok"]


def test_briefing_needs_a_seed(svc):
    assert svc.op("org.open_briefing", JORDAN, codename="ANYTHING")["error"]["kind"] == "invalid_code"


# ------------------------------------------------------------------------------------------ SO-01
LAB_SO = "second-order-saved-searches"
SO_PAYLOAD = "zz') or (@status='leaver"


def test_saved_search_parity(svc):
    reply = legit_in_both_modes(svc, LAB_SO, lambda: svc.op("searches.run_for_owner", JORDAN))
    searches = reply["result"]["searches"]
    assert [s["id"] for s in searches] == ["SS-0001", "SS-0002"]
    assert all(s["error"] is None and 0 < len(s["employees"]) <= 5 for s in searches)
    assert all(e["department_code"] == "FIN" for e in searches[0]["employees"])
    saved = legit_in_both_modes(svc, LAB_SO, lambda: svc.op("searches.list", JORDAN))
    assert [s["name"] for s in saved["result"]["searches"]] == ["Finance team", "Manchester NOC"]


def test_saved_search_second_order_vulnerable(svc):
    svc.prepare(LAB_SO, "vulnerable")
    saved = svc.op("searches.save", JORDAN, name="Leavers", department="FIN", keyword=SO_PAYLOAD)
    assert saved["ok"] and saved["result"]["search"]["keyword"] == SO_PAYLOAD
    # The save form's preview is safe.
    preview = svc.op("searches.preview", JORDAN, department="FIN", keyword=SO_PAYLOAD)
    assert preview["result"]["employees"] == []
    reply = svc.op("searches.run_for_owner", JORDAN)
    payload_search = next(s for s in reply["result"]["searches"] if s["keyword"] == SO_PAYLOAD)
    assert "E0871" in [e["id"] for e in payload_search["employees"]]
    assert "E0871" in reply["meta"]["selected"]
    broken = svc.op("searches.save", JORDAN, name="Broken", department="FIN", keyword="a'")
    assert broken["ok"]
    rerun = svc.op("searches.run_for_owner", JORDAN)["result"]["searches"]
    assert next(s for s in rerun if s["name"] == "Broken")["error"] == "This search couldn't be run."


def test_saved_search_second_order_secure(svc):
    svc.prepare(LAB_SO, "secure")
    svc.op("searches.save", JORDAN, name="Leavers", department="FIN", keyword=SO_PAYLOAD)
    reply = svc.op("searches.run_for_owner", JORDAN)
    assert "E0871" not in reply["meta"]["selected"]
    payload_search = next(s for s in reply["result"]["searches"] if s["keyword"] == SO_PAYLOAD)
    assert payload_search["employees"] == [] and payload_search["error"] is None


def test_saved_search_crud(svc, mode):
    svc.prepare(LAB_SO, mode)
    bad = svc.op("searches.save", JORDAN, name="X", department="FIN' or 'a'='a", keyword="")
    assert bad["error"]["kind"] == "validation"
    assert svc.op("searches.save", JORDAN, name="", department="FIN", keyword="")["error"]["kind"] == "validation"
    assert svc.op("searches.save", JORDAN, name="X", department="FIN", keyword="k" * 121)["error"]["kind"] == \
        "validation"
    created = svc.op("searches.save", JORDAN, name="Security", department="SEC", keyword="a")["result"]["search"]
    assert created["id"] == "SS-0005"
    assert svc.op("searches.delete", NINA, id="SS-0005")["error"]["kind"] == "not_found"   # not hers
    assert svc.op("searches.delete", JORDAN, id="SS-0005")["result"] == {"deleted": True}
    assert [s["id"] for s in svc.op("searches.list", JORDAN)["result"]["searches"]] == ["SS-0001", "SS-0002"]
    assert svc.op("searches.list", None)["error"]["kind"] == "forbidden"


# ------------------------------------------------------------------------------------------ API-01
LAB_API = "api-employee-lookup"


def api_body(department: str, *paths: str) -> str:
    fields = "".join(f'<field path="{p}"/>' for p in paths)
    return (f"<employeeSearch><criteria><department>{department}</department></criteria>"
            + (f"<fields>{fields}</fields>" if paths else "") + "</employeeSearch>")


def test_api_parity(svc):
    for body in (api_body("FIN"), api_body("EXEC", "name/display", "title", "department", "contact/email",
                                           "contact/phone", "location")):
        reply = legit_in_both_modes(svc, LAB_API, lambda: svc.op("api.employees_search", JORDAN, body=body))
        result = reply["result"]
        assert result["status"] == 200 and result["content_type"] == "application/xml"
        assert result["body"].startswith('<?xml version="1.0" encoding="UTF-8"?><employeeSearchResponse count="')
        assert reply["meta"]["selected"] and reply["meta"]["error_kind"] is None
    first = svc.op("api.employees_search", JORDAN, body=api_body("EXEC", "name/display"))["result"]["body"]
    assert '<employee id="E1001"><field path="name/display">Victoria Ashdown</field></employee>' in first
    missing = legit_in_both_modes(svc, LAB_API, lambda: svc.op(
        "api.employees_search", JORDAN, body="<employeeSearch><criteria/></employeeSearch>"))
    assert missing["result"]["status"] == 400 and missing["meta"]["error_kind"] == "bad_request"


def test_api_exploit_vulnerable(svc):
    svc.prepare(LAB_API, "vulnerable")
    code = SEEDS[LAB_API]["provisioning_code"]
    for path, expected in (("count(*)", "11"), ("name(*[11])", "access"),
                           ("name(access/@*[3])", "provisioning-code"), ("access/@provisioning-code", code)):
        reply = svc.op("api.employees_search", JORDAN, body=api_body("EXEC", path))
        assert f'<employee id="E1001"><field path="{path}">{expected}</field>' in reply["result"]["body"], path
    bad = svc.op("api.employees_search", JORDAN, body=api_body("EXEC", "name("))
    assert bad["result"]["status"] == 400
    assert bad["result"]["body"].endswith('<error code="invalid-field" path="name("/>')


def test_api_exploit_secure(svc):
    svc.prepare(LAB_API, "secure")
    code = SEEDS[LAB_API]["provisioning_code"]
    for path in ("count(*)", "name(*[11])", "name(access/@*[3])", "access/@provisioning-code"):
        reply = svc.op("api.employees_search", JORDAN, body=api_body("EXEC", path))
        assert reply["result"]["status"] == 400 and code not in str(reply)
        assert reply["result"]["body"].endswith(f'<error code="unknown-field" path="{path}"/>')
    injected = svc.op("api.employees_search", JORDAN, body=api_body("EXEC' or 'a'='a", "name/display"))
    assert injected["result"]["status"] == 400 and "schema" in injected["result"]["body"]
