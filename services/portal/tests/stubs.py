"""A fake transport standing in for the people, crm and intranet services and the validator.

It answers the portal's HTTP calls with realistic NexaCorp data in exactly the shapes the running services
return (documented at the top of nexacorp/services.py) and records every call, so tests can check what the
portal sent.
"""
from __future__ import annotations

import copy
import math
import re

import requests

PASSWORD = "Correct-Horse-Battery-1"
URLS = {"people": "http://people.test", "crm": "http://crm.test", "intranet": "http://intranet.test"}
VALIDATOR = "http://validator.test"
# Marker the services put in meta.expression: it must never reach a page.
EXPRESSION_MARKER = "EXPRSENTINEL"

ACCOUNTS = {
    "jordan.reyes": {"id": "U1104", "employee": "E1104", "display": "Jordan Reyes", "title": "Operations Analyst",
                     "department": "Operations", "roles": ["employee"]},
    "nina.patel": {"id": "U1077", "employee": "E1077", "display": "Nina Patel", "title": "Service Delivery Manager",
                   "department": "Service Delivery", "roles": ["employee", "manager"]},
    "leo.martins": {"id": "U1120", "employee": "E1120", "display": "Leo Martins", "title": "Reporting Analyst",
                    "department": "Business Intelligence",
                    "roles": ["employee", "crm-read", "analytics", "report-author"]},
    "amelia.hart": {"id": "U1042", "employee": "E1042", "display": "Amelia Hart",
                    "title": "Director of People Operations", "department": "People",
                    "roles": ["employee", "manager", "hr-director", "audit-viewer"]},
    "victoria.ashdown": {"id": "U1001", "employee": "E1001", "display": "Victoria Ashdown",
                         "title": "Chief Executive Officer", "department": "Executive Office",
                         "roles": ["employee", "manager", "executive"]},
    "ravi.menon": {"id": "U1024", "employee": "E1024", "display": "Ravi Menon",
                   "title": "Head of Information Security", "department": "Information Security",
                   "roles": ["employee", "manager", "it-admin", "audit-viewer"]},
}
for _username, _acc in ACCOUNTS.items():
    _acc["username"] = _username

CUSTOMER_ACCOUNTS = {
    "accounts@fennwick-bakeries.example": {"id": "PA-0023", "number": "CA-10023", "company": "Fennwick Bakeries Ltd",
                                           "customer": "C-20402", "email": "accounts@fennwick-bakeries.example"},
}

# ====================================================================================== people
SITES = {"LDN-CW": "London, Canary Wharf", "MAN": "Manchester, Spinningfields", "TOR": "Toronto, King Street West"}


def _emp(eid, display, title, code, dept, site, ext, phone):
    """An employee as directory.search and searches.* list them."""
    return {"id": eid, "display": display, "title": title, "department": dept, "department_code": code,
            "site": site, "location": SITES[site], "extension": ext,
            "email": display.lower().replace(" ", ".") + "@nexacorp.example", "phone": phone}


EMPLOYEES = [
    _emp("E1001", "Victoria Ashdown", "Chief Executive Officer", "EXEC", "Executive Office", "LDN-CW", "4001",
         "+44 20 7946 0001"),
    _emp("E1003", "Priya Natarajan", "Chief Financial Officer", "FIN", "Finance", "LDN-CW", "4003",
         "+44 20 7946 0003"),
    _emp("E1020", "Gareth Lloyd", "Head of Operations", "OPS", "Operations", "MAN", "4020", "+44 161 496 0020"),
    _emp("E1042", "Amelia Hart", "Director of People Operations", "HR", "People", "LDN-CW", "4042",
         "+44 20 7946 0042"),
    _emp("E1077", "Nina Patel", "Service Delivery Manager", "SDM", "Service Delivery", "MAN", "4077",
         "+44 161 496 0077"),
    _emp("E1088", "Tomas Brennan", "Senior Account Manager", "SALES", "Sales and Accounts", "LDN-CW", "4088",
         "+44 20 7946 0088"),
    _emp("E1104", "Jordan Reyes", "Operations Analyst", "OPS", "Operations", "MAN", "4104", "+44 161 496 0104"),
    _emp("E1120", "Leo Martins", "Reporting Analyst", "BI", "Business Intelligence", "LDN-CW", "4120",
         "+44 20 7946 0120"),
    _emp("E1025", "Grace Okafor", "Customer Success Manager", "CS", "Customer Success", "TOR", "7025",
         "+1 416 555 0125"),
]
EMPLOYEE = {e["id"]: e for e in EMPLOYEES}
# Line manager and start date of each employee (the employee data query adds them to the directory fields).
MANAGERS = {"E1001": ("", ""), "E1003": ("E1001", "Victoria Ashdown"), "E1020": ("E1001", "Victoria Ashdown"),
            "E1042": ("E1001", "Victoria Ashdown"), "E1077": ("E1020", "Gareth Lloyd"),
            "E1088": ("E1006", "Rafael Ortega"), "E1104": ("E1077", "Nina Patel"),
            "E1120": ("E1021", "Aisling Murphy"), "E1025": ("E1006", "Rafael Ortega")}
STARTS = {"E1001": "2014-01-06", "E1003": "2016-05-03", "E1020": "2015-09-14", "E1042": "2017-02-20",
          "E1077": "2018-11-05", "E1088": "2019-06-17", "E1104": "2022-09-12", "E1120": "2021-01-18",
          "E1025": "2020-03-02"}

SECTIONS = {
    "contact": [{"label": "email", "value": "jordan.reyes@nexacorp.example"},
                {"label": "phone", "value": "+44 161 496 0104"}, {"label": "extension", "value": "4104"}],
    "employment": [{"label": "start-date", "value": "2022-09-12"}, {"label": "grade", "value": "A2"},
                   {"label": "contract", "value": "permanent"}, {"label": "fte", "value": "1.0"}],
    "skills": [{"label": "skill", "value": "ITIL 4"}, {"label": "skill", "value": "Capacity planning"}],
    "compensation": [{"label": "base", "value": "52500"}, {"label": "bonus-target", "value": "8%"}],
}


def _unit(code, name, kind, head_id, head, headcount, children=()):
    return {"code": code, "name": name, "type": kind, "head": {"id": head_id, "display": head},
            "headcount": headcount, "children": list(children)}


ORG_TREE = {"units": [
    _unit("EXEC", "Executive Office", "division", "E1001", "Victoria Ashdown", 5, [
        _unit("FIN", "Finance", "department", "E1003", "Priya Natarajan", 7, [
            _unit("BI", "Business Intelligence", "team", "E1021", "Aisling Murphy", 5)]),
        _unit("OPS", "Operations", "department", "E1020", "Gareth Lloyd", 17, [
            _unit("SDM", "Service Delivery", "team", "E1077", "Nina Patel", 8),
            _unit("NOC", "Network Operations Centre", "team", "E1022", "Kwame Asante", 15)]),
        _unit("HR", "People", "department", "E1042", "Amelia Hart", 14),
    ]),
]}

UNITS = {
    "OPS": {"code": "OPS", "name": "Operations", "type": "department", "head": {"id": "E1020", "display": "Gareth Lloyd"},
            "cost_centre": "CC-300", "site": "Manchester, Spinningfields", "headcount": 17,
            "description": "Managed service operations for NexaCorp customers.",
            "breadcrumb": [{"code": "EXEC", "name": "Executive Office"}],
            "children": [{"code": "SDM", "name": "Service Delivery", "type": "team", "head": "Nina Patel"},
                         {"code": "NOC", "name": "Network Operations Centre", "type": "team", "head": "Kwame Asante"}]},
}

PEOPLE_STATS = {"employees": 127,
                "sites": [{"code": "LDN-CW", "name": "London, Canary Wharf", "employees": 49},
                          {"code": "MAN", "name": "Manchester, Spinningfields", "employees": 59},
                          {"code": "TOR", "name": "Toronto, King Street West", "employees": 19}],
                "departments": 14, "onboarding": 4}

ROLES = [
    {"id": "employee", "name": "Employee", "permissions": ["portal.use", "people.read", "documents.read"]},
    {"id": "manager", "name": "Line manager", "permissions": ["people.read.team", "onboarding.create"]},
    {"id": "hr-director", "name": "HR director", "permissions": ["people.read.confidential", "onboarding.approve"]},
    {"id": "audit-viewer", "name": "Audit viewer", "permissions": ["audit.read"]},
    {"id": "it-admin", "name": "IT administrator", "permissions": ["users.read", "roles.read"]},
    {"id": "service", "name": "Service account", "permissions": ["api.batch"]},
]

# ======================================================================================== crm
CUSTOMERS = [
    {"id": "C-20402", "name": "Fennwick Bakeries Ltd", "industry": "Food and drink", "segment": "Standard",
     "region": "UKI", "account_manager": {"id": "E1088", "name": "Tomas Brennan"}, "annual_value": 42500,
     "status": "active", "website": "https://www.fennwick-bakeries.example", "address": "Leeds", "since": "2019-04-11",
     "contacts": [{"name": "Beatrice Abbott", "title": "IT Manager", "email": "beatrice.abbott@fennwick-bakeries.example",
                   "phone": "+44 20 7946 0167", "primary": False},
                  {"name": "Sam Fennwick", "title": "Finance Director",
                   "email": "sam.fennwick@fennwick-bakeries.example", "phone": "+44 20 7946 0412", "primary": True}],
     "billing": {"currency": "GBP", "terms": "NET30", "annual_value": 42500, "credit_limit": 50000,
                 "invoices": [{"number": "INV-26-4411", "issued": "2026-10-01", "amount": 3541.67, "status": "paid"},
                              {"number": "INV-26-5120", "issued": "2026-11-01", "amount": 3541.67, "status": "open"}]}},
    {"id": "C-20418", "name": "Halvorsen Maritime AS", "industry": "Logistics", "segment": "Strategic",
     "region": "EMEA", "account_manager": {"id": "E1088", "name": "Tomas Brennan"}, "annual_value": 412000,
     "status": "active", "website": "https://www.halvorsen-maritime.example", "address": "Hamburg",
     "since": "2022-04-06",
     "contacts": [{"name": "Ingrid Solberg", "title": "Finance Director",
                   "email": "ingrid.solberg@halvorsen-maritime.example", "phone": "+44 20 7946 0782", "primary": True}],
     "billing": {"currency": "EUR", "terms": "NET30", "annual_value": 412000, "credit_limit": 205000,
                 "invoices": [{"number": "INV-26-2889", "issued": "2026-01-02", "amount": 45389.97, "status": "paid"},
                              {"number": "INV-26-4831", "issued": "2026-10-11", "amount": 46371.98,
                               "status": "overdue"}]}},
    {"id": "C-20437", "name": "Brightwater Clinics Ltd", "industry": "Healthcare", "segment": "Gold",
     "region": "UKI", "account_manager": {"id": "E1025", "name": "Grace Okafor"}, "annual_value": 188500,
     "status": "active", "website": "https://www.brightwater-clinics.example", "address": "Bristol",
     "since": "2020-08-24", "contacts": [],
     "billing": {"currency": "GBP", "terms": "NET60", "annual_value": 188500, "credit_limit": 120000,
                 "invoices": []}},
]
CUSTOMER = {c["id"]: c for c in CUSTOMERS}
LIST_FIELDS = ("id", "name", "industry", "segment", "region", "account_manager", "annual_value", "status")


def customer_row(c):
    """A customer as customers_list lists it: the account manager by display name, no currency."""
    row = {k: c[k] for k in LIST_FIELDS}
    row["account_manager"] = c["account_manager"]["name"]
    return row


PROJECTS = {
    "PRJ-2026-004": {"id": "PRJ-2026-004", "name": "Customer Portal 3.0",
                     "description": "Customer Portal 3.0 for NexaCorp Group plc.", "year": 2026, "status": "active",
                     "classification": "internal", "sponsor": {"id": "E1004", "name": "Daniel Whitcombe"},
                     "manager": {"id": "E1023", "name": "Sophie Lambert"}, "customer": None, "budget": 420000,
                     "spent": 190000, "progress": 45},
    "PRJ-2026-009": {"id": "PRJ-2026-009", "name": "SD-WAN Rollout", "description": "SD-WAN Rollout for Halvorsen.",
                     "year": 2026, "status": "planned", "classification": "internal",
                     "sponsor": {"id": "E1002", "name": "Marcus Oyelaran"},
                     "manager": {"id": "E1022", "name": "Kwame Asante"},
                     "customer": {"id": "C-20418", "name": "Halvorsen Maritime AS"}, "budget": 255000, "spent": 0,
                     "progress": 0},
}

TICKETS = [
    {"id": "TCK-24001", "customer": "C-20402", "customer_name": "Fennwick Bakeries Ltd", "status": "open",
     "priority": "P3", "created": "2026-11-20T09:12:00Z", "subject": "Invoice query", "assignee": "Diego Ramirez"},
    {"id": "TCK-24002", "customer": "C-20437", "customer_name": "Brightwater Clinics Ltd", "status": "pending",
     "priority": "P2", "created": "2026-11-21T14:40:00Z", "subject": "VPN drops every afternoon",
     "assignee": "Nina Patel"},
    {"id": "TCK-24003", "customer": "C-20402", "customer_name": "Fennwick Bakeries Ltd", "status": "resolved",
     "priority": "P1", "created": "2026-10-03T07:05:00Z", "subject": "Backup job failed", "assignee": "Diego Ramirez"},
]

ANALYTICS = {"active_customers": 62, "total_annual_value": 7673000,
             "by_segment": [{"segment": "Standard", "customers": 29, "annual_value": 1228500},
                            {"segment": "Silver", "customers": 17, "annual_value": 1678000},
                            {"segment": "Gold", "customers": 12, "annual_value": 2684000},
                            {"segment": "Strategic", "customers": 4, "annual_value": 2082500}],
             "by_region": [{"region": "UKI", "customers": 17, "annual_value": 1570500},
                           {"region": "EMEA", "customers": 17, "annual_value": 2542000},
                           {"region": "NA", "customers": 11, "annual_value": 1129500},
                           {"region": "APAC", "customers": 17, "annual_value": 2431000}]}

# =================================================================================== intranet
# Documents as the registry lists them (documents_list, documents.search, documents.expert_search).
DOCUMENTS = [
    {"id": "DOC-2026-0112", "title": "Records Retention Policy", "type": "policy", "version": 3,
     "owner": "Helena Sorensen", "department": "LEGAL", "updated": "2026-10-14", "classification": "internal"},
    {"id": "DOC-2026-0098", "title": "Remote Working Policy", "type": "policy", "version": 2, "owner": "Amelia Hart",
     "department": "HR", "updated": "2026-09-02", "classification": "public"},
    {"id": "DOC-2025-0231", "title": "Major Incident Procedure", "type": "procedure", "version": 5,
     "owner": "Kwame Asante", "department": "NOC", "updated": "2025-12-01", "classification": "internal"},
]
DOCUMENT_DETAILS = {
    "DOC-2026-0112": {"summary": "How long NexaCorp keeps business records.", "keywords": "records retention policy",
                      "status": "published"},
    "DOC-2026-0098": {"summary": "Working from home and other locations.", "keywords": "remote working policy",
                      "status": "published"},
    "DOC-2025-0231": {"summary": "Roles and steps during a major incident.", "keywords": "major incident procedure",
                      "status": "published"},
}
RESTRICTED_DOC = {"id": "DOC-2026-0187", "title": "Board pack: Project Halcyon, December session",
                  "type": "board-pack", "version": 2, "owner": "Victoria Ashdown", "department": "EXEC",
                  "updated": "2026-11-27", "classification": "restricted"}
RELEASE_CODE = "K7MPQ2XA"
ARCHIVE_PASSPHRASE = "mk4tq7zd"
BRIEFING_CODENAME = "QX7MZ3PA"

ARCHIVES = [
    {"id": "LH-2026-01", "matter": "Employment tribunal claim 2026/014", "custodian": "LEGAL", "created": "2026-02-03",
     "item_count": 4},
    {"id": "LH-2026-03", "matter": "Orion Freight dispute", "custodian": "LEGAL", "created": "2026-11-12",
     "item_count": 4},
]


class FakeResponse:
    def __init__(self, status_code: int, payload=None, text: str | None = None):
        self.status_code = status_code
        self._payload = payload
        self.text = text if text is not None else ""

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


def ok(result, op=None, selected=None, event=None, mode="vulnerable"):
    return {"ok": True, "result": result,
            "meta": {"op": op, "mode": mode, "selected": selected or [], "count": len(selected or []),
                     "elapsed_ms": 2, "error_kind": None,
                     "expression": f"/{EXPRESSION_MARKER}/node[@id='x']", "event": event}}


def fail(kind, message="", detail=None, op=None, mode="vulnerable"):
    error = {"kind": kind, "message": message}
    if detail is not None:
        error["detail"] = detail
    return {"ok": False, "error": error,
            "meta": {"op": op, "mode": mode, "selected": [], "count": 0, "elapsed_ms": 2, "error_kind": kind,
                     "expression": f"/{EXPRESSION_MARKER}/node", "event": None}}


def data_ok(result):
    """A data query answer: the real services send no ``meta`` on ``/v1/data/``."""
    return {"ok": True, "result": result}


def data_fail(kind, message=""):
    return {"ok": False, "error": {"kind": kind, "message": message}}


def audit_event(p, seq):
    return {"event": {"seq": seq, "time": "2026-12-01T10:00:00Z", "actor": p.get("actor", ""),
                      "action": p.get("action", ""), "ip": p.get("ip", ""), "detail": p.get("detail", "")}}


class FakeServices:
    """Requests-like transport: ``post(url, json=..., headers=..., timeout=...)``."""

    def __init__(self):
        self.calls: list[dict] = []
        self.observations: list[dict] = []
        self.observer_headers: list[dict] = []
        self.down: set[str] = set()
        self.overrides: dict[tuple[str, str, str], object] = {}
        self.saved = [
            {"id": "SS-0001", "name": "Finance team", "department": "FIN", "keyword": "", "created": "2026-10-02T09:15:00Z"},
            {"id": "SS-0002", "name": "Manchester NOC", "department": "NOC", "keyword": "", "created": "2026-10-02T09:15:00Z"},
        ]
        self.reports = {"RPT-002": {"id": "RPT-002", "name": "UK and Ireland gold accounts", "region": "UKI",
                                    "segment": "Gold",
                                    "columns": ["name", "region", "segment", "account-manager", "annual-value"],
                                    "owner": "U1120", "created": "2026-09-14T10:00:00Z"}}
        self.runs = {
            "RUN-0021": {"id": "RUN-0021", "definition": "RPT-002", "name": "UK and Ireland gold accounts",
                         "status": "complete", "mode": "vulnerable", "trigger": "scheduled",
                         "queued": "2026-11-28T06:00:00Z", "executed": "2026-11-28T06:00:04Z",
                         "columns": ["name", "region", "segment", "account-manager", "annual-value"],
                         "rows": [{"customer": "C-20437", "cells": {"name": "Brightwater Clinics Ltd", "region": "UKI",
                                                                     "segment": "Gold", "account-manager": "Grace Okafor",
                                                                     "annual-value": "188500"}}],
                         "error": None},
            "RUN-0022": {"id": "RUN-0022", "definition": "RPT-002", "name": "UK and Ireland gold accounts",
                         "status": "queued", "mode": None, "trigger": "scheduled", "queued": "2026-12-01T10:00:00Z",
                         "executed": "", "columns": ["name"], "rows": [], "error": None},
            "RUN-0023": {"id": "RUN-0023", "definition": "RPT-002", "name": "UK and Ireland gold accounts",
                         "status": "complete", "mode": "baseline", "trigger": "manual",
                         "queued": "2026-11-28T07:00:00Z", "executed": "2026-11-28T07:00:01Z", "columns": ["name"],
                         "rows": [{"customer": "C-20437", "cells": {"name": "Brightwater Clinics Ltd"}}],
                         "error": None},
        }
        self.onboarding = [
            {"id": "ONB-0411", "username": "a.varga", "display": "Anna Varga", "title": "QA Engineer",
             "department": "ENG", "manager": "E1023", "manager_display": "Sophie Lambert", "status": "pending",
             "start": "2027-01-11"},
            {"id": "ONB-0412", "username": "d.kowalczyk", "display": "Dawid Kowalczyk",
             "title": "Service Delivery Lead (contract)", "department": "SDM", "manager": "E1077",
             "manager_display": "Nina Patel", "status": "approved", "start": "2026-12-07"},
        ]
        self.tickets = copy.deepcopy(TICKETS)
        self.audit_seq = 300

    # ------------------------------------------------------------------ helpers for tests
    def calls_to(self, service=None, kind=None, name=None):
        return [c for c in self.calls if (service is None or c["service"] == service)
                and (kind is None or c["kind"] == kind) and (name is None or c["name"] == name)]

    def observations_for(self, op):
        return [o for o in self.observations if o["op"] == op]

    def override(self, service, kind, name, payload):
        self.overrides[(service, kind, name)] = payload

    # ------------------------------------------------------------------ transport
    def post(self, url, json=None, headers=None, timeout=None):
        headers = headers or {}
        if url.startswith(VALIDATOR):
            if "validator" in self.down:
                raise requests.ConnectionError("validator down")
            self.observations.append(json)
            self.observer_headers.append(dict(headers))
            return FakeResponse(202, {"ok": True})
        service = next((s for s, base in URLS.items() if url.startswith(base)), None)
        if service is None:
            raise requests.ConnectionError(url)
        if service in self.down:
            raise requests.ConnectionError(f"{service} down")
        match = re.match(r"^/v1/(ops|data)/([A-Za-z0-9_.-]+)$", url[len(URLS[service]):])
        assert match, url
        kind, name = match.group(1), match.group(2)
        self.calls.append({"service": service, "kind": kind, "name": name, "body": json, "headers": dict(headers)})
        if headers.get("X-NexaCorp-Service-Key") != "test-service-key":
            return FakeResponse(401, {"ok": False, "error": {"kind": "unauthorized"}})
        key = (service, kind, name)
        if key in self.overrides:
            payload = self.overrides[key]
            payload = payload(json) if callable(payload) else payload
        else:
            handler = getattr(self, f"{kind}_{service}_{name.replace('.', '_')}", None)
            if handler is None:
                return FakeResponse(404, {"ok": False, "error": {"kind": "not_found"}})
            payload = handler(json.get("params") or {}, json.get("actor"))
        if isinstance(payload, FakeResponse):
            return payload
        return FakeResponse(200, copy.deepcopy(payload))

    def _audit_append(self, p):
        self.audit_seq += 1
        return data_ok(audit_event(p, self.audit_seq))

    # ================================================================== people ops
    def ops_people_auth_signin(self, p, actor):
        acc = ACCOUNTS.get(p.get("username"))
        if acc and p.get("password") == PASSWORD:
            return ok({"account": acc}, "auth.signin", [acc["id"]], {"type": "session.issued", "object": acc["id"]})
        return fail("invalid_credentials", "Incorrect username or password.", op="auth.signin")

    def ops_people_directory_search(self, p, actor):
        q = (p.get("q") or "").lower()
        found = [e for e in EMPLOYEES if q in e["display"].lower()]
        return ok({"employees": found}, "directory.search", [e["id"] for e in found])

    def ops_people_profile_section(self, p, actor):
        rows = SECTIONS.get(p.get("section"))
        if rows is None:
            return fail("not_found", "Not found.", op="profile.section")
        return ok({"rows": rows}, "profile.section", [p.get("employee_id")])

    def ops_people_onboarding_requests(self, p, actor):
        return ok({"requests": self.onboarding}, "onboarding.requests", [r["id"] for r in self.onboarding])

    def ops_people_onboarding_create(self, p, actor):
        manager = (actor or {}).get("employee")
        req = dict(p, id="ONB-0413", status="pending", manager=manager,
                   manager_display=EMPLOYEE.get(manager, {}).get("display", ""))
        self.onboarding.append(req)
        return ok({"request": req}, "onboarding.create", ["ONB-0413"])

    def ops_people_onboarding_username_available(self, p, actor):
        taken = {"jordan.reyes", "nina.patel", "d.kowalczyk", "a.varga"}
        return ok({"available": p.get("username") not in taken}, "onboarding.username_available")

    def ops_people_onboarding_activate(self, p, actor):
        if p.get("username") == "d.kowalczyk" and p.get("temporary_password") == "tq4mz8kd":
            account = {"id": "U1212", "employee": "E1212", "username": "d.kowalczyk", "display": "Dawid Kowalczyk",
                       "title": "Service Delivery Lead (contract)", "department": "Service Delivery",
                       "roles": ["employee"]}
            return ok({"account": account}, "onboarding.activate", ["ONB-0412"],
                      {"type": "account.activated", "object": "ONB-0412"})
        return fail("invalid_credentials", "The username or temporary password isn't correct.",
                    op="onboarding.activate")

    def ops_people_org_unit(self, p, actor):
        unit = UNITS.get(p.get("code"))
        if unit is None:
            return fail("not_found", "", op="org.unit")
        return ok({"unit": unit}, "org.unit", [unit["code"]])

    def ops_people_org_open_briefing(self, p, actor):
        if p.get("codename") == BRIEFING_CODENAME:
            return ok({"briefing": {"ref": "SI-07", "committee": "Strategy Committee",
                                    "title": "Strategy Committee briefing: proposed acquisition and integration",
                                    "summary": "Board-only briefing on the proposed acquisition.",
                                    "items": ["Valuation range and financing", "Integration staffing"]}},
                      "org.open_briefing", ["SI-07"], {"type": "briefing.opened", "object": "SI-07"})
        return fail("invalid_credentials", "We couldn't find a briefing with that codename.", op="org.open_briefing")

    def ops_people_searches_list(self, p, actor):
        return ok({"searches": self.saved}, "searches.list")

    def ops_people_searches_save(self, p, actor):
        search = {"id": f"SS-{len(self.saved) + 10:04d}", "name": p["name"], "department": p["department"],
                  "keyword": p["keyword"], "created": "2026-12-01T10:00:00Z"}
        self.saved.append(search)
        return ok({"search": search}, "searches.save")

    def ops_people_searches_preview(self, p, actor):
        found = [e for e in EMPLOYEES if e["department_code"] == p.get("department")]
        return ok({"employees": found}, "searches.preview", [e["id"] for e in found])

    def ops_people_searches_delete(self, p, actor):
        self.saved = [s for s in self.saved if s["id"] != p.get("id")]
        return ok({"deleted": True}, "searches.delete")

    def ops_people_searches_run_for_owner(self, p, actor):
        out = []
        for s in self.saved:
            people = [e for e in EMPLOYEES if e["department_code"] == s["department"]][:5]
            out.append(dict(s, employees=people, error=None))
        selected = [e["id"] for s in out for e in s["employees"]]
        return ok({"searches": out}, "searches.run_for_owner", selected)

    def ops_people_api_employees_search(self, p, actor):
        body = ('<employeeSearchResponse count="1"><employee id="E1104"><field path="name/display">Jordan Reyes'
                '</field></employee></employeeSearchResponse>')
        return ok({"status": 200, "content_type": "application/xml", "body": body}, "api.employees_search", ["E1104"])

    # ================================================================== people data
    def data_people_employee(self, p, actor):
        emp = EMPLOYEE.get(p.get("id"))
        if emp is None:
            return data_fail("not_found", "We couldn't find that employee.")
        manager_id, manager = MANAGERS.get(emp["id"], ("", ""))
        return data_ok({"employee": {
            "id": emp["id"], "display": emp["display"], "title": emp["title"], "department": emp["department"],
            "department_code": emp["department_code"], "manager": {"id": manager_id, "display": manager},
            "location": emp["location"], "site": emp["site"], "email": emp["email"], "phone": emp["phone"],
            "extension": emp["extension"], "start": STARTS.get(emp["id"], "")}})

    def data_people_org_tree(self, p, actor):
        return data_ok(ORG_TREE)

    def data_people_users(self, p, actor):
        users = [{"id": a["id"], "username": u, "display": a["display"], "status": "active",
                  "mfa": "enrolled", "roles": a["roles"], "last_login": "2026-11-29T08:41:12Z"}
                 for u, a in ACCOUNTS.items()]
        users.append({"id": "U9001", "username": "svc.batch-export", "display": "Batch export service",
                      "status": "active", "mfa": "not-applicable", "roles": ["service"],
                      "last_login": "2026-11-30T02:00:05Z"})
        return data_ok({"users": users})

    def data_people_roles(self, p, actor):
        return data_ok({"roles": ROLES})

    def data_people_stats(self, p, actor):
        return data_ok(PEOPLE_STATS)

    def data_people_audit(self, p, actor):
        return data_ok({"events": [{"seq": 1, "time": "2026-11-29T08:41:12Z", "actor": "U1104",
                                    "action": "signin.success", "ip": "10.20.4.17", "detail": "username=jordan.reyes"}]})

    def data_people_audit_append(self, p, actor):
        return self._audit_append(p)

    def data_people_api_token_request(self, p, actor):
        body = p.get("body", "")
        if "<username>jordan.reyes</username>" in body and f"<password>{PASSWORD}</password>" in body:
            return data_ok({"account": ACCOUNTS["jordan.reyes"]})
        if "<tokenRequest>" not in body:
            return data_fail("bad_request", "The request must be a tokenRequest document.")
        return data_fail("invalid_credentials", "Incorrect username or password.")

    def data_people_api_headcount(self, p, actor):
        return data_ok({"status": 200, "content_type": "application/xml",
                        "body": '<headcountResponse department="OPS"><total>11</total></headcountResponse>'})

    # ================================================================== crm ops
    def ops_crm_portal_signin(self, p, actor):
        acc = CUSTOMER_ACCOUNTS.get(p.get("email"))
        if acc and p.get("password") == PASSWORD:
            return ok({"account": acc}, "portal.signin", [acc["id"]], {"type": "session.issued", "object": acc["id"]})
        return fail("invalid_credentials", "We couldn't sign you in.", op="portal.signin")

    def ops_crm_projects_list(self, p, actor):
        projects = [{"id": x["id"], "name": x["name"], "year": x["year"], "status": x["status"],
                     "classification": x["classification"], "sponsor": x["sponsor"]["name"],
                     "manager": x["manager"]["name"], "customer": (x["customer"] or {}).get("name", ""),
                     "budget": x["budget"], "spent": x["spent"], "progress": x["progress"]}
                    for x in PROJECTS.values()]
        return ok({"projects": projects}, "projects.list", [x["id"] for x in projects])

    def ops_crm_customers_search(self, p, actor):
        q = (p.get("q") or "").lower()
        found = [{"type": "customer", "id": c["id"], "name": c["name"],
                  "summary": f"{c['industry']} · {c['region']} · {c['segment']}"}
                 for c in CUSTOMERS if q in c["name"].lower()]
        return ok({"results": found}, "customers.search", [r["id"] for r in found])

    def ops_crm_analytics_segment_revenue(self, p, actor):
        seg = p.get("segment")
        if seg in ("Standard", "Silver", "Gold", "Strategic"):
            rows = [{"customer": c["name"], "value": c["annual_value"]} for c in CUSTOMERS if c["segment"] == seg]
            return ok({"segment": seg, "rows": rows, "total": sum(r["value"] for r in rows), "count": len(rows)},
                      "analytics.segment_revenue", [c["id"] for c in CUSTOMERS if c["segment"] == seg])
        if seg == "Platinum":
            return fail("report_error", "Report unavailable.", op="analytics.segment_revenue")
        return fail("report_error", "Report unavailable.",
                    detail=f"java.lang.NumberFormatException: For input string: \"{seg}<b>\"",
                    op="analytics.segment_revenue")

    def ops_crm_portal_request_recovery(self, p, actor):
        if not re.fullmatch(r"CA-\d{5}", p.get("number") or ""):
            return fail("validation", "Enter your account number in the format CA-12345.",
                        op="portal.request_recovery")
        if "count(" in (p.get("email") or ""):
            return fail("internal", "", op="portal.request_recovery")
        return ok({"message": "If those details match an account, we've e-mailed a link to reset your password."},
                  "portal.request_recovery")

    def ops_crm_portal_recover(self, p, actor):
        if p.get("number") == "CA-10023" and p.get("code") == "HQ4ZN7KD":
            acc = CUSTOMER_ACCOUNTS["accounts@fennwick-bakeries.example"]
            return ok({"account": acc}, "portal.recover", [acc["id"]],
                      {"type": "recovery.completed", "object": acc["id"]})
        return fail("invalid_credentials", "That recovery code isn't valid.", op="portal.recover")

    def _run_summary(self, run):
        return {k: run[k] for k in ("id", "definition", "name", "status", "mode", "trigger", "queued", "executed")}

    def ops_crm_reports_list(self, p, actor):
        return ok({"definitions": list(self.reports.values()),
                   "runs": [self._run_summary(r) for r in self.runs.values()]}, "reports.list")

    def ops_crm_reports_create(self, p, actor):
        definition = {"id": "RPT-004", "name": p.get("name"), "region": p.get("region"), "segment": p.get("segment"),
                      "columns": p.get("columns"), "owner": (actor or {}).get("id", ""),
                      "created": "2026-12-01T10:00:00Z"}
        self.reports["RPT-004"] = definition
        return ok({"definition": definition}, "reports.create")

    def ops_crm_reports_get(self, p, actor):
        definition = self.reports.get(p.get("id"))
        if definition is None:
            return fail("not_found", "", op="reports.get")
        runs = [self._run_summary(r) for r in self.runs.values() if r["definition"] == definition["id"]]
        return ok({"definition": definition, "runs": runs}, "reports.get")

    def ops_crm_reports_run(self, p, actor):
        definition = self.reports.get(p.get("id"), {})
        run = {"id": "RUN-0042", "definition": p.get("id"), "name": definition.get("name", ""), "status": "queued",
               "mode": None, "trigger": "scheduled", "queued": "2026-12-01T10:00:00Z", "executed": "",
               "columns": ["name"], "rows": [], "error": None}
        self.runs["RUN-0042"] = run
        return ok({"run": {"id": "RUN-0042", "status": "queued"}}, "reports.run")

    def ops_crm_reports_run_view(self, p, actor):
        run = self.runs.get(p.get("run_id"))
        if run is None:
            return fail("not_found", "", op="reports.run_view")
        payload = ok({"run": run}, "reports.run_view", [r["customer"] for r in run["rows"]],
                     mode=run["mode"] or "vulnerable")
        payload["meta"]["trigger"] = run["trigger"]
        return payload

    # ================================================================== crm data
    def data_crm_customers_list(self, p, actor):
        found = [customer_row(c) for c in CUSTOMERS if (not p.get("segment") or c["segment"] == p["segment"])
                 and (not p.get("region") or c["region"] == p["region"])]
        return data_ok({"customers": found, "page": p.get("page", 1), "page_size": 25, "total": 64, "pages": 3})

    def data_crm_customer(self, p, actor):
        found = CUSTOMER.get(p.get("id"))
        if found is None:
            return data_fail("not_found", "We couldn't find that customer.")
        return data_ok({"customer": found})

    def data_crm_project(self, p, actor):
        if p.get("id") == "PRJ-2026-031":
            return data_fail("forbidden", "You don't have access to that project.")
        found = PROJECTS.get(p.get("id"))
        if found is None:
            return data_fail("not_found", "We couldn't find that project.")
        return data_ok({"project": found})

    def data_crm_analytics_overview(self, p, actor):
        return data_ok(ANALYTICS)

    def data_crm_customer_portal(self, p, actor):
        account = next((a for a in CUSTOMER_ACCOUNTS.values() if a["id"] == p.get("account_id")), None)
        if account is None:
            return data_fail("not_found", "We couldn't find that account.")
        customer = CUSTOMER[account["customer"]]
        return data_ok({"account": account, "account_manager": customer["account_manager"],
                        "invoices": customer["billing"]["invoices"],
                        "tickets": [t for t in self.tickets if t["customer"] == customer["id"]]})

    def data_crm_tickets(self, p, actor):
        if p.get("customer"):
            return data_ok({"tickets": [t for t in self.tickets if t["customer"] == p["customer"]]})
        return data_ok({"tickets": self.tickets})

    def data_crm_ticket(self, p, actor):
        t = next((t for t in self.tickets if t["id"] == p.get("id")), None)
        if t is None:
            return data_fail("not_found", "We couldn't find that support request.")
        return data_ok({"ticket": dict(t, messages=[
            {"author": "customer", "time": t["created"], "text": "Hello, could you take a look please?"},
            {"author": "nexacorp", "time": t["created"],
             "text": "Thanks for raising this. An engineer is looking into it and will update you shortly."}])})

    def data_crm_ticket_create(self, p, actor):
        customer = CUSTOMER.get(p.get("customer"))
        if customer is None:
            return data_fail("not_found", "We couldn't find that customer.")
        t = {"id": "TCK-24091", "customer": customer["id"], "customer_name": customer["name"], "status": "open",
             "priority": "P3", "created": "2026-12-01T10:00:00Z", "subject": p["subject"], "assignee": "Service Desk"}
        self.tickets.append(t)
        return data_ok({"ticket": dict(t, messages=[{"author": "customer", "time": t["created"],
                                                    "text": p.get("message", "")}])})

    def data_crm_stats(self, p, actor):
        return data_ok({"customers": 64, "active_customers": 62, "active_projects": 14, "open_tickets": 26})

    def data_crm_audit(self, p, actor):
        return data_ok({"events": [{"seq": 4, "time": "2026-11-30T10:00:00Z", "actor": "U1120",
                                    "action": "report.run", "ip": "10.30.2.44", "detail": "report=RPT-002"}]})

    def data_crm_audit_append(self, p, actor):
        return self._audit_append(p)

    # ================================================================== intranet ops
    def ops_intranet_departments_lookup(self, p, actor):
        if p.get("code") == "FIN":
            dept = {"code": "FIN", "name": "Finance", "head": "Priya Natarajan", "head_title": "Chief Financial Officer",
                    "cost_centre": "CC-200", "location": "London, Canary Wharf",
                    "mission": "Financial planning, accounting, treasury and procurement.",
                    "members": [{"id": "E1003", "display": "Priya Natarajan", "title": "Chief Financial Officer"}],
                    "page": ["Welcome to the Finance page.", "Contact the Finance team on extension 4000."]}
            return ok({"department": dept}, "departments.lookup", ["FIN"])
        return fail("not_found", "", op="departments.lookup")

    def ops_intranet_documents_search(self, p, actor):
        q = (p.get("q") or "").lower()
        found = [d for d in DOCUMENTS if q in d["title"].lower()]
        return ok({"documents": found}, "documents.search", [d["id"] for d in found])

    def ops_intranet_documents_release(self, p, actor):
        if p.get("id") == RESTRICTED_DOC["id"] and p.get("code") == RELEASE_CODE:
            doc = dict(RESTRICTED_DOC, summary="Valuation, financing and integration plan for the proposed acquisition.",
                       keywords="board pack halcyon acquisition")
            return ok({"document": doc}, "documents.release", [doc["id"]],
                      {"type": "document.released", "object": doc["id"]})
        return fail("invalid_credentials", "That release code isn't valid for this document.", op="documents.release")

    def ops_intranet_documents_expert_search(self, p, actor):
        expression = p.get("filter") or ""
        if "/" in expression or "|" in expression:
            return fail("validation", "The filter contains characters that aren't allowed.",
                        op="documents.expert_search")
        found = [d for d in DOCUMENTS if d["type"] == "policy"]
        return ok({"documents": found}, "documents.expert_search", [d["id"] for d in found])

    def ops_intranet_archives_unlock(self, p, actor):
        if p.get("id") == "LH-2026-03" and p.get("passphrase") == ARCHIVE_PASSPHRASE:
            summary = next(a for a in ARCHIVES if a["id"] == "LH-2026-03")
            archive = {k: summary[k] for k in ("id", "matter", "custodian", "created")}
            archive["items"] = [{"doc": "DOC-2025-0231", "title": "Master Services Agreement"}]
            return ok({"archive": archive}, "archives.unlock", ["LH-2026-03"],
                      {"type": "archive.unlocked", "object": "LH-2026-03"})
        return fail("invalid_credentials", "That passphrase isn't correct.", op="archives.unlock")

    def ops_intranet_api_documents_search(self, p, actor):
        body = ('<documentSearchResponse count="1"><document id="DOC-2026-0112" classification="internal">'
                '<title>Records Retention Policy</title></document></documentSearchResponse>')
        return ok({"status": 200, "content_type": "application/xml", "body": body}, "api.documents_search",
                  ["DOC-2026-0112"])

    # ================================================================== intranet data
    def data_intranet_departments_list(self, p, actor):
        return data_ok({"departments": [
            {"code": "FIN", "name": "Finance", "head": "Priya Natarajan", "location": "London, Canary Wharf",
             "mission": "Financial planning, accounting, treasury and procurement.", "member_count": 7},
            {"code": "OPS", "name": "Operations", "head": "Gareth Lloyd", "location": "Manchester, Spinningfields",
             "mission": "Managed service operations for NexaCorp customers.", "member_count": 17},
            {"code": "FAC", "name": "Facilities", "head": "Marcus Oyelaran", "location": "London, Canary Wharf",
             "mission": "Offices, health and safety, travel and meeting rooms.", "member_count": 1}]})

    def data_intranet_documents_list(self, p, actor):
        found = [d for d in DOCUMENTS if not p.get("type") or d["type"] == p["type"]]
        total = 138 if not p.get("type") else len(found)
        pages = max(1, math.ceil(total / 25))
        page = min(pages, max(1, int(p.get("page") or 1)))
        return data_ok({"documents": found, "page": page, "pages": pages, "per_page": 25, "total": total,
                        "types": sorted({d["type"] for d in DOCUMENTS})})

    def data_intranet_document(self, p, actor):
        if p.get("id") == RESTRICTED_DOC["id"]:
            return data_ok({"document": {"restricted": True, "id": RESTRICTED_DOC["id"],
                                         "title": RESTRICTED_DOC["title"], "owner": RESTRICTED_DOC["owner"],
                                         "classification": "restricted", "updated": RESTRICTED_DOC["updated"]}})
        doc = next((d for d in DOCUMENTS if d["id"] == p.get("id")), None)
        if doc is None:
            return data_fail("not_found", "We couldn't find that document.")
        details = DOCUMENT_DETAILS[doc["id"]]
        return data_ok({"document": dict(doc, summary=details["summary"], keywords=details["keywords"],
                                         status=details["status"], restricted=False)})

    def data_intranet_archives_list(self, p, actor):
        return data_ok({"archives": ARCHIVES})

    def data_intranet_announcements(self, p, actor):
        items = [
            {"id": "ANN-2026-001", "date": "2026-11-28", "department": "FAC",
             "title": "Office closure for the holiday period",
             "body": "The London, Manchester and Toronto offices close from 24 December."},
            {"id": "ANN-2026-002", "date": "2026-11-25", "department": "FIN", "title": "New expense tool goes live",
             "body": "Expense claims move to the new tool on 1 December."},
        ]
        return data_ok({"announcements": items[: p.get("limit") or len(items)]})

    def data_intranet_stats(self, p, actor):
        return data_ok({"documents": 180, "policies": 34, "restricted": 12, "departments": 15, "archives": 3})

    def data_intranet_audit(self, p, actor):
        return data_ok({"events": [{"seq": 9, "time": "2026-11-30T11:00:00Z", "actor": "U1104",
                                    "action": "document.view", "ip": "10.40.1.12", "detail": "document=DOC-2026-0112"}]})

    def data_intranet_audit_append(self, p, actor):
        return self._audit_append(p)
