"""XML parser hardening: every XML entry point refuses DTDs, entities, XInclude and oversized bodies."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import JORDAN, SERVICE_KEY
from directory_service.xmlparser import MAX_BODY_BYTES, MAX_DOCUMENT_BYTES, XMLRejected, parse_untrusted

LAB_API = "api-employee-lookup"


def hostname_marker() -> str | None:
    try:
        value = Path("/etc/hostname").read_text().strip()
    except OSError:
        return None
    return value if len(value) >= 4 else None


def probes(root: str, inner: str) -> dict[str, str]:
    """The probe set of PLAN.md section 7, wrapped around a request of the given root element."""
    lol = "".join(f'<!ENTITY lol{i} "{("&lol%d;" % (i - 1)) * 10}">' for i in range(1, 10))
    return {
        "external-general-entity":
            f'<?xml version="1.0"?><!DOCTYPE {root} [<!ENTITY xxe SYSTEM "file:///etc/hostname">]>'
            f"<{root}>{inner.replace('EXEC', '&xxe;')}</{root}>",
        "external-parameter-entity":
            f'<!DOCTYPE {root} [<!ENTITY % xxe SYSTEM "file:///etc/hostname"> %xxe;]><{root}>{inner}</{root}>',
        "external-dtd": f'<!DOCTYPE {root} SYSTEM "file:///etc/hostname"><{root}>{inner}</{root}>',
        "billion-laughs":
            f'<!DOCTYPE {root} [<!ENTITY lol0 "lol">{lol}]><{root}>{inner.replace("EXEC", "&lol9;")}</{root}>',
        "xinclude":
            f'<{root} xmlns:xi="http://www.w3.org/2001/XInclude">{inner}'
            f'<xi:include href="file:///etc/hostname" parse="text"/></{root}>',
        "http-dtd": f'<!DOCTYPE {root} SYSTEM "http://gateway:8080/probe.dtd"><{root}>{inner}</{root}>',
        "lowercase-doctype": f'<!doctype {root} SYSTEM "file:///etc/hostname"><{root}>{inner}</{root}>',
        "undeclared-entity": f"<{root}>{inner.replace('EXEC', '&xxe;')}</{root}>",
    }


SEARCH_PROBES = probes("employeeSearch", "<criteria><department>EXEC</department></criteria>"
                                         "<fields><field path=\"name/display\"/></fields>")
TOKEN_PROBES = probes("tokenRequest", "<username>jordan.reyes</username><password>EXEC</password>")
HEADCOUNT_PROBES = probes("headcountRequest", "<department>EXEC</department>")


def assert_no_leak(reply) -> None:
    text = json.dumps(reply)
    marker = hostname_marker()
    if marker:
        assert marker not in text
    assert "lollollol" not in text


@pytest.mark.parametrize("name", sorted(SEARCH_PROBES))
def test_employee_search_rejects_probe(svc, mode, name):
    svc.prepare(LAB_API, mode)
    reply = svc.op("api.employees_search", JORDAN, body=SEARCH_PROBES[name])
    assert reply["ok"] and reply["result"]["status"] == 400, reply
    assert reply["result"]["body"].startswith('<?xml version="1.0" encoding="UTF-8"?><error code="invalid-request">')
    assert reply["meta"]["error_kind"] == "bad_request" and reply["meta"]["selected"] == []
    assert_no_leak(reply)
    assert svc.http.get("/healthz").get_json()["ok"] is True
    healthy = svc.op("api.employees_search", JORDAN,
                     body="<employeeSearch><criteria><department>EXEC</department></criteria></employeeSearch>")
    assert healthy["result"]["status"] == 200


def test_doctype_message(svc, mode):
    svc.prepare(LAB_API, mode)
    reply = svc.op("api.employees_search", JORDAN, body=SEARCH_PROBES["external-general-entity"])
    assert "Document type declarations are not allowed." in reply["result"]["body"]


@pytest.mark.parametrize("name", sorted(TOKEN_PROBES))
def test_token_request_rejects_probe(svc, mode, name):
    svc.mode(LAB_API, mode)          # data queries ignore modes; checked in both anyway
    reply = svc.data("api_token_request", body=TOKEN_PROBES[name])
    assert reply["ok"] is False and reply["error"]["kind"] == "bad_request", reply
    assert_no_leak(reply)


@pytest.mark.parametrize("name", sorted(HEADCOUNT_PROBES))
def test_headcount_rejects_probe(svc, name):
    reply = svc.data("api_headcount", body=HEADCOUNT_PROBES[name])
    assert reply["ok"] and reply["result"]["status"] == 400, reply
    assert_no_leak(reply)


def test_oversized_bodies_are_refused(svc, mode):
    svc.prepare(LAB_API, mode)
    filler = "<!-- " + "x" * (MAX_BODY_BYTES + 10) + " -->"
    body = f"<employeeSearch><criteria><department>EXEC</department></criteria>{filler}</employeeSearch>"
    for path, payload in (("/v1/ops/api.employees_search", {"params": {"body": body}, "actor": JORDAN}),
                          ("/v1/data/api_token_request", {"params": {"body": body}})):
        r = svc.http.post(path, json=payload, headers={"X-NexaCorp-Service-Key": SERVICE_KEY})
        assert r.status_code == 413
        assert r.get_json()["error"]["kind"] == "bad_request"
    assert svc.http.get("/healthz").status_code == 200


def test_parse_untrusted_limits():
    with pytest.raises(XMLRejected, match="too large"):
        parse_untrusted(b"<a>" + b"x" * MAX_BODY_BYTES + b"</a>")
    assert parse_untrusted(b"<a>" + b"x" * 1000 + b"</a>", MAX_DOCUMENT_BYTES).getroot().tag == "a"
    with pytest.raises(XMLRejected, match="not well-formed"):
        parse_untrusted(b"<a>")
    with pytest.raises(XMLRejected, match="empty"):
        parse_untrusted(b"  ")


def test_parse_untrusted_rejects_doctype_in_utf16():
    raw = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE a [<!ENTITY e "x">]><a>&e;</a>'.encode("utf-16")
    with pytest.raises(XMLRejected):
        parse_untrusted(raw)


def test_parse_untrusted_never_expands_entities():
    with pytest.raises(XMLRejected, match="Document type declarations are not allowed."):
        parse_untrusted(b'<!DOCTYPE a [<!ENTITY e SYSTEM "file:///etc/hostname">]><a>&e;</a>')


def test_predefined_entities_and_character_references_are_plain_xml():
    tree = parse_untrusted(b"<a>x&apos;) &#111;r (y</a>")
    assert tree.getroot().text == "x') or (y"


def test_processing_instructions_are_dropped():
    tree = parse_untrusted(b'<a><?xml-stylesheet href="http://example.invalid/x.xsl"?><b/></a>')
    assert [child.tag for child in tree.getroot()] == ["b"]
