"""Door controllers (PLAN §14, REST-VH-01): ``GET /api/v2/facilities/sites/{site}/doors`` (operation
``rest.facility_doors``), the badge check the controllers make before they open a door,
``GET /api/v2/facilities/sites/{site}/badges/{badge}`` with the optional ``X-Badge-Zone`` header (operation
``rest.badge_check``), and the facilities desk's emergency override, ``POST /api/v2/facilities/doors/{door}/override``
(operation ``rest.door_override``).

A badge check answers ``204 No Content`` when the badge opens doors in the zone, ``404`` otherwise. A controller
treats any failure as "no access", so a check that could not be evaluated also answers ``404``.
"""
from __future__ import annotations

import hmac
import re

from ..common import OpContext, OpError, XPathFailure, compiled, elements_named, evaluate
from .rest_common import JSON_TYPE, BadBody, error, json_body, reply

SITES = ("LDN-CW", "MAN", "TOR")
BADGE = re.compile(r"B-[0-9]{5}")
ZONE = re.compile(r"[A-Z]{2,4}")
MAX_HEADER = 200
RATE_LIMITED = "Too many override attempts. Try again in a few minutes."
DOORS = compiled("/directory/facilities/site/door")
NO_ACCESS = {"error": {"code": "not_found", "message": "This badge doesn't open doors in that zone."}}


# @region vulnerable
def vulnerable_badge_opens(ctx: OpContext, site: str, badge: str, zone: str) -> bool:
    """Root cause: the site and the badge number are validated, but the zone a controller sends in the
    X-Badge-Zone header goes into the predicate as text."""
    conditions = ["@status='active'", f"location/@site='{site}'", f"access/@badge='{badge}'"]
    if zone:
        conditions.append(f"access/zone/@ref='{zone}'")
    expr = f"/directory/employee[{' and '.join(conditions)}]"
    ctx.record(expr)
    return bool(elements_named(evaluate(ctx.doc, expr), "employee"))
# @endregion


# @region secure
BADGE_OPENS = compiled("/directory/employee[@status='active' and location/@site=$site and access/@badge=$badge"
                       " and ($zone='' or access/zone/@ref=$zone)]")


def secure_badge_opens(ctx: OpContext, site: str, badge: str, zone: str) -> bool:
    """Defence: the zone is a zone code like every other header value the controllers send, checked against its
    format, and it reaches a compiled expression only as the bound $zone."""
    if zone and not ZONE.fullmatch(zone):
        raise OpError("validation", "Zone codes are 2 to 4 capital letters.")
    ctx.record(BADGE_OPENS.path)
    return bool(BADGE_OPENS(ctx.doc, site=site, badge=badge, zone=zone))
# @endregion


def badge_check(ctx: OpContext) -> dict:
    site, badge, zone = (ctx.param(k).strip() for k in ("site", "badge", "zone"))
    if site not in SITES:
        return error(ctx, 404, "not_found", "There is no site with that code.", "not_found")
    if not BADGE.fullmatch(badge):
        return error(ctx, 400, "invalid_badge", "Badge numbers look like B-71104.", "validation")
    if len(zone) > MAX_HEADER:
        return error(ctx, 400, "invalid_zone", "The zone header is too long.", "validation")
    try:
        opens = (vulnerable_badge_opens if ctx.mode == "vulnerable" else secure_badge_opens)(ctx, site, badge, zone)
    except OpError as exc:
        return error(ctx, 400, "invalid_zone", exc.message, "validation")
    except XPathFailure:
        ctx.error_kind = "query_error"
        opens = False
    if opens:
        return {"status": 204, "content_type": JSON_TYPE, "body": ""}
    return reply(NO_ACCESS, 404)


# ------------------------------------------------------------------------------ doors and overrides (always safe)
def facility_doors(ctx: OpContext) -> dict:
    site = ctx.param("site").strip()
    if site not in SITES:
        return error(ctx, 404, "not_found", "There is no site with that code.", "not_found")
    ctx.record(DOORS.path)
    doors = [d for d in DOORS(ctx.doc) if d.getparent().get("code") == site]
    ctx.select(*(d.get("id", "") for d in doors))
    return reply({"site": site, "doors": [{"id": d.get("id", ""), "name": d.get("name", ""), "zone": d.get("zone", "")}
                                          for d in doors]})


def door_override(ctx: OpContext) -> dict:
    door_id = ctx.param("door").strip()
    try:
        code = str(json_body(ctx).get("code") or "").strip()
    except BadBody as exc:
        return error(ctx, 400, "invalid_request", str(exc))
    if not code:
        return error(ctx, 400, "invalid_request", "Send the door's override code.", "validation")
    if not ctx.store.limiter.allow(ctx.lab.lab_id):
        return error(ctx, 429, "rate_limited", RATE_LIMITED, "rate_limited")
    ctx.record(DOORS.path)
    door = next((d for d in DOORS(ctx.doc) if d.get("id") == door_id), None)
    if door is None:
        return error(ctx, 404, "not_found", "There is no door with that id.", "not_found")
    stored = door.get("override-code") or ""
    if not stored or not hmac.compare_digest(stored.encode(), code.encode()):
        return error(ctx, 403, "invalid_code", "That override code doesn't open this door.", "invalid_code")
    ctx.select(door_id)
    ctx.event = {"type": "archive.unlocked", "object": door_id}
    return reply({"door": door_id, "name": door.get("name", ""), "status": "released", "relock_seconds": 10})
