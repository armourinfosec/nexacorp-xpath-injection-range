"""End-to-end flows of the SOAP Very Hard and Insane labs on the crm service (PLAN §14): SOAP-VH-04 TreasuryServices
facility finder and SOAP-INS-02 credit control escalation. The exploit is each lab's solution.py (SolutionFlow);
legit() checks the feature's normal use, which reads the same in both builds."""
from __future__ import annotations

import re

from flows_common import SolutionFlow

TRS = "urn:nexacorp:treasury:2025"
CCS = "urn:nexacorp:creditcontrol:2024"


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;")


def fault_text(r) -> str:
    found = re.search(r"<faultstring>(.*?)</faultstring>", r.text, re.S)
    return found.group(1) if found else ""


class FacilityFinderLimits(SolutionFlow):
    """SOAP-VH-04: counts by counterparty number, the schema's checks and a refused drawdown release."""
    lab = "soap-vh-facility-finder-limits"
    account = "jordan.reyes"

    def find(self, p, token, lender):
        return p.soap("TreasuryServices", f"{TRS}#FindFacility",
                      f'<trs:FindFacility xmlns:trs="{TRS}"><trs:lender>{esc(lender)}</trs:lender></trs:FindFacility>',
                      token)

    def release(self, p, token, facility, code):
        return p.soap("TreasuryServices", f"{TRS}#ReleaseFacility",
                      f'<trs:ReleaseFacility xmlns:trs="{TRS}"><trs:facilityId>{facility}</trs:facilityId>'
                      f"<trs:releaseCode>{esc(code)}</trs:releaseCode></trs:ReleaseFacility>", token)

    def legit(self, p) -> None:
        docs = p.get("/developers/soap")
        assert docs.status_code == 200 and "TreasuryServices" in docs.text and "CreditControl" not in docs.text
        wsdl = p.get("/soap/TreasuryServices?wsdl")
        assert wsdl.status_code == 200 and "FindFacility" in wsdl.text and "ReleaseFacility" in wsdl.text
        assert "{{ADDRESS}}" not in wsdl.text and "/soap/TreasuryServices" in wsdl.text
        token = p.api_token("jordan.reyes")
        for lender, count in (("30418", 2), ("30562", 3), ("31206", 1), ("99999", 0)):
            r = self.find(p, token, lender)
            assert r.status_code == 200 and f"<trs:matches>{count}</trs:matches>" in r.text, (lender, r.text)
        quoted = self.find(p, token, "30418'")
        assert quoted.status_code == 500 and "cvc-pattern-valid" in fault_text(quoted), quoted.text
        long = self.find(p, token, "3" * 65)
        assert long.status_code == 500 and "cvc-maxLength-valid" in fault_text(long), long.text
        wrong = self.release(p, token, "TLB-2026-02", "AAAAAAAAAA")
        assert "The release code is not valid for this drawdown." in fault_text(wrong), wrong.text
        none = self.release(p, token, "RCF-2024-01", "AAAAAAAAAA")
        assert "no drawdown waiting" in fault_text(none), none.text
        assert self.find(p, None, "30418").status_code == 401


class CreditEscalation(SolutionFlow):
    """SOAP-INS-02: the Credit control pages, the overdue list of a region and a case summary."""
    lab = "soap-ins-credit-escalation"
    account = "leo.martins"

    def call(self, p, token, operation, fields):
        inner = "".join(f"<cc:{k}>{esc(v)}</cc:{k}>" for k, v in fields.items())
        return p.soap("CreditControl", f"{CCS}#{operation}",
                      f'<cc:{operation} xmlns:cc="{CCS}">{inner}</cc:{operation}>', token)

    def legit(self, p) -> None:
        page = p.get("/customers/credit-control")
        assert page.status_code == 200 and "/soap/CreditControl?wsdl" in page.text, page.status_code
        assert "With the Credit Committee:" in page.text and "Fennwick Bakeries Ltd" in page.text
        assert "CC-2026" not in page.text and "Orion Freight Brokers" not in page.text
        emea = p.get("/customers/credit-control?region=EMEA")
        assert "Halvorsen Maritime AS" in emea.text and "Fennwick Bakeries Ltd" not in emea.text
        credit_file = p.get("/customers/credit-control/C-20602")
        assert credit_file.status_code == 200 and "CR-2026-048" in credit_file.text, credit_file.status_code
        assert "CC-2026-0419" not in credit_file.text and "With the Credit Committee." in credit_file.text
        assert p.get("/customers/credit-control/C-99999").status_code == 404
        wsdl = p.get("/soap/CreditControl?wsdl")
        assert wsdl.status_code == 200 and "GetEscalationSummary" in wsdl.text
        token = p.api_token("leo.martins")
        listed = self.call(p, token, "ListOverdueAccounts", {"region": "EMEA"})
        assert listed.status_code == 200 and "<cc:count>12</cc:count>" in listed.text, listed.text[:400]
        assert "caseId" not in listed.text and 'customerId="C-20602"' not in listed.text
        summary = self.call(p, token, "GetEscalationSummary", {"caseId": "CC-2026-0412", "creditRef": "CR-2026-098"})
        assert summary.status_code == 200, summary.text
        assert "<cc:recommendation>payment-plan</cc:recommendation>" in summary.text
        assert '<cc:exposure currency="CAD">8808.89</cc:exposure>' in summary.text
        wrong = self.call(p, token, "GetEscalationSummary", {"caseId": "CC-2026-0419", "creditRef": "CR-2026-098"})
        assert "does not match the account" in fault_text(wrong), wrong.text
        employee = p.api_token("jordan.reyes")
        refused = self.call(p, employee, "ListOverdueAccounts", {"region": "EMEA"})
        assert "can't use the credit control service" in fault_text(refused), refused.text


FLOWS: dict = {FacilityFinderLimits.lab: FacilityFinderLimits(),
               CreditEscalation.lab: CreditEscalation()}
