# XML data model

Every record in NexaCorp Portal lives in an XML document held by one of the three data services. This page
describes each document, which lab reads which copy, how the files are generated, and how per-reset values and
run-time changes are handled.

## Principles

* **One company.** Every document is generated from the same master data, so the people, customers and documents
  are the same everywhere: the employee who owns a document in the registry is the same person in the directory,
  the CRM and the organisation chart.
* **Plain XML 1.0.** UTF-8, pretty-printed with two-space indentation, no XML namespaces, no DOCTYPE, no entity
  declarations, no XInclude, no processing instructions. Comments appear only where a lab's exercise needs one.
* **Elements carry data, attributes carry identifiers, status and classification.** Both element and attribute
  extraction are meaningful.
* **Small.** The largest file is about 190 KB; the 26 files total about 2.5 MB. The data services refuse any
  document over 4 MB.
* **No per-reset value is ever in a file.** Where a lab's secret belongs, the file holds an empty placeholder
  (`grant-ref=""`, `<temporary-password />`), and the data service fills it in memory on reset.
* **All data is invented** (see [Synthetic data](#synthetic-data)).

## Documents

### Directory (`people`, root `<directory>`)

The HR export: 142 employees across 3 sites (London Canary Wharf, Manchester, Toronto) and the 14 units of the
organisation chart.

* 127 listed employees (115 permanent and 12 fixed-term);
* 6 unlisted Corporate Development contractors (`type="contractor"`, `listed="false"`);
* 9 leavers kept under legal hold (`status="leaver"`, `listed="false"`).

```xml
<directory source="hris-export" exported="2026-11-30T02:00:00Z" schema="4.2">
  <employee id="E1003" status="active" listed="true" type="permanent">
    <name>
      <first>Priya</first>
      <last>Natarajan</last>
      <display>Priya Natarajan</display>
    </name>
    <title>Chief Financial Officer</title>
    <department ref="FIN">Finance</department>
    <manager ref="E1001">Victoria Ashdown</manager>
    <location site="LDN-CW" country="GB">London, Canary Wharf</location>
    <contact>
      <email>priya.natarajan@nexacorp.example</email>
      <phone type="desk">+44 20 7946 0003</phone>
      <extension>4003</extension>
    </contact>
    <employment>
      <start-date>2019-02-04</start-date>
      <grade>X1</grade>
      <contract>permanent</contract>
      <fte>1.0</fte>
    </employment>
    <skills>
      <skill level="expert">SAP S/4HANA</skill>
      …
    </skills>
    <compensation currency="GBP" band="X1">
      <base>…</base>
      <bonus-target>…</bonus-target>
      <equity grant-ref="" vesting="4y-1y-cliff" />
    </compensation>
    <hr-record confidential="true">
      <rating cycle="2026">…</rating>
      <notes>…</notes>
    </hr-record>
    <access badge="B-71003" clearance="board" provisioning-code="" />
  </employee>
  …
</directory>
```

Some copies add sections after the employees:

```xml
  <accounts>                                   <!-- BLIND-02 copy only -->
    <account id="U1001" status="active">
      <username>victoria.ashdown</username>
    </account>
    …
  </accounts>
  <saved-searches>                             <!-- SO-01 copy only -->
    <search id="SS-0001" owner="U1104" created="2026-10-02T09:15:00Z">
      <name>Finance team</name>
      <department>FIN</department>
      <keyword />
    </search>
    …
  </saved-searches>
  <onboarding>                                 <!-- baseline and BLIND-02 copy -->
    <request id="ONB-0412" status="approved" manager="E1077" start="2026-12-07" department="SDM">
      <username>d.kowalczyk</username>
      <display>Dawid Kowalczyk</display>
      <title>Service Delivery Lead (contract)</title>
      <temporary-password />
    </request>
    …
  </onboarding>
```

### Identity (`people`, root `<identity>`)

The single sign-on export: 145 accounts (one per employee, plus three service accounts `U9001`–`U9003`) and 11
roles. Leavers' accounts are `status="disabled"`. Passwords are stored in a legacy format, an unsalted SHA-256 hex
digest.

```xml
<identity source="nexacorp-sso" exported="2026-11-30T02:00:00Z">
  <accounts>
    <account id="U1042" employee="E1042" status="active" mfa="not-enrolled">
      <username>amelia.hart</username>
      <display>Amelia Hart</display>
      <password-hash alg="sha256" />
      <roles>
        <role ref="employee" />
        <role ref="manager" />
        <role ref="hr-director" />
        <role ref="audit-viewer" />
      </roles>
      <last-login>2026-11-27T10:51:50Z</last-login>
    </account>
    …
  </accounts>
  <roles>
    <role id="hr-director">
      <name>HR director</name>
      <permission>people.read.confidential</permission>
      <permission>onboarding.approve</permission>
    </role>
    …
  </roles>
</identity>
```

The three published employee accounts (`U1104` jordan.reyes, `U1077` nina.patel, `U1120` leo.martins) carry
`published="true"` and an empty hash; the service writes the hash of `LAB_ACCOUNT_PASSWORD` when it loads the
document. Amelia Hart's hash is empty in the file and set per reset.

### Organisation (`people`, root `<organization>`)

The organisation chart: 14 units over three levels (the Executive Office division, its departments and their
teams), nested as they report.

```xml
<organization name="NexaCorp Group plc" updated="2026-11-28">
  <unit code="EXEC" type="division">
    <name>Executive Office</name>
    <head ref="E1001">Victoria Ashdown</head>
    <cost-centre>CC-100</cost-centre>
    <site ref="LDN-CW">London, Canary Wharf</site>
    <headcount>5</headcount>
    <description>Group leadership, strategy and board relations.</description>
    <unit code="FIN" type="department">
      …
      <unit code="BI" type="team">…</unit>
    </unit>
    <unit code="OPS" type="department">
      …
      <unit code="SDM" type="team">…</unit>
      <unit code="NOC" type="team">…</unit>
    </unit>
    …
  </unit>
</organization>
```

The XP-01 copy (`labs/xpath1-org-chart-traversal/data/organization.xml`) has more than the units: mapping it
blind is that lab's exercise, so its extra structure is not described here.

### CRM (`crm`, root `<crm>`)

| Section | Content |
|---|---|
| `<customers>` | 64 customers (31 Standard, 17 Silver, 12 Gold, 4 Strategic; regions EMEA, APAC, UKI and NA; 2 on the credit watch list), 161 contacts, billing and invoices |
| `<portal-accounts>` | 40 customer portal accounts |
| `<portfolio>` | 48 projects (fiscal years 2025–2027; 45 internal and 3 restricted) |
| `<finance>` | Treasury: a credit facility and the cash position |
| `<integrations>` | Payment settlement and ERP connection settings |
| `<reporting>` | 3 report definitions and their runs |
| `<support>` | 90 support tickets (baseline only) |

```xml
<crm tenant="NexaCorp Group plc" exported="2026-11-30T02:00:00Z" schema="7.1">
  <customers>
    <customer id="C-20418" segment="Strategic" region="EMEA" status="active" watchlist="false">
      <name>Halvorsen Maritime AS</name>
      <industry>Logistics</industry>
      <account-manager ref="E1088">Tomas Brennan</account-manager>
      <website>https://www.halvorsen-maritime.example</website>
      <address>Hamburg</address>
      <since>2022-04-06</since>
      <contacts>
        <contact primary="true">
          <name>Ingrid Solberg</name>
          <title>Finance Director</title>
          <email>ingrid.solberg@halvorsen-maritime.example</email>
          <phone>+44 20 7946 0782</phone>
        </contact>
        …
      </contacts>
      <billing currency="EUR">
        <terms>NET30</terms>
        <annual-value>574000</annual-value>
        <credit-limit>205000</credit-limit>
        <invoices>
          <invoice number="INV-26-2889" issued="2026-01-02" amount="45389.97" status="paid" />
          …
        </invoices>
      </billing>
    </customer>
  </customers>
  <portal-accounts>
    <account id="PA-0442" status="active">
      <number>CA-10442</number>
      <company ref="C-20418">Halvorsen Maritime AS</company>
      <email>accounts@halvorsen-maritime.example</email>
      <contact-email>ingrid.solberg@halvorsen-maritime.example</contact-email>
      <password-hash alg="sha256" />
      <recovery code="" requested="" expires="" />
    </account>
  </portal-accounts>
  <portfolio>
    <project id="PRJ-2026-031" fiscal-year="2026" status="active" classification="restricted">
      <name>Project Halcyon</name>
      <description>…</description>
      <sponsor ref="E1001">Victoria Ashdown</sponsor>
      <manager ref="E1198">Lucas Moreau</manager>
      <budget currency="GBP">…</budget>
      <spent currency="GBP">…</spent>
      <progress>…</progress>
    </project>
  </portfolio>
  <finance>
    <treasury>
      <facility lender="Northgate Commercial Bank" reference="" limit="15000000" currency="GBP" … />
      <cash-position currency="GBP" date="2026-11-27">…</cash-position>
    </treasury>
  </finance>
  <integrations>
    <payments provider="Paylane">
      <settlement account-ref="" currency="GBP" schedule="daily" />
    </payments>
    <erp vendor="Ledgerline" endpoint="erp.nexacorp.example" sync="hourly" />
  </integrations>
  <reporting>
    <definitions>
      <definition id="RPT-001" owner="U1021" created="2026-09-14T10:00:00Z">
        <name>EMEA strategic accounts</name>
        <dataset>customers</dataset>
        <region>EMEA</region>
        <segment>Strategic</segment>
        <columns><column>name</column>…</columns>
      </definition>
    </definitions>
    <runs>
      <run id="RUN-0011" definition="RPT-001" owner="U1021" status="complete" mode="baseline"
           trigger="scheduled" queued="…" executed="…">
        <row customer="C-20418"><cell name="name">Halvorsen Maritime AS</cell>…</row>
      </run>
    </runs>
  </reporting>
</crm>
```

The published customer account (`PA-0023`, CA-10023, Fennwick Bakeries Ltd) carries `published="true"` and gets
the hash of `LAB_ACCOUNT_PASSWORD` when the document is loaded.

### Document registry (`intranet`, root `<registry>`)

180 documents (22 public, 116 internal, 30 confidential, 12 restricted) and 3 legal-hold archives. Only restricted
documents have a `<release>` element.

```xml
<registry system="NexaCorp Document Registry" exported="2026-11-30T02:00:00Z">
  <document id="DOC-2026-0187" classification="restricted">
    <title>Board pack: Project Halcyon, December session</title>
    <type>board-pack</type>
    <version>2</version>
    <owner ref="E1001">Victoria Ashdown</owner>
    <department>EXEC</department>
    <status>published</status>
    <keywords>board acquisition halcyon december</keywords>
    <summary>Valuation, financing and integration plan for the proposed acquisition.</summary>
    <updated>2026-11-27</updated>
    <release code="" attempts="0" />
  </document>
  …
  <archives>
    <archive id="LH-2026-03" matter="Orion Freight dispute" custodian="LEGAL" created="2026-11-12" passphrase="">
      <item doc="DOC-…">…</item>
      …
    </archive>
  </archives>
</registry>
```

### Intranet (`intranet`, root `<intranet>`)

16 department pages (15 published; Corporate Development, `CORPDEV`, is not) and 24 announcements.

```xml
<intranet site="NexaCorp Intranet" exported="2026-11-30T02:00:00Z">
  <departments>
    <department code="CORPDEV" published="false">
      <name>Corporate Development</name>
      <head ref="E1001" title="Chief Executive Officer">Victoria Ashdown</head>
      <cost-centre>CC-150</cost-centre>
      <location>London, Canary Wharf</location>
      <mission>Acquisitions, partnerships and integration programmes.</mission>
      <members>
        <member ref="E1194" title="Integration Consultant">Oskar Brandt</member>
        …
      </members>
      <page>
        <p>…</p>
      </page>
    </department>
    …
  </departments>
  <announcements>
    <announcement id="ANN-2026-001" date="2026-11-28" department="FAC">
      <title>Office closure for the holiday period</title>
      <body>The London, Manchester and Toronto offices close from 24 December.</body>
    </announcement>
    …
  </announcements>
</intranet>
```

### Audit log (every service, root `<audit-log>`)

Each data service has a baseline audit log with 200 seeded events (600 in total). Sign-ins, saved searches,
report runs, releases and activations append new `<event>` elements at run time.

```xml
<audit-log retention="400d">
  <event seq="1" time="2026-10-01T18:08:37Z" actor="U1024" action="profile.view" ip="10.20.2.166" />
  …
</audit-log>
```

## Datasets per lab

Each lab has its own copy in `labs/<lab-id>/data/`, holding only the sections its feature reads. An injection
through one lab's feature can read only that lab's copy.

| Lab | Service | File | Sections in this copy |
|---|---|---|---|
| AUTH-01 | people | `identity.xml` | accounts, roles |
| AUTH-02 | crm | `crm-portal.xml` | customers, portal accounts |
| INJ-01 | people | `directory.xml` | employees |
| INJ-02 | intranet | `intranet.xml` | departments, announcements |
| INJ-03 | crm | `crm-portfolio.xml` | portfolio |
| EXT-01 | people | `directory.xml` | employees |
| EXT-02 | crm | `crm.xml` | customers, portfolio, finance, integrations, reporting |
| BLIND-01 | intranet | `registry.xml` | documents, archives |
| BLIND-02 | people | `directory.xml` | employees, accounts, onboarding |
| ERR-01 | crm | `crm.xml` | customers, portfolio, finance, integrations, reporting |
| ERR-02 | crm | `crm-portal.xml` | customers, portal accounts |
| XP-01 | people | `organization.xml` | units, plus the branch the lab is about |
| XP-02 | intranet | `registry.xml` | documents, archives |
| SO-01 | people | `directory.xml` | employees, saved searches |
| SO-02 | crm | `crm.xml` | customers, portfolio, finance, integrations, reporting |
| API-01 | people | `directory.xml` | employees |
| API-02 | intranet | `registry.xml` | documents, archives |
| REST-01 | people | `directory.xml` | employees |
| REST-02 | crm | `crm-portal.xml` | customers, portal accounts with partner API access (`api-access/@pin`) |
| REST-03 | intranet | `intranet.xml` | departments, announcements, Finance's cost-centre register |
| REST-04 | crm | `crm.xml` | customers, portfolio, finance, integrations, reporting |
| REST-05 | intranet | `registry.xml` | documents, archives |
| REST-06 | people | `directory.xml` | employees (with HR case references) |
| REST-07 | crm | `crm.xml` | customers, portfolio, finance, integrations, reporting with sales territories |
| REST-08 | intranet | `registry.xml` | documents, archives |
| REST-09 | people | `directory.xml` | employees, succession plans |
| SOAP-01 | people | `directory.xml` | employees |
| SOAP-02 | crm | `crm.xml` | customers, portfolio, finance, integrations with partner service accounts |
| SOAP-03 | intranet | `registry.xml` | documents with retention schedules and legal-hold references, archives |
| SOAP-04 | people | `directory.xml` | employees with dates of birth and payroll PINs, payslips |
| SOAP-05 | crm | `crm.xml` | customers, portfolio, finance, integrations, reporting |
| SOAP-06 | intranet | `registry.xml` | documents, archives |
| SOAP-07 | crm | `crm.xml` | customers, portfolio, finance with escrow instructions, integrations, reporting |
| SOAP-08 | people | `directory.xml` | employees, directory profiles (stored team filters) |
| GQL-01 | people | `directory.xml` | employees |
| GQL-02 | intranet | `registry.xml` | documents with metadata blocks, archives |
| GQL-03 | crm | `crm-portal.xml` | customers, portal accounts with partner API access (`api-access/@pin`) |
| GQL-04 | people | `directory.xml` | employees, sign-in accounts, onboarding requests |
| GQL-05 | crm | `crm.xml` | customers with invoices, portal accounts, portfolio, finance with insurance policies, integrations, reporting |
| GQL-06 | intranet | `registry.xml` | documents, archives (saved watches are kept in the service's state directory) |
| GQL-07 | intranet | `registry.xml` | documents, archives |
| GQL-08 | people | `directory.xml` | employees, board briefings |
| REST-VH-01 | people | `directory.xml` | employee, facilities |
| REST-VH-02 | crm | `crm.xml` | customers, portfolio, finance, integrations, reporting |
| REST-VH-03 | intranet | `registry.xml` | document, archives |
| REST-VH-04 | people | `directory.xml` | employee, learning |
| REST-INS-01 | crm | `crm.xml` | customers, portal accounts, finance, integrations, channel |
| REST-INS-02 | crm | `crm.xml` | customers, portfolio, finance, integrations, reporting |
| REST-INS-03 | intranet | `registry.xml` | document, archives, records centre |
| REST-INS-04 | people | `directory.xml` | employee, payroll, approvals, vault |
| SOAP-VH-01 | intranet | `registry.xml` | document, archives, records archive |
| SOAP-VH-02 | people | `directory.xml` | employee, payruns, bureau |
| SOAP-VH-03 | people | `directory.xml` | employee |
| SOAP-VH-04 | crm | `crm.xml` | customers, portfolio, finance, integrations, reporting |
| SOAP-INS-01 | people | `directory.xml` | employee, payruns, gateway, bankfiles |
| SOAP-INS-02 | crm | `crm.xml` | customers, portfolio, finance, integrations, reporting, credit control |
| SOAP-INS-03 | intranet | `registry.xml` | document, archives, records archive |
| SOAP-INS-04 | intranet | `registry.xml` | document, archives, records archive |
| GQL-VH-01 | crm | `crm.xml` | customers, portal accounts, portfolio, finance, integrations, reporting |
| GQL-VH-02 | intranet | `registry.xml` | document, archives, retention calendar |
| GQL-VH-03 | crm | `crm.xml` | customers, portal accounts, portfolio, finance, integrations, reporting, remittances |
| GQL-VH-04 | people | `directory.xml` | employee |
| GQL-INS-01 | intranet | `registry.xml` | document, archives, legal review |
| GQL-INS-02 | intranet | `registry.xml` | document, archives, records management |
| GQL-INS-03 | crm | `crm.xml` | customers, portal accounts, finance, integrations, channel |
| GQL-INS-04 | people | `directory.xml` | employee, directory cards, board packs, secretariat |

The lab's manifest names the file (`xml.data_source`), its root (`xml.document_root`) and the nodes that matter
(`xml.nodes_of_interest`).

## Baseline datasets

The pages that are not labs (dashboard figures, lists, detail pages) read baseline documents through each
service's `/v1/data/` endpoint, which is always the safe implementation:

| Service | Files in `services/<service>/data/baseline/` |
|---|---|
| people | `directory.xml` (employees and onboarding), `identity.xml`, `organization.xml` (units only), `audit-log.xml` |
| crm | `crm.xml` (every section, including portal accounts and support tickets), `audit-log.xml` |
| intranet | `intranet.xml`, `registry.xml`, `audit-log.xml` |

## The generator

All 75 files are produced by `tools/generate_data.py` and committed. It is deterministic: Python's random number
generator is seeded with **20261201**, so every run writes byte-identical files. The input lists (sites, units,
the fixed people, name and word lists) are in the script itself.

```bash
python3 tools/generate_data.py            # write all files
python3 tools/generate_data.py --check    # compare with the files on disk; exit 1 and list any that differ
```

`./nexacorp test` runs `--check` first, so a hand-edited dataset fails the test run. The data services copy the
datasets into their images at build time, so run `./nexacorp up` after regenerating.

## Per-reset values

Sixty-six labs, fifty-four secrets. The validator generates each value from the lab manifest's `secrets` entry (name,
alphabet, length, prefix) on every reset and sends it to the owning service:

```http
POST /v1/control/labs/extract-profile-sections/reset
X-NexaCorp-Control-Key: …

{"seed": {"grant_ref": "EQ-…"}}
```

The service reloads the pristine dataset and writes each value through DOM calls (`node.set()`,
`setAttribute()`, `.text`), never by building XML text. Passwords are stored the way the dataset stores all
passwords, as the SHA-256 hex digest of the value.

| Lab | Secret | Where it is written | Format |
|---|---|---|---|
| AUTH-01 | `password` | `account[@id='U1042']/password-hash` (as SHA-256) | 24 characters from 56 symbols (`A–Z`, `a–z`, `2–9` without `I O l o`) |
| AUTH-02 | `password` | `account[@id='PA-0442']/password-hash` (as SHA-256) | 24 characters from the same 56 symbols |
| EXT-01 | `grant_ref` | `employee[@id='E1003']/compensation/equity/@grant-ref` | `EQ-` + 10 characters from 32 symbols |
| EXT-02 | `account_ref` | `integrations/payments/settlement/@account-ref` | `STL-` + 10 characters from 32 symbols |
| BLIND-01 | `release_code` | `document[@id='DOC-2026-0187']/release/@code` | 8 characters from 32 symbols |
| BLIND-02 | `temporary_password` | `onboarding/request[@id='ONB-0412']/temporary-password` | 8 characters from 32 lower-case symbols |
| ERR-01 | `facility_reference` | `finance/treasury/facility/@reference` | `TRF-` + 10 characters from 32 symbols |
| ERR-02 | `recovery_code` | `account[number='CA-10587']/recovery/@code` | 8 characters from 32 symbols |
| XP-01 | `codename` | inside the branch the lab is about | 8 characters from 32 symbols |
| XP-02 | `passphrase` | `archives/archive[@id='LH-2026-03']/@passphrase` | 8 characters from 32 lower-case symbols |
| API-01 | `provisioning_code` | `employee[@id='E1001']/access/@provisioning-code` | `BPC-` + 10 characters from 32 symbols |
| REST-02 | `pin` | `account[@id='PA-0469']/api-access/@pin` | 8 digits from `1–9` |
| REST-03 | `approval_code` | `finance/cost-centres/cost-centre[@code='CC-700']/approval/@code` | `AP-` + 10 characters from 32 symbols |
| REST-04 | `settlement_ref` | `integrations/payments/settlement/@account-ref` | `STL-` + 10 characters from 32 symbols |
| REST-05 | `release_code` | `document[@id='DOC-2026-0064']/release/@code` | 8 characters from 32 symbols |
| REST-06 | `case_ref` | `employee[@id='E1002']/hr-record/case-ref` | `ER-` + 10 characters from 32 symbols |
| REST-09 | `passphrase` | `succession/plan[@id='SP-03']/@passphrase` | `SPX-` + 8 characters from 32 symbols |
| SOAP-02 | `password` | `integrations/service-accounts/account[@id='SVC-07']/password-hash` (as SHA-256) | 24 characters from 56 symbols |
| SOAP-03 | `legal_hold_ref` | `document[@id='DOC-2026-0046']/retention/@reference` | `LHR-` + 10 characters from 32 symbols |
| SOAP-04 | `payroll_pin` | `employee[@id='E1004']/payroll/@pin` | 8 digits |
| SOAP-05 | `facility_reference` | `finance/treasury/facility/@reference` | `TRF-` + 10 characters from 32 symbols |
| SOAP-07 | `release_key` | `finance/escrow/instruction[@id='ESC-2026-014']/@release-key` | 8 characters from 32 symbols |
| GQL-02 | `release_code` | `document[@id='DOC-2026-0006']/release/@code` | 8 characters from 32 symbols |
| GQL-03 | `pin` | `account[@id='PA-0491']/api-access/@pin` | 8 digits from `1–9` |
| GQL-04 | `temporary_password` | `onboarding/request[@id='ONB-0410']/temporary-password` | 8 characters from 32 lower-case symbols |
| GQL-05 | `policy_number` | `finance/insurance/policy[@cover='trade-credit']/@number` | `MTC-` + 10 characters from 32 symbols |
| GQL-08 | `access_phrase` | `board-briefings/briefing[@id='BB-04']/@access-phrase` | `BRF-` + 10 characters from 32 symbols |
| REST-VH-01 | `override_code` | `facilities/site[@code='MAN']/door[@id='MAN-SR-1']/@override-code` | 8 characters from 32 symbols |
| REST-VH-02 | `factoring_reference` | `finance/factoring/agreement[@id='FA-2026-03']/@reference` | `FAC-` + 10 characters from 32 symbols |
| REST-VH-04 | `voucher_code` | `learning/vouchers/voucher[@id='LV-2026-044']/@code` | 8 characters from 32 symbols |
| REST-INS-01 | `escrow_release_key` | `finance/escrow/agreement[@id='ESC-RSL-0712']/@release-key` | `RK-` + 10 characters from 32 symbols |
| REST-INS-02 | `forecast_code` | `finance/forecasts/forecast[@id='FY2027']/@unlock-code` | 8 characters from 32 symbols |
| REST-INS-02 | `forecast_reference` | `finance/forecasts/forecast[@id='FY2027']/board-pack/@reference` | `FCR-` + 10 characters from 32 symbols |
| REST-INS-03 | `seal_code` | `records-centre/desk[@code='TOR-LEGAL']/box[@id='BOX-7731']` | `SC-` + 10 characters from 32 symbols |
| REST-INS-04 | `approval_pin` | `approvals/approval/@pin` | 8 digits |
| REST-INS-04 | `download_key` | `vault/key/@value` | `DLK-` + 12 characters from 32 symbols |
| SOAP-VH-01 | `passphrase` | `records-archive/deposits/deposit[@id='ARC-2026-0118']/passphrase` | 8 characters from 32 lower-case symbols |
| SOAP-VH-02 | `submission_key` | `bureau/submission/@key` | `BSK-` + 10 characters from 32 symbols |
| SOAP-VH-04 | `release_code` | `finance/facilities/facility[@id='TLB-2026-02']/drawdown/@release-code` | 10 characters from 32 symbols |
| SOAP-INS-01 | `supervisor_passcode` | `gateway/supervisor/@passcode` | 6 digits |
| SOAP-INS-01 | `bank_file_key` | `bankfiles/bankfile[@period='2026-12']/@key` | `BFK-` + 12 characters from 32 symbols |
| SOAP-INS-02 | `writeoff_authorisation` | `credit-control/writeoffs/authorisation[@case='CC-2026-0419']/@code` | `WOA-` + 10 characters from 32 symbols |
| SOAP-INS-03 | `seal_code` | `records-archive/hold[@ref='LH-2026-01']/box[@id='BOX-8814']/seal/@code` | `SC-` + 10 characters from 32 symbols |
| SOAP-INS-04 | `override_code` | `records-archive/holds/hold[@ref='LH-2025-02']/lift/@override` | 8 characters from 32 symbols |
| SOAP-INS-04 | `release_reference` | `records-archive/holds/hold[@ref='LH-2025-02']/lift/@reference` | `RR-` + 10 characters from 32 symbols |
| GQL-VH-01 | `claim_code` | `customers/customer[@id='C-20402']/billing/credit-notes/note[@id='CN-2026-0417']/@claim-code` | 10 characters from 32 symbols |
| GQL-VH-02 | `disposal_code` | `retention-calendar/disposal-authority[@ref='DA-2026-07']/code` | `DSP-` + 10 characters from 32 symbols |
| GQL-INS-01 | `reviewer_badge` | `legal-review/reviewers/reviewer/badge` | 6 digits |
| GQL-INS-01 | `access_code` | `legal-review/matters/matter[@ref='LM-2026-031']/access-code` | `LMA-` + 10 characters from 32 symbols |
| GQL-INS-02 | `delegation_code` | `records-management/officers/officer[@number='1015']/@delegation` | `DLG-` + 8 digits |
| GQL-INS-02 | `redaction_key` | `records-management/history[@doc='DOC-2024-0040']/revision[@number='3']/@redaction-key` | `RDK-` + 10 characters from 32 symbols |
| GQL-INS-03 | `rebate_key` | `channel/reseller[@id='RSL-07']/rebates/statement[@quarter='2026-Q4']/@key` | `RBK-` + 12 characters from 32 symbols |
| GQL-INS-04 | `distribution_phrase` | `board-packs/pack[@id='BP-REM-2026-12']/@distribution-phrase` | 8 characters from 32 lower-case symbols |
| GQL-INS-04 | `pack_key` | `secretariat/download[@pack='BP-REM-2026-12']/@key` | `BPK-` + 12 characters from 32 symbols |

The alphabets avoid characters that are easy to confuse:

| Alphabet | Symbols |
|---|---|
| 32 symbols | `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (no `I`, `O`, `0`, `1`) |
| 32 lower-case symbols | `abcdefghijkmnpqrstuvwxyz23456789` (no `l`, `o`, `0`, `1`) |
| 56 symbols | `ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789` |

An 8-character value from 32 symbols has about 1.1 × 10¹² possibilities, and the forms that accept one allow 10
attempts per 5 minutes, so guessing is not a way to solve a lab. INJ-01, INJ-02, INJ-03, SO-01, SO-02, API-02,
REST-01, REST-07, REST-08, SOAP-01, SOAP-06, SOAP-08, GQL-01, GQL-06, GQL-07, REST-VH-03, SOAP-VH-03, GQL-VH-03 and
GQL-VH-04 have no secret: their targets are fixed records. The REST-02 and GQL-03 PINs have about 4.3 × 10⁷ values;
the partner sign-ins have no attempt limit, so guessing one takes tens of millions of requests.

When a service restarts, every lab starts with `seeded: false` and empty placeholders; the validator's reconciler
writes the **stored** values back within 5 seconds, so an extracted value stays valid until a real reset.

## Journals and snapshots

Some labs change their document at run time: saved searches (SO-01), onboarding requests and activations
(BLIND-02), report definitions and runs (SO-02). Audit events and support tickets change the baseline documents.

* The changes are made through DOM calls (`etree.SubElement(…).text`, `createElement()` and `setTextContent()`),
  never by concatenating XML.
* The service persists the changed document to its named volume as an XML snapshot, for example
  `/var/lib/nexacorp/state/<lab-id>.xml`, written to a temporary file and moved into place atomically.
* **Every seeded field is blanked** in the copy that is written, so nothing on disk can reveal a per-reset
  value.
* On start, a service loads the pristine dataset from the image, or the lab's snapshot if one exists.
* A reset deletes the lab's snapshot and reloads the pristine dataset. *Reset all labs* also clears the
  baseline journals.

Datasets are read only from the image (`/opt/nexacorp/labs`, `/opt/nexacorp/data`) and snapshots only from the
service's volume. No file name or path is ever derived from a request.

## Synthetic data

* **People.** First names and surnames come from mixed-origin lists. E-mail addresses use `nexacorp.example`, and
  customers use their own `*.example` domains. Every domain in the data ends in `.example`.
* **Phone numbers.** London numbers use Ofcom's drama range `+44 20 7946 0xxx`, Manchester numbers
  `+44 161 496 0xxx`, and Toronto numbers the fictional NANP range `+1 416 555 01xx`.
* **Organisations.** Customers, lenders and providers (Northgate Commercial Bank, Paylane, Ledgerline) are
  invented.
* **No real identifiers.** No national ID numbers, bank details or real company names. Values that look like
  credentials are short, obviously synthetic and never shaped like real keys or tokens.
* **Password hashes** in the files are digests of random bytes or of fixed, unpublished strings. The passwords
  that matter are set at run time.
