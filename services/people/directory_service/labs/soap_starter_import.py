"""PayrollGateway ``ImportStarters`` (operation ``soap.payroll_import_starters``, PLAN §14 SOAP-VH-03): the
onboarding system sends the month's starters to the payroll bureau as a starter file, an XML document carried
base64-encoded in the envelope. Each starter is checked against the directory before the first pay run: a starter
whose name matches a listed employee is reported as existing (a rehire or a duplicate), with the match.

Checks, in order: the gateway's input policy on the envelope's text (apostrophes, their references, and/or between
spaces); the file's own screen on its raw text (apostrophes and &apos;, which used to break the duplicate check);
the hardened parser (no DTD, no entities, no network), which decodes character references such as &#39;; and the
48-character limit on each decoded field.
"""
from __future__ import annotations

import base64
import binascii
import re

from ..common import DEPARTMENT_CODES, OpContext, XPathFailure, compiled, elements_named, evaluate, text_of
from ..xmlparser import XMLRejected, parse_untrusted
from .payroll_gateway import STARTERS_NS, PayrollFault, operation, reply

INPUT_POLICY = re.compile(r"'|&apos;|&#0*39;|&#x0*27;|\s(?:or|and)\s", re.I)
FILE_SCREEN = ("'", "&apos;")
BATCH = re.compile(r"ONB-[0-9]{4}-[0-9]{2}")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
FIELDS = ("forename", "surname", "startDate", "department")
MAX_FILE = 32 * 1024
MAX_FIELD = 48
MAX_STARTERS = 50
MAX_MATCHES = 10


# @region vulnerable
def vulnerable_matches(ctx: OpContext, starter: dict) -> list:
    """Root cause: the file's screen refused apostrophes in the raw text, so the names were taken to be safe and
    placed in the expression; but the parser decodes character references (&#39;) after that screen."""
    expr = (f"/directory/employee[@listed='true' and name/last='{starter['surname']}' and "
            f"name/first='{starter['forename']}']")
    ctx.record(expr)
    return elements_named(evaluate(ctx.doc, expr), "employee")
# @endregion


# @region secure
NAME = re.compile(r"[A-Za-z][A-Za-z' .-]{0,47}")
MATCHES = compiled("/directory/employee[@listed='true' and name/last=$surname and name/first=$forename]")


def secure_matches(ctx: OpContext, starter: dict) -> list:
    """Defence: names may hold only the characters names hold, and they reach a compiled expression only as
    $surname and $forename (so an apostrophe, as in O'Connell, is just a character)."""
    for key in ("forename", "surname"):
        if not NAME.fullmatch(starter[key]):
            raise PayrollFault("Client", f"Row {starter['row']}: {key} contains characters a name cannot contain.",
                               "validation")
    ctx.record(MATCHES.path)
    return list(MATCHES(ctx.doc, surname=starter["surname"], forename=starter["forename"]))
# @endregion


def _refuse(message: str) -> PayrollFault:
    return PayrollFault("Client", message, "validation")


def _starters(req) -> list[dict]:
    try:
        raw = base64.b64decode("".join(req.field("file").split()), validate=True)
    except (binascii.Error, ValueError):
        raise _refuse("file is the starter file, base64-encoded.") from None
    if not raw:
        raise _refuse("file is the starter file, base64-encoded.")
    if len(raw) > MAX_FILE:
        raise _refuse("The starter file is larger than 32 KB.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise _refuse("The starter file must be UTF-8.") from None
    if any(mark in text for mark in FILE_SCREEN):
        raise _refuse("The starter file contains an apostrophe. Names are matched against the directory; "
                      "remove apostrophes before importing.")
    try:
        root = parse_untrusted(raw, MAX_FILE, namespaces=True).getroot()
    except XMLRejected:
        raise _refuse("The starter file is not well-formed XML (DOCTYPE declarations are not accepted).") from None
    if root.tag != f"{{{STARTERS_NS}}}starters":
        raise _refuse(f"The starter file is not a starters document ({STARTERS_NS}).")
    starters = []
    for row, node in enumerate(root.iterfind(f"{{{STARTERS_NS}}}starter"), 1):
        values = {key: (node.findtext(f"{{{STARTERS_NS}}}{key}") or "").strip() for key in FIELDS}
        for key, value in values.items():
            if len(value) > MAX_FIELD:
                raise _refuse(f"Row {row}: {key} is longer than {MAX_FIELD} characters.")
        if not values["forename"] or not values["surname"]:
            raise _refuse(f"Row {row}: forename and surname are required.")
        if not DATE.fullmatch(values["startDate"]):
            raise _refuse(f"Row {row}: startDate is YYYY-MM-DD.")
        if values["department"] not in DEPARTMENT_CODES:
            raise _refuse(f"Row {row}: department is a department code, for example FIN.")
        starters.append({"row": row, **values})
    if not starters:
        raise _refuse("The starter file holds no starters.")
    if len(starters) > MAX_STARTERS:
        raise _refuse(f"A starter file holds at most {MAX_STARTERS} starters.")
    return starters


def _import(ctx: OpContext, req) -> dict:
    if INPUT_POLICY.search(ctx.param("envelope")):
        raise _refuse("The request was refused by the gateway's input policy.")
    batch = req.field("batchReference").strip()
    if not BATCH.fullmatch(batch):
        raise _refuse("batchReference is the onboarding batch, for example ONB-2026-12.")
    starters = _starters(req)
    match = vulnerable_matches if ctx.mode == "vulnerable" else secure_matches
    rows, existing = [], 0
    for starter in starters:
        try:
            found = match(ctx, starter)
        except XPathFailure:
            raise PayrollFault("Server", f"Row {starter['row']}: the duplicate check could not be completed.",
                               "query_error") from None
        ctx.select(*(e.get("id", "") for e in found))
        existing += bool(found)
        matches = [("employee", {"id": e.get("id", "")}, {
            "name": text_of(e, "name/display"), "title": text_of(e, "title"),
            "department": (e.find("department").get("ref", "") if e.find("department") is not None else ""),
            "status": e.get("status", "")}) for e in found[:MAX_MATCHES]]
        rows.append(("starter", {"row": str(starter["row"])}, {
            "name": f"{starter['forename']} {starter['surname']}", "startDate": starter["startDate"],
            "department": starter["department"], "status": "existing" if found else "new", "matches": matches}))
    return reply(req, {"batch": batch, "rows": str(len(rows)), "new": str(len(rows) - existing),
                       "existing": str(existing), "starters": rows})


def import_starters(ctx: OpContext) -> dict:
    return operation(ctx, "ImportStarters", _import)
