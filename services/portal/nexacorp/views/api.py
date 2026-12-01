"""The public XML API.

The portal only authenticates the caller and relays the raw request body (UTF-8 text, at most 64 KB)
to the service that owns the data; it never reads the XML itself. Responses come back as text and
are returned with the status and content type the service chose.
"""
from __future__ import annotations

import datetime as dt
import hmac

from flask import Blueprint, Response, g, request
from markupsafe import escape

from .. import auth, services
from ..config import API_TOKEN_LIFETIME

bp = Blueprint("api", __name__, url_prefix="/api")

XML_TYPES = ("application/xml", "text/xml")
XML_CONTENT_TYPE = "application/xml; charset=utf-8"
STATUS_FOR = {"bad_request": 400, "validation": 400, "unauthorized": 401, "invalid_credentials": 401,
              "forbidden": 403, "not_found": 404, "rate_limited": 429}
MESSAGES = {400: "The request could not be processed.", 401: "Authentication required.",
            403: "Your account can't use this endpoint.", 404: "Nothing matches that request.",
            429: "Too many requests. Try again later.", 500: "The request could not be completed."}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(code)
        self.status, self.code, self.message = status, code, message


def xml_error(status: int, code: str, message: str) -> Response:
    body = f'<?xml version="1.0" encoding="UTF-8"?>\n<error code="{escape(code)}">{escape(message)}</error>\n'
    return Response(body, status=status, content_type=XML_CONTENT_TYPE)


@bp.errorhandler(ApiError)
def _api_error(exc: ApiError):
    return xml_error(exc.status, exc.code, exc.message)


def _body() -> str:
    if request.mimetype not in XML_TYPES:
        raise ApiError(415, "unsupported_media_type", "Send the request body as application/xml.")
    raw = request.get_data(cache=True)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ApiError(400, "bad_request", "The request body must be UTF-8 encoded.") from None
    if not text.strip():
        raise ApiError(400, "bad_request", "The request body is empty.")
    return text


def _authenticate() -> dict:
    token = request.headers.get("X-NexaCorp-Token", "")
    actor = None
    if token:
        actor = auth.actor_for_token(token)
    else:
        sess, sent = g.get("sess"), request.headers.get("X-CSRF-Token", "")
        if sess is not None and auth.current_actor() and sent and hmac.compare_digest(sent, sess["csrf"]):
            actor = auth.current_actor()
    if actor is None:
        raise ApiError(401, "unauthorized", "Authentication required.")
    if actor.get("kind") != "employee":
        raise ApiError(403, "forbidden", "Your account can't use this endpoint.")
    g.actor = actor
    return actor


def _relay(result: dict) -> Response:
    try:
        status = int(result.get("status") or 200)
    except (TypeError, ValueError):
        status = 200
    if not 200 <= status <= 599:
        status = 200
    content_type = str(result.get("content_type") or "")
    if not content_type.split(";")[0].strip().lower() in XML_TYPES:
        content_type = XML_CONTENT_TYPE
    elif "charset" not in content_type.lower():
        content_type += "; charset=utf-8"
    return Response(str(result.get("body") or ""), status=status, content_type=content_type)


def _failed(res: services.OpResult) -> Response:
    kind = res.kind or "internal"
    status = STATUS_FOR.get(kind, 500)
    return xml_error(status, kind if status < 500 else "internal", res.message or MESSAGES.get(status, MESSAGES[500]))


@bp.post("/auth/token")
def token():
    body = _body()
    try:
        result = services.data("people", "api_token_request", {"body": body}, actor=None)
    except services.ServiceError as exc:
        status = STATUS_FOR.get(exc.kind, 500)
        if exc.kind == "invalid_credentials":
            return xml_error(401, "invalid_credentials", "Incorrect username or password.")
        return xml_error(status, exc.kind if status < 500 else "internal",
                         exc.message or MESSAGES.get(status, MESSAGES[500]))
    account = result.get("account")
    if not isinstance(account, dict) or not account.get("id"):
        return xml_error(401, "invalid_credentials", "Incorrect username or password.")
    actor = auth.employee_actor(account)
    raw, expires = auth.create_token(actor, "API sign-in", "api", API_TOKEN_LIFETIME)
    services.audit("people", "api.token.issued", f"username={actor['username']}", actor["id"])
    stamp = dt.datetime.fromtimestamp(expires, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = f'<?xml version="1.0" encoding="UTF-8"?>\n<tokenResponse token="{escape(raw)}" expires="{stamp}"/>\n'
    return Response(body, status=200, content_type=XML_CONTENT_TYPE)


@bp.post("/employees/search")
def employees_search():
    _authenticate()
    body = _body()
    res = services.op("people", "api.employees_search", {"body": body}, trigger="api")
    return _relay(res.result) if res.ok else _failed(res)


@bp.post("/documents/search")
def documents_search():
    actor = _authenticate()
    body = _body()
    res = services.op("intranet", "api.documents_search", {"body": body, "clearance": auth.clearance(actor)},
                      trigger="api")
    return _relay(res.result) if res.ok else _failed(res)


@bp.post("/reports/headcount")
def headcount():
    _authenticate()
    body = _body()
    try:
        result = services.data("people", "api_headcount", {"body": body})
    except services.ServiceError as exc:
        status = STATUS_FOR.get(exc.kind, 500)
        return xml_error(status, exc.kind if status < 500 else "internal",
                         exc.message or MESSAGES.get(status, MESSAGES[500]))
    return _relay(result)
