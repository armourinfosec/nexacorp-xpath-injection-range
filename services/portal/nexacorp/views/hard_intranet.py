"""Very Hard and Insane labs whose data the intranet service owns (PLAN §14): their REST routes, pages and, later,
SOAP endpoints. One module per data service, so each service's labs are added without touching the others'.

- `bp`: the routes (REST routes reuse the helpers in `api_v2`: `_authenticate`, `_op`, `json_error`).
- `OPENAPI_PATHS`: documented REST paths, merged into /api/v2/openapi.json. Undocumented routes stay out.
- `NAV_ITEMS`: (section title, (label, path, permission or None, icon)) entries for the sidebar.
- `SOAP_SERVICES`: name -> soap.Endpoint for new SOAP services (SOAP phase); their WSDLs go in
  nexacorp/wsdl/<name>.wsdl.
- `SOAP_DOCS`: rows (name, purpose, authentication, versions) for /developers/soap, only for services that are documented there.

REST routes (Workplace API v2, relayed to the intranet service as text, answered with its JSON unchanged):

- POST /api/v2/documents/import-preview: the records import preview. JSON, or the scanning vendor's export
  (``application/vnd.nexacorp.records+xml``); the body is relayed as text with its media type.
- GET /api/v2/archives, /api/v2/archives/index?series=, /api/v2/archives/boxes/<box>/<section>?desk=: the
  Records Centre. Only /archives is in the OpenAPI document; its replies link to the others (``_links``).

SOAP (/soap/RecordsArchive, the Records Centre's RPC/encoded interface; the envelope is relayed as text and the
intranet service writes the reply): CheckRetention, ReleaseArchive, GetBoxManifest, GetSealedIndex, GetMyAlerts and
LiftHold. /developers/soap lists the service; its operations are described in the WSDL.

Pages: /settings/alerts, the signed-in employee's record alert keyword (read back by GetMyAlerts).
"""
from __future__ import annotations

from flask import Blueprint, redirect, render_template, request

from .. import auth, openapi, services
from . import api_v2, error_text
from .soap import Endpoint

bp = Blueprint("hard_intranet", __name__)
bp.register_error_handler(api_v2.ApiError, api_v2._api_error)
bp.before_request(api_v2._edge)

VENDOR_TYPE = "application/vnd.nexacorp.records+xml"


# ------------------------------------------------------------------------------------------ records import
@bp.post("/api/v2/documents/import-preview")
def records_import_preview():
    api_v2._authenticate()
    body = api_v2._raw_body()
    return api_v2._op("intranet", "rest.records_import_preview",
                      {"content_type": request.mimetype, "body": body, "clearance": api_v2._clearance()})


# ------------------------------------------------------------------------------------------ records centre
@bp.get("/api/v2/archives")
def archives():
    api_v2._authenticate()
    return api_v2._op("intranet", "rest.archives_series", {})


@bp.get("/api/v2/archives/index")
def archives_index():
    api_v2._authenticate()
    return api_v2._op("intranet", "rest.archives_index", {"series": request.args.get("series", "")})


@bp.get("/api/v2/archives/boxes/<box>/<section>")
def archive_box_section(box: str, section: str):
    api_v2._authenticate()
    return api_v2._op("intranet", "rest.archive_box_section",
                      {"box": box, "section": section, "desk": request.args.get("desk", "")})


# ------------------------------------------------------------------------------------------ OpenAPI
_RECORD = {"type": "object", "required": ["label", "department"], "properties": {
    "label": {"type": "string", "pattern": "^[A-Za-z0-9 .,:()&/-]{1,30}$", "example": "Reporting Toolkit Guide"},
    "department": {"type": "string", "description": "Department code (GET /departments)", "example": "FIN"}}}
_PREVIEW = {"type": "object", "properties": {
    "batch": {"type": "object", "properties": {k: {"type": "integer"} for k in ("records", "duplicates", "new")}},
    "records": {"type": "array", "items": {"type": "object", "properties": {
        "line": {"type": "integer"}, "label": {"type": "string"}, "department": {"type": "string"},
        "status": {"type": "string", "enum": ["new", "duplicate"]},
        "matches": {"type": "array", "items": openapi.DOCUMENT}}}}}}
_LINK = {"type": "object", "properties": {"href": {"type": "string"}, "templated": {"type": "boolean"}}}

OPENAPI_PATHS: dict = {
    "/documents/import-preview": {"post": {
        "tags": ["Records"], "summary": "Preview a records import", "operationId": "previewRecordsImport",
        "description": "Checks a batch of scanned records before they are imported: for each record, the registry "
                       "documents of the same department whose title starts with the record's label. At most 20 "
                       "records per batch.",
        "requestBody": {"required": True, "content": {
            "application/json": {
                "schema": {"type": "object", "required": ["records"], "properties": {
                    "records": {"type": "array", "maxItems": 20, "items": _RECORD}}},
                "example": {"records": [{"label": "Reporting Toolkit Guide", "department": "FIN"},
                                        {"label": "Treasury forecast 2027", "department": "FIN"}]}},
            VENDOR_TYPE: {
                "schema": {"type": "string", "description": "Scanning vendor export"},
                "example": "<records>\n  <record>\n    <label>Reporting Toolkit Guide</label>\n"
                           "    <department>FIN</department>\n  </record>\n</records>"}}},
        "responses": {"200": openapi._json(_PREVIEW), **openapi._errors(400, 401, 415)}}},
    "/archives": {"get": {
        "tags": ["Records"], "summary": "Records Centre series", "operationId": "listArchiveSeries",
        "description": "Series of paper records held off site at the NexaCorp Records Centre, with the number of "
                       "open boxes in each. Replies are HAL documents: follow `_links`.",
        "responses": {"200": openapi._json({"type": "object", "properties": {
            "operator": {"type": "string"},
            "series": {"type": "array", "items": {"type": "object", "properties": {
                "code": {"type": "string"}, "name": {"type": "string"}, "boxes": {"type": "integer"}}}},
            "_links": {"type": "object", "additionalProperties": _LINK}}}),
            **openapi._errors(401)}}},
}
NAV_ITEMS: list = [("Documents", ("Record alerts", "/settings/alerts", None, "mail"))]

# ------------------------------------------------------------------------------------------ RecordsArchive (SOAP)
ARCHIVE = "urn:nexacorp:records-centre:2012#"
SOAP_SERVICES: dict = {
    "RecordsArchive": Endpoint("intranet", True, {
        ARCHIVE + "CheckRetention": "soap.archive_check_retention",
        ARCHIVE + "ReleaseArchive": "soap.archive_release",
        ARCHIVE + "GetBoxManifest": "soap.archive_box_manifest",
        ARCHIVE + "GetSealedIndex": "soap.archive_sealed_index",
        ARCHIVE + "GetMyAlerts": "soap.archive_my_alerts",
        ARCHIVE + "LiftHold": "soap.archive_lift_hold",
    }),
}
SOAP_DOCS: list = [
    ("RecordsArchive", "Records Centre retention checks, box manifests and deposit releases for the scanning "
                       "stations and the records-management integration", "API token", "SOAP 1.1"),
]


# ------------------------------------------------------------------------------------------ record alerts page
@bp.route("/settings/alerts", methods=["GET", "POST"])
@auth.employee_required
def record_alerts():
    keyword, error = "", None
    if request.method == "POST":
        keyword = request.form.get("keyword", "")
        res = services.op("intranet", "alerts.save", {"keyword": keyword})
        if res.ok:
            auth.flash("Your record alert is saved. You'll be e-mailed when a legal hold notice mentions it.")
            return redirect("/settings/alerts")
        error = error_text(res, "That keyword can't be saved. Try again in a moment.")
    res = services.op("intranet", "alerts.keyword", {})
    alert = res.result.get("alert") if res.ok and isinstance(res.result.get("alert"), dict) else None
    return render_template("hard/intranet/alerts.html", alert=alert, keyword=keyword, error=error,
                           unavailable=not res.ok)
