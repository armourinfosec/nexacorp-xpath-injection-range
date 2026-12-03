"""SOAP web services for integrations: HRDirectory, PartnerBilling, CustomerAccounts and RecordsRegistry.

``GET /soap/<Service>?wsdl`` returns the service description. ``POST /soap/<Service>`` takes a SOAP 1.1 request
(``text/xml`` and a ``SOAPAction`` header) or a SOAP 1.2 request (``application/soap+xml`` with an ``action``
parameter). The portal authenticates the caller, maps the action to the data-service operation that implements it
and relays the envelope as text. The data service reads the envelope and writes the response envelope (or the
fault), which is returned unchanged. The portal writes its own faults only for requests it cannot route.
"""
from __future__ import annotations

import hmac
from functools import lru_cache
from html import escape
from pathlib import Path

from flask import Blueprint, Response, g, request

from .. import auth, services

bp = Blueprint("soap", __name__, url_prefix="/soap")

DESCRIPTIONS = Path(__file__).resolve().parent.parent / "wsdl"
MAX_BODY = 64 * 1024
SOAP11 = "http://schemas.xmlsoap.org/soap/envelope/"
SOAP12 = "http://www.w3.org/2003/05/soap-envelope"
CONTENT_TYPES = {"1.1": "text/xml; charset=utf-8", "1.2": "application/soap+xml; charset=utf-8"}

HR = "urn:nexacorp:hr:2023#"
BILLING = "urn:nexacorp:billing:2024#"
ACCOUNTS = "urn:nexacorp:accounts:2022#"
RECORDS = "urn:nexacorp:records:2021#"


class Endpoint:
    def __init__(self, data_service: str, employee_token: bool, actions: dict[str, str]):
        self.data_service = data_service
        self.employee_token = employee_token      # False: the service authenticates the message (WS-Security)
        self.actions = actions                    # SOAPAction -> data-service operation


SERVICES = {
    "HRDirectory": Endpoint("people", True, {
        HR + "FindEmployees": "soap.hr_find_employees",
        HR + "VerifyEmployee": "soap.hr_verify_employee",
        # 2019 contract, kept while the payroll provider migrates; the service picks the handler by action.
        "http://hr.nexacorp.example/2019/VerifyEmployee": "soap.hr_verify_employee",
        HR + "GetPayslip": "soap.hr_get_payslip",
        HR + "UpdateDirectoryProfile": "soap.hr_update_profile",
        HR + "GetMyTeam": "soap.hr_get_my_team",
    }),
    "PartnerBilling": Endpoint("crm", False, {
        BILLING + "GetAccountStatement": "soap.billing_statement",
    }),
    "CustomerAccounts": Endpoint("crm", True, {
        ACCOUNTS + "GetInvoiceTotal": "soap.accounts_invoice_total",
        ACCOUNTS + "SearchAccounts": "soap.accounts_search",
        ACCOUNTS + "ReleaseEscrow": "soap.accounts_release_escrow",
    }),
    "RecordsRegistry": Endpoint("intranet", True, {
        RECORDS + "GetDocuments": "soap.records_get_documents",
        RECORDS + "SearchRecords": "soap.records_search",
    }),
}
# Operation errors that mean the request was wrong (Client/Sender), with the HTTP status they get.
CLIENT_KINDS = {"bad_request": 400, "validation": 400, "not_found": 404, "invalid_code": 403, "forbidden": 403,
                "unauthorized": 401, "invalid_credentials": 401, "rate_limited": 429}


# ------------------------------------------------------------------------------------------ faults
def request_version() -> str:
    return "1.2" if request.mimetype == "application/soap+xml" else "1.1"


def fault(version: str, client: bool, message: str, status: int | None = None) -> Response:
    """A SOAP fault written by the portal (routing and authentication only). Text is escaped; no XML library."""
    text = escape(message, quote=False)
    if version == "1.2":
        code = "soap:Sender" if client else "soap:Receiver"
        body = (f'<?xml version="1.0" encoding="utf-8"?>\n<soap:Envelope xmlns:soap="{SOAP12}"><soap:Body>'
                f"<soap:Fault><soap:Code><soap:Value>{code}</soap:Value></soap:Code>"
                f'<soap:Reason><soap:Text xml:lang="en">{text}</soap:Text></soap:Reason></soap:Fault>'
                "</soap:Body></soap:Envelope>\n")
        status = status or (400 if client else 500)
    else:
        code = "soap:Client" if client else "soap:Server"
        body = (f'<?xml version="1.0" encoding="utf-8"?>\n<soap:Envelope xmlns:soap="{SOAP11}"><soap:Body>'
                f"<soap:Fault><faultcode>{code}</faultcode><faultstring>{text}</faultstring></soap:Fault>"
                "</soap:Body></soap:Envelope>\n")
        status = status or 500
    return Response(body, status=status, content_type=CONTENT_TYPES[version])


def soap_error(status: int, message: str) -> Response:
    """Errors raised outside the view (unknown route, service unavailable) as a fault in the caller's version."""
    return fault(request_version(), status < 500, message, status)


# ------------------------------------------------------------------------------------------ helpers
def _endpoints() -> dict:
    """SERVICES plus the services of the Very Hard and Insane labs (views/hard_*.py, SOAP_SERVICES)."""
    from . import hard_crm, hard_intranet, hard_people
    merged = dict(SERVICES)
    for module in (hard_people, hard_crm, hard_intranet):
        merged.update(module.SOAP_SERVICES)
    return merged


@lru_cache(maxsize=16)
def _description(name: str) -> str | None:
    path = DESCRIPTIONS / f"{name}.wsdl"
    return path.read_text(encoding="utf-8") if path.is_file() else None


def _employee() -> dict | None:
    header = request.headers.get("Authorization", "")
    token = header[7:].strip() if header[:7].lower() == "bearer " else request.headers.get("X-NexaCorp-Token", "")
    if token:
        return auth.actor_for_token(token)
    actor = auth.current_actor()
    sess, sent = g.get("sess"), request.headers.get("X-CSRF-Token", "")
    if actor and sess is not None and sent and hmac.compare_digest(sent, sess["csrf"]):
        return actor
    return None


def _version_and_action() -> tuple[str | None, str]:
    if request.mimetype == "text/xml":
        return "1.1", request.headers.get("SOAPAction", "").strip().strip('"').strip()
    if request.mimetype == "application/soap+xml":
        return "1.2", request.mimetype_params.get("action", "").strip().strip('"').strip()
    return None, ""


# ------------------------------------------------------------------------------------------ routes
@bp.get("/<service>")
def description(service: str):
    if service not in _endpoints():
        return fault("1.1", True, "There is no service at this address.", 404)
    if "wsdl" not in {key.lower() for key in request.args}:
        return fault("1.1", True, "Send SOAP requests with POST. The service description is at ?wsdl.", 405)
    text = _description(service)
    if text is None:
        return fault("1.1", False, "The service description is not available.", 404)
    address = f"{request.host_url}soap/{service}"
    return Response(text.replace("{{ADDRESS}}", escape(address)), content_type="text/xml; charset=utf-8")


@bp.post("/<service>")
def call(service: str):
    endpoint = _endpoints().get(service)
    version, action = _version_and_action()
    if endpoint is None:
        return fault(version or "1.1", True, "There is no service at this address.", 404)
    if version is None:
        return fault("1.1", True, "Send SOAP 1.1 as text/xml or SOAP 1.2 as application/soap+xml.", 415)
    if (request.content_length or 0) > MAX_BODY:
        return fault(version, True, "The message is larger than 64 KB.", 413)
    if not action:
        what = "SOAPAction header" if version == "1.1" else "action parameter of the Content-Type"
        return fault(version, True, f"The {what} is required.")
    op = endpoint.actions.get(action)
    if op is None:
        return fault(version, True, f"The action {action} is not supported by {service}.")
    actor = None
    if endpoint.employee_token:
        actor = _employee()
        if actor is None:
            return fault(version, True, "Authentication required: send an API token.", 401)
        if actor.get("kind") != "employee":
            return fault(version, True, "Your account can't use this service.", 403)
    raw = request.get_data(cache=True)
    if len(raw) > MAX_BODY:
        return fault(version, True, "The message is larger than 64 KB.", 413)
    try:
        envelope = raw.decode("utf-8")
    except UnicodeDecodeError:
        return fault(version, True, "The message must be UTF-8 encoded.")
    res = services.op(endpoint.data_service, op, {"envelope": envelope, "soap_version": version, "action": action},
                      actor=actor, trigger="api")
    if not res.ok:
        status = CLIENT_KINDS.get(res.kind or "")
        if status:
            return fault(version, True, res.message or "The request could not be processed.", status)
        return fault(version, False, "The request could not be completed.")
    result = res.result
    try:
        status = int(result.get("status") or 200)
    except (TypeError, ValueError):
        status = 200
    if not 200 <= status <= 599:
        status = 200
    content_type = str(result.get("content_type") or "")
    if not content_type.startswith(("text/xml", "application/soap+xml")):
        content_type = CONTENT_TYPES[version]
    return Response(str(result.get("body") or ""), status=status, content_type=content_type)
