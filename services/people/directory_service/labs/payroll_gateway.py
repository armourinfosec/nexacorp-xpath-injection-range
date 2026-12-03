"""Shared pieces of the PayrollGateway SOAP service (PLAN §14): pay-run totals, starter imports and supervisor
pay-run exports for the payroll bureau.

PayrollGateway speaks SOAP 1.2 only (``application/soap+xml`` with the ``action`` parameter); its operations are in
``urn:nexacorp:payroll:2024`` and its responses and fault details use the ``pg`` prefix. The portal relays the
envelope as text, and it is parsed here with the service's hardened parser (soap_common.Request).
"""
from __future__ import annotations

import re

from lxml import etree

from ..common import OpContext
from .soap_common import Request, SoapFault, handle, response

PAYROLL_NS = "urn:nexacorp:payroll:2024"
DIAGNOSTICS_NS = "urn:nexacorp:payroll:diagnostics:2024"
STARTERS_NS = "urn:nexacorp:payroll:starters:2024"
PERIOD = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])")          # always used with fullmatch()
SOAP12_ONLY = "PayrollGateway accepts SOAP 1.2 messages only (application/soap+xml)."


class PayrollFault(SoapFault):
    """A PayrollGateway fault: its detail elements are in the payroll namespace."""

    namespace = PAYROLL_NS
    prefix = "pg"


def header_element(req: Request, namespace: str, name: str) -> etree._Element | None:
    if req.header is None:
        return None
    return req.header.find(f"{{{namespace}}}{name}")


def reply(req: Request, values: dict) -> dict:
    return response(req, values, PAYROLL_NS, prefix="pg")


def operation(ctx: OpContext, name: str, run) -> dict:
    """Parse the envelope, insist on SOAP 1.2 and on the ``name`` operation, then ``run(ctx, req)``."""
    def checked(ctx_: OpContext, req: Request) -> dict:
        if req.version != "1.2":
            raise PayrollFault("VersionMismatch", SOAP12_ONLY)
        if req.name != name or req.namespace != PAYROLL_NS:
            raise PayrollFault("Client", f"The Body does not contain a {name} request.")
        return run(ctx_, req)
    return handle(ctx, checked)
