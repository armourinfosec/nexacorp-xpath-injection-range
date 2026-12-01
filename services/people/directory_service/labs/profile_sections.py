"""Employee profile tabs (operation ``profile.section``) on the HR export ``directory.xml``."""
from __future__ import annotations

from lxml import etree

from ..common import (EMPLOYEE_ID, STRING_VALUE, OpContext, OpError, XPathFailure, compiled, evaluate,
                      xpath_string)

NOT_AVAILABLE = "This section isn't available."


# @region vulnerable
def vulnerable_section(ctx: OpContext, employee_id: str, section: str):
    """A tab is 'the children of the element with the same name'."""
    # Root cause: `section` becomes a location-path step, so `*`, `@*` and `|` are all accepted.
    expr = f"/directory/employee[@id='{employee_id}']/{section}/*"
    ctx.record(expr)
    return evaluate(ctx.doc, expr)
# @endregion


# @region secure
SECTIONS = {
    "contact": compiled("/directory/employee[@id=$id]/contact/*"),
    "employment": compiled("/directory/employee[@id=$id]/employment/*"),
    "skills": compiled("/directory/employee[@id=$id]/skills/*"),
}


def secure_section(ctx: OpContext, employee_id: str, section: str):
    """Each tab maps to a server-owned expression; the employee id is bound."""
    query = SECTIONS.get(section)
    if query is None:
        return []      # Defence: anything that is not a tab (compensation, hr-record...) has no expression.
    ctx.record(query.path)
    return query(ctx.doc, id=employee_id)
# @endregion


def to_rows(result) -> list[dict]:
    """One row per node: elements by name, attributes by attribute name, other values as 'value'."""
    if not isinstance(result, list):
        return [{"label": "value", "value": xpath_string(result)}]
    rows = []
    for item in result:
        if isinstance(item, etree._Comment):
            rows.append({"label": "comment", "value": " ".join((item.text or "").split())})
        elif isinstance(item, etree._Element):
            if isinstance(item.tag, str):
                rows.append({"label": etree.QName(item).localname, "value": str(STRING_VALUE(item))})
        elif isinstance(item, tuple):                       # namespace node
            rows.append({"label": "namespace", "value": str(item[1])})
        elif getattr(item, "is_attribute", False):
            rows.append({"label": etree.QName(item.attrname).localname, "value": str(item)})
        elif getattr(item, "is_text", False) or getattr(item, "is_tail", False):
            text = " ".join(str(item).split())
            if text:
                rows.append({"label": "text", "value": text})
        else:
            rows.append({"label": "value", "value": str(item)})
    return rows


def section(ctx: OpContext) -> dict:
    employee_id, name = ctx.param("employee_id"), ctx.param("section")
    if not EMPLOYEE_ID.fullmatch(employee_id) or not name:
        raise OpError("not_found", NOT_AVAILABLE)
    read = vulnerable_section if ctx.mode == "vulnerable" else secure_section
    try:
        rows = to_rows(read(ctx, employee_id, name))
    except XPathFailure:
        raise OpError("not_found", NOT_AVAILABLE) from None
    if not rows:
        raise OpError("not_found", NOT_AVAILABLE)
    ctx.select(employee_id)
    return {"rows": rows}
