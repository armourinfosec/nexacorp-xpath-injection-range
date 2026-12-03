"""End-to-end flows of the GraphQL Very Hard and Insane labs on the crm service (PLAN §14): GQL-VH-01 credit check,
GQL-VH-03 remittance import and GQL-INS-03 channel desk impersonation. The exploit is each lab's solution.py
(SolutionFlow); legit() checks the feature's normal use, which reads the same in both builds."""
from __future__ import annotations

from flows_common import SolutionFlow

ENDPOINT = "/partners/graphql"
FENNWICK = ("accounts@fennwick-bakeries.example", "32571365")   # the sandbox partner on /developers/graphql
# Willow Foods' API PIN (a fixed dataset value). The credit check's normal use is checked as Willow, in one batch
# request per run, so the gateway's limit of 3 creditCheck requests a minute is left to the solution script, which
# runs as Fennwick (two requests on the vulnerable build, one on the secure build).
WILLOW = ("accounts@willow-foods.example", "67979985")
ASHGROVE_PIN = "325948"             # the support PIN Ashgrove Distribution (RSL-04) gives the channel desk
LOGIN = "mutation($e: String!, $p: String!) { partnerLogin(email: $e, pin: $p) { token account { number } } }"


def partner_token(p, partner) -> str:
    r = p.graphql(LOGIN, {"e": partner[0], "p": partner[1]}, endpoint=ENDPOINT)
    assert r.status_code == 200, r.text
    return r.json()["data"]["partnerLogin"]["token"]


def code(body: dict) -> str:
    errors = body.get("errors") or [{}]
    return (errors[0].get("extensions") or {}).get("code", "")


class CreditCheckBatching(SolutionFlow):
    """GQL-VH-01: credit checks within the account's available credit, the per-operation limit, credit notes and a
    refused claim."""
    lab = "graphql-vh-credit-check-batching"

    def legit(self, p) -> None:
        willow = partner_token(p, WILLOW)
        checks = {"small": "100.00", "spaced": "61 000", "over": "61607.18", "exact": "61607.17", "big": "99999999"}
        query = "{ " + " ".join(f'{k}: creditCheck(amount: "{v}")' for k, v in checks.items()) + " }"
        eleven = "{ " + " ".join(f'c{i}: creditCheck(amount: "1")' for i in range(11)) + " }"
        bad = '{ creditCheck(amount: "lots") }'
        r = p.graphql_batch([{"query": query}, {"query": eleven}, {"query": bad}], willow, ENDPOINT)   # one request
        assert r.status_code == 200, r.text
        first, second, third = r.json()
        assert first == {"data": {"small": True, "spaced": True, "over": False, "exact": True, "big": False}}, first
        assert second["data"] is None and code(second) == "TOO_MANY_ALIASES", second
        assert second["errors"][0]["message"] == "An operation can use creditCheck at most 10 times.", second
        assert code(third) == "VALIDATION" and "such as 2500.00" in third["errors"][0]["message"], third

        fennwick = partner_token(p, FENNWICK)
        notes = p.graphql("{ creditNotes { id status amount currency } }", token=fennwick, endpoint=ENDPOINT).json()
        assert [(n["id"], n["status"]) for n in notes["data"]["creditNotes"]] == [
            ("CN-2026-0311", "CLAIMED"), ("CN-2026-0352", "AVAILABLE"), ("CN-2026-0390", "CLAIMED"),
            ("CN-2026-0417", "APPROVED")], notes
        claim = "mutation($n: ID!, $c: String!) { fileClaim(creditNote: $n, claimCode: $c) { id status } }"
        for note, claim_code, expected in (("CN-2026-0352", "AAAAAAAAAA", "INVALID_CODE"),
                                          ("CN-2026-0311", "AAAAAAAAAA", "CONFLICT"),
                                          ("CN-2026-0999", "AAAAAAAAAA", "NOT_FOUND"),
                                          ("CN-2026-0417", "AAAA", "VALIDATION")):
            body = p.graphql(claim, {"n": note, "c": claim_code}, fennwick, ENDPOINT).json()
            assert body["data"] == {"fileClaim": None} and code(body) == expected, (note, body)
        employee = p.graphql('{ creditNotes { id } }', token=p.api_token("jordan.reyes"), endpoint=ENDPOINT).json()
        assert code(employee) == "FORBIDDEN", employee


REMITTANCE = ("mutation($f: XMLDocument!) { importRemittance(file: $f) { payer paymentReference lines { invoice "
              "invoiceStatus invoiceAmount earlierRemittances { id payer reference } } } }")


def remittance(account: str, *lines: str) -> str:
    rows = "".join(f'<line invoice="{i}" amount="10.00"/>' for i in lines)
    return (f'<remittance><payer account="{account}"/><payment reference="BACS 2612-0001" date="2026-12-01" '
            f'amount="10.00" currency="GBP"/>{rows}</remittance>')


class RemittanceImport(SolutionFlow):
    """GQL-VH-03: a remittance checked line by line (an earlier remittance found for a paid invoice), and the
    payer, screen and well-formedness checks."""
    lab = "graphql-vh-remittance-import"

    def legit(self, p) -> None:
        token = partner_token(p, FENNWICK)
        body = p.graphql(REMITTANCE, {"f": remittance("CA-10023", "INV-26-1813", "INV-26-8484", "INV-26-0000")},
                         token, ENDPOINT).json()
        check = body["data"]["importRemittance"]
        assert check["payer"] == "CA-10023" and check["paymentReference"] == "BACS 2612-0001", body
        lines = {line["invoice"]: line for line in check["lines"]}
        assert lines["INV-26-1813"]["invoiceStatus"] == "OPEN" and lines["INV-26-1813"]["earlierRemittances"] == []
        assert lines["INV-26-8484"]["invoiceStatus"] == "PAID"
        assert lines["INV-26-8484"]["earlierRemittances"] == [
            {"id": "RA-2026-0226", "payer": "Fennwick Bakeries Ltd", "reference": "BACS 2604-6914"}], body
        assert lines["INV-26-0000"]["invoiceStatus"] == "UNKNOWN" and lines["INV-26-0000"]["earlierRemittances"] == []
        other = p.graphql(REMITTANCE, {"f": remittance("CA-10031", "INV-26-1813")}, token, ENDPOINT).json()
        assert code(other) == "FORBIDDEN", other
        for bad in ("<remittance>", '<!DOCTYPE r [<!ENTITY x "y">]><remittance/>', "<invoices/>"):
            body = p.graphql(REMITTANCE, {"f": bad}, token, ENDPOINT).json()
            assert code(body) == "VALIDATION", (bad, body)
        literal = remittance("CA-10023", "INV-26-1813").replace('"', '\\"')
        ok = p.graphql('mutation { importRemittance(file: "' + literal + '") { payer } }', token=token,
                       endpoint=ENDPOINT).json()
        assert ok == {"data": {"importRemittance": {"payer": "CA-10023"}}}, ok
        quoted = p.graphql('mutation { importRemittance(file: "<remittance x=\'1\'/>") { payer } }', token=token,
                           endpoint=ENDPOINT).json()
        assert code(quoted) == "REQUEST_BLOCKED", quoted


RECORDS = ("__typename ... on ManagedAccount { number company tier rebateRate } "
           "... on RebateStatement { quarter status key }")


class ResellerImpersonation(SolutionFlow):
    """GQL-INS-03: the Partner network page for CRM users, and the channel desk's session with a reseller's real
    support PIN: its accounts of one tier, its released statement's key and the sealed one's withheld."""
    lab = "graphql-ins-reseller-impersonation"
    account = "leo.martins"

    def legit(self, p) -> None:
        page = p.get("/customers/partners")
        assert page.status_code == 200, page.status_code
        for text in ("Partner network", "Ashgrove Distribution Ltd", "RSL-04", "Northwind Channel Partners", "RSL-07",
                     "Harbour Systems Ltd", "RSL-09", "impersonates the reseller on the Partner API"):
            assert text in page.text, text
        assert "RBK-" not in page.text and "pin-hash" not in page.text
        token = partner_token(p, FENNWICK)
        login = ("mutation($r: ID!, $p: String!) { impersonateReseller(reseller: $r, pin: $p) "
                 "{ token expires reseller { id name } } }")
        wrong = p.graphql(login, {"r": "RSL-04", "p": "000000"}, token, ENDPOINT).json()
        assert code(wrong) == "INVALID_CREDENTIALS", wrong
        body = p.graphql(login, {"r": "RSL-04", "p": ASHGROVE_PIN}, token, ENDPOINT).json()
        session = body["data"]["impersonateReseller"]
        assert session["reseller"] == {"id": "RSL-04", "name": "Ashgrove Distribution Ltd"}, body
        listed = p.graphql(f"query($s: String!, $t: String) {{ resellerAccounts(session: $s, tier: $t) {{ {RECORDS} }} }}",
                           {"s": session["token"], "t": "Gold"}, token, ENDPOINT).json()
        rows = listed["data"]["resellerAccounts"]
        accounts = [r for r in rows if r["__typename"] == "ManagedAccount"]
        statements = {r["quarter"]: r for r in rows if r["__typename"] == "RebateStatement"}
        assert accounts and all(r["tier"] == "Gold" for r in accounts), rows
        assert statements["2026-Q3"]["status"] == "RELEASED" and statements["2026-Q3"]["key"].startswith("RBK-")
        assert statements["2026-Q4"] == {"__typename": "RebateStatement", "quarter": "2026-Q4", "status": "SEALED",
                                         "key": None}, rows
        forged = p.graphql('{ resellerAccounts(session: "rss_x.y") { __typename } }', token=token,
                           endpoint=ENDPOINT).json()
        assert code(forged) == "UNAUTHENTICATED", forged
        jordan = type(self)()
        jordan.account = "jordan.reyes"
        assert jordan.session().get("/customers/partners").status_code == 403


FLOWS = {
    CreditCheckBatching.lab: CreditCheckBatching(),
    RemittanceImport.lab: RemittanceImport(),
    ResellerImpersonation.lab: ResellerImpersonation(),
}
