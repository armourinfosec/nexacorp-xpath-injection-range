"""Internal headcount metric (operation ``rest.internal_headcount``): ``GET /api/v2/internal/headcount``, and
the succession briefing packs (operation ``rest.briefing_open``): ``POST /api/v2/briefings/{id}/open``.

The metric is not in the published OpenAPI document. Only the unfiltered ``/api/v2/api-docs`` lists it."""
from __future__ import annotations

import hmac
import math

from ..common import OpContext, OpError, XPathFailure, compiled, evaluate, text_of
from .rest_common import BadBody, error, json_body, reply

DEFAULT_WHERE = "@listed='true'"
RATE_LIMITED = "Too many attempts. Try again in a few minutes."


# @region vulnerable
def vulnerable_count(ctx: OpContext, params: dict) -> float:
    """Root cause: an internal report takes a raw predicate. It answers only with a number, but count()
    of a position()-bounded node-set turns that number into a channel that reads any value."""
    conditions = [params.get("where") or DEFAULT_WHERE]
    if params.get("department"):
        conditions.append(f"department/@ref='{params['department']}'")
    if params.get("site"):
        conditions.append(f"location/@site='{params['site']}'")
    expr = f"count(/directory/employee[{' and '.join(conditions)}])"
    ctx.record(expr)
    return evaluate(ctx.doc, expr)
# @endregion


# @region secure
COUNT = compiled("count(/directory/employee[@listed='true' and ($dept='' or department/@ref=$dept)"
                 " and ($site='' or location/@site=$site)])")


def secure_count(ctx: OpContext, params: dict) -> float:
    """Defence: the endpoint takes only the documented filters, and they are bound as $dept and $site."""
    if params.get("where"):
        raise OpError("validation", "Use the department and site filters.")
    ctx.record(COUNT.path)
    return COUNT(ctx.doc, dept=params.get("department", ""), site=params.get("site", ""))
# @endregion


def internal_headcount(ctx: OpContext) -> dict:
    params = {k: ctx.param(k).strip() for k in ("where", "department", "site")}
    try:
        value = (vulnerable_count if ctx.mode == "vulnerable" else secure_count)(ctx, params)
    except OpError as exc:
        return error(ctx, 400, "invalid_filter", exc.message)
    except XPathFailure:
        return error(ctx, 400, "invalid_filter", "The filter could not be evaluated.", "query_error")
    if not isinstance(value, float) or math.isnan(value):
        return error(ctx, 400, "invalid_filter", "The filter could not be evaluated.", "query_error")
    return reply({"metric": "headcount", "count": int(value)})


# ------------------------------------------------------------------------------ briefing packs (always safe)
PLANS = compiled("/directory/succession/plan")


def _name(ctx: OpContext, ref: str) -> str:
    for emp in ctx.doc.getroot().iterfind("employee"):
        if emp.get("id") == ref:
            return text_of(emp, "name/display")
    return ""


def briefing_open(ctx: OpContext) -> dict:
    plan_id = ctx.param("id").strip()
    try:
        passphrase = str(json_body(ctx).get("passphrase") or "").strip()
    except BadBody as exc:
        return error(ctx, 400, "invalid_request", str(exc))
    if not passphrase:
        return error(ctx, 400, "invalid_request", "Send the briefing passphrase.", "validation")
    if not ctx.store.limiter.allow(ctx.lab.lab_id):
        return error(ctx, 429, "rate_limited", RATE_LIMITED, "rate_limited")
    ctx.record(PLANS.path)
    plan = next((p for p in PLANS(ctx.doc) if p.get("id") == plan_id), None)
    stored = (plan.get("passphrase") or "") if plan is not None else ""
    if plan is None or not stored or not hmac.compare_digest(stored.encode(), passphrase.encode()):
        return error(ctx, 403, "invalid_passphrase", "That passphrase doesn't open this briefing.", "invalid_code")
    candidate = plan.find("candidate")
    ctx.select(plan_id)
    ctx.event = {"type": "briefing.opened", "object": plan_id}
    return reply({"briefing": {
        "id": plan_id, "role": text_of(plan, "role"), "status": plan.get("status", ""),
        "incumbent": _name(ctx, plan.find("incumbent").get("ref", "")),
        "successor": _name(ctx, candidate.get("ref", "")), "readiness": candidate.get("readiness", "")}})
