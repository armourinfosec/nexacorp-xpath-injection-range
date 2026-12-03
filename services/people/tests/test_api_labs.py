"""The API labs of the people service (PLAN §13): each exploit works on the vulnerable build and is blocked on the
secure build, while the documented use works in both."""
from __future__ import annotations

import json
import urllib.parse

from conftest import JORDAN, SEEDS


def body(reply: dict) -> dict:
    assert reply["ok"] is True, reply
    return json.loads(reply["result"]["body"])


def status(reply: dict) -> int:
    return reply["result"]["status"]


# ------------------------------------------------------------------------------ REST-01 site directory
SITE_PAYLOAD = "x' or @id='E1196"


def test_site_directory_parity(svc, mode):
    svc.prepare("rest-site-directory-path", mode)
    out = body(svc.op("rest.site_employees", JORDAN, site="TOR"))
    assert out["count"] > 0 and all(e["id"] != "E1196" for e in out["employees"])


def test_site_directory_exploit_vulnerable(svc):
    svc.prepare("rest-site-directory-path", "vulnerable")
    reply = svc.op("rest.site_employees", JORDAN, site=SITE_PAYLOAD)
    assert "E1196" in reply["meta"]["selected"] and "Felix Hartmann" in reply["result"]["body"]


def test_site_directory_exploit_secure(svc):
    svc.prepare("rest-site-directory-path", "secure")
    reply = svc.op("rest.site_employees", JORDAN, site=SITE_PAYLOAD)
    assert status(reply) == 404 and reply["meta"]["selected"] == []
    assert "Felix Hartmann" not in reply["result"]["body"]


# ------------------------------------------------------------------------------ REST-06 batch cards
CARD_PAYLOAD = "E1002' or 'a'='b']/hr-record | /directory/employee[@id='x"


def batch(path: str) -> str:
    return json.dumps({"requests": [{"id": "a", "method": "GET", "path": path}]})


def test_card_route_validates_in_both_modes(svc, mode):
    svc.prepare("rest-batch-employee-cards", mode)
    assert body(svc.op("rest.employee_card", JORDAN, id="E1004"))["card"]["title"] == "Chief Technology Officer"
    reply = svc.op("rest.employee_card", JORDAN, id=CARD_PAYLOAD)
    assert status(reply) == 400
    assert SEEDS["rest-batch-employee-cards"]["case_ref"] not in reply["result"]["body"]


def test_batch_exploit_vulnerable(svc):
    svc.prepare("rest-batch-employee-cards", "vulnerable")
    out = body(svc.op("rest.batch", JORDAN, body=batch("/employees/" + urllib.parse.quote(CARD_PAYLOAD) + "/card")))
    assert out["responses"][0]["body"]["card"]["hr-record"]["case-ref"] == SEEDS["rest-batch-employee-cards"]["case_ref"]


def test_batch_exploit_secure(svc):
    svc.prepare("rest-batch-employee-cards", "secure")
    reply = svc.op("rest.batch", JORDAN, body=batch("/employees/" + urllib.parse.quote(CARD_PAYLOAD) + "/card"))
    out = body(reply)
    assert out["responses"][0]["status"] == 400
    assert SEEDS["rest-batch-employee-cards"]["case_ref"] not in reply["result"]["body"]
    legit = body(svc.op("rest.batch", JORDAN, body=batch("/employees/E1004/card")))
    assert legit["responses"][0]["body"]["card"]["contact"]["email"] == "daniel.whitcombe@nexacorp.example"


# ------------------------------------------------------------------------------ REST-09 internal headcount
PASS = "/directory/succession/plan[@id='SP-03']/@passphrase"
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def char_index(svc, n: int) -> int:
    where = f"position() <= string-length(substring-before('{ALPHABET}', substring({PASS},{n},1)))"
    return body(svc.op("rest.internal_headcount", JORDAN, where=where))["count"]


def test_headcount_parity(svc, mode):
    svc.prepare("rest-internal-headcount-count", mode)
    fin = body(svc.op("rest.internal_headcount", JORDAN, department="FIN"))["count"]
    assert 0 < fin < body(svc.op("rest.internal_headcount", JORDAN))["count"]


def test_headcount_channel_vulnerable_then_briefing(svc):
    svc.prepare("rest-internal-headcount-count", "vulnerable")
    secret = SEEDS["rest-internal-headcount-count"]["passphrase"]
    assert body(svc.op("rest.internal_headcount", JORDAN, where=f"position() <= string-length({PASS})"))["count"] == len(secret)
    value = "SPX-" + "".join(ALPHABET[char_index(svc, n)] for n in range(5, len(secret) + 1))
    assert value == secret
    reply = svc.op("rest.briefing_open", JORDAN, id="SP-03", body=json.dumps({"passphrase": value}))
    assert reply["meta"]["event"] == {"type": "briefing.opened", "object": "SP-03"}
    assert body(reply)["briefing"]["role"] == "Chief Financial Officer"


def test_headcount_channel_secure(svc):
    svc.prepare("rest-internal-headcount-count", "secure")
    reply = svc.op("rest.internal_headcount", JORDAN, where=f"position() <= string-length({PASS})")
    assert status(reply) == 400 and "count" not in json.loads(reply["result"]["body"])


def test_briefing_rules(svc, mode):
    svc.prepare("rest-internal-headcount-count", mode)
    reply = svc.op("rest.briefing_open", JORDAN, id="SP-03", body=json.dumps({"passphrase": "SPX-WRONG000"}))
    assert status(reply) == 403 and reply["meta"]["event"] is None
