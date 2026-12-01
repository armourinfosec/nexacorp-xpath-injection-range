"""Saved directory searches on ``directory.xml``: stored safely, run by the dashboard widget.

``searches.list``, ``save``, ``preview`` and ``delete`` are always safe. ``searches.run_for_owner`` is the
dashboard's "Your saved searches" widget, which re-runs every saved search of the signed-in employee.
"""
from __future__ import annotations

from lxml import etree

from ..common import (DEPARTMENT_CODES, OpContext, OpError, XPathFailure, by_display_name, compiled,
                      elements_named, employee_row, evaluate, text_of, xml_safe)
from ..store import utc_now

WIDGET_ROWS = 5
MAX_SEARCHES_PER_OWNER = 20
RUN_FAILED = "This search couldn't be run."


# @region vulnerable
def vulnerable_run(ctx: OpContext, department: str, keyword: str) -> list:
    """Dashboard widget runner: the saved criteria are trusted and pasted into the query."""
    # Root cause: the keyword was stored safely, but here it becomes XPath syntax (second-order injection).
    expr = (f"/directory/employee[@listed='true' and department/@ref='{department}'"
            f" and contains(name/display,'{keyword}')]")
    ctx.record(expr)
    return elements_named(evaluate(ctx.doc, expr), "employee")
# @endregion


# @region secure
SEARCH = compiled("/directory/employee[@listed='true' and department/@ref=$dept"
                  " and contains(name/display, $k)]")


def secure_run(ctx: OpContext, department: str, keyword: str) -> list:
    """Stored criteria are as untrusted as fresh input: both are bound, exactly like the preview."""
    ctx.record(SEARCH.path)
    found = SEARCH(ctx.doc, dept=department, k=keyword)
    # Defence in depth: unlisted records are dropped in code as well.
    return [emp for emp in found if emp.get("listed") == "true"]
# @endregion


SEARCHES_OF_OWNER = compiled("/directory/saved-searches/search[@owner=$owner]")


def _owner(ctx: OpContext) -> str:
    owner = ctx.actor_id
    if not owner:
        raise OpError("forbidden", "Sign in to use saved searches.")
    return owner


def _search_row(node: etree._Element) -> dict:
    return {"id": node.get("id", ""), "name": text_of(node, "name"), "department": text_of(node, "department"),
            "keyword": node.findtext("keyword") or "", "created": node.get("created", "")}


def _own_searches(ctx: OpContext, owner: str) -> list:
    ctx.record(SEARCHES_OF_OWNER.path)
    return SEARCHES_OF_OWNER(ctx.doc, owner=owner)


def _criteria(ctx: OpContext) -> tuple[str, str]:
    department, keyword = ctx.param("department").strip(), ctx.param("keyword")
    if department not in DEPARTMENT_CODES:
        raise OpError("validation", "Choose a department.")
    if len(keyword) > 120 or not xml_safe(keyword):
        raise OpError("validation", "Keywords can be up to 120 characters.")
    return department, keyword


def list_searches(ctx: OpContext) -> dict:
    searches = _own_searches(ctx, _owner(ctx))
    ctx.select(*(s.get("id", "") for s in searches))
    return {"searches": [_search_row(s) for s in searches]}


def save(ctx: OpContext) -> dict:
    owner = _owner(ctx)
    name = ctx.param("name").strip()
    if not 1 <= len(name) <= 60 or not xml_safe(name):
        raise OpError("validation", "Give the search a name of up to 60 characters.")
    department, keyword = _criteria(ctx)
    if len(_own_searches(ctx, owner)) >= MAX_SEARCHES_PER_OWNER:
        raise OpError("validation", f"You can keep up to {MAX_SEARCHES_PER_OWNER} saved searches.")

    root = ctx.doc.getroot()
    holder = root.find("saved-searches")
    if holder is None:
        holder = etree.SubElement(root, "saved-searches")
    numbers = [int(s.get("id", "SS-0")[3:]) for s in holder.iterfind("search") if s.get("id", "")[3:].isdigit()]
    search_id = f"SS-{(max(numbers) + 1) if numbers else 1:04d}"
    # Stored as typed fields through DOM calls: nothing is interpreted at this point.
    node = etree.SubElement(holder, "search", id=search_id, owner=owner, created=utc_now())
    etree.SubElement(node, "name").text = name
    etree.SubElement(node, "department").text = department
    etree.SubElement(node, "keyword").text = keyword
    ctx.lab.persist()
    ctx.select(search_id)
    return {"search": _search_row(node)}


def preview(ctx: OpContext) -> dict:
    department, keyword = _criteria(ctx)
    employees = sorted(secure_run(ctx, department, keyword), key=by_display_name)
    ctx.select(*(e.get("id", "") for e in employees))
    return {"employees": [employee_row(e) for e in employees]}


def delete(ctx: OpContext) -> dict:
    owner = _owner(ctx)
    search_id = ctx.param("id").strip()
    for node in _own_searches(ctx, owner):
        if node.get("id") == search_id:
            node.getparent().remove(node)
            ctx.lab.persist()
            return {"deleted": True}
    raise OpError("not_found", "We couldn't find that saved search.")


def run_for_owner(ctx: OpContext) -> dict:
    run = vulnerable_run if ctx.mode == "vulnerable" else secure_run
    results = []
    for node in _own_searches(ctx, _owner(ctx)):
        row = _search_row(node)
        try:
            employees = sorted(run(ctx, row["department"], row["keyword"]), key=by_display_name)[:WIDGET_ROWS]
            row.update(employees=[employee_row(e) for e in employees], error=None)
            ctx.select(*(e.get("id", "") for e in employees))
        except XPathFailure:
            row.update(employees=[], error=RUN_FAILED)
        results.append(row)
    return {"searches": results}
