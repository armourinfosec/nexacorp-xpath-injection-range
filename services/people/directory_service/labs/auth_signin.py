"""Employee sign-in (operation ``auth.signin``) on the single sign-on export ``identity.xml``."""
from __future__ import annotations

import hashlib
import hmac

from ..common import OpContext, OpError, XPathFailure, compiled, elements_named, evaluate, text_of

SIGNIN_FAILED = "Incorrect username or password."


def legacy_hash(password: str) -> str:
    """The SSO export stores unsalted SHA-256 hex digests (legacy format)."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


# @region vulnerable
def vulnerable_signin(ctx: OpContext, username: str, password: str):
    """Credential check done as one XPath predicate built from both form fields."""
    h = legacy_hash(password)
    # Root cause: a quote in `username` ends the string literal and `or` re-shapes the whole predicate.
    expr = f"/identity/accounts/account[username='{username}' and password-hash='{h}' and @status='active']"
    ctx.record(expr)
    try:
        accounts = elements_named(evaluate(ctx.doc, expr), "account")
    except XPathFailure:
        return None
    return accounts[0] if accounts else None    # the first account selected gets the session
# @endregion


# @region secure
ACCOUNT_BY_USERNAME = compiled("/identity/accounts/account[username=$u and @status='active']")


def secure_signin(ctx: OpContext, username: str, password: str):
    """The username is a bound variable; the password never enters the expression."""
    ctx.record(ACCOUNT_BY_USERNAME.path)
    nodes = ACCOUNT_BY_USERNAME(ctx.doc, u=username)
    if len(nodes) != 1:
        return None
    stored = text_of(nodes[0], "password-hash")
    # Defence: the password is verified in code, in constant time; an empty stored hash never matches.
    if not stored or not hmac.compare_digest(stored.encode(), legacy_hash(password).encode()):
        return None
    return nodes[0]
# @endregion


EMPLOYEE_BY_ID = compiled("/directory/employee[@id=$id]")


def account_result(ctx: OpContext, account) -> dict:
    employee_id = account.get("employee", "")
    title = department = ""
    if employee_id:
        baseline = ctx.store.baseline
        with baseline.lock:
            found = EMPLOYEE_BY_ID(baseline["directory"], id=employee_id)
            if found:
                title, department = text_of(found[0], "title"), text_of(found[0], "department")
    return {
        "id": account.get("id", ""),
        "username": text_of(account, "username"),
        "display": text_of(account, "display"),
        "employee": employee_id,
        "title": title,
        "department": department,
        "roles": [r.get("ref", "") for r in account.iterfind("roles/role")],
    }


def signin(ctx: OpContext) -> dict:
    username, password = ctx.param("username"), ctx.param("password")
    if not username:
        raise OpError("invalid_credentials", SIGNIN_FAILED)
    check = vulnerable_signin if ctx.mode == "vulnerable" else secure_signin
    account = check(ctx, username, password)
    if account is None:
        raise OpError("invalid_credentials", SIGNIN_FAILED)
    account_id = account.get("id", "")
    ctx.select(account_id)
    ctx.event = {"type": "session.issued", "object": account_id}
    return {"account": account_result(ctx, account)}
