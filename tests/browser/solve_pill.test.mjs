// Solve notification in a real browser (templates/solve-notification.md, "Done when"): in a fresh browser profile
// the app's "Solve messages On | Off" pill shows on every page of the first tab that opens NexaCorp Portal, and not
// in a tab opened after it, where a solve with the switch On still shows the toast and the banner.
//
// Runs on the host against the disposable test copy (./nexacorp test passes its URLs), driving headless Chromium
// over the DevTools protocol with Node's own test runner, WebSocket and fetch (Node 22+, no packages):
//   PORTAL_URL=http://127.0.0.1:NNNN ACADEMY_URL=http://127.0.0.1:MMMM COMPOSE_PROJECT=nexacorp-xpathi-test \
//     node --test tests/browser/
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { createServer } from "node:net";

const PORTAL = (process.env.PORTAL_URL || "").replace(/\/$/, "");
const ACADEMY = (process.env.ACADEMY_URL || "").replace(/\/$/, "");
const PROJECT = process.env.COMPOSE_PROJECT || "nexacorp-xpathi-test";
const APP_DIR = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const LAB = "auth-employee-signin";
const TITLE = "Employee sign-in: bypassing an XPath credential check";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ---------------------------------------------------------------------------------------- the browser
function findChromium() {
  if (process.env.CHROMIUM && existsSync(process.env.CHROMIUM)) return process.env.CHROMIUM;
  for (const name of ["chromium", "chromium-browser", "google-chrome", "google-chrome-stable"]) {
    try {
      return execFileSync("sh", ["-c", `command -v ${name}`]).toString().trim();
    } catch { /* not installed */ }
  }
  throw new Error("no Chromium-based browser on this machine (set CHROMIUM=/path/to/chromium)");
}

function freePort() {
  return new Promise((resolve) => {
    const srv = createServer();
    srv.listen(0, "127.0.0.1", () => { const { port } = srv.address(); srv.close(() => resolve(port)); });
  });
}

let chrome, profile, debugPort;

async function openTab(url) {
  const t = await (await fetch(`http://127.0.0.1:${debugPort}/json/new?${url}`, { method: "PUT" })).json();
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((r, j) => { ws.addEventListener("open", r, { once: true }); ws.addEventListener("error", j, { once: true }); });
  let id = 0;
  const pending = new Map();
  ws.addEventListener("message", (e) => {
    const m = JSON.parse(e.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  });
  const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  await send("Page.enable");
  await send("Runtime.enable");
  const tab = {
    eval: async (expr) => (await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value,
    navigate: async (u) => { await send("Page.navigate", { url: u }); await waitFor(tab, "document.readyState === 'complete' && location.href", (v) => v && v.startsWith(u.split("?")[0])); },
    reload: async () => { await send("Page.reload", { ignoreCache: false }); await sleep(300); await waitFor(tab, "document.readyState", (v) => v === "complete"); },
    close: () => { try { ws.close(); } catch { /* gone */ } },
  };
  await waitFor(tab, "document.readyState", (v) => v === "complete");
  return tab;
}

async function waitFor(tab, expr, ok, ms = 10000) {
  const end = Date.now() + ms;
  let v;
  while (Date.now() < end) {
    try { v = await tab.eval(expr); } catch { v = undefined; }
    if (ok(v)) return v;
    await sleep(200);
  }
  return v;
}

// What notify.js has drawn on a page: its shadow-root hosts, the pill buttons, the banner and the toasts.
const DRAWN = `(() => {
  const end = document.querySelector('solve-notify');
  const top = document.querySelector('solve-notify-banner');
  const er = end && end.shadowRoot, tr = top && top.shadowRoot;
  const banner = tr && tr.querySelector('.banner');
  return {
    ready: !!(er && er.querySelector('.toasts')),
    pill: er ? [...er.querySelectorAll('.pill-btn')].map(b => b.textContent + '=' + b.getAttribute('aria-pressed')) : [],
    banner: banner && !banner.hidden ? banner.textContent : null,
    toasts: er ? [...er.querySelectorAll('.toast')].map(t => t.textContent) : [],
    path: location.pathname,
  };
})()`;

const BYPASS = `(() => { const f = document.querySelector('form'); f.querySelector('input[name=username]').value = "amelia.hart' or 'a'='b"; f.querySelector('input[name=password]').value = 'guess'; f.submit(); return true; })()`;

function resetLab() {
  execFileSync("docker", ["compose", "-p", PROJECT, "exec", "-T", "validator", "python", "-m", "validator.reset", LAB],
               { cwd: APP_DIR, stdio: "pipe" });
}

async function setInApp(value) {
  const r = await fetch(`${PORTAL}/__solve/settings`, { method: "POST", headers: { "Content-Type": "application/json" },
                                                         body: JSON.stringify({ in_app: value }) });
  assert.equal(r.status, 204);
}

before(async () => {
  assert.ok(PORTAL && ACADEMY, "PORTAL_URL and ACADEMY_URL must point at the test copy");
  debugPort = await freePort();
  profile = mkdtempSync(join(tmpdir(), "nexacorp-browser-"));     // a fresh browser profile
  chrome = spawn(findChromium(), ["--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run",
    "--no-default-browser-check", `--remote-debugging-port=${debugPort}`, `--user-data-dir=${profile}`,
    "--window-size=1280,800", "about:blank"], { stdio: "ignore" });
  for (let i = 0; i < 100; i++) {
    try { if ((await fetch(`http://127.0.0.1:${debugPort}/json/version`)).ok) break; } catch { /* starting */ }
    await sleep(100);
  }
  await setInApp(true);
  resetLab();                       // no earlier solve of this lab is replayed into the fresh browser
});

after(() => {
  if (chrome) chrome.kill("SIGKILL");
  if (profile) rmSync(profile, { recursive: true, force: true });
});

let first;

test("the first tab that opens the app shows the pill", async () => {
  first = await openTab(`${PORTAL}/login`);
  const drawn = await waitFor(first, DRAWN, (d) => d && d.ready && d.pill.length === 2);
  assert.deepEqual(drawn.pill, ["On=true", "Off=false"]);
  assert.equal(await first.eval("localStorage.getItem('solve-notify:launched')"), "1");
  assert.equal(await first.eval("sessionStorage.getItem('solve-notify:first-launch')"), "1");
});

test("the pill stays on a reload and on another page of that tab", async () => {
  await first.reload();
  let drawn = await waitFor(first, DRAWN, (d) => d && d.ready && d.pill.length === 2);
  assert.deepEqual(drawn.pill, ["On=true", "Off=false"], "after a reload");
  await first.navigate(`${PORTAL}/account/login`);
  drawn = await waitFor(first, DRAWN, (d) => d && d.ready && d.pill.length === 2);
  assert.equal(drawn.path, "/account/login");
  assert.deepEqual(drawn.pill, ["On=true", "Off=false"], "on a second page");
});

let later;

test("a tab opened after the first launch shows no pill", async () => {
  later = await openTab(`${PORTAL}/login`);
  const drawn = await waitFor(later, DRAWN, (d) => d && d.ready);
  assert.ok(drawn.ready, "notify.js ran in the later tab");
  await sleep(1500);                                  // the settings event has arrived by now
  assert.deepEqual((await later.eval(DRAWN)).pill, []);
  assert.equal(await later.eval("sessionStorage.getItem('solve-notify:first-launch')"), null);
});

test("with the switch On, a solve still shows the toast and the banner in that later tab", async () => {
  await later.eval(BYPASS);                           // the AUTH-01 bypass, typed into the later tab
  const drawn = await waitFor(later, DRAWN, (d) => d && d.path === "/dashboard" && d.banner && d.toasts.length, 15000);
  assert.equal(drawn.path, "/dashboard");
  assert.ok(drawn.banner && drawn.banner.includes("Congratulations, you solved the lab!") && drawn.banner.includes(TITLE),
            `banner: ${drawn.banner}`);
  assert.ok(drawn.toasts.some((t) => t.includes("Lab solved") && t.includes(TITLE)), `toasts: ${drawn.toasts}`);
  assert.deepEqual(drawn.pill, [], "still no pill in the later tab");
  first.close();
  later.close();
  resetLab();
});
