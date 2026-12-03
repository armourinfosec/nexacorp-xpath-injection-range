"""REST v2 site directory (operation ``rest.site_employees``): ``GET /api/v2/sites/{site}/employees``.

The site code is a path segment of the URL. The portal relays it URL-decoded."""
from __future__ import annotations

from ..common import OpContext, XPathFailure, by_last_name, compiled, elements_named, evaluate, text_of
from .rest_common import error, reply

SITES = {"LDN-CW": "London, Canary Wharf", "MAN": "Manchester, Spinningfields", "TOR": "Toronto, King Street"}
MAX_RESULTS = 200


# @region vulnerable
def vulnerable_employees(ctx: OpContext, site: str) -> list:
    """Root cause: the path segment is pasted into the predicate that also enforces @listed."""
    expr = f"/directory/employee[@listed='true' and location/@site='{site}']"
    ctx.record(expr)
    return elements_named(evaluate(ctx.doc, expr), "employee")
# @endregion


# @region secure
AT_SITE = compiled("/directory/employee[@listed='true' and location/@site=$site]")


def secure_employees(ctx: OpContext, site: str) -> list | None:
    """Defence: the site must be a known code, and it reaches the expression only as the bound $site."""
    if site not in SITES:
        return None
    ctx.record(AT_SITE.path)
    return [e for e in AT_SITE(ctx.doc, site=site) if e.get("listed") == "true"]
# @endregion


def card(emp) -> dict:
    return {"id": emp.get("id", ""), "name": text_of(emp, "name/display"), "title": text_of(emp, "title"),
            "department": text_of(emp, "department"), "email": text_of(emp, "contact/email"),
            "phone": text_of(emp, "contact/phone"), "extension": text_of(emp, "contact/extension")}


def site_employees(ctx: OpContext) -> dict:
    site = ctx.param("site")
    try:
        rows = vulnerable_employees(ctx, site) if ctx.mode == "vulnerable" else secure_employees(ctx, site)
    except XPathFailure:
        return error(ctx, 400, "invalid_request", "The request could not be processed.", "query_error")
    if rows is None:
        return error(ctx, 404, "not_found", "There is no site with that code.", "not_found")
    rows = sorted(rows, key=by_last_name)[:MAX_RESULTS]
    ctx.select(*(e.get("id", "") for e in rows))
    return reply({"site": site, "site_name": SITES.get(site, ""), "count": len(rows),
                  "employees": [card(e) for e in rows]})
