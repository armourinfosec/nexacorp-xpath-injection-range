"""End-to-end flows of the Very Hard and Insane REST labs on the intranet service (PLAN §14): REST-VH-03 records
import preview and REST-INS-03 Records Centre archive. The exploit is each lab's solution.py (SolutionFlow); legit()
checks the feature's normal use, which reads the same in both builds."""
from __future__ import annotations

from flows_common import SolutionFlow

VENDOR = "application/vnd.nexacorp.records+xml"
PREVIEW = "/api/v2/documents/import-preview"


class RecordsImportXml(SolutionFlow):
    """REST-VH-03: the same batch as JSON and as the vendor's XML export gives the same preview."""
    lab = "rest-vh-records-import-xml"

    def legit(self, p) -> None:
        token = p.api_token("jordan.reyes")
        batch = [("Architecture Review Board", "OPS"), ("Gifts", "FIN"), ("Treasury forecast 2027", "FIN")]
        as_json = p.rest("POST", PREVIEW, token,
                         json_body={"records": [{"label": label, "department": dept} for label, dept in batch]})
        as_xml = p.rest("POST", PREVIEW, token, content_type=VENDOR, body="<records>" + "".join(
            f"<record><label> {label} </label><department>{dept}</department></record>" for label, dept in batch)
            + "</records>")
        assert as_json.status_code == 200 and as_xml.status_code == 200, (as_json.text, as_xml.text)
        preview = as_json.json()
        assert preview == as_xml.json(), "the two formats agree"
        assert preview["batch"] == {"records": 3, "duplicates": 2, "new": 1}, preview["batch"]
        assert [m["id"] for m in preview["records"][0]["matches"]] == ["DOC-2026-0189", "DOC-2026-0168",
                                                                        "DOC-2024-0016"]
        assert "DOC-2026-0242" not in as_json.text
        refused = p.rest("POST", PREVIEW, token, json_body={"records": [{"label": "x'", "department": "FIN"}]})
        assert refused.status_code == 400 and refused.json()["error"]["code"] == "invalid_label", refused.text
        assert p.rest("POST", PREVIEW, token, body="x", content_type="text/plain").status_code == 415


class ArchiveHypermedia(SolutionFlow):
    """REST-INS-03: series, an index, the links of an open box, and the label of a sealed box at its desk."""
    lab = "rest-ins-archive-hypermedia"

    def legit(self, p) -> None:
        token = p.api_token("jordan.reyes")
        series = p.rest("GET", "/api/v2/archives", token)
        assert series.status_code == 200, series.text
        assert [s["code"] for s in series.json()["series"]] == ["CS", "FIN", "OPS", "PUB"]
        assert series.json()["_links"]["index"]["href"] == "/api/v2/archives/index{?series}"
        index = p.rest("GET", "/api/v2/archives/index?series=FIN", token)
        boxes = index.json()["boxes"]
        assert [b["id"] for b in boxes] == ["BOX-0412", "BOX-0415"], index.text
        contents = p.rest("GET", boxes[0]["_links"]["contents"]["href"], token)
        assert contents.status_code == 200 and len(contents.json()["entries"]) == 3, contents.text
        assert p.rest("GET", "/api/v2/archives/index?series=LIT", token).json()["boxes"] == []
        label = p.rest("GET", "/api/v2/archives/boxes/BOX-7731/label?desk=TOR-LEGAL", token)
        assert label.status_code == 200, label.text
        assert label.json()["entries"][0]["text"] == "Orion Freight dispute: board correspondence"
        sealed = p.rest("GET", "/api/v2/archives/boxes/BOX-7731/contents?desk=TOR-LEGAL", token)
        assert sealed.status_code == 403 and sealed.json()["error"]["code"] == "sealed", sealed.text
        assert p.rest("GET", "/api/v2/archives/boxes/BOX-7731/label?desk=LDN-CW-LEGAL", token).status_code == 404


FLOWS: dict = {RecordsImportXml.lab: RecordsImportXml(), ArchiveHypermedia.lab: ArchiveHypermedia()}
