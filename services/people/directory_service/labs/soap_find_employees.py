"""HRDirectory ``FindEmployees`` (operation ``soap.hr_find_employees``): the SOAP service the badge system and the
payroll provider use to look colleagues up by department and name. SOAPAction
``urn:nexacorp:hr:2023#FindEmployees``."""
from __future__ import annotations

from ..common import (DEPARTMENT_CODES, OpContext, XPathFailure, by_last_name, compiled, elements_named, evaluate,
                      text_of)
from .soap_common import SoapFault, handle, response

MAX_RESULTS = 100
MAX_FIELD_CHARS = 120


# @region vulnerable
def vulnerable_find(ctx: OpContext, department: str, name: str) -> list:
    """Root cause: both request fields are pasted into the predicate that also enforces @listed."""
    expr = (f"/directory/employee[@listed='true' and department/@ref='{department}'"
            f" and contains(name/display,'{name}')]")
    ctx.record(expr)
    return elements_named(evaluate(ctx.doc, expr), "employee")
# @endregion


# @region secure
FIND = compiled("/directory/employee[@listed='true' and department/@ref=$d and contains(name/display, $n)]")


def secure_find(ctx: OpContext, department: str, name: str) -> list:
    """Defence: the department must be a known code, and both values reach the expression only as $d and $n."""
    if department not in DEPARTMENT_CODES:
        raise SoapFault("Client", "departmentCode is not a known department code.", "validation")
    ctx.record(FIND.path)
    return [e for e in FIND(ctx.doc, d=department, n=name) if e.get("listed") == "true"]
# @endregion


def _employee(emp) -> tuple:
    location = emp.find("location")
    return ("employee", {"id": emp.get("id", "")}, {
        "name": text_of(emp, "name/display"), "title": text_of(emp, "title"),
        "department": text_of(emp, "department"), "site": location.get("site", "") if location is not None else "",
        "email": text_of(emp, "contact/email"), "phone": text_of(emp, "contact/phone")})


def _find(ctx: OpContext, req) -> dict:
    req.expect("FindEmployees")
    department, name = req.field("departmentCode").strip(), req.field("nameContains")
    if len(department) > MAX_FIELD_CHARS or len(name) > MAX_FIELD_CHARS:
        raise SoapFault("Client", "A request field is too long.", "validation")
    try:
        found = (vulnerable_find if ctx.mode == "vulnerable" else secure_find)(ctx, department, name)
    except XPathFailure:
        raise SoapFault("Server", "The directory search could not be completed.", "query_error") from None
    found = sorted(found, key=by_last_name)[:MAX_RESULTS]
    ctx.select(*(e.get("id", "") for e in found))
    return response(req, {"count": len(found), "employees": [_employee(e) for e in found]})


def find_employees(ctx: OpContext) -> dict:
    return handle(ctx, _find)
