"""Support: the internal service desk queue and ticket pages."""
from __future__ import annotations

from flask import Blueprint, abort, render_template, request

from .. import auth, services
from . import as_list

bp = Blueprint("support", __name__)

STATUSES = [("", "All open work"), ("open", "Open"), ("pending", "Pending"), ("resolved", "Resolved"),
            ("closed", "Closed"), ("all", "Everything")]


@bp.get("/support")
@auth.employee_required
def queue():
    status = request.args.get("status", "")
    status = status if status in dict(STATUSES) else ""
    result = services.data("crm", "tickets", {})
    tickets = [t for t in as_list(result.get("tickets")) if isinstance(t, dict)]
    if status == "":
        shown = [t for t in tickets if str(t.get("status", "")).lower() in ("open", "pending")]
    elif status == "all":
        shown = tickets
    else:
        shown = [t for t in tickets if str(t.get("status", "")).lower() == status]
    shown.sort(key=lambda t: str(t.get("created", "")), reverse=True)
    counts = {s: sum(1 for t in tickets if str(t.get("status", "")).lower() == s)
              for s in ("open", "pending", "resolved", "closed")}
    return render_template("support/queue.html", tickets=shown, status=status, statuses=STATUSES, counts=counts)


@bp.get('/support/<re("[A-Z]{2,5}-[0-9]{1,8}"):ticket_id>')
@auth.employee_required
def ticket(ticket_id: str):
    try:
        result = services.data("crm", "ticket", {"id": ticket_id})
    except services.ServiceError as exc:
        if exc.kind in ("not_found", "validation", "forbidden"):
            abort(404)
        raise
    found = result.get("ticket")
    if not isinstance(found, dict):
        abort(404)
    return render_template("support/ticket.html", ticket=found)
