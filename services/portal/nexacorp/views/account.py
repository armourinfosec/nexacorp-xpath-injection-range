"""The NexaCorp Customer Portal: sign-in, overview, support and password recovery."""
from __future__ import annotations

import secrets

from flask import Blueprint, redirect, render_template, request, url_for

from .. import auth, services
from . import as_list, error_text

bp = Blueprint("account", __name__, url_prefix="/account")


def _reference() -> str:
    return f"NCX-{secrets.randbelow(900000) + 100000}"


@bp.route("/login", methods=["GET", "POST"])
def login():
    actor = auth.current_actor()
    if request.method == "GET" and actor and actor.get("kind") == "customer":
        return redirect(url_for("account.home"))
    error, email = None, ""
    if request.method == "POST":
        email = request.form.get("email", "")
        password = request.form.get("password", "")
        if not email.strip() or not password:
            error = "Enter your e-mail address and password."
        else:
            res = services.op("crm", "portal.signin", {"email": email, "password": password}, actor=None)
            account = res.result.get("account") if res.ok else None
            if isinstance(account, dict) and account.get("id"):
                new_actor = auth.customer_actor(account)
                auth.start_session(new_actor, {"email": account.get("email") or ""})
                services.audit("crm", "portal.signin.success", f"account={new_actor['number']}", new_actor["id"])
                return redirect(url_for("account.home"))
            services.audit("crm", "portal.signin.failure", f"email={email[:80]}", "")
            error = error_text(res, "We couldn't sign you in. Check your e-mail address and password.")
    return render_template("account/login.html", error=error, email=email)


@bp.get("")
@auth.customer_required
def home():
    actor = auth.current_actor()
    result = services.data("crm", "customer_portal", {"account_id": actor["id"]})
    tickets = [t for t in as_list(result.get("tickets")) if isinstance(t, dict)]
    open_tickets = [t for t in tickets if str(t.get("status", "")).lower() not in ("resolved", "closed")]
    return render_template("account/home.html", data=result,
                           account=result.get("account") if isinstance(result.get("account"), dict) else {},
                           customer=result.get("customer") if isinstance(result.get("customer"), dict) else {},
                           invoices=sorted([i for i in as_list(result.get("invoices")) if isinstance(i, dict)],
                                           key=lambda i: str(i.get("issued", "")), reverse=True),
                           documents=[d for d in as_list(result.get("documents")) if isinstance(d, dict)],
                           tickets=open_tickets)


@bp.route("/support", methods=["GET", "POST"])
@auth.customer_required
def support():
    actor = auth.current_actor()
    form = {"subject": "", "message": ""}
    errors: dict[str, str] = {}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in form}
        if not form["subject"]:
            errors["subject"] = "Enter a subject."
        elif len(form["subject"]) > 120:
            errors["subject"] = "Use 120 characters or fewer."
        if not form["message"]:
            errors["message"] = "Tell us what's happening."
        elif len(form["message"]) > 4000:
            errors["message"] = "Use 4,000 characters or fewer."
        if not errors:
            try:
                created = services.data("crm", "ticket_create",
                                        {"customer": actor.get("customer"), "subject": form["subject"],
                                         "message": form["message"], "actor": actor.get("id")})
            except services.ServiceError as exc:
                errors["form"] = exc.message or "We couldn't raise the ticket. Please try again."
            else:
                ticket = created.get("ticket") if isinstance(created.get("ticket"), dict) else {}
                ref = f" {ticket['id']}" if ticket.get("id") else ""
                auth.flash(f"Thanks. Ticket{ref} has been raised and our service desk will be in touch.")
                return redirect(url_for("account.support"))
    result = services.data("crm", "tickets", {"customer": actor.get("customer")})
    tickets = sorted([t for t in as_list(result.get("tickets")) if isinstance(t, dict)],
                     key=lambda t: str(t.get("created", "")), reverse=True)
    return render_template("account/support.html", tickets=tickets, form=form, errors=errors)


@bp.route("/forgot", methods=["GET", "POST"])
def forgot():
    form = {"number": "", "email": ""}
    error, message = None, None
    if request.method == "POST":
        form = {k: request.form.get(k, "") for k in form}
        if not form["number"].strip() or not form["email"].strip():
            error = "Enter your account number and registered e-mail address."
        else:
            res = services.op("crm", "portal.request_recovery", {"number": form["number"], "email": form["email"]},
                              actor=None)
            if res.ok:
                message = str(res.result.get("message") or "If those details match an account, we've e-mailed "
                                                            "a link to reset your password.")
                services.audit("crm", "portal.recovery.requested", f"number={form['number'][:20]}", "")
            elif res.kind == "internal":
                return render_template("error.html", status=500, title="Something went wrong on our side",
                                       message="Something went wrong on our side. Please try again later.",
                                       reference=_reference()), 500
            else:
                error = error_text(res, "Check your account number and e-mail address.")
    return render_template("account/forgot.html", form=form, error=error, message=message)


@bp.route("/recover", methods=["GET", "POST"])
def recover():
    form = {"number": request.args.get("number", "")}
    error = None
    if request.method == "POST":
        form = {"number": request.form.get("number", "")}
        code = request.form.get("code", "")
        new_password = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        if not form["number"].strip() or not code.strip() or not new_password:
            error = "Fill in every field."
        elif new_password != confirm:
            error = "The new passwords don't match."
        elif len(new_password) < 10:
            error = "Choose a new password of at least 10 characters."
        else:
            res = services.op("crm", "portal.recover",
                              {"number": form["number"], "code": code, "new_password": new_password}, actor=None)
            account = res.result.get("account") if res.ok else None
            if isinstance(account, dict) and account.get("id"):
                new_actor = auth.customer_actor(account)
                auth.start_session(new_actor, {"email": account.get("email") or ""})
                services.audit("crm", "portal.recovery.completed", f"account={new_actor['number']}", new_actor["id"])
                auth.flash("Your password has been changed and you're signed in.")
                return redirect(url_for("account.home"))
            error = error_text(res, "That recovery code isn't valid for this account.")
    return render_template("account/recover.html", form=form, error=error)
