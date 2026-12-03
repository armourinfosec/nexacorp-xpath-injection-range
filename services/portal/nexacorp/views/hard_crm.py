"""Very Hard and Insane labs whose data the crm service owns (PLAN §14): their REST routes, pages and, later,
SOAP endpoints. One module per data service, so each service's labs are added without touching the others'.

- `bp`: the routes (REST routes reuse the helpers in `api_v2`: `_authenticate`, `_op`, `json_error`).
- `OPENAPI_PATHS`: documented REST paths, merged into /api/v2/openapi.json. Undocumented routes stay out.
- `NAV_ITEMS`: (section title, (label, path, permission or None, icon)) entries for the sidebar.
- `SOAP_SERVICES`: name -> soap.Endpoint for new SOAP services (SOAP phase); their WSDLs go in
  nexacorp/wsdl/<name>.wsdl.
- `SOAP_DOCS`: rows (name, purpose, authentication, versions) for /developers/soap, only for services that are documented there.

Routes here:
- GET /api/v2/customers/<id>/statements: invoices from a year or a month on. Clients released before app 5.0 still
  send ``Accept: application/vnd.nexacorp.v1+json`` and get the v1 media type back.
- POST /api/v2/oauth/token (OAuth 2.0 client credentials, form-encoded or HTTP Basic) and
  GET /api/v2/partners/admin/accounts (an integration token with the partners:admin scope).
- /admin/integrations: the registered API clients (report authors).
- /analytics/digests and /analytics/digests/<id>: e-mail digests (analytics team). The page's script saves digests
  through POST /api/v1/digests[/<id>]; GET and POST /api/v2/digests are the current API.
- POST /api/v2/forecasts/<id>/unlock: a board forecast's pack for its unlock code.
- /customers/credit-control and /customers/credit-control/<id>: Credit control (analytics team): the overdue
  accounts still with Credit Control, and an account's credit file.
- /customers/partners: Partner network (CRM users): the resellers, their channel managers and the accounts they
  manage, and how the channel desk works with them.

Partner GraphQL fields of these labs are in nexacorp/graphql/partners.hard-crm.graphql (and .json): creditCheck,
creditNotes, fileClaim, importRemittance, impersonateReseller and resellerAccounts.

SOAP services here: TreasuryServices (FindFacility, ReleaseFacility; documented on /developers/soap) and
CreditControl (ListOverdueAccounts, GetEscalationSummary; used by the collections system, linked from the Credit
control page).
"""
from __future__ import annotations

import base64
import binascii
import json
from urllib.parse import unquote_plus, urlsplit

from flask import Blueprint, Response, abort, render_template, request

from .. import auth, services
from . import api_v2, dicts
from .soap import Endpoint
from .api_v2 import ApiError, JSON_TYPE, _authenticate, _failed, _json_body, json_error

bp = Blueprint("hard_crm", __name__)

V1_TYPE = "application/vnd.nexacorp.v1+json"
FORM_TYPE = "application/x-www-form-urlencoded"
TOKEN_LIFETIME = 3600

TREASURY = "urn:nexacorp:treasury:2025#"
CREDIT = "urn:nexacorp:creditcontrol:2024#"
REGIONS = ("UKI", "EMEA", "NA", "APAC")

NAV_ITEMS: list = [
    ("Analytics", ("Email digests", "/analytics/digests", "analytics", "mail")),
    ("Admin", ("Integrations", "/admin/integrations", "reports", "key")),
    ("Customers", ("Credit control", "/customers/credit-control", "analytics", "clock")),
    ("Customers", ("Partner network", "/customers/partners", "customers", "users")),
]
SOAP_SERVICES: dict = {
    "TreasuryServices": Endpoint("crm", True, {
        TREASURY + "FindFacility": "soap.treasury_find_facility",
        TREASURY + "ReleaseFacility": "soap.treasury_release_facility",
    }),
    "CreditControl": Endpoint("crm", True, {
        CREDIT + "ListOverdueAccounts": "soap.credit_list_overdue",
        CREDIT + "GetEscalationSummary": "soap.credit_escalation_summary",
    }),
}
SOAP_DOCS: list = [
    ("TreasuryServices", "Syndicated loan facilities and drawdown release for the payments hub", "API token",
     "SOAP 1.1"),
]


@bp.before_request
def _api_edge():
    """The API edge's rules apply to these REST routes as to the rest of /api."""
    if request.path.startswith("/api/"):
        return api_v2._edge()
    return None


bp.register_error_handler(ApiError, api_v2._api_error)


def _relay(res: services.OpResult) -> Response:
    """The service's answer, unchanged, in the media type it chose (JSON or the v1 media type)."""
    if not res.ok:
        return _failed(res)
    result = res.result
    try:
        status = int(result.get("status") or 200)
    except (TypeError, ValueError):
        status = 200
    if not 200 <= status <= 599:
        status = 200
    ctype = V1_TYPE if result.get("content_type") == V1_TYPE else JSON_TYPE
    return Response(str(result.get("body") or ""), status=status, content_type=ctype)


def _op(name: str, params: dict, actor=services._CURRENT) -> Response:
    return _relay(services.op("crm", name, params, actor=actor, trigger="api"))


# ------------------------------------------------------------------------------------------ statements
@bp.get("/api/v2/customers/<customer_id>/statements")
def customer_statements(customer_id: str):
    _authenticate()
    return _op("rest.customer_statements", {"id": customer_id, "from": request.args.get("from", ""),
                                            "accept": request.headers.get("Accept", "")})


# ------------------------------------------------------------------------------------------ partner integrations
def _oauth_error(status: int, error: str, description: str) -> Response:
    resp = Response(json.dumps({"error": error, "error_description": description}), status=status,
                    content_type=JSON_TYPE)
    resp.headers["Cache-Control"] = "no-store"
    if status == 401:
        resp.headers["WWW-Authenticate"] = 'Basic realm="NexaCorp API"'
    return resp


def _client_credentials() -> tuple[str, str]:
    """client_id and client_secret from HTTP Basic (RFC 6749 §2.3.1) or from the form body."""
    header = request.headers.get("Authorization", "")
    if header[:6].lower() == "basic ":
        try:
            decoded = base64.b64decode(header[6:].strip(), validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            return "", ""
        user, _, password = decoded.partition(":")
        return unquote_plus(user), unquote_plus(password)
    return request.form.get("client_id", ""), request.form.get("client_secret", "")


@bp.post("/api/v2/oauth/token")
def oauth_token():
    if request.mimetype != FORM_TYPE:
        return _oauth_error(400, "invalid_request", "Send the request as application/x-www-form-urlencoded.")
    client_id, client_secret = _client_credentials()
    params = {"grant_type": request.form.get("grant_type", ""), "client_id": client_id,
              "client_secret": client_secret}
    inputs = dict(params, client_secret="[sent]" if client_secret else "")
    res = services.op("crm", "rest.oauth_token", params, actor=None, trigger="api", inputs=inputs)
    if not res.ok:
        if res.kind in ("validation", "bad_request"):
            return _oauth_error(400, "invalid_request", res.message or "The request is not valid.")
        return _failed(res)
    try:
        status = int(res.result.get("status") or 200)
        body = json.loads(str(res.result.get("body") or "{}"))
    except (TypeError, ValueError):
        return json_error(500, "internal")
    client = body.get("client") if isinstance(body, dict) else None
    if status != 200 or not isinstance(client, dict) or not client.get("id"):
        error = body.get("error") if isinstance(body, dict) else None
        description = body.get("error_description") if isinstance(body, dict) else None
        return _oauth_error(status if 400 <= status < 500 else 401, str(error or "invalid_client"),
                            str(description or "Client authentication failed."))
    scope = str(client.get("scope") or "")
    actor = {"id": str(client["id"]), "kind": "integration", "display": str(client.get("name") or client["id"]),
             "reseller": str(client.get("reseller") or ""), "roles": scope.split()}
    raw, _expires = auth.create_token(actor, f"OAuth client {actor['id']}", "oauth", TOKEN_LIFETIME)
    services.audit("crm", "api.oauth_token", f"client={actor['id']}", actor["id"])
    resp = Response(json.dumps({"access_token": raw, "token_type": "Bearer", "expires_in": TOKEN_LIFETIME,
                                "scope": scope}), content_type=JSON_TYPE)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.get("/api/v2/partners/admin/accounts")
def partner_admin_accounts():
    _authenticate(kinds=("integration",))
    return _op("rest.partner_admin_accounts", {"tier": request.args.get("tier", "")})


@bp.get("/admin/integrations")
@auth.gate_required("reports")
def integrations():
    res = services.op("crm", "integrations.clients", {})
    error = None if res.ok else "The integration list is not available right now."
    endpoint = urlsplit(str(res.result.get("token_endpoint") or "")).path
    return render_template("hard/crm/integrations.html", clients=dicts(res.result.get("clients")),
                           token_endpoint=endpoint, error=error)


# ------------------------------------------------------------------------------------------ digests and forecasts
@bp.route("/api/v2/digests", methods=["GET", "POST"])
def digests_api():
    _authenticate()
    if request.method == "POST":
        return _op("rest.digest_create", {"body": _json_body()})
    return _op("rest.digests_list", {})


@bp.post("/api/v1/digests")
@bp.post("/api/v1/digests/<digest_id>")
def v1_digest_save(digest_id: str = ""):
    _authenticate()
    return _op("rest.v1_digest_save", {"id": digest_id, "body": _json_body()})


@bp.post("/api/v2/forecasts/<forecast_id>/unlock")
def forecast_unlock(forecast_id: str):
    _authenticate()
    return _op("rest.forecast_unlock", {"id": forecast_id, "body": _json_body()})


@bp.get("/analytics/digests")
@auth.gate_required("analytics")
def digests():
    res = services.op("crm", "digests.list", {})
    error = None if res.ok else "Your digests are not available right now."
    segments = [s for s in res.result.get("segments") or [] if isinstance(s, str)] or \
        ["Standard", "Silver", "Gold", "Strategic"]
    return render_template("hard/crm/digests.html", digests=dicts(res.result.get("digests")), segments=segments,
                           error=error)


@bp.get("/analytics/digests/<digest_id>")
@auth.gate_required("analytics")
def digest(digest_id: str):
    res = services.op("crm", "digests.preview", {"id": digest_id})
    if not res.ok:
        if res.kind in ("not_found", "validation"):
            abort(404)
        if res.kind == "forbidden":
            abort(403)
        abort(503)
    item = res.result.get("digest") if isinstance(res.result.get("digest"), dict) else {}
    matches = res.result.get("matches")
    return render_template("hard/crm/digest.html", digest=item,
                           matches=matches if isinstance(matches, int) and not isinstance(matches, bool) else None,
                           segments=["Standard", "Silver", "Gold", "Strategic"])


# ------------------------------------------------------------------------------------------ credit control
@bp.get("/customers/credit-control")
@auth.gate_required("analytics")
def credit_control():
    region = request.args.get("region", "")
    region = region if region in REGIONS else ""
    res = services.op("crm", "credit.overview", {"region": region})
    error = None if res.ok else "Credit control is not available right now."
    regions = res.result.get("regions") if isinstance(res.result.get("regions"), dict) else {}
    escalated = res.result.get("escalated")
    return render_template("hard/crm/credit_control.html", accounts=dicts(res.result.get("accounts")),
                           region=region, regions=[(r, regions.get(r)) for r in REGIONS],
                           escalated=escalated if isinstance(escalated, int) else None,
                           as_of=str(res.result.get("as_of") or ""), error=error)


@bp.get('/customers/credit-control/<re("C-[0-9]{5}"):customer_id>')
@auth.gate_required("analytics")
def credit_file(customer_id: str):
    res = services.op("crm", "credit.file", {"id": customer_id})
    if not res.ok:
        if res.kind in ("not_found", "validation"):
            abort(404)
        if res.kind == "forbidden":
            abort(403)
        abort(503)
    collection = res.result.get("collection")
    review = res.result.get("credit_review")
    return render_template("hard/crm/credit_file.html", account=res.result,
                           collection=collection if isinstance(collection, dict) else None,
                           review=review if isinstance(review, dict) else None,
                           invoices=dicts(res.result.get("overdue_invoices")))


# ------------------------------------------------------------------------------------------ partner network
@bp.get("/customers/partners")
@auth.gate_required("customers")
def partner_network():
    res = services.op("crm", "channel.partners", {})
    error = None if res.ok else "The partner network is not available right now."
    return render_template("hard/crm/partners.html", resellers=dicts(res.result.get("resellers")),
                           programme=str(res.result.get("programme") or "NexaCorp Partner Network"),
                           desk=str(res.result.get("desk") or "Channel Partnerships"), error=error)


# ------------------------------------------------------------------------------------------ OpenAPI
def _json(schema: dict, description: str = "OK") -> dict:
    return {"description": description, "content": {"application/json": {"schema": schema}}}


def _err(description: str) -> dict:
    return _json({"$ref": "#/components/schemas/Error"}, description)


STATEMENT = {"type": "object", "properties": {
    "customer": {"type": "string"}, "name": {"type": "string"}, "from": {"type": "string"},
    "currency": {"type": "string"}, "total": {"type": "number"},
    "lines": {"type": "array", "items": {"type": "object", "properties": {
        "invoice": {"type": "string"}, "issued": {"type": "string", "format": "date"},
        "amount": {"type": "number"}, "status": {"type": "string"}}}}}}
DIGEST = {"type": "object", "properties": {
    "id": {"type": "string"}, "name": {"type": "string"},
    "segment": {"type": "string", "enum": ["Standard", "Silver", "Gold", "Strategic"]},
    "schedule": {"type": "string", "example": "Mondays 07:00"}, "created": {"type": "string"},
    "updated": {"type": "string", "nullable": True}}}
OAUTH_ERROR = {"type": "object", "properties": {"error": {"type": "string"},
                                                "error_description": {"type": "string"}}}

OPENAPI_PATHS: dict = {
    "/customers/{id}/statements": {"get": {
        "tags": ["Customers"], "summary": "A customer's invoices issued from a year or a month on",
        "operationId": "getCustomerStatement",
        "description": "Clients released before app 5.0 request the v1 media type "
                       "(`Accept: application/vnd.nexacorp.v1+json`); the body is the same.",
        "parameters": [{"name": "id", "in": "path", "required": True, "description": "Customer id",
                        "schema": {"type": "string"}, "example": "C-20402"},
                       {"name": "from", "in": "query", "required": False,
                        "description": "A year (2026) or a month (2026-03). Leave it out for every invoice.",
                        "schema": {"type": "string"}, "example": "2026"}],
        "responses": {"200": {"description": "OK", "content": {
            "application/json": {"schema": STATEMENT},
            V1_TYPE: {"schema": STATEMENT}}},
            "400": _err("Invalid request"), "401": _err("Authentication required"), "404": _err("Not found")}}},
    "/oauth/token": {"post": {
        "tags": ["Partners"], "summary": "Get an access token for an API client (OAuth 2.0 client credentials)",
        "operationId": "createClientToken", "security": [],
        "description": "Send the client id and secret as HTTP Basic credentials or in the form body. Clients are "
                       "registered by the Platform team.",
        "requestBody": {"required": True, "content": {FORM_TYPE: {"schema": {
            "type": "object", "required": ["grant_type"], "properties": {
                "grant_type": {"type": "string", "enum": ["client_credentials"]},
                "client_id": {"type": "string"}, "client_secret": {"type": "string"}}}}}},
        "responses": {"200": _json({"type": "object", "properties": {
            "access_token": {"type": "string"}, "token_type": {"type": "string", "example": "Bearer"},
            "expires_in": {"type": "integer"}, "scope": {"type": "string"}}}),
            "400": _json(OAUTH_ERROR, "Invalid request"), "401": _json(OAUTH_ERROR, "Client authentication failed")}}},
    "/partners/admin/accounts": {"get": {
        "tags": ["Partners"], "summary": "Customer accounts your reseller manages (scope partners:admin)",
        "operationId": "listResellerAccounts",
        "parameters": [{"name": "tier", "in": "query", "required": False, "description": "Partner tier",
                        "schema": {"type": "string", "enum": ["Gold", "Silver", "Registered"]}}],
        "responses": {"200": _json({"type": "object", "properties": {
            "reseller": {"type": "object"}, "tier": {"type": "string", "nullable": True},
            "count": {"type": "integer"}, "accounts": {"type": "array", "items": {"type": "object"}}}}),
            "400": _err("Invalid request"), "401": _err("Authentication required"), "403": _err("Not allowed")}}},
    "/digests": {
        "get": {"tags": ["Customers"], "summary": "Your e-mail digests", "operationId": "listDigests",
                "responses": {"200": _json({"type": "object", "properties": {
                    "digests": {"type": "array", "items": DIGEST}}}),
                    "401": _err("Authentication required"), "403": _err("Not allowed")}},
        "post": {"tags": ["Customers"], "summary": "Create an e-mail digest", "operationId": "createDigest",
                 "requestBody": {"required": True, "content": {"application/json": {"schema": {
                     "type": "object", "required": ["name", "segment", "schedule"], "properties": {
                         "name": {"type": "string"}, "segment": DIGEST["properties"]["segment"],
                         "schedule": {"type": "string", "example": "Mondays 07:00"}}}}}},
                 "responses": {"201": _json(DIGEST, "Created"), "400": _err("Invalid request"),
                               "401": _err("Authentication required"), "403": _err("Not allowed"),
                               "415": _err("Unsupported media type")}}},
    "/forecasts/{id}/unlock": {"post": {
        "tags": ["Records"], "summary": "Open a board forecast's pack with its unlock code",
        "operationId": "unlockForecast",
        "parameters": [{"name": "id", "in": "path", "required": True, "description": "Forecast id",
                        "schema": {"type": "string"}, "example": "FY2026"}],
        "requestBody": {"required": True, "content": {"application/json": {"schema": {
            "type": "object", "required": ["code"], "properties": {"code": {
                "type": "string", "pattern": "^[A-HJ-NP-Z2-9]{8}$",
                "description": "The forecast's unlock code, from the board secretary"}}}}}},
        "responses": {"200": _json({"type": "object", "properties": {
            "forecast": {"type": "object"}, "board_pack": {"type": "object", "properties": {
                "reference": {"type": "string"}, "pages": {"type": "integer"}}}}}),
            "400": _err("Invalid request"), "401": _err("Authentication required"),
            "403": _err("Wrong unlock code"), "404": _err("Not found"), "429": _err("Too many attempts")}}},
}
