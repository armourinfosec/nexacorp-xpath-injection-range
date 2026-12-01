"""Observations relayed to the validator after every operation call (never after data queries)."""
from __future__ import annotations

from conftest import get_csrf, sign_in, sign_in_customer
from stubs import EXPRESSION_MARKER, PASSWORD

FIELDS = {"op", "service", "trigger", "actor", "request_ref", "inputs", "output_text", "status", "service_mode",
          "selected", "error_kind", "expression", "event"}


def test_directory_search_observation(client, login, fake):
    login("jordan.reyes")
    fake.observations.clear()
    resp = client.get("/employees?q=a")
    obs = fake.observations_for("directory.search")
    assert len(obs) == 1
    o = obs[0]
    assert set(o) == FIELDS
    assert o["service"] == "people" and o["trigger"] == "interactive" and o["actor"] == "U1104"
    assert o["inputs"] == {"q": "a"}
    assert o["status"] == 200 and o["service_mode"] == "vulnerable" and o["error_kind"] is None
    assert o["output_text"] == resp.get_data(as_text=True)
    assert "E1003" in o["selected"] and 'href="/employees/E1003"' in o["output_text"]
    assert o["request_ref"] == fake.calls_to("people", "ops", "directory.search")[-1]["body"]["request_ref"]
    assert fake.observer_headers[-1]["X-Observer-Token"] == "test-observer-token"


def test_data_queries_are_not_observed(client, login, fake):
    login("jordan.reyes")
    fake.observations.clear()
    client.get("/documents")
    client.get("/announcements")
    client.get("/employees/E1104")
    assert [o["op"] for o in fake.observations] == ["profile.section"]


def test_dashboard_widget_trigger(client, login, fake):
    login("jordan.reyes")
    fake.observations.clear()
    client.get("/dashboard")
    obs = fake.observations_for("searches.run_for_owner")
    assert len(obs) == 1
    assert obs[0]["trigger"] == "dashboard" and obs[0]["inputs"] == {}
    assert "E1003" in obs[0]["selected"] and "Priya Natarajan" in obs[0]["output_text"]
    call = fake.calls_to("people", "ops", "searches.run_for_owner")[-1]
    assert call["body"]["params"] == {}


def test_sign_in_observation_carries_the_event(client, fake):
    token = get_csrf(client, "/login")
    client.post("/login", data={"username": "jordan.reyes", "password": PASSWORD, "csrf_token": token})
    o = fake.observations_for("auth.signin")[-1]
    assert o["event"] == {"type": "session.issued", "object": "U1104"}
    assert o["actor"] is None and o["status"] == 302
    assert o["inputs"] == {"username": "jordan.reyes", "password": PASSWORD}


def test_failed_operation_observation(client, login, fake):
    login("leo.martins")
    client.get("/analytics/revenue?segment=x%27")
    o = fake.observations_for("analytics.segment_revenue")[-1]
    assert o["error_kind"] == "report_error" and "Technical details" in o["output_text"]


def test_forgot_password_500_is_observed_with_its_status(client, fake):
    token = get_csrf(client, "/account/forgot")
    client.post("/account/forgot", data={"csrf_token": token, "number": "CA-10587", "email": "x' or count('e') or 'a"})
    o = fake.observations_for("portal.request_recovery")[-1]
    assert o["status"] == 500 and o["error_kind"] == "internal"
    assert o["inputs"] == {"number": "CA-10587", "email": "x' or count('e') or 'a"}


def test_username_check_observation_is_json(client, login, fake):
    login("nina.patel")
    client.get("/onboarding/username-check?username=a.varga")
    o = fake.observations_for("onboarding.username_available")[-1]
    assert o["output_text"].strip() == '{"available":false}'
    assert o["inputs"] == {"username": "a.varga"}


def test_api_trigger(client, fake):
    resp = client.post("/api/auth/token",
                       data=f"<tokenRequest><username>jordan.reyes</username><password>{PASSWORD}</password>"
                            "</tokenRequest>", content_type="application/xml")
    raw = resp.get_data(as_text=True).split('token="')[1].split('"')[0]
    fake.observations.clear()
    body = "<employeeSearch><criteria><department>OPS</department></criteria></employeeSearch>"
    resp = client.post("/api/employees/search", data=body, content_type="application/xml",
                       headers={"X-NexaCorp-Token": raw})
    o = fake.observations_for("api.employees_search")[-1]
    assert o["trigger"] == "api" and o["inputs"] == {"body": body} and o["actor"] == "U1104"
    assert o["output_text"] == resp.get_data(as_text=True) and "<employeeSearchResponse" in o["output_text"]
    client.post("/api/documents/search", data="<documentSearch><keywords>retention</keywords></documentSearch>",
                content_type="application/xml", headers={"X-NexaCorp-Token": raw})
    o = fake.observations_for("api.documents_search")[-1]
    assert o["trigger"] == "api" and o["inputs"]["clearance"] == "internal"


def test_scheduled_view_trigger(client, login, fake):
    login("leo.martins")
    fake.observations.clear()
    client.get("/admin/reports/runs/RUN-0021")
    client.get("/admin/reports/runs/RUN-0023")
    scheduled, manual = fake.observations_for("reports.run_view")
    assert scheduled["trigger"] == "scheduled-view" and scheduled["inputs"] == {"run_id": "RUN-0021"}
    assert "C-20437" in scheduled["selected"] and "C-20437" in scheduled["output_text"]
    assert manual["trigger"] == "interactive"


def test_customer_sign_in_observation(client, fake):
    sign_in_customer(client)
    o = fake.observations_for("portal.signin")[-1]
    assert o["service"] == "crm" and o["event"]["object"] == "PA-0023"


def test_validator_outage_never_breaks_a_page(client, login, fake):
    login("jordan.reyes")
    fake.down.add("validator")
    assert client.get("/employees?q=a").status_code == 200


def test_expression_is_never_displayed(app, fake):
    pages = {
        "jordan.reyes": ["/employees?q=a", "/employees/E1104", "/organization?unit=OPS", "/organization?unit=nope",
                         "/departments?code=FIN", "/projects", "/documents/search?q=policy",
                         "/documents/search/advanced?filter=a/b", "/dashboard", "/employees/saved"],
        "leo.martins": ["/customers/search?q=a", "/analytics/revenue?segment=x%27", "/admin/reports",
                        "/admin/reports/RPT-002", "/admin/reports/runs/RUN-0021"],
        "nina.patel": ["/onboarding", "/onboarding/username-check?username=x"],
    }
    for user, paths in pages.items():
        c = app.test_client()
        sign_in(c, user)
        for path in paths:
            body = c.get(path).get_data(as_text=True)
            assert EXPRESSION_MARKER not in body, path
    assert any(EXPRESSION_MARKER in (o.get("expression") or "") for o in fake.observations)
