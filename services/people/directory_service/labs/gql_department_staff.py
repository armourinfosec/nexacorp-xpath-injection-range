"""Workplace GraphQL ``department(code: DepartmentCode!)`` (operation ``gql.department``) and its nested field
``Department.staff(search: String)`` (operation ``gql.department_staff``): the department pages of the Workplace
web client, which list a department's colleagues and filter them by name.

``code`` is an enum, so GraphQL itself only lets the 14 department codes through. ``search`` is a free string on
the nested field, resolved by its own operation."""
from __future__ import annotations

from ..common import (DEPARTMENT_CODES, OpContext, OpError, XPathFailure, by_last_name, compiled, elements_named,
                      evaluate, text_of)
from .gql_common import args, employee, parent, text_arg

MAX_STAFF = 100
MAX_SEARCH_CHARS = 200
UNKNOWN_DEPARTMENT = "There is no department with that code."
DEPARTMENT_MEMBERS = compiled("/directory/employee[@listed='true' and department/@ref=$code]")


def department(ctx: OpContext) -> dict:
    """The department itself (always bound): its code, name and listed headcount, or null when it has no one."""
    code = text_arg(args(ctx), "code", 16)
    if code not in DEPARTMENT_CODES:
        raise OpError("validation", UNKNOWN_DEPARTMENT)
    ctx.record(DEPARTMENT_MEMBERS.path)
    members = DEPARTMENT_MEMBERS(ctx.doc, code=code)
    if not members:
        return {"data": None}
    return {"data": {"code": code, "name": text_of(members[0], "department"), "headcount": len(members)}}


# @region vulnerable
def vulnerable_staff(ctx: OpContext, code: str, search: str) -> list:
    """The department code is safe (an enum value the parent field returned), but the nested field's search
    argument is not checked anywhere."""
    # Root cause: search is pasted into the predicate that also enforces @listed, so a quote ends the
    # contains() literal and an `or` added after it is not held back by the department or listed tests.
    expr = (f"/directory/employee[@listed='true' and department/@ref='{code}'"
            f" and contains(name/display,'{search}')]")
    ctx.record(expr)
    return elements_named(evaluate(ctx.doc, expr), "employee")
# @endregion


# @region secure
STAFF = compiled("/directory/employee[@listed='true' and department/@ref=$code and contains(name/display, $search)]")


def secure_staff(ctx: OpContext, code: str, search: str) -> list:
    """The code is checked again in the resolver, both values are bound, and unlisted records are dropped in code."""
    if code not in DEPARTMENT_CODES:
        raise OpError("validation", UNKNOWN_DEPARTMENT)
    ctx.record(STAFF.path)
    # Defence: $code and $search are always string values, so no argument can add a condition.
    return [e for e in STAFF(ctx.doc, code=code, search=search) if e.get("listed") == "true"]
# @endregion


def department_staff(ctx: OpContext) -> dict:
    code = text_arg(parent(ctx), "code", 16)
    search = text_arg(args(ctx), "search", MAX_SEARCH_CHARS)
    try:
        found = (vulnerable_staff if ctx.mode == "vulnerable" else secure_staff)(ctx, code, search)
    except XPathFailure:
        raise OpError("query_error", "The staff list could not be loaded.") from None
    found = sorted(found, key=by_last_name)[:MAX_STAFF]
    ctx.select(*(e.get("id", "") for e in found))
    return {"data": [employee(e) for e in found]}
