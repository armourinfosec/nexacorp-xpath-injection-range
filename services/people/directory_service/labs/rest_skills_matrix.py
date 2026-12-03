"""Skills matrix (PLAN §14, REST-VH-04): ``GET /api/v2/skills/matrix?skill=&min_level=`` (operation
``rest.skills_matrix``) counts listed employees with a skill at a minimum level (1 working, 2 advanced, 3 expert).
Learning & Development's certification vouchers: ``GET /api/v2/learning/vouchers`` (``rest.learning_vouchers``) and
``POST /api/v2/learning/vouchers/{id}/redeem`` (``rest.voucher_redeem``).

Every query value passes the API's input rule (no quote characters, at most 100 characters), and the matrix
answers with a number only; a filter that cannot be evaluated counts nobody.
"""
from __future__ import annotations

import hmac
import math
import re

from ..common import OpContext, OpError, XPathFailure, compiled, evaluate, text_of
from .rest_common import BadBody, error, json_body, reply

# The API's input rule for query values: letters, digits, spaces and the punctuation of skill names and simple
# filters. No quote characters, so no value can close a quoted string.
ALLOWED = re.compile(r"[A-Za-z0-9 _.,:@=()\[\]*/<>+&#-]*")
MAX_VALUE = 100
LEVELS = {"1": 1.0, "2": 2.0, "3": 3.0}
RATE_LIMITED = "Too many attempts. Try again in a few minutes."
VOUCHERS = compiled("/directory/learning/vouchers/voucher")


def input_rule(name: str, value: str) -> None:
    if len(value) > MAX_VALUE:
        raise OpError("validation", f"{name} is limited to {MAX_VALUE} characters.")
    if not ALLOWED.fullmatch(value):
        raise OpError("validation", f"{name} contains characters the API does not accept.")


# @region vulnerable
def vulnerable_count(ctx: OpContext, skill: str, min_level: str) -> float:
    """Root cause: with quote characters refused, the skill name cannot leave its string, so the numeric minimum
    level was taken as safe and placed in the expression without quotes. A number needs no quote to be followed
    by more expression."""
    expr = (f"count(/directory/employee[@listed='true' and skills/skill[.='{skill}' and @rank >= {min_level}]])")
    ctx.record(expr)
    return evaluate(ctx.doc, expr)
# @endregion


# @region secure
MATRIX = compiled("count(/directory/employee[@listed='true' and skills/skill[.=$skill and @rank >= $min]])")


def secure_count(ctx: OpContext, skill: str, min_level: str) -> float:
    """Defence: the level is one of the three documented numbers, and both values are bound as $skill and $min."""
    if min_level not in LEVELS:
        raise OpError("validation", "min_level is 1 (working), 2 (advanced) or 3 (expert).")
    ctx.record(MATRIX.path)
    return MATRIX(ctx.doc, skill=skill, min=LEVELS[min_level])
# @endregion


def skills_matrix(ctx: OpContext) -> dict:
    skill = ctx.param("skill").strip()
    min_level = ctx.param("min_level").strip() or "1"
    try:
        if not skill:
            raise OpError("validation", "Name a skill, for example ITIL 4.")
        input_rule("skill", skill)
        input_rule("min_level", min_level)
        value = (vulnerable_count if ctx.mode == "vulnerable" else secure_count)(ctx, skill, min_level)
    except OpError as exc:
        return error(ctx, 400, "invalid_filter", exc.message, "validation")
    except XPathFailure:
        ctx.error_kind = "query_error"
        value = 0.0
    if not isinstance(value, float) or math.isnan(value) or math.isinf(value):
        value = 0.0
    return reply({"skill": skill, "min_level": min_level, "employees": int(value)})


# ------------------------------------------------------------------------------ vouchers (always safe)
def learning_vouchers(ctx: OpContext) -> dict:
    ctx.record(VOUCHERS.path)
    out = []
    for v in VOUCHERS(ctx.doc):
        out.append({"id": v.get("id", ""), "course": v.get("course", ""), "provider": v.get("provider", ""),
                    "status": "redeemed" if v.get("redeemed") else "available",
                    "redeemed": v.get("redeemed") or None})
        ctx.select(v.get("id", ""))
    # The redeem form checks a code's format before it is sent.
    policy = ctx.doc.getroot().find("learning/voucher-policy")
    code_format = {"length": int(policy.get("length", "8")), "charset": text_of(policy, "charset")} \
        if policy is not None else {"length": 8, "charset": ""}
    return reply({"vouchers": out, "provider": policy.get("provider", "") if policy is not None else "",
                  "code_format": code_format})


def voucher_redeem(ctx: OpContext) -> dict:
    voucher_id = ctx.param("id").strip()
    try:
        code = str(json_body(ctx).get("code") or "").strip()
    except BadBody as exc:
        return error(ctx, 400, "invalid_request", str(exc))
    if not code:
        return error(ctx, 400, "invalid_request", "Send the voucher code.", "validation")
    if not ctx.store.limiter.allow(ctx.lab.lab_id):
        return error(ctx, 429, "rate_limited", RATE_LIMITED, "rate_limited")
    ctx.record(VOUCHERS.path)
    voucher = next((v for v in VOUCHERS(ctx.doc) if v.get("id") == voucher_id), None)
    if voucher is None:
        return error(ctx, 404, "not_found", "There is no voucher with that id.", "not_found")
    if voucher.get("redeemed"):
        return error(ctx, 409, "already_redeemed", "That voucher has already been used.", "validation")
    stored = voucher.get("code") or ""
    if not stored or not hmac.compare_digest(stored.encode(), code.encode()):
        return error(ctx, 403, "invalid_code", "That code doesn't match the voucher.", "invalid_code")
    ctx.select(voucher_id)
    ctx.event = {"type": "account.activated", "object": voucher_id}
    return reply({"voucher": voucher_id, "course": voucher.get("course", ""), "provider": voucher.get("provider", ""),
                  "status": "activated", "employee": (ctx.actor or {}).get("employee") or ""})
