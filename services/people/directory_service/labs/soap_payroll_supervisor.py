"""PayrollGateway supervisor operations (PLAN §14 SOAP-INS-01): the payroll supervisor (the head of Finance) opens
a session with the passcode of a payroll token, then exports a pay run's lines for checking.

- ``OpenSupervisorSession`` (operation ``soap.payroll_open_session``): the supervisor's portal sign-in name and the
  six-digit passcode; returns a session ticket. Declared in the WSDL, not described anywhere else.
- ``ExportPayRun`` (operation ``soap.payroll_export_payrun``): with the ticket in the ``SupervisorSession`` SOAP
  header, a pay run's lines (optionally one cost centre's), each exported as stored, and the run's bank file
  reference and status. A sealed bank file's key is never part of the answer.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone

from lxml import etree

from ..common import OpContext, XPathFailure, compiled, evaluate, xpath_boolean
from .payroll_gateway import PAYROLL_NS, PERIOD, PayrollFault, header_element, operation, reply

MAX_FIELD = 80
MAX_RECORDS = 200
RATE_LIMITED = "Too many attempts. Try again in a few minutes."
NO_SESSION = "A supervisor session is required."
SUPERVISORS = compiled("/directory/gateway/supervisor")
RUN = compiled("/directory/payruns/run[@period=$period]")
BANK_FILE = compiled("/directory/bankfiles/bankfile[@period=$period]")


def ticket_for(service_key: str, lab_id: str, username: str, passcode: str) -> str:
    """A supervisor's session ticket: bound to the service key, the lab and the current passcode, so a reset (new
    passcode) ends every session."""
    digest = hmac.new(f"{service_key}:{lab_id}".encode(), f"{username}:{passcode}".encode(), hashlib.sha256)
    return "PGS-" + digest.hexdigest()[:32].upper()


# @region vulnerable
def vulnerable_check(ctx: OpContext, username: str, passcode: str) -> bool:
    """Root cause: the sign-in name is looked up exactly, but the passcode is placed in the expression as text."""
    expr = (f"boolean(/directory/gateway/supervisor[@username='{username}' and @passcode='{passcode}' and "
            f"@status='active'])")
    ctx.record(expr)
    return xpath_boolean(evaluate(ctx.doc, expr))


def vulnerable_lines(ctx: OpContext, period: str, cost_centre: str) -> list:
    """Root cause: the cost centre is placed in the predicate as text, and every element the expression selects is
    exported as stored."""
    expr = f"/directory/payruns/run[@period='{period}']/line" + (
        f"[@cost-centre='{cost_centre}']" if cost_centre else "")
    ctx.record(expr)
    result = evaluate(ctx.doc, expr)
    return [n for n in result if isinstance(n, etree._Element)] if isinstance(result, list) else []
# @endregion


# @region secure
PASSCODE = re.compile(r"[0-9]{6}")
COST_CENTRE = re.compile(r"CC-[0-9]{3}")
CHECK = compiled("boolean(/directory/gateway/supervisor[@username=$username and @passcode=$passcode and "
                 "@status='active'])")
LINES = compiled("/directory/payruns/run[@period=$period]/line[$cc='' or @cost-centre=$cc]")


def secure_check(ctx: OpContext, username: str, passcode: str) -> bool:
    """Defence: the passcode is six digits and reaches a compiled expression only as $passcode."""
    if not PASSCODE.fullmatch(passcode):
        return False
    ctx.record(CHECK.path)
    return bool(CHECK(ctx.doc, username=username, passcode=passcode))


def secure_lines(ctx: OpContext, period: str, cost_centre: str) -> list:
    """Defence: the cost centre is CC and three digits and reaches a compiled expression only as $cc."""
    if cost_centre and not COST_CENTRE.fullmatch(cost_centre):
        raise PayrollFault("Client", "costCentre is a cost centre code, for example CC-200.", "validation")
    ctx.record(LINES.path)
    return list(LINES(ctx.doc, period=period, cc=cost_centre))
# @endregion


def _active(ctx: OpContext) -> list:
    ctx.record(SUPERVISORS.path)
    return [s for s in SUPERVISORS(ctx.doc) if s.get("status") == "active"]


def _open(ctx: OpContext, req) -> dict:
    username, passcode = req.field("supervisor").strip(), req.field("passcode").strip()
    if not username or not passcode:
        raise PayrollFault("Client", "Send supervisor (a sign-in name) and passcode.", "validation")
    if len(username) > MAX_FIELD or len(passcode) > MAX_FIELD:
        raise PayrollFault("Client", f"Field values are limited to {MAX_FIELD} characters.", "validation")
    if not ctx.store.limiter.allow(ctx.lab.lab_id):
        raise PayrollFault("Client", RATE_LIMITED, "rate_limited")
    account = next((s for s in _active(ctx) if s.get("username") == username), None)
    if account is None:
        raise PayrollFault("Client", "That sign-in name is not a payroll supervisor.", "invalid_credentials")
    check = vulnerable_check if ctx.mode == "vulnerable" else secure_check
    try:
        opened = check(ctx, username, passcode)
    except XPathFailure:
        raise PayrollFault("Server", "The session could not be opened.", "query_error") from None
    if not opened:
        raise PayrollFault("Client", "The passcode is not valid.", "invalid_credentials")
    ctx.select(username)
    expires = (datetime.now(timezone.utc) + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return reply(req, {"ticket": ticket_for(ctx.lab.settings.service_key, ctx.lab.lab_id, username,
                                            account.get("passcode", "")),
                       "supervisor": username, "expires": expires})


def open_session(ctx: OpContext) -> dict:
    return operation(ctx, "OpenSupervisorSession", _open)


def _supervisor(ctx: OpContext, req) -> str | None:
    session = header_element(req, PAYROLL_NS, "SupervisorSession")
    ticket = (session.findtext(f"{{{PAYROLL_NS}}}ticket") or "").strip() if session is not None else ""
    if not ticket:
        return None
    for account in _active(ctx):
        expected = ticket_for(ctx.lab.settings.service_key, ctx.lab.lab_id, account.get("username", ""),
                              account.get("passcode", ""))
        if account.get("passcode") and hmac.compare_digest(expected.encode(), ticket.encode()):
            return account.get("username", "")
    return None


def _record(node: etree._Element) -> tuple:
    attrs = {etree.QName(k).localname: v for k, v in node.attrib.items()}
    children = {etree.QName(c).localname: (c.text or "").strip() for c in node if isinstance(c.tag, str)}
    return etree.QName(node).localname, attrs, children


def _export(ctx: OpContext, req) -> dict:
    supervisor = _supervisor(ctx, req)
    if supervisor is None:
        raise PayrollFault("Client", NO_SESSION, "unauthorized")
    period, cost_centre = req.field("period").strip(), req.field("costCentre").strip()
    if not PERIOD.fullmatch(period):
        raise PayrollFault("Client", "period is a pay period: YYYY-MM, for example 2026-11.", "validation")
    if len(cost_centre) > MAX_FIELD:
        raise PayrollFault("Client", f"Field values are limited to {MAX_FIELD} characters.", "validation")
    ctx.record(RUN.path)
    run = next(iter(RUN(ctx.doc, period=period)), None)
    if run is None:
        raise PayrollFault("Client", "There is no pay run for that period.", "not_found")
    lines = vulnerable_lines if ctx.mode == "vulnerable" else secure_lines
    try:
        nodes = lines(ctx, period, cost_centre)
    except XPathFailure:
        raise PayrollFault("Server", "The export could not be produced.", "query_error") from None
    nodes = [n for n in nodes if isinstance(n.tag, str)]           # elements only (no comments)
    ctx.record(BANK_FILE.path)
    bank = next(iter(BANK_FILE(ctx.doc, period=period)), None)
    ctx.select(f"PR-{period}")
    return reply(req, {
        "period": period, "status": run.get("status", ""), "payDate": run.get("pay-date", ""),
        "supervisor": supervisor, "count": str(min(len(nodes), MAX_RECORDS)),
        "lines": [_record(n) for n in nodes[:MAX_RECORDS]],
        "bankFile": {"reference": bank.get("reference", "") if bank is not None else "",
                     "status": bank.get("status", "") if bank is not None else ""}})


def export_payrun(ctx: OpContext) -> dict:
    return operation(ctx, "ExportPayRun", _export)
