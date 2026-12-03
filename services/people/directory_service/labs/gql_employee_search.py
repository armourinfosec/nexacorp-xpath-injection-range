"""Workplace GraphQL ``employeeSearch(where: EmployeeSearchWhere!)`` (operation ``gql.employee_search``, PLAN §14,
GQL-VH-04): the colleague search of the Workplace mobile app.

``where`` takes a department, an office and an employment type (enums in the schema, so they arrive as codes) and
``or``, a list of up to five alternatives. Each alternative holds text conditions on the job title and on a skill
(``equals`` or ``contains``, case ignored, up to 32 characters); a colleague matches when any alternative does.
Listed colleagues only, at most 50, by surname. The API gateway's content rules refuse quotation marks in the
query text of this field (``screen`` in the portal's mapping).
"""
from __future__ import annotations

from functools import lru_cache

from ..common import (DEPARTMENT_CODES, OpContext, OpError, XPathFailure, by_last_name, compiled, elements_named,
                      evaluate, xml_safe)
from .gql_common import args, employee

UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
LOWER = UPPER.lower()
CASE_FOLD = str.maketrans(UPPER, LOWER)
OFFICES = {"LDN_CW": "LDN-CW", "MAN": "MAN", "TOR": "TOR"}
EMPLOYMENT = {"PERMANENT": "permanent", "CONTRACTOR": "contractor"}
FIELDS = ("title", "skill")
TESTS = ("equals", "contains")
MAX_ALTERNATIVES = 5
MAX_TEXT = 32
MAX_RESULTS = 50
FAILED = "The search could not be run."
BASE = ("/directory/employee[@listed='true' and ($department='' or department/@ref=$department)"
        " and ($office='' or location/@site=$office) and ($employment='' or @type=$employment)")


def _code(where: dict, name: str, allowed) -> str:
    value = where.get(name)
    if value is None:
        return ""
    if not isinstance(value, str) or value not in allowed:
        raise OpError("validation", f"{name} is not a valid code.")
    return allowed[value] if isinstance(allowed, dict) else value


def _text(condition, field: str) -> tuple[str, str] | None:
    """One TextCondition as (test, value): exactly one of equals and contains, case-folded like the directory."""
    if condition is None:
        return None
    if not isinstance(condition, dict):
        raise OpError("validation", f"{field} must be a text condition.")
    given = [(test, condition.get(test)) for test in TESTS if condition.get(test) is not None]
    if len(given) != 1:
        raise OpError("validation", f"Give {field} one of equals or contains.")
    test, value = given[0]
    if isinstance(value, bool) or not isinstance(value, (str, int, float)) or not str(value):
        raise OpError("validation", f"{field}.{test} must be a non-empty string.")
    value = str(value)
    if len(value) > MAX_TEXT:
        raise OpError("validation", f"Text conditions are limited to {MAX_TEXT} characters.")
    if not xml_safe(value):
        raise OpError("validation", f"{field}.{test} contains characters that are not allowed.")
    # Text conditions ignore case: the value is folded here and the directory's text by translate().
    return test, value.translate(CASE_FOLD)


def _where(ctx: OpContext) -> tuple[dict, list[list[tuple[str, str, str]]]]:
    where = args(ctx).get("where")
    if not isinstance(where, dict):
        raise OpError("validation", "where must be an object.")
    codes = {"department": _code(where, "department", DEPARTMENT_CODES),
             "office": _code(where, "office", OFFICES),
             "employment": _code(where, "employment", EMPLOYMENT)}
    alternatives = where.get("or")
    if alternatives is None:
        alternatives = []
    if not isinstance(alternatives, list) or len(alternatives) > MAX_ALTERNATIVES:
        raise OpError("validation", f"or holds at most {MAX_ALTERNATIVES} alternatives.")
    parsed = []
    for alternative in alternatives:
        if not isinstance(alternative, dict):
            raise OpError("validation", "Each alternative must be an object.")
        conditions = [(field, *text) for field in FIELDS if (text := _text(alternative.get(field), field))]
        if not conditions:
            raise OpError("validation", "Each alternative needs a title or a skill condition.")
        parsed.append(conditions)
    return codes, parsed


def _subject(field: str) -> str:
    return f"translate({'title' if field == 'title' else '.'},'{UPPER}','{LOWER}')"


def _condition(field: str, test: str, operand: str) -> str:
    subject = _subject(field)
    check = f"contains({subject},{operand})" if test == "contains" else f"{subject}={operand}"
    return check if field == "title" else f"skills/skill[{check}]"


def _expression(alternatives: list, operand) -> tuple[str, dict]:
    """The search expression: the fixed base, then each alternative's conditions. ``operand(n, field, test, value)``
    returns the operand written for a condition and the variables it binds."""
    variables, groups = {}, []
    for alternative in alternatives:
        parts = []
        for field, test, value in alternative:
            text, bound = operand(len(variables), field, test, value)
            variables.update(bound)
            parts.append(_condition(field, test, text))
        groups.append("(" + " and ".join(parts) + ")")
    expr = BASE + (" and (" + " or ".join(groups) + ")" if groups else "") + "]"
    return expr, variables


# @region vulnerable
def vulnerable_operand(n: int, field: str, test: str, value: str) -> tuple[str, dict]:
    """Every condition is bound as a variable, except one branch that was written before the others."""
    if field == "title" and test == "contains":
        # Root cause: the job-title "contains" value is pasted into the expression as a quoted literal. The gateway's
        # quote rule only reads the query text, so variables and GraphQL string escapes deliver quotes anyway.
        return f"'{value}'", {}
    return f"$v{n}", {f"v{n}": value}


def vulnerable_search(ctx: OpContext, codes: dict, alternatives: list) -> list:
    expr, variables = _expression(alternatives, vulnerable_operand)
    ctx.record(expr)
    return elements_named(evaluate(ctx.doc, expr, **codes, **variables), "employee")
# @endregion


# @region secure
def secure_operand(n: int, field: str, test: str, value: str) -> tuple[str, dict]:
    """Defence: every condition, whatever its field or test, reaches the expression only as a bound variable."""
    return f"$v{n}", {f"v{n}": value}


@lru_cache(maxsize=64)
def search_expression(expr: str):
    """One compiled expression per shape of the search (how many alternatives, which fields and tests): the shapes
    are built from the fixed fragments above only."""
    return compiled(expr)


def secure_search(ctx: OpContext, codes: dict, alternatives: list) -> list:
    expr, variables = _expression(alternatives, secure_operand)
    ctx.record(expr)
    found = elements_named(search_expression(expr)(ctx.doc, **codes, **variables), "employee")
    # Defence in depth: unlisted records are dropped in code as well.
    return [e for e in found if e.get("listed") == "true"]
# @endregion


def employee_search(ctx: OpContext) -> dict:
    codes, alternatives = _where(ctx)
    try:
        found = (vulnerable_search if ctx.mode == "vulnerable" else secure_search)(ctx, codes, alternatives)
    except XPathFailure:
        raise OpError("query_error", FAILED) from None
    found = sorted(found, key=by_last_name)[:MAX_RESULTS]
    ctx.select(*(e.get("id", "") for e in found))
    return {"data": [employee(e) for e in found]}
