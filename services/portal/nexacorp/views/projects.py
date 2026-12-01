"""Projects: the portfolio with its year and status filters, and project pages."""
from __future__ import annotations

from flask import Blueprint, abort, render_template, request

from .. import auth, services
from ..presentation import PROJECT_STATUSES, PROJECT_YEARS
from . import as_list, error_text

bp = Blueprint("projects", __name__)


@bp.get("/projects")
@auth.employee_required
def portfolio():
    year = request.args.get("year", "2026")
    status = request.args.get("status", "all")
    res = services.op("crm", "projects.list", {"year": year, "status": status})
    projects = as_list(res.result.get("projects")) if res.ok else []
    years = list(PROJECT_YEARS)
    if year not in years:
        years.append(year)
    return render_template("projects/list.html", projects=projects, year=year, status=status, years=years,
                           statuses=PROJECT_STATUSES,
                           error=None if res.ok else error_text(res, "The portfolio couldn't be filtered that way."))


@bp.get('/projects/<re("PRJ-[0-9]{4}-[0-9]{3}"):project_id>')
@auth.employee_required
def detail(project_id: str):
    actor = auth.current_actor()
    try:
        result = services.data("crm", "project", {"id": project_id, "roles": actor.get("roles", [])})
    except services.ServiceError as exc:
        if exc.kind in ("not_found", "validation"):
            abort(404)
        if exc.kind == "forbidden":
            abort(403)
        raise
    project = result.get("project")
    if not isinstance(project, dict):
        abort(404)
    return render_template("projects/detail.html", project=project)
