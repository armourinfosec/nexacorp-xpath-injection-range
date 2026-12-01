from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

PORTAL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PORTAL_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from stubs import PASSWORD, URLS, VALIDATOR, FakeServices  # noqa: E402

from nexacorp import create_app, create_internal_app, services  # noqa: E402

CSRF_RE = re.compile(r'name="csrf_token" value="([^"]+)"')
LAB_CONTROL_TOKEN = "test-lab-control-token"


@pytest.fixture
def fake(monkeypatch):
    transport = FakeServices()
    monkeypatch.setattr(services, "transport", transport)
    return transport


@pytest.fixture
def overrides(tmp_path):
    return {
        "TESTING": True,
        "PEOPLE_URL": URLS["people"], "CRM_URL": URLS["crm"], "INTRANET_URL": URLS["intranet"],
        "VALIDATOR_URL": VALIDATOR, "SERVICE_KEY": "test-service-key", "OBSERVER_TOKEN": "test-observer-token",
        "LAB_CONTROL_TOKEN": LAB_CONTROL_TOKEN, "SECRET_KEY": "test-secret", "DATABASE_PATH": str(tmp_path / "portal.db"),
    }


@pytest.fixture
def app(fake, overrides):
    application = create_app(overrides)
    application.config["PROPAGATE_EXCEPTIONS"] = False
    return application


@pytest.fixture
def internal_app(fake, overrides):
    return create_internal_app(overrides)


@pytest.fixture
def client(app):
    return app.test_client()


def csrf_from(html: str) -> str:
    match = CSRF_RE.search(html)
    assert match, "no CSRF token in page"
    return match.group(1)


def get_csrf(client, path: str = "/login") -> str:
    return csrf_from(client.get(path).get_data(as_text=True))


def sign_in(client, username: str, password: str = PASSWORD):
    token = get_csrf(client, "/login")
    return client.post("/login", data={"username": username, "password": password, "csrf_token": token})


def sign_in_customer(client, email: str = "accounts@fennwick-bakeries.example", password: str = PASSWORD):
    token = get_csrf(client, "/account/login")
    return client.post("/account/login", data={"email": email, "password": password, "csrf_token": token})


def page_csrf(client, path: str) -> str:
    return get_csrf(client, path)


@pytest.fixture
def login(client):
    def _login(username: str):
        resp = sign_in(client, username)
        assert resp.status_code == 302, resp.get_data(as_text=True)[:500]
        return client
    return _login
