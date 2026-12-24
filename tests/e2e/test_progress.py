"""Clearing progress sticks, end to end: the real validator, the academy's two processes and its solve timer.

"Reset all progress" and a lab's "Clear progress" do not reset the labs, so the validator keeps reporting the lab
solved. The academy's timer and its pages must not record that solve again, and no solve message may replay it. A new
solve after a reset of the lab counts as usual.
"""
from __future__ import annotations

import time

import requests

from conftest import ACADEMY, LAB_IDS, PORTAL, Portal, hidden_fields
from test_solve_notification import read_solve

LAB = "auth-employee-signin"
SETTLE = 7          # more than two runs of the academy's 2 s solve timer, and past the pages' 3 s cache


class Academy:
    """A browser session on the training dashboard."""

    def __init__(self):
        self.s = requests.Session()

    def get(self, path: str) -> requests.Response:
        r = self.s.get(ACADEMY + path, timeout=30)
        assert r.status_code == 200, (path, r.status_code)
        return r

    def status(self, lab: str = LAB) -> dict:
        return self.get(f"/labs/{lab}/status").json()

    def clear(self, lab: str | None = None) -> None:
        """Press "Reset all progress" on the Progress page, or that lab's "Clear progress"."""
        data = {"csrf_token": hidden_fields(self.get("/progress").text)["csrf_token"]}
        if lab:
            data["lab_id"] = lab
        r = self.s.post(ACADEMY + "/progress/reset", data=data, timeout=30, allow_redirects=False)
        assert r.status_code == 302, r.status_code

    def wait_progress(self, want: str, lab: str = LAB, timeout: float = 20) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.status(lab)["progress_status"] == want:
                return True
            time.sleep(0.5)
        return False

    def every_page(self) -> None:
        for path in ("/", "/progress", f"/labs/{LAB}", f"/labs/{LAB}/status"):
            self.get(path)


def solve(validator) -> dict:
    r = Portal().login("amelia.hart' or 'a'='b", "guess")
    assert "/dashboard" in r.url
    state = validator.wait_solved(LAB)
    assert state.get("solved"), state
    return state


def replayed(lab: str = LAB) -> dict | None:
    """The solve message a page opened now would get for the lab (None: none)."""
    with requests.get(PORTAL + "/__solve/events", stream=True, timeout=(5, 20)) as stream:
        return read_solve(stream.iter_lines(decode_unicode=True), lab, timeout=4)


def test_cleared_progress_stays_cleared_while_the_lab_is_still_solved(validator):
    validator.prepare(LAB, "vulnerable")
    academy = Academy()
    solved = solve(validator)
    assert academy.wait_progress("solved")
    academy.clear()
    time.sleep(SETTLE)
    for _ in range(2):
        academy.every_page()
        body = academy.status()
        assert body["progress_status"] != "solved", "the cleared solve came back"
        assert body["newly_solved"] is False
        time.sleep(2.5)
    assert f"0 of {len(LAB_IDS)} labs solved" in academy.get("/progress").text
    # the lab itself was not reset: the validator still reports the same solve
    now = validator.lab(LAB)
    assert now["solved"] and now["generation"] == solved["generation"] and now["solved_at"] == solved["solved_at"]
    assert replayed() is None, "the cleared solve was announced again"


def test_a_new_solve_after_a_reset_counts_and_clearing_one_lab_sticks(validator):
    validator.prepare(LAB, "vulnerable")
    academy = Academy()
    solve(validator)
    assert academy.wait_progress("solved")
    academy.clear()
    time.sleep(SETTLE)
    assert academy.status()["progress_status"] != "solved"
    validator.prepare(LAB, "vulnerable")             # the lab's next generation
    again = solve(validator)
    assert academy.wait_progress("solved"), "the new solve after the reset was not recorded"
    message = replayed()
    assert message is not None and message["generation"] == again["generation"]
    academy.clear(LAB)
    time.sleep(SETTLE)
    academy.every_page()
    assert academy.status()["progress_status"] != "solved", "the cleared solve came back"
    assert validator.lab(LAB)["solved"]
    assert replayed() is None, "the cleared solve was announced again"
    validator.prepare(LAB, "vulnerable")
