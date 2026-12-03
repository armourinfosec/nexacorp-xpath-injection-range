# Security model

> **This environment is intentionally vulnerable.** It exists to teach XPath injection (CWE-643). Anyone who can
> reach NexaCorp Portal can exploit all 66 labs. Keep it on `127.0.0.1`, use only the synthetic accounts, and never
> expose it to a network.

## What is deliberately vulnerable

Sixty-six NexaCorp Portal features, on its pages and on its XML, REST, SOAP and GraphQL APIs, build XPath
expressions unsafely in their vulnerable build (see [lab-catalog.md](lab-catalog.md)). Each runs inside one of the
three XML data services and can be switched to its secure implementation from the dashboard (**Run against the
patched build**) or with `./nexacorp mode`.

Also deliberate:

* the *Technical details* panel of the revenue analytics page (ERR-01), which shows exceptions and the expression;
* the error details that some API features return: exception messages in a JSON body (REST-04, REST-VH-02), SOAP
  fault details (SOAP-05, SOAP-VH-02, SOAP-INS-02) and GraphQL `extensions.detail` (GQL-05, GQL-VH-02);
* the API weaknesses that the API labs use besides the injection: retired routes and SOAP actions that still
  answer, operations a WSDL declares but the developer pages leave out, GraphQL field suggestions while
  introspection is off, and fields that only introspection shows;
* the sandbox partner's sign-in (Fennwick Bakeries' account and API PIN) in the developer documentation;
* the vulnerable source code, which the dashboard shows beside the secure version on every lab page;
* the published account password (`LAB_ACCOUNT_PASSWORD`, default `NexaCorp!2026`).

Nothing else is meant to be vulnerable. Sign-in, sessions, CSRF protection, roles, the always-safe operations, the
baseline pages, `POST /api/auth/token` and `POST /api/reports/headcount` are implemented normally in both modes.
There is no XXE: every XML parser is hardened in both modes ([xml-parser-security.md](xml-parser-security.md)).

## Threat model

| Actor | Can | Must not be able to |
|---|---|---|
| Learner using NexaCorp Portal (the intended attacker) | Inject XPath into the 66 lab features (pages, the XML API, the REST API, the SOAP services and the GraphQL API); read any node of the document a lab's feature queries; sign in as the lab targets | Run code, read files, open connections, change documents through XPath, read another lab's document, reach the validator or the academy's API, reach the host or the internet from a data service |
| Anyone on the local network | Nothing: the ports are published on `127.0.0.1` only | Reach the range at all, unless it was started with `./nexacorp up <address>` |
| An injected XPath 1.0 expression | Evaluate against one lab's in-memory document, within the service's limits | Anything outside that document (see below) |
| Someone with Docker access on the host | Everything: read `.env`, exec into containers, change state | This range does not try to defend against them |

## Exposure

* **Loopback by default.** Only `gateway` publishes ports: `${BIND_ADDRESS:-127.0.0.1}:8780` (NexaCorp Portal)
  and `:8790` (the dashboard). `./nexacorp up` always binds `127.0.0.1`. `./nexacorp up <address>` binds one of this
  machine's IPv4 addresses for that run only (never `0.0.0.0`, never a host name, never an address that is not on
  this machine; the address is never written to a file) and prints, on `up` and `status`:

  ```text
  !! WARNING: the INTENTIONALLY VULNERABLE range is bound to <address>, not 127.0.0.1.
  !! Every machine that can reach <address> can exploit it. Use this only on a trusted, isolated lab network.
  !! Run ./nexacorp up (no address) to return it to 127.0.0.1.
  ```

* **One entry point.** The gateway proxies only the portal's public port and the academy. It answers 404 for
  `/internal/`, never proxies the portal's internal port 9000, the validator (7100) or the data services (8700),
  and its health endpoint listens on the container's own loopback only.
* **Identification.** The README opens with the warning, the launcher prints it on `up`, and the dashboard shows a
  warning bar on every page. NexaCorp Portal itself stays in character and shows no training wording.

## Network isolation

| Network | Internal | Isolated gateway | Members |
|---|---|---|---|
| `edge` | no | no | `gateway` |
| `front` | yes | no | `gateway`, `portal`, `academy` |
| `xmlnet` | yes | yes | `portal`, `people`, `crm`, `intranet`, `validator` |
| `control` | yes | yes | `academy`, `validator` |

* `internal: true` gives a network no route out of Docker.
* `com.docker.network.bridge.gateway_mode_ipv4: isolated` (Docker Engine 28 or newer) gives the bridge no address
  on the host, so containers on `xmlnet` and `control` cannot reach the host or anything listening on it.
* The XML data services are on `xmlnet` only: no internet, no host, no `169.254.169.254`, no external DNS, and no
  route to the academy or the gateway.
* The academy reaches only the validator.

`tools/verify_isolation.py` checks all of this on a running range: from `docker inspect`, and with `--egress` by
probing from inside each data service (TCP to `1.1.1.1:443`, `169.254.169.254:80` and the network's gateway
address, DNS for `example.com`, and the academy) with that runtime's own interpreter.

## Container hardening

Every service runs with:

* `read_only: true` (a read-only root filesystem);
* `cap_drop: [ALL]` and `security_opt: [no-new-privileges:true]`;
* `init: true` and `restart: unless-stopped`;
* a non-root user: uid 10001 for the Python and Java services, `www-data` (33) for Apache, 101 for nginx;
* a small `tmpfs` for `/tmp` (16 MB; 32 MB for the portal), plus two 1 MB tmpfs mounts for Apache's run and lock
  directories;
* only named volumes for state (`portal-data`, `people-state`, `crm-state`, `intranet-state`, `validator-data`,
  `academy-data`);
* Docker's default seccomp and AppArmor profiles.

No container has bind mounts, the Docker socket, `privileged`, host namespaces or `network_mode: host`.

### Resource limits

| Service | Memory (= swap limit) | CPUs | Processes | Other |
|---|---|---|---|---|
| `gateway` | 64 MB | 0.5 | 32 | |
| `portal` | 256 MB | 1.0 | 128 | 1024 open files |
| `people` | 256 MB | 0.5 | 64 | 1024 open files, no core dumps |
| `crm` | 384 MB | 0.5 | 128 | JVM heap `-Xmx160m`; 1024 open files, no core dumps |
| `intranet` | 192 MB | 0.5 | 64 | 1024 open files, no core dumps |
| `validator` | 192 MB | 0.5 | 64 | |
| `academy` | 192 MB | 0.5 | 64 | |

The memory limits add up to 1,536 MB.

### Request limits

| Limit | Value |
|---|---|
| Request bodies | 64 KB at the gateway, the portal and each data service |
| Input parameters | 512 characters, in both modes; a request body relayed as text (JSON, XML or a SOAP envelope) up to 64 KB |
| Documents | 4 MB per dataset or snapshot |
| JAXP expressions | 10 parenthesised groups and 100 operators (the JDK 21 defaults) |
| Code, PIN and reference checks (24 labs, listed in [architecture.md](architecture.md#data-service-contract)) | 10 attempts per 5 minutes per lab, in both modes; a lab reset clears the counter |
| GraphQL `usernameAvailable` (GQL-04) | 10 requests a minute per caller, and at most 60 uses in one request |
| GraphQL `creditCheck` (GQL-VH-01) | 3 requests a minute per caller, and at most 10 uses in one operation |
| GraphQL requests | 64 KB of query text; a batch holds at most 10 operations and counts as one request. The portal keeps these counts for one minute; a lab reset does not clear them |
| Timeouts | gateway: 5 s to connect, 60 s to read; portal → data service: 10 s; portal → validator: 2 s |
| Worker limits | `people`: one gunicorn process, a 15 s worker timeout; `intranet`: PHP `max_execution_time = 5` and `memory_limit = 96M`; `crm`: the JAXP limits above and a 160 MB heap |

## What an injected XPath 1.0 expression can and cannot do

It **can**:

* select and return any node of the one document the lab's feature queries, including attributes and comments;
* compute values with the 27 core functions and test any condition about that document;
* raise evaluation errors;
* make the service do work, bounded by the limits above.

It **cannot**:

* run code: XPath 1.0 has no such facility, no extension functions are registered (`regexp=False` in lxml,
  `FEATURE_SECURE_PROCESSING` in JAXP, `registerPhpFunctions()` never called in PHP), and no namespaces are taken
  from input;
* read files or open connections: XPath 1.0 has no `document()` (that is XSLT), and no XSLT is used;
* modify any document: XPath only reads;
* read another lab's document or the baseline: each lab's operation evaluates against that lab's own in-memory
  copy, and XPath 1.0 cannot open another one;
* reach another service: XPath does not make requests, and the data services' network has no route anywhere.

The worst case is a slow expression on a document of a few hundred kilobytes, bounded by the limits above.

## Secrets in `.env`

* `.env` is created from `.env.example` on the first `./nexacorp up`, with a random value (24 random bytes, as
  hexadecimal) for every internal secret: the service key, the three control keys, the observer, academy and
  lab-control tokens, and the portal and academy session secrets. It is git-ignored; never commit it.
* Each service receives only what it needs. The data services never receive the observer, academy or
  lab-control tokens, and each receives only its own control key. The portal never receives a control key. The
  table is in [architecture.md](architecture.md#secrets-and-keys).
* `docker-compose.yml` has fixed fallback values (`nexacorp-local-…`) so that it can be validated without a `.env`.
  Those values are public. Always start the range with `./nexacorp`, which creates `.env` first.
* Per-reset values (target passwords, codes, references) are never written to a file, an image or a snapshot.
  They exist only in the validator's database and in the data services' memory.

## How completion is verified

Lab completion comes from **observed behaviour**, never from matching the text of a payload:

* After every lab operation, NexaCorp Portal tells the validator what happened: the user-controlled inputs, the
  body it actually sent back, the record ids it rendered, the data service's mode, the trigger and any business
  event.
* The validator counts an observation only when **both** the data service and the validator's own record say
  the lab was in vulnerable mode. Secure-mode observations are shown as *blocked* activity and never solve a lab.
* It then applies the lab's rule: a session issued for an account whose password is random per reset and
  published nowhere; a hidden record that was rendered; a per-reset value that appears in the output; or a
  per-reset code used successfully in the feature's own form or API call after vulnerable-mode oracle requests.
* **Echoes never count.** A value counts only if it appears in the output and in **none** of the inputs, each
  field on its own and all fields joined. Typing the expected value into a form does nothing.
* Observations must come from the lab's own operation, since the lab's last reset. The second-order labs accept
  only the later operation that runs the stored value: the dashboard widget for SO-01, a scheduler run for SO-02,
  the pipeline for REST-07, `GetMyTeam` for SOAP-08 and a watch's matches for GQL-06. REST-INS-02, SOAP-INS-04 and
  GQL-INS-04, like every Insane lab, count only the last step of their chain.
* Guessing is not practical: an 8-character code from 32 symbols has about 1.1 × 10¹² values, and the code checks
  allow 10 attempts per 5 minutes.

## Known limits

Read these before using the range for anything beyond a personal workstation.

1. **Containers are not virtual machines.** They share the host kernel. A kernel or container-runtime
   vulnerability could break out of any container. Keep Docker and the kernel patched, and for classroom or
   shared use run the range inside a dedicated VM.
2. **Anyone who can reach port 8780 owns every lab.** They can sign in as the lab targets and read every lab
   document. Anyone who can reach port 8790 can reset labs and switch them between builds.
3. **Evidence is not tamper-proof against someone with Docker access.** The validator trusts what the portal
   reports, and someone who can run `docker` on the host can read `.env`, call any internal endpoint, or edit the
   validator's database. Completion proves that exploitation happened through the portal; it is not an exam
   system.
4. **The academy has no login.** It is built for a single learner, like the other ranges. Progress and resets are
   open to anyone who can reach port 8790.
5. **Do not expose it.** Starting it with `./nexacorp up <address>` publishes all 66 labs, the dashboard and the
   published accounts to anyone who can reach that address. Do that only on a trusted, isolated lab network, and
   run `./nexacorp up` to return to `127.0.0.1`.
6. **Resource use.** An expensive expression can keep a data service busy up to its CPU and time limits. Other
   services and the host are protected by the per-container limits.

## Responsible use

* Run the range only on a machine you own or are authorised to use, bound to `127.0.0.1`.
* Use only the synthetic accounts and data provided.
* Use the techniques you practise here only against systems you are explicitly authorised to test.
* Stop everything at once with `./nexacorp down`.

## If something looks wrong

* A data service that can reach the internet, the host or `169.254.169.254` is a bug. Run
  `python3 tools/verify_isolation.py --egress` on the running range, or `./nexacorp test` (the isolation suites will
  fail), and check that Docker Engine is 28 or newer.
* The dashboard's **Environment** page shows each data service's self-report: engine versions, parser settings, the
  uid, a read-only root, and whether egress is possible.
