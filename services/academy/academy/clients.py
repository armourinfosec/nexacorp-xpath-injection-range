"""HTTP client for the validator's academy API (contract §4; stdlib only)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request


class ServiceError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class ValidatorClient:
    def __init__(self, base_url: str, token: str, timeout: float = 6.0, reset_timeout: float = 90.0):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.reset_timeout = reset_timeout

    def _call(self, method: str, path: str, body: dict | None = None, timeout: float | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else (b"{}" if method == "POST" else None)
        headers = {"X-Academy-Token": self.token, "Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base_url + path, data=data, method=method, headers=headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through an env proxy
        try:
            with opener.open(req, timeout=timeout or self.timeout) as resp:
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                error = json.loads(exc.read() or b"{}").get("error", "")
                detail = error.get("message", "") if isinstance(error, dict) else str(error)
            except ValueError:
                pass
            raise ServiceError(detail or f"HTTP {exc.code}", exc.code) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ServiceError(f"the validator is unreachable ({getattr(exc, 'reason', exc)})") from None
        except ValueError:
            raise ServiceError("invalid response from the validator") from None

    def health(self) -> dict:
        return self._call("GET", "/healthz")

    def labs(self) -> dict:
        """{"labs": [...], "portal": {"reachable"}, "services": {...}}"""
        return self._call("GET", "/v1/labs")

    def lab(self, lab_id: str) -> dict:
        return self._call("GET", f"/v1/labs/{lab_id}")

    def launch(self, lab_id: str) -> dict:
        return self._call("POST", f"/v1/labs/{lab_id}/launch", timeout=self.reset_timeout)

    def set_mode(self, lab_id: str, mode: str) -> dict:
        return self._call("POST", f"/v1/labs/{lab_id}/mode", {"mode": mode}, timeout=self.reset_timeout)

    def reset(self, lab_id: str) -> dict:
        return self._call("POST", f"/v1/labs/{lab_id}/reset", timeout=self.reset_timeout)

    def reset_all(self) -> dict:
        return self._call("POST", "/v1/reset-all", timeout=self.reset_timeout * 2)

    def mode_all(self, mode: str) -> dict:
        return self._call("POST", "/v1/mode-all", {"mode": mode}, timeout=self.reset_timeout)

    def environment(self) -> dict:
        return self._call("GET", "/v1/environment", timeout=20)
