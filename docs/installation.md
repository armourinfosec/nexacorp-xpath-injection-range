# Installation

> **Intentionally vulnerable.** NexaCorp XPath Injection Range contains deliberate XPath injection
> vulnerabilities (CWE-643). Run it only on your own machine, keep it on `127.0.0.1` (the default), and never expose it
> to a network.

## Requirements

| Requirement | Why |
|---|---|
| **Docker Engine 28 or newer** with the Compose plugin (`docker compose`) | The `xmlnet` and `control` networks use `com.docker.network.bridge.gateway_mode_ipv4: isolated`, added in Engine 28. It removes the host from those networks. The launcher refuses older engines. |
| About 2 GB of free RAM | The containers' memory limits add up to 1,536 MB; the JVM of the `crm` service is the largest single part. |
| About 2 GB of free disk | Images built on `python:3.12-slim`, `eclipse-temurin:21-jre`, `php:8.4.27-apache` and `nginx:1.27-alpine` |
| Free ports **8780** and **8790** on `127.0.0.1` | NexaCorp Portal and the dashboard (both can be changed in `.env`) |
| Free subnets `172.30.80.0/24`–`172.30.83.0/24` | The range's networks (they can be changed in `.env`); the test project uses `172.30.86.0/24`–`172.30.89.0/24` |
| Internet access **while building** only | Base images and packages are downloaded during the first `./nexacorp up`. The running range needs no internet. |
| `bash` and `curl` | The launcher is a bash script and waits for both sites with `curl`. If `ss` is installed it also checks that the ports are free. |
| `python3` | Only for `./nexacorp test` (it runs `tools/generate_data.py --check` and `tools/verify_isolation.py` on the host) and for `main.py` |
| Node.js 22+ and Chromium (or Google Chrome) | Only for `./nexacorp test`: its browser suite drives a real headless Chromium on the host |

## First start

```bash
./nexacorp up
```

The first start:

1. checks that Docker Engine 28+ and the Compose plugin are installed;
2. copies `.env.example` to `.env` and replaces every `change-me` with a random value (24 random bytes, written
   as hexadecimal);
3. binds to `127.0.0.1`, or to the address you gave (`./nexacorp up <address>`, see
   [Reaching the range from another machine](#reaching-the-range-from-another-machine)), and warns loudly when it is
   not loopback;
4. checks that ports 8780 and 8790 are free;
5. builds the images (the first build takes a few minutes) and starts the range;
6. waits until both sites answer on `/healthz` (up to five minutes), then prints:

```
  !! INTENTIONALLY VULNERABLE TRAINING ENVIRONMENT: keep it on 127.0.0.1, never expose it. !!

  NexaCorp Portal (business application):  http://127.0.0.1:8780
  XPath Range (training dashboard):         http://127.0.0.1:8790
```

Open the dashboard at <http://127.0.0.1:8790>, pick a lab, and press **Launch lab**. The lab page lists the
account to use and has a link to NexaCorp Portal.

`python3 main.py` does the same as `./nexacorp up` and then opens the dashboard in your browser.

## Reaching the range from another machine

By default everything listens on `127.0.0.1` only. To use the range from another machine on a **trusted, isolated
lab network**, give `up` one of this machine's IPv4 addresses (see `ip -4 -o addr show`):

```bash
./nexacorp up 192.168.1.7
```

* The address applies to **this run only**. It reaches Docker Compose as `BIND_ADDRESS` in the launcher's
  environment and is never written to `.env`, `.env.example`, `docker-compose.yml` or any other file.
* Both published ports bind to that address (and no longer to `127.0.0.1`): NexaCorp Portal at
  `http://192.168.1.7:8780`, the dashboard at `http://192.168.1.7:8790`. The dashboard's links to the portal, the
  printed URLs and the launcher's readiness checks use the same address, so every lab is solvable from the other
  machine.
* `./nexacorp status` reads the address from the running gateway. `reset`, `mode`, `logs` and `stop` keep the range
  where it is.
* `./nexacorp up` (no address) returns the range to `127.0.0.1`. `./nexacorp test` always uses its own disposable
  copy on loopback.
* The launcher refuses, with a one-line reason and exit code 2 and before building or starting anything: `0.0.0.0`
  (every interface), host names such as `example.com`, malformed addresses such as `999.1.1.1`, and addresses that
  are not on this machine.

> ⚠️ While the range is bound to a network address, **every machine that can reach that address can exploit all 66
> labs**, use the dashboard and sign in with the published accounts. The launcher prints this warning on `up` and
> `status`. Return it to `127.0.0.1` with `./nexacorp up` as soon as you are done.

## Accounts

The published accounts share one password, `LAB_ACCOUNT_PASSWORD` in `.env` (default `NexaCorp!2026`). Every
account and value is synthetic.

| Account | Who | Used in |
|---|---|---|
| `jordan.reyes` | Operations Analyst (employee) | INJ-01 … INJ-03, EXT-01, BLIND-01, XP-01, XP-02, SO-01, API-01, API-02, REST-01, REST-03 … REST-09, SOAP-01, SOAP-03 … SOAP-08, GQL-01 … GQL-08, REST-VH-01 … REST-VH-04, REST-INS-03, SOAP-VH-01 … SOAP-VH-04, SOAP-INS-01, SOAP-INS-03, SOAP-INS-04, GQL-VH-01 … GQL-VH-04, GQL-INS-01, GQL-INS-02, GQL-INS-04 |
| `nina.patel` | Service Delivery Manager (line manager, can onboard) | BLIND-02, REST-INS-04 |
| `leo.martins` | Reporting Analyst (CRM, analytics, report author) | EXT-02, ERR-01, SO-02, REST-INS-01, REST-INS-02, SOAP-INS-02, GQL-INS-03 |
| `accounts@fennwick-bakeries.example` | Customer portal user (Fennwick Bakeries Ltd, CA-10023) | AUTH-02, ERR-02 and SOAP-02, to see the normal flow |

AUTH-01 and REST-02 need no account. Every other account in NexaCorp Portal has a password that is published
nowhere; the targets of the sign-in labs get a new random password on every reset.

## Commands

| Command | What it does |
|---|---|
| `./nexacorp up [address]` | Build (cached) and start everything on `127.0.0.1`, or on one of this machine's IPv4 addresses for this run only; prints the URLs and accounts. |
| `./nexacorp status` | Container status, URLs and accounts. |
| `./nexacorp logs [service]` | Follow the logs of every service, or of one (`gateway`, `portal`, `people`, `crm`, `intranet`, `validator`, `academy`). |
| `./nexacorp reset <lab-id>` | Restore one lab: new per-reset values, its dataset reloaded, the lab's target accounts signed out. |
| `./nexacorp reset` or `./nexacorp reset all` | Restore every lab and all NexaCorp data, and sign out every portal session. |
| `./nexacorp mode <lab-id\|all> <vulnerable\|secure>` | Switch one lab, or all, between the vulnerable and the patched build. |
| `./nexacorp stop` | Stop the containers and keep their data (progress, sessions, lab state). |
| `./nexacorp down` | **Remove** containers, networks, volumes and the range's images. |
| `./nexacorp test` | Run every test suite in a separate, throwaway copy of the range (see below). |

`reset` and `mode` talk to the running validator, so the range must be up. Lab ids are the folder names under
`labs/`, for example `auth-employee-signin`; the dashboard shows each lab's id. Dashboard progress (solved labs,
revealed hints) survives `reset`; clear it on the dashboard's **Progress** page.

## Settings (`.env`)

`.env` is created from `.env.example` on the first `./nexacorp up`. It is git-ignored. Edit it, then run
`./nexacorp up` again.

| Variable | Default | Notes |
|---|---|---|
| `BIND_ADDRESS` | `127.0.0.1` | **Keep it.** `./nexacorp up` always binds `127.0.0.1`, and `./nexacorp up <address>` binds another address for one run without changing this file. |
| `PORTAL_PORT` | `8780` | Host port of NexaCorp Portal |
| `DASHBOARD_PORT` | `8790` | Host port of the dashboard |
| `EDGE_SUBNET` | `172.30.80.0/24` | Publishing network (gateway only) |
| `FRONT_SUBNET` | `172.30.81.0/24` | Gateway, portal and academy |
| `XMLNET_SUBNET` | `172.30.82.0/24` | Portal, validator and the three XML data services |
| `CONTROL_SUBNET` | `172.30.83.0/24` | Academy and validator |
| `BUILD_NETWORK` | `host` | Network used only while images are built. `host` avoids MTU problems on VPN hosts; set `default` if your Docker forbids host networking for builds. |
| `LAB_ACCOUNT_PASSWORD` | `NexaCorp!2026` | Password of the four published accounts |
| `NEXACORP_DEFAULT_MODE` | `vulnerable` | The mode every lab starts in: `vulnerable` (training) or `secure` (the patched build, for demonstrations). Individual labs can be switched at any time. |
| `PORTAL_SECRET_KEY` | random | Portal session and CSRF secret |
| `ACADEMY_SECRET_KEY` | random | Dashboard session and CSRF secret |
| `SERVICE_KEY` | random | Portal → data services |
| `OBSERVER_TOKEN` | random | Portal → validator observations |
| `ACADEMY_TOKEN` | random | Dashboard → validator |
| `LAB_CONTROL_TOKEN` | random | Validator → portal session revocation |
| `PEOPLE_CONTROL_KEY`, `CRM_CONTROL_KEY`, `INTRANET_CONTROL_KEY` | random | Validator → each data service's control API |

[architecture.md](architecture.md#secrets-and-keys) explains which service holds which secret.

Always start the range through `./nexacorp`. `docker-compose.yml` contains fixed fallback values for the internal
secrets so that it can be validated without a `.env`, and those values are public.

### Changing ports

Set `PORTAL_PORT` and `DASHBOARD_PORT` in `.env`, then run `./nexacorp up`. Compose recreates the containers whose
settings changed. The dashboard's links to NexaCorp Portal follow `PORTAL_PORT`.

### Changing subnets

Docker cannot change the subnet of an existing network, so remove the networks first. Plain `docker compose
down` (run in this folder) removes the containers and networks but keeps the volumes and images:

```bash
# edit EDGE_SUBNET, FRONT_SUBNET, XMLNET_SUBNET and CONTROL_SUBNET in .env
docker compose down
./nexacorp up
```

### Changing the account password

Set `LAB_ACCOUNT_PASSWORD` and run `./nexacorp up`. The data services set the published accounts' password when
they load their datasets, so the new password applies as soon as the recreated containers start.

## Running the tests

```bash
./nexacorp test
```

1. builds every image, including the `e2e` test image;
2. checks that the committed XML datasets match the generator (`tools/generate_data.py --check`) and runs the
   launcher's own tests (`tests/launcher`: the start address and the test summary);
3. runs the unit suites of `people`, `crm`, `intranet`, `portal`, `validator` and `academy` inside their own images
   with `--network none`, a read-only root and no capabilities. Tests that compare code with the lab manifests or
   read the lab sources get them mounted read-only from this checkout, so nothing is skipped;
4. starts a **separate throwaway compose project**, `nexacorp-xpathi-test` (change the name with the
   `TEST_PROJECT` environment variable), with subnets `172.30.86.0/24`–`172.30.89.0/24`, random localhost ports
   and its own volumes;
5. runs the host-side isolation inspection and the in-container egress probes (`tools/verify_isolation.py`);
6. runs the end-to-end suite through the test copy's gateway: every lab exploited through NexaCorp Portal (its
   pages, the XML API, the REST API, the SOAP services and the GraphQL API; each Very Hard and Insane lab by
   running its own `solution.py`) and confirmed solved by the validator, then replayed against the patched build
   (blocked, lab unsolved, feature still working); the XXE probes against both XML API routes
   (`/api/employees/search` and `/api/documents/search`) in both modes, plus an oversized body; and the realism
   checks;
7. runs the browser suite (`tests/browser/`): a real headless Chromium on the host, in fresh profiles, opens the
   test copy's NexaCorp Portal and checks that the "Solve messages On | Off" pill shows on every page of the first
   tab only, that a tab opened later shows no pill but still gets the toast and the banner of a solve, and that
   picking Off or On in the pill sets the switch (`GET /__solve/settings`) and removes the pill, also after a
   reload, while a solve with the switch On still shows the toast and the banner; and that after **Reset all
   progress** a tab opened next shows neither the banner nor a toast of the cleared solve, while a new solve
   reaches both open tabs;
8. prints one line per suite (passed, failed and skipped counts) and a total, for example
   `TOTAL: 1295 passed, 0 failed, 0 skipped`, then removes the test copy. It prints *ALL TEST SUITES PASSED* and exits
   0 only when nothing failed and nothing was skipped; a suite that crashes or reports no counts is a failure
   (`tools/test_summary.py`).

A running range and its progress are never touched. Extra arguments are passed to the end-to-end pytest run, for
example `./nexacorp test -k auth-employee-signin`.

## `main.py`

| Command | What it does |
|---|---|
| `python3 main.py` | Runs `./nexacorp up`, then opens the dashboard. |
| `python3 main.py --screenshot out.png` | Renders the dashboard's Labs page on the host without Docker (the academy in-process, validator offline) and saves a screenshot with headless Chromium. |
| `python3 main.py --self-test out.json` | Starts a disposable compose project and runs a short end-to-end check: signs in as `jordan.reyes`, solves AUTH-01, confirms the same request is blocked on the patched build and that a reset restores the lab, and checks the dashboard shows the lab as solved. |

## Uninstall

```bash
./nexacorp down
```

removes the containers, networks, volumes (portal sessions, lab state, validator state and dashboard progress) and
the range's images. The base images (`python`, `eclipse-temurin`, `php`, `nginx`) stay in Docker's cache; remove
them with `docker image rm` if no other project uses them. Delete `.env` if you want new secrets on the next
start, or delete the folder to remove the range completely.
