"""Server-side sessions, CSRF, personal API tokens, actors and role gates."""
from __future__ import annotations

import functools
import hashlib
import hmac
import json
import secrets
import time
from urllib.parse import urlsplit

from flask import abort, current_app, g, jsonify, redirect, request, url_for

from . import db
from .config import SESSION_COOKIE, SESSION_LIFETIME

# Roles that open a gated area. A user needs any one of the listed roles.
GATES = {
    "customers": ("crm-read",),
    "analytics": ("analytics",),
    "reports": ("report-author",),
    "audit": ("audit-viewer",),
    "identity": ("it-admin", "hr-director"),
    "onboarding": ("manager",),
}


class CsrfError(Exception):
    """A state-changing request without a valid CSRF token."""


# ------------------------------------------------------------------------------------------ actors
def employee_actor(account: dict) -> dict:
    return {
        "id": str(account.get("id") or ""),
        "kind": "employee",
        "employee": str(account.get("employee") or ""),
        "username": str(account.get("username") or ""),
        "display": str(account.get("display") or account.get("username") or ""),
        "roles": [str(r) for r in (account.get("roles") or ["employee"])],
    }


def customer_actor(account: dict) -> dict:
    return {
        "id": str(account.get("id") or ""),
        "kind": "customer",
        "customer": str(account.get("customer") or ""),
        "number": str(account.get("number") or ""),
        "display": str(account.get("company") or account.get("display") or ""),
        "roles": ["customer"],
    }


def current_actor() -> dict | None:
    return g.get("actor")


def actor_id() -> str | None:
    actor = current_actor()
    return actor.get("id") if actor else None


def has_role(*roles: str) -> bool:
    actor = current_actor()
    if not actor or actor.get("kind") != "employee":
        return False
    held = set(actor.get("roles") or [])
    return any(r in held for r in roles)


def can(gate: str) -> bool:
    return has_role(*GATES[gate])


def clearance(actor: dict | None = None) -> str:
    actor = actor if actor is not None else current_actor()
    if not actor or actor.get("kind") != "employee":
        return "public"
    roles = set(actor.get("roles") or [])
    if "executive" in roles:
        return "restricted"
    if "manager" in roles:
        return "confidential"
    return "internal"


# ---------------------------------------------------------------------------------------- sessions
def _now() -> int:
    return int(time.time())


def load_session() -> None:
    g.sess = None
    g.actor = None
    g.profile = {}
    g.cookie_op = None
    sid = request.cookies.get(SESSION_COOKIE, "")
    if not sid or len(sid) > 128:
        return
    row = db.one("SELECT * FROM sessions WHERE id = ? AND expires > ?", (sid, _now()))
    if row is None:
        g.cookie_op = ("clear", None)
        return
    g.sess = {
        "id": row["id"],
        "csrf": row["csrf"],
        "data": json.loads(row["data"] or "{}"),
        "expires": row["expires"],
    }
    if row["actor"]:
        g.actor = json.loads(row["actor"])
        g.profile = json.loads(row["profile"] or "{}")


def _create(actor: dict | None, profile: dict | None = None, data: dict | None = None) -> dict:
    now = _now()
    db.execute("DELETE FROM sessions WHERE expires <= ?", (now,))
    sid = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO sessions (id, actor, actor_id, profile, csrf, data, created, expires) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (sid, json.dumps(actor) if actor else None, actor.get("id") if actor else None,
         json.dumps(profile or {}), csrf, json.dumps(data or {}), now, now + SESSION_LIFETIME),
    )
    g.sess = {"id": sid, "csrf": csrf, "data": data or {}, "expires": now + SESSION_LIFETIME}
    g.actor = actor
    g.profile = profile or {}
    g.cookie_op = ("set", sid)
    return g.sess


def ensure_session() -> dict:
    if g.get("sess") is None:
        _create(None)
    return g.sess


def start_session(actor: dict, profile: dict | None = None) -> None:
    """Sign in: always a fresh session id (no fixation), keeping pending messages."""
    old = g.get("sess")
    data = {"flashes": (old or {}).get("data", {}).get("flashes", [])}
    if old is not None:
        db.execute("DELETE FROM sessions WHERE id = ?", (old["id"],))
    _create(actor, profile, data)


def end_session() -> None:
    old = g.get("sess")
    if old is not None:
        db.execute("DELETE FROM sessions WHERE id = ?", (old["id"],))
    g.sess = None
    g.actor = None
    g.profile = {}
    g.cookie_op = ("clear", None)


def _save_data() -> None:
    sess = g.get("sess")
    if sess is not None:
        db.execute("UPDATE sessions SET data = ? WHERE id = ?", (json.dumps(sess["data"]), sess["id"]))


def apply_cookie(response):
    op = g.get("cookie_op")
    if not op:
        return response
    if op[0] == "set":
        response.set_cookie(SESSION_COOKIE, op[1], max_age=SESSION_LIFETIME, path="/", httponly=True,
                            samesite="Lax", secure=request.is_secure)
    else:
        response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="Lax")
    return response


def flash(message: str, category: str = "success") -> None:
    sess = ensure_session()
    sess["data"].setdefault("flashes", []).append([category, message])
    _save_data()


def pop_flashes() -> list:
    sess = g.get("sess")
    if not sess or not sess["data"].get("flashes"):
        return []
    items = sess["data"].pop("flashes")
    _save_data()
    return items


# -------------------------------------------------------------------------------------------- CSRF
def csrf_token() -> str:
    return ensure_session()["csrf"]


def check_csrf() -> None:
    sess = g.get("sess")
    sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
    if sess is None or not sent or not hmac.compare_digest(sent, sess["csrf"]):
        raise CsrfError()


# ------------------------------------------------------------------------------------- API tokens
def _token_hash(raw: str) -> str:
    key = current_app.config["SECRET_KEY"].encode()
    return hmac.new(key, raw.encode(), hashlib.sha256).hexdigest()


def create_token(actor: dict, name: str, source: str, lifetime: int) -> tuple[str, int]:
    raw = "nxc_" + secrets.token_urlsafe(30)
    now = _now()
    expires = now + lifetime
    db.execute(
        "INSERT INTO api_tokens (id, token_hash, name, prefix, actor, actor_id, source, created, expires) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("TOK-" + secrets.token_hex(6).upper(), _token_hash(raw), name[:80], raw[:10], json.dumps(actor),
         actor.get("id", ""), source, now, expires),
    )
    return raw, expires


def actor_for_token(raw: str) -> dict | None:
    if not raw or len(raw) > 200:
        return None
    row = db.one("SELECT * FROM api_tokens WHERE token_hash = ? AND expires > ?", (_token_hash(raw), _now()))
    if row is None:
        return None
    db.execute("UPDATE api_tokens SET last_used = ? WHERE id = ?", (_now(), row["id"]))
    return json.loads(row["actor"])


def tokens_for(actor_id_: str) -> list:
    return db.all_rows("SELECT * FROM api_tokens WHERE actor_id = ? AND expires > ? ORDER BY created DESC",
                       (actor_id_, _now()))


def revoke_token(token_id: str, actor_id_: str) -> bool:
    cur = db.execute("DELETE FROM api_tokens WHERE id = ? AND actor_id = ?", (token_id, actor_id_))
    return cur.rowcount > 0


def revoke(accounts: list[str] | None = None, everything: bool = False) -> int:
    if everything:
        n = db.execute("DELETE FROM sessions").rowcount
        return n + db.execute("DELETE FROM api_tokens").rowcount
    ids = [str(a) for a in (accounts or []) if isinstance(a, (str, int))][:500]
    if not ids:
        return 0
    marks = ",".join("?" for _ in ids)
    n = db.execute(f"DELETE FROM sessions WHERE actor_id IN ({marks})", ids).rowcount
    return n + db.execute(f"DELETE FROM api_tokens WHERE actor_id IN ({marks})", ids).rowcount


# -------------------------------------------------------------------------------------- decorators
def safe_next(target: str | None, default: str) -> str:
    if not target or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return default
    parts = urlsplit(target)
    if parts.scheme or parts.netloc:
        return default
    return target


def employee_required(view):
    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        actor = current_actor()
        if actor is None:
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        if actor.get("kind") != "employee":
            return redirect(url_for("account.home"))
        return view(*args, **kwargs)
    return wrapper


def gate_required(gate: str):
    def decorator(view):
        @functools.wraps(view)
        @employee_required
        def wrapper(*args, **kwargs):
            if not can(gate):
                abort(403)
            return view(*args, **kwargs)
        return wrapper
    return decorator


def customer_required(view):
    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        actor = current_actor()
        if actor is None or actor.get("kind") != "customer":
            return redirect(url_for("account.login"))
        return view(*args, **kwargs)
    return wrapper


def json_gate(gate: str):
    """Like gate_required, for JSON endpoints used by the portal's own scripts."""
    def decorator(view):
        @functools.wraps(view)
        def wrapper(*args, **kwargs):
            actor = current_actor()
            if actor is None or actor.get("kind") != "employee":
                return jsonify({"error": "Sign in to continue."}), 401
            if not can(gate):
                return jsonify({"error": "You don't have access to this resource."}), 403
            return view(*args, **kwargs)
        return wrapper
    return decorator
