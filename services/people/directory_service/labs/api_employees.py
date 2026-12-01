"""Employee lookup XML API (operation ``api.employees_search``) on ``directory.xml``.

Request::

    <employeeSearch>
      <criteria><department>EXEC</department></criteria>
      <fields><field path="name/display"/><field path="contact/email"/></fields>
    </employeeSearch>

The body is parsed by the hardened parser in both modes (no DTD, no entities, no XInclude).
"""
from __future__ import annotations

from pathlib import Path

from lxml import etree

from ..common import OpContext, XPathFailure, compiled, elements_named, evaluate, xpath_string
from ..xmlparser import XMLRejected, load_document, parse_untrusted

DEFAULT_FIELDS = ("name/display", "title", "contact/email")
MAX_FIELDS = 20
XML_DECLARATION = '<?xml version="1.0" encoding="UTF-8"?>'

# The request schema ships with the service and is read with the hardened parser; it has no imports.
SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schemas" / "employee-search.xsd"
SCHEMA = etree.XMLSchema(load_document(SCHEMA_PATH, namespaces=True))


class ApiError(Exception):
    def __init__(self, code: str, message: str | None = None, path: str | None = None):
        super().__init__(message or code)
        self.code, self.message, self.path = code, message, path


# @region vulnerable
def vulnerable_lookup(ctx: OpContext, department: str, paths: list[str]) -> list:
    """Each requested field 'path' is evaluated as string(path) on every matching employee."""
    expr = f"/directory/employee[@listed='true' and department/@ref='{department}']"
    ctx.record(expr)
    rows = []
    for emp in elements_named(evaluate(ctx.doc, expr), "employee"):
        fields = []
        for path in paths:
            # Root cause: the client's "path" is an expression, evaluated with no field-level authorization.
            field_expr = f"string({path})"
            ctx.record(field_expr)
            try:
                fields.append((path, xpath_string(evaluate(emp, field_expr))))
            except XPathFailure:
                raise ApiError("invalid-field", path=path) from None
        rows.append((emp.get("id", ""), fields))
    return rows
# @endregion


# @region secure
EMPLOYEES_IN = compiled("/directory/employee[@listed='true' and department/@ref=$dept]")
FIELDS = {
    "name/display": compiled("string(name/display)"),
    "title": compiled("string(title)"),
    "department": compiled("string(department)"),
    "contact/email": compiled("string(contact/email)"),
    "contact/phone": compiled("string(contact/phone)"),
    "location": compiled("string(location)"),
}


def secure_validate(tree: etree._ElementTree) -> None:
    """The request must match the local XSD (no network, no imports) before anything reads it."""
    if not SCHEMA.validate(tree):
        raise ApiError("invalid-request", "The request does not match the employeeSearch schema.")


def secure_lookup(ctx: OpContext, department: str, paths: list[str]) -> list:
    """Field names are keys into an allowlist of server-owned expressions; the department is bound."""
    for path in paths:
        if path not in FIELDS:
            raise ApiError("unknown-field", path=path)   # Defence: a path is never evaluated as XPath.
    ctx.record(EMPLOYEES_IN.path)
    for path in paths:
        ctx.record(FIELDS[path].path)
    employees = [e for e in EMPLOYEES_IN(ctx.doc, dept=department) if e.get("listed") == "true"]
    return [(e.get("id", ""), [(p, str(FIELDS[p](e))) for p in paths]) for e in employees]
# @endregion


def read_request(tree: etree._ElementTree) -> tuple[str, list[str]]:
    root = tree.getroot()
    if root.tag != "employeeSearch":
        raise ApiError("invalid-request", "Expected an employeeSearch request.")
    department = (root.findtext("criteria/department") or "").strip()
    if not department:
        raise ApiError("invalid-request", "criteria/department is required.")
    fields = list(root.iterfind("fields/field"))
    if len(fields) > MAX_FIELDS:
        raise ApiError("invalid-request", f"At most {MAX_FIELDS} fields can be requested.")
    paths = [(f.get("path") or "").strip() for f in fields] or list(DEFAULT_FIELDS)
    if not all(paths):
        raise ApiError("invalid-request", "Every field needs a path.")
    return department, paths


def _xml(root: etree._Element) -> str:
    return XML_DECLARATION + etree.tostring(root, encoding="unicode")


def response_body(rows: list) -> str:
    root = etree.Element("employeeSearchResponse", count=str(len(rows)))
    for employee_id, fields in rows:
        emp = etree.SubElement(root, "employee", id=employee_id)
        for path, value in fields:
            etree.SubElement(emp, "field", path=path).text = value
    return _xml(root)


def error_body(code: str, message: str | None = None, path: str | None = None) -> str:
    root = etree.Element("error", code=code)
    if path is not None:
        root.set("path", path)
    if message:
        root.text = message
    return _xml(root)


def employees_search(ctx: OpContext) -> dict:
    try:
        try:
            raw = ctx.param("body").encode("utf-8")
        except UnicodeEncodeError:
            raise XMLRejected("The request body is not well-formed XML.") from None
        tree = parse_untrusted(raw)
        department, paths = read_request(tree)
        if ctx.mode == "secure":
            secure_validate(tree)
        lookup = vulnerable_lookup if ctx.mode == "vulnerable" else secure_lookup
        try:
            rows = lookup(ctx, department, paths)
        except XPathFailure:
            raise ApiError("invalid-request", "The search criteria could not be evaluated.") from None
    except XMLRejected as exc:
        return _bad_request(ctx, error_body("invalid-request", str(exc)))
    except ApiError as exc:
        return _bad_request(ctx, error_body(exc.code, exc.message, exc.path))
    ctx.select(*(employee_id for employee_id, _ in rows))
    return {"status": 200, "content_type": "application/xml", "body": response_body(rows)}


def _bad_request(ctx: OpContext, body: str) -> dict:
    ctx.error_kind = "bad_request"
    return {"status": 400, "content_type": "application/xml", "body": body}
