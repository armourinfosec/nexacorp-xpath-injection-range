"""Shared pieces of the operations: the operation context, XPath helpers and record renderers.

XPath discipline for the whole service: XPath 1.0 as implemented by libxml2, evaluated with
``regexp=False`` (no EXSLT functions), no extension functions and no namespace map.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from lxml import etree

# The 14 business units of the organisation chart (reference data for department fields).
DEPARTMENT_CODES = ("EXEC", "FIN", "BI", "OPS", "SDM", "NOC", "TECH", "ENG", "SEC", "HR", "SALES", "CS",
                    "LEGAL", "MKT")
EMPLOYEE_ID = re.compile(r"E[0-9]{4}")          # always used with fullmatch()
MAX_PARAM_CHARS = 512


class OpError(Exception):
    """A business error returned to the caller as ``{"ok": false, "error": {...}}``."""

    def __init__(self, kind: str, message: str, detail: str | None = None):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.detail = detail


@dataclass
class OpContext:
    """One operation call: the lab it runs on, its mode, the caller and what it evaluated."""

    store: object
    lab: object
    mode: str
    actor: dict | None
    params: dict
    expressions: list[str] = field(default_factory=list)
    selected: list[str] = field(default_factory=list)
    event: dict | None = None
    error_kind: str | None = None

    @property
    def doc(self) -> etree._ElementTree:
        return self.lab.tree

    def param(self, name: str) -> str:
        value = self.params.get(name, "")
        return "" if value is None else str(value)

    def record(self, expression: str) -> None:
        """Remember an expression for the query log (meta.expression)."""
        if expression not in self.expressions:
            self.expressions.append(expression)

    def select(self, *ids: str) -> None:
        for i in ids:
            if i and i not in self.selected:
                self.selected.append(i)

    @property
    def actor_id(self) -> str:
        return str((self.actor or {}).get("id") or "")

    @property
    def actor_roles(self) -> list[str]:
        roles = (self.actor or {}).get("roles") or []
        return [str(r) for r in roles] if isinstance(roles, list) else []


# ------------------------------------------------------------------------------------------ XPath
def compiled(expression: str) -> etree.XPath:
    """A server-owned expression, compiled once; values reach it only as ``$variables``."""
    return etree.XPath(expression, regexp=False)


def evaluate(context, expression: str, **variables):
    """Evaluate an expression string against a document or an element (XPath 1.0, no EXSLT), with any
    ``$variables`` bound to the values given."""
    if isinstance(context, etree._ElementTree):
        return etree.XPathDocumentEvaluator(context, regexp=False)(expression, **variables)
    return etree.XPathElementEvaluator(context, regexp=False)(expression, **variables)


XPathFailure = etree.XPathError

STRING_VALUE = compiled("normalize-space(.)")
STRING_OF_NODE = compiled("string(.)")


def xpath_string(value) -> str:
    """Render any XPath result as the XPath 1.0 string() function would."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            return "Infinity" if value > 0 else "-Infinity"
        return str(int(value)) if value == int(value) else repr(value)
    if isinstance(value, list):
        if not value:
            return ""
        first = value[0]
        if isinstance(first, etree._Element):
            return str(STRING_OF_NODE(first))
        if isinstance(first, tuple):           # namespace node
            return str(first[1])
        return str(first)
    return str(value)


def xpath_boolean(value) -> bool:
    if isinstance(value, float):
        return not math.isnan(value) and value != 0
    if isinstance(value, (list, str)):
        return len(value) > 0
    return bool(value)


def elements_named(result, tag: str) -> list[etree._Element]:
    """The elements called ``tag`` in a node-set result (anything else is not a record)."""
    if not isinstance(result, list):
        return []
    return [n for n in result if isinstance(n, etree._Element) and n.tag == tag]


def text_of(node: etree._Element | None, path: str, default: str = "") -> str:
    if node is None:
        return default
    value = node.findtext(path)
    return default if value is None else value.strip()


# ------------------------------------------------------------------------------------------ records
def employee_row(emp: etree._Element) -> dict:
    """The directory card of an employee (the fields every list page shows)."""
    department = emp.find("department")
    location = emp.find("location")
    return {
        "id": emp.get("id", ""),
        "display": text_of(emp, "name/display"),
        "title": text_of(emp, "title"),
        "department": text_of(emp, "department"),
        "department_code": department.get("ref", "") if department is not None else "",
        "site": location.get("site", "") if location is not None else "",
        "location": text_of(emp, "location"),
        "extension": text_of(emp, "contact/extension"),
        "email": text_of(emp, "contact/email"),
        "phone": text_of(emp, "contact/phone"),
    }


def by_last_name(emp: etree._Element) -> tuple:
    return (text_of(emp, "name/last").casefold(), text_of(emp, "name/first").casefold(), emp.get("id", ""))


def by_display_name(emp: etree._Element) -> tuple:
    return (text_of(emp, "name/display").casefold(), emp.get("id", ""))


def xml_safe(value: str) -> bool:
    """True when ``value`` can be stored as XML text (no control characters or lone surrogates)."""
    for ch in value:
        o = ord(ch)
        if o < 0x20 and ch not in "\t\n\r":
            return False
        if 0xD800 <= o <= 0xDFFF or o in (0xFFFE, 0xFFFF):
            return False
    return True
