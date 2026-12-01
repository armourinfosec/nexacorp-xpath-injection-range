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
