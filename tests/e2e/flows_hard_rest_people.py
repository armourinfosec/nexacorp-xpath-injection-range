"""End-to-end flows of the Very Hard and Insane REST labs on the people service (PLAN §14): REST-VH-01 badge sync,
REST-VH-04 skills matrix and REST-INS-04 team exports. The exploit is each lab's solution.py (SolutionFlow); legit()
checks the feature's normal use, which reads the same in both builds."""
from __future__ import annotations

from flows_common import SolutionFlow

BADGE = "/api/v2/facilities/sites/MAN/badges/B-71104"


class BadgeSyncOracle(SolutionFlow):
    """REST-VH-01: the Manchester doors, and the badge check as a door controller makes it."""
    lab = "rest-vh-badge-sync-oracle"

    def legit(self, p) -> None:
        token = p.api_token("jordan.reyes")
        doors = p.rest("GET", "/api/v2/facilities/sites/MAN/doors", token)
        assert doors.status_code == 200, doors.text
        assert [d["id"] for d in doors.json()["doors"]] == ["MAN-ENT-1", "MAN-SR-1", "MAN-SEC-1"]
        assert "code" not in doors.text
        opens = p.rest("GET", BADGE, token, headers={"X-Badge-Zone": "GEN"})
        assert opens.status_code == 204 and opens.text == "", opens.text
        assert p.rest("GET", BADGE, token).status_code == 204
        shut = p.rest("GET", BADGE, token, headers={"X-Badge-Zone": "SR"})
        assert shut.status_code == 404 and shut.json()["error"]["code"] == "not_found", shut.text
        assert p.rest("GET", "/api/v2/facilities/sites/MAN/badges/71104", token).status_code == 400
        assert p.rest("GET", "/api/v2/facilities/sites/PAR/badges/B-71104", token).status_code == 404
        wrong = p.rest("POST", "/api/v2/facilities/doors/MAN-ENT-1/override", token, json_body={"code": "AAAAAAAA"})
        assert wrong.status_code == 403 and wrong.json()["error"]["code"] == "invalid_code", wrong.text


class SkillsMatrixNoQuotes(SolutionFlow):
    """REST-VH-04: counts by level, the input rule, and the voucher list."""
    lab = "rest-vh-skills-matrix-no-quotes"

    def legit(self, p) -> None:
        token = p.api_token("jordan.reyes")
        counts = []
        for level in ("1", "2", "3"):
            r = p.rest("GET", "/api/v2/skills/matrix", token, params={"skill": "ITIL 4", "min_level": level})
            assert r.status_code == 200, r.text
            counts.append(r.json()["employees"])
        assert counts[0] >= counts[1] >= counts[2] > 0, counts
        quoted = p.rest("GET", "/api/v2/skills/matrix", token, params={"skill": "ITIL 4'"})
        assert quoted.status_code == 400 and quoted.json()["error"]["code"] == "invalid_filter", quoted.text
        vouchers = p.rest("GET", "/api/v2/learning/vouchers", token)
        assert vouchers.status_code == 200, vouchers.text
        listing = vouchers.json()
        assert [v["status"] for v in listing["vouchers"]] == ["redeemed"] * 4 + ["available"]
        assert listing["code_format"]["length"] == 8
        used = p.rest("POST", "/api/v2/learning/vouchers/LV-2026-031/redeem", token, json_body={"code": "AAAAAAAA"})
        assert used.status_code == 409, used.text


class PayrollExportBatch(SolutionFlow):
    """REST-INS-04: the managers' Team exports page, the export API with a schema-path column, and a batch status."""
    lab = "rest-ins-payroll-export-batch"
    account = "nina.patel"

    def legit(self, p) -> None:
        page = p.get("/team/exports")
        assert page.status_code == 200 and "Jordan Reyes" in page.text and "/api/v2/exports/team" in page.text
        token = p.api_token("nina.patel")
        r = p.rest("GET", "/api/v2/exports/team", token, params={"fields": "name,title,contact/phone"})
        assert r.status_code == 200, r.text
        rows = r.json()["rows"]
        assert len(rows) == 8 and all(row["contact/phone"].startswith("+") for row in rows), rows
        status = p.rest("GET", "/api/v2/exports/PB-2026-11-C4T/status", token, params={"approver": "E1003"})
        assert status.status_code == 200 and status.json()["status"] == "ready", status.text
        pending = p.rest("GET", "/api/v2/exports/PB-2026-11-C4T/status", token, params={"approver": "E1001"})
        assert pending.json()["status"] == "pending", pending.text
        jordan = p.api_token("jordan.reyes")
        assert p.rest("GET", "/api/v2/exports/team", jordan).status_code == 403


FLOWS = {flow.lab: flow for flow in (BadgeSyncOracle(), SkillsMatrixNoQuotes(), PayrollExportBatch())}
