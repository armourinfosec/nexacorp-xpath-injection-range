"""HRDirectory ``UpdateDirectoryProfile`` (operation ``soap.hr_update_profile``) and ``GetMyTeam`` (operation
``soap.hr_get_my_team``): an employee saves the team filter of their directory profile, and "My team" lists the
listed colleagues of their department whose title contains it.

The service has a SOAP 1.1 binding (``text/xml``, SOAPAction header) and a SOAP 1.2 binding
(``application/soap+xml; action=…``) that was added for the payroll gateway."""
from __future__ import annotations

import re

from lxml import etree

from ..common import OpContext, XPathFailure, by_last_name, compiled, elements_named, evaluate, text_of
from ..store import utc_now
from .soap_common import SoapFault, handle, response

TEAM_FILTER = re.compile(r"[A-Za-z ]{0,40}")       # always used with fullmatch()
INVALID_FILTER = "teamFilter may contain letters and spaces only (up to 40)."
MAX_STORED_CHARS = 200


# @region vulnerable
def vulnerable_accepts(req, value: str) -> bool:
    """Root cause (write): the check was written in the SOAP 1.1 handler; the 1.2 binding skips it, and the
    value is stored as it came."""
    return req.version != "1.1" or bool(TEAM_FILTER.fullmatch(value))


def vulnerable_team(ctx: OpContext, department: str, team_filter: str) -> list:
    """Root cause (read): the stored filter is trusted and pasted into "My team" (second-order injection)."""
    expr = (f"/directory/employee[@listed='true' and department/@ref='{department}'"
            f" and contains(title,'{team_filter}')]")
    ctx.record(expr)
    return elements_named(evaluate(ctx.doc, expr), "employee")
# @endregion


# @region secure
TEAM = compiled("/directory/employee[@listed='true' and department/@ref=$dept and contains(title, $filter)]")


def secure_accepts(req, value: str) -> bool:
    """Defence (write): one validator for both bindings."""
    return bool(TEAM_FILTER.fullmatch(value))


def secure_team(ctx: OpContext, department: str, team_filter: str) -> list:
    """Defence (read): the stored value is as untrusted as fresh input: it is bound as $filter."""
    ctx.record(TEAM.path)
    return [e for e in TEAM(ctx.doc, dept=department, filter=team_filter) if e.get("listed") == "true"]
# @endregion


PROFILE = compiled("/directory/profiles/profile[@owner=$owner]")
EMPLOYEE = compiled("/directory/employee[@id=$id]")


def _owner(ctx: OpContext) -> str:
    if not ctx.actor_id:
        raise SoapFault("Client", "Authentication required.", "forbidden")
    return ctx.actor_id


def _profile(ctx: OpContext, owner: str):
    ctx.record(PROFILE.path)
    return next(iter(PROFILE(ctx.doc, owner=owner)), None)


def _update(ctx: OpContext, req) -> dict:
    req.expect("UpdateDirectoryProfile")
    owner = _owner(ctx)
    value = req.field("teamFilter")
    accepts = vulnerable_accepts if ctx.mode == "vulnerable" else secure_accepts
    if len(value) > MAX_STORED_CHARS or not accepts(req, value):
        raise SoapFault("Client", INVALID_FILTER, "validation")
    profile = _profile(ctx, owner)
    if profile is None:
        root = ctx.doc.getroot()
        holder = root.find("profiles")
        if holder is None:
            holder = etree.SubElement(root, "profiles")
        profile = etree.SubElement(holder, "profile", owner=owner)
        etree.SubElement(profile, "team-filter")
    # Stored through DOM calls in both builds: nothing is interpreted at this point.
    profile.set("updated", utc_now())
    profile.find("team-filter").text = value
    ctx.lab.persist()
    return response(req, {"saved": "true", "teamFilter": value})


def _my_team(ctx: OpContext, req) -> dict:
    req.expect("GetMyTeam")
    owner = _owner(ctx)
    employee_id = str((ctx.actor or {}).get("employee") or "")
    employee = next(iter(EMPLOYEE(ctx.doc, id=employee_id)), None) if employee_id else None
    if employee is None or employee.find("department") is None:
        raise SoapFault("Client", "Your directory profile has no department.", "not_found")
    department = employee.find("department").get("ref", "")
    profile = _profile(ctx, owner)
    team_filter = (profile.findtext("team-filter") or "") if profile is not None else ""
    run = vulnerable_team if ctx.mode == "vulnerable" else secure_team
    try:
        members = sorted(run(ctx, department, team_filter), key=by_last_name)
    except XPathFailure:
        raise SoapFault("Server", "Your team could not be loaded.", "query_error") from None
    ctx.select(*(e.get("id", "") for e in members))
    return response(req, {"department": text_of(employee, "department"), "teamFilter": team_filter,
                          "count": len(members), "members": [
                              ("member", {"id": e.get("id", "")}, {
                                  "name": text_of(e, "name/display"), "title": text_of(e, "title"),
                                  "email": text_of(e, "contact/email"), "extension": text_of(e, "contact/extension")})
                              for e in members]})


def update_profile(ctx: OpContext) -> dict:
    return handle(ctx, _update)


def get_my_team(ctx: OpContext) -> dict:
    return handle(ctx, _my_team)
