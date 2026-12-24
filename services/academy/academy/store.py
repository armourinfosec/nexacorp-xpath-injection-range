"""Progress (SQLite): lab status, solve dates, revealed hints and an activity log.

Progress belongs to the learner and survives environment resets; only "Reset all progress" (or a lab's "Clear
progress") clears it.

Clearing progress does not reset the labs, so the validator keeps reporting a cleared lab as solved in its current
generation. `progress_cleared` keeps, per lab, what the validator reported when its progress was cleared: the lab's
generation and that generation's solve. A solve is identified by the validator's generation and its solve time, and
the cleared solve, or an earlier one, is never recorded again (by the pages, the solve timer's check or the solve
messages); a new solve after the clear counts as usual. When the validator could not be asked at the clear, no
generation is known and the time of the clear decides instead. A clear's record is written only by that clear: later
readings never change it.

Every write that records a solve reads the markers inside its own write transaction (BEGIN IMMEDIATE), so a clear
made in the other gunicorn process cannot slip in between that check and the write.
"""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS lab_progress (
    lab_id          TEXT PRIMARY KEY,
    status          TEXT NOT NULL DEFAULT 'not_started',   -- not_started | in_progress | solved
    started_at      TEXT,
    solved_at       TEXT,
    solved_evidence TEXT,
    last_reset_at   TEXT,
    resets          INTEGER NOT NULL DEFAULT 0,
    hints_revealed  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS activity (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      TEXT NOT NULL,
    lab_id  TEXT,
    kind    TEXT NOT NULL,
    detail  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_activity_id ON activity (id DESC);
"""
# Also created by the solve messages' store (the same database), which leaves cleared solves out. A database from
# before it simply gains the table and keeps its progress.
CLEARED_SCHEMA = """
CREATE TABLE IF NOT EXISTS progress_cleared (
    lab_id     TEXT PRIMARY KEY,            -- a lab id, or '*' (a "Reset all progress", for labs it read nothing of)
    generation INTEGER,                     -- the lab's generation at the clear (NULL: the validator was not asked)
    solved     INTEGER NOT NULL DEFAULT 0,  -- 1: that generation was solved then, and its solve is the one cleared
    solved_at  TEXT,                        -- that solve's time, as the validator reported it
    cleared_at TEXT NOT NULL                -- when the progress was cleared
);
"""
EMPTY = {"status": "not_started", "started_at": None, "solved_at": None, "solved_evidence": None,
         "last_reset_at": None, "resets": 0, "hints_revealed": 0}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _epoch(value) -> float | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).timestamp()


def _generation(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _reading(state) -> tuple[int | None, int, str | None]:
    """(generation, solved, solved_at) of what the validator reported for a lab at the clear: its lab state, or just
    the generation whose solve is cleared; anything else is "not known"."""
    if isinstance(state, dict):
        generation = _generation(state.get("generation"))
        solved = bool(state.get("solved")) and generation is not None
        return generation, int(solved), (state.get("solved_at") or None) if solved else None
    if _generation(state) is not None:
        return state, 1, None
    return None, 0, None


def cleared_markers(db: sqlite3.Connection) -> dict[str, sqlite3.Row]:
    return {row["lab_id"]: row for row in db.execute("SELECT * FROM progress_cleared")}


def solve_was_cleared(markers: dict, lab_id: str, generation, solved_at) -> bool:
    """True when this solve (the lab, the validator's generation and its solve time) is the one the learner cleared,
    or an earlier one, so it must not be recorded or announced again. A lab's own marker (its last "Clear progress")
    comes first; '*' covers the labs a "Reset all progress" had no reading of."""
    marker = markers.get(lab_id) or markers.get("*")
    if marker is None:
        return False
    solved, cleared = _epoch(solved_at), _epoch(marker["cleared_at"])
    before_the_clear = solved is None or cleared is None or solved <= cleared
    generation, cleared_generation = _generation(generation), _generation(marker["generation"])
    if generation is None or cleared_generation is None:
        return before_the_clear              # no generations to compare: the time of the clear decides
    if generation > cleared_generation:
        return False                         # the lab was reset after the clear: a new solve
    if generation == cleared_generation:
        if not marker["solved"]:
            return False                     # not solved when cleared: this solve came after the clear
        if solved is not None and solved == _epoch(marker["solved_at"]):
            return True                      # the cleared solve itself
        # The validator records one solve per generation, so another solve time in this generation means it started
        # its numbering again (its data was removed): the time of the clear decides.
        return before_the_clear
    # An older generation: a reading from before a reset, solved before the clear, unless the validator started its
    # numbering again since, which only a solve made after the clear can show.
    return before_the_clear


class ProgressStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as db:
            db.executescript(SCHEMA + CLEARED_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        return db

    # -- reads ---------------------------------------------------------------
    def progress(self, lab_id: str) -> dict:
        with self._connect() as db:
            row = db.execute("SELECT * FROM lab_progress WHERE lab_id = ?", (lab_id,)).fetchone()
        return dict(row) if row else {"lab_id": lab_id, **EMPTY}

    def all_progress(self) -> dict[str, dict]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM lab_progress").fetchall()
        return {row["lab_id"]: dict(row) for row in rows}

    def activity(self, limit: int = 50, lab_id: str | None = None) -> list[dict]:
        with self._connect() as db:
            if lab_id:
                rows = db.execute("SELECT * FROM activity WHERE lab_id = ? ORDER BY id DESC LIMIT ?",
                                  (lab_id, limit)).fetchall()
            else:
                rows = db.execute("SELECT * FROM activity ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(row) for row in rows]

    def is_cleared(self, lab_id: str, generation=None, solved_at=None) -> bool:
        with self._connect() as db:
            return solve_was_cleared(cleared_markers(db), lab_id, generation, solved_at)

    # -- writes --------------------------------------------------------------
    @staticmethod
    def _ensure(db: sqlite3.Connection, lab_id: str) -> None:
        db.execute("INSERT OR IGNORE INTO lab_progress (lab_id) VALUES (?)", (lab_id,))

    def log(self, lab_id: str | None, kind: str, detail: str = "") -> None:
        with self._lock, self._connect() as db:
            db.execute("INSERT INTO activity (ts, lab_id, kind, detail) VALUES (?, ?, ?, ?)",
                       (now_iso(), lab_id, kind, detail[:500]))

    def mark_started(self, lab_id: str) -> bool:
        with self._lock, self._connect() as db:
            self._ensure(db, lab_id)
            cur = db.execute("UPDATE lab_progress SET status = 'in_progress', started_at = COALESCE(started_at, ?) "
                             "WHERE lab_id = ? AND status = 'not_started'", (now_iso(), lab_id))
            return cur.rowcount == 1

    def mark_reset(self, lab_id: str) -> None:
        with self._lock, self._connect() as db:
            self._ensure(db, lab_id)
            ts = now_iso()
            db.execute("UPDATE lab_progress SET last_reset_at = ?, resets = resets + 1, "
                       "started_at = COALESCE(started_at, ?), "
                       "status = CASE WHEN status = 'not_started' THEN 'in_progress' ELSE status END "
                       "WHERE lab_id = ?", (ts, ts, lab_id))

    def mark_solved(self, lab_id: str, evidence: str | None, solved_at: str | None = None,
                    generation: int | None = None) -> bool:
        """Record the first solve the validator reports (in the lab's `generation`, at `solved_at`). Returns True when
        this call recorded it; a solve the learner cleared (see progress_cleared) is never recorded again."""
        with self._lock, self._connect() as db:
            # The markers are read and the solve written in one write transaction. The dashboard runs in two processes
            # and self._lock covers only this one, so a clear in the other process could otherwise commit between the
            # check and the write, and the write would put the cleared solve back.
            db.execute("BEGIN IMMEDIATE")
            if solve_was_cleared(cleared_markers(db), lab_id, generation, solved_at):
                return False
            self._ensure(db, lab_id)
            row = db.execute("SELECT status FROM lab_progress WHERE lab_id = ?", (lab_id,)).fetchone()
            if row["status"] == "solved":
                return False
            ts = solved_at or now_iso()
            db.execute("UPDATE lab_progress SET status = 'solved', solved_at = ?, solved_evidence = ?, "
                       "started_at = COALESCE(started_at, ?) WHERE lab_id = ?",
                       (ts, (evidence or "")[:500], ts, lab_id))
            db.execute("INSERT INTO activity (ts, lab_id, kind, detail) VALUES (?, ?, 'solved', ?)",
                       (now_iso(), lab_id, (evidence or "Completion condition met")[:500]))
            return True

    def reveal_hint(self, lab_id: str, total_hints: int) -> int:
        """Reveal the next hint; returns how many hints are now revealed."""
        with self._lock, self._connect() as db:
            self._ensure(db, lab_id)
            revealed = db.execute("SELECT hints_revealed FROM lab_progress WHERE lab_id = ?",
                                  (lab_id,)).fetchone()["hints_revealed"]
            if revealed < total_hints:
                revealed += 1
                ts = now_iso()
                db.execute("UPDATE lab_progress SET hints_revealed = ?, started_at = COALESCE(started_at, ?), "
                           "status = CASE WHEN status = 'not_started' THEN 'in_progress' ELSE status END "
                           "WHERE lab_id = ?", (revealed, ts, lab_id))
                db.execute("INSERT INTO activity (ts, lab_id, kind, detail) VALUES (?, ?, 'hint', ?)",
                           (ts, lab_id, f"Revealed hint {revealed} of {total_hints}"))
            return revealed

    def reset_progress(self, lab_id: str | None = None, seen: dict | None = None) -> None:
        """Clear one lab's progress (or all of it). `seen` maps labs to what the validator reported for them when the
        learner cleared (their lab state: generation, solved, solved_at); that solve, and any earlier one, stays
        cleared. A lab missing from it, or no `seen` at all (the validator could not be asked), is cleared up to the
        time of the clear. The labs themselves are not touched."""
        ts = now_iso()
        seen = seen or {}
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if lab_id:
                db.execute("DELETE FROM lab_progress WHERE lab_id = ?", (lab_id,))
                db.execute("DELETE FROM activity WHERE lab_id = ?", (lab_id,))
                markers = {lab_id: seen.get(lab_id)}
            else:
                db.execute("DELETE FROM lab_progress")
                db.execute("DELETE FROM activity")
                db.execute("DELETE FROM progress_cleared")
                markers = {"*": None, **seen}
            db.executemany("INSERT OR REPLACE INTO progress_cleared (lab_id, generation, solved, solved_at, cleared_at) "
                           "VALUES (?, ?, ?, ?, ?)", [(lab, *_reading(state), ts) for lab, state in markers.items()])
            db.execute("INSERT INTO activity (ts, lab_id, kind, detail) VALUES (?, ?, 'progress-reset', ?)",
                       (ts, lab_id, "Progress cleared"))
