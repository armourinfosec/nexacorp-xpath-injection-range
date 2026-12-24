<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/brand/armour-infosec-on-dark-1200.png">
    <img src=".github/brand/armour-infosec-on-light-1200.png" alt="Armour Infosec" width="360">
  </picture>
</p>

<p align="center">
  <img src=".github/banner.png" alt="NexaCorp XPath Injection Range — 66 hands-on XPath injection labs in a realistic enterprise portal, on three real XPath 1.0 engines" width="100%">
</p>

# NexaCorp XPath Injection Range

> ⚠️ **Intentionally vulnerable security training environment.** NexaCorp Portal contains deliberate XPath
> injection vulnerabilities (CWE-643). Run it only on your own machine. It runs on `127.0.0.1` by default and must
> never be exposed on a shared or public network. Use only the synthetic accounts below.

This range teaches you to find, exploit, understand and fix **XPath injection** in the normal workflows of a
realistic enterprise product: sign-in bypass, basic injection, data extraction, blind, error-based,
XPath 1.0-specific, second-order and XML-API injection, then the same techniques through REST, SOAP and GraphQL
APIs, up to Very Hard and Insane labs that need a script or a chain of steps. The labs run on three real
**XPath 1.0** engines:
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
| REST-01 | Site directory API: injection through a path segment | REST API · Basic injection | Beginner | Site directory (Workplace API v2) (`/api/v2/sites/{site}/employees`) | libxml2 (lxml) |
| REST-02 | Partner sign-in API: a string where a number belongs | REST API · Authentication bypass | Beginner | Partner sign-in (Workplace API v2) (`/api/v2/partner/sessions`) | JDK JAXP |
| REST-03 | Department API: field selection that selects too much | REST API · Data extraction | Beginner | Department profile with field selection (Workplace API v2) (`/api/v2/departments/{code}?fields=`) | PHP DOMXPath |
| REST-04 | Retired v1 balance endpoint: values in verbose errors | REST API · Error-based injection | Intermediate | Customer balance, API v1 (retired) beside v2 (`/api/v1/customer-balance?customer=`) | JDK JAXP |
| REST-05 | Document feed: blind injection through a pagination cursor | REST API · Blind injection | Intermediate | Document feed with cursor pagination (Workplace API v2) (`/api/v2/documents?cursor=`) | PHP DOMXPath |
| REST-06 | Batch API: sub-requests that skip validation | REST API · Data extraction | Intermediate | Employee cards and batch requests (Workplace API v2) (`/api/v2/batch`) | libxml2 (lxml) |
| REST-07 | Territory preference: second-order through a tunnelled PUT | REST API · Second-order injection | Advanced | Territory and pipeline (Workplace API v2) (`/api/v2/me/territory, then /api/v2/me/pipeline`) | JDK JAXP |
| REST-08 | Document search API: switching the body to XML | REST API · XML API injection | Advanced | Document search with JSON, form and XML bodies (Workplace API v2) (`/api/v2/documents/search`) | PHP DOMXPath |
| REST-09 | Undocumented metrics endpoint: reading a document through count() | REST API · XPath 1.0 techniques | Advanced | Internal headcount metric and succession briefings (Workplace API v2, undocumented) (`/api/v2/internal/headcount?where=`) | libxml2 (lxml) |
| SOAP-01 | HR directory SOAP service: an envelope built from the WSDL | SOAP API · Basic injection | Beginner | HR Directory SOAP service: FindEmployees (`/soap/HRDirectory (SOAPAction urn:nexacorp:hr:2023#FindEmployees)`) | libxml2 (lxml) |
| SOAP-02 | Partner billing service: bypassing a WS-Security UsernameToken | SOAP API · Authentication bypass | Beginner | Partner account statements (PartnerBilling SOAP service) (`/soap/PartnerBilling`) | JDK JAXP |
| SOAP-03 | Records registry: an array parameter that joins conditions | SOAP API · Data extraction | Beginner | Records Registry SOAP service: GetDocuments (`/soap/RecordsRegistry`) | PHP DOMXPath |
| SOAP-04 | Payroll identity check: a legacy SOAPAction still routed | SOAP API · Blind injection | Intermediate | HR Directory SOAP service: VerifyEmployee (2023 and 2019 actions) and GetPayslip (`/soap/HRDirectory (SOAPAction http://hr.nexacorp.example/2019/VerifyEmployee)`) | libxml2 (lxml) |
| SOAP-05 | Customer accounts service: data in SOAP fault details | SOAP API · Error-based injection | Intermediate | Invoice totals for the ERP (CustomerAccounts SOAP service) (`/soap/CustomerAccounts`) | JDK JAXP |
| SOAP-06 | Records search: a CDATA section past the input filter | SOAP API · XML API injection | Intermediate | Records Registry SOAP service: SearchRecords (`/soap/RecordsRegistry`) | PHP DOMXPath |
| SOAP-07 | Account search: a namespace the guard does not check | SOAP API · XPath 1.0 techniques | Advanced | Account search and escrow release (CustomerAccounts SOAP service) (`/soap/CustomerAccounts`) | JDK JAXP |
| SOAP-08 | Directory profile: second-order through the SOAP 1.2 binding | SOAP API · Second-order injection | Advanced | HR Directory SOAP service: UpdateDirectoryProfile and GetMyTeam (SOAP 1.1 and 1.2 bindings) (`/soap/HRDirectory (UpdateDirectoryProfile over SOAP 1.2, then GetMyTeam)`) | libxml2 (lxml) |
| GQL-01 | Workplace GraphQL: an argument on a nested field | GraphQL API · Basic injection | Beginner | Workplace GraphQL: department(code) { staff(search) } (`/graphql (Query.department, then Department.staff)`) | libxml2 (lxml) |
| GQL-02 | Workplace GraphQL: a field only introspection shows | GraphQL API · Data extraction | Beginner | Workplace GraphQL: document(id) { metadata(key) } (`/graphql (Query.document, then Document.metadata)`) | PHP DOMXPath |
| GQL-03 | Partner GraphQL: signing in through a mutation | GraphQL API · Authentication bypass | Intermediate | Partner API sign-in (Partner GraphQL mutation partnerLogin) (`/partners/graphql`) | JDK JAXP |
| GQL-04 | Workplace GraphQL: aliases past a request limit | GraphQL API · Blind injection | Intermediate | Workplace GraphQL: usernameAvailable and activateAccount (`/graphql (Query.usernameAvailable, aliased; then Mutation.activateAccount)`) | libxml2 (lxml) |
| GQL-05 | Partner GraphQL: a hidden field found through suggestions | GraphQL API · Error-based injection | Intermediate | Partner invoices and the invoice summary (Partner GraphQL) (`/partners/graphql`) | JDK JAXP |
| GQL-06 | Document watches: second-order through an input object | GraphQL API · Second-order injection | Advanced | Workplace GraphQL: saveWatch(input) and myWatches { matches } (`/graphql (Mutation.saveWatch, then Query.myWatches and Watch.matches)`) | PHP DOMXPath |
| GQL-07 | Document search: an XML custom scalar | GraphQL API · XML API injection | Advanced | Workplace GraphQL: searchDocuments(criteria: XMLCriteria!) (`/graphql (Query.searchDocuments)`) | PHP DOMXPath |
| GQL-08 | Employee filter: JSON variable keys that become predicates | GraphQL API · XPath 1.0 techniques | Advanced | Workplace GraphQL: employees(filter: JSON) and openBriefing (`/graphql (Query.employees with a JSON filter variable; then Mutation.openBriefing)`) | libxml2 (lxml) |
| REST-VH-01 | Badge sync: one bit behind a header | REST API · Blind injection | Very Hard | Facilities API: the door controllers' badge check and the facilities desk's emergency override (`GET /api/v2/facilities/sites/{site}/badges/{badge}`) | libxml2 (lxml) |
| REST-VH-02 | Retired statements: errors only for the old media type | REST API · Error-based injection | Very Hard | Customer statements (Workplace REST API v2) (`/api/v2/customers/{id}/statements`) | JDK JAXP |
| REST-VH-03 | Records import preview: a vendor XML type past three filters | REST API · XML API injection | Very Hard | Records import preview (Workplace API v2) (`/api/v2/documents/import-preview`) | PHP DOMXPath |
| REST-VH-04 | Skills matrix: injection with no quotes allowed | REST API · XPath 1.0 techniques | Very Hard | Skills matrix and certification vouchers (Learning & Development) (`GET /api/v2/skills/matrix`) | libxml2 (lxml) |
| REST-INS-01 | Reseller client credentials to an escrow key | REST API · Authentication bypass | Insane | Reseller access to the Workplace REST API (`/api/v2`) | JDK JAXP |
| REST-INS-02 | Analytics digests to the board forecast | REST API · Second-order injection | Insane | Email digests (Analytics) and the forecast unlock API (`/analytics/digests`) | JDK JAXP |
| REST-INS-03 | Archive index from a hypermedia link to a sealed box | REST API · Basic injection | Insane | Records Centre boxes (Workplace API v2) (`/api/v2/archives`) | PHP DOMXPath |
| REST-INS-04 | Team exports to a payroll batch download key | REST API · Data extraction | Insane | Payroll export batches (Workplace REST API v2) (`/api/v2`) | libxml2 (lxml) |
| SOAP-VH-01 | Retention check: one bit through SOAP encodings | SOAP API · Blind injection | Very Hard | Records Centre RecordsArchive SOAP service: retention checks and deposit releases (`/soap/RecordsArchive`) | PHP DOMXPath |
| SOAP-VH-02 | Pay-run totals: a SOAP header that turns on fault detail | SOAP API · Error-based injection | Very Hard | Payroll Gateway SOAP service: pay-run totals for the payroll bureau (`/soap/PayrollGateway`) | libxml2 (lxml) |
| SOAP-VH-03 | Starter import: an XML file inside the envelope | SOAP API · XML API injection | Very Hard | Payroll Gateway SOAP service: starter import for the onboarding system (`/soap/PayrollGateway`) | libxml2 (lxml) |
| SOAP-VH-04 | Facility finder: no quotes and JAXP's expression limits | SOAP API · XPath 1.0 techniques | Very Hard | Facility finder and drawdown release (TreasuryServices SOAP service) (`/soap/TreasuryServices`) | JDK JAXP |
| SOAP-INS-01 | Payroll supervisor session to the bank file key | SOAP API · Authentication bypass | Insane | Payroll Gateway SOAP service: supervisor sessions and pay-run exports (`/soap/PayrollGateway`) | libxml2 (lxml) |
| SOAP-INS-02 | Credit control escalation to a write-off authorisation | SOAP API · Basic injection | Insane | Credit control and the collections system's SOAP service (`/soap/`) | JDK JAXP |
| SOAP-INS-03 | Sealed records index to a box seal code | SOAP API · Data extraction | Insane | Records Centre RecordsArchive SOAP service: box manifests (`/soap/RecordsArchive`) | PHP DOMXPath |
| SOAP-INS-04 | Record alerts: a stored keyword to a lifted hold | SOAP API · Second-order injection | Insane | Record alerts and the Records Centre RecordsArchive SOAP service (`/soap/RecordsArchive`) | PHP DOMXPath |
| GQL-VH-01 | Credit check: one bit per alias, batched past the limit | GraphQL API · Blind injection | Very Hard | Partner GraphQL: trade credit check and credit notes (`/partners/graphql`) | JDK JAXP |
| GQL-VH-02 | Retention rule validator: errors only from a nested input | GraphQL API · Error-based injection | Very Hard | Workplace GraphQL: retention rule check (`/graphql`) | PHP DOMXPath |
| GQL-VH-03 | Remittance import: an XML file in a variable | GraphQL API · XML API injection | Very Hard | Partner GraphQL: remittance advice check (`/partners/graphql`) | JDK JAXP |
| GQL-VH-04 | Employee search: three levels of nested filters | GraphQL API · Basic injection | Very Hard | Workplace GraphQL: colleague search for the mobile app (`/graphql`) | libxml2 (lxml) |
| GQL-INS-01 | A deprecated mutation to a sealed legal matter | GraphQL API · Authentication bypass | Insane | Workplace GraphQL: Legal Hub matter reviews (`/graphql`) | PHP DOMXPath |
| GQL-INS-02 | Document revisions for records officers to a redaction key | GraphQL API · XPath 1.0 techniques | Insane | Workplace GraphQL: document revision histories (`/graphql`) | PHP DOMXPath |
| GQL-INS-03 | Partner suggestions to a reseller's rebate key | GraphQL API · Data extraction | Insane | Partner GraphQL: the channel desk's reseller support (`/partners/graphql`) | JDK JAXP |
| GQL-INS-04 | A directory card field to a board pack key | GraphQL API · Second-order injection | Insane | Workplace GraphQL: directory cards and Board committee packs (`/graphql`) | libxml2 (lxml) |
<!-- lab-table:end -->

66 labs: 17 on the portal's pages and its XML API, 17 on the Workplace REST API, 16 on the SOAP services and 16
on the GraphQL API (8 of each API Very Hard or Insane; categories `REST API`, `SOAP API` and `GraphQL API`, the
technique each one teaches follows it).

- Levels: 12 Beginner · 15 Intermediate · 15 Advanced · 12 Very Hard · 12 Insane.
- Techniques: Authentication bypass 8 · Basic injection 9 · Data extraction 9 · Blind injection 8 · Error-based
  injection 8 · XPath 1.0 techniques 8 · Second-order injection 8 · XML API injection 8.
- Engines: libxml2 via lxml 24 · JDK 21 JAXP 22 · PHP 8.4 DOMXPath 20.

Full catalogue: [docs/lab-catalog.md](docs/lab-catalog.md).

### API labs

The API labs run on the same port as the rest of NexaCorp Portal (`http://127.0.0.1:8780`), through the
gateway, like the mobile app and the integrations would call them:

| API | Base URL | Documentation | Labs |
|---|---|---|---|
| Workplace REST API (JSON) | `http://127.0.0.1:8780/api/v2` (retired `/api/v1` routes still answer) | OpenAPI at `/api/v2/openapi.json`; guide at `/developers/workplace-api` (sign in first) | REST-01 … REST-09, REST-VH-01 … REST-VH-04, REST-INS-01 … REST-INS-04 |
| SOAP `HRDirectory` (1.1 and 1.2) | `http://127.0.0.1:8780/soap/HRDirectory` | WSDL at `/soap/HRDirectory?wsdl`; guide at `/developers/soap` | SOAP-01, SOAP-04, SOAP-08 |
| SOAP `PartnerBilling` (WS-Security) | `http://127.0.0.1:8780/soap/PartnerBilling` | WSDL at `/soap/PartnerBilling?wsdl` | SOAP-02 |
| SOAP `CustomerAccounts` | `http://127.0.0.1:8780/soap/CustomerAccounts` | WSDL at `/soap/CustomerAccounts?wsdl` | SOAP-05, SOAP-07 |
| SOAP `RecordsRegistry` | `http://127.0.0.1:8780/soap/RecordsRegistry` | WSDL at `/soap/RecordsRegistry?wsdl` | SOAP-03, SOAP-06 |
| SOAP `PayrollGateway` (1.2) | `http://127.0.0.1:8780/soap/PayrollGateway` | WSDL at `/soap/PayrollGateway?wsdl` | SOAP-VH-02, SOAP-VH-03, SOAP-INS-01 |
| SOAP `TreasuryServices` | `http://127.0.0.1:8780/soap/TreasuryServices` | WSDL at `/soap/TreasuryServices?wsdl` | SOAP-VH-04 |
| SOAP `RecordsArchive` (1.1 RPC/encoded) | `http://127.0.0.1:8780/soap/RecordsArchive` | WSDL at `/soap/RecordsArchive?wsdl` | SOAP-VH-01, SOAP-INS-03, SOAP-INS-04 |
| SOAP, a service not on the developer page | `http://127.0.0.1:8780/soap/` | Found on the way | SOAP-INS-02 |
| GraphQL, Workplace (introspection on) | `http://127.0.0.1:8780/graphql` | Introspection; guide at `/developers/graphql` | GQL-01, GQL-02, GQL-04, GQL-06, GQL-07, GQL-08, GQL-VH-02, GQL-VH-04, GQL-INS-01, GQL-INS-02, GQL-INS-04 |
| GraphQL, partners (introspection off) | `http://127.0.0.1:8780/partners/graphql` | No published schema: field suggestions in error messages | GQL-03, GQL-05, GQL-VH-01, GQL-VH-03, GQL-INS-03 |

Get a bearer token with `POST /api/auth/token` (XML, as for the XML API) or on *Settings → API tokens*, then send
`Authorization: Bearer <token>` (REST, SOAP and GraphQL alike). Partners start a REST session with
`POST /api/v2/partner/sessions` or a GraphQL one with the `partnerLogin` mutation on `/partners/graphql`, and
PartnerBilling takes a WS-Security `UsernameToken` instead of a token.
SOAP 1.1 requests are `text/xml` with a `SOAPAction` header; SOAP 1.2 (HRDirectory, PayrollGateway) is `application/soap+xml`
with an `action` parameter. The REST API edge forwards only GET and POST; clients send PUT as POST with
`X-HTTP-Method-Override: PUT`. GraphQL requests are `POST` `application/json` with `query`, `variables` and
`operationName` (or a JSON array of up to 10 of them); `GET ?query=` runs queries only. A few fields have their own
limits per caller, such as requests a minute or uses per request or operation, and say so in their errors.

### Very Hard and Insane

Two levels above Advanced, all of them API labs (4 Very Hard and 4 Insane for each of REST, SOAP and GraphQL), for
learners who have finished the Advanced labs:

- **Very Hard**: one injection, but at least two of: layered defences (filters, normalisation, length or character
  limits, a rule set in front of the API), a weak oracle (one bit, or errors suppressed, so extraction needs a
  script), an engine or parser quirk to fingerprint first, and an unusual way in (a header, an import file, a nested
  argument, a value stored by one request and used by another).
- **Insane**: a chain of at least three steps using at least two techniques, where finding the way in is part of it
  (an undocumented route, a field only introspection shows, a WSDL operation, a feature only one role sees), the
  lab's API carries the key step and a page or another API another one, and only the last step reveals the secret.

Both are hard, never unfair: solvable the same way every time, no guessing, no brute force beyond about 10,000
requests. Their lab pages do not name the vulnerable input; hints stay behind the hint button, and every walkthrough
ends with a complete solution script (`labs/<id>/solution.py`, which the test suite runs end to end).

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
a per-reset code you extracted blind and then used in the portal's own forms or API calls.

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
- the regression suites of the three data services: 322 Python (lxml), 148 Java (JAXP) and 93 PHP (DOMXPath, 15,503
  assertions) tests. They prove each exploit works on the vulnerable implementation and fails on the secure one,
  that every XXE probe is rejected in both builds, and that the engines are the versions the manifests name;
- the NexaCorp Portal (304), validator (52) and dashboard (94) suites, the launcher's tests (10 for the start
  address: refused addresses start nothing and leave `.env` untouched, no address means `127.0.0.1`; 19 for the test
  summary), and a check that the XML datasets are regenerated byte for byte;
- a host-side isolation inspection (120 checks across 7 containers) and in-container egress probes;
- 121 end-to-end tests. They exploit every lab through the real NexaCorp Portal routes, its REST API, its SOAP
  services and its GraphQL endpoints (blind labs run a real extractor; the Very Hard and Insane labs run their own
  `solution.py`), confirm the validator marks it solved, then replay the same exploit against the patched build
  (blocked, lab unsolved, feature still working). They also send the XXE probes through the XML API in both builds,
  check that no portal page, API description or GraphQL schema text shows training wording, and that cleared
  dashboard progress stays cleared while the validator still reports the lab solved;
- 7 tests in a real headless Chromium on this machine (Node 22+ over the DevTools protocol), each in a fresh
  profile: the portal's solve pill shows on every page of the first tab only, a later tab still gets the toast and
  the banner, picking On or Off in the pill sets the switch and removes the pill for good in that tab, and after
  progress is cleared a newly opened tab shows no banner or toast of the cleared solve while a new solve still
  reaches every tab.

The run ends with one line across every suite, for example `TOTAL: 1295 passed, 0 failed, 0 skipped`, and reports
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
