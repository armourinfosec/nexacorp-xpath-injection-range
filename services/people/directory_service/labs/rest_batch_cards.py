"""REST v2 employee cards (operations ``rest.employee_card`` and ``rest.batch``).

``GET /api/v2/employees/{id}/card`` returns one card. ``POST /api/v2/batch`` runs up to 20 GET sub-requests of
the same API in one call::

    {"requests": [{"id": "a", "method": "GET", "path": "/employees/E1004/card"}, ...]}
"""
from __future__ import annotations

import re
import urllib.parse

from lxml import etree

from ..common import EMPLOYEE_ID, OpContext, XPathFailure, compiled, evaluate
from .rest_common import BadBody, error, json_body, reply

MAX_REQUESTS = 20
CARD_PATH = re.compile(r"/employees/(?P<id>.+)/card")
CARD_PARTS = "*[self::name or self::title or self::department or self::contact]"


class SubRequestError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def render(nodes) -> dict:
    """Generic card renderer: each element becomes {name: text} or, with children, {name: {child: text}}."""
    fields: dict = {}
    for node in nodes:
        if not isinstance(node, etree._Element):
            continue
        children = [c for c in node if isinstance(c.tag, str)]
        if children:
            fields[node.tag] = {c.tag: " ".join("".join(c.itertext()).split()) for c in children}
        else:
            fields[node.tag] = " ".join("".join(node.itertext()).split())
    return fields


def validate_id(employee_id: str) -> None:
    """The route's own check (both builds): an employee id is E followed by four digits."""
    if not EMPLOYEE_ID.fullmatch(employee_id):
        raise SubRequestError(400, "invalid_id", "An employee id looks like E1234.")


# @region vulnerable
def vulnerable_card(ctx: OpContext, employee_id: str) -> dict:
    expr = f"/directory/employee[@id='{employee_id}' and @listed='true']/{CARD_PARTS}"
    ctx.record(expr)
    try:
        nodes = evaluate(ctx.doc, expr)
    except XPathFailure:
        raise SubRequestError(400, "invalid_request", "The request could not be processed.") from None
    if not nodes:
        raise SubRequestError(404, "not_found", "No employee card matches that id.")
    return render(nodes)


def vulnerable_dispatch(ctx: OpContext, path: str) -> dict:
    """Root cause: the batch dispatcher matches the sub-request path itself and calls the card query
    directly, so the route's id validation never runs for batched requests."""
    match = CARD_PATH.fullmatch(path)
    if not match:
        raise SubRequestError(404, "not_found", "The batch API supports GET /employees/{id}/card.")
    return vulnerable_card(ctx, urllib.parse.unquote(match.group("id")))
# @endregion


# @region secure
CARD = compiled(f"/directory/employee[@id=$id and @listed='true']/{CARD_PARTS}")


def secure_card(ctx: OpContext, employee_id: str) -> dict:
    validate_id(employee_id)
    ctx.record(CARD.path)
    nodes = CARD(ctx.doc, id=employee_id)
    if not nodes:
        raise SubRequestError(404, "not_found", "No employee card matches that id.")
    return render(nodes)


def secure_dispatch(ctx: OpContext, path: str) -> dict:
    """Defence: sub-requests go through the same route table and validation as single requests, and the id is
    bound as $id."""
    match = CARD_PATH.fullmatch(path)
    if not match:
        raise SubRequestError(404, "not_found", "The batch API supports GET /employees/{id}/card.")
    return secure_card(ctx, urllib.parse.unquote(match.group("id")))
# @endregion


def employee_card(ctx: OpContext) -> dict:
    employee_id = ctx.param("id")
    try:
        validate_id(employee_id)
        fields = (vulnerable_card if ctx.mode == "vulnerable" else secure_card)(ctx, employee_id)
    except SubRequestError as exc:
        return error(ctx, exc.status, exc.code, exc.message, "not_found" if exc.status == 404 else "bad_request")
    ctx.select(employee_id)
    return reply({"id": employee_id, "card": fields})


def batch(ctx: OpContext) -> dict:
    try:
        body = json_body(ctx)
    except BadBody as exc:
        return error(ctx, 400, "invalid_request", str(exc))
    requests = body.get("requests")
    if not isinstance(requests, list) or not requests:
        return error(ctx, 400, "invalid_request", "Send {\"requests\": [...]} with at least one sub-request.")
    if len(requests) > MAX_REQUESTS:
        return error(ctx, 400, "invalid_request", f"A batch holds at most {MAX_REQUESTS} sub-requests.")
    dispatch = vulnerable_dispatch if ctx.mode == "vulnerable" else secure_dispatch
    responses = []
    for index, item in enumerate(requests):
        if not isinstance(item, dict):
            return error(ctx, 400, "invalid_request", "Each sub-request is an object with method and path.")
        ref = str(item.get("id") or index + 1)
        method, path = str(item.get("method") or "GET").upper(), str(item.get("path") or "")
        if method != "GET":
            responses.append({"id": ref, "status": 405, "body": {"error": {
                "code": "method_not_allowed", "message": "Batched sub-requests must be GET."}}})
            continue
        try:
            card = dispatch(ctx, path)
        except SubRequestError as exc:
            responses.append({"id": ref, "status": exc.status,
                              "body": {"error": {"code": exc.code, "message": exc.message}}})
            continue
        responses.append({"id": ref, "status": 200, "body": {"card": card}})
    return reply({"responses": responses})
