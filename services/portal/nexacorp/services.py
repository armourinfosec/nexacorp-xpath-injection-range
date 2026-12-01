"""Client for the NexaCorp data services (people, crm, intranet) and the observation relay.

Every data operation of the portal is an HTTP call to the service that owns the dataset:

* ``op(service, name, params)``  -> ``POST {URL}/v1/ops/{name}``  business operations;
* ``data(service, query, params)`` -> ``POST {URL}/v1/data/{query}`` baseline reads and audit writes.

After each operation call the portal queues an observation; ``flush_observations`` (an
``after_request`` hook) sends them, together with the body the portal actually returned, to the
validator. Data queries are never observed.

Both endpoints receive ``{"params", "actor", "request_ref"}``. The ``result`` of each data query, as the
services send it (snake_case; ``int`` marks numbers, every other leaf is a string; templates still render
any missing key as empty):

people   employee {id, viewer_employee} -> {"employee": {id, display, title, department (name),
             department_code, manager: {id, display}, location (site name), site (site code), email, phone,
             extension, start}}
         org_tree -> {"units": [{code, name, type, head: {id, display}, headcount: int,
             children: [...same...]}]}
         users -> {"users": [{id, username, display, status, mfa, roles: [str], last_login}]}
         roles -> {"roles": [{id, name, permissions: [str]}]}
         stats -> {"employees": int, "sites": [{code, name, employees: int}], "departments": int,
             "onboarding": int}
         audit {limit} -> {"events": [{seq: int, time, actor, action, ip, detail}]}
         audit_append {action, actor, ip, detail} -> {"event": {...as audit}}
         api_token_request {body} -> {"account": {id, employee, username, display, roles}}
             (errors: invalid_credentials | bad_request)
         api_headcount {body} -> {"status", "content_type", "body"} (like the API operations)
crm      customers_list {segment, region, page} -> {"customers": [{id, name, industry, segment, region,
             account_manager (display name), annual_value: int, status}], "page", "page_size", "total",
             "pages"}   (no currency: lists use the region's billing currency)
         customer {id} -> {"customer": {id, name, industry, segment, region, account_manager: {id, name},
             annual_value: int, status, website, address, since, contacts: [{name, title, email, phone,
             primary: bool}], billing: {currency, terms, annual_value, credit_limit, invoices: [{number,
             issued, amount, status}]}}}
         project {id, roles} -> {"project": {id, name, description, year: int, status, classification,
             sponsor: {id, name}, manager: {id, name}, customer: null | {id, name}, budget, spent,
             progress}} (errors: forbidden | not_found)
         analytics_overview -> {"active_customers": int, "total_annual_value": int, "by_segment":
             [{segment, customers, annual_value}], "by_region": [{region, customers, annual_value}]}
         customer_portal {account_id} -> {"account": {id, number, company, customer, email},
             "account_manager": {id, name}, "invoices": [{number, issued, amount: float, status}],
             "tickets": [...as tickets]}
         tickets {customer?} -> {"tickets": [{id, customer (customer id), customer_name, status, priority,
             created, subject, assignee}]}
         ticket {id} -> {"ticket": {...as tickets, messages: [{author, time, text}]}}
         ticket_create {customer, subject, message, actor} -> {"ticket": {...as ticket}}
         stats -> {"customers": int, "active_customers": int, "active_projects": int, "open_tickets": int}
         audit, audit_append: as people
intranet departments_list -> {"departments": [{code, name, head (display name), location, mission,
             member_count: int}]}
         documents_list {type, page, clearance} -> {"documents": [{id, title, type, version: int,
             owner (display name), department (code), updated, classification}], "page", "pages",
             "per_page", "total", "types": [str]}
         document {id, clearance} -> cleared: {"document": {...as documents_list, summary, keywords, status,
             restricted: false}}; restricted and not cleared: {"document": {restricted: true, id, title,
             owner, classification, updated}}
         archives_list -> {"archives": [{id, matter, custodian, created, item_count: int}]}
         announcements {limit?} -> {"announcements": [{id, date, department (code), title, body}]}
         stats -> {"documents": int, "policies": int, "restricted": int, "departments": int, "archives": int}
         audit, audit_append: as people
"""
from __future__ import annotations

import logging
import secrets
import threading
from dataclasses import dataclass, field

import requests
from flask import current_app, g

from .config import OBSERVER_TIMEOUT, OUTPUT_TEXT_LIMIT, SERVICE_TIMEOUT

log = logging.getLogger("nexacorp.services")

SERVICES = {"people": "PEOPLE_URL", "crm": "CRM_URL", "intranet": "INTRANET_URL"}

# Replaced by the test suite with a fake transport (an object with a requests-like ``post``).
transport = None
_local = threading.local()

_CURRENT = object()


class ServiceUnavailable(Exception):
    """The service could not be reached or answered outside the contract."""

    def __init__(self, service: str, reason: str = ""):
        super().__init__(f"{service}: {reason}")
        self.service = service
        self.reason = reason


class ServiceError(Exception):
    """A data query answered ``ok: false``."""

    def __init__(self, kind: str, message: str = "", detail: str | None = None):
        super().__init__(kind)
        self.kind = kind or "internal"
        self.message = message or ""
        self.detail = detail


@dataclass
class OpResult:
    ok: bool
    result: dict = field(default_factory=dict)
    error: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)
    observation: dict = field(default_factory=dict)

    @property
    def kind(self) -> str | None:
        return (self.error or {}).get("kind") if not self.ok else None

    @property
    def message(self) -> str:
        return str((self.error or {}).get("message") or "")

    @property
    def detail(self) -> str | None:
        detail = (self.error or {}).get("detail")
        return str(detail) if detail not in (None, "") else None

    @property
    def event(self) -> dict | None:
        return self.meta.get("event") or None

    def set_trigger(self, trigger: str) -> None:
        self.observation["trigger"] = trigger


def _transport():
    if transport is not None:
        return transport
    sess = getattr(_local, "session", None)
    if sess is None:
        sess = requests.Session()
        sess.trust_env = False
        _local.session = sess
    return sess


def _actor(actor):
    if actor is _CURRENT:
        actor = g.get("actor")
    return actor or None


def _post(service: str, path: str, body: dict) -> dict:
    base = current_app.config[SERVICES[service]]
    headers = {"X-NexaCorp-Service-Key": current_app.config["SERVICE_KEY"], "Accept": "application/json"}
    try:
        resp = _transport().post(f"{base}{path}", json=body, headers=headers, timeout=SERVICE_TIMEOUT)
    except requests.RequestException as exc:
        log.warning("%s %s unreachable: %s", service, path, exc)
        raise ServiceUnavailable(service, "unreachable") from None
    if resp.status_code == 413:
        return {"ok": False, "error": {"kind": "bad_request", "message": "The request is too large."}, "meta": {}}
    if resp.status_code != 200:
        log.warning("%s %s answered HTTP %s", service, path, resp.status_code)
        raise ServiceUnavailable(service, f"http {resp.status_code}")
    try:
        payload = resp.json()
    except ValueError:
        raise ServiceUnavailable(service, "invalid response") from None
    if not isinstance(payload, dict) or "ok" not in payload:
        raise ServiceUnavailable(service, "invalid response")
    return payload


def new_ref() -> str:
    return "r-" + secrets.token_hex(8)


def op(service: str, name: str, params: dict | None = None, actor=_CURRENT, trigger: str = "interactive",
       inputs: dict | None = None) -> OpResult:
    params = dict(params or {})
    actor = _actor(actor)
    ref = new_ref()
    payload = _post(service, f"/v1/ops/{name}", {"params": params, "actor": actor, "request_ref": ref})
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    ok = bool(payload.get("ok"))
    result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
    error = payload.get("error") if isinstance(payload.get("error"), dict) else {}
    if not ok and not error:
        error = {"kind": "internal"}
    observation = {
        "op": meta.get("op") or name,
        "service": service,
        "trigger": trigger,
        "actor": actor.get("id") if actor else None,
        "request_ref": ref,
        "inputs": dict(params) if inputs is None else dict(inputs),
        "output_text": "",
        "status": None,
        "service_mode": meta.get("mode"),
        "selected": list(meta.get("selected") or []),
        "error_kind": meta.get("error_kind") or (error.get("kind") if not ok else None),
        "expression": meta.get("expression"),
        "event": meta.get("event"),
    }
    queue = g.setdefault("observations", [])
    queue.append(observation)
    return OpResult(ok=ok, result=result, error=error, meta=meta, observation=observation)


def data(service: str, query: str, params: dict | None = None, actor=_CURRENT) -> dict:
    payload = _post(service, f"/v1/data/{query}",
                    {"params": dict(params or {}), "actor": _actor(actor), "request_ref": new_ref()})
    if not payload.get("ok"):
        err = payload.get("error") if isinstance(payload.get("error"), dict) else {}
        raise ServiceError(str(err.get("kind") or "internal"), str(err.get("message") or ""), err.get("detail"))
    result = payload.get("result")
    return result if isinstance(result, dict) else {}


def try_data(service: str, query: str, params: dict | None = None, default=None, actor=_CURRENT):
    """A best-effort read for secondary widgets: None (or ``default``) when it fails."""
    try:
        return data(service, query, params, actor=actor)
    except (ServiceUnavailable, ServiceError):
        return default


def audit(service: str, action: str, detail: str = "", actor_id: str | None = None) -> None:
    """Best-effort audit event in the owning service's audit log."""
    from flask import request

    if actor_id is None:
        actor = g.get("actor")
        actor_id = actor.get("id") if actor else ""
    try:
        data(service, "audit_append", {"action": action, "actor": actor_id or "", "ip": request.remote_addr or "",
                                       "detail": (detail or "")[:200]})
    except (ServiceUnavailable, ServiceError):
        log.info("audit event %s not recorded", action)


def _output_text(response) -> str:
    if response.direct_passthrough or response.is_streamed:
        return ""
    raw = response.get_data()
    if len(raw) > OUTPUT_TEXT_LIMIT:
        raw = raw[:OUTPUT_TEXT_LIMIT]
    return raw.decode("utf-8", errors="ignore")


def flush_observations(response):
    queue = g.pop("observations", None)
    if not queue:
        return response
    text = _output_text(response)
    url = current_app.config["VALIDATOR_URL"] + "/v1/observations"
    headers = {"X-Observer-Token": current_app.config["OBSERVER_TOKEN"]}
    for obs in queue:
        obs["output_text"] = text
        obs["status"] = response.status_code
        try:
            _transport().post(url, json=obs, headers=headers, timeout=OBSERVER_TIMEOUT)
        except Exception:  # best effort: the portal never fails because the validator is away
            log.info("observation for %s not delivered", obs.get("op"))
    return response
