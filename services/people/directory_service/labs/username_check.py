"""Onboarding of new starters on ``directory.xml`` (accounts and onboarding requests).

``onboarding.username_available`` is the live check on the request form. Listing, creating and
activating requests always use bound, server-owned expressions.
"""
from __future__ import annotations

import hmac
import re
from datetime import date

from lxml import etree

from ..common import (DEPARTMENT_CODES, OpContext, OpError, XPathFailure, compiled, evaluate, text_of,
                      xml_safe, xpath_boolean)

ACTIVATION_FAILED = "Those details don't match an approved request."
RATE_LIMITED = "Too many attempts. Try again in a few minutes."
MIN_PASSWORD_CHARS = 10


# @region vulnerable
def vulnerable_username_taken(ctx: OpContext, username: str) -> bool:
    """Live username check: the input is pasted into both halves of a boolean() test."""
    # Root cause: a quote ends the literal, so any condition can be or-ed in and true/false leaks it.
    expr = (f"boolean(/directory/accounts/account[username='{username}']"
            f" | /directory/onboarding/request[username='{username}'])")
    ctx.record(expr)
    try:
        return xpath_boolean(evaluate(ctx.doc, expr))
    except XPathFailure:
        return True             # fails closed: an error reads as "taken"
# @endregion


# @region secure
USERNAME_TAKEN = compiled("boolean(/directory/accounts/account[username=$u]"
                          " | /directory/onboarding/request[username=$u])")
USERNAME_FORMAT = re.compile(r"[a-z][a-z0-9.\-]{2,30}")


def secure_username_taken(ctx: OpContext, username: str) -> bool:
    """The username is a bound variable; its format is checked first as a second layer."""
    if not USERNAME_FORMAT.fullmatch(username):
        return True
    ctx.record(USERNAME_TAKEN.path)
    # Defence: $u is always a string value, so no input can add a condition to the test.
    return bool(USERNAME_TAKEN(ctx.doc, u=username))
# @endregion


def username_available(ctx: OpContext) -> dict:
    username = ctx.param("username")
    taken = (vulnerable_username_taken if ctx.mode == "vulnerable" else secure_username_taken)(ctx, username)
    return {"available": not taken}


# ------------------------------------------------------------------------------ requests (always safe)
ALL_REQUESTS = compiled("/directory/onboarding/request")
REQUEST_BY_USERNAME = compiled("/directory/onboarding/request[username=$u]")
EMPLOYEE_BY_ID = compiled("/directory/employee[@id=$id]")
SEES_ALL_REQUESTS = {"hr-director"}
CAN_CREATE = {"manager"}


def _request_row(ctx: OpContext, req: etree._Element) -> dict:
    manager = req.get("manager", "")
    found = EMPLOYEE_BY_ID(ctx.doc, id=manager) if manager else []
    return {
        "id": req.get("id", ""),
        "username": text_of(req, "username"),
        "display": text_of(req, "display"),
        "title": text_of(req, "title"),
        "department": req.get("department", ""),
        "manager": manager,
        "manager_display": text_of(found[0], "name/display") if found else "",
        "status": req.get("status", ""),
        "start": req.get("start", ""),
    }


def _require_manager(ctx: OpContext) -> None:
    if not CAN_CREATE.intersection(ctx.actor_roles):
        raise OpError("forbidden", "Only line managers can manage onboarding requests.")


def list_requests(ctx: OpContext) -> dict:
    _require_manager(ctx)
    ctx.record(ALL_REQUESTS.path)
    requests = ALL_REQUESTS(ctx.doc)
    if not SEES_ALL_REQUESTS.intersection(ctx.actor_roles):
        own = str((ctx.actor or {}).get("employee") or "")
        requests = [r for r in requests if own and r.get("manager") == own]
    ctx.select(*(r.get("id", "") for r in requests))
    return {"requests": [_request_row(ctx, r) for r in requests]}


def _next_id(nodes, prefix: str, first: int) -> str:
    numbers = [int(m.group(1)) for n in nodes if (m := re.fullmatch(re.escape(prefix) + r"(\d+)", n.get("id", "")))]
    in_range = [n for n in numbers if n >= first]
    return f"{prefix}{(max(in_range) + 1) if in_range else first:04d}"


def _valid_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) is not None


def create_request(ctx: OpContext) -> dict:
    _require_manager(ctx)
    display, username = ctx.param("display").strip(), ctx.param("username").strip()
    title, department, start = ctx.param("title").strip(), ctx.param("department").strip(), ctx.param("start").strip()
    if not 1 <= len(display) <= 80 or not xml_safe(display):
        raise OpError("validation", "Enter the new starter's full name (up to 80 characters).")
    if not USERNAME_FORMAT.fullmatch(username):
        raise OpError("validation", "Usernames start with a letter and use 3 to 31 lower-case letters, digits, "
                                    "dots or hyphens.")
    if not 1 <= len(title) <= 80 or not xml_safe(title):
        raise OpError("validation", "Enter a job title (up to 80 characters).")
    if department not in DEPARTMENT_CODES:
        raise OpError("validation", "Choose a department.")
    if not _valid_date(start):
        raise OpError("validation", "Enter the start date as YYYY-MM-DD.")
    if secure_username_taken(ctx, username):
        raise OpError("validation", "That username is already taken.")

    root = ctx.doc.getroot()
    onboarding = root.find("onboarding")
    if onboarding is None:
        onboarding = etree.SubElement(root, "onboarding")
    request_id = _next_id(onboarding.iterfind("request"), "ONB-", 401)
    manager = str((ctx.actor or {}).get("employee") or "")
    req = etree.SubElement(onboarding, "request", id=request_id, status="pending", manager=manager,
                           start=start, department=department)
    for tag, value in (("username", username), ("display", display), ("title", title),
                       ("temporary-password", "")):
        etree.SubElement(req, tag).text = value
    ctx.lab.persist()
    ctx.select(request_id)
    return {"request": _request_row(ctx, req)}


def activate(ctx: OpContext) -> dict:
    username = ctx.param("username").strip()
    temporary = ctx.param("temporary_password").strip()
    new_password = ctx.param("new_password")
    if not username or not temporary:
        raise OpError("validation", "Enter your username and temporary password.")
    if len(new_password) < MIN_PASSWORD_CHARS:
        raise OpError("validation", f"Choose a new password of at least {MIN_PASSWORD_CHARS} characters.")
    if not ctx.store.limiter.allow(ctx.lab.lab_id):
        raise OpError("rate_limited", RATE_LIMITED)

    ctx.record(REQUEST_BY_USERNAME.path)
    found = REQUEST_BY_USERNAME(ctx.doc, u=username)
    req = found[0] if len(found) == 1 else None
    stored = text_of(req, "temporary-password") if req is not None else ""
    matches = hmac.compare_digest(stored.encode(), temporary.encode()) if stored else False
    if req is None or req.get("status") != "approved" or not matches:
        raise OpError("invalid_code", ACTIVATION_FAILED)

    root = ctx.doc.getroot()
    accounts = root.find("accounts")
    if accounts is None:
        accounts = etree.SubElement(root, "accounts")
    account_id = _next_id(accounts.iterfind("account"), "U", 1201)
    account = etree.SubElement(accounts, "account", id=account_id, status="active")
    etree.SubElement(account, "username").text = username
    req.set("status", "activated")
    req.find("temporary-password").text = ""
    ctx.lab.persist()

    request_id = req.get("id", "")
    ctx.select(account_id)
    ctx.event = {"type": "account.activated", "object": request_id}
    return {"account": {"id": account_id, "username": username, "display": text_of(req, "display"),
                        "employee": "", "roles": ["employee"]}}
