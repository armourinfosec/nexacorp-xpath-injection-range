"""Very Hard and Insane labs whose data the people service owns (PLAN §14): their REST routes, pages and, later,
SOAP endpoints. One module per data service, so each service's labs are added without touching the others'.

- `bp`: the routes (REST routes reuse the helpers in `api_v2`: `_authenticate`, `_op`, `json_error`).
- `OPENAPI_PATHS`: documented REST paths, merged into /api/v2/openapi.json. Undocumented routes stay out.
- `NAV_ITEMS`: (section title, (label, path, permission or None, icon)) entries for the sidebar.
- `SOAP_SERVICES`: name -> soap.Endpoint for new SOAP services (SOAP phase); their WSDLs go in
  nexacorp/wsdl/<name>.wsdl.
- `SOAP_DOCS`: rows (name, purpose, authentication, versions) for /developers/soap, only for services that are documented there.

Routes here:
- Facilities (door controllers and the facilities desk): /api/v2/facilities/...
- Skills matrix and learning vouchers: /api/v2/skills/matrix, /api/v2/learning/vouchers...
- Team exports for people managers: the /team/exports page and /api/v2/exports/... (not in the published
  OpenAPI document; the page documents them).
- Directory card: the /settings/directory-card page (the card, and how many colleagues share its team tag); the page's
  script saves changes with the Workplace GraphQL mutation updateDirectoryCard (graphql/workplace.hard-people.*).

SOAP services here:
- PayrollGateway (SOAP 1.2, API token): pay-run totals, starter imports, supervisor sessions and pay-run exports
  (nexacorp/wsdl/PayrollGateway.wsdl).
"""
from __future__ import annotations

import json

from flask import Blueprint, render_template, request

from .. import auth, services
from ..openapi import _errors, _json, _path_param, _query
from .api_v2 import ApiError, _api_error, _authenticate, _edge, _json_body, _op
from .soap import Endpoint

bp = Blueprint("hard_people", __name__)
bp.before_request(_edge)
bp.errorhandler(ApiError)(_api_error)

PAYROLL = "urn:nexacorp:payroll:2024#"
SOAP_SERVICES: dict = {
    "PayrollGateway": Endpoint("people", True, {
        PAYROLL + "GetPayRunTotal": "soap.payroll_payrun_total",
        PAYROLL + "ImportStarters": "soap.payroll_import_starters",
        PAYROLL + "OpenSupervisorSession": "soap.payroll_open_session",
        PAYROLL + "ExportPayRun": "soap.payroll_export_payrun",
    }),
}
SOAP_DOCS: list = [
    ("PayrollGateway", "Pay-run totals, starter imports and pay-run exports for the payroll bureau", "API token",
     "SOAP 1.2"),
]
NAV_ITEMS: list = [("People", ("Team exports", "/team/exports", "onboarding", "file")),
                   ("People", ("My directory card", "/settings/directory-card", None, "id"))]

EXPORT_COLUMNS = (("name", "Full name"), ("title", "Job title"), ("department", "Department"),
                  ("site", "Site code"), ("email", "E-mail"), ("extension", "Extension"), ("start", "Start date"))
SCHEMA_PATHS = ("contact/phone", "department/@ref", "location", "employment/grade", "employment/contract",
                "employment/fte")


def _manager(actor: dict) -> None:
    if not set(actor.get("roles") or []) & set(auth.GATES["onboarding"]):
        raise ApiError(403, "forbidden", "Team exports are available to people managers.")


# ------------------------------------------------------------------------------------------ facilities
@bp.get("/api/v2/facilities/sites/<site>/doors")
def facility_doors(site: str):
    _authenticate()
    return _op("people", "rest.facility_doors", {"site": site})


@bp.get("/api/v2/facilities/sites/<site>/badges/<badge>")
def badge_check(site: str, badge: str):
    _authenticate()
    params = {"site": site, "badge": badge}
    if "X-Badge-Zone" in request.headers:
        params["zone"] = request.headers.get("X-Badge-Zone", "")
    return _op("people", "rest.badge_check", params)


@bp.post("/api/v2/facilities/doors/<door>/override")
def door_override(door: str):
    _authenticate()
    return _op("people", "rest.door_override", {"door": door, "body": _json_body()})


# ------------------------------------------------------------------------------------------ skills and learning
@bp.get("/api/v2/skills/matrix")
def skills_matrix():
    _authenticate()
    return _op("people", "rest.skills_matrix", {k: request.args.get(k, "") for k in ("skill", "min_level")})


@bp.get("/api/v2/learning/vouchers")
def learning_vouchers():
    _authenticate()
    return _op("people", "rest.learning_vouchers", {})


@bp.post("/api/v2/learning/vouchers/<voucher_id>/redeem")
def voucher_redeem(voucher_id: str):
    _authenticate()
    return _op("people", "rest.voucher_redeem", {"id": voucher_id, "body": _json_body()})


# ------------------------------------------------------------------------------------------ team exports
@bp.get("/team/exports")
@auth.gate_required("onboarding")
def team_exports():
    res = services.op("people", "rest.team_export", {})
    rows, error = [], None
    try:
        payload = json.loads(str(res.result.get("body") or "{}")) if res.ok else {}
    except ValueError:
        payload = {}
    if res.ok and int(res.result.get("status") or 200) == 200:
        rows = payload.get("rows") or []
    else:
        error = "Your team export couldn't be loaded."
    return render_template("hard/people/team_exports.html", rows=rows, error=error, columns=EXPORT_COLUMNS,
                           schema_paths=SCHEMA_PATHS)


@bp.get("/settings/directory-card")
@auth.employee_required
def directory_card():
    res = services.op("people", "cards.mine", {})
    card = (res.result.get("card") if res.ok else None) or None
    team_mates = res.result.get("team_mates") if res.ok else None
    return render_template("hard/people/directory_card.html", card=card, team_mates=team_mates,
                           unavailable=not res.ok)


@bp.get("/api/v2/exports/team")
def team_export():
    _manager(_authenticate())
    return _op("people", "rest.team_export", {"fields": request.args.get("fields", "")})


@bp.get("/api/v2/exports/<batch>/status")
def export_status(batch: str):
    _manager(_authenticate())
    return _op("people", "rest.export_status", {"batch": batch, "approver": request.args.get("approver", "")})


@bp.post("/api/v2/exports/<batch>/release")
def export_release(batch: str):
    _manager(_authenticate())
    return _op("people", "rest.export_release", {"batch": batch, "body": _json_body()})


# ------------------------------------------------------------------------------------------ OpenAPI
DOOR = {"type": "object", "properties": {"id": {"type": "string"}, "name": {"type": "string"},
                                         "zone": {"type": "string"}}}
SITE = _path_param("site", "Site code: LDN-CW, MAN or TOR", "MAN")

OPENAPI_PATHS: dict = {
    "/facilities/sites/{site}/doors": {"get": {
        "tags": ["Facilities"], "summary": "Doors on a site's access control system", "operationId": "listDoors",
        "parameters": [SITE],
        "responses": {"200": _json({"type": "object", "properties": {
            "site": {"type": "string"}, "doors": {"type": "array", "items": DOOR}}}), **_errors(401, 404)}}},
    "/facilities/sites/{site}/badges/{badge}": {"get": {
        "tags": ["Facilities"], "summary": "Badge check (door controllers)", "operationId": "checkBadge",
        "description": "Door controllers call this before they open a door. 204 when the badge opens doors on the "
                       "site (in the zone, when the controller sends one), 404 otherwise. Controllers treat any "
                       "other answer as no access.",
        "parameters": [SITE, _path_param("badge", "Badge number", "B-71104"),
                       {"name": "X-Badge-Zone", "in": "header", "required": False,
                        "description": "Zone of the controller's door (from GET /facilities/sites/{site}/doors)",
                        "schema": {"type": "string"}, "example": "GEN"}],
        "responses": {"204": {"description": "The badge opens doors in the zone"}, **_errors(400, 401, 404)}}},
    "/facilities/doors/{door}/override": {"post": {
        "tags": ["Facilities"], "summary": "Emergency override (facilities desk)", "operationId": "overrideDoor",
        "description": "Releases a door for 10 seconds with the door's override code.",
        "parameters": [_path_param("door", "Door id", "MAN-ENT-1")],
        "requestBody": {"required": True, "content": {"application/json": {"schema": {
            "type": "object", "required": ["code"], "properties": {"code": {"type": "string"}}}}}},
        "responses": {"200": _json({"type": "object"}), **_errors(400, 401, 403, 404, 415, 429)}}},
    "/skills/matrix": {"get": {
        "tags": ["Learning"], "summary": "How many colleagues have a skill", "operationId": "skillsMatrix",
        "description": "Counts listed employees with the skill at the level or above. Values may use letters, "
                       "digits, spaces and . , : @ = ( ) [ ] * / < > + & # - (up to 100 characters).",
        "parameters": [_query("skill", "Skill name", example="ITIL 4"),
                       _query("min_level", "1 working, 2 advanced, 3 expert (default 1)", example="2")],
        "responses": {"200": _json({"type": "object", "properties": {
            "skill": {"type": "string"}, "min_level": {"type": "string"}, "employees": {"type": "integer"}}}),
            **_errors(400, 401)}}},
    "/learning/vouchers": {"get": {
        "tags": ["Learning"], "summary": "Certification vouchers", "operationId": "listVouchers",
        "responses": {"200": _json({"type": "object", "properties": {
            "vouchers": {"type": "array", "items": {"type": "object", "properties": {
                "id": {"type": "string"}, "course": {"type": "string"}, "provider": {"type": "string"},
                "status": {"type": "string", "enum": ["available", "redeemed"]}}}},
            "code_format": {"type": "object", "properties": {"length": {"type": "integer"},
                                                             "charset": {"type": "string"}}}}}),
            **_errors(401)}}},
    "/learning/vouchers/{id}/redeem": {"post": {
        "tags": ["Learning"], "summary": "Redeem a certification voucher", "operationId": "redeemVoucher",
        "parameters": [_path_param("id", "Voucher id", "LV-2026-044")],
        "requestBody": {"required": True, "content": {"application/json": {"schema": {
            "type": "object", "required": ["code"], "properties": {"code": {"type": "string"}}}}}},
        "responses": {"200": _json({"type": "object"}), **_errors(400, 401, 403, 404, 415, 429)}}},
}
