#!/usr/bin/env python3
"""NexaCorp XPath Injection Range: launcher.

    python3 main.py                       build and start the range in Docker, then open the dashboard
    python3 main.py --screenshot out.png  render the dashboard's Labs page locally (no Docker, nothing attacked)
                                          and save a picture of it
    python3 main.py --self-test out.json  start a disposable copy of the range in Docker, play AUTH-01 the way a
                                          learner does, check the patched build and reset, write the results and
                                          remove the copy again

INTENTIONALLY VULNERABLE TRAINING ENVIRONMENT. Everything binds to 127.0.0.1. Stop and remove the range with
./nexacorp down.
"""
from __future__ import annotations

import argparse
import html
import http.cookiejar
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = "auth-employee-signin"


# ----------------------------------------------------------------------------- small HTTP client
class Browser:
    """Cookie-keeping HTTP client (standard library only)."""

    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.url = ""

    def request(self, path: str, data: dict | None = None, timeout: float = 60) -> tuple[int, str]:
        body = urllib.parse.urlencode(data).encode() if data is not None else None
        req = urllib.request.Request(self.base + path, data=body, method="POST" if body is not None else "GET")
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                self.url = resp.geturl()
                return resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            self.url = exc.geturl()
            return exc.code, exc.read().decode("utf-8", "replace")

    def form(self, page: str, action: str, data: dict) -> tuple[int, str]:
        _, text = self.request(page)
        fields = {}
        for tag in re.findall(r"<input\b[^>]*>", text):
            attrs = dict(re.findall(r'([a-zA-Z_-]+)="([^"]*)"', tag))
            if attrs.get("type") == "hidden" and attrs.get("name"):
                fields[attrs["name"]] = html.unescape(attrs.get("value", ""))
        fields.update(data)
        return self.request(action, fields)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_http(url: str, timeout: float) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:
                if resp.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.5)
    return False


def read_env_file() -> dict:
    env: dict[str, str] = {}
    for name in (".env", ".env.example"):
        path = HERE / name
        if path.is_file():
            for line in path.read_text().splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    key, value = line.split("=", 1)
                    env.setdefault(key.strip(), value.strip())
    return env


# ----------------------------------------------------------------------------- --screenshot
def capture(url: str, out: Path, work: Path, width: int = 1280, height: int = 800, dark: bool = False) -> bool:
    """Headless Chromium screenshot (light theme unless dark)."""
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome", "msedge"):
        browser = shutil.which(name)
        if browser:
            scheme = "0" if dark else "1"
            subprocess.run([browser, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                            "--no-first-run", f"--blink-settings=preferredColorScheme={scheme}",
                            "--force-color-profile=srgb", f"--user-data-dir={work / 'chrome'}",
                            f"--window-size={width},{height}", f"--screenshot={out}", url],
                           capture_output=True, timeout=120)
            return out.exists()
    print("No Chromium-based browser found for the screenshot.", file=sys.stderr)
    return False


def screenshot(out: Path) -> int:
    """Run the dashboard on the host with an offline, in-memory validator (manifests and docs only; no lab runs
    and nothing is attacked) and capture its Labs page, the page learners start from."""
    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="nexacorp-preview-"))
    port = free_port()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", LABS_DIR=str(HERE / "labs"), DOCS_DIR=str(HERE / "docs"),
               SOURCES_DIR=str(HERE), DATABASE_PATH=str(work / "academy.db"),
               PUBLIC_PORTAL_URL="http://127.0.0.1:8780",
               LAB_ACCOUNT_PASSWORD=read_env_file().get("LAB_ACCOUNT_PASSWORD", "NexaCorp!2026"))
    server = subprocess.Popen([sys.executable, "-m", "academy.screenshot_preview", "--port", str(port)],
                              cwd=HERE / "services" / "academy", env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        if not wait_http(f"http://127.0.0.1:{port}/healthz", 60):
            err = server.stderr.read().decode(errors="replace")[-2000:] if server.poll() is not None else ""
            print(f"Dashboard preview did not start (needs the Python packages flask and pyyaml). {err}",
                  file=sys.stderr)
            return 1
        ok = capture(f"http://127.0.0.1:{port}/", out, work)
        if not ok or out.stat().st_size < 10_000:
            print("screenshot FAILED", file=sys.stderr)
            return 1
        print(f"screenshot saved to {out}")
        return 0
    finally:
        server.terminate()
        try:
            server.wait(10)
        except subprocess.TimeoutExpired:
            server.kill()
        shutil.rmtree(work, ignore_errors=True)


# ----------------------------------------------------------------------------- --self-test
SELFTEST_PROJECT = "nexacorp-xpathi-selftest"


class Isolated:
    """A disposable copy of the range: own project, networks, volumes and random localhost ports."""

    def __init__(self):
        saved = read_env_file()
        self.env = dict(os.environ)
        self.env.update({k: v for k, v in saved.items() if k in ("LAB_ACCOUNT_PASSWORD", "BUILD_NETWORK")})
        self.env.update({"EDGE_SUBNET": "172.30.86.0/24", "FRONT_SUBNET": "172.30.87.0/24",
                         "XMLNET_SUBNET": "172.30.88.0/24", "CONTROL_SUBNET": "172.30.89.0/24",
                         "PORTAL_PORT": "", "DASHBOARD_PORT": "", "BIND_ADDRESS": "127.0.0.1",
                         "NEXACORP_DEFAULT_MODE": "vulnerable"})

    def compose(self, *args: str, timeout: float = 1800) -> subprocess.CompletedProcess:
        return subprocess.run(["docker", "compose", "-p", SELFTEST_PROJECT, *args], cwd=HERE, env=self.env,
                              capture_output=True, text=True, timeout=timeout)

    def port(self, container_port: int) -> str:
        out = self.compose("port", "gateway", str(container_port)).stdout.strip()
        return out.rsplit(":", 1)[-1]


def self_test(out: Path) -> int:
    steps: list[dict] = []

    def step(name: str, passed: bool, detail: str) -> bool:
        steps.append({"step": name, "passed": bool(passed), "detail": detail})
        print(f"{'PASS' if passed else 'FAIL'}  {name}: {detail}")
        return passed

    def write() -> int:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"version": 1, "steps": steps}, indent=2) + "\n")
        return 0 if steps and all(s["passed"] for s in steps) else 1

    if not shutil.which("docker"):
        step("start", False, "Docker is not installed")
        for name in ("move", "act", "hud"):
            step(name, False, "not run: the range could not start")
        return write()
    iso = Isolated()
    try:
        up = iso.compose("up", "-d", "--build", "--wait", "--wait-timeout", "420")
        if up.returncode != 0:
            step("start", False, "docker compose up failed: " + (up.stderr or up.stdout)[-400:])
            for name in ("move", "act", "hud"):
                step(name, False, "not run: the range did not start")
            return write()
        portal_url = f"http://127.0.0.1:{iso.port(8080)}"
        academy_url = f"http://127.0.0.1:{iso.port(8090)}"
        ready = wait_http(portal_url + "/healthz", 120) and wait_http(academy_url + "/healthz", 120)
        step("start", ready, f"NexaCorp Portal on {portal_url}, dashboard on {academy_url}")
        password = iso.env.get("LAB_ACCOUNT_PASSWORD", "NexaCorp!2026")
        academy = Browser(academy_url)

        def lab_state() -> dict:
            _, text = academy.request(f"/labs/{LAB}/status")
            try:
                return json.loads(text)
            except ValueError:
                return {}

        deadline = time.time() + 60
        while time.time() < deadline and not lab_state().get("seeded"):
            time.sleep(1)

        # move: a learner signs in and opens the staff directory
        learner = Browser(portal_url)
        learner.form("/login", "/login", {"username": "jordan.reyes", "password": password})
        status, text = learner.request("/employees")
        step("move", status == 200 and "Jordan Reyes" in text and "/login" not in learner.url,
             "signed in as jordan.reyes and opened the employee directory")

        # act: AUTH-01 on the vulnerable build, then the same payload on the patched build, then reset
        attacker = Browser(portal_url)
        _, text = attacker.form("/login", "/login", {"username": "amelia.hart' or 'a'='b", "password": "guess"})
        bypassed = "/dashboard" in attacker.url and "Amelia Hart" in text
        deadline = time.time() + 20
        while time.time() < deadline and not lab_state().get("solved"):
            time.sleep(1)
        solved = bool(lab_state().get("solved"))
        academy.form(f"/labs/{LAB}", f"/labs/{LAB}/mode", {"mode": "secure"})
        academy.form(f"/labs/{LAB}", f"/labs/{LAB}/reset", {})
        time.sleep(2)
        blocked_browser = Browser(portal_url)
        _, text = blocked_browser.form("/login", "/login", {"username": "amelia.hart' or 'a'='b", "password": "guess"})
        blocked = "/dashboard" not in blocked_browser.url and not lab_state().get("solved")
        academy.form(f"/labs/{LAB}", f"/labs/{LAB}/launch", {})
        academy.form(f"/labs/{LAB}", f"/labs/{LAB}/reset", {})
        time.sleep(1)
        restored = lab_state().get("mode") == "vulnerable" and not lab_state().get("solved")
        step("act", bypassed and solved and blocked and restored,
             f"sign-in bypass as Amelia Hart: {'worked' if bypassed else 'failed'}; validator solved: {solved}; "
             f"patched build blocked it: {blocked}; reset restored the vulnerable build: {restored}")

        # hud: the dashboard shows the solve on the lab page and in the progress ring
        _, lab_page = academy.request(f"/labs/{LAB}")
        _, catalog = academy.request("/")
        ring = re.search(r"(\d+)\s*/\s*50", catalog)
        step("hud", "Solved" in lab_page and bool(ring) and ring.group(1) != "0",
             f"lab page shows Solved; Labs page reports {ring.group(0) if ring else 'no'} labs solved")
    except Exception as exc:  # report, never crash without a result file
        step("error", False, f"{type(exc).__name__}: {exc}")
    finally:
        iso.compose("--profile", "*", "down", "--volumes", "--remove-orphans", timeout=600)
    return write()


# ----------------------------------------------------------------------------- default: start the range
def start() -> int:
    launcher = HERE / "nexacorp"
    result = subprocess.run([str(launcher), "up"], cwd=HERE)
    if result.returncode == 0:
        port = read_env_file().get("DASHBOARD_PORT", "8790") or "8790"
        webbrowser.open(f"http://127.0.0.1:{port}/")
    return result.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="NexaCorp XPath Injection Range")
    ap.add_argument("--screenshot", type=Path, help="save a picture of the dashboard's Labs page")
    ap.add_argument("--self-test", type=Path, help="run a short end-to-end check and write JSON results")
    args = ap.parse_args()
    if args.screenshot:
        return screenshot(args.screenshot)
    if args.self_test:
        return self_test(args.self_test)
    return start()


if __name__ == "__main__":
    sys.exit(main())
