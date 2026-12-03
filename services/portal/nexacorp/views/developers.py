"""Developers: the XML API reference and personal API tokens."""
from __future__ import annotations

from flask import Blueprint, redirect, render_template, request, url_for

from .. import auth
from ..config import PERSONAL_TOKEN_LIFETIME

bp = Blueprint("developers", __name__)

FIELD_PATHS = [
    ("name/display", "Display name", "Jordan Reyes"),
    ("title", "Job title", "Operations Analyst"),
    ("department", "Department name", "Operations"),
    ("contact/email", "Work e-mail address", "jordan.reyes@nexacorp.example"),
    ("contact/phone", "Desk phone", "+44 161 496 0104"),
    ("location", "Office", "Manchester, Spinningfields"),
]

SAMPLES = {
    "token_request": """POST /api/auth/token HTTP/1.1
Host: portal.nexacorp.example
Content-Type: application/xml

<tokenRequest>
  <username>jordan.reyes</username>
  <password>your-password</password>
</tokenRequest>""",
    "token_response": """HTTP/1.1 200 OK
Content-Type: application/xml; charset=utf-8

<tokenResponse token="nxc_8hT2...redacted" expires="2026-12-01T18:00:00Z"/>""",
    "employees_request": """POST /api/employees/search HTTP/1.1
Host: portal.nexacorp.example
X-NexaCorp-Token: nxc_8hT2...redacted
Content-Type: application/xml

<employeeSearch>
  <criteria>
    <department>OPS</department>
  </criteria>
  <fields>
    <field path="name/display"/>
    <field path="title"/>
    <field path="contact/email"/>
  </fields>
</employeeSearch>""",
    "employees_response": """HTTP/1.1 200 OK
Content-Type: application/xml; charset=utf-8

<employeeSearchResponse count="2">
  <employee id="E1020">
    <field path="name/display">Gareth Lloyd</field>
    <field path="title">Head of Operations</field>
    <field path="contact/email">gareth.lloyd@nexacorp.example</field>
  </employee>
  <employee id="E1104">
    <field path="name/display">Jordan Reyes</field>
    <field path="title">Operations Analyst</field>
    <field path="contact/email">jordan.reyes@nexacorp.example</field>
  </employee>
</employeeSearchResponse>""",
    "documents_request": """POST /api/documents/search HTTP/1.1
Host: portal.nexacorp.example
X-NexaCorp-Token: nxc_8hT2...redacted
Content-Type: application/xml

<documentSearch>
  <keywords>retention</keywords>
  <classification>internal</classification>
</documentSearch>""",
    "documents_response": """HTTP/1.1 200 OK
Content-Type: application/xml; charset=utf-8

<documentSearchResponse count="1">
  <document id="DOC-2025-0042" classification="internal">
    <title>Records Retention Policy</title>
    <owner>Helena Sorensen</owner>
    <updated>2025-06-12</updated>
    <summary>Records Retention Policy for NexaCorp Group plc staff.</summary>
  </document>
</documentSearchResponse>""",
    "headcount_request": """POST /api/reports/headcount HTTP/1.1
Host: portal.nexacorp.example
X-NexaCorp-Token: nxc_8hT2...redacted
Content-Type: application/xml

<headcountRequest>
  <department>OPS</department>
</headcountRequest>""",
    "headcount_response": """HTTP/1.1 200 OK
Content-Type: application/xml; charset=utf-8

<headcountResponse department="OPS" asOf="2026-11-30">
  <total>11</total>
  <site code="MAN">9</site>
  <site code="LDN-CW">2</site>
</headcountResponse>""",
    "error_response": """HTTP/1.1 401 Unauthorized
Content-Type: application/xml; charset=utf-8

<error code="unauthorized">Authentication required.</error>""",
    "curl": """curl https://portal.nexacorp.example/api/employees/search \\
  -H "X-NexaCorp-Token: $NEXACORP_TOKEN" \\
  -H "Content-Type: application/xml" \\
  --data-binary @employee-search.xml""",
}


@bp.get("/developers")
@auth.employee_required
def reference():
    return render_template("developers.html", samples=SAMPLES, field_paths=FIELD_PATHS)


@bp.route("/settings/api-tokens", methods=["GET", "POST"])
@auth.employee_required
def tokens():
    actor = auth.current_actor()
    created, error = None, None
    name = ""
    if request.method == "POST":
        if request.form.get("action") == "revoke":
            if auth.revoke_token(request.form.get("id", ""), actor["id"]):
                auth.flash("The token has been revoked. Integrations using it will stop working.")
            else:
                auth.flash("That token no longer exists.", "error")
            return redirect(url_for("developers.tokens"))
        name = request.form.get("name", "").strip()
        if not name:
            error = "Give the token a name so you can recognise it later."
        elif len(name) > 60:
            error = "Use 60 characters or fewer."
        else:
            raw, expires = auth.create_token(actor, name, "personal", PERSONAL_TOKEN_LIFETIME)
            created = {"token": raw, "name": name, "expires": expires}
            name = ""
    return render_template("settings/api_tokens.html", tokens=auth.tokens_for(actor["id"]), created=created,
                           error=error, name=name)


WORKPLACE_SAMPLES = {
    "token": """curl -s -X POST https://portal.nexacorp.example/api/auth/token \\
  -H 'Content-Type: application/xml' \\
  -d '<tokenRequest><username>jordan.reyes</username><password>…</password></tokenRequest>'""",
    "sites": """curl -s https://portal.nexacorp.example/api/v2/sites/MAN/employees \\
  -H 'Authorization: Bearer nxc_8hT2…'""",
    "override": """curl -s -X POST https://portal.nexacorp.example/api/v2/me/territory \\
  -H 'Authorization: Bearer nxc_8hT2…' \\
  -H 'X-HTTP-Method-Override: PUT' \\
  -H 'Content-Type: application/json' \\
  -d '{"region": "UKI"}'""",
    "batch": """POST /api/v2/batch HTTP/1.1
Authorization: Bearer nxc_8hT2…
Content-Type: application/json

{"requests": [
  {"id": "me",      "method": "GET", "path": "/employees/E1104/card"},
  {"id": "manager", "method": "GET", "path": "/employees/E1020/card"}
]}""",
    "partner": """curl -s -X POST https://portal.nexacorp.example/api/v2/partner/sessions \\
  -H 'Content-Type: application/json' \\
  -d '{"account": 10023, "pin": 32571365}'""",
}

WORKPLACE_ENDPOINTS = [
    ("GET", "/api/v2/sites", "Office sites"),
    ("GET", "/api/v2/sites/{site}/employees", "Colleagues based at a site"),
    ("GET", "/api/v2/employees/{id}/card", "An employee's contact card"),
    ("POST", "/api/v2/batch", "Several card lookups in one call"),
    ("GET", "/api/v2/customers/{id}/balance", "A customer's contract value"),
    ("GET, PUT", "/api/v2/me/territory", "Your sales territory"),
    ("GET", "/api/v2/me/pipeline", "Customers in your territory"),
    ("GET", "/api/v2/departments/{code}?fields=", "A department profile, with field selection"),
    ("GET", "/api/v2/documents?type=&cursor=", "Document feed with cursor pagination"),
    ("POST", "/api/v2/documents/search", "Keyword search of the document registry"),
    ("POST", "/api/v2/documents/{id}/release", "Release a restricted document with its release code"),
    ("POST", "/api/v2/partner/sessions", "Partner sign-in (account number and API PIN)"),
    ("GET", "/api/v2/partner/account", "The signed-in partner's account"),
]

RETIRED_V1 = [
    ("/api/v1/customer-balance?customer={id}", "/api/v2/customers/{id}/balance"),
    ("/api/v1/employee-card?id={id}", "/api/v2/employees/{id}/card"),
    ("/api/v1/documents?page={n}", "/api/v2/documents?cursor="),
]


@bp.get("/developers/workplace-api")
@auth.employee_required
def workplace_api():
    return render_template("developers_workplace.html", samples=WORKPLACE_SAMPLES, endpoints=WORKPLACE_ENDPOINTS,
                           retired=RETIRED_V1)


SOAP_SERVICES = [
    ("HRDirectory", "Employee directory, identity checks and payslips for the payroll provider and the badge system",
     "API token", "SOAP 1.1 and 1.2"),
    ("PartnerBilling", "Account statements for partners' finance systems", "WS-Security UsernameToken", "SOAP 1.1"),
    ("CustomerAccounts", "Customer accounts and invoice totals for the ERP integration", "API token", "SOAP 1.1"),
    ("RecordsRegistry", "Document records for the records-management integration", "API token", "SOAP 1.1"),
]

SOAP_SAMPLES = {
    "request": """POST /soap/HRDirectory HTTP/1.1
Host: portal.nexacorp.example
Content-Type: text/xml; charset=utf-8
SOAPAction: "urn:nexacorp:hr:2023#FindEmployees"
Authorization: Bearer <token>

<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" xmlns:hr="urn:nexacorp:hr:2023">
  <soap:Body>
    <hr:FindEmployees>
      <hr:departmentCode>FIN</hr:departmentCode>
      <hr:nameContains>Natarajan</hr:nameContains>
    </hr:FindEmployees>
  </soap:Body>
</soap:Envelope>""",
    "curl": """curl -s https://portal.nexacorp.example/soap/HRDirectory \\
  -H 'Content-Type: text/xml; charset=utf-8' \\
  -H 'SOAPAction: "urn:nexacorp:hr:2023#FindEmployees"' \\
  -H "Authorization: Bearer $TOKEN" \\
  --data-binary @find-employees.xml""",
    "soap12": """POST /soap/HRDirectory HTTP/1.1
Content-Type: application/soap+xml; charset=utf-8; action="urn:nexacorp:hr:2023#GetMyTeam"
Authorization: Bearer <token>

<soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope" xmlns:hr="urn:nexacorp:hr:2023">
  <soap:Body><hr:GetMyTeam/></soap:Body>
</soap:Envelope>""",
    "wsse": """<soap:Header>
  <wsse:Security xmlns:wsse="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd">
    <wsse:UsernameToken>
      <wsse:Username>your-integration-user</wsse:Username>
      <wsse:Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordText">…</wsse:Password>
    </wsse:UsernameToken>
  </wsse:Security>
</soap:Header>""",
}


@bp.get("/developers/soap")
@auth.employee_required
def soap_services():
    from . import hard_crm, hard_intranet, hard_people     # SOAP_DOCS: rows for the services they document
    services = SOAP_SERVICES + [row for module in (hard_people, hard_crm, hard_intranet)
                                for row in getattr(module, "SOAP_DOCS", [])]
    return render_template("developers_soap.html", services=services, samples=SOAP_SAMPLES)


GRAPHQL_SAMPLES = {
    "request": """POST /graphql HTTP/1.1
Host: portal.nexacorp.example
Content-Type: application/json
Authorization: Bearer <token>

{"query": "query Me { viewer { username displayName } }"}""",
    "curl": """curl -s https://portal.nexacorp.example/graphql \\
  -H 'Content-Type: application/json' \\
  -H "Authorization: Bearer $TOKEN" \\
  -d '{"query": "query Me { viewer { username displayName } }"}'""",
    "variables": """{"query": "query Team($code: DepartmentCode!) { department(code: $code) { name staff { name title } } }",
 "variables": {"code": "FIN"}}""",
    "batch": """[{"query": "{ viewer { username } }"},
 {"query": "query Doc($id: ID!) { document(id: $id) { title } }", "variables": {"id": "DOC-2026-0001"}}]""",
    "partners": """POST /partners/graphql HTTP/1.1
Content-Type: application/json

{"query": "mutation { partnerLogin(email: \\"accounts@fennwick-bakeries.example\\", pin: \\"32571365\\") { token expires } }"}""",
}


@bp.get("/developers/graphql")
@auth.employee_required
def graphql_api():
    return render_template("developers_graphql.html", samples=GRAPHQL_SAMPLES)
