"""Solve notification: the /__solve/ contract of templates/solve-notification.md.

The academy serves /__solve/ itself; the gateway proxies the NexaCorp Portal origin's /__solve/ here too.

How a solve is *decided* does not change: the validator decides, and the academy mirrors its verdicts into the
progress store (`sync_states`, the same check the pages run). What is new is *when* that check runs: a timer
every 2 s, in one academy process only (a file lock elects it), so a solve reaches /__solve/events whether or not
an academy page is open. Solves and the in-app switch live in the academy's SQLite store, which every process and
stream reads; nothing is kept in per-process queues.

A solve whose progress the learner cleared (store.py, progress_cleared) is not stored again, replayed or sent to an
open stream. Storing a solve and reading solves to send check the clear in the same transaction (BEGIN IMMEDIATE),
so a clear made in the other gunicorn process lands before or after that, never in between.

/__solve/ is outside CSRF and session handling: it changes nothing but these messages, and JSON-only POST is what
keeps another site from flipping the switch with a plain form.
"""
from __future__ import annotations

import fcntl
import json
import logging
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from flask import Blueprint, Response, current_app, request, stream_with_context

from .store import CLEARED_SCHEMA, cleared_markers, solve_was_cleared

log = logging.getLogger("academy.solve")

PREFIX = "/__solve/"
TIMER_SECONDS = 2.0          # the server-side check: a solve reaches the stream within about 3 s
STREAM_POLL_SECONDS = 0.5    # how often a stream reads the shared store (settings follow within a second)
KEEPALIVE_SECONDS = 15
REPLAY_SECONDS = 600         # a stream replays the solves of the last 10 minutes on connect
STATIC_DIR = Path(__file__).resolve().parent / "solve_static"
STATIC_FILES = {"notify.js": "text/javascript; charset=utf-8", "notify.css": "text/css; charset=utf-8",
                "notify-worker.js": "text/javascript; charset=utf-8"}
STATIC_CACHE_CONTROL = "max-age=3600"   # not a revalidation per page load in the learner's proxy history

SCHEMA = """
CREATE TABLE IF NOT EXISTS solve_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS solve_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    lab        TEXT NOT NULL,
    generation INTEGER NOT NULL,
    title      TEXT NOT NULL,
    solved_at  TEXT NOT NULL,
    UNIQUE (lab, generation)
);
CREATE TABLE IF NOT EXISTS solve_generations (
    lab        TEXT PRIMARY KEY,
    generation INTEGER NOT NULL
);
"""

bp = Blueprint("solve", __name__)


# ------------------------------------------------------------------------------------------ shared store
class SolveStore:
    """The in-app switch and the recorded solves, in the academy's SQLite database."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(SCHEMA + CLEARED_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    # the switch ------------------------------------------------------------------------------------------
    def in_app(self) -> bool:
        with self._connect() as db:
            row = db.execute("SELECT value FROM solve_settings WHERE key = 'in_app'").fetchone()
        return True if row is None else row["value"] == "true"   # a fresh range starts On

    def set_in_app(self, value: bool) -> None:
        with self._connect() as db:
            db.execute("INSERT INTO solve_settings (key, value) VALUES ('in_app', ?) "
                       "ON CONFLICT (key) DO UPDATE SET value = excluded.value", ("true" if value else "false",))

    # solves ----------------------------------------------------------------------------------------------
    def set_generations(self, generations: dict[str, int]) -> None:
        with self._connect() as db:
            db.executemany("INSERT INTO solve_generations (lab, generation) VALUES (?, ?) "
                           "ON CONFLICT (lab) DO UPDATE SET generation = excluded.generation",
                           list(generations.items()))

    def record(self, lab: str, generation: int, title: str, solved_at: str) -> bool:
        """Record a solve once per lab generation, unless the learner cleared it. True when it is new."""
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")        # the check and the write: one transaction (see the module docstring)
            if solve_was_cleared(cleared_markers(db), lab, generation, solved_at):
                return False
            cur = db.execute("INSERT OR IGNORE INTO solve_events (lab, generation, title, solved_at) "
                             "VALUES (?, ?, ?, ?)", (lab, generation, title, solved_at))
            return cur.rowcount == 1

    def last_id(self) -> int:
        with self._connect() as db:
            return db.execute("SELECT COALESCE(MAX(id), 0) FROM solve_events").fetchone()[0]

    def current(self, after_id: int = 0, since: str | None = None) -> list[dict]:
        """Solves of each lab's *current* generation, oldest first (a reset makes older ones stale), leaving out the
        solves the learner cleared since they were stored."""
        query = ("SELECT e.id, e.lab, e.generation, e.title, e.solved_at FROM solve_events e "
                 "LEFT JOIN solve_generations g ON g.lab = e.lab "
                 "WHERE e.id > ? AND (g.generation IS NULL OR g.generation = e.generation)")
        params: list = [after_id]
        if since is not None:
            query += " AND e.solved_at >= ?"
            params.append(since)
        query += " ORDER BY e.solved_at, e.id"
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")        # the clears and the solves: read in one transaction
            markers = cleared_markers(db)
            rows = [dict(r) for r in db.execute(query, params)]
        return [r for r in rows if not solve_was_cleared(markers, r["lab"], r["generation"], r["solved_at"])]


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------------------------------ the check
def sync_states(progress_store, catalog, states: dict[str, dict] | None, solve_store: SolveStore | None = None) -> None:
    """The academy's mirror of the validator's verdicts (first solves and started labs), and, for the solve
    feed, each lab's generation and its current solve. Nothing here decides a solve."""
    if not states:
        return
    known = catalog.by_id
    generations = {}
    for lab_id, state in states.items():
        if lab_id not in known:
            continue
        if isinstance(state.get("generation"), int):
            generations[lab_id] = state["generation"]
        if state.get("solved"):
            progress_store.mark_solved(lab_id, state.get("evidence"), state.get("solved_at"),
                                       generation=state.get("generation"))
        elif (state.get("observations") or 0) > 0:
            progress_store.mark_started(lab_id)
    if solve_store is None:
        return
    solve_store.set_generations(generations)
    for lab_id, state in states.items():
        if lab_id in known and state.get("solved") and state.get("solved_at") and lab_id in generations:
            if solve_store.record(lab_id, generations[lab_id], known[lab_id].title, state["solved_at"]):
                log.info("solve recorded: %s generation %s", lab_id, generations[lab_id])


class SolveTimer(threading.Thread):
    """Runs the check every TIMER_SECONDS in exactly one academy process (an exclusive lock on a file next to the
    database elects it; the other processes keep trying, so a restarted process can take over)."""

    def __init__(self, app, lock_path: Path, interval: float = TIMER_SECONDS):
        super().__init__(name="solve-timer", daemon=True)
        self.app = app
        self.lock_path = Path(lock_path)
        self.interval = interval
        self.stop_event = threading.Event()
        self._lock_file = None

    def _acquire(self) -> bool:
        try:
            self._lock_file = open(self.lock_path, "a+")
            fcntl.flock(self._lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            if self._lock_file is not None:
                self._lock_file.close()
                self._lock_file = None
            return False

    def run(self) -> None:
        while not self.stop_event.is_set() and not self._acquire():
            self.stop_event.wait(10)
        while not self.stop_event.is_set():
            try:
                tick(self.app)
            except Exception:  # the timer keeps running whatever the validator answers
                log.exception("solve check failed")
            self.stop_event.wait(self.interval)


def tick(app) -> None:
    """One run of the check: read the validator's lab states and mirror them."""
    ext = app.extensions
    try:
        overview = ext["validator"].labs()
    except Exception:  # validator unreachable: nothing to mirror this time
        return
    states = {lab["id"]: lab for lab in overview.get("labs", []) if isinstance(lab, dict) and "id" in lab}
    sync_states(ext["store"], ext["catalog"], states, ext["solve_store"])


# ------------------------------------------------------------------------------------------ the contract
def _store() -> SolveStore:
    return current_app.extensions["solve_store"]


def _academy_url(lab: str) -> str:
    """The lab's academy page on the address this request came to: the academy's own port, or, for requests the
    gateway forwards from the NexaCorp Portal origin (X-Solve-Surface: app), the dashboard's published port."""
    host_header = request.host or "127.0.0.1"
    if host_header.startswith("["):
        host, _, port = host_header.partition("]")
        host, port = host + "]", port.lstrip(":")
    else:
        host, _, port = host_header.partition(":")
    if request.headers.get("X-Solve-Surface") == "app" or not port:
        port = str(current_app.extensions["settings"].public_dashboard_port)
    return f"http://{host}:{port}/labs/{lab}"


def _plain(status: int, text: str) -> Response:
    return Response(text, status=status, mimetype="text/plain")


@bp.get(PREFIX + "<name>")
def static_file(name: str):
    if name == "settings":
        return settings_get()
    if name == "events":
        return events()
    if name not in STATIC_FILES or not (STATIC_DIR / name).is_file():
        return _plain(404, "not found\n")
    response = Response((STATIC_DIR / name).read_bytes(), mimetype=STATIC_FILES[name].split(";")[0])
    response.headers["Content-Type"] = STATIC_FILES[name]
    response.headers["Cache-Control"] = STATIC_CACHE_CONTROL
    return response


def settings_get():
    return Response(json.dumps({"in_app": _store().in_app()}), mimetype="application/json")


@bp.post(PREFIX + "settings")
def settings_post():
    if (request.mimetype or "").lower() != "application/json":
        return _plain(415, "send application/json\n")
    try:
        body = json.loads(request.get_data(cache=False) or b"{}")
    except ValueError:
        body = None
    if not isinstance(body, dict) or not isinstance(body.get("in_app"), bool):
        return _plain(400, '{"in_app": true|false}\n')
    _store().set_in_app(body["in_app"])
    return Response(status=204)


def _refresh_generations(store: SolveStore) -> None:
    """Read each lab's current generation from the validator when a stream connects, so a reset made in the last
    timer interval already keeps that lab's earlier solve out of the replay (only generations; nothing is decided
    or recorded here)."""
    try:
        overview = current_app.extensions["validator"].labs()
    except Exception:  # validator unreachable: the timer's last reading stands
        return
    store.set_generations({lab["id"]: lab["generation"] for lab in overview.get("labs", [])
                           if isinstance(lab, dict) and "id" in lab and isinstance(lab.get("generation"), int)})


def events():
    store = _store()
    _refresh_generations(store)
    replay = store.current(since=iso(time.time() - REPLAY_SECONDS))
    last_id = max([s["id"] for s in replay] + [store.last_id()])
    in_app = store.in_app()
    base_url = _academy_url("__LAB__")     # this request's address, fixed before the stream starts

    def public(solve: dict) -> dict:
        return {"lab": solve["lab"], "title": solve["title"], "generation": solve["generation"],
                "solved_at": solve["solved_at"], "academy_url": base_url.replace("__LAB__", solve["lab"])}

    def frame(name: str, data: dict) -> str:
        return f"event: {name}\ndata: {json.dumps(data)}\n\n"

    def generate():
        nonlocal last_id, in_app
        yield frame("settings", {"in_app": in_app})
        for solve in replay:
            yield frame("solved", public(solve))
        quiet_since = time.monotonic()
        while True:
            time.sleep(STREAM_POLL_SECONDS)
            sent = False
            now_in_app = store.in_app()
            if now_in_app != in_app:
                in_app = now_in_app
                yield frame("settings", {"in_app": in_app})
                sent = True
            for solve in store.current(after_id=last_id):
                last_id = max(last_id, solve["id"])
                yield frame("solved", public(solve))
                sent = True
            if sent:
                quiet_since = time.monotonic()
            elif time.monotonic() - quiet_since >= KEEPALIVE_SECONDS:
                yield ": keepalive\n\n"
                quiet_since = time.monotonic()

    response = Response(stream_with_context(generate()), mimetype="text/event-stream")
    response.headers["Content-Type"] = "text/event-stream; charset=utf-8"
    response.headers["Cache-Control"] = "no-cache"
    response.headers["X-Accel-Buffering"] = "no"
    return response


@bp.route(PREFIX + "<path:rest>", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
def not_found(rest: str):
    return _plain(404, "not found\n")


@bp.route(PREFIX.rstrip("/"), methods=["GET", "POST"])
@bp.route(PREFIX, methods=["GET", "POST"])
def not_found_root():
    return _plain(404, "not found\n")
