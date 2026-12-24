"""Clearing progress sticks.

"Reset all progress" and a lab's "Clear progress" remove the learner's record. They do not reset the labs, so the
validator still reports a cleared lab as solved in its current generation; the solve timer's check (sync_states,
which also feeds /__solve/events) and every page load must not record that solve again, and no solve message may
announce it again. A solve is identified by the validator's generation and its solve time, so a new solve after the
clear counts as usual: in the next generation after a reset (even within the same second), or in the same generation
for a lab that was not solved when its progress was cleared.

The dashboard runs in two gunicorn processes: a clear handled by one of them must not slip in between the other's
check for a cleared solve and its write, for the progress and for the solve messages alike.
"""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timedelta, timezone

import pytest

from test_academy import LAB_COUNT, Env          # first: it puts the academy package on the path
from test_solve import read_events
from academy import create_app, solve, views  # noqa: E402
from academy import store as store_module  # noqa: E402
from academy.solve import SolveStore  # noqa: E402
from academy.store import ProgressStore  # noqa: E402

LAB = "basic-employee-directory"
OTHER = "auth-employee-signin"
PAGES = ("/", "/progress", f"/labs/{LAB}", f"/labs/{OTHER}", f"/labs/{LAB}/status", f"/labs/{OTHER}/status")


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


def ago(seconds: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")


def solve_lab(env, lab: str, at: str | None = None) -> None:
    """The validator reports the lab solved in its current generation (what the exploit does)."""
    env.validator.states[lab].update(solved=True, solved_at=at or ago(0), evidence="seen by the validator",
                                     observations=3)


def read_everything(env, *workers) -> None:
    """Everything that mirrors the validator's verdicts: the solve timer's check, then every page that records a
    solve, first with the pages' short cache as it is (a reading from before the clear), then read fresh. `workers`
    are more academy processes on the same database."""
    solve.tick(env.app)
    for fresh in (False, True):
        for app in (env.app, *workers):
            if fresh:
                app.extensions["cache"]["entries"].clear()
            client = app.test_client()
            for path in PAGES:
                assert client.get(path).status_code == 200, path
    solve.tick(env.app)


def status(env, lab: str) -> str:
    return env.store.progress(lab)["status"]


def feed(env) -> SolveStore:
    return env.app.extensions["solve_store"]


def csrf(env) -> str:
    """The session's CSRF token, from a page that records nothing."""
    env.get("/accounts")
    with env.client.session_transaction() as sess:
        return sess["csrf_token"]


def clear(env, lab: str | None = None) -> None:
    """Press "Reset all progress" on the Progress page, or a lab's "Clear progress"."""
    data = {"csrf_token": csrf(env)}
    if lab:
        data["lab_id"] = lab
    response = env.client.post("/progress/reset", data=data)
    assert response.status_code == 302


def replayed(env, monkeypatch) -> list[tuple[str, int]]:
    """What a page opened now is told: the solves a new /__solve/events stream sends, read up to its keepalive."""
    monkeypatch.setattr(solve, "KEEPALIVE_SECONDS", 0.6)
    monkeypatch.setattr(solve, "STREAM_POLL_SECONDS", 0.2)
    response = env.client.get("/__solve/events")
    sent = []
    try:
        while True:
            frames = read_events(response, 1)
            assert frames, "the stream sent nothing"
            name, data = frames[0]
            if data is None:
                return sent
            if name == "solved":
                sent.append((data["lab"], data["generation"]))
    finally:
        response.close()


def cleared_record(path) -> list[tuple]:
    db = sqlite3.connect(path)
    try:
        return db.execute("SELECT * FROM progress_cleared ORDER BY lab_id").fetchall()
    finally:
        db.close()


# ------------------------------------------------------------------------------------------ through the academy
def test_reset_all_progress_sticks_although_the_lab_is_still_solved(env, monkeypatch):
    solve_lab(env, LAB, at=ago(20))
    read_everything(env)
    assert status(env, LAB) == "solved"
    assert replayed(env, monkeypatch) == [(LAB, 1)]
    messages_before = feed(env).last_id()
    clear(env)
    for _ in range(2):
        read_everything(env)
        assert status(env, LAB) != "solved"
    assert f"0 of {LAB_COUNT} labs solved" in env.get("/progress")
    body = env.client.get(f"/labs/{LAB}/status").get_json()
    assert body["progress_status"] != "solved" and body["newly_solved"] is False
    # the lab itself was not reset: the validator still reports it solved, in the same generation
    assert body["solved"] is True
    assert env.validator.states[LAB]["solved"] and env.validator.states[LAB]["generation"] == 1
    assert [call for call in env.validator.calls if call[0] in ("reset", "reset-all")] == []
    # and no solve message is stored, sent or replayed again
    assert feed(env).last_id() == messages_before
    assert feed(env).current() == []
    assert replayed(env, monkeypatch) == []


def test_clearing_one_lab_sticks_and_keeps_the_others(env, monkeypatch):
    solve_lab(env, LAB, at=ago(20))
    solve_lab(env, OTHER, at=ago(15))
    read_everything(env)
    assert status(env, LAB) == status(env, OTHER) == "solved"
    clear(env, LAB)
    for _ in range(2):
        read_everything(env)
        assert status(env, LAB) != "solved"
        assert status(env, OTHER) == "solved"
    assert f"1 of {LAB_COUNT} labs solved" in env.get("/progress")
    assert env.client.get(f"/labs/{LAB}/status").get_json()["progress_status"] != "solved"
    assert replayed(env, monkeypatch) == [(OTHER, 1)]
    assert [call for call in env.validator.calls if call[0] in ("reset", "reset-all")] == []


def test_a_solve_the_dashboard_has_not_seen_yet_does_not_come_back_either(env, monkeypatch):
    solve_lab(env, LAB, at=ago(5))
    token = csrf(env)
    assert status(env, LAB) == "not_started" and feed(env).last_id() == 0   # no check or page has run since
    assert env.client.post("/progress/reset", data={"csrf_token": token}).status_code == 302
    read_everything(env)
    assert status(env, LAB) != "solved"
    assert feed(env).last_id() == 0
    assert replayed(env, monkeypatch) == []


def test_a_clear_in_the_same_second_as_the_solve(env, monkeypatch):
    """Solve, clear and solve again within one second (the validator's times are whole seconds). The generation tells
    the solves apart: the cleared one stays cleared, the new ones count."""
    second = ago(0)
    monkeypatch.setattr(store_module, "now_iso", lambda: second)     # the clear's own time: that second too
    solve_lab(env, LAB, at=second)
    read_everything(env)
    assert status(env, LAB) == "solved"
    clear(env)
    read_everything(env)
    assert status(env, LAB) != "solved"
    assert replayed(env, monkeypatch) == []
    solve_lab(env, OTHER, at=second)              # not solved when cleared: solved after the clear, in that second
    read_everything(env)
    assert status(env, OTHER) == "solved"
    assert env.post(f"/labs/{LAB}/reset").status_code == 302          # LAB's next generation...
    solve_lab(env, LAB, at=second)                                   # ...solved in that second again
    read_everything(env)
    assert status(env, LAB) == "solved"
    assert sorted(replayed(env, monkeypatch)) == [(OTHER, 1), (LAB, 2)]


def test_a_stale_read_of_an_older_generation_stays_cleared(env, monkeypatch):
    """The other academy process still holds the validator's answer from before a reset in its short cache, and
    any reading can lag behind: a solve of an older generation than the cleared one stays cleared."""
    monkeypatch.setattr(views, "LABS_TTL", 600.0)          # the other process's cached answer stays in use
    other_worker = create_app(env.settings, validator=env.validator)
    solve_lab(env, LAB, at=ago(30))
    read_everything(env, other_worker)
    assert status(env, LAB) == "solved"
    stale = dict(env.validator.states[LAB])
    assert env.post(f"/labs/{LAB}/reset").status_code == 302          # generation 2, not solved yet
    clear(env, LAB)
    assert other_worker.test_client().get("/").status_code == 200    # its cache: generation 1, solved
    assert status(env, LAB) != "solved"
    current = dict(env.validator.states[LAB])
    env.validator.states[LAB] = stale                                # a reading that lags behind the reset
    read_everything(env, other_worker)
    assert status(env, LAB) != "solved"
    assert replayed(env, monkeypatch) == []
    env.validator.states[LAB] = current
    solve_lab(env, LAB)                                              # solved in generation 2: a new solve
    read_everything(env, other_worker)
    assert status(env, LAB) == "solved"
    assert replayed(env, monkeypatch) == [(LAB, 2)]


def test_solving_again_after_a_reset_is_recorded(env, monkeypatch):
    solve_lab(env, LAB, at=ago(20))
    read_everything(env)
    clear(env)
    read_everything(env)
    assert status(env, LAB) != "solved"
    assert env.post(f"/labs/{LAB}/reset").status_code == 302          # a new generation of the lab
    read_everything(env)
    assert status(env, LAB) != "solved"
    solve_lab(env, LAB)
    assert env.client.get(f"/labs/{LAB}/status").get_json()["newly_solved"] is True
    read_everything(env)
    assert status(env, LAB) == "solved"
    assert replayed(env, monkeypatch) == [(LAB, 2)]
    clear(env, LAB)                                                  # and once more, for that lab only
    read_everything(env)
    assert status(env, LAB) != "solved"
    assert env.post(f"/labs/{LAB}/reset").status_code == 302
    solve_lab(env, LAB)
    read_everything(env)
    assert status(env, LAB) == "solved"
    assert replayed(env, monkeypatch) == [(LAB, 3)]


def test_a_lab_cleared_before_its_first_solve_records_that_solve(env, monkeypatch):
    clear(env)                                     # nothing solved yet: generation 1
    solve_lab(env, LAB)
    read_everything(env)
    assert status(env, LAB) == "solved"
    assert replayed(env, monkeypatch) == [(LAB, 1)]


def test_with_the_validator_unreachable_the_time_of_the_clear_decides(env):
    solve_lab(env, LAB, at=ago(20))
    read_everything(env)
    env.validator.online = False
    clear(env)                                     # no generation is known: the clear works all the same
    env.validator.online = True
    read_everything(env)
    assert status(env, LAB) != "solved"
    env.validator.reset(LAB)
    solve_lab(env, LAB, at=ago(-2))               # solved after the clear
    read_everything(env)
    assert status(env, LAB) == "solved"


def test_later_readings_never_change_the_record_of_a_clear(env):
    """Even when the validator starts its numbering again (its data was removed, generations begin at 1): the
    record of the clear stays as it was made, and a solve made after the clear still counts."""
    for _ in range(3):
        assert env.post(f"/labs/{LAB}/reset").status_code == 302      # generation 4
    solve_lab(env, LAB, at=ago(30))
    read_everything(env)
    clear(env)
    record = cleared_record(env.settings.database_path)
    assert [row[0] for row in record if row[0] in (LAB, "*")] == ["*", LAB]
    read_everything(env)
    env.validator.states[LAB].update(generation=1, solved=False, solved_at=None, evidence=None, observations=0)
    read_everything(env)
    assert cleared_record(env.settings.database_path) == record
    solve_lab(env, LAB, at=ago(-2))                                  # a new solve, after the clear, in generation 1
    read_everything(env)
    assert status(env, LAB) == "solved"
    assert cleared_record(env.settings.database_path) == record


def test_an_existing_database_without_the_new_table_keeps_working_and_keeps_its_progress(tmp_path, monkeypatch):
    path = tmp_path / "academy.db"
    db = sqlite3.connect(path)
    db.executescript(store_module.SCHEMA + solve.SCHEMA)            # the tables the dashboard had before
    db.execute("INSERT INTO lab_progress (lab_id, status, started_at, solved_at, solved_evidence, hints_revealed) "
               "VALUES (?, 'solved', '2026-11-30T09:00:00Z', '2026-11-30T09:05:00Z', 'kept', 1)", (OTHER,))
    db.execute("INSERT INTO activity (ts, lab_id, kind, detail) VALUES ('2026-11-30T09:05:00Z', ?, 'solved', 'kept')",
               (OTHER,))
    db.commit()
    assert "progress_cleared" not in {row[0] for row in db.execute("SELECT name FROM sqlite_master")}
    db.close()
    env = Env(tmp_path)
    assert env.store.progress(OTHER)["status"] == "solved"
    assert env.store.progress(OTHER)["solved_evidence"] == "kept"
    assert [a["detail"] for a in env.store.activity(lab_id=OTHER)] == ["kept"]
    solve_lab(env, LAB)
    read_everything(env)
    assert status(env, LAB) == status(env, OTHER) == "solved"
    assert f"2 of {LAB_COUNT} labs solved" in env.get("/progress")
    clear(env, LAB)
    read_everything(env)
    assert status(env, LAB) != "solved" and status(env, OTHER) == "solved"
    assert replayed(env, monkeypatch) == []        # OTHER's solve predates the solve messages: none was stored


# ------------------------------------------------------------------------------------------ the stores
def test_the_store_tells_solves_apart_by_generation_and_solve_time(tmp_path):
    store = ProgressStore(tmp_path / "academy.db")
    at = ago(60)
    assert store.mark_solved(LAB, "seen", at, generation=3)
    store.reset_progress(LAB, {LAB: {"generation": 3, "solved": True, "solved_at": at}})
    assert not store.mark_solved(LAB, "seen", at, generation=3)          # the cleared solve
    assert not store.mark_solved(LAB, "seen", ago(90), generation=2)     # an older generation: a stale reading
    assert not store.mark_solved(LAB, "seen", None, generation=3)
    assert store.mark_solved(LAB, "seen", at, generation=4)              # the next generation, whatever its time
    store.reset_progress(None, {LAB: {"generation": 4, "solved": True, "solved_at": at},
                                OTHER: {"generation": 1, "solved": False, "solved_at": None}})
    assert not store.mark_solved(LAB, "seen", at, generation=4)
    assert not store.mark_solved(LAB, "seen", ago(80), generation=3)
    assert store.mark_solved(OTHER, "seen", ago(0), generation=1)        # not solved when cleared: solved since


@pytest.mark.parametrize("cleared", [None, LAB], ids=["all-progress", "one-lab"])
def test_the_reported_reproduction_a_clear_without_any_reading(tmp_path, cleared):
    """mark_solved, reset_progress, then the same mark_solved again (no generation is known anywhere)."""
    store = ProgressStore(tmp_path / "academy.db")
    at = ago(30)
    assert store.mark_solved(LAB, "seen", at)
    store.reset_progress(cleared)
    assert not store.mark_solved(LAB, "seen", at)
    assert not store.mark_solved(LAB, "seen")                            # no solve time: never told apart
    assert not store.mark_solved(LAB, "seen", at, generation=1)
    assert store.progress(LAB)["status"] != "solved"
    assert store.mark_solved(LAB, "seen", ago(-5), generation=2)         # solved after the clear


def test_an_open_stream_leaves_out_a_solve_cleared_before_it_was_sent(tmp_path):
    path = tmp_path / "academy.db"
    messages, web = SolveStore(path), ProgressStore(path)
    before = messages.last_id()
    at = ago(3)
    assert messages.record(LAB, 2, "Employee directory", at)           # stored, not sent yet
    web.reset_progress(LAB, {LAB: {"generation": 2, "solved": True, "solved_at": at}})
    assert messages.current(after_id=before) == []
    assert messages.current() == []
    assert not messages.record(LAB, 2, "Employee directory", at)
    assert messages.record(LAB, 3, "Employee directory", ago(1))       # a new generation still counts
    assert [(row["lab"], row["generation"]) for row in messages.current(after_id=before)] == [(LAB, 3)]


# ------------------------------------------------------------------------------------------ two processes
def clear_between_the_check_and_the_write(monkeypatch, module, clear_it) -> tuple[threading.Thread, list]:
    """The dashboard runs in two gunicorn processes: the solve timer in one, the learner's "Clear progress" in
    either. Runs `clear_it` from another thread, as that other process would, right after the next read of the
    cleared markers in `module`, and gives it time to finish unless the reader's transaction holds it back. The list
    returned says whether the clear did finish there, between the check and the write."""
    real = module.cleared_markers
    other = threading.Thread(target=clear_it, daemon=True)
    landed: list[bool] = []

    def markers_then_the_clear(db):
        markers = real(db)
        if other.ident is None:
            other.start()
            other.join(timeout=1.5)        # done at once, unless the reader holds the database for its write
            landed.append(not other.is_alive())
        return markers

    monkeypatch.setattr(module, "cleared_markers", markers_then_the_clear)
    return other, landed


def test_a_clear_from_the_other_process_between_the_check_and_the_progress_write_sticks(tmp_path, monkeypatch):
    path = tmp_path / "academy.db"
    timer, web = ProgressStore(path), ProgressStore(path)     # one per process: they share no thread lock
    at = ago(5)
    seen = {LAB: {"generation": 2, "solved": True, "solved_at": at}}
    other, landed = clear_between_the_check_and_the_write(monkeypatch, store_module,
                                                          lambda: web.reset_progress(LAB, seen))
    timer.mark_solved(LAB, "seen", at, generation=2)        # the timer's check, with what the validator reports
    other.join(timeout=15)
    monkeypatch.undo()
    assert not other.is_alive(), "the clear never finished"
    assert landed == [False], "the clear landed between the check and the write"
    assert timer.progress(LAB)["status"] != "solved", "the cleared solve came back"
    assert not timer.mark_solved(LAB, "seen", at, generation=2)
    assert timer.mark_solved(LAB, "seen", ago(1), generation=3)    # a new generation still counts


def test_a_clear_from_the_other_process_between_the_check_and_the_message_write_sticks(tmp_path, monkeypatch):
    path = tmp_path / "academy.db"
    messages, web = SolveStore(path), ProgressStore(path)
    at = ago(5)
    seen = {LAB: {"generation": 2, "solved": True, "solved_at": at}}
    other, landed = clear_between_the_check_and_the_write(monkeypatch, solve, lambda: web.reset_progress(LAB, seen))
    messages.record(LAB, 2, "Employee directory", at)
    other.join(timeout=15)
    monkeypatch.undo()
    assert not other.is_alive(), "the clear never finished"
    assert landed == [False], "the clear landed between the check and the write"
    assert messages.current() == []
    assert not messages.record(LAB, 2, "Employee directory", at)
    assert messages.record(LAB, 3, "Employee directory", ago(1))


def test_a_clear_from_the_other_process_during_a_replay_lands_before_it_or_after_it(tmp_path, monkeypatch):
    path = tmp_path / "academy.db"
    messages, web = SolveStore(path), ProgressStore(path)
    at = ago(5)
    assert messages.record(LAB, 2, "Employee directory", at)
    seen = {LAB: {"generation": 2, "solved": True, "solved_at": at}}
    other, landed = clear_between_the_check_and_the_write(monkeypatch, solve, lambda: web.reset_progress(LAB, seen))
    sent = messages.current(since=ago(600))
    other.join(timeout=15)
    monkeypatch.undo()
    assert not other.is_alive(), "the clear never finished"
    assert landed == [False], "the clear landed between the check and the replay's read"
    assert [row["lab"] for row in sent] == [LAB]            # read before the clear: announced before it
    assert messages.current(since=ago(600)) == []           # and never again
