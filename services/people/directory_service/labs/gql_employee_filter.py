"""Workplace GraphQL ``employees(filter: JSON)`` (operation ``gql.employees``): the people finder of the Workplace
web client, which sends its filter as a JSON object of directory fields and values, for example
``{"title": "Data Analyst", "location": "Manchester"}``; and ``openBriefing(id, accessPhrase)`` (operation
``gql.open_briefing``), which opens a Board meeting pack with the access phrase sent to board members."""
from __future__ import annotations

import hmac

from ..common import (OpContext, OpError, XPathFailure, by_last_name, compiled, elements_named, evaluate, text_of)
from .gql_common import args, employee, text_arg

MAX_RESULTS = 100
MAX_FILTER_FIELDS = 8
MAX_KEY_CHARS = 256
MAX_VALUE_CHARS = 200
RATE_LIMITED = "Too many attempts. Try again in a few minutes."


def literal(value: str) -> str:
    """A value as an XPath 1.0 string literal: in the quote it does not contain, or concat() of both."""
    if "'" not in value:
        return f"'{value}'"
    if '"' not in value:
        return f'"{value}"'
    return "concat(" + ", \"'\", ".join(f"'{part}'" for part in value.split("'")) + ")"


def _fields(raw) -> list[tuple[str, str]]:
    """The filter object as (field, value) pairs. Values are strings or numbers."""
    if raw is None:
        return []
    if not isinstance(raw, dict):
        raise OpError("validation", "filter must be an object of directory fields and values.")
    if len(raw) > MAX_FILTER_FIELDS:
        raise OpError("validation", f"Filter on at most {MAX_FILTER_FIELDS} fields.")
    fields = []
    for key, value in raw.items():
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise OpError("validation", "Filter values must be strings or numbers.")
        key, value = str(key), str(value)
        if not key.strip() or len(key) > MAX_KEY_CHARS or len(value) > MAX_VALUE_CHARS:
            raise OpError("validation", "A filter field or value is too long.")
        fields.append((key, value))
    return fields


# @region vulnerable
def vulnerable_employees(ctx: OpContext, fields: list[tuple[str, str]]) -> list:
    """Each field of the filter is compared with the directory element of the same name, so new HRIS fields can
    be filtered on without a release."""
    # Root cause: the values are quoted correctly, but the keys are pasted in as element names. A key is an
    # expression of its own: it can hold a whole condition, and results or no results tell whether it was true.
    conditions = ["@listed='true'"] + [f"{key}={literal(value)}" for key, value in fields]
    expr = f"/directory/employee[{' and '.join(conditions)}]"
    ctx.record(expr)
    return elements_named(evaluate(ctx.doc, expr), "employee")
# @endregion


# @region secure
FILTER_FIELDS = ("title", "department", "location")
EMPLOYEES = compiled("/directory/employee[@listed='true' and ($title='' or title=$title)"
                     " and ($department='' or department=$department) and ($location='' or location=$location)]")


def secure_employees(ctx: OpContext, fields: list[tuple[str, str]]) -> list:
    """Keys come from an allowlist of fields and only choose which bound variable is set."""
    values = dict.fromkeys(FILTER_FIELDS, "")
    for key, value in fields:
        if key not in values:
            raise OpError("validation", "Filter on title, department or location.")
        values[key] = value
    ctx.record(EMPLOYEES.path)
    # Defence: the expression is fixed; the values reach it only as $title, $department and $location.
    return [e for e in EMPLOYEES(ctx.doc, **values) if e.get("listed") == "true"]
# @endregion


def employees(ctx: OpContext) -> dict:
    fields = _fields(args(ctx).get("filter"))
    try:
        found = (vulnerable_employees if ctx.mode == "vulnerable" else secure_employees)(ctx, fields)
    except XPathFailure:
        raise OpError("query_error", "The filter could not be applied.") from None
    found = sorted(found, key=by_last_name)[:MAX_RESULTS]
    ctx.select(*(e.get("id", "") for e in found))
    return {"data": [employee(e) for e in found]}


# ------------------------------------------------------------------------------ board packs (always safe)
BRIEFINGS = compiled("/directory/board-briefings/briefing")
EMPLOYEE_BY_ID = compiled("/directory/employee[@id=$id]")


def open_briefing(ctx: OpContext) -> dict:
    if not ctx.actor_id:
        raise OpError("unauthorized", "Sign in to open board papers.")
    values = args(ctx)
    brief_id = text_arg(values, "id", 32).strip()
    phrase = text_arg(values, "accessPhrase", 64).strip()
    if not brief_id or not phrase:
        raise OpError("validation", "Enter the briefing and its access phrase.")
    if not ctx.store.limiter.allow(ctx.lab.lab_id):
        raise OpError("rate_limited", RATE_LIMITED)
    ctx.record(BRIEFINGS.path)
    brief = next((b for b in BRIEFINGS(ctx.doc) if b.get("id") == brief_id), None)
    stored = (brief.get("access-phrase") or "") if brief is not None else ""
    if brief is None or not stored or not hmac.compare_digest(stored.encode(), phrase.encode()):
        raise OpError("invalid_code", "That access phrase doesn't open this briefing.")
    sponsor = brief.find("sponsor")
    found = EMPLOYEE_BY_ID(ctx.doc, id=sponsor.get("ref", "")) if sponsor is not None else []
    ctx.select(brief_id)
    ctx.event = {"type": "briefing.opened", "object": brief_id}
    return {"data": {"id": brief_id, "title": text_of(brief, "title"), "meetingDate": brief.get("meeting", ""),
                     "sponsor": text_of(found[0], "name/display") if found else "",
                     "status": text_of(brief, "status")}}
