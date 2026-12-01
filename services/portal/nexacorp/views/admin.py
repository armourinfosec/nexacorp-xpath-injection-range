"""Admin: the report builder, the audit log, users and roles."""
from __future__ import annotations

from flask import Blueprint, abort, redirect, render_template, request, url_for

from .. import auth, services
from ..presentation import REPORT_COLUMNS, SEGMENTS
from . import as_list, error_text

bp = Blueprint("admin", __name__, url_prefix="/admin")

REF = "[A-Z]{2,5}-[0-9]{1,8}"
SOURCES = {"people": "Directory", "crm": "CRM", "intranet": "Intranet"}


@bp.get("/reports")
@auth.gate_required("reports")
def reports():
    res = services.op("crm", "reports.list", {})
    definitions = as_list(res.result.get("definitions")) if res.ok else []
    names = {str(d["id"]): str(d.get("name") or d["id"]) for d in definitions if isinstance(d, dict) and d.get("id")}
    return render_template("admin/reports.html", definitions=definitions, names=names,
                           runs=as_list(res.result.get("runs")) if res.ok else [],
                           error=None if res.ok else error_text(res, "Your reports couldn't be loaded."))


@bp.route("/reports/new", methods=["GET", "POST"])
@auth.gate_required("reports")
def report_new():
    allowed = [c for c, _ in REPORT_COLUMNS]
    form = {"name": "", "region": "", "segment": "Gold", "columns": ["name", "region", "segment", "annual-value"]}
    errors: dict[str, str] = {}
    if request.method == "POST":
        form = {"name": request.form.get("name", "").strip(), "region": request.form.get("region", ""),
                "segment": request.form.get("segment", ""),
                "columns": [c for c in request.form.getlist("columns") if c in allowed]}
        if not form["name"]:
            errors["name"] = "Give the report a name."
        if not form["region"].strip():
            errors["region"] = "Enter a region code."
        if form["segment"] not in SEGMENTS:
            errors["segment"] = "Choose a segment."
        if not form["columns"]:
            errors["columns"] = "Choose at least one column."
        if not errors:
            res = services.op("crm", "reports.create", dict(form))
            definition = res.result.get("definition") if res.ok else None
            if isinstance(definition, dict) and definition.get("id"):
                services.audit("crm", "report.created", f"report={definition['id']}")
                auth.flash("Report definition saved. Run it whenever you need fresh figures.")
                return redirect(url_for("admin.report", report_id=definition["id"]))
            errors["form"] = error_text(res, "We couldn't save the report definition.")
    return render_template("admin/report_new.html", form=form, errors=errors, columns=REPORT_COLUMNS)


@bp.get(f'/reports/<re("{REF}"):report_id>')
@auth.gate_required("reports")
def report(report_id: str):
    res = services.op("crm", "reports.get", {"id": report_id})
    definition = res.result.get("definition") if res.ok else None
    if not isinstance(definition, dict):
        if res.kind == "forbidden":
            abort(403)
        abort(404)
    return render_template("admin/report.html", definition=definition, runs=as_list(res.result.get("runs")))


@bp.post(f'/reports/<re("{REF}"):report_id>/run')
@auth.gate_required("reports")
def report_run(report_id: str):
    res = services.op("crm", "reports.run", {"id": report_id})
    run = res.result.get("run") if res.ok else None
    if isinstance(run, dict) and run.get("id"):
        services.audit("crm", "report.run", f"report={report_id} run={run['id']}")
        return redirect(url_for("admin.run", run_id=run["id"]))
    auth.flash(error_text(res, "The report couldn't be queued. Please try again."), "error")
    return redirect(url_for("admin.report", report_id=report_id))


@bp.get(f'/reports/runs/<re("{REF}"):run_id>')
@auth.gate_required("reports")
def run(run_id: str):
    res = services.op("crm", "reports.run_view", {"run_id": run_id})
    found = res.result.get("run") if res.ok else None
    if not isinstance(found, dict):
        if res.kind == "forbidden":
            abort(403)
        abort(404)
    if found.get("trigger") == "scheduled" or res.meta.get("trigger") == "scheduled":
        res.set_trigger("scheduled-view")
    columns = [str(c) for c in as_list(found.get("columns"))]
    rows = [r for r in as_list(found.get("rows")) if isinstance(r, dict)]
    return render_template("admin/run.html", run=found, columns=columns, rows=rows,
                           queued=str(found.get("status", "")).lower() in ("queued", "running"))


@bp.get("/audit")
@auth.gate_required("audit")
def audit():
    events, unavailable = [], []
    for service, source in SOURCES.items():
        result = services.try_data(service, "audit", {"limit": 100})
        if result is None:
            unavailable.append(source)
            continue
        for event in as_list(result.get("events")):
            if isinstance(event, dict):
                events.append(dict(event, source=source))
    events.sort(key=lambda e: str(e.get("time", "")), reverse=True)
    if len(unavailable) == len(SOURCES):
        raise services.ServiceUnavailable("audit", "all sources unavailable")
    return render_template("admin/audit.html", events=events[:150], unavailable=unavailable)


@bp.get("/users")
@auth.gate_required("identity")
def users():
    result = services.data("people", "users", {})
    q = request.args.get("q", "").strip().lower()
    listed = [u for u in as_list(result.get("users")) if isinstance(u, dict)]
    if q:
        listed = [u for u in listed
                  if q in str(u.get("username", "")).lower() or q in str(u.get("display", "")).lower()]
    return render_template("admin/users.html", users=listed, q=request.args.get("q", ""))


@bp.get("/roles")
@auth.gate_required("identity")
def roles():
    result = services.data("people", "roles", {})
    return render_template("admin/roles.html", roles=[r for r in as_list(result.get("roles")) if isinstance(r, dict)])
