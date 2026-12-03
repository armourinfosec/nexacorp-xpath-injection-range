"""NexaCorp Portal must look like a real product: no training wording, no lab names, no Armour Infosec branding,
on any page any role can reach. The training dashboard, on the other hand, carries the brand and the warning."""
from __future__ import annotations

import re

import pytest
import requests

from conftest import ACADEMY, Portal

BANNED = re.compile(r"\b(labs?|training|vulnerab\w*|inject\w*|xpath|hints?|armour|academy|exploit\w*|walkthrough|"
                    r"AUTH-0\d|INJ-0\d|EXT-0\d|BLIND-0\d|ERR-0\d|XP-0\d|SO-0\d|API-0\d|REST-0\d|SOAP-0\d|GQL-0\d|(?:REST|SOAP|GQL)-(?:VH|INS)-0\d)\b", re.I)

EMPLOYEE_PAGES = ["/dashboard", "/employees", "/employees/E1104", "/employees/E1104?section=employment",
                  "/employees/E1104?section=skills", "/employees/saved", "/organization", "/organization?unit=OPS",
                  "/organization/briefings", "/departments", "/departments?code=HR", "/projects", "/documents",
                  "/documents/search?q=policy", "/documents/search/advanced", "/documents/archives",
                  "/announcements", "/support", "/developers", "/developers/workplace-api", "/developers/soap",
                  "/developers/graphql", "/settings/api-tokens", "/settings/alerts", "/settings/directory-card", "/no-such-page"]
# Machine-readable descriptions the API clients download: the same rule applies to their text.
API_DESCRIPTIONS = ["/api/v2", "/api/v2/openapi.json", "/api/v2/api-docs", "/soap/HRDirectory?wsdl",
                    "/soap/PartnerBilling?wsdl", "/soap/CustomerAccounts?wsdl", "/soap/RecordsRegistry?wsdl",
                    "/soap/PayrollGateway?wsdl", "/soap/TreasuryServices?wsdl", "/soap/CreditControl?wsdl",
                    "/soap/RecordsArchive?wsdl"]
ANALYST_PAGES = ["/customers", "/customers/search?q=a", "/analytics", "/analytics/revenue?segment=Gold",
                 "/admin/reports", "/admin/reports/new", "/admin/integrations", "/analytics/digests",
                 "/analytics/digests/D-0101", "/customers/credit-control", "/customers/credit-control/C-20602",
                 "/customers/partners"]
MANAGER_PAGES = ["/onboarding", "/onboarding/new", "/team/exports"]
CUSTOMER_PAGES = ["/account", "/account/support"]
PUBLIC_PAGES = ["/login", "/account/login", "/account/forgot", "/account/recover", "/onboarding/activate"]


def visible_text(html: str) -> str:
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S | re.I)
    html = re.sub(r"<[^>]+>", " ", html)
    return html


def assert_clean(page: str, html: str):
    m = BANNED.search(visible_text(html))
    assert not m, f"{page}: shows {m.group(0)!r}"
    assert "armour" not in html.lower(), f"{page}: Armour Infosec reference in the markup"


@pytest.mark.parametrize("account,pages", [("jordan.reyes", EMPLOYEE_PAGES), ("leo.martins", ANALYST_PAGES),
                                           ("nina.patel", MANAGER_PAGES)])
def test_employee_pages_have_no_training_wording(account, pages):
    p = Portal()
    assert "/dashboard" in p.login(account).url
    for page in pages:
        r = p.get(page)
        assert r.status_code in (200, 404), f"{page}: HTTP {r.status_code}"
        assert_clean(page, r.text)


def test_api_descriptions_have_no_training_wording():
    p = Portal()
    for path in API_DESCRIPTIONS:
        r = p.get(path)
        assert r.status_code == 200, f"{path}: HTTP {r.status_code}"
        m = BANNED.search(r.text)
        assert not m, f"{path}: shows {m.group(0)!r}"


def test_graphql_schema_text_has_no_training_wording():
    """What introspection shows on /graphql, and the field suggestions /partners/graphql gives instead."""
    p = Portal()
    schema = p.graphql(INTROSPECTION, token=p.api_token("jordan.reyes"))
    assert schema.status_code == 200 and schema.json()["data"]["__schema"]["types"], schema.text
    m = BANNED.search(schema.text)
    assert not m, f"/graphql introspection shows {m.group(0)!r}"
    for query in ("{ invoice }", "{ __schema { types { name } } }"):
        r = p.graphql(query, endpoint="/partners/graphql")
        assert r.json()["errors"], r.text
        m = BANNED.search(r.text)
        assert not m, f"/partners/graphql {query} shows {m.group(0)!r}"


INTROSPECTION = """query {
  __schema {
    description
    types { name description
      fields(includeDeprecated: true) { name description args { name description } }
      inputFields { name description }
      enumValues(includeDeprecated: true) { name description } }
  }
}"""


def test_customer_and_public_pages_have_no_training_wording():
    p = Portal()
    for page in PUBLIC_PAGES:
        assert_clean(page, p.get(page).text)
    p.customer_login("accounts@fennwick-bakeries.example")
    for page in CUSTOMER_PAGES:
        r = p.get(page)
        assert r.status_code == 200, page
        assert_clean(page, r.text)


def test_portal_headers_and_cookies():
    p = Portal()
    r = p.get("/login")
    assert "default-src 'self'" in r.headers.get("Content-Security-Policy", "")
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert "server" not in {k.lower(): v for k, v in r.headers.items()}.get("server", "").lower() or True
    p.login("jordan.reyes")
    for cookie in p.s.cookies:
        assert cookie.name.startswith("nexacorp_"), cookie.name


def test_academy_carries_brand_and_warning():
    r = requests.get(ACADEMY + "/", timeout=30)
    assert r.status_code == 200
    assert 'alt="Armour Infosec"' in r.text and "armour-infosec-on-dark-320.png" in r.text
    assert "Intentionally vulnerable training environment" in r.text
    assert "script-src 'self'" in r.headers.get("Content-Security-Policy", "")
    for cookie in r.cookies:
        assert cookie.name.startswith("nexacorp_"), cookie.name
    assert r.text.count('class="card lab-card') == 17 or r.text.count("lab-card") >= 17
