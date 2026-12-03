"""HTTP API of the people service (Flask application factory).

    GET  /healthz                         no key
    POST /v1/ops/<op>                     X-NexaCorp-Service-Key
    POST /v1/data/<query>                 X-NexaCorp-Service-Key
    GET  /v1/control/status               X-NexaCorp-Control-Key
    POST /v1/control/labs/<lab>/reset     X-NexaCorp-Control-Key
    POST /v1/control/labs/<lab>/mode      X-NexaCorp-Control-Key
    POST /v1/control/baseline/reset       X-NexaCorp-Control-Key
    GET  /v1/control/info                 X-NexaCorp-Control-Key

Run with ``gunicorn "directory_service.server:create_app()"``.
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import secrets
import socket
import time

from flask import Flask, Response, request
from lxml import etree

from . import SERVICE_NAME, data
from .common import MAX_PARAM_CHARS, OpContext, OpError, xml_safe
from .labs import OPERATIONS
from .store import MODES, Store, Settings
from .watchdog import WATCHDOG
from .xmlparser import MAX_BODY_BYTES, parser_info

log = logging.getLogger("people")

LARGE_PARAMS = {"body", "envelope"}   # raw XML bodies and SOAP envelopes: bounded by the 64 KB request limit
JSON_PARAMS = {"args", "parent"}      # GraphQL fields: the field's arguments and its parent object, as JSON objects
MAX_JSON_PARAM_CHARS = 16 * 1024
MAX_SEED_CHARS = 256


def engine_version() -> str:
    return ".".join(str(part) for part in etree.LIBXML_VERSION)


def probe_read_only_root() -> bool:
    """True when a file cannot be created in / (the container's root filesystem is read-only)."""
    probe = f"/.people-write-probe-{os.getpid()}"
    try:
        fd = os.open(probe, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError:
        return True
    os.close(fd)
    os.unlink(probe)
    return False


def probe_egress() -> bool:
    """True when a 1-second TCP connection to 1.1.1.1:443 succeeds (the service should have none)."""
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=1):
            return True
    except OSError:
        return False


def _json(payload: dict, status: int = 200) -> Response:
    return Response(json.dumps(payload, ensure_ascii=False), status=status, mimetype="application/json")


def _failure(kind: str, status: int, message: str | None = None) -> Response:
    error = {"kind": kind}
    if message:
        error["message"] = message
    return _json({"ok": False, "error": error}, status)


def _key_ok(header: str, expected: str) -> bool:
    given = request.headers.get(header)
    if not expected or given is None:
        return False
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


class BadRequest(Exception):
    pass


def _body() -> dict:
    raw = request.get_data(cache=False)        # over MAX_CONTENT_LENGTH: Werkzeug raises 413
    if not raw.strip():
        return {}
    try:
        body = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise BadRequest("The request body must be JSON.") from None
    if not isinstance(body, dict):
        raise BadRequest("The request body must be a JSON object.")
    return body


def _clean_params(raw, json_names: frozenset | set = frozenset()) -> dict:
    """Parameters are strings (numbers are accepted and converted); other types are refused. The names in
    ``json_names`` may instead hold a JSON object (or null), kept as it is and bounded by its encoded size."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise OpError("validation", "The request parameters are not valid.")
    params = {}
    for name, value in raw.items():
        if name in json_names and (value is None or isinstance(value, dict)):
            if value is not None and len(json.dumps(value, ensure_ascii=False)) > MAX_JSON_PARAM_CHARS:
                raise OpError("validation", "That value is too long.")
            params[str(name)] = value
            continue
        if value is None:
            value = ""
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise OpError("validation", "The request parameters are not valid.")
        value = str(value)
        if name not in LARGE_PARAMS and len(value) > MAX_PARAM_CHARS:
            raise OpError("validation", "That value is too long.")
        params[str(name)] = value
    return params


def create_app(overrides: dict | None = None) -> Flask:
    settings = Settings.from_env(overrides)
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    store = Store(settings)

    app = Flask("directory_service")
    app.config["MAX_CONTENT_LENGTH"] = MAX_BODY_BYTES
    app.config["STORE"] = store
    app.config["SETTINGS"] = settings

    # ------------------------------------------------------------------ errors
    @app.errorhandler(413)
    def too_large(_exc):
        return _failure("bad_request", 413, "The request is too large.")

    @app.errorhandler(404)
    def not_found(_exc):
        return _failure("not_found", 404)

    @app.errorhandler(405)
    def not_allowed(_exc):
        return _failure("bad_request", 405, "Method not allowed.")

    @app.errorhandler(500)
    def server_error(_exc):
        return _failure("internal", 500, "Something went wrong.")

    # ------------------------------------------------------------------ health
    @app.get("/healthz")
    def healthz():
        return _json({"ok": True, "service": SERVICE_NAME, "engine": "libxml2", "engine_version": engine_version(),
                      "binding": "lxml", "binding_version": etree.__version__, "xpath_version": "1.0"})

    # ------------------------------------------------------------------ operations
    @app.post("/v1/ops/<op>")
    def run_op(op: str):
        if not _key_ok("X-NexaCorp-Service-Key", settings.service_key):
            return _failure("unauthorized", 401)
        entry = OPERATIONS.get(op)
        if entry is None:
            return _failure("not_found", 404)
        try:
            body = _body()
        except BadRequest as exc:
            return _failure("bad_request", 400, str(exc))
        lab_id, handler = entry
        lab = store.labs[lab_id]
        actor = body.get("actor")
        started = time.perf_counter()
        with WATCHDOG.track(op), lab.lock:
            ctx = OpContext(store=store, lab=lab, mode=lab.mode, actor=actor if isinstance(actor, dict) else None,
                            params={})
            result, error = None, None
            try:
                ctx.params = _clean_params(body.get("params"), JSON_PARAMS)
                result = handler(ctx)
            except OpError as exc:
                error = {"kind": exc.kind, "message": exc.message, "detail": exc.detail}
            except Exception:                                   # never leak internals to the caller
                incident = secrets.token_hex(4).upper()
                log.exception("op %s failed (incident %s)", op, incident)
                error = {"kind": "internal", "message": f"Something went wrong. Reference {incident}.",
                         "detail": None}
        meta = {
            "op": op,
            "mode": ctx.mode,
            "selected": [] if error else ctx.selected,
            "count": 0 if error else len(ctx.selected),
            "elapsed_ms": int(round((time.perf_counter() - started) * 1000)),
            "error_kind": error["kind"] if error else ctx.error_kind,
            "expression": "\n".join(ctx.expressions) or None,
            "event": None if error else ctx.event,
        }
        if error:
            return _json({"ok": False, "error": error, "meta": meta})
        return _json({"ok": True, "result": result, "meta": meta})

    # ------------------------------------------------------------------ baseline data
    @app.post("/v1/data/<query>")
    def run_query(query: str):
        if not _key_ok("X-NexaCorp-Service-Key", settings.service_key):
            return _failure("unauthorized", 401)
        handler = data.QUERIES.get(query)
        if handler is None:
            return _failure("not_found", 404)
        try:
            body = _body()
        except BadRequest as exc:
            return _failure("bad_request", 400, str(exc))
        try:
            params = _clean_params(body["params"] if "params" in body else body)
            return _json({"ok": True, "result": handler(store, params)})
        except OpError as exc:
            return _json({"ok": False, "error": {"kind": exc.kind, "message": exc.message}})
        except Exception:
            incident = secrets.token_hex(4).upper()
            log.exception("data query %s failed (incident %s)", query, incident)
            return _json({"ok": False, "error": {"kind": "internal",
                                                 "message": f"Something went wrong. Reference {incident}."}})

    # ------------------------------------------------------------------ control (validator only)
    def control_denied():
        return None if _key_ok("X-NexaCorp-Control-Key", settings.control_key) else _failure("unauthorized", 401)

    @app.get("/v1/control/status")
    def control_status():
        if (denied := control_denied()) is not None:
            return denied
        return _json({"service": SERVICE_NAME, "labs": {lab_id: lab.status() for lab_id, lab in store.labs.items()}})

    @app.post("/v1/control/labs/<lab_id>/reset")
    def control_reset(lab_id: str):
        if (denied := control_denied()) is not None:
            return denied
        lab = store.labs.get(lab_id)
        if lab is None:
            return _failure("not_found", 404)
        try:
            body = _body()
            seed = body.get("seed") or {}
            keep_state = body.get("keep_state") is True
        except BadRequest as exc:
            return _failure("bad_request", 400, str(exc))
        if not isinstance(seed, dict) or not all(
                isinstance(k, str) and isinstance(v, str) and len(v) <= MAX_SEED_CHARS and xml_safe(v)
                for k, v in seed.items()):
            return _failure("validation", 400, "seed must map names to short strings")
        lab.reset(seed, keep_state=keep_state)
        log.info("lab %s %s (seeded: %s)", lab_id, "reseeded" if keep_state else "reset",
                 ", ".join(sorted(seed)) or "nothing")
        return _json({"ok": True})

    @app.post("/v1/control/labs/<lab_id>/mode")
    def control_mode(lab_id: str):
        if (denied := control_denied()) is not None:
            return denied
        lab = store.labs.get(lab_id)
        if lab is None:
            return _failure("not_found", 404)
        try:
            mode = _body().get("mode")
        except BadRequest as exc:
            return _failure("bad_request", 400, str(exc))
        if mode not in MODES:
            return _failure("validation", 400, "mode must be vulnerable or secure")
        lab.set_mode(mode)
        return _json({"ok": True, "mode": mode})

    @app.post("/v1/control/baseline/reset")
    def control_baseline_reset():
        if (denied := control_denied()) is not None:
            return denied
        store.baseline.reset()
        return _json({"ok": True})

    @app.get("/v1/control/info")
    def control_info():
        if (denied := control_denied()) is not None:
            return denied
        return _json({
            "service": SERVICE_NAME,
            "engine": "libxml2",
            "engine_version": engine_version(),
            "binding": "lxml",
            "binding_version": etree.__version__,
            "xpath_version": "1.0",
            "variable_binding": True,
            "parser": parser_info(),
            "process": {"uid": os.getuid(), "read_only_root": probe_read_only_root(), "egress": probe_egress()},
        })

    return app
