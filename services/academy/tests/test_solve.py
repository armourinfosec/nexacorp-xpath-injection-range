"""The /__solve/ contract (templates/solve-notification.md) as the academy serves it.

The validator is the preview's in-memory fake; the server-side check (solve.tick) is called directly, as the
academy's timer does every 2 s, so these tests show a solve reaching the stream with no academy page involved.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from academy import solve
from test_academy import Env

LAB = "basic-employee-directory"
TITLE = "Employee directory: revealing unlisted staff"
# The shared files of templates/solve-notification/, copied unchanged: their SHA-256 as published there.
SHARED = Path(solve.STATIC_DIR)
SHARED_SHA256 = {
    "notify.js": "6a4386bfca8a0b703a87784b4e99f51f47af591b056f73a9a403714db373ee37",
    "notify-worker.js": "97b7ce59b12ccea525d2e997b9c9140bde80375817f9ffe52469717a2e057527",
    "notify.css": "30e2dd8e1f4d5ea42e90a3015691dff5fcc66545225e95f551b790e581d9e852",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


def read_events(response, want: int, timeout: float = 5.0) -> list[tuple[str, dict | None]]:
    """Read `want` SSE frames (events and comments) from a streamed test-client response."""
    frames, buf, deadline = [], "", time.monotonic() + timeout
    chunks = iter(response.response)
    while len(frames) < want and time.monotonic() < deadline:
        chunk = next(chunks)
        buf += chunk.decode() if isinstance(chunk, bytes) else chunk
        while "\n\n" in buf:
            block, buf = buf.split("\n\n", 1)
            if block.startswith(":"):
                frames.append((block, None))
                continue
            name = next(l[7:] for l in block.splitlines() if l.startswith("event: "))
            data = json.loads(next(l[6:] for l in block.splitlines() if l.startswith("data: ")))
            frames.append((name, data))
    return frames


def solve_now(env, lab=LAB, generation=None):
    state = env.validator.states[lab]
    if generation is not None:
        state["generation"] = generation
    state.update(solved=True, solved_at=now_iso(), evidence="E1199 rendered by directory.search", observations=3)
    solve.tick(env.app)


# ------------------------------------------------------------------------------------------ settings
def test_settings_start_on_and_change_with_json_only(env, tmp_path):
    c = env.client
    r = c.get("/__solve/settings")
    assert r.status_code == 200 and r.get_json() == {"in_app": True}
    r = c.post("/__solve/settings", data={"in_app": "false"})            # a plain form: refused
    assert r.status_code == 415
    assert c.get("/__solve/settings").get_json() == {"in_app": True}
    r = c.post("/__solve/settings", data="in_app=false", content_type="text/plain")
    assert r.status_code == 415
    for bad in ('{"in_app": "false"}', "{}", "[]", "not json"):
        r = c.post("/__solve/settings", data=bad, content_type="application/json")
        assert r.status_code == 400, bad
    assert c.get("/__solve/settings").get_json() == {"in_app": True}
    r = c.post("/__solve/settings", data=json.dumps({"in_app": False}), content_type="application/json")
    assert r.status_code == 204 and r.data == b""
    assert c.get("/__solve/settings").get_json() == {"in_app": False}
    # the value lives in the academy's store: a restarted academy (a new app on the same database) keeps it
    again = Env(tmp_path)
    assert again.client.get("/__solve/settings").get_json() == {"in_app": False}
    again.client.post("/__solve/settings", data=json.dumps({"in_app": True}), content_type="application/json")
    assert env.client.get("/__solve/settings").get_json() == {"in_app": True}


def test_solve_routes_are_outside_csrf_and_sessions(env):
    r = env.client.post("/__solve/settings", data=json.dumps({"in_app": False}), content_type="application/json")
    assert r.status_code == 204                        # no CSRF token needed
    for path in ("/__solve/settings", "/__solve/notify.js", "/__solve/notify.css"):
        r = env.client.get(path)
        assert "Set-Cookie" not in r.headers, path
    assert "Set-Cookie" not in r.headers


def test_unknown_paths_are_404(env):
    for path in ("/__solve/", "/__solve/nothing", "/__solve/notify.js/x", "/__solve/../static/theme.js"):
        assert env.client.get(path).status_code == 404, path
    assert env.client.post("/__solve/events", data="{}", content_type="application/json").status_code == 404


def test_static_files_are_the_shared_files(env):
    for name, ctype in (("notify.js", "text/javascript"), ("notify-worker.js", "text/javascript"),
                        ("notify.css", "text/css")):
        r = env.client.get(f"/__solve/{name}")
        assert r.status_code == 200
        assert r.headers["Content-Type"].startswith(ctype)
        assert r.headers["Cache-Control"] == "max-age=3600"
        assert hashlib.sha256(r.data).hexdigest() == SHARED_SHA256[name], name


# ------------------------------------------------------------------------------------------ the stream
def test_a_solve_reaches_the_stream_without_any_academy_page(env):
    solve_now(env, generation=4)
    r = env.client.get("/__solve/events", headers={"Host": "192.168.1.7:8790"})
    assert r.status_code == 200
    assert r.headers["Content-Type"].startswith("text/event-stream")
    assert r.headers["Cache-Control"] == "no-cache" and r.headers["X-Accel-Buffering"] == "no"
    frames = read_events(r, 2)
    assert frames[0] == ("settings", {"in_app": True})
    name, data = frames[1]
    assert name == "solved"
    assert set(data) == {"lab", "title", "generation", "solved_at", "academy_url"}
    assert data["lab"] == LAB and data["title"] == TITLE and data["generation"] == 4
    assert datetime.strptime(data["solved_at"], "%Y-%m-%dT%H:%M:%SZ")
    assert data["academy_url"] == f"http://192.168.1.7:8790/labs/{LAB}"
    # the same check also mirrored the solve into the academy's progress
    assert env.store.progress(LAB)["status"] == "solved"
    r.close()


def test_academy_url_from_the_portal_origin_uses_the_dashboard_port(env):
    solve_now(env)
    r = env.client.get("/__solve/events", headers={"Host": "127.0.0.1:8780", "X-Solve-Surface": "app"})
    _, data = read_events(r, 2)[1]
    assert data["academy_url"] == f"http://127.0.0.1:8790/labs/{LAB}"
    r.close()


def test_new_solves_and_settings_reach_an_open_stream(env):
    r = env.client.get("/__solve/events", headers={"Host": "127.0.0.1:8790"})
    assert read_events(r, 1) == [("settings", {"in_app": True})]
    solve_now(env, generation=2)
    name, data = read_events(r, 1)[0]
    assert name == "solved" and data["lab"] == LAB and data["generation"] == 2
    env.client.post("/__solve/settings", data=json.dumps({"in_app": False}), content_type="application/json")
    assert read_events(r, 1)[0] == ("settings", {"in_app": False})
    r.close()


def test_a_solve_is_recorded_once_per_generation_and_only_the_current_one_replays(env):
    solve_now(env, generation=1)
    solve.tick(env.app)                     # the same solve seen again: no second event
    store = env.app.extensions["solve_store"]
    assert [(s["lab"], s["generation"]) for s in store.current()] == [(LAB, 1)]
    env.validator.reset(LAB)                # a reset: generation 2, not solved
    solve.tick(env.app)
    assert store.current() == []            # the old generation is not replayed any more
    r = env.client.get("/__solve/events", headers={"Host": "127.0.0.1:8790"})
    frames = read_events(r, 1)
    assert frames == [("settings", {"in_app": True})]
    r.close()
    solve_now(env)                          # solved again in the new generation
    assert [(s["lab"], s["generation"]) for s in store.current()] == [(LAB, 2)]


def test_a_reset_between_two_timer_runs_already_stops_the_replay(env, monkeypatch):
    monkeypatch.setattr(solve, "KEEPALIVE_SECONDS", 0.6)
    monkeypatch.setattr(solve, "STREAM_POLL_SECONDS", 0.2)
    solve_now(env, generation=1)                # recorded by the timer
    env.validator.reset(LAB)                    # reset just now: the timer has not run since
    r = env.client.get("/__solve/events", headers={"Host": "127.0.0.1:8790"})
    frames = read_events(r, 2)                  # settings, then nothing but a keepalive: no replay
    assert frames == [("settings", {"in_app": True}), (": keepalive", None)]
    assert env.app.extensions["solve_store"].current() == []
    r.close()


def test_replay_covers_the_last_ten_minutes_oldest_first(env):
    store = env.app.extensions["solve_store"]
    old = datetime.fromtimestamp(time.time() - 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    store.record("auth-employee-signin", 1, "Employee sign-in", old)
    store.record("basic-department-lookup", 1, "Department lookup", now_iso())
    store.record("basic-project-year-filter", 1, "Project portfolio", now_iso())
    r = env.client.get("/__solve/events", headers={"Host": "127.0.0.1:8790"})
    frames = read_events(r, 3)
    assert [d["lab"] for n, d in frames[1:]] == ["basic-department-lookup", "basic-project-year-filter"]
    r.close()


def test_keepalive_comment(env, monkeypatch):
    monkeypatch.setattr(solve, "KEEPALIVE_SECONDS", 0.6)
    monkeypatch.setattr(solve, "STREAM_POLL_SECONDS", 0.2)
    r = env.client.get("/__solve/events")
    frames = read_events(r, 2)
    assert frames[1] == (": keepalive", None)
    r.close()


def test_a_solve_recorded_by_one_process_reaches_a_stream_held_by_another(tmp_path):
    """Two academy processes share only the SQLite store: the stream on one hears the solve the other recorded."""
    holder, recorder = Env(tmp_path), Env(tmp_path)
    r = holder.client.get("/__solve/events", headers={"Host": "127.0.0.1:8790"})
    assert read_events(r, 1) == [("settings", {"in_app": True})]
    state = recorder.validator.states[LAB]
    state.update(solved=True, solved_at=now_iso(), evidence="x", observations=1, generation=3)
    solve.tick(recorder.app)                 # recorded by the other process's timer
    name, data = read_events(r, 1)[0]
    assert name == "solved" and data["lab"] == LAB and data["generation"] == 3
    recorder.client.post("/__solve/settings", data=json.dumps({"in_app": False}), content_type="application/json")
    assert read_events(r, 1)[0] == ("settings", {"in_app": False})
    r.close()


def test_solved_at_is_the_same_in_every_replay(env):
    solve_now(env, generation=5)
    first = [read_events(r, 2)[1][1] for r in [env.client.get("/__solve/events")]][0]
    time.sleep(1.1)
    solve.tick(env.app)
    second = [read_events(r, 2)[1][1] for r in [env.client.get("/__solve/events")]][0]
    assert first["solved_at"] == second["solved_at"] and first["generation"] == second["generation"] == 5


# ------------------------------------------------------------------------------------------ the timer
def test_only_one_process_runs_the_timer(tmp_path):
    lock = tmp_path / "academy.db.solve-timer.lock"
    first = solve.SolveTimer(app=None, lock_path=lock)
    second = solve.SolveTimer(app=None, lock_path=lock)
    assert first._acquire() is True
    assert second._acquire() is False       # in another process this is the same flock conflict
    first._lock_file.close()
    assert second._acquire() is True        # a timer can take over when the first one stops
    second._lock_file.close()


def test_the_timer_runs_the_check_on_its_own(tmp_path):
    env = Env(tmp_path)
    timer = solve.SolveTimer(env.app, tmp_path / "t.lock", interval=0.1)
    timer.start()
    try:
        solve_now_state = env.validator.states[LAB]
        solve_now_state.update(solved=True, solved_at=now_iso(), evidence="x", observations=1, generation=7)
        deadline = time.monotonic() + 5
        store = env.app.extensions["solve_store"]
        while time.monotonic() < deadline and not store.current():
            time.sleep(0.05)
        assert [(s["lab"], s["generation"]) for s in store.current()] == [(LAB, 7)]
    finally:
        timer.stop_event.set()
        timer.join(2)

