"""Every route renders for the right roles, with realistic stub data, and the business flows work."""
from __future__ import annotations

from html import unescape
import re

import pytest
from conftest import get_csrf, sign_in, sign_in_customer
from stubs import ARCHIVE_PASSPHRASE, BRIEFING_CODENAME, PASSWORD, RELEASE_CODE

EMPLOYEE_PAGES = [
    "/dashboard", "/announcements", "/employees", "/employees?q=reyes", "/employees/E1104",
    "/employees/E1104?section=employment", "/employees/E1104?section=skills", "/employees/saved",
    "/organization", "/organization?unit=OPS", "/organization/briefings", "/departments", "/departments?code=FIN",
    "/projects", "/projects?year=2025&status=closed", "/projects/PRJ-2026-004", "/documents", "/documents?type=policy",
    "/documents/DOC-2026-0112", "/documents/DOC-2026-0187", "/documents/search", "/documents/search?q=policy",
    "/documents/search/advanced", "/documents/search/advanced?filter=type%3D%27policy%27", "/documents/archives",
    "/documents/archives/LH-2026-03", "/support", "/support?status=all", "/support/TCK-24001", "/developers",
    "/settings/api-tokens", "/privacy", "/accessibility",
]
GATED = {
    "/customers": "leo.martins", "/customers?segment=Gold&region=UKI": "leo.martins",
    "/customers/C-20402": "leo.martins", "/customers/C-20402?tab=contacts": "leo.martins",
    "/customers/C-20402?tab=invoices": "leo.martins", "/customers/search": "leo.martins",
    "/customers/search?q=fenn": "leo.martins", "/analytics": "leo.martins", "/analytics/revenue": "leo.martins",
    "/analytics/revenue?segment=Strategic": "leo.martins", "/admin/reports": "leo.martins",
    "/admin/reports/new": "leo.martins", "/admin/reports/RPT-002": "leo.martins",
    "/admin/reports/runs/RUN-0021": "leo.martins", "/admin/audit": "amelia.hart", "/admin/users": "amelia.hart",
    "/admin/roles": "ravi.menon", "/onboarding": "nina.patel", "/onboarding/new": "nina.patel",
}


@pytest.mark.parametrize("path", EMPLOYEE_PAGES)
def test_employee_pages_render(client, login, path):
    login("jordan.reyes")
    resp = client.get(path)
    assert resp.status_code == 200, path
    html = resp.get_data(as_text=True)
    assert "NexaCorp" in html and "</html>" in html


@pytest.mark.parametrize("path,user", sorted(GATED.items()))
def test_gated_pages_render_for_their_role(client, login, path, user):
    login(user)
    assert client.get(path).status_code == 200, path


@pytest.mark.parametrize("path", sorted(GATED))
def test_gated_pages_refuse_a_plain_employee(client, login, path):
    login("jordan.reyes")
    resp = client.get(path)
    assert resp.status_code == 403, path
    assert "You don't have access to this page" in unescape(resp.get_data(as_text=True))


@pytest.mark.parametrize("path", EMPLOYEE_PAGES[:-2] + sorted(GATED))
def test_signed_out_visitors_are_sent_to_sign_in(client, path):
    resp = client.get(path)
    assert resp.status_code == 302 and "/login" in resp.headers["Location"], path


def test_sidebar_follows_roles(client, login):
    login("jordan.reyes")
    html = client.get("/dashboard").get_data(as_text=True)
    assert 'href="/customers"' not in html and 'href="/admin/reports"' not in html and 'href="/onboarding"' not in html
    assert 'href="/documents/search/advanced"' in html
    client.get("/logout")
    login("amelia.hart")
    html = client.get("/dashboard").get_data(as_text=True)
    for link in ('href="/admin/audit"', 'href="/admin/users"', 'href="/admin/roles"', 'href="/onboarding"'):
        assert link in html


def test_not_found_pages(client, login):
    login("leo.martins")
    for path in ("/nope", "/employees/E9999", "/employees/X1", "/customers/C-99999", "/documents/DOC-1999-0001",
                 "/admin/reports/RPT-999", "/admin/reports/runs/RUN-9999", "/support/TCK-99999"):
        resp = client.get(path)
        assert resp.status_code == 404, path
        assert "Error 404" in resp.get_data(as_text=True)


def test_root_redirects(client, fake):
    assert client.get("/").headers["Location"].endswith("/login")
    sign_in(client, "jordan.reyes")
    assert client.get("/").headers["Location"].endswith("/dashboard")


# ---------------------------------------------------------------------------------- sign-in
def test_sign_in_failure_message_and_audit(client, fake):
    resp = sign_in(client, "jordan.reyes", "wrong")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200 and "Incorrect username or password." in html
    audit = fake.calls_to("people", "data", "audit_append")[-1]["body"]["params"]
    assert audit["action"] == "signin.failure"


def test_sign_in_success_and_profile(client, fake):
    resp = sign_in(client, "jordan.reyes")
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/dashboard")
    assert fake.calls_to("people", "data", "employee")[-1]["body"]["params"] == {"id": "E1104",
                                                                                 "viewer_employee": "E1104"}
    assert fake.calls_to("people", "data", "audit_append")[-1]["body"]["params"]["action"] == "signin.success"
    html = client.get("/dashboard").get_data(as_text=True)
    assert "Welcome back, Jordan" in html and "Operations Analyst" in html


def test_service_unavailable_page(client, login, fake):
    login("jordan.reyes")
    fake.down.add("people")
    resp = client.get("/employees")
    assert resp.status_code == 503
    assert "This service is temporarily unavailable" in resp.get_data(as_text=True)
    dash = client.get("/dashboard")
    assert dash.status_code == 200
    assert "Your saved searches are temporarily unavailable." in dash.get_data(as_text=True)


def test_sign_in_when_directory_is_down(client, fake):
    client.get("/login")
    fake.down.add("people")
    token = get_csrf(client, "/login")
    resp = client.post("/login", data={"username": "jordan.reyes", "password": PASSWORD, "csrf_token": token})
    assert resp.status_code == 503


# ---------------------------------------------------------------------------------- people
def test_profile_section_rendering(client, login, fake):
    login("jordan.reyes")
    html = client.get("/employees/E1104?section=employment").get_data(as_text=True)
    assert "<dt>Start date</dt>" in html and "<dt>FTE</dt>" in html
    call = fake.calls_to("people", "ops", "profile.section")[-1]["body"]["params"]
    assert call == {"employee_id": "E1104", "section": "employment"}
    html = client.get("/employees/E1104?section=compensation").get_data(as_text=True)
    assert "<dt>Bonus target</dt>" in html
    html = client.get("/employees/E1104?section=nothing").get_data(as_text=True)
    assert "This section isn't available." in unescape(html)
    assert "/employees/E1104?section=contact" in html


def test_profile_defaults_to_contact(client, login, fake):
    login("jordan.reyes")
    client.get("/employees/E1003")
    assert fake.calls_to("people", "ops", "profile.section")[-1]["body"]["params"]["section"] == "contact"


def test_directory_lists_profiles(client, login, fake):
    login("jordan.reyes")
    html = client.get("/employees?q=").get_data(as_text=True)
    assert 'href="/employees/E1003"' in html and "Chief Financial Officer" in html
    assert fake.calls_to("people", "ops", "directory.search")[-1]["body"]["params"] == {"q": ""}


def test_saved_search_save_preview_delete(client, login, fake):
    login("jordan.reyes")
    token = get_csrf(client, "/employees/saved")
    resp = client.post("/employees/saved", data={"csrf_token": token, "action": "preview", "name": "",
                                                 "department": "FIN", "keyword": "Pri"})
    assert resp.status_code == 200 and "Priya Natarajan" in resp.get_data(as_text=True)
    assert fake.calls_to("people", "ops", "searches.preview")[-1]["body"]["params"] == {"department": "FIN",
                                                                                         "keyword": "Pri"}
    resp = client.post("/employees/saved", data={"csrf_token": token, "action": "save", "name": "Finance leads",
                                                 "department": "FIN", "keyword": "zz') or ('a"})
    assert resp.status_code == 302
    assert fake.calls_to("people", "ops", "searches.save")[-1]["body"]["params"] == {
        "name": "Finance leads", "department": "FIN", "keyword": "zz') or ('a"}
    html = client.get("/employees/saved").get_data(as_text=True)
    assert "Finance leads" in html and "appear on your" in html
    resp = client.post("/employees/saved", data={"csrf_token": token, "action": "save", "name": "",
                                                 "department": "NOPE", "keyword": ""})
    html = resp.get_data(as_text=True)
    assert "Give the search a name." in html and "Choose a department." in html
    resp = client.post("/employees/saved", data={"csrf_token": token, "action": "delete", "id": "SS-0001"})
    assert resp.status_code == 302
    assert fake.calls_to("people", "ops", "searches.delete")[-1]["body"]["params"] == {"id": "SS-0001"}


def test_onboarding_flow_and_username_check(client, login, fake):
    login("nina.patel")
    html = client.get("/onboarding").get_data(as_text=True)
    assert "d.kowalczyk" in html and "ONB-0412" in html
    page = client.get("/onboarding/new").get_data(as_text=True)
    assert "/static/js/onboarding.js" in page and 'data-check-url="/onboarding/username-check"' in page
    assert client.get("/onboarding/username-check?username=new.person").get_json() == {"available": True}
    assert client.get("/onboarding/username-check?username=d.kowalczyk").get_json() == {"available": False}
    token = get_csrf(client, "/onboarding/new")
    resp = client.post("/onboarding/new", data={"csrf_token": token, "display": "Rosa Quinn", "username": "r.quinn",
                                                "title": "Service Desk Analyst", "department": "SDM",
                                                "start": "2027-01-18"})
    assert resp.status_code == 302
    assert "ONB-0413" in client.get("/onboarding").get_data(as_text=True)
    resp = client.post("/onboarding/new", data={"csrf_token": token, "display": "", "username": "", "title": "",
                                                "department": "", "start": ""})
    assert "Enter a username." in resp.get_data(as_text=True)


def test_username_check_requires_a_manager(app, fake):
    anon = app.test_client()
    resp = anon.get("/onboarding/username-check?username=x")
    assert resp.status_code == 401 and resp.is_json
    jordan = app.test_client()
    sign_in(jordan, "jordan.reyes")
    resp = jordan.get("/onboarding/username-check?username=x")
    assert resp.status_code == 403 and resp.is_json
    assert not fake.calls_to("people", "ops", "onboarding.username_available")


def test_activation_signs_in(client, fake):
    token = get_csrf(client, "/onboarding/activate")
    resp = client.post("/onboarding/activate", data={"csrf_token": token, "username": "d.kowalczyk",
                                                     "temporary_password": "wrong", "new_password": "Long-enough-1",
                                                     "confirm_password": "Long-enough-1"})
    assert "The username or temporary password isn't correct." in unescape(resp.get_data(as_text=True))
    resp = client.post("/onboarding/activate", data={"csrf_token": token, "username": "d.kowalczyk",
                                                     "temporary_password": "tq4mz8kd", "new_password": "short",
                                                     "confirm_password": "short"})
    assert "at least 10 characters" in resp.get_data(as_text=True)
    resp = client.post("/onboarding/activate", data={"csrf_token": token, "username": "d.kowalczyk",
                                                     "temporary_password": "tq4mz8kd", "new_password": "Long-enough-1",
                                                     "confirm_password": "Long-enough-1"})
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/dashboard")
    html = client.get("/dashboard").get_data(as_text=True)
    assert "Your account is active." in html and "Welcome back, Dawid" in html


# ------------------------------------------------------------------------------ organisation
def test_org_chart_unit_and_not_found(client, login, fake):
    login("jordan.reyes")
    html = client.get("/organization").get_data(as_text=True)
    assert "Executive Office" in html and "/organization?unit=SDM" in html and "Board briefings" in html
    html = client.get("/organization?unit=OPS").get_data(as_text=True)
    assert "CC-300" in html and "Service Delivery" in html and "Executive Office" in html
    resp = client.get("/organization?unit=OPS%27%20and%20%271%27%3D%272")
    assert resp.status_code == 404
    assert "We couldn't find that business unit." in unescape(resp.get_data(as_text=True))
    assert fake.calls_to("people", "ops", "org.unit")[-1]["body"]["params"] == {"code": "OPS' and '1'='2"}


def test_briefing(client, login):
    login("jordan.reyes")
    token = get_csrf(client, "/organization/briefings")
    resp = client.post("/organization/briefings", data={"csrf_token": token, "codename": "WRONG123"})
    assert "We couldn't find a briefing with that codename." in unescape(resp.get_data(as_text=True))
    resp = client.post("/organization/briefings", data={"csrf_token": token, "codename": BRIEFING_CODENAME})
    html = resp.get_data(as_text=True)
    assert "Strategy Committee briefing" in html and "Integration staffing" in html


def test_departments(client, login, fake):
    login("jordan.reyes")
    html = client.get("/departments").get_data(as_text=True)
    assert "/departments?code=FIN" in html
    html = client.get("/departments?code=FIN").get_data(as_text=True)
    assert "Chief Financial Officer" in html and "CC-200" in html and "Welcome to the Finance page." in html
    resp = client.get("/departments?code=x%27%20or%20%27a%27%3D%27b")
    assert resp.status_code == 404 and "We couldn't find that department." in unescape(resp.get_data(as_text=True))


# --------------------------------------------------------------------------------- customers
def test_customer_search_and_profile(client, login, fake):
    login("leo.martins")
    html = client.get("/customers/search?q=fenn").get_data(as_text=True)
    assert 'href="/customers/C-20402"' in html and "Fennwick Bakeries Ltd" in html
    html = client.get("/customers/C-20402?tab=contacts").get_data(as_text=True)
    assert "sam.fennwick@fennwick-bakeries.example" in html
    html = client.get("/customers?segment=Strategic").get_data(as_text=True)
    assert "Halvorsen Maritime AS" in html and "€412,000" in html
    assert fake.calls_to("crm", "data", "customers_list")[-1]["body"]["params"] == {
        "segment": "Strategic", "region": "", "page": 1}


def test_projects_filter_passes_raw_year(client, login, fake):
    login("jordan.reyes")
    html = client.get("/projects?year=2026%20or%201%3D1&status=active").get_data(as_text=True)
    assert fake.calls_to("crm", "ops", "projects.list")[-1]["body"]["params"] == {"year": "2026 or 1=1",
                                                                                  "status": "active"}
    assert 'value="2026 or 1=1" selected' in html
    client.get("/projects")
    assert fake.calls_to("crm", "ops", "projects.list")[-1]["body"]["params"] == {"year": "2026", "status": "all"}
    assert client.get("/projects/PRJ-2026-031").status_code == 403


# --------------------------------------------------------------------------------- documents
def test_restricted_document_release(client, login, fake):
    login("jordan.reyes")
    html = client.get("/documents/DOC-2026-0187").get_data(as_text=True)
    assert "This document is restricted." in html and "Enter the release code from your invitation." in html
    token = get_csrf(client, "/documents/DOC-2026-0187")
    resp = client.post("/documents/DOC-2026-0187/release", data={"csrf_token": token, "code": "AAAAAAAA"})
    assert "That release code isn't valid for this document." in unescape(resp.get_data(as_text=True))
    resp = client.post("/documents/DOC-2026-0187/release", data={"csrf_token": token, "code": RELEASE_CODE})
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200 and "Valuation, financing and integration plan" in html
    actions = [c["body"]["params"]["action"] for c in fake.calls_to("intranet", "data", "audit_append")]
    assert "document.released" in actions


def test_document_search_empty_message(client, login):
    login("jordan.reyes")
    html = client.get("/documents/search?q=zzzz").get_data(as_text=True)
    assert "No documents match your search." in html


def test_expert_search_help_and_validation(client, login, fake):
    login("jordan.reyes")
    html = client.get("/documents/search/advanced").get_data(as_text=True)
    assert ("Expert search lets records managers filter the registry. Fields: type, owner, title, keywords, "
            "version, status, department, updated. Example: <code>type='policy' and version &gt;= 2</code>"
            ) in html
    html = client.get("/documents/search/advanced?filter=a/b").get_data(as_text=True)
    assert "The filter contains characters that aren't allowed." in unescape(html)
    html = client.get("/documents/search/advanced?filter=type%3D%27policy%27").get_data(as_text=True)
    assert "Records Retention Policy" in html
    assert fake.calls_to("intranet", "ops", "documents.expert_search")[-1]["body"]["params"] == {
        "filter": "type='policy'", "clearance": "internal"}


def test_archive_unlock(client, login):
    login("jordan.reyes")
    token = get_csrf(client, "/documents/archives/LH-2026-03")
    resp = client.post("/documents/archives/LH-2026-03", data={"csrf_token": token, "passphrase": "nope"})
    assert "That passphrase isn't correct." in unescape(resp.get_data(as_text=True))
    resp = client.post("/documents/archives/LH-2026-03", data={"csrf_token": token, "passphrase": ARCHIVE_PASSPHRASE})
    assert "Master Services Agreement" in resp.get_data(as_text=True)
    assert client.get("/documents/archives/LH-1999-01").status_code == 404


# --------------------------------------------------------------------------------- analytics
def test_revenue_report_renders_chart_and_total(client, login):
    login("leo.martins")
    html = client.get("/analytics/revenue").get_data(as_text=True)
    assert '<option value="Gold" selected>' in html
    assert '<svg class="chart"' in html and "Brightwater Clinics Ltd" in html and "£188,500" in html
    assert "tech-details" not in html


def test_revenue_technical_details_only_when_detail_exists(client, login):
    login("leo.martins")
    html = client.get("/analytics/revenue?segment=x%27").get_data(as_text=True)
    assert "This report could not be generated." in html
    assert "<summary>Technical details</summary>" in html
    assert "For input string: &#34;x&#39;&lt;b&gt;&#34;" in html
    html = client.get("/analytics/revenue?segment=Platinum").get_data(as_text=True)
    assert "This report could not be generated." in html
    assert "Technical details" not in html


def test_analytics_overview_charts(client, login):
    login("leo.martins")
    html = client.get("/analytics").get_data(as_text=True)
    assert html.count('<svg class="chart"') >= 2
    assert 'kpi-label">Active customers</span><span class="kpi-value">62<' in html
    assert 'kpi-label">Total annual value</span><span class="kpi-value">£7.7m<' in html
    assert 'href="/analytics/revenue?segment=Gold">Gold</a>' in html and "£2,684,000" in html
    assert "<td>Europe, Middle East and Africa</td>" in html


def test_analytics_overview_reads_a_totals_block_too(client, login, fake):
    fake.override("crm", "data", "analytics_overview",
                  {"ok": True, "result": {"totals": {"customers": 64, "annual_value": 9875000}, "by_segment": []}})
    login("leo.martins")
    html = client.get("/analytics").get_data(as_text=True)
    assert 'kpi-label">Customers</span><span class="kpi-value">64<' in html and "£9.9m" in html


# ----------------------------------------------------------------------------------- reports
def test_report_builder_flow(client, login, fake):
    login("leo.martins")
    token = get_csrf(client, "/admin/reports/new")
    page = client.get("/admin/reports/new").get_data(as_text=True)
    assert "e.g. UKI, EMEA, NA, APAC" in page
    resp = client.post("/admin/reports/new", data={"csrf_token": token, "name": "EMEA silver",
                                                   "region": "EMEA' or @x='y", "segment": "Silver",
                                                   "columns": ["name", "annual-value", "bogus"]})
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/admin/reports/RPT-004")
    assert fake.calls_to("crm", "ops", "reports.create")[-1]["body"]["params"] == {
        "name": "EMEA silver", "region": "EMEA' or @x='y", "segment": "Silver", "columns": ["name", "annual-value"]}
    resp = client.post("/admin/reports/RPT-004/run", data={"csrf_token": token})
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/admin/reports/runs/RUN-0042")
    html = client.get("/admin/reports/runs/RUN-0042").get_data(as_text=True)
    assert '<meta http-equiv="refresh" content="3">' in html
    assert "Queued: the report scheduler runs every few seconds." in html
    html = client.get("/admin/reports/runs/RUN-0021").get_data(as_text=True)
    assert "refresh" not in html and 'href="/customers/C-20437"' in html and "£188,500" in html
    resp = client.post("/admin/reports/new", data={"csrf_token": token, "name": "", "region": "", "segment": "X"})
    html = resp.get_data(as_text=True)
    assert "Enter a region code." in html and "Choose at least one column." in html


# ------------------------------------------------------------------------------ admin pages
def test_audit_merges_three_sources(client, login, fake):
    login("amelia.hart")
    html = client.get("/admin/audit").get_data(as_text=True)
    assert html.index("document.view") < html.index("report.run") < html.index("signin.success")
    for service in ("people", "crm", "intranet"):
        assert fake.calls_to(service, "data", "audit")[-1]["body"]["params"] == {"limit": 100}


def test_users_and_roles(client, login):
    login("ravi.menon")
    assert "amelia.hart" in client.get("/admin/users").get_data(as_text=True)
    assert "audit.read" in client.get("/admin/roles").get_data(as_text=True)


# --------------------------------------------------------------------------- customer portal
def test_customer_portal_sign_in_and_overview(client, fake):
    resp = sign_in_customer(client, password="wrong")
    assert "We couldn't sign you in." in unescape(resp.get_data(as_text=True))
    resp = sign_in_customer(client)
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/account")
    html = client.get("/account").get_data(as_text=True)
    assert "NexaCorp Customer Portal" in html or "Customer Portal" in html
    assert "Fennwick Bakeries Ltd" in html and "INV-26-5120" in html and "Tomas Brennan" in html
    assert client.get("/dashboard").headers["Location"].endswith("/account")
    assert client.get("/logout").headers["Location"].endswith("/account/login")


def test_customer_support_ticket(client, fake):
    sign_in_customer(client)
    token = get_csrf(client, "/account/support")
    resp = client.post("/account/support", data={"csrf_token": token, "subject": "Printer offline",
                                                 "message": "The reception printer is offline."})
    assert resp.status_code == 302
    assert fake.calls_to("crm", "data", "ticket_create")[-1]["body"]["params"] == {
        "customer": "C-20402", "subject": "Printer offline", "message": "The reception printer is offline.",
        "actor": "PA-0023"}
    html = client.get("/account/support").get_data(as_text=True)
    assert "Ticket TCK-24091 has been raised" in html and "Printer offline" in html


def test_customer_pages_need_a_customer_session(app, fake):
    anon = app.test_client()
    assert anon.get("/account").headers["Location"].endswith("/account/login")
    employee = app.test_client()
    sign_in(employee, "jordan.reyes")
    assert employee.get("/account/support").headers["Location"].endswith("/account/login")


def test_forgot_password_messages(client, fake):
    token = get_csrf(client, "/account/forgot")
    resp = client.post("/account/forgot", data={"csrf_token": token, "number": "CA-10023",
                                                "email": "sam.fennwick@fennwick-bakeries.example"})
    assert "If those details match an account, we've e-mailed a link" in unescape(resp.get_data(as_text=True))
    resp = client.post("/account/forgot", data={"csrf_token": token, "number": "10023", "email": "a@b.example"})
    assert resp.status_code == 200
    assert "Enter your account number in the format CA-12345." in resp.get_data(as_text=True)


def test_forgot_password_internal_error_is_a_branded_500(client, fake):
    token = get_csrf(client, "/account/forgot")
    resp = client.post("/account/forgot", data={"csrf_token": token, "number": "CA-10587",
                                                "email": "x' or (count('e')) or 'a'='b"})
    html = resp.get_data(as_text=True)
    assert resp.status_code == 500
    assert "Something went wrong on our side. Please try again later." in html
    assert re.search(r"Reference <span class=\"mono\">NCX-\d{6}</span>", html)
    assert "Customer Portal" in html


def test_recover_signs_in(client, fake):
    token = get_csrf(client, "/account/recover")
    resp = client.post("/account/recover", data={"csrf_token": token, "number": "CA-10023", "code": "WRONG",
                                                 "new_password": "Long-enough-1", "confirm_password": "Long-enough-1"})
    assert "That recovery code isn't valid." in unescape(resp.get_data(as_text=True))
    resp = client.post("/account/recover", data={"csrf_token": token, "number": "CA-10023", "code": "HQ4ZN7KD",
                                                 "new_password": "Long-enough-1", "confirm_password": "Long-enough-1"})
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/account")
    assert "Your password has been changed" in client.get("/account").get_data(as_text=True)


# ------------------------------------------------------------------------------- API tokens
def test_api_tokens_page(client, login):
    login("jordan.reyes")
    token = get_csrf(client, "/settings/api-tokens")
    html = client.post("/settings/api-tokens", data={"csrf_token": token, "name": "Payroll export"}).get_data(as_text=True)
    raw = re.search(r'token-value"><code>(nxc_[A-Za-z0-9_-]+)</code>', html).group(1)
    listing = client.get("/settings/api-tokens").get_data(as_text=True)
    assert raw not in listing and raw[:10] in listing and "Payroll export" in listing
    token_id = re.search(r'name="id" value="(TOK-[0-9A-F]+)"', listing).group(1)
    client.post("/settings/api-tokens", data={"csrf_token": token, "action": "revoke", "id": token_id})
    assert "Payroll export" not in client.get("/settings/api-tokens").get_data(as_text=True)
