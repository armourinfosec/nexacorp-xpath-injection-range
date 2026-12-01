"""Organisation chart (``org.unit``) and board briefings (``org.open_briefing``) on ``organization.xml``."""
from __future__ import annotations

import hmac
import re

from lxml import etree

from ..common import OpContext, OpError, XPathFailure, compiled, elements_named, evaluate, text_of

UNIT_NOT_FOUND = "We couldn't find that business unit."
RATE_LIMITED = "Too many attempts. Try again in a few minutes."


# @region vulnerable
def vulnerable_unit(ctx: OpContext, code: str):
    """Unit lookup: the code from the page address is pasted into the predicate."""
    # Root cause: `OPS' and <condition> and 'a'='a` turns "found / not found" into a yes/no answer.
    expr = f"/organization//unit[@code='{code}']"
    ctx.record(expr)
    try:
        units = elements_named(evaluate(ctx.doc, expr), "unit")
    except XPathFailure:
        return None             # errors look exactly like "not found"
    return units[0] if units else None
# @endregion


# @region secure
UNIT_BY_CODE = compiled("/organization//unit[@code=$code]")
UNIT_CODE = re.compile(r"[A-Z]{2,10}")


def secure_unit(ctx: OpContext, code: str):
    """The code is a bound variable (its format is checked first as a second layer)."""
    if not UNIT_CODE.fullmatch(code):
        return None
    ctx.record(UNIT_BY_CODE.path)
    # Defence: $code is compared as a value, so "found / not found" can only ever mean "this code exists".
    units = UNIT_BY_CODE(ctx.doc, code=code)
    return units[0] if units else None
# @endregion


def _headcount(node: etree._Element) -> int:
    value = text_of(node, "headcount")
    return int(value) if value.isdigit() else 0


def _unit_page(node: etree._Element) -> dict:
    head = node.find("head")
    return {
        "code": node.get("code", ""),
        "name": text_of(node, "name"),
        "type": node.get("type", ""),
        "head": {"id": head.get("ref", "") if head is not None else "", "display": text_of(node, "head")},
        "cost_centre": text_of(node, "cost-centre"),
        "site": text_of(node, "site"),
        "headcount": _headcount(node),
        "description": text_of(node, "description"),
        "breadcrumb": [{"code": a.get("code", ""), "name": text_of(a, "name")}
                       for a in reversed(list(node.iterancestors("unit")))],
        "children": [{"code": c.get("code", ""), "name": text_of(c, "name"), "type": c.get("type", ""),
                      "head": text_of(c, "head")} for c in node.iterchildren("unit")],
    }


def unit(ctx: OpContext) -> dict:
    code = ctx.param("code").strip()
    if not code:
        raise OpError("not_found", UNIT_NOT_FOUND)
    lookup = vulnerable_unit if ctx.mode == "vulnerable" else secure_unit
    node = lookup(ctx, code)
    if node is None:
        raise OpError("not_found", UNIT_NOT_FOUND)
    ctx.select(node.get("code", ""))
    return {"unit": _unit_page(node)}


# ------------------------------------------------------------------------------ briefings (always safe)
INITIATIVES = compiled("/organization/governance//initiative")


def open_briefing(ctx: OpContext) -> dict:
    codename = ctx.param("codename").strip()
    if not codename:
        raise OpError("validation", "Enter the initiative codename.")
    if not ctx.store.limiter.allow(ctx.lab.lab_id):
        raise OpError("rate_limited", RATE_LIMITED)
    ctx.record(INITIATIVES.path)
    match = None
    for initiative in INITIATIVES(ctx.doc):
        designation = initiative.find("designation")
        label = (designation.get("label") or "").strip() if designation is not None else ""
        if label and hmac.compare_digest(label.encode(), codename.encode()) and match is None:
            match = initiative
    if match is None:
        raise OpError("invalid_code", "That codename doesn't match an open briefing.")
    if match.get("status") == "closed":
        raise OpError("closed", "This briefing has closed.")
    ref = match.get("ref", "")
    committee = match.getparent()
    ctx.select(ref)
    ctx.event = {"type": "briefing.opened", "object": ref}
    return {"briefing": {
        "ref": ref,
        "committee": committee.get("name", "") if committee is not None else "",
        "title": text_of(match, "brief/title"),
        "summary": text_of(match, "brief/summary"),
        "items": [(i.text or "").strip() for i in match.iterfind("brief/item")],
    }}
