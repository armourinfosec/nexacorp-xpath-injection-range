"""Validator state (SQLite): per-lab mode, per-reset seed, completion, counters and the observation log.

Times are stored as UNIX timestamps (REAL) so "observed after the last reset" is an exact comparison;
the API formats them as ISO 8601 UTC.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS lab_state (
    lab_id         TEXT PRIMARY KEY,
    service        TEXT NOT NULL,
    mode           TEXT NOT NULL,
    seed           TEXT,                        -- JSON {name: value}; NULL until the lab is first seeded
    generation     INTEGER NOT NULL DEFAULT 0,
    needs_seed     INTEGER NOT NULL DEFAULT 1,  -- the service must receive the stored seed
    last_reset_at  REAL,
    seeded_at      REAL,
    solved_at      REAL,
    evidence       TEXT,
    attempts       INTEGER NOT NULL DEFAULT 0,  -- observations since the reset
    blocked        INTEGER NOT NULL DEFAULT 0,  -- ... of which ran against the patched build
    oracle_hits    INTEGER NOT NULL DEFAULT 0,  -- blind-use: vulnerable oracle requests since the reset
    oracle_errors  INTEGER NOT NULL DEFAULT 0   -- ... of which raised an evaluation error
);
CREATE TABLE IF NOT EXISTS observations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    lab_id          TEXT NOT NULL,
    generation      INTEGER NOT NULL,
    ts              REAL NOT NULL,
    op              TEXT NOT NULL,
    trigger         TEXT NOT NULL,
    actor           TEXT NOT NULL DEFAULT '',
    request_ref     TEXT NOT NULL DEFAULT '',
    service_mode    TEXT NOT NULL DEFAULT '',
    status          INTEGER NOT NULL DEFAULT 0,
    selected        TEXT NOT NULL DEFAULT '[]',
    error_kind      TEXT,
    event           TEXT,
    expression      TEXT NOT NULL DEFAULT '',
    inputs_summary  TEXT NOT NULL DEFAULT '',
    output_excerpt  TEXT NOT NULL DEFAULT '',
    outcome         TEXT NOT NULL,
    summary         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_obs_lab ON observations (lab_id, id DESC);
"""

_LAB_COLUMNS = {"service", "mode", "seed", "generation", "needs_seed", "last_reset_at", "seeded_at", "solved_at",
                "evidence", "attempts", "blocked", "oracle_hits", "oracle_errors"}


def iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store:
    def __init__(self, path: Path, keep_observations: int = 200):
        self.path = Path(path)
        self.keep = keep_observations
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        with self._connect() as db:
            db.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        return db

    # ------------------------------------------------------------------ lab state
    @staticmethod
    def _decode(row) -> dict:
        data = dict(row)
        data["seed"] = json.loads(data["seed"]) if data["seed"] else None
        data["needs_seed"] = bool(data["needs_seed"])
        data["solved"] = data["solved_at"] is not None
        return data

    def get(self, lab_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM lab_state WHERE lab_id = ?", (lab_id,)).fetchone()
        return self._decode(row) if row else None

    def create(self, lab_id: str, service: str, mode: str) -> None:
        with self.lock, self._connect() as db:
            db.execute("INSERT OR IGNORE INTO lab_state (lab_id, service, mode) VALUES (?, ?, ?)",
                       (lab_id, service, mode))

    def update(self, lab_id: str, **fields) -> None:
        unknown = set(fields) - _LAB_COLUMNS
        if unknown:
            raise KeyError(f"unknown lab_state columns {sorted(unknown)}")
        if not fields:
            return
        values = []
        for key, value in fields.items():
            if key == "seed" and value is not None:
                value = json.dumps(value, sort_keys=True)
            elif isinstance(value, bool):
                value = int(value)
            values.append(value)
        columns = ", ".join(f"{key} = ?" for key in fields)
        with self.lock, self._connect() as db:
            db.execute(f"UPDATE lab_state SET {columns} WHERE lab_id = ?", (*values, lab_id))

    def increment(self, lab_id: str, **deltas: int) -> None:
        deltas = {k: int(v) for k, v in deltas.items() if v}
        if not deltas:
            return
        if set(deltas) - {"attempts", "blocked", "oracle_hits", "oracle_errors"}:
            raise KeyError("only counters can be incremented")
        columns = ", ".join(f"{key} = {key} + ?" for key in deltas)
        with self.lock, self._connect() as db:
            db.execute(f"UPDATE lab_state SET {columns} WHERE lab_id = ?", (*deltas.values(), lab_id))

    def rotate(self, lab_id: str, seed: dict, now: float) -> None:
        """A reset: new per-reset values (to be pushed), completion, counters and observations cleared."""
        with self.lock, self._connect() as db:
            db.execute(
                "UPDATE lab_state SET seed = ?, generation = generation + 1, needs_seed = 1, last_reset_at = ?, "
                "solved_at = NULL, evidence = NULL, attempts = 0, blocked = 0, oracle_hits = 0, oracle_errors = 0 "
                "WHERE lab_id = ?", (json.dumps(seed, sort_keys=True), now, lab_id))
            db.execute("DELETE FROM observations WHERE lab_id = ?", (lab_id,))

    def mark_solved(self, lab_id: str, at: float, evidence: str) -> bool:
        """Record the first solve since the reset. Returns True when this call recorded it."""
        with self.lock, self._connect() as db:
            cur = db.execute("UPDATE lab_state SET solved_at = ?, evidence = ? WHERE lab_id = ? AND solved_at IS NULL",
                             (at, evidence[:500], lab_id))
            return cur.rowcount == 1

    # ------------------------------------------------------------------ observations
    def record(self, lab_id: str, generation: int, obs, outcome: str, summary: str) -> None:
        with self.lock, self._connect() as db:
            db.execute(
                "INSERT INTO observations (lab_id, generation, ts, op, trigger, actor, request_ref, service_mode, "
                "status, selected, error_kind, event, expression, inputs_summary, output_excerpt, outcome, summary) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (lab_id, generation, obs.time, obs.op, obs.trigger, obs.actor, obs.request_ref, obs.service_mode,
                 obs.status, json.dumps(obs.selected[:50]), obs.error_kind,
                 json.dumps(obs.event) if obs.event else None, obs.expression, obs.inputs_summary(),
                 obs.output_text[:400], outcome, summary[:500]))
            db.execute("DELETE FROM observations WHERE lab_id = ? AND id NOT IN "
                       "(SELECT id FROM observations WHERE lab_id = ? ORDER BY id DESC LIMIT ?)",
                       (lab_id, lab_id, self.keep))

    def clear_observations(self, lab_id: str) -> None:
        with self.lock, self._connect() as db:
            db.execute("DELETE FROM observations WHERE lab_id = ?", (lab_id,))

    def activity(self, lab_id: str, limit: int = 25) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT ts, op, trigger, service_mode, status, outcome, summary FROM observations "
                "WHERE lab_id = ? ORDER BY id DESC LIMIT ?", (lab_id, limit)).fetchall()
        return [{"time": iso(r["ts"]), "op": r["op"], "trigger": r["trigger"], "mode": r["service_mode"] or None,
                 "blocked": r["outcome"] == "blocked", "status": r["status"], "outcome": r["outcome"],
                 "summary": r["summary"]} for r in rows]

    def expressions(self, lab_id: str, limit: int = 8) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT ts, expression, service_mode FROM observations WHERE lab_id = ? AND expression != '' "
                "ORDER BY id DESC LIMIT ?", (lab_id, limit)).fetchall()
        return [{"time": iso(r["ts"]), "expression": r["expression"], "mode": r["service_mode"] or None}
                for r in rows]

    def count(self, lab_id: str) -> int:
        with self._connect() as db:
            return int(db.execute("SELECT COUNT(*) FROM observations WHERE lab_id = ?", (lab_id,)).fetchone()[0])
