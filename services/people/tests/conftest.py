"""Fixtures for the people service tests.

Runs on a host checkout (``python3 -m pytest services/people/tests`` from app/) and inside the image
(``python -m pytest -q -p no:cacheprovider /opt/people/tests``). Datasets come from DATA_DIR / LABS_DIR when
those exist, otherwise from the repository; state always goes to a fresh temporary directory.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from directory_service.server import create_app  # noqa: E402

REPO_APP_DIR = SERVICE_DIR.parents[1]


def _dir(env: str, fallback: Path) -> Path:
    value = os.environ.get(env)
    return Path(value) if value and Path(value).is_dir() else fallback


DATA_DIR = _dir("DATA_DIR", REPO_APP_DIR / "services" / "people" / "data" / "baseline")
LABS_DIR = _dir("LABS_DIR", REPO_APP_DIR / "labs")
SERVICE_KEY = "test-service-key"
CONTROL_KEY = "test-control-key"
LAB_PASSWORD = "NexaCorp!2026"

# Per-reset values, in the formats the validator generates.
SEEDS = {
    "auth-employee-signin": {"password": "Q7mZ2xKp9LwR4tYc8VbN3hJd"},
    "extract-profile-sections": {"grant_ref": "EQ-7F3KQ2M8XA"},
    "blind-username-availability": {"temporary_password": "kp4m7x2q"},
    "xpath1-org-chart-traversal": {"codename": "K7M2XQ9P"},
    "api-employee-lookup": {"provisioning_code": "BPC-9R4TW2K7HM"},
    "rest-batch-employee-cards": {"case_ref": "ER-7KQ2M8XA4T"},
    "rest-internal-headcount-count": {"passphrase": "SPX-Q7M2K9TR"},
    "soap-hr-legacy-soapaction": {"payroll_pin": "40718263"},
    "graphql-username-aliases": {"temporary_password": "q7k2m9xa"},
    "graphql-employee-filter-json": {"access_phrase": "BRF-K7M2XQ9PTR"},
    "rest-vh-badge-sync-oracle": {"override_code": "K7M2XQ9P"},
    "rest-vh-skills-matrix-no-quotes": {"voucher_code": "Q7M2K9TR"},
    "rest-ins-payroll-export-batch": {"approval_pin": "40718263", "download_key": "DLK-K7M2XQ9PTR4W"},
}
ALL_LABS = ("auth-employee-signin", "basic-employee-directory", "extract-profile-sections",
            "blind-username-availability", "xpath1-org-chart-traversal", "second-order-saved-searches",
            "api-employee-lookup", "rest-site-directory-path", "rest-batch-employee-cards",
            "rest-internal-headcount-count", "soap-hr-find-employees", "soap-hr-legacy-soapaction",
            "soap-hr-profile-soap12", "graphql-department-staff", "graphql-username-aliases",
            "graphql-employee-filter-json", "rest-vh-badge-sync-oracle", "rest-vh-skills-matrix-no-quotes",
            "rest-ins-payroll-export-batch")

JORDAN = {"id": "U1104", "kind": "employee", "employee": "E1104", "username": "jordan.reyes",
          "display": "Jordan Reyes", "roles": ["employee"]}
NINA = {"id": "U1077", "kind": "employee", "employee": "E1077", "username": "nina.patel",
        "display": "Nina Patel", "roles": ["employee", "manager"]}

SOAP_NS = {"1.1": "http://schemas.xmlsoap.org/soap/envelope/", "1.2": "http://www.w3.org/2003/05/soap-envelope"}
HR = "urn:nexacorp:hr:2023"


def envelope(body: str, version: str = "1.1", header: str = "") -> str:
    """A SOAP envelope as an HRDirectory client sends it; ``body`` is the content of soap:Body."""
    return (f'<?xml version="1.0" encoding="utf-8"?><soap:Envelope xmlns:soap="{SOAP_NS[version]}">'
            + (f"<soap:Header>{header}</soap:Header>" if header else "")
            + f"<soap:Body>{body}</soap:Body></soap:Envelope>")


def xml_text(value: str) -> str:
    """A value written as XML character data (as a SOAP client library escapes it)."""
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def hr_call(operation: str, fields: dict, version: str = "1.1", action: str | None = None) -> dict:
    """The params the portal relays for an HRDirectory call."""
    children = "".join(f"<hr:{k}>{xml_text(v)}</hr:{k}>" for k, v in fields.items())
    body = f'<hr:{operation} xmlns:hr="{HR}">{children}</hr:{operation}>'
    return {"envelope": envelope(body, version), "soap_version": version, "action": action or f"{HR}#{operation}"}


class Service:
    """Thin wrapper around the Flask test client that speaks the service contract."""

    def __init__(self, app):
        self.app = app
        self.http = app.test_client()

    def op(self, op_name: str, actor: dict | None = None, /, **params) -> dict:
        r = self.http.post(f"/v1/ops/{op_name}", json={"params": params, "actor": actor, "request_ref": "r-test"},
                           headers={"X-NexaCorp-Service-Key": SERVICE_KEY})
        assert r.status_code == 200, (op_name, r.status_code, r.data[:300])
        return r.get_json()

    def data(self, query: str, /, **params) -> dict:
        r = self.http.post(f"/v1/data/{query}", json={"params": params},
                           headers={"X-NexaCorp-Service-Key": SERVICE_KEY})
        assert r.status_code == 200, (query, r.status_code, r.data[:300])
        return r.get_json()

    def control(self, method: str, path: str, body: dict | None = None):
        call = self.http.get if method == "GET" else self.http.post
        kwargs = {"headers": {"X-NexaCorp-Control-Key": CONTROL_KEY}}
        if body is not None:
            kwargs["json"] = body
        return call(f"/v1/control/{path}", **kwargs)

    def reset(self, lab: str, seed: dict | None = None) -> None:
        r = self.control("POST", f"labs/{lab}/reset", {"seed": seed if seed is not None else SEEDS.get(lab, {})})
        assert r.status_code == 200 and r.get_json() == {"ok": True}

    def mode(self, lab: str, mode: str) -> None:
        r = self.control("POST", f"labs/{lab}/mode", {"mode": mode})
        assert r.status_code == 200 and r.get_json() == {"ok": True, "mode": mode}

    def prepare(self, lab: str, mode: str) -> "Service":
        self.reset(lab)
        self.mode(lab, mode)
        return self


@pytest.fixture
def state_dir(tmp_path: Path) -> Path:
    path = tmp_path / "state"
    path.mkdir()
    return path


@pytest.fixture
def make_service(state_dir: Path):
    def factory(**overrides) -> Service:
        settings = {"SERVICE_KEY": SERVICE_KEY, "CONTROL_KEY": CONTROL_KEY, "LAB_ACCOUNT_PASSWORD": LAB_PASSWORD,
                    "NEXACORP_DEFAULT_MODE": "vulnerable", "DATA_DIR": str(DATA_DIR), "LABS_DIR": str(LABS_DIR),
                    "STATE_DIR": str(state_dir)}
        settings.update(overrides)
        return Service(create_app(settings))
    return factory


@pytest.fixture
def svc(make_service) -> Service:
    return make_service()


@pytest.fixture(params=["vulnerable", "secure"])
def mode(request) -> str:
    return request.param
