"""Shared pieces of the REST v2 operations (PLAN §13): JSON replies in the ``{status, content_type, body}`` form
that the portal relays unchanged, and the JSON body reader."""
from __future__ import annotations

import json

from ..common import OpContext

JSON_TYPE = "application/json"


def reply(payload: dict, status: int = 200) -> dict:
    return {"status": status, "content_type": JSON_TYPE, "body": json.dumps(payload, ensure_ascii=False)}


def error(ctx: OpContext, status: int, code: str, message: str, kind: str = "bad_request") -> dict:
    ctx.error_kind = kind
    return reply({"error": {"code": code, "message": message}}, status)


class BadBody(Exception):
    pass


def json_body(ctx: OpContext) -> dict:
    """The request body as a JSON object (the portal relays it as text)."""
    try:
        value = json.loads(ctx.param("body") or "null")
    except ValueError:
        raise BadBody("The request body is not valid JSON.") from None
    if not isinstance(value, dict):
        raise BadBody("The request body must be a JSON object.")
    return value
