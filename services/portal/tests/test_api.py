"""The public XML API front: authentication, relaying and errors."""
from __future__ import annotations

from conftest import get_csrf, sign_in, sign_in_customer
from stubs import PASSWORD

TOKEN_REQUEST = (f"<tokenRequest><username>jordan.reyes</username><password>{PASSWORD}</password>"
                 "</tokenRequest>")
SEARCH = ("<employeeSearch><criteria><department>OPS</department></criteria><fields>"
          '<field path="name/display"/></fields></employeeSearch>')


def issue_token(client) -> str:
    resp = client.post("/api/auth/token", data=TOKEN_REQUEST, content_type="application/xml")
    assert resp.status_code == 200, resp.get_data(as_text=True)
    return resp.get_data(as_text=True).split('token="')[1].split('"')[0]


def test_token_issue(client, fake):
    resp = client.post("/api/auth/token", data=TOKEN_REQUEST, content_type="application/xml")
    body = resp.get_data(as_text=True)
    assert resp.status_code == 200 and resp.headers["Content-Type"] == "application/xml; charset=utf-8"
    assert body.startswith('<?xml version="1.0" encoding="UTF-8"?>\n<tokenResponse token="nxc_')
    assert 'expires="20' in body and body.rstrip().endswith("/>")
    assert fake.calls_to("people", "data", "api_token_request")[-1]["body"]["params"] == {"body": TOKEN_REQUEST}
    assert not fake.observations_for("api_token_request")


def test_token_issue_failures(client):
    resp = client.post("/api/auth/token", data=TOKEN_REQUEST.replace(PASSWORD, "nope"),
                       content_type="application/xml")
    assert resp.status_code == 401
    assert '<error code="invalid_credentials">Incorrect username or password.</error>' in resp.get_data(as_text=True)
    resp = client.post("/api/auth/token", data="<other/>", content_type="application/xml")
    assert resp.status_code == 400 and 'code="bad_request"' in resp.get_data(as_text=True)


def test_unauthenticated_calls_get_the_xml_error(client, fake):
    for path in ("/api/employees/search", "/api/documents/search", "/api/reports/headcount"):
        resp = client.post(path, data=SEARCH, content_type="application/xml")
        assert resp.status_code == 401, path
        assert resp.headers["Content-Type"].startswith("application/xml")
        assert '<error code="unauthorized">Authentication required.</error>' in resp.get_data(as_text=True)
    resp = client.post("/api/employees/search", data=SEARCH, content_type="application/xml",
                       headers={"X-NexaCorp-Token": "nxc_forged"})
    assert resp.status_code == 401
    assert not fake.calls_to("people", "ops", "api.employees_search")


def test_token_relays_the_service_response(client, fake):
    raw = issue_token(client)
    resp = client.post("/api/employees/search", data=SEARCH, content_type="application/xml",
                       headers={"X-NexaCorp-Token": raw})
    assert resp.status_code == 200
    assert resp.headers["Content-Type"] == "application/xml; charset=utf-8"
    assert resp.get_data(as_text=True).startswith("<employeeSearchResponse")
    call = fake.calls_to("people", "ops", "api.employees_search")[-1]["body"]
    assert call["params"] == {"body": SEARCH} and call["actor"]["id"] == "U1104"


def test_headcount_and_documents(client, fake):
    raw = issue_token(client)
    resp = client.post("/api/reports/headcount", data="<headcountRequest><department>OPS</department>"
                       "</headcountRequest>", content_type="application/xml", headers={"X-NexaCorp-Token": raw})
    assert resp.status_code == 200 and "<headcountResponse" in resp.get_data(as_text=True)
    resp = client.post("/api/documents/search", data="<documentSearch><keywords>retention</keywords>"
                       "</documentSearch>", content_type="text/xml", headers={"X-NexaCorp-Token": raw})
    assert resp.status_code == 200 and "DOC-2026-0112" in resp.get_data(as_text=True)


def test_session_needs_the_csrf_header(client, fake):
    sign_in(client, "jordan.reyes")
    resp = client.post("/api/employees/search", data=SEARCH, content_type="application/xml")
    assert resp.status_code == 401
    token = get_csrf(client, "/employees/saved")
    resp = client.post("/api/employees/search", data=SEARCH, content_type="application/xml",
                       headers={"X-CSRF-Token": token})
    assert resp.status_code == 200


def test_customers_cannot_use_the_api(client, fake):
    sign_in_customer(client)
    token = get_csrf(client, "/account/support")
    resp = client.post("/api/employees/search", data=SEARCH, content_type="application/xml",
                       headers={"X-CSRF-Token": token})
    assert resp.status_code == 403 and 'code="forbidden"' in resp.get_data(as_text=True)


def test_content_type_and_encoding(client, fake):
    raw = issue_token(client)
    resp = client.post("/api/employees/search", data=SEARCH, content_type="application/json",
                       headers={"X-NexaCorp-Token": raw})
    assert resp.status_code == 415 and 'code="unsupported_media_type"' in resp.get_data(as_text=True)
    resp = client.post("/api/employees/search", data=b"<a>\xff</a>", content_type="application/xml",
                       headers={"X-NexaCorp-Token": raw})
    assert resp.status_code == 400
    resp = client.post("/api/employees/search", data="", content_type="application/xml",
                       headers={"X-NexaCorp-Token": raw})
    assert resp.status_code == 400


def test_service_error_and_content_type_are_sanitised(client, fake):
    raw = issue_token(client)
    fake.override("people", "ops", "api.employees_search", {
        "ok": False, "error": {"kind": "bad_request", "message": "Unknown element <x>."},
        "meta": {"op": "api.employees_search", "mode": "secure", "selected": [], "error_kind": "bad_request"}})
    resp = client.post("/api/employees/search", data=SEARCH, content_type="application/xml",
                       headers={"X-NexaCorp-Token": raw})
    assert resp.status_code == 400
    assert '<error code="bad_request">Unknown element &lt;x&gt;.</error>' in resp.get_data(as_text=True)
    fake.override("people", "ops", "api.employees_search", {
        "ok": True, "result": {"status": 200, "content_type": "text/html", "body": "<b>hi</b>"}, "meta": {}})
    resp = client.post("/api/employees/search", data=SEARCH, content_type="application/xml",
                       headers={"X-NexaCorp-Token": raw})
    assert resp.headers["Content-Type"] == "application/xml; charset=utf-8"


def test_get_is_not_allowed(client):
    resp = client.get("/api/employees/search")
    assert resp.status_code == 405 and resp.headers["Content-Type"].startswith("application/xml")


def test_service_down_gives_xml_503(client, fake):
    raw = issue_token(client)
    fake.down.add("intranet")
    resp = client.post("/api/documents/search", data="<documentSearch/>", content_type="application/xml",
                       headers={"X-NexaCorp-Token": raw})
    assert resp.status_code == 503 and 'code="unavailable"' in resp.get_data(as_text=True)
