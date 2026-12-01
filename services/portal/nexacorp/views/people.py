"""People: the staff directory, profiles, saved searches and onboarding."""
from __future__ import annotations

from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for

from .. import auth, services
from ..presentation import DEPARTMENT_NAMES
from . import as_list, error_text

bp = Blueprint("people", __name__)

PROFILE_TABS = [("contact", "Contact"), ("employment", "Employment"), ("skills", "Skills")]


@bp.get("/employees")
@auth.employee_required
def directory():
    q = request.args.get("q", "")
    res = services.op("people", "directory.search", {"q": q})
    employees = as_list(res.result.get("employees")) if res.ok else []
    error = None if res.ok else error_text(res, "The directory search couldn't be completed.")
    return render_template("people/directory.html", q=q, employees=employees, error=error)


@bp.get('/employees/<re("E[0-9]{4}"):employee_id>')
@auth.employee_required
def profile(employee_id: str):
    actor = auth.current_actor()
    section = request.args.get("section", "contact")
    try:
        found = services.data("people", "employee", {"id": employee_id, "viewer_employee": actor.get("employee")})
    except services.ServiceError as exc:
        if exc.kind in ("not_found", "forbidden", "validation"):
            abort(404)
        raise
    employee = found.get("employee") if isinstance(found.get("employee"), dict) else None
    if not employee:
        abort(404)
    res = services.op("people", "profile.section", {"employee_id": employee_id, "section": section})
    rows = [r for r in as_list(res.result.get("rows")) if isinstance(r, dict)] if res.ok else None
    return render_template("people/profile.html", employee=employee, employee_id=employee_id, section=section,
                           tabs=PROFILE_TABS, rows=rows,
                           section_error=None if res.ok else "This section isn't available.")


@bp.route("/employees/saved", methods=["GET", "POST"])
@auth.employee_required
def saved():
    form = {"name": "", "department": "", "keyword": ""}
    errors: dict[str, str] = {}
    preview = None
    preview_error = None
    if request.method == "POST":
        action = request.form.get("action", "save")
        if action == "delete":
            res = services.op("people", "searches.delete", {"id": request.form.get("id", "")})
            if res.ok:
                auth.flash("Saved search deleted.")
            else:
                auth.flash(error_text(res, "We couldn't delete that saved search."), "error")
            return redirect(url_for("people.saved"))
        form = {k: request.form.get(k, "") for k in form}
        if form["department"] not in DEPARTMENT_NAMES:
            errors["department"] = "Choose a department."
        if action == "preview":
            if not errors:
                res = services.op("people", "searches.preview",
                                  {"department": form["department"], "keyword": form["keyword"]})
                if res.ok:
                    preview = as_list(res.result.get("employees"))
                else:
                    preview_error = error_text(res, "The preview couldn't be generated.")
        else:
            if not form["name"].strip():
                errors["name"] = "Give the search a name."
            elif len(form["name"]) > 80:
                errors["name"] = "Use 80 characters or fewer."
            if not errors:
                res = services.op("people", "searches.save", dict(form))
                if res.ok:
                    services.audit("people", "search.saved", f"name={form['name'][:60]}")
                    auth.flash(f"Saved search “{form['name']}” created. Its results appear on your "
                               "dashboard.")
                    return redirect(url_for("people.saved"))
                errors["form"] = error_text(res, "We couldn't save that search.")
    listing = services.op("people", "searches.list", {})
    searches = as_list(listing.result.get("searches")) if listing.ok else []
    return render_template("people/saved.html", searches=searches, form=form, errors=errors, preview=preview,
                           preview_error=preview_error)


@bp.get("/onboarding")
@auth.gate_required("onboarding")
def onboarding():
    res = services.op("people", "onboarding.requests", {})
    requests_ = as_list(res.result.get("requests")) if res.ok else []
    return render_template("people/onboarding.html", requests=requests_,
                           error=None if res.ok else error_text(res, "Onboarding requests couldn't be loaded."))


@bp.route("/onboarding/new", methods=["GET", "POST"])
@auth.gate_required("onboarding")
def onboarding_new():
    fields = ("display", "username", "title", "department", "start")
    form = {k: "" for k in fields}
    errors: dict[str, str] = {}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in fields}
        labels = {"display": "the full name", "username": "a username", "title": "a job title",
                  "department": "a department", "start": "a start date"}
        for key, what in labels.items():
            if not form[key]:
                errors[key] = f"Enter {what}."
        if form["department"] and form["department"] not in DEPARTMENT_NAMES:
            errors["department"] = "Choose a department."
        if not errors:
            res = services.op("people", "onboarding.create", dict(form))
            if res.ok:
                created = res.result.get("request") if isinstance(res.result.get("request"), dict) else {}
                ref = f" {created['id']}" if created.get("id") else ""
                auth.flash(f"Onboarding request{ref} for {form['display']} has been created.")
                return redirect(url_for("people.onboarding"))
            errors["form"] = error_text(res, "We couldn't create the onboarding request.")
    return render_template("people/onboarding_new.html", form=form, errors=errors)


@bp.get("/onboarding/username-check")
@auth.json_gate("onboarding")
def username_check():
    username = request.args.get("username", "")
    if not username.strip():
        return jsonify({"available": False})
    res = services.op("people", "onboarding.username_available", {"username": username})
    return jsonify({"available": bool(res.ok and res.result.get("available") is True)})
