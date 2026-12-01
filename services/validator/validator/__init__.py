"""NexaCorp XPath Injection Range validator: the one authority on lab state.

    POST /v1/observations                 X-Observer-Token   (portal, contract §2)
    GET  /v1/labs, /v1/labs/<id>          X-Academy-Token    (academy, contract §4)
    POST /v1/labs/<id>/{launch,mode,reset}, /v1/reset-all, /v1/mode-all
    GET  /v1/environment
    GET  /healthz                         no authentication
"""
from __future__ import annotations

import hmac
import logging

from flask import Flask, jsonify, request

from .config import Settings, load_settings
from .rules import Observation
from .service import LabService, Reconciler
from .store import Store

__all__ = ["create_app"]

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def _token_ok(header: str, expected: str) -> bool:
    supplied = request.headers.get(header, "")
    return bool(expected) and hmac.compare_digest(expected.encode(), supplied.encode())


def create_app(settings: Settings | None = None, service: LabService | None = None,
               start_reconciler: bool = False) -> Flask:
    settings = settings or load_settings()
    if service is None:
        service = LabService(settings, Store(settings.database_path, settings.keep_observations))
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # output_text is at most 256 KB, JSON-escaped
    app.extensions["service"] = service

    def fail(status: int, kind: str, message: str = ""):
        return jsonify({"ok": False, "error": {"kind": kind, "message": message or kind}}), status

    def academy_guard():
        if not _token_ok("X-Academy-Token", settings.academy_token):
            return fail(401, "unauthorized")
        return None

    def lab_or_404(lab_id: str):
        lab = service.lab(lab_id)
        return lab, (None if lab else fail(404, "not_found", "Unknown lab."))

    def json_body() -> dict:
        body = request.get_json(silent=True)
        return body if isinstance(body, dict) else {}

    @app.get("/healthz")
    def healthz():
        return jsonify({"ok": True, "service": "validator", "labs": len(service.labs)})

    @app.post("/v1/observations")
    def observations():
        if not _token_ok("X-Observer-Token", settings.observer_token):
            return fail(401, "unauthorized")
        try:
            obs = Observation.from_json(request.get_json(silent=True))
        except ValueError as exc:
            return fail(400, "bad_request", str(exc))
        if not service.observe(obs):
            return jsonify({"ok": True, "accepted": False}), 202   # an operation no lab owns
        # Deliberately no lab id, outcome or training wording: this answer goes back to the portal.
        return jsonify({"ok": True, "accepted": True})

    @app.get("/v1/labs")
    def labs():
        return academy_guard() or jsonify(service.all_views())

    @app.get("/v1/labs/<lab_id>")
    def lab_detail(lab_id: str):
        denied = academy_guard()
        if denied:
            return denied
        lab, missing = lab_or_404(lab_id)
        return missing or jsonify(service.lab_view(lab, detail=True))

    @app.post("/v1/labs/<lab_id>/launch")
    def launch(lab_id: str):
        denied = academy_guard()
        if denied:
            return denied
        lab, missing = lab_or_404(lab_id)
        return missing or jsonify(service.launch(lab))

    @app.post("/v1/labs/<lab_id>/mode")
    def mode(lab_id: str):
        denied = academy_guard()
        if denied:
            return denied
        lab, missing = lab_or_404(lab_id)
        if missing:
            return missing
        try:
            return jsonify(service.set_mode(lab, str(json_body().get("mode", ""))))
        except ValueError as exc:
            return fail(400, "bad_request", str(exc))

    @app.post("/v1/labs/<lab_id>/reset")
    def reset(lab_id: str):
        denied = academy_guard()
        if denied:
            return denied
        lab, missing = lab_or_404(lab_id)
        if missing:
            return missing
        view, problems = service.reset(lab)
        return jsonify({**view, "ok": not problems, "problems": problems})

    @app.post("/v1/reset-all")
    def reset_all():
        denied = academy_guard()
        if denied:
            return denied
        views, problems = service.reset_all()
        return jsonify({"ok": not problems, "problems": problems, "labs": views})

    @app.post("/v1/mode-all")
    def mode_all():
        denied = academy_guard()
        if denied:
            return denied
        try:
            views, problems = service.mode_all(str(json_body().get("mode", "")))
        except ValueError as exc:
            return fail(400, "bad_request", str(exc))
        return jsonify({"ok": not problems, "problems": problems, "labs": views})

    @app.get("/v1/environment")
    def environment():
        return academy_guard() or jsonify(service.environment())

    @app.errorhandler(404)
    def not_found(_exc):
        return fail(404, "not_found")

    @app.errorhandler(405)
    def not_allowed(_exc):
        return fail(405, "method_not_allowed")

    @app.errorhandler(413)
    def too_large(_exc):
        return fail(413, "too_large")

    if start_reconciler:
        reconciler = Reconciler(service, settings.reconcile_interval)
        reconciler.start()
        app.extensions["reconciler"] = reconciler
    return app
