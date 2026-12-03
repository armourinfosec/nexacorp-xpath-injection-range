"""The Very Hard and Insane SOAP labs of the people service (PLAN §14), all on the PayrollGateway service: SOAP-VH-02
GetPayRunTotal and its Diagnostics header, SOAP-VH-03 ImportStarters and its starter file, and SOAP-INS-01
OpenSupervisorSession and ExportPayRun. Each whole exploit or chain works on the vulnerable build, every injection
step is blocked on the secure build, and the legitimate requests give the same results in both builds."""
from __future__ import annotations

import base64

from lxml import etree

from conftest import (JORDAN, PAYROLL, SEEDS, diagnostics_header, payroll_call, session_header, starter_file,
                      supervisor_ticket)

DIAGNOSTICS = "urn:nexacorp:payroll:diagnostics:2024"
SUBMISSION_KEY = SEEDS["soap-vh-payrun-diagnostics"]["submission_key"]
PASSCODE = SEEDS["soap-ins-payroll-supervisor"]["supervisor_passcode"]
BANK_FILE_KEY = SEEDS["soap-ins-payroll-supervisor"]["bank_file_key"]


def parse(reply: dict) -> etree._Element:
    assert reply["ok"] is True, reply
    return etree.fromstring(reply["result"]["body"].encode("utf-8"))


def status(reply: dict) -> int:
    return reply["result"]["status"]


def value(root: etree._Element, name: str) -> str:
    node = next(root.iter(f"{{{PAYROLL}}}{name}"), None)
    return "" if node is None else (node.text or "")


def reason(reply: dict) -> str:
    return " ".join(parse(reply).itertext())


def detail(reply: dict) -> dict:
    root = parse(reply)
    holder = next(root.iter(f"{{{PAYROLL}}}diagnostics"), None)
    return {} if holder is None else {etree.QName(c).localname: c.text or "" for c in holder}


# ------------------------------------------------------------------------------ SOAP-VH-02 pay-run totals
def total(svc, period: str, header: str = "", version: str = "1.2") -> dict:
    call = payroll_call("GetPayRunTotal", {"period": period}, header, version)
    return svc.op("soap.payroll_payrun_total", JORDAN, **call)


def test_payrun_total_parity(svc, mode):
    svc.prepare("soap-vh-payrun-diagnostics", mode)
    plain, diag = parse(total(svc, "2026-11")), parse(total(svc, "2026-11", diagnostics_header()))
    for root in (plain, diag):
        assert value(root, "lines") == "13" and value(root, "status") == "paid" and value(root, "currency") == "GBP"
        assert value(root, "payDate") == "2026-11-27" and value(root, "total") == value(plain, "total")
    assert float(value(plain, "total")) > 500000
    assert value(parse(total(svc, "2026-12")), "status") == "open"
    for period in ("2025-01", "2026-11x"):
        reply = total(svc, period)
        assert status(reply) == 400 and "Sender" in reason(reply) and detail(reply) == {}
    assert status(total(svc, "November")) == 400
    old = total(svc, "2026-11", version="1.1")
    assert "VersionMismatch" in reason(old) and "SOAP 1.2" in reason(old)


def test_payrun_total_diagnostics_vulnerable(svc):
    svc.prepare("soap-vh-payrun-diagnostics", "vulnerable")
    broken = "2026-11'"
    reply = total(svc, broken)
    assert status(reply) == 500 and detail(reply) == {} and "could not be calculated" in reason(reply)
    assert detail(total(svc, broken, diagnostics_header("summary"))) == {"stage": "selection"}
    terse = detail(total(svc, broken, diagnostics_header()))
    assert terse["stage"] == "selection" and terse["error"] and "/directory" not in terse["error"]
    mapping = detail(total(svc, "2026-11' and 1=2]|/*/*[last()]|/a[b='", diagnostics_header()))
    assert mapping["stage"] == "amount conversion" and mapping["node"] == "bureau"
    assert "InvalidOperation" in mapping["error"]
    payload = "2026-11' and 1=2]|/*/*[last()]/*[1]/@*[3]|/a[b='"
    assert len(payload) <= 60
    leaked = detail(total(svc, payload, diagnostics_header()))
    assert leaked == {"stage": "amount conversion", "node": "@key", "value": SUBMISSION_KEY,
                      "error": leaked["error"]}
    assert SUBMISSION_KEY not in total(svc, payload)["result"]["body"]          # without the header: generic
    assert status(total(svc, "2026-11' and 1=2]|" + "/*" * 20 + "|/a[b='")) == 400  # over 60 characters


def test_payrun_total_blocked_secure(svc):
    svc.prepare("soap-vh-payrun-diagnostics", "secure")
    for payload in ("2026-11'", "2026-11' and 1=2]|/*/*[last()]/*[1]/@*[3]|/a[b='"):
        reply = total(svc, payload, diagnostics_header())
        assert status(reply) == 400 and SUBMISSION_KEY not in reply["result"]["body"] and detail(reply) == {}
        assert reply["meta"]["selected"] == []
    assert "$period" in total(svc, "2026-11")["meta"]["expression"]


# ------------------------------------------------------------------------------ SOAP-VH-03 starter import
def import_starters(svc, file: str, batch: str = "ONB-2026-12") -> dict:
    call = payroll_call("ImportStarters", {"batchReference": batch, "file": file})
    return svc.op("soap.payroll_import_starters", JORDAN, **call)


def raw_file(starters: str) -> str:
    doc = f'<?xml version="1.0" encoding="utf-8"?><starters xmlns="urn:nexacorp:payroll:starters:2024">{starters}</starters>'
    return base64.b64encode(doc.encode("utf-8")).decode("ascii")


def starter(surname: str, forename: str = "Aisha") -> str:
    return (f"<starter><forename>{forename}</forename><surname>{surname}</surname><startDate>2027-01-04</startDate>"
            "<department>FIN</department></starter>")


def test_starter_import_parity(svc, mode):
    svc.prepare("soap-vh-starter-import-file", mode)
    reply = import_starters(svc, starter_file([("Aisha", "Khan", "2027-01-04", "FIN"),
                                               ("Jordan", "Reyes", "2027-01-11", "OPS")]))
    root = parse(reply)
    assert [value(root, k) for k in ("batch", "rows", "new", "existing")] == ["ONB-2026-12", "2", "1", "1"]
    rows = list(root.iter(f"{{{PAYROLL}}}starter"))
    assert [value(r, "status") for r in rows] == ["new", "existing"]
    assert [e.get("id") for e in rows[1].iter(f"{{{PAYROLL}}}employee")] == ["E1104"]
    assert reply["meta"]["selected"] == ["E1104"]
    refused = {
        "raw apostrophe": import_starters(svc, raw_file(starter("O'Connell"))),
        "&apos;": import_starters(svc, raw_file(starter("O&apos;Connell"))),
        "envelope policy": import_starters(svc, starter_file([("Aisha", "Khan", "2027-01-04", "FIN")]),
                                           batch="ONB-2026-12' or '1'='1"),
        "too long": import_starters(svc, raw_file(starter("K" * 49))),
        "not base64": import_starters(svc, "not base64!"),
        "doctype": import_starters(svc, base64.b64encode(b'<!DOCTYPE s [<!ENTITY x "y">]><s/>').decode()),
        "no starters": import_starters(svc, raw_file("")),
        "bad date": import_starters(svc, raw_file(starter("Khan").replace("2027-01-04", "04/01/2027"))),
    }
    for name, reply in refused.items():
        assert status(reply) == 400 and "Sender" in reason(reply), name
        assert reply["meta"]["selected"] == [], name
    assert "apostrophe" in reason(refused["raw apostrophe"]) and "input policy" in reason(refused["envelope policy"])
    old = svc.op("soap.payroll_import_starters", JORDAN, **payroll_call(
        "ImportStarters", {"batchReference": "ONB-2026-12", "file": starter_file([("A", "B", "2027-01-04", "FIN")])},
        version="1.1"))
    assert "VersionMismatch" in reason(old)


PAYLOAD = "x&#39; or @id=&#39;E1195&#39; or &#39;a&#39;=&#39;b"


def test_starter_import_exploit_vulnerable(svc):
    svc.prepare("soap-vh-starter-import-file", "vulnerable")
    broken = import_starters(svc, raw_file(starter("O&#39;Connell")))
    assert status(broken) == 500 and "duplicate check" in reason(broken)
    reply = import_starters(svc, raw_file(starter(PAYLOAD)))
    assert status(reply) == 200 and reply["meta"]["selected"] == ["E1195"], reply
    root = parse(reply)
    match = next(root.iter(f"{{{PAYROLL}}}employee"))
    assert match.get("id") == "E1195" and value(match, "name") == "Mei Takahashi" and value(root, "existing") == "1"


def test_starter_import_blocked_secure(svc):
    svc.prepare("soap-vh-starter-import-file", "secure")
    reply = import_starters(svc, raw_file(starter(PAYLOAD)))
    assert status(reply) == 400 and reply["meta"]["selected"] == [] and "E1195" not in reply["result"]["body"]
    named = import_starters(svc, raw_file(starter("O&#39;Connell")))
    assert status(named) == 200 and value(parse(named), "new") == "1"
    assert "$surname" in named["meta"]["expression"]


# ------------------------------------------------------------------------------ SOAP-INS-01 payroll supervisor
def open_session(svc, supervisor: str, passcode: str) -> dict:
    call = payroll_call("OpenSupervisorSession", {"supervisor": supervisor, "passcode": passcode})
    return svc.op("soap.payroll_open_session", JORDAN, **call)


def export(svc, ticket: str | None, period: str = "2026-11", cost_centre: str | None = None) -> dict:
    fields = {"period": period}
    if cost_centre is not None:
        fields["costCentre"] = cost_centre
    call = payroll_call("ExportPayRun", fields, session_header(ticket) if ticket else "")
    return svc.op("soap.payroll_export_payrun", JORDAN, **call)


def lines(reply: dict) -> list[etree._Element]:
    root = parse(reply)
    holder = next(root.iter(f"{{{PAYROLL}}}lines"))
    return list(holder)


def test_supervisor_parity(svc, mode):
    svc.prepare("soap-ins-payroll-supervisor", mode)
    opened = open_session(svc, "priya.natarajan", PASSCODE)
    ticket = value(parse(opened), "ticket")
    assert ticket == supervisor_ticket() and value(parse(opened), "supervisor") == "priya.natarajan"
    for who, code in (("priya.natarajan", "000000"), ("bethany.cole", "554442"), ("jordan.reyes", PASSCODE)):
        reply = open_session(svc, who, code)
        assert status(reply) == 400 and "ticket" not in reply["result"]["body"], who
    assert status(export(svc, None)) == 400 and "supervisor session" in reason(export(svc, None))
    assert status(export(svc, "PGS-" + "0" * 32)) == 400
    november = export(svc, ticket)
    assert len(lines(november)) == 13 and value(parse(november), "status") == "paid"
    assert [line.get("cost-centre") for line in lines(export(svc, ticket, cost_centre="CC-200"))] == ["CC-200"]
    december = export(svc, ticket, "2026-12")
    assert value(parse(december), "status") == "open" and "sealed" in december["result"]["body"]
    assert BANK_FILE_KEY not in december["result"]["body"] and "BFK-" not in november["result"]["body"]
    assert status(export(svc, ticket, "2025-01")) == 400


def test_supervisor_chain_vulnerable(svc):
    svc.prepare("soap-ins-payroll-supervisor", "vulnerable")
    assert status(open_session(svc, "priya.natarajan", "1'")) == 500        # the passcode reaches the expression
    assert status(open_session(svc, "priya.natarajan' or '1'='1", "x")) == 400   # the name is looked up exactly
    bypass = open_session(svc, "priya.natarajan", "x' or '1'='1")
    ticket = value(parse(bypass), "ticket")
    assert ticket == supervisor_ticket()
    sections = lines(export(svc, ticket, "2026-12", "x']|/*/*[last()]|/a[@b='"))
    assert [etree.QName(s).localname for s in sections] == ["bankfiles"]
    reply = export(svc, ticket, "2026-12", "x']|/*/*[last()]/*|/a[@b='")
    files = {f.get("period"): f for f in lines(reply)}
    assert files["2026-12"].get("status") == "sealed" and files["2026-12"].get("key") == BANK_FILE_KEY
    assert BANK_FILE_KEY in reply["result"]["body"]


def test_supervisor_chain_blocked_secure(svc):
    svc.prepare("soap-ins-payroll-supervisor", "secure")
    for passcode in ("1'", "x' or '1'='1"):
        reply = open_session(svc, "priya.natarajan", passcode)
        assert status(reply) == 400 and "ticket" not in reply["result"]["body"]
    ticket = value(parse(open_session(svc, "priya.natarajan", PASSCODE)), "ticket")
    for cost_centre in ("x']|/*/*[last()]/*|/a[@b='", "CC-200' or '1'='1"):
        reply = export(svc, ticket, "2026-12", cost_centre)
        assert status(reply) == 400 and BANK_FILE_KEY not in reply["result"]["body"]
    assert "$cc" in export(svc, ticket, "2026-12")["meta"]["expression"]


def test_supervisor_sessions_end_at_reset(svc):
    svc.prepare("soap-ins-payroll-supervisor", "vulnerable")
    ticket = value(parse(open_session(svc, "priya.natarajan", PASSCODE)), "ticket")
    svc.reset("soap-ins-payroll-supervisor", {"supervisor_passcode": "918273", "bank_file_key": "BFK-ABCDEFGHJKLM"})
    assert status(export(svc, ticket)) == 400
