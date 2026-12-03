"""PayrollGateway ``GetPayRunTotal`` (operation ``soap.payroll_payrun_total``, PLAN §14 SOAP-VH-02): the payroll
bureau reconciles a pay run's gross total before it submits the bank file.

The run's lines are selected with one expression and each line's gross amount is converted with Decimal. Faults
say only that the total could not be calculated. A caller that sends the ``Diagnostics`` SOAP header (declared in
the WSDL's SOAP 1.2 binding) with level ``full`` gets the failing stage in the fault detail: for the selection, the
engine's own short error message; for the amount conversion, the node and the text that did not convert. With
level ``summary`` the detail names the stage only.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from lxml import etree

from ..common import OpContext, XPathFailure, compiled, evaluate
from .payroll_gateway import DIAGNOSTICS_NS, PERIOD, PayrollFault, header_element, operation, reply

PERIOD_START = re.compile(r"[0-9]{4}-[0-9]{2}")          # used with match(): the value must begin with a period
MAX_FIELD = 60
NOT_CALCULATED = "The pay-run total could not be calculated."
BAD_PERIOD = "period is a pay period: YYYY-MM, for example 2026-11."
LEVELS = ("none", "summary", "full")
RUNS = compiled("/directory/payruns/run")
CENT = Decimal("0.01")


# @region vulnerable
def vulnerable_amounts(ctx: OpContext, period: str):
    """Root cause: the period was checked only to begin with YYYY-MM and to fit the gateway's field limit, then it
    was placed in the expression as it was sent."""
    expr = f"/directory/payruns/run[@period='{period}']/line/gross"
    ctx.record(expr)
    return evaluate(ctx.doc, expr)
# @endregion


# @region secure
AMOUNTS = compiled("/directory/payruns/run[@period=$period]/line/gross")


def secure_amounts(ctx: OpContext, period: str):
    """Defence: the period must be exactly YYYY-MM and reaches a compiled expression only as $period, so the
    selection is always the run's own gross amounts."""
    if not PERIOD.fullmatch(period):
        raise PayrollFault("Client", BAD_PERIOD, "validation")
    ctx.record(AMOUNTS.path)
    return AMOUNTS(ctx.doc, period=period)
# @endregion


def _level(req) -> str:
    header = header_element(req, DIAGNOSTICS_NS, "Diagnostics")
    if header is None:
        return "none"
    level = (header.findtext(f"{{{DIAGNOSTICS_NS}}}level") or "").strip()
    return level if level in LEVELS else "summary"


def _node_name(node) -> str:
    if isinstance(node, etree._Element):
        return etree.QName(node).localname if isinstance(node.tag, str) else "node()"
    if getattr(node, "is_attribute", False):
        return "@" + str(node.attrname)
    if getattr(node, "is_text", False) or getattr(node, "is_tail", False):
        return "text()"
    return "value"


def _string(node) -> str:
    if isinstance(node, etree._Element):
        return "".join(node.itertext())
    if isinstance(node, bool):
        return "true" if node else "false"
    return str(node)


def _failure(level: str, stage: str, error: str, node: str | None = None, value: str | None = None) -> PayrollFault:
    if level == "none":
        return PayrollFault("Server", NOT_CALCULATED, "query_error")
    detail = {"stage": stage}
    if level == "full":
        if node is not None:
            detail.update(node=node, value=value or "")
        detail["error"] = error
    return PayrollFault("Server", NOT_CALCULATED, "query_error", {"diagnostics": detail})


def _total(ctx: OpContext, req) -> dict:
    level = _level(req)
    period = req.field("period").strip()
    if not PERIOD_START.match(period):
        raise PayrollFault("Client", BAD_PERIOD, "validation")
    if len(period) > MAX_FIELD:
        raise PayrollFault("Client", f"Field values are limited to {MAX_FIELD} characters.", "validation")
    select = vulnerable_amounts if ctx.mode == "vulnerable" else secure_amounts
    try:
        nodes = select(ctx, period)
    except XPathFailure as exc:
        raise _failure(level, "selection", str(exc) or "Invalid expression") from None
    if not isinstance(nodes, list):
        nodes = [nodes]
    if not nodes:
        raise PayrollFault("Client", "There is no pay run for that period.", "not_found")
    total = Decimal(0)
    for node in nodes:
        text = _string(node)
        try:
            amount = Decimal(text.strip())
            if not amount.is_finite():
                raise InvalidOperation([InvalidOperation])
        except InvalidOperation as exc:
            raise _failure(level, "amount conversion", f"{type(exc).__name__}: {exc}", _node_name(node),
                           " ".join(text.split())[:80]) from None
        total += amount
    try:
        total = total.quantize(CENT)
    except InvalidOperation as exc:
        raise _failure(level, "rounding", f"{type(exc).__name__}: {exc}") from None
    ctx.record(RUNS.path)
    run = next((r for r in RUNS(ctx.doc) if r.get("period") == period), None)
    if run is not None:
        ctx.select(f"PR-{period}")
    return reply(req, {"period": period, "status": run.get("status", "") if run is not None else "",
                       "payDate": run.get("pay-date", "") if run is not None else "",
                       "lines": str(len(nodes)), "currency": "GBP", "total": str(total)})


def payrun_total(ctx: OpContext) -> dict:
    return operation(ctx, "GetPayRunTotal", _total)
