"""Pages degrade gracefully when a service answers with sparse or oddly shaped results."""
from __future__ import annotations

import pytest
from conftest import sign_in, sign_in_customer
from test_realism import ALL_EMPLOYEE_PAGES

ODD_RESULTS = {
    "empty": {},
    "odd": {"employees": ["E1104", 7, None], "rows": [{"label": None, "value": None}, "x"], "results": [None, "x"],
            "projects": [{"id": "PRJ-2026-001"}], "documents": ["DOC-2026-0001"], "searches": [{"name": "x",
            "employees": "nope", "error": {"message": "Search failed."}}], "requests": "x", "unit": {"code": "X"},
            "department": {"code": "X", "members": ["Someone"], "page": "text"}, "definitions": [None],
            "runs": [{"id": "RUN-1"}], "definition": {"id": "RPT-1"}, "run": {"id": "RUN-1", "rows": ["x"],
            "columns": "name"}, "customers": [1, 2], "customer": {"id": "C-20402", "contacts": "x"},
            "project": {"id": "PRJ-2026-001", "progress": "n/a"}, "tickets": [{"id": "TCK-1"}],
            "ticket": {"id": "TCK-1", "messages": [None]}, "announcements": [{"date": "not a date"}],
            "archives": [{"id": "LH-2026-03", "items": None}], "units": [{"code": "EXEC", "children": None}],
            "users": [{"id": "U1", "roles": None}], "roles": [{"id": "x", "permissions": None}],
            "events": [{"time": None}], "totals": {"customers": "many"}, "by_segment": [{"segment": "Gold",
            "annual_value": "lots"}], "page": "first", "pages": "many", "invoices": [{"amount": "free"}],
            "segment": "Gold", "total": "n/a", "count": None, "account": {"id": "PA-0023"}},
}


@pytest.mark.parametrize("shape", sorted(ODD_RESULTS))
def test_employee_pages_never_crash(app, fake, shape):
    c = app.test_client()
    sign_in(c, "leo.martins")
    payload = {"ok": True, "result": ODD_RESULTS[shape], "meta": {}}
    for kind in ("ops", "data"):
        for service, names in {
            "people": ["directory.search", "profile.section", "searches.list", "searches.run_for_owner",
                       "searches.preview", "onboarding.requests", "org.unit", "employee", "org_tree", "users",
                       "roles", "stats", "audit"],
            "crm": ["projects.list", "customers.search", "analytics.segment_revenue", "reports.list", "reports.get",
                    "reports.run_view", "customers_list", "customer", "project", "analytics_overview", "tickets",
                    "ticket", "stats", "audit"],
            "intranet": ["departments.lookup", "documents.search", "documents.expert_search", "departments_list",
                         "documents_list", "document", "archives_list", "announcements", "stats", "audit"],
        }.items():
            for name in names:
                fake.override(service, kind, name, payload)
    for user in ("leo.martins", "amelia.hart", "nina.patel"):
        c = app.test_client()
        sign_in(c, user)
        for path in ALL_EMPLOYEE_PAGES:
            status = c.get(path).status_code
            assert status < 500, (shape, user, path, status)


def test_customer_pages_with_sparse_data(client, fake):
    sign_in_customer(client)
    fake.override("crm", "data", "customer_portal", {"ok": True, "result": {}, "meta": {}})
    fake.override("crm", "data", "tickets", {"ok": True, "result": {"tickets": "none"}, "meta": {}})
    assert client.get("/account").status_code == 200
    assert client.get("/account/support").status_code == 200


def test_malformed_service_answers_are_treated_as_unavailable(client, login, fake):
    login("jordan.reyes")
    fake.override("people", "ops", "directory.search", {"unexpected": True})
    assert client.get("/employees").status_code == 503
    fake.override("intranet", "data", "announcements", {"ok": False})
    assert client.get("/announcements").status_code == 500
