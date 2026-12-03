"""End-to-end flows of the GraphQL Very Hard and Insane labs on the people service (PLAN §14): GQL-VH-04 employee
search and GQL-INS-04 directory cards to a Board pack. The exploit is each lab's solution.py (SolutionFlow); legit()
checks the feature's normal use, which reads the same in both builds."""
from __future__ import annotations

from flows_common import SolutionFlow

SEARCH = ("query ($w: EmployeeSearchWhere!) { employeeSearch(where: $w) "
          "{ id displayName title departmentCode site } }")


def code(body: dict) -> str | None:
    errors = body.get("errors") or []
    return ((errors[0].get("extensions") or {}).get("code")) if errors else None


class NestedEmployeeFilter(SolutionFlow):
    """GQL-VH-04: the colleague search with nested conditions, its case folding and the gateway's quote rule."""
    lab = "graphql-vh-nested-employee-filter"

    def legit(self, p) -> None:
        token = p.api_token("jordan.reyes")

        def search(where):
            r = p.graphql(SEARCH, {"w": where}, token=token)
            assert r.status_code == 200, r.text
            return r.json()

        analysts = search({"department": "OPS", "office": "MAN", "or": [{"title": {"contains": "analyst"}}]})
        rows = analysts["data"]["employeeSearch"]
        assert any(e["id"] == "E1104" for e in rows), analysts
        assert all(e["departmentCode"] == "OPS" and e["site"] == "MAN" for e in rows)
        upper = search({"department": "OPS", "office": "MAN", "or": [{"title": {"contains": "ANALYST"}}]})
        assert upper["data"]["employeeSearch"] == rows
        counsel = search({"or": [{"title": {"contains": "counsel"}}]})["data"]["employeeSearch"]
        assert counsel and all(e["id"] != "E1197" for e in counsel)
        long = search({"or": [{"title": {"contains": "x" * 33}}]})
        assert code(long) == "VALIDATION", long
        inline = p.graphql('{ employeeSearch(where: {or: [{title: {contains: "o\'brien"}}]}) { id } }', token=token)
        assert code(inline.json()) == "REQUEST_BLOCKED", inline.text


class DirectoryCardTag(SolutionFlow):
    """GQL-INS-04: the Directory card page and its team, the card mutation, and the Board packs."""
    lab = "graphql-ins-directory-card-tag"
    account = "jordan.reyes"

    def legit(self, p) -> None:
        page = p.get("/settings/directory-card")
        assert page.status_code == 200 and "Operations (Manchester)" in page.text, page.text[:500]
        assert "14 colleagues share your team" in page.text and "js/hard-people-card.js" in page.text
        dashboard = p.get("/dashboard")
        assert 'href="/settings/directory-card"' in dashboard.text
        token = p.api_token("jordan.reyes")
        saved = p.graphql("mutation ($i: DirectoryCardInput!) { updateDirectoryCard(input: $i) "
                          "{ statusMessage teamTag } }", {"i": {"statusMessage": "In the office on Tuesdays"}},
                          token=token).json()
        assert saved["data"]["updateDirectoryCard"] == {"statusMessage": "In the office on Tuesdays",
                                                        "teamTag": "Operations (Manchester)"}, saved
        assert "In the office on Tuesdays" in p.get("/settings/directory-card").text
        packs = p.graphql("{ boardPacks { id status } }", token=token).json()["data"]["boardPacks"]
        assert [(x["id"], x["status"]) for x in packs] == [
            ("BP-NOM-2027-01", "in preparation"), ("BP-REM-2026-12", "distributed"), ("BP-AUD-2026-11", "archived")]
        wrong = p.graphql('{ boardPack(id: "BP-REM-2026-12", distributionPhrase: "aaaaaaaa") { downloadKey } }',
                          token=token).json()
        assert code(wrong) == "INVALID_CODE", wrong


FLOWS = {flow.lab: flow for flow in (NestedEmployeeFilter(), DirectoryCardTag())}
