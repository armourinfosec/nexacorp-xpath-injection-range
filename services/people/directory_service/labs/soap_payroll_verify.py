"""HRDirectory ``VerifyEmployee`` (operation ``soap.hr_verify_employee``) and ``GetPayslip`` (operation
``soap.hr_get_payslip``): the payroll provider checks an employee's identity, then fetches payslips with the
employee's payroll PIN.

The current SOAPAction is ``urn:nexacorp:hr:2023#VerifyEmployee``. The 2019 action
``http://hr.nexacorp.example/2019/VerifyEmployee`` is still routed for the payroll migration; the WSDL lists it as
deprecated. The SOAPAction, not the Body, chooses the handler."""
from __future__ import annotations

import hmac
import re

from ..common import EMPLOYEE_ID, OpContext, XPathFailure, compiled, evaluate, text_of, xpath_boolean
from .soap_common import HR_LEGACY_NS, HR_NS, SoapFault, handle, response

LEGACY_ACTION = "http://hr.nexacorp.example/2019/VerifyEmployee"
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
PERIOD = re.compile(r"[0-9]{4}-[0-9]{2}")
RATE_LIMITED = "Too many attempts. Try again in a few minutes."


def verify_2023(ctx: OpContext, req) -> bool:
    """The current handler: both fields are validated, then bound."""
    employee_id, dob = req.field("employeeId").strip(), req.field("dateOfBirth").strip()
    if not EMPLOYEE_ID.fullmatch(employee_id) or not DATE.fullmatch(dob):
        raise SoapFault("Client", "employeeId is E and four digits; dateOfBirth is YYYY-MM-DD.", "validation")
    ctx.record(VERIFY.path)
    return bool(VERIFY(ctx.doc, id=employee_id, dob=dob))


# @region vulnerable
def vulnerable_handler(action: str):
    """Root cause: the 2019 SOAPAction still reaches the 2019 handler, which was never given the 2023 checks."""
    return verify_2019 if action == LEGACY_ACTION else verify_2023


def verify_2019(ctx: OpContext, req) -> bool:
    expr = (f"boolean(/directory/employee[@id='{req.field('employeeId')}'"
            f" and personal/date-of-birth='{req.field('dateOfBirth')}'])")
    ctx.record(expr)
    return xpath_boolean(evaluate(ctx.doc, expr))
# @endregion


# @region secure
VERIFY = compiled("boolean(/directory/employee[@id=$id and personal/date-of-birth=$dob])")


def secure_handler(action: str):
    """Defence: every action that is still routed runs the validated handler, so the values reach the
    expression only as the bound $id and $dob."""
    return verify_2023
# @endregion


def _verify(ctx: OpContext, req) -> dict:
    req.expect("VerifyEmployee", (HR_NS, HR_LEGACY_NS))
    handler = (vulnerable_handler if ctx.mode == "vulnerable" else secure_handler)(req.action)
    try:
        verified = handler(ctx, req)
    except XPathFailure:
        raise SoapFault("Server", "The verification could not be completed.", "query_error") from None
    return response(req, {"verified": "true" if verified else "false"})


def verify_employee(ctx: OpContext) -> dict:
    return handle(ctx, _verify)


# ------------------------------------------------------------------------------ payslips (always safe)
PAYROLL_OF = compiled("/directory/employee[@id=$id]/payroll")
PAYSLIP = compiled("/directory/payslips/payslip[@id=$id]")
EMPLOYEE = compiled("/directory/employee[@id=$id]")


def _payslip(ctx: OpContext, req) -> dict:
    req.expect("GetPayslip")
    employee_id, period, pin = (req.field(n).strip() for n in ("employeeId", "period", "payrollPin"))
    if not EMPLOYEE_ID.fullmatch(employee_id) or not PERIOD.fullmatch(period) or not pin or len(pin) > 32:
        raise SoapFault("Client", "Send employeeId, period (YYYY-MM) and payrollPin.", "validation")
    if not ctx.store.limiter.allow(ctx.lab.lab_id):
        raise SoapFault("Client", RATE_LIMITED, "rate_limited")
    ctx.record(PAYROLL_OF.path)
    payroll = next(iter(PAYROLL_OF(ctx.doc, id=employee_id)), None)
    stored = payroll.get("pin", "") if payroll is not None else ""
    if not stored or not hmac.compare_digest(stored.encode(), pin.encode()):
        raise SoapFault("Client", "The payroll PIN is not valid for this employee.", "invalid_code")
    slip_id = f"PS-{employee_id}-{period}"
    ctx.record(PAYSLIP.path)
    slip = next(iter(PAYSLIP(ctx.doc, id=slip_id)), None)
    if slip is None:
        raise SoapFault("Client", "There is no payslip for that period.", "not_found")
    employee = next(iter(EMPLOYEE(ctx.doc, id=employee_id)), None)
    ctx.select(slip_id)
    ctx.event = {"type": "document.released", "object": slip_id}
    slips = slip.getparent()
    return response(req, {"payslip": {
        "id": slip_id, "employeeId": employee_id, "employeeName": text_of(employee, "name/display"),
        "title": text_of(employee, "title"), "period": period, "paid": slips.get("paid", ""),
        "currency": "GBP", "gross": text_of(slip, "gross"), "incomeTax": text_of(slip, "income-tax"),
        "nationalInsurance": text_of(slip, "national-insurance"), "pension": text_of(slip, "pension"),
        "net": text_of(slip, "net")}})


def get_payslip(ctx: OpContext) -> dict:
    return handle(ctx, _payslip)
