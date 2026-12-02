"""Solve notification through the gateway (templates/solve-notification.md, "Done when").

- NexaCorp Portal's HTML pages end with the shared script tag; JSON and XML answers do not; the portal's own
  Content-Security-Policy is unchanged.
- /__solve/ answers the same on both origins; the static files are byte-for-byte the shared files.
- A solve reaches /__solve/events with no academy page open, with every field and academy_url on the address
  that was used.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime
from urllib.parse import urlsplit

import pytest
import requests

from conftest import ACADEMY, PORTAL, Portal

PORTAL_CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
              "base-uri 'self'; form-action 'self'")
TAG = '<script src="/__solve/notify.js" data-surface="app" defer></script></body>'
# SHA-256 of templates/solve-notification/notify.js and notify.css (the lab copies them unchanged).
SHARED_SHA256 = {
    "notify.js": "6a4386bfca8a0b703a87784b4e99f51f47af591b056f73a9a403714db373ee37",
    "notify-worker.js": "97b7ce59b12ccea525d2e997b9c9140bde80375817f9ffe52469717a2e057527",
    "notify.css": "30e2dd8e1f4d5ea42e90a3015691dff5fcc66545225e95f551b790e581d9e852",
}
LAB = "auth-employee-signin"
TITLE = "Employee sign-in: bypassing an XPath credential check"


def set_in_app(base: str, value: bool) -> requests.Response:
    return requests.post(base + "/__solve/settings", data=json.dumps({"in_app": value}),
                         headers={"Content-Type": "application/json"}, timeout=10)


# ------------------------------------------------------------------------------------------ the portal's pages
@pytest.mark.parametrize("path", ["/login", "/account/login", "/onboarding/activate", "/no-such-page"])
def test_portal_html_pages_end_with_the_script(path):
    r = requests.get(PORTAL + path, timeout=10)
    assert r.headers["Content-Type"].startswith("text/html")
    body = r.text
    assert body.count('src="/__solve/notify.js"') == 1, path
    assert TAG in body, path
    # it is the last thing in the body: nothing but the closing </html> (and whitespace) after it
    assert re.fullmatch(r"\s*</html>\s*", body.split(TAG, 1)[1]), path
    assert r.headers["Content-Security-Policy"] == PORTAL_CSP


def test_signed_in_pages_carry_the_script_and_keep_the_csp():
    p = Portal()
    r = p.login("jordan.reyes")
    assert "/dashboard" in r.url and TAG in r.text
    assert r.headers["Content-Security-Policy"] == PORTAL_CSP
    for path in ("/employees", "/documents/search?q=policy"):
        r = p.get(path)
        assert TAG in r.text and r.headers["Content-Security-Policy"] == PORTAL_CSP, path


def test_json_and_xml_answers_have_no_script():
    r = requests.get(PORTAL + "/healthz", timeout=10)
    assert r.headers["Content-Type"].startswith("application/json")
    assert "notify.js" not in r.text and r.json() == {"ok": True}
    r = requests.post(PORTAL + "/api/auth/token", data=b"<tokenRequest/>",
                      headers={"Content-Type": "application/xml"}, timeout=10)
    assert "xml" in r.headers["Content-Type"] and "notify.js" not in r.text
    p = Portal()
    p.login("nina.patel")
    r = p.get("/onboarding/username-check?username=new.starter")
    assert r.headers["Content-Type"].startswith("application/json") and "notify.js" not in r.text


# ------------------------------------------------------------------------------------------ /__solve/ on both origins
@pytest.mark.parametrize("base", [PORTAL, ACADEMY], ids=["portal-origin", "academy-origin"])
def test_static_files_are_the_shared_files(base):
    for name, ctype in (("notify.js", "text/javascript"), ("notify-worker.js", "text/javascript"),
                        ("notify.css", "text/css")):
        r = requests.get(f"{base}/__solve/{name}", timeout=10)
        assert r.status_code == 200 and r.headers["Content-Type"].startswith(ctype), name
        assert hashlib.sha256(r.content).hexdigest() == SHARED_SHA256[name], name
        assert r.headers.get("Cache-Control") == "max-age=3600", name
        assert "Set-Cookie" not in r.headers and "Access-Control-Allow-Origin" not in r.headers


@pytest.mark.parametrize("base", [PORTAL, ACADEMY], ids=["portal-origin", "academy-origin"])
def test_settings_contract(base):
    try:
        assert set_in_app(base, True).status_code == 204
        assert requests.get(base + "/__solve/settings", timeout=10).json() == {"in_app": True}
        r = requests.post(base + "/__solve/settings", data={"in_app": "false"}, timeout=10)   # a plain form
        assert r.status_code == 415
        assert requests.get(base + "/__solve/settings", timeout=10).json() == {"in_app": True}
        r = requests.post(base + "/__solve/settings", data="{}", headers={"Content-Type": "application/json"},
                          timeout=10)
        assert r.status_code == 400
        assert set_in_app(base, False).status_code == 204
        other = ACADEMY if base == PORTAL else PORTAL     # one switch for the whole range
        assert requests.get(other + "/__solve/settings", timeout=10).json() == {"in_app": False}
        assert requests.get(base + "/__solve/nothing", timeout=10).status_code == 404
    finally:
        set_in_app(base, True)


# ------------------------------------------------------------------------------------------ the stream
def read_solve(lines, lab: str, timeout: float) -> dict | None:
    """Read SSE lines until a `solved` event for `lab` arrives (or the timeout passes)."""
    deadline = time.monotonic() + timeout
    event = None
    for raw in lines:
        if time.monotonic() > deadline:
            return None
        if raw.startswith("event: "):
            event = raw[7:]
        elif raw.startswith("data: ") and event == "solved":
            data = json.loads(raw[6:])
            if data["lab"] == lab:
                return data
    return None


@pytest.mark.parametrize("base,expected_port", [(PORTAL, "8790"), (ACADEMY, None)],
                         ids=["portal-origin", "academy-origin"])
def test_a_solve_reaches_the_stream_with_no_academy_page_open(validator, base, expected_port):
    validator.prepare(LAB, "vulnerable")
    generation = validator.lab(LAB)["generation"]
    with requests.get(base + "/__solve/events", stream=True, timeout=(5, 20)) as stream:
        assert stream.status_code == 200
        assert stream.headers["Content-Type"].startswith("text/event-stream")
        lines = stream.iter_lines(decode_unicode=True)
        assert next(lines) == "event: settings"
        assert json.loads(next(lines)[6:]) == {"in_app": True}
        # the exploit, through NexaCorp Portal only: no academy page is requested
        r = Portal().login("amelia.hart' or 'a'='b", "guess")
        assert "/dashboard" in r.url
        started = time.monotonic()
        data = read_solve(lines, LAB, timeout=15)
        assert data is not None, "no solved event within 15 s"
        assert time.monotonic() - started < 6, "the solve took too long to reach the stream"
    assert set(data) == {"lab", "title", "generation", "solved_at", "academy_url"}
    assert data["title"] == TITLE and data["generation"] == generation
    assert datetime.strptime(data["solved_at"], "%Y-%m-%dT%H:%M:%SZ")
    url = urlsplit(data["academy_url"])
    used = urlsplit(base)
    assert url.scheme == "http" and url.hostname == used.hostname and url.path == f"/labs/{LAB}"
    assert url.port == int(expected_port or used.port)
    validator.prepare(LAB, "vulnerable")


def test_after_a_reset_the_replay_no_longer_includes_the_earlier_solve(validator):
    validator.prepare(LAB, "vulnerable")
    r = Portal().login("amelia.hart' or 'a'='b", "guess")
    assert "/dashboard" in r.url
    assert validator.wait_solved(LAB).get("solved")
    time.sleep(3)                                    # the academy's timer records it
    with requests.get(PORTAL + "/__solve/events", stream=True, timeout=(5, 20)) as stream:
        assert read_solve(stream.iter_lines(decode_unicode=True), LAB, timeout=4) is not None   # replayed
    validator.prepare(LAB, "vulnerable")             # a reset: a new generation, not solved
    time.sleep(3)
    with requests.get(PORTAL + "/__solve/events", stream=True, timeout=(5, 20)) as stream:
        assert read_solve(stream.iter_lines(decode_unicode=True), LAB, timeout=4) is None      # not any more


def test_sixteen_open_streams_do_not_starve_the_academy():
    streams = []
    try:
        for _ in range(16):
            s = requests.get(PORTAL + "/__solve/events", stream=True, timeout=(5, 20))
            assert s.status_code == 200
            assert next(s.iter_lines(decode_unicode=True)) == "event: settings"
            streams.append(s)
        started = time.monotonic()
        page = requests.get(ACADEMY + "/", timeout=10)
        assert page.status_code == 200 and "XPath injection labs" in page.text
        assert time.monotonic() - started < 3
        assert requests.get(ACADEMY + "/labs/" + LAB, timeout=10).status_code == 200
    finally:
        for s in streams:
            s.close()
