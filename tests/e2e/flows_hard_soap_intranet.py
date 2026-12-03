"""End-to-end flows of the SOAP Very Hard and Insane labs on the intranet service (PLAN §14): SOAP-VH-01 retention
check, SOAP-INS-03 sealed records index and SOAP-INS-04 record alerts, all on the Records Centre's RecordsArchive
service. The exploit is each lab's solution.py (SolutionFlow); legit() checks the features' normal use, which reads
the same in both builds."""
from __future__ import annotations

import base64
import re

from flows_common import SolutionFlow

SERVICE = "RecordsArchive"
NS = "urn:nexacorp:records-centre:2012"
ACTION = NS + "#"


def call(operation: str, **parts) -> str:
    """The soap:Body of an RPC/encoded call; a part given as (text, type) carries that xsi:type."""
    accessors = ""
    for name, value in parts.items():
        text, kind = value if isinstance(value, tuple) else (value, "xsd:string")
        accessors += f'<{name} xsi:type="{kind}">{text}</{name}>'
    return (f'<arc:{operation} xmlns:arc="{NS}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            f'xmlns:xsd="http://www.w3.org/2001/XMLSchema">{accessors}</arc:{operation}>')


def texts(reply: str, name: str) -> list[str]:
    return re.findall(rf"<(?:\w+:)?{name}(?:\s[^>]*)?>([^<]*)</(?:\w+:)?{name}>", reply)


class RetentionEncoding(SolutionFlow):
    """SOAP-VH-01: retention checks in each encoding, the screen, and a refused release."""
    lab = "soap-vh-retention-encoding"

    def legit(self, p) -> None:
        token = p.api_token("jordan.reyes")
        wsdl = p.get(f"/soap/{SERVICE}?wsdl")
        assert wsdl.status_code == 200 and f'soapAction="{ACTION}CheckRetention"' in wsdl.text, wsdl.text[:300]
        for reference, expected in (("RC-2022-0063", "true"), ("RC-2019-0142", "false")):
            for part in (reference, (base64.b64encode(reference.encode()).decode(), "xsd:base64Binary")):
                r = p.soap(SERVICE, ACTION + "CheckRetention", call("CheckRetention", reference=part), token)
                assert r.status_code == 200 and texts(r.text, "retained") == [expected], (reference, part, r.text)
        screened = p.soap(SERVICE, ACTION + "CheckRetention", call("CheckRetention", reference="RC-2022-0063' or 1=1"),
                          token)
        assert screened.status_code == 500 and "not allowed" in screened.text, screened.text
        wrong = p.soap(SERVICE, ACTION + "ReleaseArchive",
                       call("ReleaseArchive", archive="ARC-2026-0118", passphrase="not-it"), token)
        assert wrong.status_code == 500 and "not correct for this deposit" in wrong.text, wrong.text
        assert p.soap(SERVICE, ACTION + "CheckRetention", call("CheckRetention", reference="x")).status_code == 401


class SealedRecordsIndex(SolutionFlow):
    """SOAP-INS-03: a hold's sealed index, an open box's manifest, a sealed box refused."""
    lab = "soap-ins-sealed-records-index"

    def legit(self, p) -> None:
        token = p.api_token("jordan.reyes")
        index = p.soap(SERVICE, ACTION + "GetSealedIndex", call("GetSealedIndex", hold="LH-2026-01"), token)
        assert index.status_code == 200, index.text
        assert re.findall(r'box id="(BOX-\d+)"', index.text) == ["BOX-5203", "BOX-5207"], index.text
        assert "settlement" not in index.text and "SC-" not in index.text
        manifest = p.soap(SERVICE, ACTION + "GetBoxManifest", call("GetBoxManifest", box="4412"), token)
        assert manifest.status_code == 200 and re.findall(r'doc="(DOC-[\d-]+)"', manifest.text) == [
            "DOC-2024-0023", "DOC-2024-0036", "DOC-2024-0060"], manifest.text
        sealed = p.soap(SERVICE, ACTION + "GetBoxManifest", call("GetBoxManifest", box="5203"), token)
        assert sealed.status_code == 500 and "is sealed under a legal hold" in sealed.text, sealed.text
        p.login("jordan.reyes")
        archives = p.get("/documents/archives")
        assert archives.status_code == 200 and "LH-2026-01" in archives.text, archives.text[:300]
        assert "Employment tribunal claim 2026/014" in archives.text


class RecordAlerts(SolutionFlow):
    """SOAP-INS-04: a keyword saved on /settings/alerts is counted by GetMyAlerts; a wrong override code is refused."""
    lab = "soap-ins-records-alerts"
    account = "jordan.reyes"

    def legit(self, p) -> None:
        saved = p.form("/settings/alerts", "/settings/alerts", {"keyword": "Orion Freight"})
        assert saved.status_code == 200 and "Orion Freight" in saved.text and "is saved" in saved.text, saved.text[:500]
        token = p.api_token("jordan.reyes")
        alerts = p.soap(SERVICE, ACTION + "GetMyAlerts", call("GetMyAlerts"), token)
        assert alerts.status_code == 200 and texts(alerts.text, "notices") == ["2"], alerts.text
        assert texts(alerts.text, "keyword") == ["Orion Freight"], alerts.text
        refused = p.soap(SERVICE, ACTION + "LiftHold", call("LiftHold", hold="LH-2025-02", overrideCode="NOTVALID"),
                         token)
        assert refused.status_code == 500 and "not correct for this hold" in refused.text, refused.text
        none = p.soap(SERVICE, ACTION + "LiftHold", call("LiftHold", hold="LH-2026-01", overrideCode="X"), token)
        assert none.status_code == 500 and "has no approved lift" in none.text, none.text


FLOWS: dict = {RetentionEncoding.lab: RetentionEncoding(), SealedRecordsIndex.lab: SealedRecordsIndex(),
               RecordAlerts.lab: RecordAlerts()}
