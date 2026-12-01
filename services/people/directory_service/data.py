"""Baseline reads and audit writes behind the portal's non-lab pages (``/v1/data/<query>``).

These never depend on a lab's mode: every expression is a compiled constant and values are bound.
"""
from __future__ import annotations

import hashlib
import hmac

from lxml import etree

from .common import DEPARTMENT_CODES, EMPLOYEE_ID, OpError, compiled, text_of, xml_safe
from .store import Store, utc_now
from .xmlparser import XMLRejected, parse_untrusted

EMPLOYEE_BY_ID = compiled("/directory/employee[@id=$id]")
LISTED_ACTIVE = compiled("/directory/employee[@listed='true' and @status='active']")
OPEN_REQUESTS = compiled("count(/directory/onboarding/request[@status='pending' or @status='approved'])")
TOP_UNITS = compiled("/organization/unit")
ALL_UNITS = compiled("/organization//unit")
ACCOUNTS = compiled("/identity/accounts/account")
ACTIVE_ACCOUNT = compiled("/identity/accounts/account[username=$u and @status='active']")
ROLES = compiled("/identity/roles/role")
HEADCOUNT = compiled("count(/directory/employee[@listed='true' and @status='active' and department/@ref=$d])")

MAX_AUDIT_EVENTS = 2000
SIGNIN_FAILED = "Incorrect username or password."


def _param(params: dict, name: str) -> str:
    value = params.get(name, "")
    return "" if value is None else str(value)


def _xml(root: etree._Element) -> str:
    return etree.tostring(root, encoding="unicode")


def _error_xml(code: str, message: str) -> str:
    root = etree.Element("error", code=code)
    root.text = message
    return _xml(root)


# ------------------------------------------------------------------------------------------ people
def employee(store: Store, params: dict) -> dict:
    employee_id, viewer = _param(params, "id").strip(), _param(params, "viewer_employee").strip()
    if not EMPLOYEE_ID.fullmatch(employee_id):
        raise OpError("not_found", "We couldn't find that employee.")
    with store.baseline.lock:
        doc = store.baseline["directory"]
        found = EMPLOYEE_BY_ID(doc, id=employee_id)
        emp = found[0] if found else None
        visible = emp is not None and (
            (emp.get("listed") == "true" and emp.get("status") == "active") or employee_id == viewer)
        if not visible:
            raise OpError("not_found", "We couldn't find that employee.")
        manager_id = emp.find("manager").get("ref", "") if emp.find("manager") is not None else ""
        department = emp.find("department")
        location = emp.find("location")
        return {"employee": {
            "id": employee_id,
            "display": text_of(emp, "name/display"),
            "title": text_of(emp, "title"),
            "department": text_of(emp, "department"),
            "department_code": department.get("ref", "") if department is not None else "",
            "manager": {"id": manager_id, "display": text_of(emp, "manager")},
            "location": text_of(emp, "location"),
            "site": location.get("site", "") if location is not None else "",
            "email": text_of(emp, "contact/email"),
            "phone": text_of(emp, "contact/phone"),
            "extension": text_of(emp, "contact/extension"),
            "start": text_of(emp, "employment/start-date"),
        }}


def _unit_tree(node: etree._Element) -> dict:
    head = node.find("head")
    count = text_of(node, "headcount")
    return {
        "code": node.get("code", ""),
        "name": text_of(node, "name"),
        "type": node.get("type", ""),
        "head": {"id": head.get("ref", "") if head is not None else "", "display": text_of(node, "head")},
        "headcount": int(count) if count.isdigit() else 0,
        "children": [_unit_tree(child) for child in node.iterchildren("unit")],
    }


def org_tree(store: Store, params: dict) -> dict:
    with store.baseline.lock:
        return {"units": [_unit_tree(u) for u in TOP_UNITS(store.baseline["organization"])]}


def users(store: Store, params: dict) -> dict:
    with store.baseline.lock:
        rows = [{
            "id": a.get("id", ""),
            "username": text_of(a, "username"),
            "display": text_of(a, "display"),
            "status": a.get("status", ""),
            "mfa": a.get("mfa", ""),
            "roles": [r.get("ref", "") for r in a.iterfind("roles/role")],
            "last_login": text_of(a, "last-login"),
        } for a in ACCOUNTS(store.baseline["identity"])]
    return {"users": rows}


def roles(store: Store, params: dict) -> dict:
    with store.baseline.lock:
        rows = [{"id": r.get("id", ""), "name": text_of(r, "name"),
                 "permissions": [(p.text or "").strip() for p in r.iterfind("permission")]}
                for r in ROLES(store.baseline["identity"])]
    return {"roles": rows}


def stats(store: Store, params: dict) -> dict:
    with store.baseline.lock:
        directory = store.baseline["directory"]
        employees = LISTED_ACTIVE(directory)
        sites: dict[str, dict] = {}
        for emp in employees:
            location = emp.find("location")
            code = location.get("site", "") if location is not None else ""
            entry = sites.setdefault(code, {"code": code, "name": text_of(emp, "location"), "employees": 0})
            entry["employees"] += 1
        return {
            "employees": len(employees),
            "sites": [sites[k] for k in sorted(sites)],
            "departments": len(ALL_UNITS(store.baseline["organization"])),
            "onboarding": int(OPEN_REQUESTS(directory)),
        }


# ------------------------------------------------------------------------------------------ audit
def _event_row(event: etree._Element) -> dict:
    seq = event.get("seq", "0")
    return {"seq": int(seq) if seq.isdigit() else 0, "time": event.get("time", ""), "actor": event.get("actor", ""),
            "action": event.get("action", ""), "ip": event.get("ip", ""), "detail": (event.text or "").strip()}


def audit(store: Store, params: dict) -> dict:
    raw = _param(params, "limit").strip() or "50"
    limit = min(max(int(raw), 1), 200) if raw.isdigit() else 50
    with store.baseline.lock:
        events = [_event_row(e) for e in store.baseline["audit"].getroot().iterfind("event")]
    events.sort(key=lambda e: e["seq"], reverse=True)
    return {"events": events[:limit]}


def audit_append(store: Store, params: dict) -> dict:
    fields = {name: _param(params, name).strip() for name in ("action", "actor", "ip", "detail")}
    if not fields["action"] or len(fields["action"]) > 64:
        raise OpError("validation", "An action of up to 64 characters is required.")
    if any(len(fields[n]) > 64 for n in ("actor", "ip")) or len(fields["detail"]) > 512:
        raise OpError("validation", "That value is too long.")
    if not all(xml_safe(v) for v in fields.values()):
        raise OpError("validation", "That value contains characters that can't be stored.")
    with store.baseline.lock:
        root = store.baseline["audit"].getroot()
        events = list(root.iterfind("event"))
        seqs = [int(e.get("seq")) for e in events if (e.get("seq") or "").isdigit()]
        event = etree.SubElement(root, "event", seq=str(max(seqs, default=0) + 1), time=utc_now(),
                                 actor=fields["actor"], action=fields["action"], ip=fields["ip"])
        event.text = fields["detail"]
        for old in events[:max(0, len(events) + 1 - MAX_AUDIT_EVENTS)]:
            root.remove(old)
        store.baseline.persist_audit()
        return {"event": _event_row(event)}


# ------------------------------------------------------------------------------------------ XML API
def _parse_body(params: dict):
    try:
        return parse_untrusted(_param(params, "body").encode("utf-8"))
    except UnicodeEncodeError:
        raise XMLRejected("The request body is not well-formed XML.") from None


def api_token_request(store: Store, params: dict) -> dict:
    """Token issue for the XML API: verified against the baseline identity export, always safely."""
    try:
        root = _parse_body(params).getroot()
    except XMLRejected as exc:
        raise OpError("bad_request", str(exc)) from None
    if root.tag != "tokenRequest":
        raise OpError("bad_request", "Expected a tokenRequest document.")
    username = (root.findtext("username") or "").strip()
    password = root.findtext("password") or ""
    if not username or not password:
        raise OpError("invalid_credentials", SIGNIN_FAILED)
    with store.baseline.lock:
        found = ACTIVE_ACCOUNT(store.baseline["identity"], u=username)
        account = found[0] if len(found) == 1 else None
        stored = text_of(account, "password-hash") if account is not None else ""
        given = hashlib.sha256(password.encode("utf-8")).hexdigest()
        if not stored or not hmac.compare_digest(stored.encode(), given.encode()):
            raise OpError("invalid_credentials", SIGNIN_FAILED)
        return {"account": {
            "id": account.get("id", ""),
            "username": username,
            "display": text_of(account, "display"),
            "employee": account.get("employee", ""),
            "roles": [r.get("ref", "") for r in account.iterfind("roles/role")],
        }}


def api_headcount(store: Store, params: dict) -> dict:
    def reply(status: int, body: str) -> dict:
        return {"status": status, "content_type": "application/xml", "body": body}

    try:
        root = _parse_body(params).getroot()
    except XMLRejected as exc:
        return reply(400, _error_xml("invalid-request", str(exc)))
    if root.tag != "headcountRequest":
        return reply(400, _error_xml("invalid-request", "Expected a headcountRequest document."))
    department = (root.findtext("department") or "").strip()
    if department not in DEPARTMENT_CODES:
        return reply(404, _error_xml("not-found", "Unknown department."))
    with store.baseline.lock:
        count = int(HEADCOUNT(store.baseline["directory"], d=department))
    return reply(200, _xml(etree.Element("headcountResponse", department=department, headcount=str(count))))


QUERIES = {
    "employee": employee,
    "org_tree": org_tree,
    "users": users,
    "roles": roles,
    "stats": stats,
    "audit": audit,
    "audit_append": audit_append,
    "api_token_request": api_token_request,
    "api_headcount": api_headcount,
}
