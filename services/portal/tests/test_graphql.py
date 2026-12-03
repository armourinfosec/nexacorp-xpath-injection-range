"""GraphQL (/graphql and /partners/graphql): schema loading from SDL and mapping files, per-field authentication,
relaying arguments and parent objects to the data services, errors and their details, request limits, partner
tokens, introspection on one endpoint and off on the other, batching, GET queries and the static guard's rules."""
from __future__ import annotations

import json

import pytest

from conftest import page_csrf
from nexacorp.views import graphql as gql
from stubs import ok
from test_api import issue_token

WORKPLACE = '''
schema { query: Query mutation: Mutation }
type Query { viewer: Viewer }
type Mutation { revokeApiToken(id: ID!): Boolean! }
type Viewer { id: ID! username: String! displayName: String! employeeId: ID }
'''
WORKPLACE_PEOPLE = '''
scalar JSON
enum DepartmentCode { FIN OPS }
type Department { code: DepartmentCode! name: String! staff(search: String): [Employee!]! }
type Employee { id: ID! name: String! }
extend type Query {
  department(code: DepartmentCode!): Department
  usernameAvailable(username: String!): Boolean!
  employees(filter: JSON): [Employee!]!
}
extend type Mutation { activateAccount(username: String!): Boolean! }
'''
WORKPLACE_INTRANET = '''
scalar XMLCriteria
type Document { id: ID! title: String! }
extend type Query { searchDocuments(criteria: XMLCriteria!): [Document!]! }
'''
PARTNERS = '''
type Query { invoices: [String!]! invoiceSummary(customer: ID!, period: String!): String }
type Mutation { partnerLogin(email: String!, pin: String!): PartnerSession }
type PartnerSession { token: String! expires: String! account: PartnerAccount! }
type PartnerAccount { number: String! company: String! }
'''
MAPS = {
    "workplace.people.json": {"service": "people", "fields": {
        "Query.department": {"op": "gql.department", "auth": "employee"},
        "Department.staff": {"op": "gql.department_staff", "auth": "employee"},
        "Query.usernameAvailable": {"op": "gql.username_available", "auth": "employee",
                                    "limit": {"requests_per_minute": 3, "per_request": 4}},
        "Query.employees": {"op": "gql.employees", "auth": "employee"},
        "Mutation.activateAccount": {"op": "gql.activate_account", "auth": "public"}}},
    "workplace.intranet.json": {"service": "intranet", "fields": {
        "Query.searchDocuments": {"op": "gql.search_documents", "auth": "employee"}}},
    "partners.crm.json": {"service": "crm", "fields": {
        "Query.invoices": {"op": "gql.partner_invoices", "auth": "partner"},
        "Query.invoiceSummary": {"op": "gql.invoice_summary", "auth": "partner"},
        "Mutation.partnerLogin": {"op": "gql.partner_login", "auth": "public", "issue": "partner_token"}}},
}
FENNWICK = {"id": "PA-0023", "number": "CA-10023", "company": "Fennwick Bakeries Ltd", "customer": "C-20402",
            "email": "accounts@fennwick-bakeries.example"}


@pytest.fixture
def schemas(tmp_path, monkeypatch):
    for name, text in (("workplace.graphql", WORKPLACE), ("workplace.people.graphql", WORKPLACE_PEOPLE),
                       ("workplace.intranet.graphql", WORKPLACE_INTRANET), ("partners.crm.graphql", PARTNERS)):
        (tmp_path / name).write_text(text)
    for name, mapping in MAPS.items():
        (tmp_path / name).write_text(json.dumps(mapping))
    monkeypatch.setattr(gql, "SCHEMA_DIR", tmp_path)
    gql.endpoint.cache_clear()
    yield tmp_path
    gql.endpoint.cache_clear()


def post(client, query, variables=None, token=None, path="/graphql", headers=None):
    body = {"query": query} if variables is None else {"query": query, "variables": variables}
    h = dict(headers or {})
    if token:
        h["Authorization"] = f"Bearer {token}"
    return client.post(path, data=json.dumps(body), content_type="application/json", headers=h)


def test_viewer_needs_a_caller(client, fake, schemas):
    anonymous = post(client, "{ viewer { username } }").get_json()
    assert anonymous["data"] == {"viewer": None}
    assert anonymous["errors"][0]["extensions"]["code"] == "UNAUTHENTICATED"
    token = issue_token(client)
    me = post(client, "{ viewer { username displayName employeeId } }", token=token).get_json()
    assert me == {"data": {"viewer": {"username": "jordan.reyes", "displayName": "Jordan Reyes", "employeeId": "E1104"}}}


def test_arguments_and_parent_are_relayed_and_observed(client, fake, schemas):
    fake.override("people", "ops", "gql.department",
                  ok({"data": {"code": "FIN", "name": "Finance"}}, op="gql.department"))
    fake.override("people", "ops", "gql.department_staff",
                  ok({"data": [{"id": "E1003", "name": "Priya Natarajan"}]}, op="gql.department_staff"))
    token = issue_token(client)
    resp = post(client, 'query($s: String) { department(code: FIN) { name staff(search: $s) { id name } } }',
                {"s": "x') or ('1'='1"}, token=token)
    assert resp.status_code == 200 and resp.headers["Content-Type"] == "application/json"
    assert resp.get_json() == {"data": {"department": {"name": "Finance",
                                                       "staff": [{"id": "E1003", "name": "Priya Natarajan"}]}}}
    first = fake.calls_to("people", "ops", "gql.department")[-1]["body"]
    assert first["params"] == {"args": {"code": "FIN"}, "parent": None} and first["actor"]["id"] == "U1104"
    nested = fake.calls_to("people", "ops", "gql.department_staff")[-1]["body"]["params"]
    assert nested == {"args": {"search": "x') or ('1'='1"}, "parent": {"code": "FIN", "name": "Finance"}}
    obs = fake.observations_for("gql.department_staff")[-1]
    assert obs["trigger"] == "api" and "Priya Natarajan" in obs["output_text"]


def test_operation_errors_carry_the_services_detail_only(client, fake, schemas):
    def failing(detail):
        error = {"kind": "internal", "message": "The summary could not be produced."}
        if detail:
            error["detail"] = detail
        return {"ok": False, "error": error, "meta": {"op": "gql.invoice_summary", "mode": "vulnerable"}}
    fake.override("crm", "ops", "gql.partner_login", ok({"data": {"account": FENNWICK}}, op="gql.partner_login"))
    login = post(client, 'mutation { partnerLogin(email: "a", pin: "1") { token account { number company } } }',
                 path="/partners/graphql").get_json()
    token = login["data"]["partnerLogin"]["token"]
    assert login["data"]["partnerLogin"]["account"] == {"number": "CA-10023", "company": "Fennwick Bakeries Ltd"}
    fake.override("crm", "ops", "gql.invoice_summary", failing("For input string: \"POL-X\""))
    err = post(client, '{ invoiceSummary(customer: "C-1", period: "2026") }', token=token,
               path="/partners/graphql").get_json()["errors"][0]
    assert err["message"] == "The summary could not be produced." and err["path"] == ["invoiceSummary"]
    assert err["extensions"] == {"code": "INTERNAL", "detail": "For input string: \"POL-X\""}
    fake.override("crm", "ops", "gql.invoice_summary", failing(None))
    err = post(client, '{ invoiceSummary(customer: "C-1", period: "2026") }', token=token,
               path="/partners/graphql").get_json()["errors"][0]
    assert err["extensions"] == {"code": "INTERNAL"}


def test_partner_login_issues_a_customer_token_that_employees_cannot_use(client, fake, schemas):
    fake.override("crm", "ops", "gql.partner_login", ok({"data": {"account": FENNWICK}}, op="gql.partner_login"))
    fake.override("crm", "ops", "gql.partner_invoices", ok({"data": ["INV-1"]}, op="gql.partner_invoices"))
    data = post(client, 'mutation { partnerLogin(email: "a", pin: "1") { token expires } }',
                path="/partners/graphql").get_json()["data"]["partnerLogin"]
    assert data["token"].startswith("nxc_") and data["expires"].endswith("Z")
    assert fake.calls_to("crm", "ops", "gql.partner_login")[-1]["body"]["actor"] is None
    invoices = post(client, "{ invoices }", token=data["token"], path="/partners/graphql").get_json()
    assert invoices == {"data": {"invoices": ["INV-1"]}}
    assert fake.calls_to("crm", "ops", "gql.partner_invoices")[-1]["body"]["actor"]["id"] == "PA-0023"
    employee = post(client, "{ invoices }", token=issue_token(client), path="/partners/graphql").get_json()
    assert employee["errors"][0]["extensions"]["code"] == "FORBIDDEN"
    fake.override("crm", "ops", "gql.partner_login", ok({"data": None}, op="gql.partner_login"))
    refused = post(client, 'mutation { partnerLogin(email: "a", pin: "2") { token } }', path="/partners/graphql")
    assert refused.get_json()["errors"][0]["extensions"]["code"] == "INVALID_CREDENTIALS"


def test_introspection_on_workplace_off_for_partners_but_suggestions_stay(client, schemas):
    workplace = post(client, "{ __schema { queryType { fields { name } } } }").get_json()
    names = {f["name"] for f in workplace["data"]["__schema"]["queryType"]["fields"]}
    assert {"viewer", "department", "usernameAvailable", "searchDocuments"} <= names
    partners = post(client, "{ __schema { types { name } } }", path="/partners/graphql")
    assert partners.status_code == 400 and "introspection has been disabled" in partners.get_data(as_text=True)
    typo = post(client, "{ invoice }", path="/partners/graphql").get_json()
    assert "Did you mean 'invoices'?" in typo["errors"][0]["message"]


def test_request_and_alias_limits(client, fake, schemas):
    fake.override("people", "ops", "gql.username_available", ok({"data": True}, op="gql.username_available"))
    token = issue_token(client)
    aliases = " ".join(f'a{i}: usernameAvailable(username: "u{i}")' for i in range(4))
    one = post(client, "{ " + aliases + " }", token=token).get_json()
    assert one == {"data": {f"a{i}": True for i in range(4)}}
    five = post(client, "{ " + aliases + ' a4: usernameAvailable(username: "u4") }', token=token).get_json()
    assert five["data"] is None and five["errors"][0]["extensions"]["code"] == "TOO_MANY_ALIASES"
    assert post(client, '{ usernameAvailable(username: "x") }', token=token).get_json()["data"]  # third request
    limited = post(client, '{ usernameAvailable(username: "x") }', token=token).get_json()
    assert limited["errors"][0]["extensions"]["code"] == "RATE_LIMITED"
    assert len(fake.calls_to("people", "ops", "gql.username_available")) == 4 + 4 + 1


def test_scalars_json_and_xml_criteria(client, fake, schemas):
    fake.override("people", "ops", "gql.employees", ok({"data": []}, op="gql.employees"))
    fake.override("intranet", "ops", "gql.search_documents", ok({"data": []}, op="gql.search_documents"))
    token = issue_token(client)
    post(client, "query($f: JSON) { employees(filter: $f) { id } }", {"f": {"title": "Analyst", "n": [1]}}, token=token)
    assert fake.calls_to("people", "ops", "gql.employees")[-1]["body"]["params"]["args"] == \
        {"filter": {"title": "Analyst", "n": [1]}}
    post(client, '{ employees(filter: {title: "Analyst"}) { id } }', token=token)
    assert fake.calls_to("people", "ops", "gql.employees")[-1]["body"]["params"]["args"] == {"filter": {"title": "Analyst"}}
    criteria = "<criteria><keywords>policy&#39;</keywords></criteria>"
    post(client, "query($c: XMLCriteria!) { searchDocuments(criteria: $c) { id } }", {"c": criteria}, token=token)
    assert fake.calls_to("intranet", "ops", "gql.search_documents")[-1]["body"]["params"]["args"] == {"criteria": criteria}
    bad = post(client, "query($c: XMLCriteria!) { searchDocuments(criteria: $c) { id } }", {"c": 5}, token=token)
    assert bad.status_code == 200 and "XMLCriteria is a string" in bad.get_data(as_text=True)


def test_batches_get_queries_and_malformed_requests(client, fake, schemas):
    token = issue_token(client)
    batch = client.post("/graphql", data=json.dumps([{"query": "{ viewer { username } }"}] * 2),
                        content_type="application/json", headers={"Authorization": f"Bearer {token}"})
    assert batch.get_json() == [{"data": {"viewer": {"username": "jordan.reyes"}}}] * 2
    too_many = client.post("/graphql", data=json.dumps([{"query": "{ viewer { id } }"}] * 11),
                           content_type="application/json")
    assert too_many.status_code == 400
    got = client.get("/graphql?query=%7B%20viewer%20%7B%20username%20%7D%20%7D", headers={"Authorization": f"Bearer {token}"})
    assert got.get_json() == {"data": {"viewer": {"username": "jordan.reyes"}}}
    mutation = client.get('/graphql?query=mutation%20%7B%20activateAccount(username:"x")%20%7D')
    assert "Send mutations with POST" in mutation.get_data(as_text=True)
    assert not fake.calls_to("people", "ops", "gql.activate_account")
    assert client.post("/graphql", data="{", content_type="application/json").status_code == 400
    assert client.post("/graphql", data="{}", content_type="text/plain").status_code == 415
    assert post(client, "{ viewer { ").status_code == 400
    assert post(client, "{ nothing }").get_json()["errors"][0]["message"].startswith("Cannot query field")


def test_session_callers_need_the_csrf_header(login, fake, schemas):
    client = login("jordan.reyes")
    assert post(client, "{ viewer { username } }").get_json()["data"] == {"viewer": None}
    csrf = page_csrf(client, "/settings/api-tokens")
    me = post(client, "{ viewer { username } }", headers={"X-CSRF-Token": csrf}).get_json()
    assert me == {"data": {"viewer": {"username": "jordan.reyes"}}}
    assert client.get("/graphql?query=%7Bviewer%7Busername%7D%7D").get_json()["data"]["viewer"]["username"] == "jordan.reyes"


def test_the_real_schemas_load_and_map_every_operation_once():
    gql.endpoint.cache_clear()
    ops = []
    for name in ("workplace", "partners"):
        api = gql.endpoint(name)
        for field, spec in api.fields.items():
            assert spec["op"].startswith("gql.") and spec["auth"] in ("employee", "partner", "public"), field
            assert spec["service"] in ("people", "crm", "intranet"), field
            ops.append(spec["op"])
    assert len(ops) == len(set(ops)) and len(ops) >= 8
    gql.endpoint.cache_clear()


def test_developers_graphql_page(login):
    client = login("jordan.reyes")
    html = client.get("/developers/graphql").get_data(as_text=True)
    assert "/partners/graphql" in html and "partnerLogin" in html and "introspection" in html
    assert "invoices(status" in html and "invoiceSummary" not in html   # only the documented partner fields
    assert 'href="/developers/graphql"' in client.get("/developers").get_data(as_text=True)
