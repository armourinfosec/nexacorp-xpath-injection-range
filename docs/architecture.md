# Architecture

NexaCorp XPath Injection Range is an **intentionally vulnerable** training environment. It runs **NexaCorp
Portal**, the intranet and customer portal of the fictional NexaCorp Group plc, whose features look data up in
XML documents with XPath. Sixty-six of those features, on its pages and on its XML, REST, SOAP and GraphQL APIs,
build their XPath expressions unsafely. A training dashboard (the academy, branded *XPath Range*) and a validator
track the labs.

The portal never evaluates XPath itself. Every lookup is an HTTP call to one of three **XML data services**, each
running a different real XPath 1.0 engine. This document describes the services, how a request travels through
them, and the contracts between them. `services/README.md` is the reference version of the contracts; the
end-to-end tests check them.

## Services

Every image is built from a Dockerfile in `services/<name>/` (or `tests/e2e/`) with the repository's `app/`
folder as the build context, and is tagged `nexacorp-xpath-injection-range/<name>:1.0`. Nothing is
bind-mounted from the host: configuration, code and datasets are baked into the images.

| Service | Base image | Language and stack | Port(s) inside the range | Networks | Published on the host |
|---|---|---|---|---|---|
| `gateway` | `nginx:1.27-alpine` | nginx, configuration baked in | `8080` → portal, `8090` → academy, `127.0.0.1:8081` health only | `edge`, `front` | `${BIND_ADDRESS}:${PORTAL_PORT}` → 8080, `${BIND_ADDRESS}:${DASHBOARD_PORT}` → 8090 (default `127.0.0.1:8780` and `127.0.0.1:8790`) |
| `portal` | `python:3.12-slim` | Python 3.12, Flask, gunicorn, Jinja2, SQLite for sessions | `8000` public, `9000` internal | `front`, `xmlnet` | – |
| `people` | `python:3.12-slim` | Python 3.12, **lxml 6.2.1 → libxml2 2.14.6**, Flask on gunicorn (one process, 8 threads) | `8700` | `xmlnet` | – |
| `crm` | `eclipse-temurin:21-jre` | Java 21, the **JDK's built-in JAXP XPath**, `com.sun.net.httpserver`, no third-party libraries | `8700` | `xmlnet` | – |
| `intranet` | `php:8.4.27-apache` | PHP 8.4.27, **ext-dom `DOMXPath` → libxml2 2.9.14** (the Debian package in the image), Apache | `8700` | `xmlnet` | – |
| `validator` | `python:3.12-slim` | Python 3.12, Flask, SQLite | `7100` | `xmlnet`, `control` | – |
| `academy` | `python:3.12-slim` | Python 3.12, Flask, Jinja2, SQLite | `8100` | `front`, `control` | – |
| `e2e` (profile `test` only) | `python:3.12-slim` | pytest, requests, PyYAML | – | `front`, `control` | – |

What each one does:

* **`gateway`** is the only entry point and the only container on a network that is not internal. It proxies
  port 8080 to NexaCorp Portal and port 8090 to the academy, answers 404 for any path under `/internal/`, hides
  its version (`server_tokens off`) and caps request bodies at 64 KB. It runs as uid 101.
* **`portal`** is NexaCorp Portal, the business application: server-rendered pages, server-side sessions, CSRF
  protection, the customer portal under `/account`, the public XML API under `/api/`, the Workplace REST API under
  `/api/v2/`, the SOAP services under `/soap/` and GraphQL at `/graphql` and `/partners/graphql`. **It never parses
  XML and never evaluates XPath**: an XML request body (the XML API, or a REST request sent as XML) and a SOAP
  envelope are relayed to the data service as text, and a GraphQL field is resolved by calling the operation its
  mapping file names, with any XML argument passed on as a string. Each data operation is a call to the data
  service that owns the dataset. After each lab operation it reports what it showed the learner to
  the validator (an *observation*). Its internal endpoint, `/internal/sessions/revoke` on port 9000, is never
  proxied by the gateway.
* **`people`** (*NexaCorp Directory Service*) holds employees, sign-in accounts, roles, the organisation chart,
  onboarding requests and saved searches. 24 labs (7 on pages and the XML API, 17 on the REST, SOAP and GraphQL APIs).
  The API labs' datasets add the site and facilities directory, skills and learning vouchers, team exports and
  payroll batches, the payroll bureau's pay runs and starter files, directory cards and Board committee packs.
* **`crm`** (*NexaCorp CRM Service*) holds customers, customer portal accounts, projects, analytics and report
  definitions, and runs a scheduler thread for queued report runs. 22 labs (6 on pages, 16 on the APIs). The API
  labs' datasets add partner accounts, invoices and statements, territories, resellers, e-mail digests and
  forecasts, loan facilities, credit control cases, credit notes and remittances.
* **`intranet`** (*NexaCorp Intranet and Document Registry*) holds department pages, announcements, documents,
  legal-hold archives and the documents XML API. 20 labs (4 on pages and the XML API, 16 on the APIs). The API labs'
  datasets add the Records Centre's boxes and archive deposits, the retention calendar, record alerts, Legal Hub
  matters and document revision histories.
* **`validator`** is the one authority on lab state. It generates the per-reset values, seeds the data services,
  switches lab modes, receives observations from the portal, evaluates each lab's completion rule and runs
  resets.
* **`academy`** is the training dashboard: catalogue, lab pages, hints, walkthroughs, the source code of both
  implementations, progress, accounts, environment and these documents. It talks only to the validator.
* **`e2e`** exists only in the throwaway test project started by `./nexacorp test`. It drives NexaCorp Portal
  through the gateway exactly like a learner.

### The three XPath engines

| Engine | Service | Labs | Variable binding | How errors reach the application |
|---|---|---|---|---|
| libxml2 2.14.6 through lxml 6.2.1 | `people` | AUTH-01, INJ-01, EXT-01, BLIND-02, XP-01, SO-01, API-01, REST-01, REST-06, REST-09, SOAP-01, SOAP-04, SOAP-08, GQL-01, GQL-04, GQL-08, REST-VH-01, REST-VH-04, REST-INS-04, SOAP-VH-02, SOAP-VH-03, SOAP-INS-01, GQL-VH-04, GQL-INS-04 | yes (`$name` keyword arguments) | `XPathEvalError` with terse messages |
| JDK 21.0.13 JAXP (`com.sun.org.apache.xpath.internal`, a fork of Apache Xalan's XPath) | `crm` | AUTH-02, INJ-03, EXT-02, ERR-01, ERR-02, SO-02, REST-02, REST-04, REST-07, SOAP-02, SOAP-05, SOAP-07, GQL-03, GQL-05, REST-VH-02, REST-INS-01, REST-INS-02, SOAP-VH-04, SOAP-INS-02, GQL-VH-01, GQL-VH-03, GQL-INS-03 | yes (`XPathVariableResolver`) | `XPathExpressionException` with descriptive messages |
| PHP 8.4.27 `DOMXPath` on libxml2 2.9.14 | `intranet` | INJ-02, BLIND-01, XP-02, API-02, REST-03, REST-05, REST-08, SOAP-03, SOAP-06, GQL-02, GQL-06, GQL-07, REST-VH-03, REST-INS-03, SOAP-VH-01, SOAP-INS-03, SOAP-INS-04, GQL-VH-02, GQL-INS-01, GQL-INS-02 | **no** | libxml2 errors, which the intranet never shows |

All three implement **XPath 1.0 only**. The details, including what each engine reports and the JAXP
expression limits, are in [xpath-1.0-reference.md](xpath-1.0-reference.md).

## Networks

```
                127.0.0.1:8780          127.0.0.1:8790
                       │                       │
   ┌──── edge (bridge, NOT internal: publishing only) ────┐
   │                      gateway                         │
   └───────────────────────────┬──────────────────────────┘
   ┌──── front (internal) ─────┴──────────────────────────┐
   │   gateway        portal        academy      (e2e)    │
   └─────────────────────┬──────────────┬─────────────────┘
   ┌──── xmlnet (internal, isolated) ───┴──┐   ┌──── control (internal, isolated) ────┐
   │  portal  people  crm  intranet        │   │  academy   validator   (e2e)          │
   │  validator                            │   └───────────────────────────────────────┘
   └───────────────────────────────────────┘
```

| Network | Subnet (default, `.env`) | `internal` | Gateway mode | Members |
|---|---|---|---|---|
| `edge` | `172.30.80.0/24` (`EDGE_SUBNET`) | no | default | `gateway` |
| `front` | `172.30.81.0/24` (`FRONT_SUBNET`) | yes | default | `gateway`, `portal`, `academy`, `e2e` |
| `xmlnet` | `172.30.82.0/24` (`XMLNET_SUBNET`) | yes | `isolated` | `portal`, `people`, `crm`, `intranet`, `validator` |
| `control` | `172.30.83.0/24` (`CONTROL_SUBNET`) | yes | `isolated` | `academy`, `validator`, `e2e` |

* An `internal` network has no route out of Docker. `xmlnet` and `control` also set
  `com.docker.network.bridge.gateway_mode_ipv4: isolated` (Docker Engine 28 or newer): the bridge gets no
  address on the host, so containers on it cannot reach the host or services listening on it either.
* The three data services are attached to `xmlnet` only. They cannot reach the internet, the host,
  `169.254.169.254`, external DNS, the academy or the gateway.
* The academy reaches only the validator. The validator is the only service on both `xmlnet` and `control`.
* Subnets are pinned because Docker's automatic allocator fails on hosts whose VPN routes cover all of IPv4.
  The test project uses `172.30.86.0/24`–`172.30.89.0/24`.
* No service uses `network_mode: host`. `BUILD_NETWORK` (default `host`) applies only while images are built.

Who talks to whom:

| Service | Talks to |
|---|---|
| `gateway` | `portal:8000`, `academy:8100` |
| `portal` | `people`, `crm` and `intranet` on `:8700` (operations and data queries), `validator:7100` (observations) |
| `people`, `crm`, `intranet` | nothing; they only answer |
| `validator` | the data services' control API on `:8700`, `portal:9000` (session revocation) |
| `academy` | `validator:7100` |

## One request, end to end

The employee directory search (INJ-01) as an example:

1. The browser sends `GET /employees?q=…` to `127.0.0.1:8780`. Docker forwards it to the gateway's port 8080,
   which proxies it to `portal:8000`.
2. The portal checks the session cookie (`nexacorp_portal_sid`) and the user's roles. Forms also carry a CSRF
   token.
3. The portal calls the data service that owns the employee directory:
   `POST http://people:8700/v1/ops/directory.search` with the header `X-NexaCorp-Service-Key` and the body
   `{"params": {"q": "…"}, "actor": {"id": "U1104", "kind": "employee", …, "roles": ["employee"]}, "request_ref": "r-…"}`.
4. The people service maps the operation `directory.search` to the lab that owns it
   (`basic-employee-directory`), looks up that lab's current mode, and runs either the vulnerable or the secure
   implementation against **that lab's own in-memory document**.
5. It answers
   `{"ok": true, "result": {"employees": […]}, "meta": {"op", "mode", "selected": ["E1001", …], "count", "elapsed_ms", "error_kind", "expression", "event"}}`.
   `selected` lists the ids of the business objects returned; `expression` is the XPath that was evaluated.
6. The portal renders the result page. It never displays `meta.expression`, and the page contains no lab
   wording.
7. Once the response is built (a Flask `after_request` hook), the portal sends an observation to the validator
   (`POST /v1/observations`, header `X-Observer-Token`, best effort with a 2-second timeout): the inputs, the
   body it is returning, the ids it rendered, the service's mode, the trigger and any business event.
8. The validator counts the observation only if the service reported `vulnerable` **and** its own record says the
   lab is vulnerable. It evaluates the lab's completion rule and, when it holds, stores the solve time and an
   evidence line.
9. The academy polls the validator every 3 seconds and marks the lab *Solved*. Its own progress store keeps the
   first solve.

## Vulnerable and secure builds side by side

* Both implementations of every lab operation ship **in the same image and are always loaded**: for example
  `vulnerable_signin()` and `secure_signin()` in `people`, `vulnerableAuthenticate()` and
  `secureAuthenticate()` in `crm`. The service picks one per request from the lab's current mode.
* Source regions are marked `@region vulnerable` and `@region secure` (with `# @endregion` or `// @endregion`)
  in all three languages, so the academy's code view shows them side by side.
* The mode is set **per lab at run time**:
  * *Launch lab* on the lab page sets vulnerable, and *Run against the patched build* sets secure;
  * `./nexacorp mode <lab-id|all> <vulnerable|secure>` does the same from the shell;
  * `NEXACORP_DEFAULT_MODE=secure` in `.env` starts every lab patched.
* NexaCorp Portal is identical in both modes. Only the data service's implementation of that one operation
  changes, so you can replay the same request against the fix on the same URL.
* Each feature belongs to exactly one lab, so all 66 labs are live at once and switching one does not affect the
  others. A reset keeps the lab's mode.
* Secure-mode observations are recorded and shown as *blocked* activity, but never solve a lab.
* Some operations are marked *always safe* in the contract: they run on the lab's dataset but have no vulnerable
  version (for example releasing a document with its code, or saving a search). Pages that are not labs read a
  separate **baseline** dataset through `/v1/data/<query>`, which is never mode-dependent.

## Data-service contract

The contract is the same in Python, Java and PHP. Each data service listens on port 8700 on `xmlnet` only. All
bodies are JSON (UTF-8, snake_case keys). Bodies over 64 KB are refused with 413.

| Endpoint | Auth header | Purpose |
|---|---|---|
| `GET /healthz` | none | `{ok, service, engine, engine_version, binding, binding_version, xpath_version: "1.0"}` |
| `POST /v1/ops/<op>` | `X-NexaCorp-Service-Key` | A business operation. Request `{params, actor, request_ref}`; response `{ok, result, meta}` or `{ok: false, error: {kind, message, detail?}, meta}`. |
| `POST /v1/data/<query>` | `X-NexaCorp-Service-Key` | Baseline reads and audit writes for the pages that are not labs. Always the safe implementation. |
| `GET /v1/control/status` | `X-NexaCorp-Control-Key` | Per lab: `mode`, `seeded`, `last_reset_at`, node count |
| `POST /v1/control/labs/<lab>/reset` | `X-NexaCorp-Control-Key` | `{seed: {name: value, …}}`: drop the lab's journal, reload the pristine dataset, write the seed through DOM calls, clear the lab's rate-limit counters, keep the mode, set `seeded: true` |
| `POST /v1/control/labs/<lab>/mode` | `X-NexaCorp-Control-Key` | `{mode: "vulnerable" \| "secure"}` |
| `POST /v1/control/baseline/reset` | `X-NexaCorp-Control-Key` | Clear the baseline journals (audit events, tickets and so on) |
| `GET /v1/control/info` | `X-NexaCorp-Control-Key` | Self-report: engine and binding versions, XPath version, variable binding, the parser settings in force, the uid, a read-only root, and whether egress is possible |

A wrong or missing key gives 401; an unknown operation or lab gives 404. The service key is shared by the portal
and the three data services. Each data service has its **own** control key, held otherwise only by the
validator.

**Operations and labs.** The data services map each operation to the lab that owns it, so the portal never knows
a lab id and no lab wording can reach a page or header. The complete operation catalogue, with parameters and
results, is in `services/README.md`. In short:

| Service | Lab operations (vulnerable or secure by mode) |
|---|---|
| `people` | `auth.signin` (AUTH-01), `directory.search` (INJ-01), `profile.section` (EXT-01), `onboarding.username_available` (BLIND-02), `org.unit` (XP-01), `searches.run_for_owner` (SO-01), `api.employees_search` (API-01) |
| `crm` | `portal.signin` (AUTH-02), `projects.list` (INJ-03), `customers.search` (EXT-02), `analytics.segment_revenue` (ERR-01), `portal.request_recovery` (ERR-02), the scheduler's report runs (SO-02) |
| `intranet` | `departments.lookup` (INJ-02), `documents.search` (BLIND-01), `documents.expert_search` (XP-02), `api.documents_search` (API-02) |

The API labs follow the same rule, with the API in the operation's name: `rest.*` for the REST API (the result
is the HTTP status and the JSON body, which the portal relays unchanged), `soap.*` for the SOAP actions (the params
carry the envelope as text, the SOAP version and the action; the service parses the envelope with its hardened
parser and answers with an envelope or a fault) and `gql.*` for GraphQL fields (the params are `{args, parent}`:
the field's arguments and the object its parent field returned; the result is `{data}`). The portal's mapping
files in `services/portal/nexacorp/graphql/` name the operation behind each GraphQL field. Each lab's operations
are listed in its manifest (`application.operations`). A Very Hard or Insane lab can own several operations, page
operations among them for the page steps of a chain; each still belongs to that lab only, and only the operations
in its `completion` rule can solve it (for an Insane lab, the chain's last step).

**Results.** `meta.selected` holds the ids of the business objects returned (employees, accounts, units,
departments, customers, projects, documents, remittances and so on). `meta.event` names a business event that
succeeded: `session.issued`, `account.activated`, `recovery.completed`, `document.released`, `archive.unlocked` or
`briefing.opened`, each with the object id. `error.kind` is a short code such as `invalid_credentials`,
`not_found`, `validation`, `forbidden`, `rate_limited`, `query_error`, `report_error` (ERR-01), `internal` (ERR-02)
or `bad_request` (the XML API); a GraphQL error carries it upper-cased as `extensions.code`. `error.detail` is set
only where a vulnerable implementation deliberately leaks it: ERR-01, GQL-05 and GQL-VH-02 (the portal returns it
as the GraphQL error's `extensions.detail`). The REST and SOAP labs that leak errors on purpose put them in the
response they build instead: the JSON body (REST-04, REST-VH-02) or the SOAP fault's detail (SOAP-05, SOAP-VH-02,
SOAP-INS-02).

**Rate limits.** Every step that checks a code, a PIN or a reference allows 10 attempts per 5 minutes per lab, in
both modes: in BLIND-01, BLIND-02, ERR-02, XP-01, XP-02, REST-05, REST-09, SOAP-04, SOAP-07, GQL-04, GQL-08,
REST-VH-01, REST-VH-04, REST-INS-02, REST-INS-04, SOAP-VH-01, SOAP-VH-04, SOAP-INS-01, SOAP-INS-02, SOAP-INS-04,
GQL-VH-01, GQL-INS-01, GQL-INS-02 and GQL-INS-04. A reset clears the counter. NexaCorp Portal also limits two
GraphQL fields per caller ([security-model.md](security-model.md#request-limits)).

**Start-up.** A data service starts every lab in `NEXACORP_DEFAULT_MODE` with `seeded: false` and the per-reset
placeholders empty. The validator's reconciler seeds it and sets the recorded mode within 5 seconds.

## Observations

The portal sends one observation after every `/v1/ops/` call (never for `/v1/data/`):

```json
{"op": "directory.search", "service": "people", "trigger": "interactive", "actor": "U1104",
 "request_ref": "r-…", "inputs": {"q": "…"}, "output_text": "<html>…</html>",
 "status": 200, "service_mode": "vulnerable", "selected": ["E1001", "E1199"], "error_kind": null,
 "expression": "…", "event": null}
```

* `trigger` is `interactive` (a form or page), `dashboard` (the saved-search widget on `/dashboard`), `api`
  (`/api/*`, `/soap/*`, `/graphql` and `/partners/graphql`) or `scheduled-view` (viewing a report run that the scheduler executed).
* `output_text` is the body the portal actually sent back (HTML, XML or JSON), at most 256 KB.
* `inputs` holds every user-controlled field. The validator uses it only to **exclude echoes**: a value that
  appears in any input does not count as disclosed.
* Only the portal holds `OBSERVER_TOKEN`. The data services never see it.

## Validator

**Completion rules.** Each manifest's `completion.type` selects one of four rules. Every rule needs vulnerable-mode
observations from that lab's own operation since the lab's last reset.

| Type | Labs | Rule |
|---|---|---|
| `session-as` | AUTH-01, AUTH-02, REST-02, SOAP-02, GQL-03 | The sign-in operation issued a session (`session.issued`) for the designated account, whose password is random per reset and published nowhere. |
| `record-exposure` | INJ-01, INJ-02, INJ-03, API-02, REST-01, REST-07, REST-08, SOAP-01, SOAP-06, SOAP-08, GQL-01, GQL-06, GQL-07, REST-VH-03, SOAP-VH-03, GQL-VH-03, GQL-VH-04 | The designated record's id is in `selected` and was rendered. |
| `record-exposure` with a trigger | SO-01, SO-02 | As above, but only from the later operation: the dashboard widget run (`dashboard`) for SO-01, a scheduler run viewed by the learner (`scheduled-view`) for SO-02. |
| `value-disclosure` | EXT-01, EXT-02, ERR-01, API-01, REST-03, REST-04, REST-06, SOAP-03, SOAP-05, GQL-02, GQL-05, REST-VH-02, REST-INS-01, REST-INS-02, REST-INS-03, REST-INS-04, SOAP-VH-02, SOAP-INS-01, SOAP-INS-02, SOAP-INS-03, SOAP-INS-04, GQL-VH-02, GQL-INS-01, GQL-INS-02, GQL-INS-03, GQL-INS-04 | The per-reset value appears in `output_text` and in none of the inputs (each field, and all fields joined). |
| `blind-use` | BLIND-01, BLIND-02, ERR-02, XP-01, XP-02, REST-05, REST-09, SOAP-04, SOAP-07, GQL-04, GQL-08, REST-VH-01, REST-VH-04, SOAP-VH-01, SOAP-VH-04, GQL-VH-01 | The business event succeeded with the per-reset value (`document.released`, `account.activated`, `recovery.completed`, `briefing.opened`, `archive.unlocked`), **and** at least one vulnerable-mode oracle request was observed since the reset. For ERR-02, at least one of those requests must have raised an evaluation error. |

Nothing is judged from the text of a payload. The validator stores the solve time and a readable evidence line.

**Per-reset values.** The validator generates each lab's values from the manifest's `secrets` list (name, alphabet,
length, prefix) and sends them to the owning service in the reset call. The formats are listed in
[xml-data-model.md](xml-data-model.md#per-reset-values).

**Reset of one lab** (the lab page's *Reset lab*, or `./nexacorp reset <lab-id>`):

1. new per-reset values are generated;
2. the owning service's `/v1/control/labs/<lab>/reset` drops the lab's journal, reloads the pristine dataset from
   the image and writes the values through DOM calls, keeping the mode;
3. the portal's `/internal/sessions/revoke` signs out the lab's designated accounts (header
   `X-Lab-Control-Token`);
4. the lab's observations and solved state are cleared. Academy progress is kept.

**Reset of all labs** (*Reset all labs* on the Progress page, `./nexacorp reset` or `./nexacorp reset all`) resets
every lab, clears the baseline journals and revokes every portal session.

**Reconciler.** Every 5 seconds the validator reads each data service's status. A lab that reports
`seeded: false` (after a service restart, or `./nexacorp stop` and `up`) is seeded again with the **stored**
values and its recorded mode, so a value a learner has already extracted stays valid until a real reset.

## Academy

* It loads its catalogue from the manifests and keeps progress (solved dates, revealed hints) in SQLite on the
  `academy-data` volume. Progress survives lab resets; *Reset all progress* on the Progress page (or a lab's
  *Clear* there) clears it. Clearing progress does not reset the labs, so the validator may still report a cleared
  lab solved: the academy remembers that solve (the lab's generation and solve time) and never records or announces
  it again. A new solve counts as usual: after a reset of the lab, or the first solve of a lab that was not solved
  when its progress was cleared.
* Pages: **Labs** (catalogue with progress bars by category and by difficulty, filters for category, difficulty
  (Beginner, Intermediate, Advanced, Very Hard and Insane), status and engine, and a search), the **lab page**
  (scenario, details, objectives, accounts, hints, walkthrough, source-to-sink flow, root cause and remediation, the
  vulnerable and secure source, reset procedure and manifest, activity), **Progress**, **Accounts**,
  **Environment** (service health, engine versions and the parser self-reports from `/v1/control/info`, lab
  modes) and **Docs** (these files).
* The lab page's *XPath expression built* panel shows the expressions the vulnerable code built for your recent
  requests. It appears only for the twelve Beginner labs (manifest `academy.show_query_log: true`), never for the
  blind or error-based labs, where it would give the oracle away.
* The Very Hard and Insane lab pages do not name the vulnerable input (*Found as part of the lab*), and the
  catalogue and its search leave it out too. Their hints stay behind the hint button, and each walkthrough ends
  with the lab's complete solution script (`labs/<lab-id>/solution.py`, copied into the academy image).
* It calls the validator with `X-Academy-Token` on the `control` network: lab list and state, launch, mode,
  reset, reset all, mode for all, and the environment report.
* Its session cookie is `nexacorp_academy_sid`. Every cookie in this range starts with `nexacorp_`, because
  browsers share cookies for `127.0.0.1` across ports and the other training ranges use their own names.
* Its pages use a strict Content Security Policy (`script-src 'self'`, no inline script).

## Solve notification

When a lab is solved the learner hears about it at once: a toast and a banner in the academy, and, behind an
**On | Off** switch that starts On, the same toast and a banner inside NexaCorp Portal (the shared files and
contract of `templates/solve-notification.md`). This changes how a solve is *announced*, never how it is
*decided*: the validator's rules and every vulnerable and secure code path are unchanged.

* **The feed lives in the academy.** It serves `/__solve/` itself: the shared `notify.js` and `notify.css`,
  `GET`/`POST /__solve/settings` (JSON only; a form `POST` gets 415) and the `GET /__solve/events` stream. The
  gateway proxies the portal origin's `/__solve/` to the academy too (`location ^~ /__solve/`, unbuffered), adding
  `X-Solve-Surface: app` so `academy_url` uses the dashboard's published port on the address the learner used.
* **A server-side check, not a page view.** The academy used to mirror the validator's verdicts only when a page
  asked. A timer now runs that same check every 2 s in one academy process (an exclusive file lock elects it) and
  records each lab's current generation and its solve in the academy's SQLite store. Every stream reads that
  store every half second, so a solve reaches it within about 3 s with no academy page open, and a switch change
  reaches every open page within a second. The validator's answer to the portal still carries no outcome.
* **The switch** (`in_app`) is kept in the same store: it survives `stop`, `up` and every reset; `down` removes the
  volume and returns it to On. It is changed from the dashboard's **On | Off** control (lab page and Progress
  page), or from the portal's "Solve messages On | Off" pill, which shows on the portal's **first launch only**:
  every page of the browser tab that first opens it (`notify.js` remembers this in the portal origin's
  `localStorage` key `solve-notify:launched` and marks that tab in `sessionStorage` `solve-notify:first-launch`;
  where storage is blocked the pill shows on every launch), and only until the learner picks On or Off in it. That
  choice sets the switch, and the pill goes: `notify.js` clears the tab's `solve-notify:first-launch`, so it does
  not come back on that tab's other pages or reloads. Toasts and banners still appear in every portal tab while the
  switch is On.
* **In the portal** the gateway adds `<script src="/__solve/notify.js" data-surface="app" defer>` before `</body>`
  of every HTML page (`sub_filter`). The portal's own code, routes and Content-Security-Policy are unchanged: the
  script, its stylesheet and the stream are same-origin, which `script-src 'self'` and `style-src 'self'` allow.
  JSON and XML answers pass through untouched. The validator never loads portal pages, so its verdicts cannot
  change.

## Secrets and keys

All of these are generated into `.env` on the first `./nexacorp up`.

| Variable | Held by | Header or use |
|---|---|---|
| `SERVICE_KEY` | portal, people, crm, intranet | `X-NexaCorp-Service-Key` on `/v1/ops/` and `/v1/data/` |
| `PEOPLE_CONTROL_KEY`, `CRM_CONTROL_KEY`, `INTRANET_CONTROL_KEY` | validator; each data service receives only its own, as `CONTROL_KEY` | `X-NexaCorp-Control-Key` on `/v1/control/` |
| `OBSERVER_TOKEN` | portal, validator | `X-Observer-Token` on `/v1/observations` |
| `ACADEMY_TOKEN` | academy, validator (and the e2e tests) | `X-Academy-Token` on the validator's lab API |
| `LAB_CONTROL_TOKEN` | validator, portal | `X-Lab-Control-Token` on `portal:9000/internal/sessions/revoke` |
| `PORTAL_SECRET_KEY`, `ACADEMY_SECRET_KEY` | portal, academy | Session and CSRF secrets |
| `LAB_ACCOUNT_PASSWORD` | people, crm, intranet, academy (and the e2e tests) | Password of the published accounts (default `NexaCorp!2026`) |

The data services never receive the observer, academy or lab-control tokens, and the portal never receives a
control key.

## Manifests as the single source

Each lab has `labs/<lab-id>/lab-manifest.yaml`. It is the only description of the lab; nothing keeps a copy in
source code.

* Catalogue: `id`, `number`, `code`, `title`, `category`, `difficulty`, `summary`, `scenario`, `objective`.
* `application`: feature, route, method, `operations`, vulnerable parameter, other parameters, accounts.
* `xml`: data source, document root, nodes of interest. `engine`: service, name, version, binding,
  `xpath_version: "1.0"`, `variable_binding`.
* `cwe` (always `CWE-643`), `learning_objectives`, `prerequisites`.
* `secrets` (per-reset values), `completion` (rule type, operations, object, condition, evidence), `reset`
  (procedure and datasets).
* `secure_implementation`, `implementation` (the source regions), `xpath` (vulnerable and secure templates),
  `source_to_sink`, `root_cause`, `remediation`.
* `hints`, `academy.show_query_log`, `regression_test`, `walkthrough`.
* API labs: `api`, `technique` (the category the lab teaches) and `api_entry` (the documented starting point:
  endpoint, documentation and a description). Very Hard labs add `very_hard_rules` (the rules they meet); Insane
  labs add `way_in`, `techniques` and `chain` (each step's interface, technique and result).

Who reads them:

* the **academy** reads everything;
* the **validator** reads `application.operations`, `secrets` and `completion`;
* the **data services** hard-code their own operation-to-lab map, and a test checks it against the manifests;
* `tools/generate_lab_catalog.py` generates [lab-catalog.md](lab-catalog.md);
* the end-to-end suite has a flow for each of the 66 manifests and fails if one is missing; the flow of a Very
  Hard or Insane lab runs the lab's `solution.py`.

## Repository layout

```text
app/
├── README.md  LICENSE  .env.example  .gitignore  .dockerignore  docker-compose.yml
├── nexacorp                 launcher (bash): up [address] | stop | down | status | logs [svc] | reset [<lab-id>|all]
│                            | mode <lab-id|all> <vulnerable|secure> | test
├── main.py                  python3 main.py | --screenshot out.png | --self-test out.json
├── MECHANICS.md  mechanics.json   the range's numbers, each with its source
├── .github/                 banner.html, banner.png, brand/
├── docs/                    these documents (lab-catalog.md is generated)
├── labs/<lab-id>/           lab-manifest.yaml, walkthrough.md, data/<document>.xml (the lab's own dataset),
│                            solution.py (Very Hard and Insane labs)
├── services/
│   ├── README.md            the service contracts
│   ├── gateway/             Dockerfile, nginx.conf
│   ├── portal/              nexacorp/ (app, views, templates, static, graphql/ for the GraphQL schemas and field
│   │                        mappings, wsdl/ for the SOAP descriptions), tests/
│   ├── people/              directory_service/ (store, xmlparser, labs/*.py, schemas/), data/baseline/*.xml, tests/
│   ├── crm/                 src/main/java/com/nexacorp/crm/ (server, store, parser, scheduler, labs/*.java),
│   │                        data/baseline/*.xml, tests
│   ├── intranet/            src/ (server, store, Parser.php, XPathQuote.php, Labs/*.php), data/baseline/*.xml, tests/
│   ├── validator/           validator/ (rules, store, seeds, reconciler, api), tests/
│   └── academy/             academy/ (static, templates), tests/
├── tests/
│   ├── e2e/                 Dockerfile, the end-to-end suites (labs, parsers, realism, solve notification) and
│   │                        the lab flows per API and service (flows_*.py)
│   ├── browser/             the headless Chromium suite (solve notification pill)
│   └── launcher/            the launcher's tests (start address, test summary)
└── tools/                   generate_data.py, generate_lab_catalog.py, verify_isolation.py, test_summary.py
```

Each lab's dataset lives beside its manifest in `labs/<lab-id>/data/`. A data service copies in only the lab
folders it owns at build time, under `/opt/nexacorp/labs` (read-only), and its baseline documents under
`/opt/nexacorp/data`. Journals live on the service's named volume under `/var/lib/nexacorp/state`.
