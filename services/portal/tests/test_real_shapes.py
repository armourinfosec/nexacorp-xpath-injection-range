"""Pages show every field of the results the people, crm and intranet services really return (see stubs.py)."""
from __future__ import annotations

import re
from html import unescape

import pytest
from conftest import sign_in, sign_in_customer

# Raw Python values or empty cells that would mean a field was read with the wrong shape.
ARTEFACTS = re.compile(r">\s*None\s*<|\[\]|\{&#39;|&#39;id&#39;|<td[^>]*>\s*</td>|<dd[^>]*>\s*</dd>"
                       r"|kpi-(?:value|text)\">\s*</span>")

PAGES = {
    "jordan.reyes": ["/dashboard", "/announcements", "/employees", "/employees/E1104",
                     "/employees/E1104?section=employment", "/employees/E1104?section=skills", "/organization",
                     "/organization?unit=OPS", "/departments", "/departments?code=FIN", "/projects",
                     "/projects/PRJ-2026-004", "/projects/PRJ-2026-009", "/documents", "/documents/DOC-2026-0112",
                     "/documents/DOC-2026-0187", "/documents/search?q=policy",
                     "/documents/search/advanced?filter=type%3D%27policy%27", "/documents/archives",
                     "/documents/archives/LH-2026-03", "/support", "/support?status=all", "/support/TCK-24001"],
    "leo.martins": ["/customers", "/customers/C-20402", "/customers/C-20418?tab=contacts",
                    "/customers/C-20418?tab=invoices", "/customers/search?q=halvorsen", "/analytics",
                    "/analytics/revenue?segment=Gold", "/admin/reports", "/admin/reports/RPT-002",
                    "/admin/reports/runs/RUN-0021"],
    "nina.patel": ["/onboarding"],
    "amelia.hart": ["/admin/audit", "/admin/users"],
    "ravi.menon": ["/admin/roles"],
}


def main_of(html: str) -> str:
    return re.search(r"<main[^>]*>(.*)</main>", html, re.S).group(1)


@pytest.mark.parametrize("user,path", [(u, p) for u, paths in PAGES.items() for p in paths])
def test_no_raw_values_or_blank_cells(app, fake, user, path):
    c = app.test_client()
    sign_in(c, user)
    resp = c.get(path)
    assert resp.status_code == 200, path
    found = ARTEFACTS.findall(main_of(resp.get_data(as_text=True)))
    assert not found, (path, found)


def test_customer_pages_have_no_raw_values(client, fake):
    sign_in_customer(client)
    for path in ("/account", "/account/support"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert not ARTEFACTS.findall(main_of(resp.get_data(as_text=True))), path


def test_directory_and_profile_show_the_site_name(client, login):
    login("jordan.reyes")
    html = client.get("/employees").get_data(as_text=True)
    assert "<td>Manchester, Spinningfields</td>" in html and "<td>MAN</td>" not in html
    html = unescape(client.get("/employees/E1104").get_data(as_text=True))
    assert "Manchester, Spinningfields</li>" in html
    assert '<a href="/departments?code=OPS">Operations</a>' in html
    assert 'Reports to <a href="/employees/E1077">Nina Patel</a>' in html
    assert "Joined 12 Sep 2022" in html
    html = client.get("/employees/E1104?section=employment").get_data(as_text=True)
    assert "<dd>12 Sep 2022</dd>" in html and "<dd>permanent</dd>" in html


def test_profile_without_a_manager(client, login):
    login("victoria.ashdown")
    html = client.get("/employees/E1001").get_data(as_text=True)
    assert "Reports to" not in html and "London, Canary Wharf" in html


def test_dashboard_key_figures_and_widgets(client, login):
    login("jordan.reyes")
    html = client.get("/dashboard").get_data(as_text=True)
    for label, value in (("Colleagues", "127"), ("Customer accounts", "64"), ("Active projects", "14"),
                         ("Open service tickets", "26"), ("Registered documents", "180"), ("Departments", "14")):
        assert f'kpi-label">{label}</span><span class="kpi-value">{value}<' in html, label
    assert "Office closure for the holiday period" in html and "28 Nov 2026" in html
    assert 'href="/documents/DOC-2026-0112"' in html and "Policy · v3 · updated 14 Oct 2026" in html
    assert "Finance team" in html and 'href="/employees/E1003"' in html


def test_org_chart_and_departments(client, login):
    login("jordan.reyes")
    html = client.get("/organization").get_data(as_text=True)
    assert "Gareth Lloyd" in html and "OPS</span> · 17 people" in html
    html = client.get("/departments").get_data(as_text=True)
    assert "Priya Natarajan · London, Canary Wharf · 7 people" in html and "· 1 person" in html
    html = client.get("/announcements").get_data(as_text=True)
    assert 'badge-plum">Facilities</span>' in html and 'badge-plum">Finance</span>' in html


def test_projects_with_and_without_a_customer(client, login):
    login("jordan.reyes")
    html = client.get("/projects").get_data(as_text=True)
    assert "<td>Daniel Whitcombe</td>" in html and "<td>Internal</td>" in html
    assert "<td>Halvorsen Maritime AS</td>" in html
    html = client.get("/projects/PRJ-2026-004").get_data(as_text=True)
    assert '<a href="/employees/E1004">Daniel Whitcombe</a>' in html and "£420,000" in html and "Internal" in html
    client.get("/logout")
    login("leo.martins")
    html = client.get("/projects/PRJ-2026-009").get_data(as_text=True)
    assert '<a href="/customers/C-20418">Halvorsen Maritime AS</a>' in html


def test_documents_restricted_summary_and_archives(client, login):
    login("jordan.reyes")
    html = client.get("/documents").get_data(as_text=True)
    assert "138 documents" in html and "<td>Helena Sorensen</td>" in html and "Page 1 of 6" in html
    html = client.get("/documents/DOC-2026-0112").get_data(as_text=True)
    assert "How long NexaCorp keeps business records." in html and "Legal and Compliance" in html
    assert 'badge-green">Published</span>' in html
    html = client.get("/documents/DOC-2026-0187").get_data(as_text=True)
    assert "Board pack: Project Halcyon, December session" in html
    assert "Owned by Victoria Ashdown · last updated 27 Nov 2026" in html
    html = client.get("/documents/archives").get_data(as_text=True)
    assert '<td class="num">4</td>' in html
    html = client.get("/documents/archives/LH-2026-03").get_data(as_text=True)
    assert "opened 12 Nov 2026 · 4 preserved records" in html


def test_customers_use_their_billing_currency(client, login):
    login("leo.martins")
    html = client.get("/customers").get_data(as_text=True)
    assert "£42,500" in html and "€412,000" in html and "<td>Tomas Brennan</td>" in html
    html = client.get("/customers/C-20418?tab=invoices").get_data(as_text=True)
    assert "€45,389.97" in html and "€205,000" in html and "INV-26-4831" in html
    html = client.get("/customers/C-20402").get_data(as_text=True)
    assert '<a href="/employees/E1088">Tomas Brennan</a>' in html and "<dd>UK and Ireland</dd>" in html
    primary = html[html.index("Primary contact"):]
    assert "Sam Fennwick" in primary and "Beatrice Abbott" not in primary
    html = client.get("/customers/search?q=halvorsen").get_data(as_text=True)
    assert "Logistics · EMEA · Strategic" in html


def test_support_queue_and_ticket_show_the_customer(client, login):
    login("jordan.reyes")
    html = client.get("/support?status=all").get_data(as_text=True)
    assert "<td>Fennwick Bakeries Ltd</td>" in html and "C-20402" not in html
    html = client.get("/support/TCK-24001").get_data(as_text=True)
    assert "Fennwick Bakeries Ltd" in html and 'href="/customers/C-20402"' not in html
    assert "<strong>Fennwick Bakeries Ltd</strong>" in html and "Diego Ramirez" in html
    client.get("/logout")
    login("leo.martins")
    html = client.get("/support/TCK-24001").get_data(as_text=True)
    assert '<a href="/customers/C-20402">Fennwick Bakeries Ltd</a>' in html


def test_reports_show_report_names(client, login):
    login("leo.martins")
    html = client.get("/admin/reports").get_data(as_text=True)
    assert '<a href="/admin/reports/RPT-002">UK and Ireland gold accounts</a>' in html
    html = client.get("/admin/reports/runs/RUN-0021").get_data(as_text=True)
    assert "<h1>UK and Ireland gold accounts</h1>" in html and "£188,500" in html


def test_admin_users_roles_and_audit(client, login):
    login("amelia.hart")
    html = client.get("/admin/users").get_data(as_text=True)
    assert "svc.batch-export" in html and "Not applicable" in html and "29 Nov 2026, 08:41" in html
    html = client.get("/admin/audit").get_data(as_text=True)
    assert "username=jordan.reyes" in html and "report=RPT-002" in html
    client.get("/logout")
    login("ravi.menon")
    html = client.get("/admin/roles").get_data(as_text=True)
    assert "IT administrator" in html and "users.read" in html


def test_customer_portal_overview(client, fake):
    sign_in_customer(client)
    html = client.get("/account").get_data(as_text=True)
    assert "Account <span class=\"mono\">CA-10023</span>" in html and "Tomas Brennan" in html
    assert html.index("INV-26-5120") < html.index("INV-26-4411") and "£3,541.67" in html
    assert 'kpi-label">Unpaid invoices</span><span class="kpi-value">1<' in html
    assert "TCK-24001" in html and "TCK-24003" not in html
