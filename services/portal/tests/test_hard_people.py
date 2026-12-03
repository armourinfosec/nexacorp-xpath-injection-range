"""Pages and GraphQL fields of the people service's Very Hard and Insane GraphQL labs (PLAN §14): the Directory card
page and its script, and the API gateway's content rule on employeeSearch, on the real Workplace schema."""
from __future__ import annotations

import json
from pathlib import Path

from nexacorp.views import graphql as gql
from stubs import ok
from test_api import issue_token

STATIC = Path(gql.__file__).resolve().parents[1] / "static" / "js" / "hard-people-card.js"
CARD = {"employeeId": "E1104", "displayName": "Jordan Reyes", "pronouns": "", "desk": "MAN-1-23",
        "statusMessage": "", "teamTag": "Operations (Manchester)", "updated": "2026-11-30T02:00:00Z"}


def test_directory_card_page(login, fake):
    fake.override("people", "ops", "cards.mine", ok({"card": CARD, "team_mates": 14}, op="cards.mine"))
    jordan = login("jordan.reyes")
    html = jordan.get("/settings/directory-card").get_data(as_text=True)
    assert "My directory card" in html and "Operations (Manchester)" in html and "MAN-1-23" in html
    assert "14 colleagues share your team" in html and 'href="/settings/directory-card"' in html
    assert "js/hard-people-card.js" in html and 'name="csrf_token"' in html
    fake.override("people", "ops", "cards.mine", ok({"card": CARD, "team_mates": None}, op="cards.mine"))
    assert "Not available" in jordan.get("/settings/directory-card").get_data(as_text=True)


def test_the_card_script_saves_through_graphql_without_the_team():
    script = STATIC.read_text(encoding="utf-8")
    assert "updateDirectoryCard(input: $input)" in script and "X-CSRF-Token" in script
    assert "teamTag" not in script


def test_employee_search_rule_reads_the_query_text_only(client, fake):
    gql.endpoint.cache_clear()
    fake.override("people", "ops", "gql.employee_search", ok({"data": []}, op="gql.employee_search"))
    token = issue_token(client)

    def send(query, variables=None):
        body = {"query": query, **({"variables": variables} if variables is not None else {})}
        return client.post("/graphql", data=json.dumps(body), content_type="application/json",
                           headers={"Authorization": f"Bearer {token}"}).get_json()

    blocked = send('{ employeeSearch(where: {or: [{title: {contains: "o\'brien"}}]}) { id } }')
    assert blocked["errors"][0]["extensions"]["code"] == "REQUEST_BLOCKED"
    assert not fake.calls_to("people", "ops", "gql.employee_search")
    query = "query($w: EmployeeSearchWhere!) { employeeSearch(where: $w) { id } }"
    assert send(query, {"w": {"department": "OPS", "or": [{"title": {"contains": "o'brien"}}]}}) == \
        {"data": {"employeeSearch": []}}
    sent = fake.calls_to("people", "ops", "gql.employee_search")[-1]["body"]["params"]["args"]
    assert sent == {"where": {"department": "OPS", "or": [{"title": {"contains": "o'brien"}}]}}
    gql.endpoint.cache_clear()
