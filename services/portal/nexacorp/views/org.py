"""Organisation: the organisation chart, business units, board briefings and departments."""
from __future__ import annotations

from flask import Blueprint, render_template, request

from .. import auth, services
from . import as_list, error_text

bp = Blueprint("org", __name__)


@bp.get("/organization")
@auth.employee_required
def chart():
    unit_code = request.args.get("unit", "")
    if unit_code == "":
        tree = services.data("people", "org_tree", {})
        units = as_list(tree.get("units"))
        return render_template("org/chart.html", units=units, organization=tree.get("organization") or {})
    res = services.op("people", "org.unit", {"code": unit_code})
    unit = res.result.get("unit") if res.ok else None
    if not isinstance(unit, dict):
        return render_template("error.html", status=404, title="We couldn't find that business unit.",
                               message="Check the unit code, or browse the organisation chart.",
                               back=("/organization", "Back to the organisation chart")), 404
    return render_template("org/unit.html", unit=unit)


@bp.route("/organization/briefings", methods=["GET", "POST"])
@auth.employee_required
def briefings():
    briefing, error, codename = None, None, ""
    if request.method == "POST":
        codename = request.form.get("codename", "")
        if not codename.strip():
            error = "Enter the initiative codename from your invitation."
        else:
            res = services.op("people", "org.open_briefing", {"codename": codename})
            briefing = res.result.get("briefing") if res.ok else None
            if not isinstance(briefing, dict):
                briefing = None
                error = error_text(res, "We couldn't open a briefing with that codename.")
            else:
                services.audit("people", "briefing.opened", f"ref={briefing.get('ref', '')}")
    return render_template("org/briefings.html", briefing=briefing, error=error, codename=codename)


@bp.get("/departments")
@auth.employee_required
def departments():
    code = request.args.get("code", "")
    if code == "":
        listing = services.data("intranet", "departments_list", {})
        return render_template("org/departments.html", departments=as_list(listing.get("departments")))
    res = services.op("intranet", "departments.lookup", {"code": code})
    department = res.result.get("department") if res.ok else None
    if not isinstance(department, dict):
        return render_template("org/department.html", department=None, code=code), 404
    return render_template("org/department.html", department=department, code=code)
