"""The Workplace REST API (/api/v2 and the retired /api/v1): authentication, the edge's method rule, relaying
raw values to the data services, JSON errors and the OpenAPI documents."""
from __future__ import annotations

import json

from stubs import ok
from test_api import issue_token

REPLY = {"status": 200, "content_type": "application/json", "body": '{"site": "MAN", "count": 0, "employees": []}'}


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_openapi_documents(client):
    public = client.get("/api/v2/openapi.json").get_json()
    full = client.get("/api/v2/api-docs").get_json()
    assert public["openapi"].startswith("3.0") and public["servers"][0]["url"].endswith("/api/v2")
    assert "/internal/headcount" not in public["paths"] and "/internal/headcount" in full["paths"]
    assert set(public["paths"]) < set(full["paths"]) and "api-docs" in public["x-generated-from"]
    assert "X-HTTP-Method-Override" in public["info"]["description"]
    assert client.get("/api/v2").get_json()["documentation"] == "/api/v2/openapi.json"


def test_unauthenticated_calls_get_json_errors(client, fake):
    for path in ("/api/v2/sites/MAN/employees", "/api/v2/me/pipeline", "/api/v1/customer-balance?customer=C-1"):
        resp = client.get(path)
        assert resp.status_code == 401 and resp.headers["Content-Type"] == "application/json", path
        assert resp.get_json() == {"error": {"code": "unauthorized", "message": "Authentication required."}}
    assert not fake.calls_to("people", "ops") and not fake.calls_to("crm", "ops")
    missing = client.get("/api/v2/nothing-here")
    assert missing.status_code == 404 and missing.get_json()["error"]["code"] == "not_found"


def test_path_segment_is_relayed_decoded_and_observed(client, fake):
    fake.override("people", "ops", "rest.site_employees", ok(REPLY, op="rest.site_employees"))
    token = issue_token(client)
    resp = client.get("/api/v2/sites/x%27%20or%20@id=%27E1196/employees", headers=bearer(token))
    assert resp.status_code == 200 and resp.headers["Content-Type"] == "application/json"
    assert resp.get_json()["site"] == "MAN"
    call = fake.calls_to("people", "ops", "rest.site_employees")[-1]["body"]
    assert call["params"] == {"site": "x' or @id='E1196"} and call["actor"]["id"] == "U1104"
    obs = fake.observations_for("rest.site_employees")[-1]
    assert obs["trigger"] == "api" and obs["inputs"] == {"site": "x' or @id='E1196"}
    assert '"employees": []' in obs["output_text"]
    # a slash, even encoded, is a different route
    assert client.get("/api/v2/sites/a%2Fb/employees", headers=bearer(token)).status_code == 404


def test_the_edge_forwards_get_and_post_and_honours_the_override(client, fake):
    fake.override("crm", "ops", "rest.territory_set", ok(REPLY, op="rest.territory_set"))
    token = issue_token(client)
    direct = client.put("/api/v2/me/territory", json={"region": "UKI"}, headers=bearer(token))
    assert direct.status_code == 405 and direct.headers["Allow"] == "GET, POST"
    assert direct.get_json()["error"]["code"] == "method_not_allowed"
    assert not fake.calls_to("crm", "ops", "rest.territory_set")
    plain_post = client.post("/api/v2/me/territory", json={"region": "UKI"}, headers=bearer(token))
    assert plain_post.status_code == 405 and plain_post.get_json()["error"]["code"] == "method_not_allowed"
    tunnelled = client.post("/api/v2/me/territory", data='{"region": "UKI"}', content_type="application/json",
                            headers={**bearer(token), "X-HTTP-Method-Override": "PUT"})
    assert tunnelled.status_code == 200
    assert fake.calls_to("crm", "ops", "rest.territory_set")[-1]["body"]["params"] == {"body": '{"region": "UKI"}'}


def test_bodies_are_relayed_as_text(client, fake):
    fake.override("intranet", "ops", "rest.documents_search", ok(REPLY, op="rest.documents_search"))
    token = issue_token(client)
    xml = "<search><keywords>policy</keywords></search>"
    client.post("/api/v2/documents/search", data=xml, content_type="application/xml", headers=bearer(token))
    params = fake.calls_to("intranet", "ops", "rest.documents_search")[-1]["body"]["params"]
    assert params == {"content_type": "application/xml", "body": xml, "clearance": "internal"}
    bad = client.post("/api/v2/batch", data="{}", content_type="text/plain", headers=bearer(token))
    assert bad.status_code == 415 and not fake.calls_to("people", "ops", "rest.batch")


def test_partner_session_issues_a_customer_token(client, fake):
    account = {"id": "PA-0023", "number": "CA-10023", "company": "Fennwick Bakeries Ltd", "customer": "C-20402",
               "email": "accounts@fennwick-bakeries.example"}
    fake.override("crm", "ops", "rest.partner_session",
                  ok({"account": account}, op="rest.partner_session", selected=["PA-0023"],
                     event={"type": "session.issued", "object": "PA-0023"}))
    resp = client.post("/api/v2/partner/sessions", data='{"account": 10023, "pin": 1}', content_type="application/json")
    assert resp.status_code == 201, resp.get_data(as_text=True)
    out = resp.get_json()
    assert out["account"] == {"number": "CA-10023", "company": "Fennwick Bakeries Ltd"}
    assert fake.calls_to("crm", "ops", "rest.partner_session")[-1]["body"]["params"] == {
        "body": '{"account": 10023, "pin": 1}'}
    mine = client.get("/api/v2/partner/account", headers=bearer(out["token"]))
    assert mine.status_code == 200 and mine.get_json()["account"]["number"] == "CA-10023"
    # an employee endpoint refuses the partner token
    assert client.get("/api/v2/me/pipeline", headers=bearer(out["token"])).status_code == 403


def test_partner_session_failure(client, fake):
    from stubs import fail
    fake.override("crm", "ops", "rest.partner_session", fail("invalid_credentials", "x", op="rest.partner_session"))
    resp = client.post("/api/v2/partner/sessions", data='{"account": 1, "pin": 2}', content_type="application/json")
    assert resp.status_code == 401 and resp.get_json()["error"]["code"] == "invalid_credentials"


def test_service_status_and_body_come_back_unchanged(client, fake):
    v1 = {"status": 500, "content_type": "application/json", "body": json.dumps({"status": 500, "message": "boom"})}
    fake.override("crm", "ops", "rest.v1_customer_balance", ok(v1, op="rest.v1_customer_balance"))
    token = issue_token(client)
    resp = client.get("/api/v1/customer-balance?customer=C-20402", headers=bearer(token))
    assert resp.status_code == 500 and resp.get_json() == {"status": 500, "message": "boom"}


def test_workplace_api_page(login):
    client = login("jordan.reyes")
    page = client.get("/developers/workplace-api").get_data(as_text=True)
    assert "/api/v2/openapi.json" in page and "X-HTTP-Method-Override" in page and "/api/v1/customer-balance" in page
    assert "/developers/workplace-api" in client.get("/developers").get_data(as_text=True)
