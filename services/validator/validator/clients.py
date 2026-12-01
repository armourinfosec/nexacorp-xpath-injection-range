"""HTTP clients: the data services' control API (contract §1.1) and the portal's session revocation (§3).

Every call goes through a *transport*, a callable ``transport(method, url, headers, body, timeout)`` that
returns ``(status_code, json_or_None)`` or raises ServiceError when the peer cannot be reached. The default
transport uses `requests`; the tests inject a fake one.
"""
from __future__ import annotations

from typing import Callable

import requests

Transport = Callable[[str, str, dict, "dict | None", float], "tuple[int, dict | None]"]


class ServiceError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def requests_transport(method: str, url: str, headers: dict, body: dict | None, timeout: float):
    session = requests.Session()
    session.trust_env = False  # never route the internal networks through a proxy from the environment
    try:
        response = session.request(method, url, headers=headers, json=body, timeout=timeout,
                                   allow_redirects=False)
    except requests.RequestException as exc:
        raise ServiceError(f"unreachable ({exc.__class__.__name__})") from None
    finally:
        session.close()
    try:
        data = response.json()
    except ValueError:
        data = None
    return response.status_code, data


def _error_text(status: int, data) -> str:
    kind = ""
    if isinstance(data, dict):
        err = data.get("error")
        kind = err.get("kind", "") if isinstance(err, dict) else str(err or "")
    return f"HTTP {status}" + (f" ({kind})" if kind else "")


class _Client:
    def __init__(self, base_url: str, transport: Transport | None = None, timeout: float = 4.0):
        self.base_url = base_url.rstrip("/")
        self.transport = transport or requests_transport
        self.timeout = timeout

    def _call(self, method: str, path: str, headers: dict, body: dict | None = None,
              timeout: float | None = None) -> dict:
        status, data = self.transport(method, self.base_url + path,
                                      {"Accept": "application/json", **headers}, body, timeout or self.timeout)
        if status != 200 or not isinstance(data, dict) or data.get("ok") is False:
            raise ServiceError(_error_text(status, data), status)
        return data


class ServiceClient(_Client):
    """people, crm or intranet: GET /healthz and the /v1/control/* endpoints."""

    def __init__(self, name: str, base_url: str, control_key: str, transport: Transport | None = None,
                 timeout: float = 4.0, reset_timeout: float = 15.0, info_timeout: float = 6.0):
        super().__init__(base_url, transport, timeout)
        self.name = name
        self.control_key = control_key
        self.reset_timeout = reset_timeout
        self.info_timeout = info_timeout

    def _control(self, method: str, path: str, body: dict | None = None, timeout: float | None = None) -> dict:
        return self._call(method, path, {"X-NexaCorp-Control-Key": self.control_key}, body, timeout)

    def health(self) -> dict:
        return self._call("GET", "/healthz", {})

    def status(self) -> dict:
        return self._control("GET", "/v1/control/status")

    def info(self) -> dict:
        return self._control("GET", "/v1/control/info", timeout=self.info_timeout)

    def reset_lab(self, lab_id: str, seed: dict, keep_state: bool = False) -> dict:
        """Reset a lab with `seed`. keep_state=True only re-applies the per-reset values after a service
        restart and keeps the learner's changes (saved searches, report definitions, onboarding)."""
        body = {"seed": seed, "keep_state": True} if keep_state else {"seed": seed}
        return self._control("POST", f"/v1/control/labs/{lab_id}/reset", body, self.reset_timeout)

    def set_mode(self, lab_id: str, mode: str) -> dict:
        return self._control("POST", f"/v1/control/labs/{lab_id}/mode", {"mode": mode})

    def reset_baseline(self) -> dict:
        return self._control("POST", "/v1/control/baseline/reset", {}, self.reset_timeout)


class PortalClient(_Client):
    """NexaCorp Portal's internal listener (portal:9000)."""

    def __init__(self, base_url: str, token: str, transport: Transport | None = None, timeout: float = 4.0):
        super().__init__(base_url, transport, timeout)
        self.token = token

    def revoke(self, accounts: list[str] | None = None, everything: bool = False) -> dict:
        body = {"all": True} if everything else {"accounts": list(accounts or [])}
        return self._call("POST", "/internal/sessions/revoke", {"X-Lab-Control-Token": self.token}, body)

    def reachable(self) -> bool:
        """Any HTTP answer from the internal listener means the portal process is up."""
        try:
            self.transport("GET", self.base_url + "/healthz", {"Accept": "application/json"}, None, 3.0)
        except ServiceError:
            return False
        return True
