"""Realism: no page, error page, header or asset of the portal carries training wording or branding."""
from __future__ import annotations

import re
from pathlib import Path

from conftest import get_csrf, sign_in, sign_in_customer

FORBIDDEN = re.compile(r"\b(labs?|training|vulnerab\w*|inject\w*|xpath|hints?|armour|academy|exploit\w*|"
                       r"walkthrough|ctf|flag)\b", re.I)
STATIC = Path(__file__).resolve().parents[1] / "nexacorp" / "static"
TEMPLATES = Path(__file__).resolve().parents[1] / "nexacorp" / "templates"

ALL_EMPLOYEE_PAGES = [
    "/dashboard", "/announcements", "/employees", "/employees?q=a", "/employees/E1104",
    "/employees/E1104?section=employment", "/employees/E1104?section=skills", "/employees/E1104?section=nope",
    "/employees/saved", "/onboarding", "/onboarding/new", "/organization", "/organization?unit=OPS",
    "/organization?unit=ZZ", "/organization/briefings", "/departments", "/departments?code=FIN",
    "/departments?code=ZZ", "/customers", "/customers/C-20402", "/customers/C-20402?tab=contacts",
    "/customers/C-20402?tab=invoices", "/customers/search", "/customers/search?q=a", "/projects",
    "/projects/PRJ-2026-004", "/documents", "/documents/DOC-2026-0112", "/documents/DOC-2026-0187",
    "/documents/search", "/documents/search?q=zz", "/documents/search/advanced",
    "/documents/search/advanced?filter=a/b", "/documents/archives", "/documents/archives/LH-2026-03", "/analytics",
    "/analytics/revenue", "/analytics/revenue?segment=Platinum", "/support", "/support/TCK-24001", "/admin/reports",
    "/admin/reports/new", "/admin/reports/RPT-002", "/admin/reports/runs/RUN-0021", "/admin/reports/runs/RUN-0022",
    "/admin/audit", "/admin/users", "/admin/roles", "/developers", "/settings/api-tokens", "/privacy",
    "/accessibility", "/nope", "/projects/PRJ-2026-031",
]
ROLES = ["jordan.reyes", "nina.patel", "leo.martins", "amelia.hart", "ravi.menon", "victoria.ashdown"]


def check(resp, where):
    text = resp.get_data(as_text=True)
    found = FORBIDDEN.findall(text)
    assert not found, f"{where}: {sorted(set(found))}"
    for name, value in resp.headers.items():
        assert not FORBIDDEN.search(f"{name}: {value}"), f"{where} header {name}"


def test_signed_out_pages(client):
    for path in ("/login", "/account/login", "/account/forgot", "/account/recover", "/onboarding/activate",
                 "/privacy", "/accessibility", "/nope", "/healthz"):
        check(client.get(path), path)


def test_every_page_for_every_role(app, fake):
    for user in ROLES:
        c = app.test_client()
        sign_in(c, user)
        for path in ALL_EMPLOYEE_PAGES:
            check(c.get(path), f"{user} {path}")


def test_customer_pages(client, fake):
    sign_in_customer(client)
    for path in ("/account", "/account/support", "/nope", "/dashboard"):
        check(client.get(path), path)


def test_error_pages(client, login, fake):
    token = get_csrf(client, "/account/forgot")
    check(client.post("/account/forgot", data={"csrf_token": token, "number": "CA-10587",
                                               "email": "count(x"}), "forgot 500")
    check(client.post("/login", data={"username": "a", "password": "b"}), "csrf 400")
    login("jordan.reyes")
    check(client.get("/customers"), "403")
    fake.down.add("people")
    check(client.get("/employees"), "503")
    check(client.post("/api/employees/search", data="<a/>", content_type="application/xml"), "api 401")


def test_static_assets_and_templates():
    files = [p for p in STATIC.rglob("*") if p.is_file()] + [p for p in TEMPLATES.rglob("*.html")]
    assert files
    for path in files:
        found = FORBIDDEN.findall(path.read_text(encoding="utf-8"))
        assert not found, f"{path.name}: {found}"
    for asset in ("css/portal.css", "js/onboarding.js", "img/favicon.svg"):
        assert (STATIC / asset).exists()


def test_static_assets_are_served(client):
    for path, kind in (("/static/css/portal.css", "text/css"), ("/static/js/onboarding.js", "javascript"),
                       ("/static/img/favicon.svg", "image/svg+xml")):
        resp = client.get(path)
        assert resp.status_code == 200 and kind in resp.headers["Content-Type"], path
        check(resp, path)


def test_brand_and_footer(client, login):
    login("jordan.reyes")
    html = client.get("/dashboard").get_data(as_text=True)
    assert "&copy; 2026 NexaCorp Group plc" in html and "IT Service Desk ext. 4000" in html
    assert 'href="/privacy">Privacy' in html and 'href="/accessibility">Accessibility' in html
    assert 'class="mark-hex"' in html and "/static/img/favicon.svg" in html
    css = (STATIC / "css" / "portal.css").read_text()
    assert "#a21caf" in css and "#86198f" in css and "@media (max-width: 899px)" in css
    assert "http://" not in css and "https://" not in css and "@import" not in css
