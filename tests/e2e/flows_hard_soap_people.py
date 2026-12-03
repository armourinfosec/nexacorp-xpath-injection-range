"""End-to-end flows of the SOAP Very Hard and Insane labs on the people service (PLAN §14), all on the PayrollGateway
service (SOAP 1.2): SOAP-VH-02 pay-run totals, SOAP-VH-03 starter import and SOAP-INS-01 payroll supervisor. The
exploit is each lab's solution.py (SolutionFlow); legit() checks the feature's normal use, which reads the same in
both builds."""
from __future__ import annotations

import base64
import re

from flows_common import SolutionFlow

SERVICE = "PayrollGateway"
PAYROLL = "urn:nexacorp:payroll:2024"
STARTERS = "urn:nexacorp:payroll:starters:2024"


def operation(name: str, fields: dict) -> str:
    children = "".join(f"<pg:{k}>{v}</pg:{k}>" for k, v in fields.items())
    return f'<pg:{name} xmlns:pg="{PAYROLL}">{children}</pg:{name}>'


def value(text: str, name: str) -> str:
    found = re.search(rf"<pg:{name}>([^<]*)</pg:{name}>", text)
    return found.group(1) if found else ""


class PayrollFlow(SolutionFlow):
    def call(self, p, token: str, name: str, fields: dict, header: str = "", version: str = "1.2"):
        return p.soap(SERVICE, f"{PAYROLL}#{name}", operation(name, fields), token, version, header)


class PayRunDiagnostics(PayrollFlow):
    """SOAP-VH-02: the WSDL, a pay run's total, and the gateway's SOAP 1.2-only rule."""
    lab = "soap-vh-payrun-diagnostics"

    def legit(self, p) -> None:
        wsdl = p.get(f"/soap/{SERVICE}?wsdl")
        assert wsdl.status_code == 200 and f"{PAYROLL}#GetPayRunTotal" in wsdl.text and "{{ADDRESS}}" not in wsdl.text
        token = p.api_token("jordan.reyes")
        r = self.call(p, token, "GetPayRunTotal", {"period": "2026-11"})
        assert r.status_code == 200 and value(r.text, "lines") == "13" and value(r.text, "status") == "paid", r.text
        assert float(value(r.text, "total")) > 500000, r.text
        missing = self.call(p, token, "GetPayRunTotal", {"period": "2025-01"})
        assert missing.status_code == 400 and "no pay run" in missing.text, missing.text
        old = self.call(p, token, "GetPayRunTotal", {"period": "2026-11"}, version="1.1")
        assert "VersionMismatch" in old.text, old.text


class StarterImportFile(PayrollFlow):
    """SOAP-VH-03: a starter file with a new starter and a rehire, and the file's apostrophe screen."""
    lab = "soap-vh-starter-import-file"

    @staticmethod
    def file(rows) -> str:
        starters = "".join(f"<starter><forename>{f}</forename><surname>{s}</surname><startDate>{d}</startDate>"
                           f"<department>{dep}</department></starter>" for f, s, d, dep in rows)
        doc = f'<?xml version="1.0" encoding="utf-8"?><starters xmlns="{STARTERS}">{starters}</starters>'
        return base64.b64encode(doc.encode("utf-8")).decode("ascii")

    def legit(self, p) -> None:
        token = p.api_token("jordan.reyes")
        r = self.call(p, token, "ImportStarters", {"batchReference": "ONB-2026-12", "file": self.file([
            ("Aisha", "Khan", "2027-01-04", "FIN"), ("Jordan", "Reyes", "2027-01-11", "OPS")])})
        assert r.status_code == 200, r.text
        assert (value(r.text, "rows"), value(r.text, "new"), value(r.text, "existing")) == ("2", "1", "1"), r.text
        assert 'id="E1104"' in r.text and "E1195" not in r.text
        quoted = self.call(p, token, "ImportStarters", {"batchReference": "ONB-2026-12", "file": self.file([
            ("Liam", "O'Connell", "2027-01-04", "FIN")])})
        assert quoted.status_code == 400 and "apostrophe" in quoted.text, quoted.text


class PayrollSupervisor(PayrollFlow):
    """SOAP-INS-01: the Finance unit page and its head's profile, and the supervisor operations' refusals."""
    lab = "soap-ins-payroll-supervisor"
    account = "jordan.reyes"

    def legit(self, p) -> None:
        unit = p.get("/organization?unit=FIN")
        assert unit.status_code == 200 and 'href="/employees/E1003"' in unit.text and "Priya Natarajan" in unit.text
        profile = p.get("/employees/E1003")
        assert profile.status_code == 200 and "priya.natarajan@nexacorp.example" in profile.text
        token = p.api_token("jordan.reyes")
        wrong = self.call(p, token, "OpenSupervisorSession", {"supervisor": "priya.natarajan", "passcode": "000000"})
        assert wrong.status_code == 400 and "passcode is not valid" in wrong.text, wrong.text
        unknown = self.call(p, token, "OpenSupervisorSession", {"supervisor": "jordan.reyes", "passcode": "000000"})
        assert unknown.status_code == 400 and "not a payroll supervisor" in unknown.text, unknown.text
        anonymous = self.call(p, token, "ExportPayRun", {"period": "2026-11"})
        assert anonymous.status_code == 400 and "supervisor session" in anonymous.text, anonymous.text


FLOWS = {flow.lab: flow for flow in (PayRunDiagnostics(), StarterImportFile(), PayrollSupervisor())}
