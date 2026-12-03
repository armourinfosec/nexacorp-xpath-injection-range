"""NexaCorp Portal: the intranet and customer portal of NexaCorp Group plc."""
from __future__ import annotations

import hmac
import logging
import secrets

from flask import Flask, g, jsonify, render_template, request
from jinja2 import ChainableUndefined
from markupsafe import escape
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.routing import BaseConverter

from . import auth, config, db, presentation, services

log = logging.getLogger("nexacorp")

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
       "base-uri 'self'; form-action 'self'")

ERRORS = {
    400: ("Something isn't quite right", "We couldn't process that request. Please check the details and try again."),
    401: ("Sign in required", "Please sign in to continue."),
    403: ("You don't have access to this page",
          "Your account doesn't include access to this area. If you need it for your role, raise a request with "
          "the IT Service Desk on extension 4000."),
    404: ("We couldn't find that page", "The page you were looking for doesn't exist or has moved."),
    405: ("That action isn't available here", "The page doesn't accept that kind of request."),
    413: ("That's too large", "The information you submitted is larger than we accept (64 KB)."),
    429: ("Too many attempts", "Please wait a few minutes before trying again."),
    500: ("Something went wrong on our side", "We couldn't complete your request. Please try again later."),
    503: ("This service is temporarily unavailable",
          "We can't reach the system behind this page at the moment. Please try again in a few minutes."),
}

SERVICE_ERROR_STATUS = {"not_found": 404, "forbidden": 403, "validation": 400, "bad_request": 400,
                        "rate_limited": 429, "unauthorized": 401}


class RegexConverter(BaseConverter):
    def __init__(self, url_map, *items):
        super().__init__(url_map)
        self.regex = items[0]


def _security_headers(response):
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "DENY"
    if request.path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "public, max-age=3600")
    else:
        response.headers["Cache-Control"] = "no-store"
    return response


def xml_error(status: int, code: str, message: str):
    body = f'<?xml version="1.0" encoding="UTF-8"?>\n<error code="{escape(code)}">{escape(message)}</error>\n'
    return body, status, {"Content-Type": "application/xml; charset=utf-8"}


def render_error(status: int, title: str | None = None, message: str | None = None, reference: str | None = None):
    default_title, default_message = ERRORS.get(status, ERRORS[500])
    title = title or default_title
    message = message or default_message
    if request.path.startswith(("/api/v1/", "/api/v2/")) or request.path in ("/api/v1", "/api/v2"):
        from .views.api_v2 import json_error
        code = {401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed",
                413: "too_large", 429: "rate_limited", 503: "unavailable"}.get(status, "bad_request" if status < 500
                                                                                  else "internal")
        return json_error(status, code, message)
    if request.path.startswith("/soap/"):
        from .views.soap import soap_error
        return soap_error(status, message)
    if request.path in ("/graphql", "/partners/graphql"):
        from .views.graphql import error_response
        return error_response(status, message)
    if request.path.startswith("/api/"):
        code = {401: "unauthorized", 403: "forbidden", 404: "not_found", 413: "too_large", 429: "rate_limited",
                503: "unavailable"}.get(status, "bad_request" if status < 500 else "internal")
        return xml_error(status, code, message)
    if request.path == "/onboarding/username-check":
        return jsonify({"error": title}), status
    return render_template("error.html", status=status, title=title, message=message, reference=reference), status


def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(config.load())
    if overrides:
        app.config.update(overrides)
    app.secret_key = app.config["SECRET_KEY"]
    app.url_map.converters["re"] = RegexConverter
    app.url_map.strict_slashes = False
    app.jinja_env.undefined = ChainableUndefined
    app.jinja_env.trim_blocks = True
    app.jinja_env.lstrip_blocks = True
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    from .views.api_v2 import MethodOverride
    app.wsgi_app = MethodOverride(app.wsgi_app)
    presentation.register(app)
    db.init(app.config["DATABASE_PATH"])

    from .views import (account, admin, analytics, api, api_v2, auth as auth_views, customers, developers,
                        documents, graphql, hard_crm, hard_intranet, hard_people, home, org, people, projects, soap,
                        support)
    for module in (auth_views, home, people, org, customers, projects, documents, analytics, support, admin,
                   account, developers, api, api_v2, soap, graphql, hard_people, hard_crm, hard_intranet):
        app.register_blueprint(module.bp)

    from .navigation import navigation

    @app.before_request
    def _before():
        g.observations = []
        if request.path.startswith("/static/") or request.path == "/healthz":
            return None
        auth.load_session()
        if (request.method in ("POST", "PUT", "PATCH", "DELETE") and request.url_rule is not None
                and not request.path.startswith(("/api/", "/soap/"))
                and request.path not in ("/graphql", "/partners/graphql")):
            auth.check_csrf()
        return None

    @app.after_request
    def _after(response):
        services.flush_observations(response)
        auth.apply_cookie(response)
        return _security_headers(response)

    app.teardown_appcontext(db.close)

    @app.context_processor
    def _context():
        actor = auth.current_actor()
        kind = actor.get("kind") if actor else None
        layout = {"employee": "layouts/app.html", "customer": "layouts/account.html"}.get(kind, "layouts/plain.html")
        if kind is None and request.path.startswith("/account"):
            layout = "layouts/account.html"
        return {
            "actor": actor, "profile": g.get("profile") or {}, "can": auth.can, "has_role": auth.has_role,
            "csrf_token": auth.csrf_token, "get_flashes": auth.pop_flashes, "error_layout": layout,
            "nav": navigation() if kind == "employee" else [],
        }

    @app.get("/healthz")
    def healthz():
        try:
            db.one("SELECT 1")
        except Exception:
            return jsonify({"ok": False}), 503
        return jsonify({"ok": True})

    @app.errorhandler(services.ServiceUnavailable)
    def _unavailable(exc):
        return render_error(503)

    @app.errorhandler(services.ServiceError)
    def _service_error(exc):
        status = SERVICE_ERROR_STATUS.get(exc.kind, 500)
        return render_error(status)

    @app.errorhandler(auth.CsrfError)
    def _csrf(exc):
        return render_error(400, "Your session has expired",
                           "For your security this form can only be sent from an open session. Go back, reload "
                           "the page and try again.")

    @app.errorhandler(HTTPException)
    def _http(exc):
        return render_error(exc.code or 500)

    @app.errorhandler(Exception)
    def _crash(exc):
        log.exception("unhandled error on %s", request.path)
        return render_error(500, reference=f"NCX-{secrets.randbelow(900000) + 100000}")

    return app


def create_internal_app(overrides: dict | None = None) -> Flask:
    """The internal API on port 9000: never published or proxied."""
    app = Flask(__name__ + ".internal")
    app.config.update(config.load())
    if overrides:
        app.config.update(overrides)
    db.init(app.config["DATABASE_PATH"])
    app.teardown_appcontext(db.close)

    @app.after_request
    def _after(response):
        return _security_headers(response)

    @app.get("/healthz")
    def healthz():
        return jsonify({"ok": True})

    @app.post("/internal/sessions/revoke")
    def revoke():
        expected = app.config.get("LAB_CONTROL_TOKEN") or ""
        sent = request.headers.get("X-Lab-Control-Token", "")
        if not expected or not hmac.compare_digest(sent.encode(), expected.encode()):
            return jsonify({"ok": False, "error": {"kind": "unauthorized"}}), 401
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify({"ok": False, "error": {"kind": "bad_request"}}), 400
        if body.get("all") is True:
            revoked = auth.revoke(everything=True)
        elif isinstance(body.get("accounts"), list):
            revoked = auth.revoke(body["accounts"])
        else:
            return jsonify({"ok": False, "error": {"kind": "bad_request"}}), 400
        return jsonify({"ok": True, "revoked": revoked})

    @app.errorhandler(HTTPException)
    def _http(exc):
        return jsonify({"ok": False, "error": {"kind": "not_found" if exc.code == 404 else "bad_request"}}), \
            exc.code or 500

    return app
