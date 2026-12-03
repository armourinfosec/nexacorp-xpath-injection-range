"""Team exports and payroll export batches (PLAN §14, REST-INS-04), for managers only.

- ``GET /api/v2/exports/team?fields=`` (operation ``rest.team_export``): the manager's active team as rows, with the
  columns named in ``fields``: the documented column names, or HR export schema paths for custom columns.
- ``GET /api/v2/exports/{batch}/status?approver=`` (operation ``rest.export_status``): whether the approver has
  signed a payroll export batch (``ready``) or not yet (``pending``).
- ``POST /api/v2/exports/{batch}/release`` (operation ``rest.export_release``): the approver's PIN releases a queued
  batch and returns its download key.

The export reads a copy of the directory without the approvals and the vault; the status check reads a copy without
the vault. The vault is read by the release only, in Python.
"""
from __future__ import annotations

import copy
import hmac
import re
from datetime import datetime, timedelta, timezone

from lxml import etree

from ..common import EMPLOYEE_ID, OpContext, OpError, XPathFailure, compiled, elements_named, evaluate
from .rest_common import BadBody, error, json_body, reply

BATCH = re.compile(r"PB-[0-9]{4}-[0-9]{2}-[A-Z0-9]{3}")
MAX_FIELDS = 10
DEFAULT_FIELDS = ("name", "title", "email", "extension")
RATE_LIMITED = "Too many release attempts. Try again in a few minutes."
MANAGERS_ONLY = "Team exports are available to people managers."

# Column name -> path from the employee record.
COLUMNS = {
    "name": "name/display",
    "title": "title",
    "department": "department",
    "site": "location/@site",
    "email": "contact/email",
    "extension": "contact/extension",
    "start": "employment/start-date",
}
# HR export schema paths accepted as custom columns.
SCHEMA_PATHS = ("contact/phone", "contact/email", "contact/extension", "department/@ref", "location",
                "employment/grade", "employment/contract", "employment/fte", "employment/start-date", "title")
COLUMN_READERS = {key: compiled(f"string({path})") for key, path in
                  [*COLUMNS.items(), *((p, p) for p in SCHEMA_PATHS)]}
TEAM = compiled("/directory/employee[manager/@ref=$me and @status='active']")
BATCHES = compiled("/directory/payroll/batch")
APPROVALS = compiled("/directory/approvals/approval")
VAULT = compiled("/directory/vault/key")


def _view(ctx: OpContext, *leave_out: str) -> etree._ElementTree:
    """A copy of the lab's directory without the named top-level sections."""
    root = copy.deepcopy(ctx.doc.getroot())
    for name in leave_out:
        for node in root.findall(name):
            root.remove(node)
    return etree.ElementTree(root)


def _manager(ctx: OpContext) -> str | None:
    if "manager" not in ctx.actor_roles:
        return None
    employee = str((ctx.actor or {}).get("employee") or "")
    return employee if EMPLOYEE_ID.fullmatch(employee) else None


def _fields(ctx: OpContext) -> list[str]:
    raw = ctx.param("fields")
    fields = [f.strip() for f in raw.split(",") if f.strip()] if raw.strip() else list(DEFAULT_FIELDS)
    if len(fields) > MAX_FIELDS:
        raise OpError("validation", f"An export has at most {MAX_FIELDS} columns.")
    return fields


# @region vulnerable
def vulnerable_cell(ctx: OpContext, member: etree._Element, field: str) -> str:
    """Root cause: a column that is not one of the documented names is taken to be an HR export schema path and is
    placed in the expression as it was sent."""
    path = COLUMNS.get(field, field)
    expr = f"string({path})"
    ctx.record(expr)
    return str(evaluate(member, expr))


def vulnerable_signed(ctx: OpContext, view: etree._ElementTree, batch: str, approver: str) -> bool:
    """Root cause: the approver is placed in the predicate as text."""
    expr = f"/directory/approvals/approval[@batch='{batch}' and @approver='{approver}' and @signed='true']"
    ctx.record(expr)
    return bool(elements_named(evaluate(view, expr), "approval"))
# @endregion


# @region secure
SIGNED = compiled("/directory/approvals/approval[@batch=$batch and @approver=$approver and @signed='true']")


def secure_cell(ctx: OpContext, member: etree._Element, field: str) -> str:
    """Defence: a column is a documented name or one of the listed schema paths, each read by its own compiled
    expression; anything else is refused."""
    reader = COLUMN_READERS.get(field)
    if reader is None:
        raise OpError("validation", f"Unknown column '{field[:40]}'. Use the column names or the HR export schema "
                                    "paths listed on the Team exports page.")
    ctx.record(reader.path)
    return str(reader(member))


def secure_signed(ctx: OpContext, view: etree._ElementTree, batch: str, approver: str) -> bool:
    """Defence: the approver is an employee id, and it reaches a compiled expression only as $approver."""
    if not EMPLOYEE_ID.fullmatch(approver):
        raise OpError("validation", "The approver is an employee id such as E1003.")
    ctx.record(SIGNED.path)
    return bool(SIGNED(view, batch=batch, approver=approver))
# @endregion


def team_export(ctx: OpContext) -> dict:
    me = _manager(ctx)
    if me is None:
        return error(ctx, 403, "forbidden", MANAGERS_ONLY, "forbidden")
    try:
        fields = _fields(ctx)
    except OpError as exc:
        return error(ctx, 400, "invalid_fields", exc.message, "validation")
    view = _view(ctx, "approvals", "vault")
    ctx.record(TEAM.path)
    members = TEAM(view, me=me)
    cell = vulnerable_cell if ctx.mode == "vulnerable" else secure_cell
    rows = []
    try:
        for member in members:
            row = {"id": member.get("id", "")}
            for field in fields:
                row[field] = cell(ctx, member, field)
            rows.append(row)
    except OpError as exc:
        return error(ctx, 400, "invalid_fields", exc.message, "validation")
    except XPathFailure:
        return error(ctx, 400, "invalid_fields", "A column could not be exported.", "query_error")
    ctx.select(*(r["id"] for r in rows))
    return reply({"manager": me, "columns": ["id", *fields], "rows": rows, "count": len(rows)})


def _batch(ctx: OpContext) -> tuple[str, etree._Element | None, dict | None]:
    batch_id = ctx.param("batch").strip()
    if not BATCH.fullmatch(batch_id):
        return batch_id, None, error(ctx, 400, "invalid_batch", "Batch ids look like PB-2026-10-A84.", "validation")
    ctx.record(BATCHES.path)
    batch = next((b for b in BATCHES(ctx.doc) if b.get("id") == batch_id), None)
    if batch is None:
        return batch_id, None, error(ctx, 404, "not_found", "There is no export batch with that id.", "not_found")
    return batch_id, batch, None


def export_status(ctx: OpContext) -> dict:
    if _manager(ctx) is None:
        return error(ctx, 403, "forbidden", MANAGERS_ONLY, "forbidden")
    batch_id, batch, failed = _batch(ctx)
    if failed:
        return failed
    approver = ctx.param("approver").strip()
    if not approver:
        return error(ctx, 400, "invalid_request", "Name the approver (an employee id).", "validation")
    view = _view(ctx, "vault")
    try:
        signed = (vulnerable_signed if ctx.mode == "vulnerable" else secure_signed)(ctx, view, batch_id, approver)
    except OpError as exc:
        return error(ctx, 400, "invalid_approver", exc.message, "validation")
    except XPathFailure:
        ctx.error_kind = "query_error"
        signed = False
    ctx.select(batch_id)
    return reply({"batch": batch_id, "period": batch.get("period", ""), "approver": approver,
                  "status": "ready" if signed else "pending"})


def export_release(ctx: OpContext) -> dict:
    if _manager(ctx) is None:
        return error(ctx, 403, "forbidden", MANAGERS_ONLY, "forbidden")
    batch_id, batch, failed = _batch(ctx)
    if failed:
        return failed
    try:
        body = json_body(ctx)
    except BadBody as exc:
        return error(ctx, 400, "invalid_request", str(exc))
    approver, pin = (str(body.get(k) or "").strip() for k in ("approver", "pin"))
    if not approver or not pin:
        return error(ctx, 400, "invalid_request", "Send the approver and the approver's PIN.", "validation")
    if batch.get("status") != "queued":
        return error(ctx, 409, "already_released", "That batch has already been released.", "validation")
    if not ctx.store.limiter.allow(ctx.lab.lab_id):
        return error(ctx, 429, "rate_limited", RATE_LIMITED, "rate_limited")
    ctx.record(APPROVALS.path)
    approval = next((a for a in APPROVALS(ctx.doc) if a.get("batch") == batch_id), None)
    stored = (approval.get("pin") or "") if approval is not None else ""
    if (approval is None or approval.get("approver") != approver or not stored
            or not hmac.compare_digest(stored.encode(), pin.encode())):
        return error(ctx, 403, "invalid_pin", "The approver and PIN don't release this batch.", "invalid_code")
    ctx.record(VAULT.path)
    key = next((k.get("value") or "" for k in VAULT(ctx.doc) if k.get("batch") == batch_id), "")
    if not key:
        return error(ctx, 409, "not_ready", "The batch has no download key yet.", "validation")
    ctx.select(batch_id)
    expires = (datetime.now(timezone.utc) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return reply({"batch": batch_id, "period": batch.get("period", ""), "status": "released",
                  "download": {"file": f"{batch_id}.csv", "key": key, "expires": expires}})
