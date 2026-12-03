"""Shared fixtures for the end-to-end suite.

The suite drives NexaCorp Portal through the gateway exactly like a learner (forms, links, the XML API) and
reads lab state from the validator's academy API. It never talks to the data services directly.
"""
from __future__ import annotations

import html
import json
import os
import re
import time
from pathlib import Path

import pytest
import requests
import yaml

PORTAL = os.environ.get("PORTAL_URL", "http://gateway:8080").rstrip("/")
ACADEMY = os.environ.get("ACADEMY_URL", "http://gateway:8090").rstrip("/")
VALIDATOR = os.environ.get("VALIDATOR_URL", "http://validator:7100").rstrip("/")
ACADEMY_TOKEN = os.environ.get("ACADEMY_TOKEN", "nexacorp-local-academy-token")
PASSWORD = os.environ.get("LAB_ACCOUNT_PASSWORD", "NexaCorp!2026")
LABS_DIR = Path(os.environ.get("LABS_DIR", Path(__file__).resolve().parents[2] / "labs"))

SOAP11_NS = "http://schemas.xmlsoap.org/soap/envelope/"
SOAP12_NS = "http://www.w3.org/2003/05/soap-envelope"
HIDDEN = re.compile(r"<input\b[^>]*>", re.I)
ATTR = re.compile(r'([a-zA-Z_:-]+)\s*=\s*"([^"]*)"')


def manifests() -> dict:
    out = {}
    for path in sorted(LABS_DIR.glob("*/lab-manifest.yaml")):
        m = yaml.safe_load(path.read_text())
        out[m["id"]] = m
    return out


MANIFESTS = manifests()
LAB_IDS = sorted(MANIFESTS, key=lambda i: MANIFESTS[i]["number"])


def hidden_fields(page: str) -> dict:
    """Every hidden input of a page (CSRF token and friends)."""
    fields = {}
    for tag in HIDDEN.findall(page):
        attrs = {k.lower(): html.unescape(v) for k, v in ATTR.findall(tag)}
        if attrs.get("type", "").lower() == "hidden" and attrs.get("name"):
            fields[attrs["name"]] = attrs.get("value", "")
    return fields


class Portal:
    """A browser session on NexaCorp Portal."""

    def __init__(self):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) e2e"

    def get(self, path: str, **kw) -> requests.Response:
        return self.s.get(PORTAL + path, timeout=30, **kw)

    def form(self, page_path: str, action: str | None, data: dict, **kw) -> requests.Response:
        """GET the page that holds the form, then POST it with its hidden fields plus `data`."""
        page = self.get(page_path)
        fields = hidden_fields(page.text)
        fields.update(data)
        return self.s.post(PORTAL + (action or page_path), data=fields, timeout=60, **kw)

    def login(self, username: str, password: str = PASSWORD) -> requests.Response:
        r = self.form("/login", "/login", {"username": username, "password": password})
        return r

    def customer_login(self, email: str, password: str = PASSWORD) -> requests.Response:
        return self.form("/account/login", "/account/login", {"email": email, "password": password})

    def api_token(self, username: str, password: str = PASSWORD) -> str:
        body = (f"<tokenRequest><username>{username}</username><password>{password}</password></tokenRequest>")
        r = self.s.post(PORTAL + "/api/auth/token", data=body.encode(),
                        headers={"Content-Type": "application/xml"}, timeout=30)
        assert r.status_code == 200, r.text
        m = re.search(r'token="([^"]+)"', r.text)
        assert m, r.text
        return m.group(1)

    def api(self, path: str, body: str, token: str) -> requests.Response:
        return self.s.post(PORTAL + path, data=body.encode("utf-8"), timeout=30,
                           headers={"Content-Type": "application/xml", "X-NexaCorp-Token": token})

    def rest(self, method: str, path: str, token: str | None = None, json_body=None, body: str | None = None,
             content_type: str | None = None, headers: dict | None = None, **kw) -> requests.Response:
        """A call to the Workplace REST API (/api/v1, /api/v2) with a bearer token, like the mobile app."""
        h = dict(headers or {})
        if token:
            h["Authorization"] = f"Bearer {token}"
        data = None
        if json_body is not None:
            data, h["Content-Type"] = json.dumps(json_body).encode("utf-8"), "application/json"
        elif body is not None:
            data = body.encode("utf-8")
            if content_type:
                h["Content-Type"] = content_type
        return self.s.request(method, PORTAL + path, data=data, headers=h, timeout=30, **kw)

    def soap(self, service: str, action: str, body: str, token: str | None = None, version: str = "1.1",
             header: str = "", headers: dict | None = None) -> requests.Response:
        """A SOAP call to /soap/<service>, as an integration would send it. `body` is the content of soap:Body,
        `header` the content of soap:Header. SOAP 1.1: text/xml with a SOAPAction header; SOAP 1.2:
        application/soap+xml with the action parameter."""
        ns = SOAP11_NS if version == "1.1" else SOAP12_NS
        envelope = (f'<?xml version="1.0" encoding="utf-8"?><soap:Envelope xmlns:soap="{ns}">'
                    + (f"<soap:Header>{header}</soap:Header>" if header else "")
                    + f"<soap:Body>{body}</soap:Body></soap:Envelope>")
        return self.soap_raw(service, action, envelope, token, version, headers)

    def graphql(self, query: str, variables: dict | None = None, token: str | None = None,
                endpoint: str = "/graphql", operation_name: str | None = None,
                headers: dict | None = None) -> requests.Response:
        """A GraphQL request (POST JSON), like the Workplace web client or a partner's client sends it."""
        body = {"query": query}
        if variables is not None:
            body["variables"] = variables
        if operation_name:
            body["operationName"] = operation_name
        return self.graphql_post(body, token, endpoint, headers)

    def graphql_batch(self, operations: list, token: str | None = None, endpoint: str = "/graphql") -> requests.Response:
        return self.graphql_post(operations, token, endpoint)

    def graphql_post(self, body, token: str | None = None, endpoint: str = "/graphql",
                     headers: dict | None = None) -> requests.Response:
        h = {"Content-Type": "application/json", **(headers or {})}
        if token:
            h["Authorization"] = f"Bearer {token}"
        return self.s.post(PORTAL + endpoint, data=json.dumps(body).encode("utf-8"), headers=h, timeout=60)

    def soap_raw(self, service: str, action: str, envelope: str, token: str | None = None, version: str = "1.1",
                 headers: dict | None = None) -> requests.Response:
        h = dict(headers or {})
        if version == "1.1":
            h["Content-Type"] = "text/xml; charset=utf-8"
            h["SOAPAction"] = f'"{action}"'
        else:
            h["Content-Type"] = f'application/soap+xml; charset=utf-8; action="{action}"'
        if token:
            h["Authorization"] = f"Bearer {token}"
        return self.s.post(f"{PORTAL}/soap/{service}", data=envelope.encode("utf-8"), headers=h, timeout=30)


class Validator:
    def __init__(self):
        self.h = {"X-Academy-Token": ACADEMY_TOKEN}

    def lab(self, lab: str) -> dict:
        r = requests.get(f"{VALIDATOR}/v1/labs/{lab}", headers=self.h, timeout=30)
        r.raise_for_status()
        return r.json()

    def reset(self, lab: str) -> dict:
        r = requests.post(f"{VALIDATOR}/v1/labs/{lab}/reset", headers=self.h, json={}, timeout=60)
        r.raise_for_status()
        return r.json()

    def mode(self, lab: str, mode: str) -> dict:
        r = requests.post(f"{VALIDATOR}/v1/labs/{lab}/mode", headers=self.h, json={"mode": mode}, timeout=60)
        r.raise_for_status()
        return r.json()

    def prepare(self, lab: str, mode: str) -> None:
        """Put a lab in `mode`, reset it and wait until its service is seeded."""
        self.mode(lab, mode)
        self.reset(lab)
        deadline = time.time() + 30
        while time.time() < deadline:
            state = self.lab(lab)
            if state.get("seeded") and state.get("mode") == mode and not state.get("solved"):
                return
            time.sleep(0.5)
        raise AssertionError(f"{lab} did not become seeded in {mode} mode: {self.lab(lab)}")

    def wait_solved(self, lab: str, timeout: float = 20) -> dict:
        deadline = time.time() + timeout
        state = {}
        while time.time() < deadline:
            state = self.lab(lab)
            if state.get("solved"):
                return state
            time.sleep(0.5)
        return state


@pytest.fixture(scope="session")
def validator() -> Validator:
    v = Validator()
    deadline = time.time() + 90
    while time.time() < deadline:
        try:
            if requests.get(f"{VALIDATOR}/healthz", timeout=5).ok and requests.get(f"{PORTAL}/healthz", timeout=5).ok:
                return v
        except requests.RequestException:
            pass
        time.sleep(1)
    raise AssertionError("validator or portal not reachable")


@pytest.fixture
def portal() -> Portal:
    return Portal()
