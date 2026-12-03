"""Shared pieces of the Workplace GraphQL operations.

The portal resolves each mapped field by calling one operation with ``params = {"args": {...}, "parent": {...}}``:
the field's arguments and the object its parent field returned, both as JSON objects. The operation answers
``{"data": <the field's value>}``, shaped like the schema type (camelCase keys); an OpError becomes a GraphQL
error on the field, with ``extensions.code`` set to the error kind in upper case.
"""
from __future__ import annotations

from lxml import etree

from ..common import OpContext, OpError, text_of


def args(ctx: OpContext) -> dict:
    value = ctx.params.get("args")
    return value if isinstance(value, dict) else {}


def parent(ctx: OpContext) -> dict:
    value = ctx.params.get("parent")
    return value if isinstance(value, dict) else {}


def text_arg(values: dict, name: str, max_chars: int = 200) -> str:
    """A string argument (null reads as empty). Numbers are accepted as their text; lists and objects are not."""
    value = values.get(name)
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise OpError("validation", f"{name} must be a string.")
    value = str(value)
    if len(value) > max_chars:
        raise OpError("validation", f"{name} is too long.")
    return value


def employee(emp: etree._Element) -> dict:
    """The schema's Employee type."""
    department = emp.find("department")
    location = emp.find("location")
    return {
        "id": emp.get("id", ""),
        "displayName": text_of(emp, "name/display"),
        "title": text_of(emp, "title"),
        "department": text_of(emp, "department"),
        "departmentCode": department.get("ref", "") if department is not None else "",
        "location": text_of(emp, "location"),
        "site": location.get("site", "") if location is not None else "",
        "email": text_of(emp, "contact/email"),
        "phone": text_of(emp, "contact/phone"),
        "extension": text_of(emp, "contact/extension"),
    }
