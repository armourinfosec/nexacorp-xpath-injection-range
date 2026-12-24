# Troubleshooting

## `Docker Engine 28 or newer is required`

The `xmlnet` and `control` networks use the `isolated` gateway mode that Docker Engine 28 added. Check the version
with:

```bash
docker version --format '{{.Server.Version}}'
```

and upgrade Docker if it is older. Do not remove the option from `docker-compose.yml`: without it, the XML data
services could reach services on the host.

## `The Docker Compose plugin is required (docker compose)`

The launcher uses the Compose v2 plugin (`docker compose`, with a space), not the old `docker-compose` program.
Install the `docker-compose-plugin` package for your distribution, or use a Docker Desktop that includes it.

## `Port 8780 is already in use on this machine`

Another program, or another training range, holds the port. Find out which:

```bash
labctl status xpathi                 # if you use the lab harness: names the program holding a lab port
ss -ltnp 'sport = :8780'             # otherwise (add sudo to see other users' processes)
```

Intercepting proxies often listen on nearby ports. The other ranges use 8280/8290 (XSS), 8380/8390 (SQLi),
8480/8490 (OS command injection), 8580/8590 (code injection) and 8680/8690 (NoSQLi), so they can run side by side.

Free the port, or set `PORTAL_PORT` and `DASHBOARD_PORT` in `.env` and run `./nexacorp up` again. The check is
skipped when this range's own gateway is already running, and it needs `ss` to be installed.

## `Pool overlaps with other one on this address space`

Docker could not create one of the range's networks. The range pins its subnets (`172.30.80.0/24`–
`172.30.83.0/24`) because Docker's automatic allocator fails on hosts whose VPN routes cover all of IPv4. If they
collide with a network on your machine, typically a VPN or another Docker network:

```bash
ip route | grep 172.30.8                       # what else uses the range's subnets
docker network ls                              # and which Docker networks exist
```

Change `EDGE_SUBNET`, `FRONT_SUBNET`, `XMLNET_SUBNET` and `CONTROL_SUBNET` in `.env` to four free `/24`
networks, then recreate the networks from the range's folder (where `docker-compose.yml` and `.env` are):

```bash
docker compose down        # containers and networks only; volumes and images are kept
./nexacorp up
```

`./nexacorp test` always uses `172.30.86.0/24`–`172.30.89.0/24` for its throwaway copy, so those must be free
too.

## The first build is slow, or fails while downloading

The first `./nexacorp up` downloads the base images (`python:3.12-slim`, `eclipse-temurin:21-jre`,
`php:8.4.27-apache`, `nginx:1.27-alpine`) unless they are already cached, and the Python packages of the Python
services. Later builds use Docker's cache and take seconds.

If downloads hang or fail:

* on VPN hosts, MTU problems are common; the default `BUILD_NETWORK=host` builds on the host's network to avoid
  them;
* if your Docker forbids host networking for builds (`network mode "host" not supported` or similar), set
  `BUILD_NETWORK=default` in `.env`;
* check that the machine can reach Docker Hub and PyPI.

The running range never needs the internet.

## `Services did not become ready. Check: ./nexacorp logs`

The launcher waited about five minutes for NexaCorp Portal and the dashboard to answer `/healthz`. See which
service is not healthy, then read its logs:

```bash
./nexacorp status
./nexacorp logs crm          # or gateway, portal, people, intranet, validator, academy
```

* Start order matters: the portal waits for `people`, `crm` and `intranet` to be healthy; the validator waits for
  them too; the academy waits for the validator; the gateway waits for the portal and the academy. One unhealthy
  data service therefore keeps both sites down.
* The `crm` service is a JVM and takes the longest to start; its health check allows for that.
* A service that keeps restarting may have hit its memory limit:
  `docker inspect --format '{{.State.OOMKilled}}' <container>` shows it. Free memory on the host; about 2 GB is
  needed.
* A data service refuses to start if a dataset is missing, too large or not well-formed. Regenerate the datasets
  (below) and run `./nexacorp up` to rebuild.

## A page in NexaCorp Portal shows an error

NexaCorp Portal shows a product error page when the data service behind a feature is down or restarting. Check
`./nexacorp status` and `./nexacorp logs <service>`. The validator reseeds a restarted service with the same lab
values within 5 seconds.

Some errors are part of a lab: the revenue analytics page (ERR-01) shows technical details by design, and the
password recovery form (ERR-02) can answer with a server error. Through the APIs, REST-04 and REST-VH-02 return
exception messages, SOAP-05, SOAP-VH-02 and SOAP-INS-02 return SOAP fault details, and GQL-05 and GQL-VH-02 return
an error's `extensions.detail`. They are not faults.

## A lab does not turn *Solved*

* **Is the lab running the vulnerable build?** The lab page's side card shows the mode. Requests against the
  patched build are recorded as *blocked* and never solve a lab. Press **Launch lab**, or run
  `./nexacorp mode <lab-id> vulnerable`. If `NEXACORP_DEFAULT_MODE=secure` is set in `.env`, every lab starts
  patched.
* **Did you use the lab's own feature?** Only that lab's operation counts. Each feature belongs to exactly one lab;
  the lab page names the route. A Very Hard or Insane lab page names only the documented starting point: finding
  the rest is part of the lab, and an Insane lab counts only the last step of its chain.
* **Did the value come from the server?** For labs that disclose a value, a value that also appears in any of your
  inputs is ignored. Typing the expected value into a form never counts.
* **Did you reset after extracting a value?** A reset generates new values. A value extracted before the reset
  no longer works; extract it again.
* **Labs that use an extracted code need the oracle first.** BLIND-01, BLIND-02, ERR-02, XP-01, XP-02, REST-05, REST-09,
  SOAP-04, SOAP-07, GQL-04, GQL-08, REST-VH-01, REST-VH-04, SOAP-VH-01, SOAP-VH-04 and GQL-VH-01 are solved by
  using the extracted value in the feature's own form or API call, **after** at least one vulnerable-mode oracle
  request since the last reset. For ERR-02, at least one of those requests must have raised an evaluation error.
* **Rate limits.** The code, PIN and reference checks of 24 labs (listed in
  [architecture.md](architecture.md#data-service-contract)) allow 10 attempts per 5 minutes per lab, in both
  builds. Wait for the window to pass. Resetting the lab clears the counter but also changes the value.
* **GraphQL errors.** `RATE_LIMITED`: a field's requests-per-minute limit (`usernameAvailable` 10, `creditCheck` 3,
  per caller; a batch of up to 10 operations is one request); wait a minute, as a reset does not clear it.
  `TOO_MANY_ALIASES`: the field was used more times than one request or operation allows. `REQUEST_BLOCKED`: the
  API gateway's content rules refused the query text.
* **Second-order labs.** The value is stored first and counts only when a later operation runs it:
  * SO-01: the dashboard widget runs the stored search, so open `/dashboard` after saving;
  * SO-02: only a run executed by the scheduler and then opened at `/admin/reports/runs/<runId>` counts; wait until
    the run's status is complete (a few seconds), then open it;
  * REST-07: set the territory, then read `/api/v2/me/pipeline`;
  * SOAP-08: update the directory profile, then call `GetMyTeam`;
  * GQL-06: save the watch, then read `myWatches { matches }`;
  * REST-INS-02, SOAP-INS-04 and GQL-INS-04: the stored value runs in a later step of the chain, and only the
    chain's last step solves the lab.
* **JAXP expression limits.** On the `crm` labs (AUTH-02, INJ-03, EXT-02, ERR-01, ERR-02, SO-02, REST-02, REST-04,
  REST-07, SOAP-02, SOAP-05, SOAP-07, GQL-03, GQL-05, REST-VH-02, REST-INS-01, REST-INS-02, SOAP-VH-04, SOAP-INS-02,
  GQL-VH-01, GQL-VH-03, GQL-INS-03), an expression with more than 10 parenthesised groups or 100 operators is
  rejected; the labs that show errors report `JAXP0801001` or `JAXP0801002`. Shorten the payload.
* **Give it a moment.** The dashboard polls the validator every 3 seconds.

## A Very Hard or Insane solution script fails

Every Very Hard and Insane lab ships its reference solution, `labs/<lab-id>/solution.py`, also printed at the end
of its walkthrough. It needs only Python 3:

```bash
python3 labs/<lab-id>/solution.py --url http://127.0.0.1:8780 --password 'NexaCorp!2026'
```

`--url` defaults to `http://127.0.0.1:8780` and `--password` to `LAB_ACCOUNT_PASSWORD` from the environment; with
neither it exits 2. It prints its progress on stderr and one JSON line on stdout: `{"ok": true, …}` (exit code 0)
when the exploit worked, or `{"ok": false, …}` with a reason (exit code 1) when it did not. On the patched build
it stops this way within about 30 seconds: launch the lab (vulnerable build) and run it again. If earlier attempts
used up a code check's 10 attempts, wait for the window or reset the lab first.

## Resetting

| What | How | Effect |
|---|---|---|
| One lab | **Reset lab** on the lab page, or `./nexacorp reset <lab-id>` | New per-reset values, the lab's dataset reloaded and its journal dropped, the lab's target accounts signed out, its observations and solved state cleared. The mode is kept. |
| Every lab | **Reset all labs** on the Progress page, or `./nexacorp reset` (same as `reset all`) | Every lab reset, the baseline journals cleared, every portal session signed out |
| Dashboard progress | **Reset all progress** on the Progress page (one lab: its **Clear**) | Solved dates and revealed hints cleared (**Reset all progress** asks for a confirmation). The labs are not reset: a lab still solved stays cleared until you reset it and solve it again |

Lab resets keep dashboard progress. `./nexacorp reset` and `./nexacorp mode` need the range to be running; if they
fail because the validator is not running, start the range with `./nexacorp up` first.

If a lab's dataset file itself was changed by hand, regenerate the datasets and rebuild:

```bash
python3 tools/generate_data.py --check     # lists the files that differ
python3 tools/generate_data.py             # rewrites them
./nexacorp up                              # rebuilds the images that contain them
```

## Restoring everything

```bash
./nexacorp down      # removes containers, networks, volumes and the range's images
rm .env              # optional: new random secrets on the next start
./nexacorp up
```

This starts from a clean state: new secrets (if `.env` was removed), new per-reset values, no sessions, and no
dashboard progress.

## Removing the range

```bash
./nexacorp down
```

removes the containers, networks, volumes and the range's images. Base images stay in Docker's cache; remove them
with `docker image rm` if nothing else uses them. Then delete the folder.
