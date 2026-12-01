"""Sessions, CSRF, cookies, security headers, body limits and the internal revoke API."""
from __future__ import annotations

import socket

from conftest import LAB_CONTROL_TOKEN, get_csrf, sign_in, sign_in_customer
from stubs import PASSWORD

from nexacorp.dispatch import PortDispatcher

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
       "base-uri 'self'; form-action 'self'")


def assert_security_headers(resp):
    assert resp.headers["Content-Security-Policy"] == CSP
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["Referrer-Policy"] == "same-origin"


def cookie_names(resp):
    return [h.split("=", 1)[0].strip() for h in resp.headers.getlist("Set-Cookie")]


# ------------------------------------------------------------------------------------- headers
def test_security_headers_everywhere(client, login, internal_app):
    for path in ("/login", "/healthz", "/static/css/portal.css", "/static/js/onboarding.js", "/nope",
                 "/account/login", "/privacy"):
        assert_security_headers(client.get(path))
    login("jordan.reyes")
    for path in ("/dashboard", "/employees", "/customers", "/developers"):
        assert_security_headers(client.get(path))
    assert_security_headers(client.post("/api/employees/search", data="<x/>", content_type="application/xml"))
    assert_security_headers(internal_app.test_client().get("/healthz"))


def test_healthz(client, internal_app):
    resp = client.get("/healthz")
    assert resp.status_code == 200 and resp.get_json() == {"ok": True}
    assert internal_app.test_client().get("/healthz").get_json() == {"ok": True}


def test_no_inline_scripts_or_styles(client, login):
    login("nina.patel")
    for path in ("/dashboard", "/onboarding/new", "/employees/E1104", "/analytics/revenue"):
        html = client.get(path).get_data(as_text=True)
        assert "<script>" not in html and " style=" not in html and "<style" not in html
        assert "onclick=" not in html and "javascript:" not in html


# ------------------------------------------------------------------------------------- cookies
def test_every_cookie_carries_the_nexacorp_prefix(client, fake):
    seen = []
    seen += cookie_names(client.get("/login"))
    seen += cookie_names(sign_in(client, "leo.martins"))
    for path in ("/dashboard", "/customers", "/analytics/revenue", "/admin/reports", "/logout"):
        seen += cookie_names(client.get(path))
    seen += cookie_names(client.get("/account/login"))
    seen += cookie_names(sign_in_customer(client))
    seen += cookie_names(client.get("/account"))
    assert seen, "expected the session cookie to be set"
    assert all(name.startswith("nexacorp_") for name in seen), seen


def test_session_cookie_flags(client):
    resp = client.get("/login")
    header = next(h for h in resp.headers.getlist("Set-Cookie") if h.startswith("nexacorp_portal_sid="))
    assert "HttpOnly" in header and "SameSite=Lax" in header and "Path=/" in header
    assert "Max-Age=28800" in header


def test_sign_in_rotates_the_session_id(client):
    client.get("/login")
    before = client.get_cookie("nexacorp_portal_sid").value
    sign_in(client, "jordan.reyes")
    after = client.get_cookie("nexacorp_portal_sid").value
    assert before != after
    assert client.get("/dashboard").status_code == 200


def test_logout_ends_the_session(client, login):
    login("jordan.reyes")
    sid = client.get_cookie("nexacorp_portal_sid").value
    resp = client.get("/logout")
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/login")
    client.set_cookie("nexacorp_portal_sid", sid)
    assert client.get("/dashboard").status_code == 302


def test_forged_session_cookie_is_ignored(client):
    client.set_cookie("nexacorp_portal_sid", "not-a-real-session")
    resp = client.get("/dashboard")
    assert resp.status_code == 302 and "/login" in resp.headers["Location"]


# ---------------------------------------------------------------------------------------- CSRF
def test_csrf_required_on_sign_in(client, fake):
    resp = client.post("/login", data={"username": "jordan.reyes", "password": PASSWORD})
    assert resp.status_code == 400
    assert not fake.calls_to("people", "ops", "auth.signin")
    client.get("/login")
    resp = client.post("/login", data={"username": "jordan.reyes", "password": PASSWORD, "csrf_token": "forged"})
    assert resp.status_code == 400
    assert "Your session has expired" in resp.get_data(as_text=True)


def test_csrf_required_on_every_form(client, login, fake):
    login("leo.martins")
    for path, data in [
        ("/employees/saved", {"action": "save", "name": "x", "department": "FIN", "keyword": ""}),
        ("/admin/reports/new", {"name": "x", "region": "UKI", "segment": "Gold", "columns": ["name"]}),
        ("/admin/reports/RPT-002/run", {}),
        ("/documents/DOC-2026-0187/release", {"code": "AAAA"}),
        ("/documents/archives/LH-2026-03", {"passphrase": "x"}),
        ("/organization/briefings", {"codename": "x"}),
        ("/settings/api-tokens", {"name": "script"}),
        ("/logout", {}),
    ]:
        resp = client.post(path, data=data)
        assert resp.status_code == 400, path
    assert not fake.calls_to(kind="ops", name="searches.save")
    assert not fake.calls_to(kind="ops", name="reports.run")


def test_csrf_header_accepted_for_same_session(client, login, fake):
    login("jordan.reyes")
    token = get_csrf(client, "/employees/saved")
    resp = client.post("/employees/saved", data={"action": "delete", "id": "SS-0001"},
                       headers={"X-CSRF-Token": token})
    assert resp.status_code == 302


def test_csrf_token_is_bound_to_the_session(app, fake):
    first, second = app.test_client(), app.test_client()
    sign_in(first, "jordan.reyes")
    token = get_csrf(first, "/employees/saved")
    sign_in(second, "jordan.reyes")
    resp = second.post("/employees/saved", data={"action": "delete", "id": "SS-0001", "csrf_token": token})
    assert resp.status_code == 400


# ------------------------------------------------------------------------------------- limits
def test_request_body_cap(client, login):
    login("jordan.reyes")
    token = get_csrf(client, "/employees/saved")
    resp = client.post("/employees/saved", data={"csrf_token": token, "keyword": "x" * (70 * 1024)})
    assert resp.status_code == 413
    resp = client.post("/api/employees/search", data="<a>" + "x" * (70 * 1024) + "</a>",
                       content_type="application/xml", headers={"X-CSRF-Token": token})
    assert resp.status_code == 413
    assert resp.headers["Content-Type"].startswith("application/xml")


def test_open_redirect_is_refused(client, fake):
    token = get_csrf(client, "/login")
    for target in ("//evil.example/", "https://evil.example/", "/\\evil.example"):
        client.get("/logout")
        token = get_csrf(client, "/login")
        resp = client.post(f"/login?next={target}",
                           data={"username": "jordan.reyes", "password": PASSWORD, "csrf_token": token})
        assert resp.headers["Location"] in ("/dashboard", "http://localhost/dashboard"), target
    client.get("/logout")
    token = get_csrf(client, "/login")
    resp = client.post("/login?next=/employees%3Fq%3Dann",
                       data={"username": "jordan.reyes", "password": PASSWORD, "csrf_token": token})
    assert resp.headers["Location"].endswith("/employees?q=ann")


# ------------------------------------------------------------------------------- service calls
def test_service_key_and_actor_are_sent(client, login, fake):
    login("jordan.reyes")
    client.get("/employees?q=ann")
    call = fake.calls_to("people", "ops", "directory.search")[-1]
    assert call["headers"]["X-NexaCorp-Service-Key"] == "test-service-key"
    assert call["body"]["params"] == {"q": "ann"}
    assert call["body"]["actor"] == {"id": "U1104", "kind": "employee", "employee": "E1104",
                                     "username": "jordan.reyes", "display": "Jordan Reyes", "roles": ["employee"]}
    assert call["body"]["request_ref"].startswith("r-")


def test_customer_actor_shape(client, fake):
    sign_in_customer(client)
    client.get("/account")
    call = fake.calls_to("crm", "data", "customer_portal")[-1]
    assert call["body"]["actor"] == {"id": "PA-0023", "kind": "customer", "customer": "C-20402",
                                     "number": "CA-10023", "display": "Fennwick Bakeries Ltd", "roles": ["customer"]}
    assert call["body"]["params"] == {"account_id": "PA-0023"}


def test_clearance_follows_roles(app, fake):
    expected = {"jordan.reyes": "internal", "nina.patel": "confidential", "victoria.ashdown": "restricted"}
    for user, level in expected.items():
        c = app.test_client()
        sign_in(c, user)
        c.get("/documents/search?q=policy")
        assert fake.calls_to("intranet", "ops", "documents.search")[-1]["body"]["params"]["clearance"] == level


# --------------------------------------------------------------------------- internal endpoint
def test_internal_revoke_requires_the_token(internal_app):
    c = internal_app.test_client()
    assert c.post("/internal/sessions/revoke", json={"all": True}).status_code == 401
    assert c.post("/internal/sessions/revoke", json={"all": True},
                  headers={"X-Lab-Control-Token": "wrong"}).status_code == 401
    resp = c.post("/internal/sessions/revoke", json={"all": True}, headers={"X-Lab-Control-Token": LAB_CONTROL_TOKEN})
    assert resp.status_code == 200 and resp.get_json()["ok"] is True
    assert c.post("/internal/sessions/revoke", data="x", headers={"X-Lab-Control-Token": LAB_CONTROL_TOKEN}
                  ).status_code == 400


def test_internal_revoke_by_account(app, internal_app, fake):
    jordan, leo = app.test_client(), app.test_client()
    sign_in(jordan, "jordan.reyes")
    sign_in(leo, "leo.martins")
    resp = internal_app.test_client().post("/internal/sessions/revoke", json={"accounts": ["U1104"]},
                                           headers={"X-Lab-Control-Token": LAB_CONTROL_TOKEN})
    assert resp.get_json() == {"ok": True, "revoked": 1}
    assert jordan.get("/dashboard").status_code == 302
    assert leo.get("/dashboard").status_code == 200


def test_internal_revoke_all_includes_api_tokens(app, internal_app, fake):
    c = app.test_client()
    sign_in(c, "jordan.reyes")
    token = get_csrf(c, "/settings/api-tokens")
    html = c.post("/settings/api-tokens", data={"name": "sync", "csrf_token": token}).get_data(as_text=True)
    raw = html.split('class="code token-value"><code>')[1].split("<")[0]
    api = app.test_client()
    ok = api.post("/api/employees/search", data="<employeeSearch/>", content_type="application/xml",
                  headers={"X-NexaCorp-Token": raw})
    assert ok.status_code == 200
    resp = internal_app.test_client().post("/internal/sessions/revoke", json={"all": True},
                                           headers={"X-Lab-Control-Token": LAB_CONTROL_TOKEN})
    assert resp.get_json()["revoked"] == 2
    assert c.get("/dashboard").status_code == 302
    denied = api.post("/api/employees/search", data="<employeeSearch/>", content_type="application/xml",
                      headers={"X-NexaCorp-Token": raw})
    assert denied.status_code == 401


def test_internal_routes_are_not_on_the_public_app(client):
    resp = client.post("/internal/sessions/revoke", json={"all": True},
                       headers={"X-Lab-Control-Token": LAB_CONTROL_TOKEN})
    assert resp.status_code in (400, 404)


def test_port_dispatcher_routes_by_socket_port(app, internal_app):
    calls = []

    def make(name):
        def wsgi(environ, start_response):
            calls.append(name)
            start_response("200 OK", [])
            return [b""]
        return wsgi

    dispatcher = PortDispatcher(make("public"), make("internal"), internal_port=9000)

    class FakeSocket:
        def __init__(self, port):
            self.port = port

        def getsockname(self):
            return ("0.0.0.0", self.port)

    for port, environ_extra in ((9000, {}), (8000, {}), (None, {"SERVER_PORT": "9000"})):
        environ = dict(environ_extra)
        if port is not None:
            environ["gunicorn.socket"] = FakeSocket(port)
        dispatcher(environ, lambda *a: None)
    assert calls == ["internal", "public", "public"]
    # A real socket reports its own bound port.
    sock = socket.socket()
    try:
        sock.bind(("127.0.0.1", 0))
        assert sock.getsockname()[1] > 0
    finally:
        sock.close()
