"""The SOAP services (/soap/<Service>): service descriptions, SOAP 1.1 and 1.2 routing by action, authentication,
relaying the envelope as text, and the faults the portal writes itself."""
from __future__ import annotations

from conftest import page_csrf
from stubs import ok
from test_api import issue_token

SOAP11 = "http://schemas.xmlsoap.org/soap/envelope/"
SOAP12 = "http://www.w3.org/2003/05/soap-envelope"
ENVELOPE = (f'<soap:Envelope xmlns:soap="{SOAP11}" xmlns:hr="urn:nexacorp:hr:2023"><soap:Body>'
            "<hr:FindEmployees><hr:departmentCode>FIN</hr:departmentCode></hr:FindEmployees></soap:Body></soap:Envelope>")
REPLY = {"status": 200, "content_type": "text/xml; charset=utf-8",
         "body": f'<soap:Envelope xmlns:soap="{SOAP11}"><soap:Body><x:FindEmployeesResponse xmlns:x="urn:nexacorp:hr:2023"/>'
                 "</soap:Body></soap:Envelope>"}
SERVICES = ("HRDirectory", "PartnerBilling", "CustomerAccounts", "RecordsRegistry")


def soap11(action: str, token: str | None = None) -> dict:
    headers = {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": f'"{action}"'}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def test_every_service_publishes_its_description(client):
    for name in SERVICES:
        resp = client.get(f"/soap/{name}?wsdl")
        text = resp.get_data(as_text=True)
        assert resp.status_code == 200 and resp.headers["Content-Type"].startswith("text/xml"), name
        assert "{{ADDRESS}}" not in text and f'location="http://localhost/soap/{name}"' in text, name
        assert "definitions" in text and "<!DOCTYPE" not in text, name
    assert client.get("/soap/HRDirectory?WSDL").status_code == 200
    plain = client.get("/soap/HRDirectory")
    assert plain.status_code == 405 and "<faultcode>soap:Client</faultcode>" in plain.get_data(as_text=True)
    assert client.get("/soap/Nothing?wsdl").status_code == 404


def test_every_documented_action_is_routed():
    from nexacorp.views.soap import SERVICES as ROUTES, _description
    for name, endpoint in ROUTES.items():
        text = _description(name)
        for action in endpoint.actions:
            assert f'soapAction="{action}"' in text, (name, action)
    ops = [op for endpoint in ROUTES.values() for op in endpoint.actions.values()]
    assert len(set(ops)) == 11 and all(op.startswith("soap.") for op in ops)


def test_the_new_services_publish_their_descriptions_and_route_every_action():
    """PayrollGateway, TreasuryServices, CreditControl and RecordsArchive (views/hard_*.py) join the relay; every
    action they route is declared in their WSDL, and only some are listed on the developer page."""
    from nexacorp.views.soap import SERVICES as BASE, _description, _endpoints
    new = {name: endpoint for name, endpoint in _endpoints().items() if name not in BASE}
    assert sorted(new) == ["CreditControl", "PayrollGateway", "RecordsArchive", "TreasuryServices"]
    old_ops = {op for endpoint in BASE.values() for op in endpoint.actions.values()}
    new_ops = [op for endpoint in new.values() for op in endpoint.actions.values()]
    assert len(new_ops) == len(set(new_ops)) and not old_ops & set(new_ops)
    for name, endpoint in new.items():
        text = _description(name)
        assert text and "{{ADDRESS}}" in text and "<!DOCTYPE" not in text, name
        for action in endpoint.actions:
            assert f'soapAction="{action}"' in text, (name, action)


def test_new_services_are_served_and_listed(client, login):
    for name in ("PayrollGateway", "TreasuryServices", "CreditControl", "RecordsArchive"):
        resp = client.get(f"/soap/{name}?wsdl")
        assert resp.status_code == 200 and f'location="http://localhost/soap/{name}"' in resp.get_data(as_text=True)
    html = login("jordan.reyes").get("/developers/soap").get_data(as_text=True)
    for name in ("PayrollGateway", "TreasuryServices", "RecordsArchive"):
        assert f'href="/soap/{name}?wsdl"' in html, name
    assert "CreditControl" not in html          # found through the credit control page, not the developer page


def test_soap11_request_is_relayed_as_text_and_observed(client, fake):
    fake.override("people", "ops", "soap.hr_find_employees", ok(REPLY, op="soap.hr_find_employees"))
    token = issue_token(client)
    resp = client.post("/soap/HRDirectory", data=ENVELOPE, headers=soap11("urn:nexacorp:hr:2023#FindEmployees", token))
    assert resp.status_code == 200 and resp.headers["Content-Type"] == "text/xml; charset=utf-8"
    assert resp.get_data(as_text=True) == REPLY["body"]
    call = fake.calls_to("people", "ops", "soap.hr_find_employees")[-1]["body"]
    assert call["params"] == {"envelope": ENVELOPE, "soap_version": "1.1", "action": "urn:nexacorp:hr:2023#FindEmployees"}
    assert call["actor"]["id"] == "U1104"
    obs = fake.observations_for("soap.hr_find_employees")[-1]
    assert obs["trigger"] == "api" and "FindEmployeesResponse" in obs["output_text"]


def test_soap12_action_parameter_and_legacy_action(client, fake):
    fake.override("people", "ops", "soap.hr_get_my_team", ok(REPLY, op="soap.hr_get_my_team"))
    fake.override("people", "ops", "soap.hr_verify_employee", ok(REPLY, op="soap.hr_verify_employee"))
    token = issue_token(client)
    envelope = f'<soap:Envelope xmlns:soap="{SOAP12}"><soap:Body/></soap:Envelope>'
    resp = client.post("/soap/HRDirectory", data=envelope, headers={
        "Content-Type": 'application/soap+xml; charset=utf-8; action="urn:nexacorp:hr:2023#GetMyTeam"',
        "Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    params = fake.calls_to("people", "ops", "soap.hr_get_my_team")[-1]["body"]["params"]
    assert params["soap_version"] == "1.2" and params["action"] == "urn:nexacorp:hr:2023#GetMyTeam"
    legacy = "http://hr.nexacorp.example/2019/VerifyEmployee"
    client.post("/soap/HRDirectory", data=ENVELOPE, headers=soap11(legacy, token))
    assert fake.calls_to("people", "ops", "soap.hr_verify_employee")[-1]["body"]["params"]["action"] == legacy


def test_routing_and_authentication_faults(client, fake):
    token = issue_token(client)
    missing = client.post("/soap/HRDirectory", data=ENVELOPE, headers=soap11("urn:nexacorp:hr:2023#FindEmployees"))
    assert missing.status_code == 401 and "<faultcode>soap:Client</faultcode>" in missing.get_data(as_text=True)
    unknown = client.post("/soap/HRDirectory", data=ENVELOPE, headers=soap11("urn:nexacorp:hr:2023#DeleteAll", token))
    assert unknown.status_code == 500 and "is not supported by HRDirectory" in unknown.get_data(as_text=True)
    no_action = client.post("/soap/HRDirectory", data=ENVELOPE,
                            headers={"Content-Type": "text/xml", "Authorization": f"Bearer {token}"})
    assert "SOAPAction header is required" in no_action.get_data(as_text=True)
    wrong_type = client.post("/soap/HRDirectory", data=ENVELOPE,
                             headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    assert wrong_type.status_code == 415
    sender = client.post("/soap/HRDirectory", data=ENVELOPE, headers={
        "Content-Type": 'application/soap+xml; action="urn:nexacorp:hr:2023#Nope"', "Authorization": f"Bearer {token}"})
    body = sender.get_data(as_text=True)
    assert sender.status_code == 400 and "<soap:Value>soap:Sender</soap:Value>" in body and SOAP12 in body
    assert not fake.calls_to("people", "ops")


def test_partner_billing_needs_no_portal_token(client, fake):
    fake.override("crm", "ops", "soap.billing_statement", ok(REPLY, op="soap.billing_statement"))
    resp = client.post("/soap/PartnerBilling", data=ENVELOPE,
                       headers=soap11("urn:nexacorp:billing:2024#GetAccountStatement"))
    assert resp.status_code == 200
    call = fake.calls_to("crm", "ops", "soap.billing_statement")[-1]["body"]
    assert call["actor"] is None and call["params"]["envelope"] == ENVELOPE


def test_faults_from_the_service_are_relayed_unchanged(client, fake):
    fault = {"status": 500, "content_type": "text/xml; charset=utf-8",
             "body": f'<soap:Envelope xmlns:soap="{SOAP11}"><soap:Body><soap:Fault><faultcode>soap:Client</faultcode>'
                     "<faultstring>The message could not be parsed.</faultstring></soap:Fault></soap:Body></soap:Envelope>"}
    fake.override("intranet", "ops", "soap.records_search", ok(fault, op="soap.records_search"))
    token = issue_token(client)
    resp = client.post("/soap/RecordsRegistry", data="<!DOCTYPE x []><x/>",
                       headers=soap11("urn:nexacorp:records:2021#SearchRecords", token))
    assert resp.status_code == 500 and resp.get_data(as_text=True) == fault["body"]


def test_session_callers_need_the_csrf_header(login, fake):
    client = login("jordan.reyes")
    csrf = page_csrf(client, "/settings/api-tokens")
    fake.override("intranet", "ops", "soap.records_search", ok(REPLY, op="soap.records_search"))
    headers = soap11("urn:nexacorp:records:2021#SearchRecords")
    assert client.post("/soap/RecordsRegistry", data=ENVELOPE, headers=headers).status_code == 401
    resp = client.post("/soap/RecordsRegistry", data=ENVELOPE, headers={**headers, "X-CSRF-Token": csrf})
    assert resp.status_code == 200


def test_developers_soap_page(login):
    client = login("jordan.reyes")
    html = client.get("/developers/soap").get_data(as_text=True)
    for name in SERVICES:
        assert f'href="/soap/{name}?wsdl"' in html
    assert "UsernameToken" in html and "application/soap+xml" in html
    assert 'href="/developers/soap"' in client.get("/developers").get_data(as_text=True)
