<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/brand/armour-infosec-on-dark-1200.png">
    <img src=".github/brand/armour-infosec-on-light-1200.png" alt="Armour Infosec" width="360">
  </picture>
</p>

<p align="center">
  <img src=".github/banner.png" alt="NexaCorp XPath Injection Range — 17 hands-on XPath injection labs in a realistic enterprise portal, on three real XPath 1.0 engines" width="100%">
</p>

# NexaCorp XPath Injection Range

> ⚠️ **Intentionally vulnerable security training environment.** NexaCorp Portal contains deliberate XPath
> injection vulnerabilities (CWE-643). Run it only on your own machine. It runs on `127.0.0.1` by default and must
> never be exposed on a shared or public network. Use only the synthetic accounts below.

This range teaches you to find, exploit, understand and fix **XPath injection** in the normal workflows of a
realistic enterprise product: sign-in bypass, basic injection, data extraction, blind, error-based,
XPath 1.0-specific, second-order and XML-API injection. The labs run on three real **XPath 1.0** engines:
**libxml2** (through Python's lxml), the **JDK 21 JAXP** implementation and **PHP 8.4 DOMXPath**.

| Interface | URL | Purpose |
|---|---|---|
| **XPath Range** (NexaCorp Security Academy) | http://127.0.0.1:8790 | Training dashboard: lab catalogue, objectives, hints, walkthroughs, vulnerable vs secure source, launch, patched-build switch, reset, progress |
| **NexaCorp Portal** | http://127.0.0.1:8780 | The business application under test: the intranet and customer portal of NexaCorp Group plc (employee directory, organisation chart, departments, customers, projects, documents, analytics, support, administration, customer portal, XML API) |

NexaCorp Portal looks and behaves like a real product and contains no training wording or hints. Everything about
the labs lives in the dashboard.

## Quick start

Requirements: Docker Engine **28+** with the Compose plugin, about 2 GB of free RAM and 2 GB of disk, ports 8780 and
8790 free, and internet access while the images build.

```bash
./nexacorp up        # build and start (the first build takes a few minutes)
# open http://127.0.0.1:8790, pick a lab and press "Launch lab"
./nexacorp down      # stop and remove containers, networks, volumes and images
```

Other commands: `./nexacorp stop | status | logs [service] | reset [lab-id|all] | mode <lab-id|all> <vulnerable|secure> | test`.
`python3 main.py` does the same as `up` and opens the dashboard.

**Reaching it from another machine.** The range runs on `127.0.0.1` by default. To use it from another machine on
a trusted lab network, start it on one of this machine's IPv4 addresses, for that run only:

```bash
./nexacorp up 192.168.1.7   # NexaCorp Portal on http://192.168.1.7:8780, the dashboard on http://192.168.1.7:8790
./nexacorp up               # back to 127.0.0.1
```

> ⚠️ On any address other than `127.0.0.1` the intentionally vulnerable range is reachable by **every machine that
> can reach that address**. Use it only on a trusted, isolated network. The launcher refuses `0.0.0.0`, host names
> and addresses that are not on this machine, and never writes the address to `.env` or any other file.

Accounts (synthetic; password `NexaCorp!2026`, set as `LAB_ACCOUNT_PASSWORD` in `.env`):

| Username | Role |
|---|---|
| `jordan.reyes` | Operations Analyst (employee) |
| `nina.patel` | Service Delivery Manager (line manager, onboarding) |
| `leo.martins` | Reporting Analyst (customers, analytics, report builder) |
| `accounts@fennwick-bakeries.example` | Customer portal user (Fennwick Bakeries Ltd, CA-10023) |

## Labs

<!-- lab-table:start -->
| # | Lab | Category | Difficulty | Feature (route) | Engine |
|---|---|---|---|---|---|
| AUTH-01 | Employee sign-in: bypassing an XPath credential check | Authentication bypass | Beginner | Employee sign-in (`/login`) | libxml2 (lxml) |
| AUTH-02 | Customer portal sign-in: beating an exactly-one-match rule | Authentication bypass | Intermediate | Customer portal sign-in (`/account/login`) | JDK JAXP |
| INJ-01 | Employee directory: revealing unlisted staff | Basic injection | Beginner | Employee directory search (`/employees`) | libxml2 (lxml) |
| INJ-02 | Department lookup: selecting an unpublished department | Basic injection | Beginner | Department lookup (`/departments?code=`) | PHP DOMXPath |
| INJ-03 | Project portfolio: numeric filter injection | Basic injection | Beginner | Project portfolio filter (`/projects?year=`) | JDK JAXP |
| EXT-01 | Employee profile tabs: selecting hidden nodes and attributes | Data extraction | Intermediate | Employee profile tabs (`/employees/[employeeId]?section=`) | libxml2 (lxml) |
| EXT-02 | Customer search: union and document enumeration | Data extraction | Intermediate | Customer search (`/customers/search?q=`) | JDK JAXP |
| BLIND-01 | Document search: boolean blind extraction | Blind injection | Intermediate | Document search (`/documents/search?q=`) | PHP DOMXPath |
| BLIND-02 | Username availability: blind extraction from a JSON check | Blind injection | Intermediate | Onboarding username check (`/onboarding/username-check?username=`) | libxml2 (lxml) |
| ERR-01 | Revenue analytics: data through verbose errors | Error-based injection | Intermediate | Revenue analytics (`/analytics/revenue?segment=`) | JDK JAXP |
| ERR-02 | Password recovery: conditional errors as an oracle | Error-based injection | Advanced | Customer password recovery (`/account/forgot`) | JDK JAXP |
| XP-01 | Organisation chart: mapping an unknown document blind | XPath 1.0 techniques | Advanced | Organisation chart (`/organization?unit=`) | libxml2 (lxml) |
| XP-02 | Document expert search: axes past a denylist | XPath 1.0 techniques | Advanced | Document expert search (`/documents/search/advanced?filter=`) | PHP DOMXPath |
| SO-01 | Saved searches: second-order injection on the dashboard | Second-order injection | Advanced | Saved directory searches (`/employees/saved → /dashboard`) | libxml2 (lxml) |
| SO-02 | Report builder: second-order injection in scheduled runs | Second-order injection | Advanced | Administrative report builder (`/admin/reports/new → /admin/reports/runs/[runId]`) | JDK JAXP |
| API-01 | Employee lookup API: field paths as expressions | XML API injection | Advanced | Employee lookup XML API (`/api/employees/search`) | libxml2 (lxml) |
| API-02 | Document search API: character references past an input filter | XML API injection | Advanced | Document search XML API (`/api/documents/search`) | PHP DOMXPath |
<!-- lab-table:end -->

Levels: 4 Beginner · 6 Intermediate · 7 Advanced. Full catalogue: [docs/lab-catalog.md](docs/lab-catalog.md).

Each lab has:
- a manifest (`labs/<id>/lab-manifest.yaml`) with its objective, prerequisites, completion condition, reset
  procedure, XML data source, XPath engine and version, CWE and secure-implementation reference;
- its own XML dataset (`labs/<id>/data/`), generated from one deterministic master;
- hints and a solution walkthrough written from payloads that were actually run;
- a vulnerable and a secure implementation side by side, with the source-to-sink flow, the XPath built, the root
  cause and the remediation;
- a regression test proving the exploit works on the vulnerable build and fails on the secure build.

**Completion is validated from observed behaviour, never by matching payload strings.** NexaCorp Portal reports
what it showed you to a validator, which checks for a session issued for an account whose password nobody knows,
a restricted record that was rendered, a per-reset value that appears in the output but in none of your inputs, or
a per-reset code you extracted blind and then used in the portal's own forms.

## How it is built

```
Browser ─127.0.0.1:8780─┐                ┌─► portal (NexaCorp Portal, Flask) ──┐ xmlnet ┌─► people   libxml2 via lxml (Python)
Browser ─127.0.0.1:8790─┴─► gateway ─────┤                                     ├────────┼─► crm      JDK 21 JAXP (Java)
                          (nginx, the     └─► academy ─(control)─► validator ───┘internal└─► intranet PHP 8.4 DOMXPath
                           only published                                        isolated
                           service)
```

- **A solved lab is announced at once:** a toast and a banner in the dashboard, and (switch On by default) in
  NexaCorp Portal, through the shared solve-notification script the gateway adds to the portal's pages. The
  portal shows its small "Solve messages On | Off" pill on the **first launch only** (every page of the browser tab
  that first opens it), and only until you pick On or Off in it: that sets the switch and the pill goes, also after
  a reload. After that the switch is on the dashboard's lab and Progress pages.
- **The portal never parses XML or evaluates XPath.** Every data operation is a call to the XML data service that
  owns it. Each lab operation has a vulnerable and a secure implementation in the same image; the dashboard's
  *Run against the patched build* switch selects which one runs.
- **Every parser is hardened in both builds:** no DTDs, no external entities, no network, no XInclude, size
  limits. There is no XXE in this range.
- **Containers are locked down:** non-root users, read-only roots, no capabilities, `no-new-privileges`, CPU,
  memory and process limits, named volumes and tmpfs only, no bind mounts, no Docker socket. The data services sit
  only on an internal network with an isolated gateway: no internet, no host, no external DNS.

More: [architecture](docs/architecture.md) · [security model](docs/security-model.md) ·
[XML parser security](docs/xml-parser-security.md).

## Tests

```bash
./nexacorp test
```

This runs every suite against a separate, throwaway copy of the range and removes it afterwards:
- the regression suites of the three data services: 154 Python (lxml), 89 Java (JAXP) and 31 PHP (DOMXPath, 4,019
  assertions) tests. They prove each exploit works on the vulnerable implementation and fails on the secure one,
  that every XXE probe is rejected in both builds, and that the engines are the versions the manifests name;
- the NexaCorp Portal (268), validator (52) and dashboard (69) suites, the launcher's tests (10 for the start
  address: refused addresses start nothing and leave `.env` untouched, no address means `127.0.0.1`; 19 for the test
  summary), and a check that the XML datasets are regenerated byte for byte;
- a host-side isolation inspection (120 checks across 7 containers) and in-container egress probes;
- 68 end-to-end tests. They exploit every lab through the real NexaCorp Portal routes (blind labs run a real
  extractor), confirm the validator marks it solved, then replay the same exploit against the patched build
  (blocked, lab unsolved, feature still working). They also send the XXE probes through the XML API in both builds
  and check that no portal page shows training wording;
- 6 tests in a real headless Chromium on this machine (Node 22+ over the DevTools protocol), each in a fresh
  profile: the portal's solve pill shows on every page of the first tab only, a later tab still gets the toast and
  the banner, and picking On or Off in the pill sets the switch and removes the pill for good in that tab.

The run ends with one line across every suite, for example `TOTAL: 891 passed, 0 failed, 0 skipped`, and reports
success (exit code 0) only when nothing failed and nothing was skipped. A suite that crashes counts as a failure.
Tests that compare code with the manifests or read the lab sources get them mounted read-only from this checkout.

`python3 main.py --self-test out.json` runs a shorter end-to-end check, and
`python3 main.py --screenshot out.png` saves a picture of the dashboard's Labs page.

## Documentation

| Document | Content |
|---|---|
| [installation](docs/installation.md) | Requirements, commands, settings, tests, uninstall |
| [architecture](docs/architecture.md) | Services, networks, the data-service contract, observations, validator API, manifests |
| [lab catalogue](docs/lab-catalog.md) | All labs with routes, parameters, engines, objectives and completion conditions |
| [XPath injection fundamentals](docs/xpath-injection-fundamentals.md) | Injection contexts, detection, the eight categories, impact |
| [XPath 1.0 reference](docs/xpath-1.0-reference.md) | Data model, axes, operators and precedence, the 27 functions, engine differences, what XPath 1.0 does not have |
| [XML data model](docs/xml-data-model.md) | Every document's structure, the per-lab datasets, per-reset values |
| [XML parser security](docs/xml-parser-security.md) | Parser hardening per engine, XPath injection versus XXE |
| [remediation](docs/remediation.md) | The secure implementation of every lab and the general rules |
| [security model](docs/security-model.md) | Threat model, isolation, validation, known limits |
| [troubleshooting](docs/troubleshooting.md) | Docker version, ports, subnets, builds, labs that do not solve |

## Known limits

- Containers share the host kernel. For classroom or shared use, run the range inside a dedicated VM.
- Anyone who can reach port 8780 can exploit every lab. Keep the default `127.0.0.1`; use `./nexacorp up <address>`
  only on a trusted, isolated lab network.

Use this range only for authorised training on systems you own.

## License

[MIT](LICENSE) © 2026 Armour Infosec.

The Armour Infosec name and logo are trademarks of Armour Infosec and are not licensed under the MIT
licence. The fictional companies, people and data in this lab are invented for training.
