"""End-to-end flows of the REST Very Hard and Insane labs on the crm service (PLAN §14): REST-VH-02 customer
statements, REST-INS-01 reseller client credentials and REST-INS-02 analytics digests. The exploit is each lab's
solution.py (SolutionFlow); legit() checks the feature's normal use, which reads the same in both builds."""
from __future__ import annotations

import hashlib
import re

from conftest import PORTAL
from flows_common import SolutionFlow

V1 = "application/vnd.nexacorp.v1+json"
FORM = "application/x-www-form-urlencoded"
CODE = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def issued_value(label: str, alphabet: str, length: int) -> str:
    """A fixed value the Platform team issued (client secrets, last year's unlock code), derived from its label as
    tools/generate_data.py derives it. Not a per-reset value."""
    digest = hashlib.sha256(("nexacorp-api:" + label).encode()).digest()
    return "".join(alphabet[b % len(alphabet)] for b in digest[:length])


def client_secret(client_id: str) -> str:
    return issued_value("client-secret:" + client_id, CODE + "abcdefghijkmnpqrstuvwxyz", 40)


class StatementsMediaType(SolutionFlow):
    """REST-VH-02: a statement from a year or a month on, in JSON and in the v1 media type."""
    lab = "rest-vh-statements-media-type"

    def legit(self, p) -> None:
        token = p.api_token("jordan.reyes")
        path = "/api/v2/customers/C-20402/statements"
        year = p.rest("GET", path + "?from=2026", token)
        assert year.status_code == 200, year.text
        body = year.json()
        assert [line["invoice"] for line in body["lines"]] == ["INV-26-6988", "INV-26-8484", "INV-26-1813",
                                                              "INV-26-2454", "INV-26-5987"], body
        assert all(line["issued"].startswith("2026") for line in body["lines"])
        assert abs(sum(line["amount"] for line in body["lines"]) - body["total"]) < 0.01
        old = p.rest("GET", path + "?from=2026", token, headers={"Accept": V1})
        assert old.status_code == 200 and old.headers["Content-Type"].startswith(V1), old.headers
        assert old.json() == body
        month = p.rest("GET", path + "?from=2026-03", token).json()
        assert [line["invoice"] for line in month["lines"]] == ["INV-26-8484"], month
        assert p.rest("GET", "/api/v2/customers/C-99999/statements", token).status_code == 404
        blocked = p.rest("GET", path, token, params={"from": "2026' or '1'='1"})
        assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "request_blocked", blocked.text
        assert p.rest("GET", path, token, params={"from": "2" * 97}).status_code == 400
        assert p.rest("GET", path + "?from=2026").status_code == 401


class ResellerClientCredentials(SolutionFlow):
    """REST-INS-01: the Integrations page, a client-credentials token, and the reseller's accounts."""
    lab = "rest-ins-reseller-client-credentials"
    account = "leo.martins"

    def legit(self, p) -> None:
        page = p.get("/admin/integrations")
        assert page.status_code == 200, page.status_code
        assert "rsl-northwind-sync" in page.text and "partners:admin" in page.text
        assert not re.search(r"\b[0-9a-f]{64}\b", page.text), "no secret hashes on the page"
        token_url = "/api/v2/oauth/token"
        wrong = p.rest("POST", token_url, body="grant_type=client_credentials&client_id=rsl-northwind-sync"
                                               "&client_secret=not-the-secret", content_type=FORM)
        assert wrong.status_code == 401 and wrong.json()["error"] == "invalid_client", wrong.text
        grant = p.rest("POST", token_url, body="grant_type=password&client_id=a&client_secret=b", content_type=FORM)
        assert grant.status_code == 400 and grant.json()["error"] == "unsupported_grant_type", grant.text
        issued = p.rest("POST", token_url, body="grant_type=client_credentials&client_id=rsl-northwind-sync"
                                                "&client_secret=" + client_secret("rsl-northwind-sync"),
                        content_type=FORM)
        assert issued.status_code == 200, issued.text
        assert issued.json()["scope"] == "partners:admin" and issued.json()["token_type"] == "Bearer"
        access = issued.json()["access_token"]
        listing = p.rest("GET", "/api/v2/partners/admin/accounts", access).json()
        assert listing["reseller"] == {"id": "RSL-07", "name": "Northwind Channel Partners",
                                       "escrow": "ESC-RSL-0712"}, listing
        assert listing["count"] == 6 and all(a["object"] == "account" for a in listing["accounts"])
        gold = p.rest("GET", "/api/v2/partners/admin/accounts?tier=Gold", access).json()
        assert [a["number"] for a in gold["accounts"]] == ["CA-10468", "CA-10491"], gold
        assert "release" not in str(listing) + str(gold)
        employee = p.api_token("jordan.reyes")
        assert p.rest("GET", "/api/v2/partners/admin/accounts", employee).status_code == 403


class DigestForecast(SolutionFlow):
    """REST-INS-02: digests through the page's script and the v2 API, the preview count, and a forecast unlock."""
    lab = "rest-ins-digest-forecast"
    account = "leo.martins"

    def legit(self, p) -> None:
        page = p.get("/analytics/digests")
        assert page.status_code == 200 and "D-0101" in page.text and "hard-crm-digests.js" in page.text
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
        saved = p.s.post(PORTAL + "/api/v1/digests", json={"name": "Silver weekly", "segment": "Silver",
                                                           "schedule": "Mondays 07:00"},
                         headers={"X-CSRF-Token": csrf}, timeout=30)
        assert saved.status_code == 201, saved.text
        digest = saved.json()["digestId"]
        preview = p.get(f"/analytics/digests/{digest}")
        assert preview.status_code == 200 and 'data-matches="17"' in preview.text, preview.text[-600:]
        renamed = p.s.post(PORTAL + f"/api/v1/digests/{digest}", json={"name": "Gold weekly", "segment": "Gold",
                                                                       "schedule": "Fridays 16:00"},
                           headers={"X-CSRF-Token": csrf}, timeout=30)
        assert renamed.status_code == 200 and renamed.json()["segment"] == "Gold", renamed.text
        assert 'data-matches="12"' in p.get(f"/analytics/digests/{digest}").text
        token = p.api_token("leo.martins")
        created = p.rest("POST", "/api/v2/digests", token, json_body={"name": "Strategic", "segment": "Strategic",
                                                                      "schedule": "Daily 06:30"})
        assert created.status_code == 201 and created.json()["segment"] == "Strategic", created.text
        refused = p.rest("POST", "/api/v2/digests", token, json_body={"name": "x", "segment": "Platinum",
                                                                      "schedule": "Daily 06:30"})
        assert refused.status_code == 400, refused.text
        names = [d["name"] for d in p.rest("GET", "/api/v2/digests", token).json()["digests"]]
        assert names[:2] == ["Gold accounts weekly", "Silver renewals"] and "Strategic" in names, names
        wrong = p.rest("POST", "/api/v2/forecasts/FY2026/unlock", token, json_body={"code": "AAAAAAAA"})
        assert wrong.status_code == 403 and wrong.json()["error"]["code"] == "invalid_code", wrong.text
        opened = p.rest("POST", "/api/v2/forecasts/FY2026/unlock", token,
                        json_body={"code": issued_value("forecast-code:FY2026", CODE, 8)})
        assert opened.status_code == 200, opened.text
        assert opened.json()["board_pack"]["reference"] == "FCR-" + issued_value("forecast-ref:FY2026", CODE, 10)


FLOWS: dict = {StatementsMediaType.lab: StatementsMediaType(),
               ResellerClientCredentials.lab: ResellerClientCredentials(),
               DigestForecast.lab: DigestForecast()}
