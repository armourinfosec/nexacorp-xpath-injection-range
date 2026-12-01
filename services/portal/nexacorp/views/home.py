"""Home: the dashboard and company announcements."""
from __future__ import annotations

from flask import Blueprint, redirect, render_template, url_for

from .. import auth, services
from ..presentation import humanise
from . import as_list, dicts, error_text

bp = Blueprint("home", __name__)

# Preferred key performance indicators: (service, key, label).
KPIS = [
    ("people", "employees", "Colleagues"),
    ("crm", "customers", "Customer accounts"),
    ("crm", "active_projects", "Active projects"),
    ("crm", "open_tickets", "Open service tickets"),
    ("intranet", "documents", "Registered documents"),
    ("people", "departments", "Departments"),
]

TASKS = [
    ("Complete the Information Security awareness module", "Due 15 Dec", "amber"),
    ("Submit your November expense claims", "Due 5 Dec", "blue"),
    ("Confirm holiday cover for 24 to 31 December", "Due 12 Dec", "blue"),
    ("Review Q4 objectives with your line manager", "Due 19 Dec", "grey"),
]


def _kpis(stats: dict) -> list[tuple[str, object]]:
    cards = []
    used = set()
    for service, key, label in KPIS:
        value = (stats.get(service) or {}).get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            cards.append((label, value))
            used.add((service, key))
    for service in ("people", "crm", "intranet"):
        for key, value in (stats.get(service) or {}).items():
            if len(cards) >= 6:
                break
            if (service, key) in used or isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            cards.append((humanise(key), value))
    return cards[:6]


@bp.get("/")
def index():
    actor = auth.current_actor()
    if actor and actor.get("kind") == "customer":
        return redirect(url_for("account.home"))
    if actor:
        return redirect(url_for("home.dashboard"))
    return redirect(url_for("auth.login"))


@bp.get("/dashboard")
@auth.employee_required
def dashboard():
    stats = {svc: services.try_data(svc, "stats") or {} for svc in ("people", "crm", "intranet")}
    stats = {k: v if isinstance(v, dict) else {} for k, v in stats.items()}
    announcements = services.try_data("intranet", "announcements", {"limit": 5})
    documents = services.try_data("intranet", "documents_list",
                                  {"type": "", "page": 1, "clearance": auth.clearance()})
    recent = None
    if isinstance(documents, dict):
        recent = sorted(dicts(documents.get("documents")), key=lambda d: str(d.get("updated", "")),
                        reverse=True)[:5]

    searches, widget_error = None, None
    try:
        res = services.op("people", "searches.run_for_owner", {}, trigger="dashboard", inputs={})
        if res.ok:
            searches = dicts(res.result.get("searches"))
        else:
            widget_error = error_text(res, "Your saved searches couldn't be run just now.")
    except services.ServiceUnavailable:
        widget_error = "Your saved searches are temporarily unavailable."

    return render_template(
        "dashboard.html", kpis=_kpis(stats), tasks=TASKS,
        announcements=None if announcements is None else as_list(announcements.get("announcements"))[:5],
        recent=recent, searches=searches, widget_error=widget_error,
    )


@bp.get("/announcements")
@auth.employee_required
def announcements():
    result = services.data("intranet", "announcements", {})
    return render_template("announcements.html", announcements=as_list(result.get("announcements")))


@bp.get("/privacy")
def privacy():
    return render_template("privacy.html")


@bp.get("/accessibility")
def accessibility():
    return render_template("accessibility.html")
