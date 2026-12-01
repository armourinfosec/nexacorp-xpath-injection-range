"""Employee directory search (operation ``directory.search``) on the HR export ``directory.xml``."""
from __future__ import annotations

from ..common import (OpContext, OpError, XPathFailure, by_last_name, compiled, elements_named, employee_row,
                      evaluate)

SEARCH_FAILED = "We couldn't run that search."


# @region vulnerable
def vulnerable_search(ctx: OpContext, q: str) -> list:
    """Name search: the search text is pasted inside contains()."""
    # Root cause: `')` closes contains() and an `or` clause overrides the @listed='true' rule.
    expr = f"/directory/employee[@listed='true' and contains(name/display,'{q}')]"
    ctx.record(expr)
    return elements_named(evaluate(ctx.doc, expr), "employee")
# @endregion


# @region secure
LISTED_BY_NAME = compiled("/directory/employee[@listed='true' and contains(name/display, $q)]")
MAX_QUERY_CHARS = 100


def secure_search(ctx: OpContext, q: str) -> list:
    """The search text is a bound variable, capped in length."""
    ctx.record(LISTED_BY_NAME.path)
    found = LISTED_BY_NAME(ctx.doc, q=q[:MAX_QUERY_CHARS])
    # Defence in depth: visibility is enforced again in code, whatever the query returned.
    return [emp for emp in found if emp.get("listed") == "true"]
# @endregion


def search(ctx: OpContext) -> dict:
    q = ctx.param("q")
    run = vulnerable_search if ctx.mode == "vulnerable" else secure_search
    try:
        employees = run(ctx, q)
    except XPathFailure:
        raise OpError("query_error", SEARCH_FAILED) from None
    employees.sort(key=by_last_name)
    ctx.select(*(emp.get("id", "") for emp in employees))
    return {"employees": [employee_row(emp) for emp in employees]}
