"""End-to-end flows of the GraphQL Very Hard and Insane labs on the intranet service (PLAN §14): GQL-VH-02 retention
rule validation, GQL-INS-01 Legal Hub reviewer passes and GQL-INS-02 document revision histories, all on the
Workplace GraphQL API. The exploit is each lab's solution.py (SolutionFlow); legit() checks the features' normal use,
which reads the same in both builds."""
from __future__ import annotations

from flows_common import SolutionFlow

CHECK = ("query ($rule: RetentionRuleInput!) { validateRetentionRule(rule: $rule) "
         "{ valid series action schedule recordsAffected nextReview warnings } }")
ISSUE = ("mutation ($reviewer: ID!, $badge: String!) { issueReviewerPass(reviewer: $reviewer, badge: $badge) "
         "{ pass reviewer } }")
QUEUE = "query ($pass: String!) { reviewQueue(pass: $pass) { matter sealed } }"
REVISIONS = "query ($id: ID!) { document(id: $id) { id revisions { id number state editedBy } } }"
OPEN = "query ($id: ID!, $d: String!) { revision(id: $id, delegation: $d) { id redactionKey } }"


def rule(after: str | None, series: str = "FIN", years: int = 7) -> dict:
    schedule = {"years": years, "from": "CLOSED"}
    if after is not None:
        schedule["review"] = {"after": after}
    return {"rule": {"series": series, "action": "DESTROY", "schedule": schedule}}


def reply(r) -> dict:
    assert r.status_code == 200 and r.headers["Content-Type"].startswith("application/json"), r.text
    return r.json()


def first_error(r) -> dict:
    errors = reply(r).get("errors") or [{}]
    return {"message": errors[0].get("message"), **(errors[0].get("extensions") or {})}


class RetentionRuleErrors(SolutionFlow):
    """GQL-VH-02: rules with a calendar event, a date and no review; an unknown event; no error detail."""
    lab = "graphql-vh-retention-rule-errors"

    def legit(self, p) -> None:
        t = p.api_token("jordan.reyes")
        checked = reply(p.graphql(CHECK, rule("end-of-financial-year"), token=t))["data"]["validateRetentionRule"]
        assert checked == {"valid": True, "series": "FIN", "action": "DESTROY", "schedule": "FIN-07",
                           "recordsAffected": 7, "nextReview": "2027-03-31", "warnings": []}, checked
        dated = reply(p.graphql(CHECK, rule("2027-01-31"), token=t))["data"]["validateRetentionRule"]
        assert dated["nextReview"] == "2027-01-31", dated
        short = reply(p.graphql(CHECK, rule(None, "HR", 3), token=t))["data"]["validateRetentionRule"]
        assert short["valid"] is False and short["nextReview"] is None and short["schedule"] == "HR-06", short
        unknown = first_error(p.graphql(CHECK, rule("year-end"), token=t))
        assert unknown == {"message": "rule.schedule.review.after: there is no retention calendar event year-end.",
                           "code": "VALIDATION"}, unknown
        spaced = first_error(p.graphql(CHECK, rule("end of year"), token=t))
        assert spaced["code"] == "VALIDATION" and "detail" not in spaced, spaced


class LegalReviewerPass(SolutionFlow):
    """GQL-INS-01: the deprecated mutation in introspection; a wrong badge and a made-up pass are refused."""
    lab = "graphql-ins-legal-reviewer-pass"

    def legit(self, p) -> None:
        t = p.api_token("jordan.reyes")
        schema = reply(p.graphql("{ __schema { mutationType { fields(includeDeprecated: true) "
                                 "{ name isDeprecated } } } }", token=t))["data"]["__schema"]["mutationType"]["fields"]
        assert {"name": "issueReviewerPass", "isDeprecated": True} in schema, schema
        wrong = first_error(p.graphql(ISSUE, {"reviewer": "E1005", "badge": "000000"}, token=t))
        assert wrong == {"message": "The badge number is not correct for this reviewer.",
                         "code": "INVALID_CREDENTIALS"}, wrong
        made_up = first_error(p.graphql(QUEUE, {"pass": "RVP-0000000000000000"}, token=t))
        assert made_up["code"] == "UNAUTHORIZED", made_up
        p.login("jordan.reyes")
        legal = p.get("/departments?code=LEGAL")
        assert legal.status_code == 200 and 'href="/employees/E1005">Helena Sorensen</a>' in legal.text, legal.text[:300]


class RevisionOfficer(SolutionFlow):
    """GQL-INS-02: a document's published revisions; published and wrongly delegated revisions are refused."""
    lab = "graphql-ins-revision-officer"

    def legit(self, p) -> None:
        t = p.api_token("jordan.reyes")
        document = reply(p.graphql(REVISIONS, {"id": "DOC-2024-0040"}, token=t))["data"]["document"]
        assert [(r["number"], r["state"]) for r in document["revisions"]] == [
            (1, "published"), (2, "published"), (5, "published")], document
        empty = reply(p.graphql(REVISIONS, {"id": "DOC-2026-0047"}, token=t))["data"]["document"]
        assert empty["revisions"] == [], empty
        published = first_error(p.graphql(OPEN, {"id": "DOC-2024-0040-R1", "d": "DLG-00000000"}, token=t))
        assert published["code"] == "VALIDATION" and "is published" in published["message"], published
        wrong = first_error(p.graphql(OPEN, {"id": "DOC-2024-0040-R3", "d": "DLG-00000000"}, token=t))
        assert wrong["code"] == "INVALID_CODE", wrong


FLOWS: dict = {RetentionRuleErrors.lab: RetentionRuleErrors(), LegalReviewerPass.lab: LegalReviewerPass(),
               RevisionOfficer.lab: RevisionOfficer()}
