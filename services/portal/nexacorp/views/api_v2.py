"""The Workplace REST API: JSON over HTTP for the mobile app and partners (``/api/v2``), plus the retired v1
routes that older app releases still call (``/api/v1``).

The portal authenticates the caller and relays the request as text (path and query parameters, the raw body and
its content type) to the data service that owns the data. The service parses the body and builds the JSON answer,
which comes back as ``{status, content_type, body}`` and is returned unchanged. The API edge forwards only GET and
POST. Clients send PUT, PATCH and DELETE as POST with ``X-HTTP-Method-Override`` (see ``MethodOverride``).
"""
from __future__ import annotations

import datetime as dt
import hmac
import json

from flask import Blueprint, Response, g, request

from .. import auth, openapi, services
from ..config import API_TOKEN_LIFETIME

bp = Blueprint("api_v2", __name__, url_prefix="/api")

JSON_TYPE = "application/json"
MAX_BODY = 64 * 1024
EDGE_METHODS = ("GET", "POST", "HEAD", "OPTIONS")
STATUS_FOR = {"bad_request": 400, "validation": 400, "unauthorized": 401, "invalid_credentials": 401,
              "forbidden": 403, "not_found": 404, "rate_limited": 429}
MESSAGES = {400: "The request could not be processed.", 401: "Authentication required.",
            403: "Your account can't use this endpoint.", 404: "Nothing matches that request.",
            405: "Method not allowed.", 415: "Unsupported media type.", 429: "Too many requests. Try again later.",
            500: "The request could not be completed."}


class MethodOverride:
    """WSGI middleware for the API edge: a POST to /api/v2 with ``X-HTTP-Method-Override: PUT|PATCH|DELETE`` is
    routed as that method. The method the client really sent is kept for the edge rule in ``_edge``."""

    def __init__(self, app):
        self.app = app

    def __call__(self, environ, start_response):
        path = environ.get("PATH_INFO", "")
        if path == "/api/v2" or path.startswith("/api/v2/"):
            method = environ.get("REQUEST_METHOD", "GET").upper()
            environ["nexacorp.edge_method"] = method
            override = environ.get("HTTP_X_HTTP_METHOD_OVERRIDE", "").strip().upper()
            if method == "POST" and override in ("PUT", "PATCH", "DELETE"):
                environ["REQUEST_METHOD"] = override
        return self.app(environ, start_response)


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str | None = None):
        super().__init__(code)
        self.status, self.code, self.message = status, code, message or MESSAGES.get(status, MESSAGES[500])


def json_error(status: int, code: str, message: str | None = None) -> Response:
    body = json.dumps({"error": {"code": code, "message": message or MESSAGES.get(status, MESSAGES[500])}})
    resp = Response(body, status=status, content_type=JSON_TYPE)
    if status == 405:
        resp.headers["Allow"] = "GET, POST"
    return resp


@bp.errorhandler(ApiError)
def _api_error(exc: ApiError):
    return json_error(exc.status, exc.code, exc.message)


@bp.before_request
def _edge():
    if request.environ.get("nexacorp.edge_method", "GET") not in EDGE_METHODS:
        return json_error(405, "method_not_allowed")
    return None


# ------------------------------------------------------------------------------------------ helpers
def _authenticate(kinds: tuple = ("employee",)) -> dict:
    header = request.headers.get("Authorization", "")
    token = header[7:].strip() if header[:7].lower() == "bearer " else request.headers.get("X-NexaCorp-Token", "")
    actor = None
    if token:
        actor = auth.actor_for_token(token)
    elif auth.current_actor():
        sess, sent = g.get("sess"), request.headers.get("X-CSRF-Token", "")
        safe = request.method in ("GET", "HEAD")
        if safe or (sess is not None and sent and hmac.compare_digest(sent, sess["csrf"])):
            actor = auth.current_actor()
    if actor is None:
        raise ApiError(401, "unauthorized")
    if actor.get("kind") not in kinds:
        raise ApiError(403, "forbidden")
    g.actor = actor
    return actor


def _raw_body() -> str:
    raw = request.get_data(cache=True)
    if len(raw) > MAX_BODY:
        raise ApiError(413, "too_large", "The body is larger than 64 KB.")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ApiError(400, "bad_request", "The request body must be UTF-8 encoded.") from None


def _json_body() -> str:
    if request.mimetype != JSON_TYPE:
        raise ApiError(415, "unsupported_media_type", "Send the body as application/json.")
    return _raw_body()


def _failed(res: services.OpResult) -> Response:
    kind = res.kind or "internal"
    status = STATUS_FOR.get(kind, 500)
    return json_error(status, kind if status < 500 else "internal", res.message or None)


def _relay(res: services.OpResult) -> Response:
    if not res.ok:
        return _failed(res)
    result = res.result
    try:
        status = int(result.get("status") or 200)
    except (TypeError, ValueError):
        status = 200
    if not 200 <= status <= 599:
        status = 200
    return Response(str(result.get("body") or ""), status=status, content_type=JSON_TYPE)


def _op(service: str, name: str, params: dict) -> Response:
    return _relay(services.op(service, name, params, trigger="api"))


def _clearance() -> str:
    return auth.clearance(g.get("actor"))


# ------------------------------------------------------------------------------------------ documents
@bp.get("/v2")
def index():
    return Response(json.dumps(openapi.INDEX), content_type=JSON_TYPE)


@bp.get("/v2/openapi.json")
def openapi_document():
    return Response(json.dumps(openapi.document(request.host_url), indent=2), content_type=JSON_TYPE)


@bp.get("/v2/api-docs")
def api_docs():
    # The unfiltered document the build generates; the published openapi.json is filtered from it.
    return Response(json.dumps(openapi.document(request.host_url, internal=True), indent=2), content_type=JSON_TYPE)


# ------------------------------------------------------------------------------------------ directory (people)
@bp.get("/v2/sites")
def sites():
    _authenticate()
    stats = services.data("people", "stats")
    return Response(json.dumps({"sites": [{"code": s.get("code"), "name": s.get("name"), "employees": s.get("employees")}
                                          for s in stats.get("sites") or []]}), content_type=JSON_TYPE)


@bp.get("/v2/sites/<site>/employees")
def site_employees(site: str):
    _authenticate()
    return _op("people", "rest.site_employees", {"site": site})


@bp.get("/v2/employees/<employee_id>/card")
def employee_card(employee_id: str):
    _authenticate()
    return _op("people", "rest.employee_card", {"id": employee_id})


@bp.post("/v2/batch")
def batch():
    _authenticate()
    return _op("people", "rest.batch", {"body": _json_body()})


@bp.get("/v2/internal/headcount")
def internal_headcount():
    _authenticate()
    return _op("people", "rest.internal_headcount", {k: request.args.get(k, "") for k in ("where", "department", "site")})


@bp.post("/v2/briefings/<briefing_id>/open")
def briefing_open(briefing_id: str):
    _authenticate()
    return _op("people", "rest.briefing_open", {"id": briefing_id, "body": _json_body()})


# ------------------------------------------------------------------------------------------ crm
@bp.post("/v2/partner/sessions")
def partner_session():
    body = _json_body()
    res = services.op("crm", "rest.partner_session", {"body": body}, actor=None, trigger="api")
    account = res.result.get("account") if res.ok else None
    if not isinstance(account, dict) or not account.get("id"):
        if res.ok or res.kind == "invalid_credentials":
            return json_error(401, "invalid_credentials", "The account number or PIN is incorrect.")
        return _failed(res)
    actor = auth.customer_actor(account)
    raw, expires = auth.create_token(actor, "Partner API session", "api", API_TOKEN_LIFETIME)
    services.audit("crm", "api.partner_session", f"account={actor['number']}", actor["id"])
    stamp = dt.datetime.fromtimestamp(expires, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return Response(json.dumps({"token": raw, "expires": stamp, "token_type": "Bearer",
                                "account": {"number": actor["number"], "company": actor["display"]}}),
                    status=201, content_type=JSON_TYPE)


@bp.get("/v2/partner/account")
def partner_account():
    actor = _authenticate(kinds=("customer",))
    portal = services.data("crm", "customer_portal", {"account_id": actor["id"]})
    account = portal.get("account") or {}
    manager = portal.get("account_manager") or {}
    return Response(json.dumps({"account": {"number": account.get("number"), "company": account.get("company"),
                                            "customer": account.get("customer"), "email": account.get("email")},
                                "account_manager": manager.get("name"),
                                "open_invoices": [i for i in portal.get("invoices") or [] if i.get("status") != "paid"]}),
                    content_type=JSON_TYPE)


@bp.get("/v2/customers/<customer_id>/balance")
def customer_balance(customer_id: str):
    _authenticate()
    return _op("crm", "rest.customer_balance", {"id": customer_id})


@bp.get("/v1/customer-balance")
def v1_customer_balance():
    _authenticate()
    return _op("crm", "rest.v1_customer_balance", {"customer": request.args.get("customer", "")})


@bp.route("/v2/me/territory", methods=["GET", "PUT"])
def territory():
    _authenticate()
    if request.method == "PUT":
        return _op("crm", "rest.territory_set", {"body": _json_body()})
    return _op("crm", "rest.territory_get", {})


@bp.get("/v2/me/pipeline")
def pipeline():
    _authenticate()
    return _op("crm", "rest.my_pipeline", {})


# ------------------------------------------------------------------------------------------ records (intranet)
@bp.get("/v2/departments")
def departments():
    _authenticate()
    listing = services.data("intranet", "departments_list")
    return Response(json.dumps({"departments": [{"code": d.get("code"), "name": d.get("name")}
                                                for d in listing.get("departments") or []]}), content_type=JSON_TYPE)


@bp.get("/v2/departments/<code>")
def department(code: str):
    _authenticate()
    return _op("intranet", "rest.department", {"code": code, "fields": request.args.get("fields", "")})


@bp.get("/v2/documents")
def documents_feed():
    _authenticate()
    params = {k: request.args.get(k, "") for k in ("type", "limit", "cursor")}
    params["clearance"] = _clearance()
    return _op("intranet", "rest.documents_feed", params)


@bp.post("/v2/documents/<document_id>/release")
def document_release(document_id: str):
    _authenticate()
    return _op("intranet", "rest.documents_release", {"id": document_id, "body": _json_body()})


@bp.post("/v2/documents/search")
def documents_search():
    _authenticate()
    body = _raw_body()
    return _op("intranet", "rest.documents_search",
               {"content_type": request.mimetype, "body": body, "clearance": _clearance()})
