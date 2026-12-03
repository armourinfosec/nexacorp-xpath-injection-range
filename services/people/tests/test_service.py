"""HTTP contract, keys, limits, control API, meta fields and static guards."""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from lxml import etree

from conftest import (CONTROL_KEY, JORDAN, LABS_DIR, NINA, SERVICE_KEY, SEEDS, hr_call, payroll_call,
                      session_header, starter_file, supervisor_ticket)
from directory_service import server
from directory_service.labs import OPERATIONS

PACKAGE = Path(server.__file__).resolve().parent
LAB_MODULES = ("auth_signin", "directory_search", "profile_sections", "username_check", "org_chart",
               "saved_searches", "api_employees", "soap_find_employees", "soap_payroll_verify", "soap_team_profile",
               "rest_door_badges", "rest_skills_matrix", "rest_team_exports", "soap_payrun_total",
               "soap_starter_import", "soap_payroll_supervisor", "gql_employee_search", "gql_directory_cards")


def test_healthz(svc):
    r = svc.http.get("/healthz")
    assert r.status_code == 200
    assert r.get_json() == {"ok": True, "service": "people", "engine": "libxml2",
                            "engine_version": ".".join(map(str, etree.LIBXML_VERSION)), "binding": "lxml",
                            "binding_version": etree.__version__, "xpath_version": "1.0"}


@pytest.mark.parametrize("path", ["/v1/ops/directory.search", "/v1/data/stats"])
def test_service_key_required(svc, path):
    for headers in ({}, {"X-NexaCorp-Service-Key": "wrong"}, {"X-NexaCorp-Control-Key": CONTROL_KEY}):
        r = svc.http.post(path, json={"params": {}}, headers=headers)
        assert r.status_code == 401 and r.get_json() == {"ok": False, "error": {"kind": "unauthorized"}}


@pytest.mark.parametrize("method,path", [("GET", "status"), ("GET", "info"), ("POST", "baseline/reset"),
                                         ("POST", "labs/auth-employee-signin/reset"),
                                         ("POST", "labs/auth-employee-signin/mode")])
def test_control_key_required(svc, method, path):
    call = svc.http.get if method == "GET" else svc.http.post
    for headers in ({}, {"X-NexaCorp-Control-Key": "wrong"}, {"X-NexaCorp-Service-Key": SERVICE_KEY}):
        r = call(f"/v1/control/{path}", json={"mode": "secure"} if method == "POST" else None, headers=headers)
        assert r.status_code == 401 and r.get_json()["error"]["kind"] == "unauthorized"


def test_empty_configured_keys_fail_closed(make_service):
    svc = make_service(SERVICE_KEY="", CONTROL_KEY="")
    assert svc.http.post("/v1/ops/directory.search", json={}, headers={"X-NexaCorp-Service-Key": ""}).status_code == 401
    assert svc.http.get("/v1/control/status", headers={"X-NexaCorp-Control-Key": ""}).status_code == 401


def test_unknown_op_query_and_lab(svc):
    headers = {"X-NexaCorp-Service-Key": SERVICE_KEY}
    assert svc.http.post("/v1/ops/nope", json={}, headers=headers).status_code == 404
    assert svc.http.post("/v1/data/nope", json={}, headers=headers).status_code == 404
    assert svc.control("POST", "labs/nope/reset", {"seed": {}}).status_code == 404
    assert svc.control("POST", "labs/nope/mode", {"mode": "secure"}).status_code == 404


def test_body_limit(svc):
    r = svc.http.post("/v1/ops/directory.search", data=b'{"params": {"q": "' + b"a" * 70000 + b'"}}',
                      content_type="application/json", headers={"X-NexaCorp-Service-Key": SERVICE_KEY})
    assert r.status_code == 413 and r.get_json()["ok"] is False


def test_bad_json_and_param_limits(svc):
    headers = {"X-NexaCorp-Service-Key": SERVICE_KEY}
    r = svc.http.post("/v1/ops/directory.search", data=b"not json", content_type="application/json", headers=headers)
    assert r.status_code == 400
    long = svc.op("directory.search", JORDAN, q="a" * 513)
    assert long["error"] == {"kind": "validation", "message": "That value is too long.", "detail": None}
    assert long["meta"]["op"] == "directory.search"
    r = svc.http.post("/v1/ops/directory.search", json={"params": {"q": ["x"]}}, headers=headers)
    assert r.get_json()["error"]["kind"] == "validation"


def test_mode_switch(svc):
    assert svc.op("directory.search", JORDAN, q="Hart")["meta"]["mode"] == "vulnerable"
    svc.mode("basic-employee-directory", "secure")
    assert svc.op("directory.search", JORDAN, q="Hart")["meta"]["mode"] == "secure"
    assert svc.control("POST", "labs/basic-employee-directory/mode", {"mode": "other"}).status_code == 400
    status = svc.control("GET", "status").get_json()["labs"]
    assert status["basic-employee-directory"]["mode"] == "secure"
    assert status["auth-employee-signin"]["mode"] == "vulnerable"


def test_info(svc, monkeypatch):
    monkeypatch.setattr(server, "probe_egress", lambda: False)
    info = svc.control("GET", "info").get_json()
    assert info["service"] == "people" and info["engine"] == "libxml2" and info["xpath_version"] == "1.0"
    assert info["engine_version"] == ".".join(map(str, etree.LIBXML_VERSION))
    assert info["binding"] == "lxml" and info["binding_version"] == etree.__version__
    assert info["variable_binding"] is True
    assert info["parser"] == {"resolve_entities": False, "load_dtd": False, "network": False, "doctype": "rejected",
                              "max_body_bytes": 65536, "max_document_bytes": 4194304, "extension_functions": "none"}
    assert info["process"]["egress"] is False
    assert isinstance(info["process"]["uid"], int) and isinstance(info["process"]["read_only_root"], bool)


def test_watchdog_fires_only_for_overdue_operations():
    import time
    from directory_service.watchdog import Watchdog
    fired = []
    dog = Watchdog(deadline=0.3, on_expire=fired.append, interval=0.05)
    with dog.track("directory.search"):
        time.sleep(0.1)
    time.sleep(0.4)
    assert fired == []
    with dog.track("org.unit"):
        time.sleep(0.6)
    assert fired == [["org.unit"]]


# ------------------------------------------------------------------------------------------ meta
LEGIT_CALLS = [
    ("auth.signin", None, {"username": "jordan.reyes", "password": "NexaCorp!2026"}),
    ("directory.search", JORDAN, {"q": "an"}),
    ("profile.section", JORDAN, {"employee_id": "E1104", "section": "contact"}),
    ("onboarding.requests", NINA, {}),
    ("onboarding.create", NINA, {"display": "Lena Fischer", "username": "l.fischer", "title": "Analyst",
                                 "department": "SDM", "start": "2027-02-01"}),
    ("onboarding.username_available", NINA, {"username": "j.smith"}),
    ("onboarding.activate", None, {"username": "d.kowalczyk",
                                   "temporary_password": SEEDS["blind-username-availability"]["temporary_password"],
                                   "new_password": "a-new-long-password"}),
    ("org.unit", JORDAN, {"code": "SDM"}),
    ("org.open_briefing", JORDAN, {"codename": SEEDS["xpath1-org-chart-traversal"]["codename"]}),
    ("searches.list", JORDAN, {}),
    ("searches.save", JORDAN, {"name": "Engineers", "department": "ENG", "keyword": ""}),
    ("searches.preview", JORDAN, {"department": "ENG", "keyword": "a"}),
    ("searches.run_for_owner", JORDAN, {}),
    ("searches.delete", JORDAN, {"id": "SS-0001"}),
    ("api.employees_search", JORDAN, {"body": "<employeeSearch><criteria><department>HR</department></criteria>"
                                              "</employeeSearch>"}),
    ("rest.site_employees", JORDAN, {"site": "MAN"}),
    ("rest.employee_card", JORDAN, {"id": "E1004"}),
    ("rest.batch", JORDAN, {"body": '{"requests": [{"id": "a", "method": "GET", "path": "/employees/E1004/card"}]}'}),
    ("rest.internal_headcount", JORDAN, {"department": "FIN"}),
    ("rest.briefing_open", JORDAN, {"id": "SP-03", "body": '{"passphrase": "%s"}'
                                    % SEEDS["rest-internal-headcount-count"]["passphrase"]}),
    ("soap.hr_find_employees", JORDAN, hr_call("FindEmployees", {"departmentCode": "FIN", "nameContains": "a"})),
    ("soap.hr_verify_employee", JORDAN, hr_call("VerifyEmployee", {"employeeId": "E1104",
                                                                   "dateOfBirth": "1992-04-17"})),
    ("soap.hr_get_payslip", JORDAN, hr_call("GetPayslip", {
        "employeeId": "E1004", "period": "2026-11",
        "payrollPin": SEEDS["soap-hr-legacy-soapaction"]["payroll_pin"]})),
    ("soap.hr_update_profile", JORDAN, hr_call("UpdateDirectoryProfile", {"teamFilter": "Analyst"})),
    ("soap.hr_get_my_team", JORDAN, hr_call("GetMyTeam", {})),
    ("gql.department", JORDAN, {"args": {"code": "ENG"}, "parent": None}),
    ("gql.department_staff", JORDAN, {"args": {"search": "a"}, "parent": {"code": "ENG", "name": "Engineering"}}),
    ("gql.username_available", JORDAN, {"args": {"username": "j.smith"}, "parent": None}),
    ("gql.activate_account", None, {"args": {"input": {
        "username": "p.oconnell", "temporaryPassword": SEEDS["graphql-username-aliases"]["temporary_password"],
        "newPassword": "a-new-long-password"}}, "parent": None}),
    ("gql.employees", JORDAN, {"args": {"filter": {"title": "Operations Analyst"}}, "parent": None}),
    ("gql.open_briefing", JORDAN, {"args": {"id": "BB-04", "accessPhrase":
                                            SEEDS["graphql-employee-filter-json"]["access_phrase"]}, "parent": None}),
    ("rest.facility_doors", JORDAN, {"site": "MAN"}),
    ("rest.badge_check", JORDAN, {"site": "MAN", "badge": "B-71104", "zone": "GEN"}),
    ("rest.door_override", JORDAN, {"door": "MAN-SR-1", "body": '{"code": "%s"}'
                                    % SEEDS["rest-vh-badge-sync-oracle"]["override_code"]}),
    ("rest.skills_matrix", JORDAN, {"skill": "ITIL 4", "min_level": "2"}),
    ("rest.learning_vouchers", JORDAN, {}),
    ("rest.voucher_redeem", JORDAN, {"id": "LV-2026-044", "body": '{"code": "%s"}'
                                     % SEEDS["rest-vh-skills-matrix-no-quotes"]["voucher_code"]}),
    ("rest.team_export", NINA, {"fields": "name,title,contact/phone"}),
    ("rest.export_status", NINA, {"batch": "PB-2026-11-C4T", "approver": "E1003"}),
    ("rest.export_release", NINA, {"batch": "PB-2026-12-JT6", "body": '{"approver": "E1003", "pin": "%s"}'
                                   % SEEDS["rest-ins-payroll-export-batch"]["approval_pin"]}),
    ("soap.payroll_payrun_total", JORDAN, payroll_call("GetPayRunTotal", {"period": "2026-11"})),
    ("soap.payroll_import_starters", JORDAN, payroll_call("ImportStarters", {
        "batchReference": "ONB-2026-12", "file": starter_file([("Aisha", "Khan", "2027-01-04", "FIN")])})),
    ("soap.payroll_open_session", JORDAN, payroll_call("OpenSupervisorSession", {
        "supervisor": "priya.natarajan", "passcode": SEEDS["soap-ins-payroll-supervisor"]["supervisor_passcode"]})),
    ("soap.payroll_export_payrun", JORDAN, payroll_call("ExportPayRun", {"period": "2026-11"},
                                                        header=session_header(supervisor_ticket()))),
    ("gql.employee_search", JORDAN, {"args": {"where": {"department": "OPS", "or": [
        {"title": {"contains": "analyst"}}, {"skill": {"equals": "itil 4"}}]}}, "parent": None}),
    ("gql.directory_card", JORDAN, {"args": {}, "parent": None}),
    ("gql.update_directory_card", JORDAN, {"args": {"input": {"statusMessage": "In the office on Tuesdays"}},
                                           "parent": None}),
    ("cards.mine", JORDAN, {}),
    ("gql.board_packs", JORDAN, {"args": {}, "parent": None}),
    ("gql.board_pack", JORDAN, {"args": {"id": "BP-REM-2026-12", "distributionPhrase":
                                         SEEDS["graphql-ins-directory-card-tag"]["distribution_phrase"]},
                                "parent": None}),
]


def test_every_op_is_covered():
    assert sorted(OPERATIONS) == sorted(name for name, _, _ in LEGIT_CALLS)


@pytest.mark.parametrize("name,actor,params", LEGIT_CALLS, ids=[c[0] for c in LEGIT_CALLS])
def test_meta_fields(svc, mode, name, actor, params):
    svc.prepare(OPERATIONS[name][0], mode)
    reply = svc.op(name, actor, **params)
    assert reply["ok"] is True, reply
    meta = reply["meta"]
    assert set(meta) == {"op", "mode", "selected", "count", "elapsed_ms", "error_kind", "expression", "event"}
    assert meta["op"] == name and meta["mode"] == mode and meta["error_kind"] is None
    assert isinstance(meta["elapsed_ms"], int) and meta["count"] == len(meta["selected"])
    prefixes = ("/", "boolean(", "string(") + (("count(",) if name in ("rest.internal_headcount",
                                                                       "rest.skills_matrix") else ())
    assert isinstance(meta["expression"], str) and meta["expression"].startswith(prefixes)
    if mode == "secure" and name in ("auth.signin", "directory.search", "profile.section", "org.unit",
                                     "onboarding.username_available", "searches.run_for_owner",
                                     "api.employees_search", "rest.site_employees", "rest.employee_card",
                                     "rest.batch", "rest.internal_headcount", "soap.hr_find_employees",
                                     "soap.hr_verify_employee", "soap.hr_get_payslip", "soap.hr_update_profile",
                                     "soap.hr_get_my_team", "gql.department", "gql.department_staff",
                                     "gql.username_available", "gql.activate_account", "gql.employees",
                                     "rest.badge_check", "rest.skills_matrix", "rest.team_export",
                                     "rest.export_status", "soap.payroll_payrun_total",
                                     "soap.payroll_import_starters", "soap.payroll_open_session",
                                     "soap.payroll_export_payrun", "gql.employee_search", "cards.mine"):
        assert "$" in meta["expression"]


def test_ops_match_the_lab_manifests():
    # The image ships only the datasets; ./nexacorp test mounts app/labs read-only and sets MANIFESTS_DIR.
    manifests_dir = Path(os.environ.get("MANIFESTS_DIR") or LABS_DIR)
    manifests = sorted(manifests_dir.glob("*/lab-manifest.yaml"))
    if not manifests:
        pytest.skip("lab manifests are not shipped in the image (mount app/labs and set MANIFESTS_DIR)")
    declared: dict[str, str] = {}
    for manifest in manifests:
        text = manifest.read_text(encoding="utf-8")
        if not re.search(r"^\s+service: people$", text, re.M):
            continue
        block = re.search(r"^  operations:\n((?:  - .+\n)+)", text, re.M)
        for op in re.findall(r"^  - (\S+)$", block.group(1), re.M):
            declared[op] = manifest.parent.name
    assert declared == {op: lab for op, (lab, _) in OPERATIONS.items()}


# ------------------------------------------------------------------------------------------ static guards
def sources() -> dict[str, str]:
    return {str(p.relative_to(PACKAGE)): p.read_text(encoding="utf-8") for p in PACKAGE.rglob("*.py")}


def test_no_xinclude_xslt_or_extensions():
    for name, text in sources().items():
        code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
        assert ".xinclude(" not in code and not re.search(r"\bXSLT\w*\s*\(", code), name
        assert "regexp=True" not in code and "extensions=" not in code, name
        assert ".xpath(" not in code, name           # every evaluation goes through common.evaluate/compiled
        assert "FunctionNamespace" not in code, name


def test_evaluators_disable_exslt():
    text = (PACKAGE / "common.py").read_text(encoding="utf-8")
    calls = re.findall(r"etree\.(XPath(?:Document|Element)?Evaluator|XPath)\(([^)]*)\)", text)
    assert calls and all("regexp=False" in args for _, args in calls)
    for name, text in sources().items():
        if name != "common.py":
            assert not re.search(r"etree\.XPath\w*\(", text), name


@pytest.mark.parametrize("module", LAB_MODULES)
def test_region_markers(module):
    lines = (PACKAGE / "labs" / f"{module}.py").read_text(encoding="utf-8").splitlines()
    markers = [(i, line) for i, line in enumerate(lines) if "@region" in line or "@endregion" in line]
    assert [line for _, line in markers] == ["# @region vulnerable", "# @endregion", "# @region secure",
                                             "# @endregion"]
    (v0, _), (v1, _), (s0, _), (s1, _) = markers
    vulnerable, secure = "\n".join(lines[v0:v1]), "\n".join(lines[s0:s1])
    assert 'f"' in vulnerable and "evaluate(" in vulnerable and "Root cause" in vulnerable
    assert "compiled(" in secure and "$" in secure and "Defence" in secure
    assert v1 - v0 <= 40 and s1 - s0 <= 45
