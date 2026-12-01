"""Employee sign-in and sign-out, and new-starter account activation."""
from __future__ import annotations

from flask import Blueprint, redirect, render_template, request, url_for

from .. import auth, services
from . import error_text

bp = Blueprint("auth", __name__)

SIGNIN_FAILED = "Incorrect username or password."


def employee_profile(actor: dict, account: dict) -> dict:
    profile = {"title": account.get("title") or "", "department": account.get("department") or ""}
    employee_id = actor.get("employee")
    if employee_id:
        found = services.try_data("people", "employee", {"id": employee_id, "viewer_employee": employee_id},
                                  actor=actor)
        emp = (found or {}).get("employee") if isinstance(found, dict) else None
        if isinstance(emp, dict):
            profile["title"] = emp.get("title") or profile["title"]
            profile["department"] = emp.get("department") or profile["department"]
            profile["site"] = emp.get("location") or emp.get("site") or ""
    return profile


@bp.route("/login", methods=["GET", "POST"])
def login():
    actor = auth.current_actor()
    target = auth.safe_next(request.args.get("next"), url_for("home.dashboard"))
    if request.method == "GET" and actor and actor.get("kind") == "employee":
        return redirect(target)
    error = None
    username = ""
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        if not username.strip() or not password:
            error = "Enter your username and password."
        else:
            res = services.op("people", "auth.signin", {"username": username, "password": password}, actor=None)
            account = res.result.get("account") if res.ok else None
            if isinstance(account, dict) and account.get("id"):
                new_actor = auth.employee_actor(account)
                auth.start_session(new_actor, employee_profile(new_actor, account))
                services.audit("people", "signin.success", f"username={new_actor['username']}", new_actor["id"])
                return redirect(target)
            services.audit("people", "signin.failure", f"username={username[:80]}", "")
            error = SIGNIN_FAILED
    return render_template("login.html", error=error, username=username)


@bp.route("/logout", methods=["GET", "POST"])
def logout():
    actor = auth.current_actor()
    customer = bool(actor and actor.get("kind") == "customer")
    auth.end_session()
    return redirect(url_for("account.login") if customer else url_for("auth.login"))


@bp.route("/onboarding/activate", methods=["GET", "POST"])
def activate():
    error = None
    form = {"username": ""}
    if request.method == "POST":
        form["username"] = request.form.get("username", "")
        temporary = request.form.get("temporary_password", "")
        new_password = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        if not form["username"].strip() or not temporary or not new_password:
            error = "Fill in every field."
        elif new_password != confirm:
            error = "The new passwords don't match."
        elif len(new_password) < 10:
            error = "Choose a new password of at least 10 characters."
        else:
            res = services.op("people", "onboarding.activate",
                              {"username": form["username"], "temporary_password": temporary,
                               "new_password": new_password}, actor=None)
            account = res.result.get("account") if res.ok else None
            if isinstance(account, dict) and account.get("id"):
                new_actor = auth.employee_actor(account)
                auth.start_session(new_actor, employee_profile(new_actor, account))
                services.audit("people", "onboarding.activated", f"username={new_actor['username']}",
                               new_actor["id"])
                auth.flash("Your account is active.")
                return redirect(url_for("home.dashboard"))
            error = error_text(res, "We couldn't activate the account with those details.")
    return render_template("activate.html", error=error, form=form)
