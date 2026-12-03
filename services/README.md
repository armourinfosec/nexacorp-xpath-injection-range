# Service contracts

Internal reference for the services of the NexaCorp XPath Injection Range. Every service follows this
contract exactly; the end-to-end tests check it. Lab ids appear only between the validator, the academy and
the data services' control API: **the portal never sees a lab id**, so no lab wording can reach a page.

| Service | Port(s) | Networks | Talks to |
|---|---|---|---|
| `gateway` (nginx) | 8080 → portal, 8090 → academy | edge, front | portal, academy |
| `portal` (Flask) | 8000 public, 9000 internal | front, xmlnet | people, crm, intranet (ops + data), validator (observations) |
| `people` (Python 3.12 + lxml 6.2.1 / libxml2 2.14.6) | 8700 | xmlnet | nothing |
| `crm` (Java 21, JDK JAXP) | 8700 | xmlnet | nothing |
| `intranet` (PHP 8.4, DOMXPath) | 8700 | xmlnet | nothing |
| `validator` (Flask) | 7100 | xmlnet, control | data services (control), portal:9000 |
| `academy` (Flask) | 8100 | front, control | validator |

## 1. Data services (`people`, `crm`, `intranet`)

Environment: `SERVICE_KEY`, `CONTROL_KEY` (this service's own), `LAB_ACCOUNT_PASSWORD`, `NEXACORP_DEFAULT_MODE`
(`vulnerable` or `secure`), `DATA_DIR=/opt/nexacorp/data` (baseline XML, read-only), `LABS_DIR=/opt/nexacorp/labs`
(`<lab-id>/data/*.xml`, read-only), `STATE_DIR=/var/lib/nexacorp/state` (volume, journals).

All requests and responses are JSON (`Content-Type: application/json`), UTF-8, snake_case keys. Bodies over
64 KB are refused with 413.

### 1.1 Endpoints

| Method and path | Auth header | Response |
|---|---|---|
| `GET /healthz` | none | `{"ok": true, "service": "people", "engine": "libxml2", "engine_version": "2.14.6", "binding": "lxml", "binding_version": "6.2.1", "xpath_version": "1.0"}` (crm: engine `JDK JAXP`, engine_version `21.0.x` from `java.version`, binding `javax.xml.xpath`, binding_version = impl class; intranet: engine `libxml2`, engine_version `LIBXML_DOTTED_VERSION`, binding `PHP DOMXPath`, binding_version `PHP_VERSION`) |
| `POST /v1/ops/<op>` | `X-NexaCorp-Service-Key: $SERVICE_KEY` | see 1.2 |
| `POST /v1/data/<query>` | same | `{"ok": true, "result": {...}}` or `{"ok": false, "error": {...}}`. Baseline (non-lab) reads and audit writes. Always the safe implementation, never mode-dependent. |
| `GET /v1/control/status` | `X-NexaCorp-Control-Key: $CONTROL_KEY` | `{"service": "people", "labs": {"<lab-id>": {"mode": "vulnerable", "seeded": true, "last_reset_at": "2026-12-01T10:00:00Z", "nodes": 4210}}}` |
| `POST /v1/control/labs/<lab>/reset` | same | body `{"seed": {"<name>": "<value>", ...}}` → `{"ok": true}`. Drops the lab's journal, reloads the pristine dataset, applies the seed through DOM calls, clears the lab's rate-limit counters, keeps the mode, sets `seeded: true`. With `"keep_state": true` (the validator's reconciler reseeding a restarted service with the values it already holds) the journal of learner changes is kept and only the per-reset values are written again. |
| `POST /v1/control/labs/<lab>/mode` | same | body `{"mode": "vulnerable" \| "secure"}` → `{"ok": true, "mode": "secure"}` |
| `POST /v1/control/baseline/reset` | same | Clears the baseline journals (audit events, tickets...) → `{"ok": true}` |
| `GET /v1/control/info` | same | `{"service", "engine", "engine_version", "binding", "binding_version", "xpath_version": "1.0", "variable_binding": true\|false, "parser": {"resolve_entities": false, "load_dtd": false, "network": false, "doctype": "rejected", "max_body_bytes": 65536, "max_document_bytes": 4194304, "extension_functions": "none"}, "process": {"uid": 10001, "read_only_root": true, "egress": false}}` (`egress`: a 1-second TCP connect to 1.1.1.1:443 failed) |

Wrong or missing key: 401 `{"ok": false, "error": {"kind": "unauthorized"}}`. Unknown op or lab: 404.

A service starts every lab in `NEXACORP_DEFAULT_MODE` with `seeded: false` (per-reset placeholders empty).
The validator's reconciler seeds it and sets the mode within 5 s.

### 1.2 Operations

Request body:

```json
{"params": {...}, "actor": {"id": "U1104", "kind": "employee", "employee": "E1104", "username": "jordan.reyes",
 "display": "Jordan Reyes", "roles": ["employee"]}, "request_ref": "r-5f2c..."}
```

For customers: `{"id": "PA-0023", "kind": "customer", "customer": "C-20402", "number": "CA-10023",
"display": "Fennwick Bakeries Ltd", "roles": ["customer"]}`. Anonymous requests send `"actor": null`.

Response (always HTTP 200 once authenticated):

```json
{"ok": true, "result": {...},
 "meta": {"op": "directory.search", "mode": "vulnerable", "selected": ["E1001", "E1199"], "count": 2,
          "elapsed_ms": 3, "error_kind": null, "expression": "/directory/employee[...]", "event": null}}
```

```json
{"ok": false, "error": {"kind": "invalid_credentials", "message": "...", "detail": "..."}, "meta": {...}}
```

* `mode`: the mode the lab operation ran in.
* `selected`: ids of the business objects returned to the caller (employee `@id`, account `@id`, unit `@code`,
  department `@code`, customer `@id`, project `@id`, document `@id`, report row customer `@id`).
* `expression`: the XPath the implementation evaluated (vulnerable and secure), for the academy's query log only.
  The portal never displays it.
* `event`: a business event that succeeded, `{"type": "session.issued", "object": "U1042"}`. Types:
  `session.issued`, `account.activated`, `recovery.completed`, `document.released`, `archive.unlocked`,
  `briefing.opened`.
* `error.kind`: a short code such as `invalid_credentials`, `not_found`, `validation`, `forbidden`,
  `rate_limited`, `query_error` (XPath failed), `report_error` (ERR-01), `internal` (ERR-02's 500), `bad_request`
  (API). A GraphQL error carries it upper-cased as `extensions.code`.
* `error.detail` is set only where the vulnerable implementation deliberately leaks it: ERR-01, GQL-05 and
  GQL-VH-02 (returned as the GraphQL error's `extensions.detail`). The REST and SOAP labs that leak errors on purpose
  put them in the response they build: the JSON body (REST-04, REST-VH-02) or the fault detail (SOAP-05, SOAP-VH-02,
  SOAP-INS-02).
* Rate-limited actions (every form or API operation that takes an extracted code, PIN or reference: release,
  recover, activate, briefing, archive unlock, payslip, claim, override, redeem, lift and the like): 10 attempts per
  5 minutes per lab, in both modes, counter cleared on reset. The portal's GraphQL field limits (requests a minute,
  uses per request or operation) are separate, per caller, and not cleared by a reset.

### 1.3 Operation catalogue

`L` = lab operation (vulnerable/secure by lab mode). `S` = always safe, but runs on the lab's own dataset.

**people** (Python, lxml)

| Op | Lab | Params | Result |
|---|---|---|---|
| `auth.signin` | AUTH-01 L | `username`, `password` | `{"account": {"id", "username", "display", "employee", "title", "department", "roles": [..]}}`; event `session.issued` (object = account id) |
| `directory.search` | INJ-01 L | `q` (may be empty: all listed employees) | `{"employees": [{"id", "display", "title", "department", "department_code", "site", "location", "extension", "email", "phone"}]}` sorted by last name |
| `profile.section` | EXT-01 L | `employee_id`, `section` | `{"rows": [{"label", "value"}]}`; unknown section/employee → `not_found` |
| `onboarding.requests` | BLIND-02 S | — | `{"requests": [{"id", "username", "display", "title", "department", "manager", "status", "start"}]}` |
| `onboarding.create` | BLIND-02 S | `display`, `username`, `title`, `department`, `start` | `{"request": {...}}` (status `pending`) |
| `onboarding.username_available` | BLIND-02 L | `username` | `{"available": true\|false}` (errors → `false`) |
| `onboarding.activate` | BLIND-02 S | `username`, `temporary_password`, `new_password` | `{"account": {...}}`; event `account.activated` (object = request id) |
| `org.unit` | XP-01 L | `code` | `{"unit": {"code", "name", "type", "head": {"id", "display"}, "cost_centre", "site", "headcount", "description", "breadcrumb": [{"code", "name"}], "children": [{"code", "name", "type", "head"}]}}`; not found and errors → `not_found` |
| `org.open_briefing` | XP-01 S | `codename` | `{"briefing": {"ref", "committee", "title", "summary", "items": [..]}}`; event `briefing.opened` (object `SI-07`) |
| `searches.list` | SO-01 S | — (actor's own) | `{"searches": [{"id", "name", "department", "keyword", "created"}]}` |
| `searches.save` | SO-01 S | `name`, `department`, `keyword` | `{"search": {...}}` |
| `searches.preview` | SO-01 S | `department`, `keyword` | `{"employees": [...]}` (bound variables in both modes) |
| `searches.delete` | SO-01 S | `id` | `{"deleted": true}` |
| `searches.run_for_owner` | SO-01 L | — (actor's own) | `{"searches": [{"id", "name", "department", "keyword", "employees": [... top 5], "error": null}]}` |
| `api.employees_search` | API-01 L | `body` (raw XML string) | `{"status": 200, "content_type": "application/xml", "body": "<employeeSearchResponse>...</employeeSearchResponse>"}` |

Data queries: `employee {id}` (header, listed or own only), `org_tree`, `users`, `roles`, `stats`,
`audit {limit}`, `audit_append {action, actor, ip, detail}`.

**crm** (Java, JAXP)

| Op | Lab | Params | Result |
|---|---|---|---|
| `portal.signin` | AUTH-02 L | `email`, `password` | `{"account": {"id", "number", "company", "customer", "email"}}`; event `session.issued` |
| `projects.list` | INJ-03 L | `year`, `status` (`active`, `planned`, `closed` or `all`) | `{"projects": [{"id", "name", "year", "status", "classification", "sponsor", "manager", "customer", "budget", "spent", "progress"}]}` |
| `customers.search` | EXT-02 L | `q` | `{"results": [{"type", "id", "name", "summary"}]}` |
| `analytics.segment_revenue` | ERR-01 L | `segment` | `{"segment", "rows": [{"customer", "value"}], "total", "count"}`; failure → `report_error` with `detail` (vulnerable only) |
| `portal.request_recovery` | ERR-02 L | `number`, `email` | `{"message": "If those details match an account, we've e-mailed a link to reset your password."}`; XPath failure (vulnerable) → `internal` |
| `portal.recover` | ERR-02 S | `number`, `code`, `new_password` | `{"account": {...}}`; event `recovery.completed` (object = account id) |
| `reports.list` | SO-02 S | — | `{"definitions": [...], "runs": [...]}` (actor's own) |
| `reports.create` | SO-02 S | `name`, `region`, `segment`, `columns` (list) | `{"definition": {...}}` |
| `reports.get` | SO-02 S | `id` | `{"definition": {...}, "runs": [...]}` |
| `reports.run` | SO-02 S | `id` | `{"run": {"id", "status": "queued"}}`; the scheduler executes it within 5 s with the lab's current mode |
| `reports.run_view` | SO-02 S (reports the run's recorded mode) | `run_id` | `{"run": {"id", "definition", "status", "mode", "trigger", "queued", "executed", "columns": [..], "rows": [{"customer", "cells": {..}}], "error"}}`; `meta.mode` = the mode the run executed in, `meta.trigger` = `scheduled` |

Data queries: `customers_list {segment, region, page}`, `customer {id}`, `project {id, roles}`,
`analytics_overview`, `customer_portal {account_id}`, `tickets {customer?}`, `ticket {id}`, `ticket_create
{customer, subject, message, actor}`, `stats`, `audit {limit}`, `audit_append`.

**intranet** (PHP, DOMXPath)

| Op | Lab | Params | Result |
|---|---|---|---|
| `departments.lookup` | INJ-02 L | `code` | `{"department": {"code", "name", "head", "head_title", "cost_centre", "location", "mission", "members": [{"id", "display", "title"}], "page": [..paragraphs]}}` |
| `documents.search` | BLIND-01 L | `q`, `clearance` | `{"documents": [...]}` (filtered by clearance in code; errors → empty list) |
| `documents.release` | BLIND-01 S | `id`, `code` | `{"document": {...full}}`; event `document.released` |
| `documents.expert_search` | XP-02 L | `filter`, `clearance` | `{"documents": [...]}` or `validation` error |
| `archives.unlock` | XP-02 S | `id`, `passphrase` | `{"archive": {"id", "matter", "items": [..]}}`; event `archive.unlocked` |
| `api.documents_search` | API-02 L | `body`, `clearance` | `{"status", "content_type", "body"}` |

Data queries: `departments_list`, `documents_list {type, page}`, `document {id, clearance}`,
`archives_list`, `announcements`, `stats`, `audit {limit}`, `audit_append`.

Clearance: `public` < `internal` < `confidential` < `restricted`. Employees get `internal`; managers
`confidential`; executives `restricted` (the portal derives it from roles).

### 1.4 API labs' operations

The REST, SOAP and GraphQL labs use the same endpoint and response shape, with the API in most operations' names:

* `rest.*` (Workplace REST API): the params carry the values the route takes from its path, query, headers or body;
  the result is `{"status", "body"}`, which the portal returns as the HTTP status and the body text.
* `soap.*`: the params carry the envelope as text, the SOAP version and the action; the service parses the envelope
  with its hardened parser and answers with a response envelope or a fault.
* `gql.*` (GraphQL fields): the params are `{"args", "parent"}`, the field's arguments and the object its parent
  field returned; the result is `{"data"}`. `services/portal/nexacorp/graphql/<endpoint>.<service>.json` names the
  operation behind each field.
* A few operations behind portal pages that the API labs use keep page-style names (`alerts.*`, `cards.*`, ...).

Every lab's operations, from its manifest (`application.operations`):

<!-- api-ops:start (generated from the lab manifests' application.operations) -->

**people (Python, lxml)**: 17 API labs

| Lab | Level | Operations |
|---|---|---|
| REST-01 | Beginner | `rest.site_employees` |
| REST-06 | Intermediate | `rest.employee_card`, `rest.batch` |
| REST-09 | Advanced | `rest.internal_headcount`, `rest.briefing_open` |
| SOAP-01 | Beginner | `soap.hr_find_employees` |
| SOAP-04 | Intermediate | `soap.hr_verify_employee`, `soap.hr_get_payslip` |
| SOAP-08 | Advanced | `soap.hr_update_profile`, `soap.hr_get_my_team` |
| GQL-01 | Beginner | `gql.department`, `gql.department_staff` |
| GQL-04 | Intermediate | `gql.username_available`, `gql.activate_account` |
| GQL-08 | Advanced | `gql.employees`, `gql.open_briefing` |
| REST-VH-01 | Very Hard | `rest.facility_doors`, `rest.badge_check`, `rest.door_override` |
| REST-VH-04 | Very Hard | `rest.skills_matrix`, `rest.learning_vouchers`, `rest.voucher_redeem` |
| REST-INS-04 | Insane | `rest.team_export`, `rest.export_status`, `rest.export_release` |
| SOAP-VH-02 | Very Hard | `soap.payroll_payrun_total` |
| SOAP-VH-03 | Very Hard | `soap.payroll_import_starters` |
| SOAP-INS-01 | Insane | `soap.payroll_open_session`, `soap.payroll_export_payrun` |
| GQL-VH-04 | Very Hard | `gql.employee_search` |
| GQL-INS-04 | Insane | `gql.directory_card`, `gql.update_directory_card`, `cards.mine`, `gql.board_packs`, `gql.board_pack` |

**crm (Java, JAXP)**: 16 API labs

| Lab | Level | Operations |
|---|---|---|
| REST-02 | Beginner | `rest.partner_session` |
| REST-04 | Intermediate | `rest.customer_balance`, `rest.v1_customer_balance` |
| REST-07 | Advanced | `rest.territory_get`, `rest.territory_set`, `rest.my_pipeline` |
| SOAP-02 | Beginner | `soap.billing_statement` |
| SOAP-05 | Intermediate | `soap.accounts_invoice_total` |
| SOAP-07 | Advanced | `soap.accounts_search`, `soap.accounts_release_escrow` |
| GQL-03 | Intermediate | `gql.partner_login`, `gql.partner_account` |
| GQL-05 | Intermediate | `gql.partner_invoices`, `gql.invoice_summary` |
| REST-VH-02 | Very Hard | `rest.customer_statements` |
| REST-INS-01 | Insane | `integrations.clients`, `rest.oauth_token`, `rest.partner_admin_accounts` |
| REST-INS-02 | Insane | `digests.list`, `digests.preview`, `rest.digests_list`, `rest.digest_create`, `rest.v1_digest_save`, `rest.forecast_unlock` |
| SOAP-VH-04 | Very Hard | `soap.treasury_find_facility`, `soap.treasury_release_facility` |
| SOAP-INS-02 | Insane | `credit.overview`, `credit.file`, `soap.credit_list_overdue`, `soap.credit_escalation_summary` |
| GQL-VH-01 | Very Hard | `gql.credit_check`, `gql.credit_notes`, `gql.file_claim` |
| GQL-VH-03 | Very Hard | `gql.import_remittance` |
| GQL-INS-03 | Insane | `channel.partners`, `gql.impersonate_reseller`, `gql.reseller_accounts` |

**intranet (PHP, DOMXPath)**: 16 API labs

| Lab | Level | Operations |
|---|---|---|
| REST-03 | Beginner | `rest.department` |
| REST-05 | Intermediate | `rest.documents_feed`, `rest.documents_release` |
| REST-08 | Advanced | `rest.documents_search` |
| SOAP-03 | Beginner | `soap.records_get_documents` |
| SOAP-06 | Intermediate | `soap.records_search` |
| GQL-02 | Beginner | `gql.document`, `gql.document_metadata` |
| GQL-06 | Advanced | `gql.save_watch`, `gql.my_watches`, `gql.watch_matches` |
| GQL-07 | Advanced | `gql.search_documents` |
| REST-VH-03 | Very Hard | `rest.records_import_preview` |
| REST-INS-03 | Insane | `rest.archives_series`, `rest.archives_index`, `rest.archive_box_section` |
| SOAP-VH-01 | Very Hard | `soap.archive_check_retention`, `soap.archive_release` |
| SOAP-INS-03 | Insane | `soap.archive_sealed_index`, `soap.archive_box_manifest` |
| SOAP-INS-04 | Insane | `alerts.keyword`, `alerts.save`, `soap.archive_my_alerts`, `soap.archive_lift_hold` |
| GQL-VH-02 | Very Hard | `gql.validate_retention_rule` |
| GQL-INS-01 | Insane | `gql.issue_reviewer_pass`, `gql.review_queue` |
| GQL-INS-02 | Insane | `gql.document_revisions`, `gql.revision_open` |

<!-- api-ops:end -->

## 2. Portal → validator observations

`POST $VALIDATOR_URL/v1/observations` with `X-Observer-Token`, sent after every `/v1/ops/` call (never for
`/v1/data/`), best effort with a 2 s timeout:

```json
{"op": "directory.search", "service": "people", "trigger": "interactive", "actor": "U1104",
 "request_ref": "r-...", "inputs": {"q": "x') or ('1'='1"}, "output_text": "<html>...</html>",
 "status": 200, "service_mode": "vulnerable", "selected": ["E1001", "E1199"], "error_kind": null,
 "expression": "...", "event": null}
```

`trigger`: `interactive` (a form or page), `dashboard` (the saved-search widget on `/dashboard`), `api`
(`/api/*`, `/soap/*`, `/graphql` and `/partners/graphql`), `scheduled-view` (viewing a scheduler run). `output_text` is the body the portal sent back
(HTML, XML or JSON), at most 256 KB.

## 3. Validator → portal

`POST http://portal:9000/internal/sessions/revoke` with `X-Lab-Control-Token`, body `{"accounts": ["U1042"]}`
or `{"all": true}`.

## 4. Academy → validator (`X-Academy-Token`)

| Method and path | Response |
|---|---|
| `GET /v1/labs` | `{"labs": [{"id", "mode", "seeded", "solved", "solved_at", "evidence", "last_reset_at", "observations", "blocked"}]}` |
| `GET /v1/labs/<id>` | the same fields plus `"activity": [{"time", "op", "mode", "status", "summary"}]` and `"expressions": [{"time", "expression", "mode"}]` (only when the manifest has `academy.show_query_log: true`) |
| `POST /v1/labs/<id>/launch` | sets vulnerable mode → lab state |
| `POST /v1/labs/<id>/mode` | `{"mode"}` → lab state |
| `POST /v1/labs/<id>/reset` | new per-reset values, service reset, sessions revoked → lab state |
| `POST /v1/reset-all` | every lab reset, baselines reset, all sessions revoked |
| `POST /v1/mode-all` | `{"mode"}` |
| `GET /v1/environment` | `{"services": {"people": {"health": {...}, "info": {...}, "status": {...}}, ...}}` |

## 5. Lab manifests

`labs/<lab-id>/lab-manifest.yaml` is the single source for the catalogue. The validator reads
`application.operations`, `secrets` and `completion`; the academy reads everything; the data services
hard-code their own op → lab map, and a test checks it against the manifests.
