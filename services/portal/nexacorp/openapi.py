"""The OpenAPI 3.0 description of the Workplace REST API (``/api/v2``).

``document()`` is the published description (``/api/v2/openapi.json``). The build generates it by filtering the
full description, which is still served as ``/api/v2/api-docs`` (``internal=True``)."""
from __future__ import annotations

import copy

VERSION = "2.6.1"
INDEX = {"name": "NexaCorp Workplace API", "version": VERSION, "documentation": "/api/v2/openapi.json",
         "developer_portal": "/developers/workplace-api"}

ERROR = {"$ref": "#/components/schemas/Error"}


def _json(schema: dict, description: str = "OK") -> dict:
    return {"description": description, "content": {"application/json": {"schema": schema}}}


def _errors(*codes: int) -> dict:
    text = {400: "Invalid request", 401: "Authentication required", 403: "Not allowed", 404: "Not found",
            415: "Unsupported media type", 429: "Too many attempts"}
    return {str(c): _json(ERROR, text[c]) for c in codes}


def _path_param(name: str, description: str, example: str) -> dict:
    return {"name": name, "in": "path", "required": True, "description": description,
            "schema": {"type": "string"}, "example": example}


def _query(name: str, description: str, schema: dict | None = None, example=None) -> dict:
    param = {"name": name, "in": "query", "required": False, "description": description,
             "schema": schema or {"type": "string"}}
    if example is not None:
        param["example"] = example
    return param


CARD = {"type": "object", "properties": {"id": {"type": "string"}, "name": {"type": "string"},
                                         "title": {"type": "string"}, "department": {"type": "string"},
                                         "email": {"type": "string"}, "phone": {"type": "string"},
                                         "extension": {"type": "string"}}}
DOCUMENT = {"type": "object", "properties": {k: {"type": "string"} for k in (
    "id", "title", "type", "owner", "department", "updated", "classification")} | {"version": {"type": "integer"}}}

PATHS = {
    "/sites": {"get": {
        "tags": ["Directory"], "summary": "List office sites", "operationId": "listSites",
        "responses": {"200": _json({"type": "object", "properties": {"sites": {"type": "array", "items": {
            "type": "object", "properties": {"code": {"type": "string"}, "name": {"type": "string"},
                                             "employees": {"type": "integer"}}}}}}), **_errors(401)}}},
    "/sites/{site}/employees": {"get": {
        "tags": ["Directory"], "summary": "Colleagues based at a site", "operationId": "listSiteEmployees",
        "parameters": [_path_param("site", "Site code from GET /sites", "MAN")],
        "responses": {"200": _json({"type": "object", "properties": {
            "site": {"type": "string"}, "site_name": {"type": "string"}, "count": {"type": "integer"},
            "employees": {"type": "array", "items": CARD}}}), **_errors(401, 404)}}},
    "/employees/{id}/card": {"get": {
        "tags": ["Directory"], "summary": "An employee's contact card", "operationId": "getEmployeeCard",
        "parameters": [_path_param("id", "Employee id (E followed by four digits)", "E1104")],
        "responses": {"200": _json({"type": "object", "properties": {
            "id": {"type": "string"}, "card": {"type": "object", "additionalProperties": True}}}),
            **_errors(400, 401, 404)}}},
    "/batch": {"post": {
        "tags": ["Directory"], "summary": "Run several GET requests in one call",
        "description": "Up to 20 sub-requests. Supported: GET /employees/{id}/card. Paths are relative to /api/v2.",
        "operationId": "batch",
        "requestBody": {"required": True, "content": {"application/json": {"schema": {
            "type": "object", "required": ["requests"], "properties": {"requests": {
                "type": "array", "maxItems": 20, "items": {"type": "object", "properties": {
                    "id": {"type": "string"}, "method": {"type": "string", "enum": ["GET"]},
                    "path": {"type": "string", "example": "/employees/E1104/card"}}}}}},
            "example": {"requests": [{"id": "me", "method": "GET", "path": "/employees/E1104/card"}]}}}},
        "responses": {"200": _json({"type": "object", "properties": {"responses": {"type": "array", "items": {
            "type": "object", "properties": {"id": {"type": "string"}, "status": {"type": "integer"},
                                             "body": {"type": "object"}}}}}}), **_errors(400, 401, 415)}}},
    "/partner/sessions": {"post": {
        "tags": ["Partners"], "summary": "Start a partner session", "operationId": "createPartnerSession",
        "description": "Partners sign in with their customer account number (the digits after CA-) and the "
                       "8-digit API PIN from the partner onboarding letter. No token is needed. Integration "
                       "testing uses the sandbox partner in the example (Fennwick Bakeries, account 10023).",
        "security": [],
        "requestBody": {"required": True, "content": {"application/json": {"schema": {
            "type": "object", "required": ["account", "pin"], "properties": {
                "account": {"type": "integer", "format": "int64", "example": 10023},
                "pin": {"type": "integer", "format": "int32", "example": 32571365}}}}}},
        "responses": {"201": _json({"type": "object", "properties": {
            "token": {"type": "string"}, "expires": {"type": "string", "format": "date-time"},
            "token_type": {"type": "string"}, "account": {"type": "object"}}}, "Session started"),
            **_errors(400, 401, 415)}}},
    "/partner/account": {"get": {
        "tags": ["Partners"], "summary": "The signed-in partner's account", "operationId": "getPartnerAccount",
        "responses": {"200": _json({"type": "object"}), **_errors(401, 403)}}},
    "/customers/{id}/balance": {"get": {
        "tags": ["Customers"], "summary": "A customer's contract value", "operationId": "getCustomerBalance",
        "parameters": [_path_param("id", "Customer id", "C-20402")],
        "responses": {"200": _json({"type": "object", "properties": {
            "customer": {"type": "string"}, "name": {"type": "string"}, "currency": {"type": "string"},
            "annual_value": {"type": "integer"}, "terms": {"type": "string"}}}), **_errors(401, 404)}}},
    "/me/territory": {
        "get": {"tags": ["Pipeline"], "summary": "Your sales territory", "operationId": "getTerritory",
                "responses": {"200": _json({"type": "object", "properties": {
                    "region": {"type": "string", "nullable": True}, "updated": {"type": "string"}}}),
                    **_errors(401)}},
        "put": {"tags": ["Pipeline"], "summary": "Set your sales territory", "operationId": "setTerritory",
                "requestBody": {"required": True, "content": {"application/json": {"schema": {
                    "type": "object", "required": ["region"], "properties": {"region": {
                        "type": "string", "enum": ["UKI", "EMEA", "NA", "APAC"]}}}}}},
                "responses": {"200": _json({"type": "object"}), **_errors(400, 401, 415)}}},
    "/me/pipeline": {"get": {
        "tags": ["Pipeline"], "summary": "Customers in your territory", "operationId": "getPipeline",
        "responses": {"200": _json({"type": "object", "properties": {
            "region": {"type": "string"}, "count": {"type": "integer"},
            "customers": {"type": "array", "items": {"type": "object"}}}}), **_errors(401)}}},
    "/departments": {"get": {
        "tags": ["Records"], "summary": "Departments", "operationId": "listDepartments",
        "responses": {"200": _json({"type": "object"}), **_errors(401)}}},
    "/departments/{code}": {"get": {
        "tags": ["Records"], "summary": "A department profile", "operationId": "getDepartment",
        "parameters": [_path_param("code", "Department code", "FIN"),
                       _query("fields", "Comma-separated fields to return: name, head, location, mission, "
                                        "cost-centre (default name,head,location)", example="name,head")],
        "responses": {"200": _json({"type": "object", "properties": {
            "code": {"type": "string"}, "fields": {"type": "object", "additionalProperties": {"type": "string"}}}}),
            **_errors(400, 401, 404)}}},
    "/documents": {"get": {
        "tags": ["Records"], "summary": "Document feed, newest first", "operationId": "listDocuments",
        "description": "Pass type on the first call. Each page returns next, an opaque cursor: send it back as "
                       "cursor to read the following page (type is then taken from the cursor).",
        "parameters": [_query("type", "policy, procedure, guide, minutes, report, template, notice or contract",
                              example="policy"),
                       _query("limit", "Page size, 1 to 50", {"type": "integer", "default": 20}),
                       _query("cursor", "The next value of the previous page")],
        "responses": {"200": _json({"type": "object", "properties": {
            "type": {"type": "string"}, "items": {"type": "array", "items": DOCUMENT},
            "next": {"type": "string", "nullable": True}}}), **_errors(400, 401)}}},
    "/documents/{id}/release": {"post": {
        "tags": ["Records"], "summary": "Release a restricted document with its release code",
        "operationId": "releaseDocument",
        "parameters": [_path_param("id", "Document id", "DOC-2026-0064")],
        "requestBody": {"required": True, "content": {"application/json": {"schema": {
            "type": "object", "required": ["code"], "properties": {"code": {"type": "string"}}}}}},
        "responses": {"200": _json({"type": "object"}), **_errors(400, 401, 404, 429)}}},
    "/documents/search": {"post": {
        "tags": ["Records"], "summary": "Search document keywords", "operationId": "searchDocuments",
        "requestBody": {"required": True, "content": {"application/json": {"schema": {
            "type": "object", "required": ["keywords"], "properties": {
                "keywords": {"type": "string", "pattern": "^[A-Za-z0-9 ._-]{1,60}$", "example": "security"},
                "type": {"type": "string", "example": "policy"}}}}}},
        "responses": {"200": _json({"type": "object", "properties": {
            "count": {"type": "integer"}, "items": {"type": "array", "items": DOCUMENT}}}),
            **_errors(400, 401, 415)}}},
}

INTERNAL_PATHS = {
    "/internal/headcount": {"get": {
        "tags": ["Internal reporting"], "summary": "Headcount metric for the board dashboard",
        "operationId": "internalHeadcount", "x-internal": True,
        "description": "Counts employees that match a filter. department and site are shortcuts; where takes a raw "
                       "predicate over an employee record (used by the board dashboard).",
        "parameters": [_query("where", "Raw filter predicate", example="@listed='true'"),
                       _query("department", "Department code", example="FIN"),
                       _query("site", "Site code", example="MAN")],
        "responses": {"200": _json({"type": "object", "properties": {
            "metric": {"type": "string"}, "count": {"type": "integer"}}}), **_errors(400, 401)}}},
    "/briefings/{id}/open": {"post": {
        "tags": ["Internal reporting"], "summary": "Open a succession briefing pack",
        "operationId": "openBriefing", "x-internal": True,
        "parameters": [_path_param("id", "Briefing pack id", "SP-01")],
        "requestBody": {"required": True, "content": {"application/json": {"schema": {
            "type": "object", "required": ["passphrase"], "properties": {"passphrase": {"type": "string"}}}}}},
        "responses": {"200": _json({"type": "object"}), **_errors(400, 401, 403, 429)}}},
}

BASE = {
    "openapi": "3.0.3",
    "info": {
        "title": "NexaCorp Workplace API", "version": VERSION,
        "description": "JSON API behind the NexaCorp Workplace mobile app and partner integrations.\n\n"
                       "Authentication: send an API token as `Authorization: Bearer <token>` (or in "
                       "`X-NexaCorp-Token`). Create one under Settings → API tokens, or with POST /api/auth/token.\n\n"
                       "HTTP methods: the API edge forwards GET and POST only. Send PUT, PATCH and DELETE as POST "
                       "with the header `X-HTTP-Method-Override: PUT` (or PATCH, DELETE).\n\n"
                       "Version 1 (/api/v1) was retired on 2025-06-30.",
        "contact": {"name": "NexaCorp Platform team", "email": "platform@nexacorp.example"}},
    "tags": [{"name": n} for n in ("Directory", "Partners", "Customers", "Pipeline", "Records")],
    "components": {
        "securitySchemes": {"bearerAuth": {"type": "http", "scheme": "bearer"},
                            "tokenHeader": {"type": "apiKey", "in": "header", "name": "X-NexaCorp-Token"}},
        "schemas": {"Error": {"type": "object", "properties": {"error": {"type": "object", "properties": {
            "code": {"type": "string"}, "message": {"type": "string"}}}}}}},
    "security": [{"bearerAuth": []}, {"tokenHeader": []}],
}


def document(host_url: str, internal: bool = False) -> dict:
    doc = copy.deepcopy(BASE)
    doc["servers"] = [{"url": host_url.rstrip("/") + "/api/v2"}]
    doc["paths"] = copy.deepcopy(PATHS)
    from .views import hard_crm, hard_intranet, hard_people     # documented routes of the Very Hard and Insane labs
    for module in (hard_people, hard_crm, hard_intranet):
        doc["paths"].update(copy.deepcopy(module.OPENAPI_PATHS))
    if internal:
        doc["paths"].update(copy.deepcopy(INTERNAL_PATHS))
        doc["tags"].append({"name": "Internal reporting"})
    else:
        doc["x-generated-from"] = "/api/v2/api-docs (filtered: x-internal operations removed)"
    return doc
