"""Host-side preview of the academy for screenshots, with an offline in-process validator.

    cd app/services/academy && python3 -m academy.screenshot_preview --port 8791
    # then open (or capture) http://127.0.0.1:8791/

Nothing is attacked or executed: the fake validator answers the academy API from memory (every lab seeded,
running the vulnerable build and unsolved; NexaCorp Portal reported running), the manifests come from app/labs,
the docs from app/docs and the code view from app/services when they exist. Progress goes to a throw-away
SQLite file. `main.py --screenshot` starts this module on a free port and captures the Labs page at 1280×800.

Requires flask and pyyaml (markdown is optional). Binds to the loopback interface only.
"""
from __future__ import annotations

import argparse
import secrets
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from . import create_app
from .catalog import Catalog
from .config import load_settings

LOOPBACK = ("127.0.0.1", "localhost", "::1")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class OfflineValidator:
    """The validator's academy API (contract §4), answered from memory. No network, no lab state on disk."""

    SERVICES = {
        "people": ({"engine": "libxml2", "engine_version": "2.14.6", "binding": "lxml", "binding_version": "6.2.1"},
                   True),
        "crm": ({"engine": "JDK JAXP", "engine_version": "21.0.13", "binding": "javax.xml.xpath",
                 "binding_version": "com.sun.org.apache.xpath.internal.jaxp.XPathImpl"}, True),
        "intranet": ({"engine": "libxml2", "engine_version": "2.9.14", "binding": "PHP DOMXPath",
                      "binding_version": "8.4.27"}, False),
    }

    def __init__(self, labs_dir: Path, portal_reachable: bool = True):
        self.catalog = Catalog(labs_dir)
        self.portal_reachable = portal_reachable
        started = _now()
        self.states = {
            lab.id: {"id": lab.id, "code": lab.lab_code, "service": lab.service, "mode": "vulnerable",
                     "service_online": True, "service_mode": "vulnerable", "seeded": True, "solved": False,
                     "solved_at": None, "evidence": None, "last_reset_at": started, "generation": 1, "observations": 0,
                     "blocked": 0,
                     "show_query_log": lab.show_query_log}
            for lab in self.catalog.labs}

    def health(self) -> dict:
        return {"ok": True, "service": "validator", "labs": len(self.states)}

    def labs(self) -> dict:
        return {"labs": [dict(s) for s in self.states.values()],
                "portal": {"reachable": self.portal_reachable, "checked_at": _now()},
                "services": {name: {"online": True, "error": None, "checked_at": _now()} for name in self.SERVICES}}

    def lab(self, lab_id: str) -> dict:
        state = dict(self.states[lab_id])
        state["activity"] = []
        if state["show_query_log"]:
            state["expressions"] = []
        return state

    def _mode(self, lab_id: str, mode: str) -> dict:
        self.states[lab_id].update(mode=mode, service_mode=mode)
        return dict(self.states[lab_id])

    def _reset(self, lab_id: str) -> dict:
        self.states[lab_id].update(solved=False, solved_at=None, evidence=None, observations=0, blocked=0,
                                   last_reset_at=_now(), generation=self.states[lab_id].get("generation", 1) + 1)
        return {**self.states[lab_id], "ok": True, "problems": []}

    def launch(self, lab_id: str) -> dict:
        return self._mode(lab_id, "vulnerable")

    def set_mode(self, lab_id: str, mode: str) -> dict:
        return self._mode(lab_id, mode)

    def reset(self, lab_id: str) -> dict:
        return self._reset(lab_id)

    def reset_all(self) -> dict:
        return {"ok": True, "problems": [], "labs": [self._reset(lab_id) for lab_id in self.states]}

    def mode_all(self, mode: str) -> dict:
        return {"ok": True, "problems": [], "labs": [self._mode(lab_id, mode) for lab_id in self.states]}

    def environment(self) -> dict:
        services = {}
        for name, (health, variable_binding) in self.SERVICES.items():
            labs = {s["id"]: {"mode": s["mode"], "seeded": True} for s in self.states.values() if s["service"] == name}
            services[name] = {
                "health": {"ok": True, "service": name, **health, "xpath_version": "1.0"},
                "info": {"service": name, **health, "xpath_version": "1.0", "variable_binding": variable_binding,
                         "parser": {"resolve_entities": False, "load_dtd": False, "network": False,
                                    "doctype": "rejected", "max_body_bytes": 65536, "max_document_bytes": 4194304,
                                    "extension_functions": "none"},
                         "process": {"uid": 10001, "read_only_root": True, "egress": False}},
                "status": {"service": name, "labs": labs}, "errors": {}}
        return {"services": services, "portal": {"reachable": self.portal_reachable, "checked_at": _now()}}


def build_app(database_path: Path | None = None, **overrides):
    """The academy wired to the offline validator. Paths default to app/labs, app/docs and app/."""
    if database_path is None:
        database_path = Path(tempfile.mkdtemp(prefix="xpath-academy-preview-")) / "academy.db"
    settings = load_settings(secret_key=secrets.token_hex(32), database_path=Path(database_path),
                             validator_url="http://offline.invalid", academy_token="preview", **overrides)
    return create_app(settings, validator=OfflineValidator(settings.labs_dir))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the academy with an offline validator (screenshots).")
    parser.add_argument("--host", default="127.0.0.1", help="loopback address to bind (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--database", type=Path, default=None, help="progress database (default: a temp file)")
    args = parser.parse_args(argv)
    if args.host not in LOOPBACK:
        print("The preview binds to the loopback interface only (127.0.0.1, localhost or ::1).", file=sys.stderr)
        return 2
    from werkzeug.serving import make_server

    app = build_app(args.database)
    server = make_server(args.host, args.port, app, threaded=True)
    print(f"Academy preview (offline validator) on http://{args.host}:{args.port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
