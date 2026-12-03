"""Workplace GraphQL ``usernameAvailable(username: String!)`` (operation ``gql.username_available``): the live
check of the onboarding form in the Workplace web client; and the public mutation
``activateAccount(input: ActivateAccountInput!)`` (operation ``gql.activate_account``), which a new starter uses on
their first day with the temporary password from their manager.

The portal limits each caller to 10 requests a minute that ask for usernameAvailable (setting), and to 60 uses of
the field in one request. Every alias of the field is one call of this operation."""
from __future__ import annotations

import hmac
import re

from lxml import etree

from ..common import OpContext, OpError, XPathFailure, compiled, evaluate, text_of, xpath_boolean
from .gql_common import args, text_arg

ACTIVATION_FAILED = "Those details don't match an approved request."
RATE_LIMITED = "Too many attempts. Try again in a few minutes."
MIN_PASSWORD_CHARS = 10
MAX_USERNAME_CHARS = 200


# @region vulnerable
def vulnerable_username_taken(ctx: OpContext, username: str) -> bool:
    """The same check as the onboarding page: the input is pasted into both halves of a boolean() test."""
    # Root cause: a quote ends the literal, so any condition can be or-ed in and available/taken leaks its
    # truth. The request limit counts HTTP requests, while each alias is one more check.
    expr = (f"boolean(/directory/accounts/account[username='{username}']"
            f" | /directory/onboarding/request[username='{username}'])")
    ctx.record(expr)
    try:
        return xpath_boolean(evaluate(ctx.doc, expr))
    except XPathFailure:
        return True             # fails closed: an error reads as "taken"
# @endregion


# @region secure
USERNAME_TAKEN = compiled("boolean(/directory/accounts/account[username=$u]"
                          " | /directory/onboarding/request[username=$u])")
USERNAME_FORMAT = re.compile(r"[a-z][a-z0-9.\-]{2,30}")


def secure_username_taken(ctx: OpContext, username: str) -> bool:
    """The username is a bound variable; its format is checked first as a second layer."""
    if not USERNAME_FORMAT.fullmatch(username):
        return True
    ctx.record(USERNAME_TAKEN.path)
    # Defence: $u is always a string value, so no input can add a condition to the test.
    return bool(USERNAME_TAKEN(ctx.doc, u=username))
# @endregion


def username_available(ctx: OpContext) -> dict:
    username = text_arg(args(ctx), "username", MAX_USERNAME_CHARS)
    taken = (vulnerable_username_taken if ctx.mode == "vulnerable" else secure_username_taken)(ctx, username)
    return {"data": not taken}


# ------------------------------------------------------------------------------ activation (always safe)
REQUEST_BY_USERNAME = compiled("/directory/onboarding/request[username=$u]")


def _next_account_id(accounts: etree._Element) -> str:
    numbers = [int(m.group(1)) for a in accounts.iterfind("account") if (m := re.fullmatch(r"U(\d+)", a.get("id", "")))]
    in_range = [n for n in numbers if n >= 1201]
    return f"U{(max(in_range) + 1) if in_range else 1201:04d}"


def activate_account(ctx: OpContext) -> dict:
    data = args(ctx).get("input")
    data = data if isinstance(data, dict) else {}
    username = text_arg(data, "username", 64).strip()
    temporary = text_arg(data, "temporaryPassword", 64).strip()
    new_password = text_arg(data, "newPassword", 200)
    if not username or not temporary:
        raise OpError("validation", "Enter your username and temporary password.")
    if len(new_password) < MIN_PASSWORD_CHARS:
        raise OpError("validation", f"Choose a new password of at least {MIN_PASSWORD_CHARS} characters.")
    if not ctx.store.limiter.allow(ctx.lab.lab_id):
        raise OpError("rate_limited", RATE_LIMITED)

    ctx.record(REQUEST_BY_USERNAME.path)
    found = REQUEST_BY_USERNAME(ctx.doc, u=username)
    req = found[0] if len(found) == 1 else None
    stored = text_of(req, "temporary-password") if req is not None else ""
    matches = hmac.compare_digest(stored.encode(), temporary.encode()) if stored else False
    if req is None or req.get("status") != "approved" or not matches:
        raise OpError("invalid_code", ACTIVATION_FAILED)

    root = ctx.doc.getroot()
    accounts = root.find("accounts")
    if accounts is None:
        accounts = etree.SubElement(root, "accounts")
    account_id = _next_account_id(accounts)
    account = etree.SubElement(accounts, "account", id=account_id, status="active")
    etree.SubElement(account, "username").text = username
    req.set("status", "activated")
    req.find("temporary-password").text = ""
    ctx.lab.persist()

    request_id = req.get("id", "")
    ctx.select(account_id)
    ctx.event = {"type": "account.activated", "object": request_id}
    return {"data": {"id": account_id, "username": username, "displayName": text_of(req, "display"),
                     "startDate": req.get("start", "")}}
