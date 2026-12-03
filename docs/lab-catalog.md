# Lab catalogue

Generated from `labs/*/lab-manifest.yaml` by `tools/generate_lab_catalog.py`. Do not edit by hand.

66 labs. Every lab uses **CWE-643** (Improper Neutralization of Data within XPath Expressions) and runs on an XPath **1.0** engine. Completion is observed from NexaCorp Portal's behaviour, never from the text you typed.

| # | Code · lab id | Title | Category | Difficulty | Route | Vulnerable parameter | XML data source | XPath engine | Completion |
|---|---|---|---|---|---|---|---|---|---|
| 1 | AUTH-01 · `auth-employee-signin` | Employee sign-in: bypassing an XPath credential check | Authentication bypass (4.1) | Beginner | `/login` | `username` | `labs/auth-employee-signin/data/identity.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | A NexaCorp Portal session is issued for Amelia Hart (account U1042) by the vulnerable sign-in. |
| 2 | AUTH-02 · `auth-customer-portal` | Customer portal sign-in: beating an exactly-one-match rule | Authentication bypass (4.1) | Intermediate | `/account/login` | `email` | `labs/auth-customer-portal/data/crm-portal.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | A customer portal session is issued for Halvorsen Maritime AS (account PA-0442, CA-10442) by the vulnerable sign-in. |
| 3 | INJ-01 · `basic-employee-directory` | Employee directory: revealing unlisted staff | Basic injection (4.2) | Beginner | `/employees` | `q` | `labs/basic-employee-directory/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | Unlisted employee E1199 is rendered in a vulnerable-mode directory search. |
| 4 | INJ-02 · `basic-department-lookup` | Department lookup: selecting an unpublished department | Basic injection (4.2) | Beginner | `/departments?code=` | `code` | `labs/basic-department-lookup/data/intranet.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | The unpublished department CORPDEV is rendered by a vulnerable-mode lookup. |
| 5 | INJ-03 · `basic-project-year-filter` | Project portfolio: numeric filter injection | Basic injection (4.2) | Beginner | `/projects?year=` | `year` | `labs/basic-project-year-filter/data/crm-portfolio.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | Restricted project PRJ-2026-031 is listed by a vulnerable-mode filter. |
| 6 | EXT-01 · `extract-profile-sections` | Employee profile tabs: selecting hidden nodes and attributes | Data extraction (4.3) | Intermediate | `/employees/[employeeId]?section=` | `section` | `labs/extract-profile-sections/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | The CFO's per-reset equity grant reference appears in a vulnerable-mode profile response. |
| 7 | EXT-02 · `extract-customer-search-union` | Customer search: union and document enumeration | Data extraction (4.3) | Intermediate | `/customers/search?q=` | `q` | `labs/extract-customer-search-union/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | The per-reset settlement account reference appears in a vulnerable-mode search response. |
| 8 | BLIND-01 · `blind-document-search` | Document search: boolean blind extraction | Blind injection (4.4) | Intermediate | `/documents/search?q=` | `q` | `labs/blind-document-search/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | DOC-2026-0187 is released through /documents/DOC-2026-0187/release with the per-reset code, after vulnerable-mode searches. |
| 9 | BLIND-02 · `blind-username-availability` | Username availability: blind extraction from a JSON check | Blind injection (4.4) | Intermediate | `/onboarding/username-check?username=` | `username` | `labs/blind-username-availability/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | Onboarding request ONB-0412 (d.kowalczyk) is activated with the per-reset temporary password, after vulnerable-mode checks. |
| 10 | ERR-01 · `error-revenue-analytics` | Revenue analytics: data through verbose errors | Error-based injection (4.5) | Intermediate | `/analytics/revenue?segment=` | `segment` | `labs/error-revenue-analytics/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | The per-reset treasury facility reference appears in a vulnerable-mode analytics response. |
| 11 | ERR-02 · `error-password-recovery` | Password recovery: conditional errors as an oracle | Error-based injection (4.5) | Advanced | `/account/forgot` | `email` | `labs/error-password-recovery/data/crm-portal.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | Account PA-0587 (CA-10587) is recovered with the per-reset recovery code, after vulnerable-mode requests that raised evaluation errors. |
| 12 | XP-01 · `xpath1-org-chart-traversal` | Organisation chart: mapping an unknown document blind | XPath 1.0 techniques (4.6) | Advanced | `/organization?unit=` | `unit` | `labs/xpath1-org-chart-traversal/data/organization.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | The SI-07 briefing is opened at /organization/briefings with the per-reset codename, after vulnerable-mode lookups. |
| 13 | XP-02 · `xpath1-expert-search-axes` | Document expert search: axes past a denylist | XPath 1.0 techniques (4.6) | Advanced | `/documents/search/advanced?filter=` | `filter` | `labs/xpath1-expert-search-axes/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | Archive LH-2026-03 is unlocked with the per-reset passphrase, after vulnerable-mode expert searches. |
| 14 | SO-01 · `second-order-saved-searches` | Saved searches: second-order injection on the dashboard | Second-order injection (4.7) | Advanced | `/employees/saved → /dashboard` | `keyword (of a saved search)` | `labs/second-order-saved-searches/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | E0871 is rendered by the dashboard widget's vulnerable-mode saved-search run. |
| 15 | SO-02 · `second-order-report-builder` | Report builder: second-order injection in scheduled runs | Second-order injection (4.7) | Advanced | `/admin/reports/new → /admin/reports/runs/[runId]` | `region (of a report definition)` | `labs/second-order-report-builder/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | C-20602 appears in a report run executed by the scheduler in vulnerable mode. |
| 16 | API-01 · `api-employee-lookup` | Employee lookup API: field paths as expressions | XML API injection (4.8) | Advanced | `/api/employees/search` | `<field path="..."/>` | `labs/api-employee-lookup/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | The CEO's per-reset provisioning code appears in a vulnerable-mode API response. |
| 17 | API-02 · `api-document-search` | Document search API: character references past an input filter | XML API injection (4.8) | Advanced | `/api/documents/search` | `<keywords>` | `labs/api-document-search/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | DOC-2026-0203 is returned by a vulnerable-mode API search. |
| 18 | REST-01 · `rest-site-directory-path` | Site directory API: injection through a path segment | REST API · Basic injection (13.2) | Beginner | `/api/v2/sites/{site}/employees` | `{site} (path segment)` | `labs/rest-site-directory-path/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | Unlisted employee E1196 (Felix Hartmann) is returned by the vulnerable site directory API. |
| 19 | REST-02 · `rest-partner-pin-types` | Partner sign-in API: a string where a number belongs | REST API · Authentication bypass (13.2) | Beginner | `/api/v2/partner/sessions` | `pin (JSON body)` | `labs/rest-partner-pin-types/data/crm-portal.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | A partner API session is issued for Stonebridge Energy Ltd (PA-0469) by the vulnerable sign-in. |
| 20 | REST-03 · `rest-department-field-selection` | Department API: field selection that selects too much | REST API · Data extraction (13.2) | Beginner | `/api/v2/departments/{code}?fields=` | `fields` | `labs/rest-department-field-selection/data/intranet.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | The per-reset approval code of cost centre CC-700 appears in a vulnerable-mode department API response. |
| 21 | REST-04 · `rest-legacy-v1-balance` | Retired v1 balance endpoint: values in verbose errors | REST API · Error-based injection (13.2) | Intermediate | `/api/v1/customer-balance?customer=` | `customer` | `labs/rest-legacy-v1-balance/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | The per-reset settlement account reference appears in a vulnerable-mode v1 response (its error body). |
| 22 | REST-05 · `rest-document-feed-cursor` | Document feed: blind injection through a pagination cursor | REST API · Blind injection (13.2) | Intermediate | `/api/v2/documents?cursor=` | `cursor (base64url JSON, field t)` | `labs/rest-document-feed-cursor/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | DOC-2026-0064 is released through POST /api/v2/documents/DOC-2026-0064/release with the per-reset code, after vulnerable-mode feed requests. |
| 23 | REST-06 · `rest-batch-employee-cards` | Batch API: sub-requests that skip validation | REST API · Data extraction (13.2) | Intermediate | `/api/v2/batch` | `requests[].path (the {id} of /employees/{id}/card)` | `labs/rest-batch-employee-cards/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | The per-reset case reference of E1002 appears in a vulnerable-mode batch response. |
| 24 | REST-07 · `rest-territory-method-override` | Territory preference: second-order through a tunnelled PUT | REST API · Second-order injection (13.2) | Advanced | `/api/v2/me/territory, then /api/v2/me/pipeline` | `region (stored, then read by the pipeline)` | `labs/rest-territory-method-override/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | Watch-list customer C-20555 is listed by the vulnerable pipeline (GET /api/v2/me/pipeline, which takes no input). |
| 25 | REST-08 · `rest-search-content-types` | Document search API: switching the body to XML | REST API · XML API injection (13.2) | Advanced | `/api/v2/documents/search` | `keywords (XML body)` | `labs/rest-search-content-types/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | Restricted DOC-2026-0227 is returned by a vulnerable-mode search. |
| 26 | REST-09 · `rest-internal-headcount-count` | Undocumented metrics endpoint: reading a document through count() | REST API · XPath 1.0 techniques (13.2) | Advanced | `/api/v2/internal/headcount?where=` | `where` | `labs/rest-internal-headcount-count/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | Succession briefing SP-03 is opened through POST /api/v2/briefings/SP-03/open with the per-reset passphrase, after vulnerable-mode headcount requests. |
| 27 | SOAP-01 · `soap-hr-find-employees` | HR directory SOAP service: an envelope built from the WSDL | SOAP API · Basic injection (13.2) | Beginner | `/soap/HRDirectory (SOAPAction urn:nexacorp:hr:2023#FindEmployees)` | `nameContains (SOAP body)` | `labs/soap-hr-find-employees/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | Leaver E0868 (Samuel Adeyemi, unlisted) is returned by the vulnerable FindEmployees. |
| 28 | SOAP-02 · `soap-billing-usernametoken` | Partner billing service: bypassing a WS-Security UsernameToken | SOAP API · Authentication bypass (13.2) | Beginner | `/soap/PartnerBilling` | `wsse:Username (UsernameToken in the SOAP header)` | `labs/soap-billing-usernametoken/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | PartnerBilling authenticates a request as the Treasury export account SVC-07 in the vulnerable build. |
| 29 | SOAP-03 · `soap-records-document-array` | Records registry: an array parameter that joins conditions | SOAP API · Data extraction (13.2) | Beginner | `/soap/RecordsRegistry` | `GetDocuments/ids/string (each item of the ArrayOfString)` | `labs/soap-records-document-array/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | The per-reset legal-hold reference of DOC-2026-0046 appears in a vulnerable-mode GetDocuments response. |
| 30 | SOAP-04 · `soap-hr-legacy-soapaction` | Payroll identity check: a legacy SOAPAction still routed | SOAP API · Blind injection (13.2) | Intermediate | `/soap/HRDirectory (SOAPAction http://hr.nexacorp.example/2019/VerifyEmployee)` | `dateOfBirth (2019 VerifyEmployee action)` | `labs/soap-hr-legacy-soapaction/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | Payslip PS-E1004-2026-11 is released by GetPayslip with E1004's per-reset payroll PIN, after vulnerable-mode VerifyEmployee requests. |
| 31 | SOAP-05 · `soap-accounts-fault-detail` | Customer accounts service: data in SOAP fault details | SOAP API · Error-based injection (13.2) | Intermediate | `/soap/CustomerAccounts` | `status` | `labs/soap-accounts-fault-detail/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | The per-reset facility reference appears in a vulnerable-mode GetInvoiceTotal response (its fault detail). |
| 32 | SOAP-06 · `soap-records-cdata-filter` | Records search: a CDATA section past the input filter | SOAP API · XML API injection (13.2) | Intermediate | `/soap/RecordsRegistry` | `SearchRecords/keywords` | `labs/soap-records-cdata-filter/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | Restricted DOC-2025-0107 is returned by a vulnerable-mode SearchRecords request. |
| 33 | SOAP-07 · `soap-accounts-namespace-guard` | Account search: a namespace the guard does not check | SOAP API · XPath 1.0 techniques (13.2) | Advanced | `/soap/CustomerAccounts` | `criteria/companyName (read in any namespace)` | `labs/soap-accounts-namespace-guard/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | Escrow instruction ESC-2026-014 is released through ReleaseEscrow with its per-reset key, after vulnerable-mode SearchAccounts requests. |
| 34 | SOAP-08 · `soap-hr-profile-soap12` | Directory profile: second-order through the SOAP 1.2 binding | SOAP API · Second-order injection (13.2) | Advanced | `/soap/HRDirectory (UpdateDirectoryProfile over SOAP 1.2, then GetMyTeam)` | `teamFilter (stored through the SOAP 1.2 binding)` | `labs/soap-hr-profile-soap12/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | Leaver E0870 (Diego Ramirez, unlisted, another department) is listed by the vulnerable GetMyTeam of the caller. |
| 35 | GQL-01 · `graphql-department-staff` | Workplace GraphQL: an argument on a nested field | GraphQL API · Basic injection (13.2) | Beginner | `/graphql (Query.department, then Department.staff)` | `search (argument of the nested field Department.staff)` | `labs/graphql-department-staff/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | Contractor E1198 (Lucas Moreau, unlisted) is returned by the vulnerable Department.staff field. |
| 36 | GQL-02 · `graphql-document-metadata` | Workplace GraphQL: a field only introspection shows | GraphQL API · Data extraction (13.2) | Beginner | `/graphql (Query.document, then Document.metadata)` | `key (argument of Document.metadata)` | `labs/graphql-document-metadata/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | The per-reset release code of DOC-2026-0006 appears in a vulnerable-mode Document.metadata response. |
| 37 | GQL-03 · `graphql-partner-login-mutation` | Partner GraphQL: signing in through a mutation | GraphQL API · Authentication bypass (13.2) | Intermediate | `/partners/graphql` | `email (argument of Mutation.partnerLogin)` | `labs/graphql-partner-login-mutation/data/crm-portal.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | partnerLogin signs in as Redwood Health Group (PA-0491) in the vulnerable build. |
| 38 | GQL-04 · `graphql-username-aliases` | Workplace GraphQL: aliases past a request limit | GraphQL API · Blind injection (13.2) | Intermediate | `/graphql (Query.usernameAvailable, aliased; then Mutation.activateAccount)` | `username (argument of usernameAvailable)` | `labs/graphql-username-aliases/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | Onboarding request ONB-0410 is activated through activateAccount with its per-reset temporary password, after vulnerable-mode usernameAvailable checks. |
| 39 | GQL-05 · `graphql-partner-suggestions` | Partner GraphQL: a hidden field found through suggestions | GraphQL API · Error-based injection (13.2) | Intermediate | `/partners/graphql` | `period (argument of the undocumented Query.invoiceSummary)` | `labs/graphql-partner-suggestions/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | The per-reset policy number appears in a vulnerable-mode invoiceSummary response (its error's extensions.detail). |
| 40 | GQL-06 · `graphql-saved-watch-input` | Document watches: second-order through an input object | GraphQL API · Second-order injection (13.2) | Advanced | `/graphql (Mutation.saveWatch, then Query.myWatches and Watch.matches)` | `input.criteria.keywords and input.criteria.department (stored by saveWatch, used by Watch.matches)` | `labs/graphql-saved-watch-input/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | Restricted DOC-2025-0062 is reported in the matches of a watch in vulnerable mode. |
| 41 | GQL-07 · `graphql-xml-criteria-scalar` | Document search: an XML custom scalar | GraphQL API · XML API injection (13.2) | Advanced | `/graphql (Query.searchDocuments)` | `criteria (XMLCriteria scalar text): criteria/keywords` | `labs/graphql-xml-criteria-scalar/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | Restricted DOC-2026-0166 is returned by a vulnerable-mode searchDocuments request. |
| 42 | GQL-08 · `graphql-employee-filter-json` | Employee filter: JSON variable keys that become predicates | GraphQL API · XPath 1.0 techniques (13.2) | Advanced | `/graphql (Query.employees with a JSON filter variable; then Mutation.openBriefing)` | `the keys of the filter object (JSON scalar)` | `labs/graphql-employee-filter-json/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | Board pack BB-04 is opened through openBriefing with its per-reset access phrase, after vulnerable-mode employees(filter) requests. |
| 43 | REST-VH-01 · `rest-vh-badge-sync-oracle` | Badge sync: one bit behind a header | REST API · Blind injection (14.1) | Very Hard | `GET /api/v2/facilities/sites/{site}/badges/{badge}` | found as part of the lab | `labs/rest-vh-badge-sync-oracle/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | Door MAN-SR-1 is released through POST /api/v2/facilities/doors/MAN-SR-1/override with its per-reset override code, after vulnerable-mode badge checks. |
| 44 | REST-VH-02 · `rest-vh-statements-media-type` | Retired statements: errors only for the old media type | REST API · Error-based injection (14.1) | Very Hard | `/api/v2/customers/{id}/statements` | found as part of the lab | `labs/rest-vh-statements-media-type/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | The per-reset factoring reference appears in a vulnerable-mode statements response (the v1 error body). |
| 45 | REST-VH-03 · `rest-vh-records-import-xml` | Records import preview: a vendor XML type past three filters | REST API · XML API injection (14.1) | Very Hard | `/api/v2/documents/import-preview` | found as part of the lab | `labs/rest-vh-records-import-xml/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | Restricted DOC-2026-0242 is returned by a vulnerable-mode import preview. |
| 46 | REST-VH-04 · `rest-vh-skills-matrix-no-quotes` | Skills matrix: injection with no quotes allowed | REST API · XPath 1.0 techniques (14.1) | Very Hard | `GET /api/v2/skills/matrix` | found as part of the lab | `labs/rest-vh-skills-matrix-no-quotes/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | Voucher LV-2026-044 is redeemed through POST /api/v2/learning/vouchers/LV-2026-044/redeem with its per-reset code, after vulnerable-mode skills matrix requests. |
| 47 | REST-INS-01 · `rest-ins-reseller-client-credentials` | Reseller client credentials to an escrow key | REST API · Authentication bypass (14.1) | Insane | `/api/v2` | found as part of the lab | `labs/rest-ins-reseller-client-credentials/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | The per-reset escrow release key appears in a vulnerable-mode reseller accounts response. |
| 48 | REST-INS-02 · `rest-ins-digest-forecast` | Analytics digests to the board forecast | REST API · Second-order injection (14.1) | Insane | `/analytics/digests` | found as part of the lab | `labs/rest-ins-digest-forecast/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | The per-reset board pack reference appears in a vulnerable-mode unlock response. |
| 49 | REST-INS-03 · `rest-ins-archive-hypermedia` | Archive index from a hypermedia link to a sealed box | REST API · Basic injection (14.1) | Insane | `/api/v2/archives` | found as part of the lab | `labs/rest-ins-archive-hypermedia/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | The per-reset seal code of sealed box BOX-7731 appears in a vulnerable-mode box section response. |
| 50 | REST-INS-04 · `rest-ins-payroll-export-batch` | Team exports to a payroll batch download key | REST API · Data extraction (14.1) | Insane | `/api/v2` | found as part of the lab | `labs/rest-ins-payroll-export-batch/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | The per-reset download key of the queued payroll batch appears in a vulnerable-mode release response. |
| 51 | SOAP-VH-01 · `soap-vh-retention-encoding` | Retention check: one bit through SOAP encodings | SOAP API · Blind injection (14.1) | Very Hard | `/soap/RecordsArchive` | found as part of the lab | `labs/soap-vh-retention-encoding/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | Deposit ARC-2026-0118 is released through RecordsArchive ReleaseArchive with its per-reset passphrase, after vulnerable-mode retention checks. |
| 52 | SOAP-VH-02 · `soap-vh-payrun-diagnostics` | Pay-run totals: a SOAP header that turns on fault detail | SOAP API · Error-based injection (14.1) | Very Hard | `/soap/PayrollGateway` | found as part of the lab | `labs/soap-vh-payrun-diagnostics/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | The per-reset BACS submission key appears in a vulnerable-mode GetPayRunTotal response. |
| 53 | SOAP-VH-03 · `soap-vh-starter-import-file` | Starter import: an XML file inside the envelope | SOAP API · XML API injection (14.1) | Very Hard | `/soap/PayrollGateway` | found as part of the lab | `labs/soap-vh-starter-import-file/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | The unlisted contractor E1195 (Mei Takahashi) is returned as a match by the vulnerable-mode starter import. |
| 54 | SOAP-VH-04 · `soap-vh-facility-finder-limits` | Facility finder: no quotes and JAXP's expression limits | SOAP API · XPath 1.0 techniques (14.1) | Very Hard | `/soap/TreasuryServices` | found as part of the lab | `labs/soap-vh-facility-finder-limits/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | The pending drawdown on facility TLB-2026-02 is released through ReleaseFacility with its per-reset code, after vulnerable-mode FindFacility requests. |
| 55 | SOAP-INS-01 · `soap-ins-payroll-supervisor` | Payroll supervisor session to the bank file key | SOAP API · Authentication bypass (14.1) | Insane | `/soap/PayrollGateway` | found as part of the lab | `labs/soap-ins-payroll-supervisor/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | The per-reset key of the sealed December bank file appears in a vulnerable-mode Payroll Gateway response. |
| 56 | SOAP-INS-02 · `soap-ins-credit-escalation` | Credit control escalation to a write-off authorisation | SOAP API · Basic injection (14.1) | Insane | `/soap/` | found as part of the lab | `labs/soap-ins-credit-escalation/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | The per-reset write-off authorisation appears in a vulnerable-mode escalation summary response (the fault detail). |
| 57 | SOAP-INS-03 · `soap-ins-sealed-records-index` | Sealed records index to a box seal code | SOAP API · Data extraction (14.1) | Insane | `/soap/RecordsArchive` | found as part of the lab | `labs/soap-ins-sealed-records-index/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | The per-reset seal code of box BOX-8814 appears in a vulnerable-mode GetBoxManifest response. |
| 58 | SOAP-INS-04 · `soap-ins-records-alerts` | Record alerts: a stored keyword to a lifted hold | SOAP API · Second-order injection (14.1) | Insane | `/soap/RecordsArchive` | found as part of the lab | `labs/soap-ins-records-alerts/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | The per-reset release reference of legal hold LH-2025-02 appears in a vulnerable-mode LiftHold response. |
| 59 | GQL-VH-01 · `graphql-vh-credit-check-batching` | Credit check: one bit per alias, batched past the limit | GraphQL API · Blind injection (14.1) | Very Hard | `/partners/graphql` | found as part of the lab | `labs/graphql-vh-credit-check-batching/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | Credit note CN-2026-0417 is claimed through fileClaim with its per-reset claim code, after vulnerable-mode creditCheck requests. |
| 60 | GQL-VH-02 · `graphql-vh-retention-rule-errors` | Retention rule validator: errors only from a nested input | GraphQL API · Error-based injection (14.1) | Very Hard | `/graphql` | found as part of the lab | `labs/graphql-vh-retention-rule-errors/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | The per-reset code of disposal authority DA-2026-07 appears in a vulnerable-mode validateRetentionRule response. |
| 61 | GQL-VH-03 · `graphql-vh-remittance-import` | Remittance import: an XML file in a variable | GraphQL API · XML API injection (14.1) | Very Hard | `/partners/graphql` | found as part of the lab | `labs/graphql-vh-remittance-import/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | Remittance RA-2026-0388 (payer C-20530, Willow Foods) is returned by a vulnerable-mode importRemittance of another partner. |
| 62 | GQL-VH-04 · `graphql-vh-nested-employee-filter` | Employee search: three levels of nested filters | GraphQL API · Basic injection (14.1) | Very Hard | `/graphql` | found as part of the lab | `labs/graphql-vh-nested-employee-filter/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | The unlisted contractor E1197 (Zara Haddad) is returned by a vulnerable-mode employeeSearch. |
| 63 | GQL-INS-01 · `graphql-ins-legal-reviewer-pass` | A deprecated mutation to a sealed legal matter | GraphQL API · Authentication bypass (14.1) | Insane | `/graphql` | found as part of the lab | `labs/graphql-ins-legal-reviewer-pass/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | The per-reset access code of the sealed matter LM-2026-031 appears in a vulnerable-mode reviewQueue response. |
| 64 | GQL-INS-02 · `graphql-ins-revision-officer` | Document revisions for records officers to a redaction key | GraphQL API · XPath 1.0 techniques (14.1) | Insane | `/graphql` | found as part of the lab | `labs/graphql-ins-revision-officer/data/registry.xml` | libxml2 2.9.14 via PHP DOMXPath · XPath 1.0 | The per-reset redaction key of revision 3 of DOC-2024-0040 appears in a vulnerable-mode revision response. |
| 65 | GQL-INS-03 · `graphql-ins-reseller-impersonation` | Partner suggestions to a reseller's rebate key | GraphQL API · Data extraction (14.1) | Insane | `/partners/graphql` | found as part of the lab | `labs/graphql-ins-reseller-impersonation/data/crm.xml` | JDK JAXP 21.0.13 via javax.xml.xpath (com.sun.org.apache.xpath.internal) · XPath 1.0 | The per-reset key of RSL-07's sealed 2026-Q4 rebate statement appears in a vulnerable-mode resellerAccounts response. |
| 66 | GQL-INS-04 · `graphql-ins-directory-card-tag` | A directory card field to a board pack key | GraphQL API · Second-order injection (14.1) | Insane | `/graphql` | found as part of the lab | `labs/graphql-ins-directory-card-tag/data/directory.xml` | libxml2 2.14.6 via lxml · XPath 1.0 | The per-reset download key of BP-REM-2026-12 appears in a vulnerable-mode boardPack response. |

## AUTH-01 · Employee sign-in: bypassing an XPath credential check

*Authentication bypass · Beginner · CWE-643 · lab id `auth-employee-signin`*

NexaCorp Portal checks employee credentials against the single sign-on export, an XML document of accounts. The sign-in form hashes the password and looks the account up with one XPath expression built from the form fields.

**Objective.** Sign in to NexaCorp Portal as Amelia Hart (Director of People Operations) without her password.

| Fact | Value |
|---|---|
| Feature | Employee sign-in |
| Route | `/login` (POST) |
| Vulnerable parameter | `username` |
| XML data source | `labs/auth-employee-signin/data/identity.xml` (root `/identity`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | A NexaCorp Portal session is issued for Amelia Hart (account U1042) by the vulnerable sign-in. |
| Evidence | Her password is random per reset and published nowhere, so any session issued for her is a bypass. |
| Secure implementation | `services/people/directory_service/labs/auth_signin.py#secure`: Variable binding for the username; the password is checked in Python, never inside the XPath. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[auth-employee-signin]` |

**Learning objectives**

- Recognise that a login form builds an XPath expression from its fields
- Break out of a single-quoted XPath string literal
- Use XPath 1.0 operator precedence (`and` before `or`) to keep the rest of the expression valid
- Explain why the classic `' or '1'='1` payload selects nothing here

**Prerequisites**

- Basic HTTP and HTML forms
- Optional: an intercepting proxy such as Burp Suite or ZAP

**XPath built**

```text
vulnerable: /identity/accounts/account[username='{username}' and password-hash='{sha256(password)}' and @status='active']
secure:     /identity/accounts/account[username=$u and @status='active']  (password compared in Python)
```

**Source to sink**

1. Sign-in form field `username` (POST /login)
2. portal → people `auth.signin {username, password}`
3. vulnerable_signin() hashes the password (legacy SHA-256) and concatenates both values into the expression
4. sink: identity.xpath(expression) → the first account selected becomes the session

**Root cause.** The credential check is an XPath predicate built by string concatenation. A single quote ends the literal and `or` re-shapes the predicate. Because `and` binds tighter than `or`, the password and status checks end up on the right-hand side of the injected `or`.

**Remediation**

- Bind the username as an XPath variable: `/identity/accounts/account[username=$u and @status='active']`.
- Verify the password in code with a constant-time comparison (`hmac.compare_digest`).
- Return the same message for unknown users and wrong passwords.
- Migrate the legacy unsalted SHA-256 to a slow, salted KDF (outside this lab).

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/auth-employee-signin/data/identity.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/auth-employee-signin/walkthrough.md`](../labs/auth-employee-signin/walkthrough.md)

## AUTH-02 · Customer portal sign-in: beating an exactly-one-match rule

*Authentication bypass · Intermediate · CWE-643 · lab id `auth-customer-portal`*

Customers sign in to the NexaCorp customer portal with their accounts e-mail address and password. After an incident the developers added a rule: the sign-in query must match exactly one account, otherwise the attempt is refused.

**Objective.** Sign in to the customer portal as Halvorsen Maritime AS without its password.

| Fact | Value |
|---|---|
| Feature | Customer portal sign-in |
| Route | `/account/login` (POST) |
| Vulnerable parameter | `email` |
| XML data source | `labs/auth-customer-portal/data/crm-portal.xml` (root `/crm/portal-accounts`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | A customer portal session is issued for Halvorsen Maritime AS (account PA-0442, CA-10442) by the vulnerable sign-in. |
| Evidence | The account's password is random per reset and published nowhere. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/CustomerSignIn.java#secure`: XPathVariableResolver for $email; the password is compared in Java. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[auth-customer-portal]` |

**Learning objectives**

- See why `' or 1=1 or 'a'='b` fails against an exactly-one rule
- Select one chosen node with `position()` or with the string value of an element (`contains(., ...)`)
- Understand that the string value of an element includes the text of all its descendants

**Prerequisites**

- AUTH-01

**XPath built**

```text
vulnerable: count(/crm/portal-accounts/account[email='{email}' and password-hash='{sha256(password)}' and @status='active']) = 1, then the same expression selects the account
secure:     /crm/portal-accounts/account[email=$email and @status='active']  (XPathVariableResolver; password compared in Java)
```

**Source to sink**

1. Customer sign-in field `email` (POST /account/login); the only check is that it contains @
2. portal → crm `portal.signin {email, password}`
3. VulnerableCustomerSignIn concatenates the e-mail and the SHA-256 of the password into the predicate
4. count(...) must be exactly 1, then sink: xpath.evaluate(expression, NODE) → the session account

**Root cause.** Concatenation again. The exactly-one rule only limits the shape of the result, not who chooses it: an injected predicate that matches one specific account passes the check.

**Remediation**

- Bind the e-mail with an XPathVariableResolver.
- Compare the password in Java with MessageDigest.isEqual.
- Result-count checks are not a defence against injection.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/auth-customer-portal/data/crm-portal.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/auth-customer-portal/walkthrough.md`](../labs/auth-customer-portal/walkthrough.md)

## INJ-01 · Employee directory: revealing unlisted staff

*Basic injection · Beginner · CWE-643 · lab id `basic-employee-directory`*

The staff directory searches the HR export by name. Contractors on confidential programmes and leavers are kept in the export but flagged as not listed.

**Objective.** Make the employee directory show Tomasz Wierzbicki (E1199), an unlisted contractor.

| Fact | Value |
|---|---|
| Feature | Employee directory search |
| Route | `/employees` (GET) |
| Vulnerable parameter | `q` |
| XML data source | `labs/basic-employee-directory/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Unlisted employee E1199 is rendered in a vulnerable-mode directory search. |
| Evidence | The directory service reports the employee ids it returned, and the portal rendered them. |
| Secure implementation | `services/people/directory_service/labs/directory_search.py#secure`: Variable binding plus a visibility check in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[basic-employee-directory]` |

**Learning objectives**

- Identify a string context inside a function call
- Close the call and add an `or` condition
- See that access rules inside the same expression are not authorization

**Prerequisites**

- None

**XPath built**

```text
vulnerable: /directory/employee[@listed='true' and contains(name/display,'{q}')]
secure:     /directory/employee[@listed='true' and contains(name/display, $q)]  (+ visibility check in code)
```

**Source to sink**

1. Search box `q` (GET /employees?q=)
2. portal → people `directory.search {q}`
3. vulnerable_search() concatenates q inside contains()
4. sink: directory.xpath(expression) → every selected employee is rendered

**Root cause.** The visibility rule (`@listed='true'`) and the user's input share one predicate. `')` closes the contains() call and `or` overrides the rule.

**Remediation**

- Bind q as $q.
- Enforce visibility in code after selection, not only inside the query string.
- Cap the input length.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/basic-employee-directory/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/basic-employee-directory/walkthrough.md`](../labs/basic-employee-directory/walkthrough.md)

## INJ-02 · Department lookup: selecting an unpublished department

*Basic injection · Beginner · CWE-643 · lab id `basic-department-lookup`*

The intranet's department pages come from a legacy PHP CMS. The lookup takes a department code and shows the first published department with that code.

**Objective.** Make the department lookup show the unpublished Corporate Development page (CORPDEV).

| Fact | Value |
|---|---|
| Feature | Department lookup |
| Route | `/departments?code=` (GET) |
| Vulnerable parameter | `code` |
| XML data source | `labs/basic-department-lookup/data/intranet.xml` (root `/intranet/departments`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | The unpublished department CORPDEV is rendered by a vulnerable-mode lookup. |
| Evidence | The intranet service reports the department code it returned. |
| Secure implementation | `services/intranet/src/Labs/DepartmentLookup.php#secure`: Constant, server-controlled expression; the code is matched in PHP. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[basic-department-lookup]` |

**Learning objectives**

- Shape the selected node set when the page shows only the first match
- Understand why `' or '1'='1` returns the wrong department here

**Prerequisites**

- INJ-01

**XPath built**

```text
vulnerable: /intranet/departments/department[@code='{code}' and @published='true']  → first node only
secure:     /intranet/departments/department[@published='true']  (constant; the code is compared in PHP)
```

**Source to sink**

1. Lookup field `code` (GET /departments?code=)
2. portal → intranet `departments.lookup {code}`
3. vulnerable lookup concatenates the code into the predicate
4. sink: $xpath->query($expression)->item(0) → that department is rendered

**Root cause.** Concatenation. Showing only the first match does not limit what an injected predicate selects.

**Remediation**

- PHP's DOMXPath has no variable binding: keep user input out of the expression entirely.
- Select the published departments with a constant expression and compare the code in PHP.
- Format validation (^[A-Z]{2,10}$) as a second layer only.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/basic-department-lookup/data/intranet.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/basic-department-lookup/walkthrough.md`](../labs/basic-department-lookup/walkthrough.md)

## INJ-03 · Project portfolio: numeric filter injection

*Basic injection · Beginner · CWE-643 · lab id `basic-project-year-filter`*

The project portfolio lists internal projects for a fiscal year. Restricted programmes are visible only to executives.

**Objective.** Make the project portfolio list the restricted Project Halcyon (PRJ-2026-031).

| Fact | Value |
|---|---|
| Feature | Project portfolio filter |
| Route | `/projects?year=` (GET) |
| Vulnerable parameter | `year` |
| XML data source | `labs/basic-project-year-filter/data/crm-portfolio.xml` (root `/crm/portfolio`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Restricted project PRJ-2026-031 is listed by a vulnerable-mode filter. |
| Evidence | The CRM service reports the project ids it returned. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/ProjectFilter.java#secure`: Integer parsing plus XPathVariableResolver; restricted projects filtered in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[basic-project-year-filter]` |

**Learning objectives**

- Recognise a numeric (unquoted) injection context
- Inject without any quote character

**Prerequisites**

- INJ-01

**XPath built**

```text
vulnerable: /crm/portfolio/project[@classification='internal' and @status='{status}' and @fiscal-year={year}]
secure:     /crm/portfolio/project[@classification='internal' and @status=$status and @fiscal-year=$year]  (year parsed as an integer)
```

**Source to sink**

1. Filter `year` (GET /projects?year=2026)
2. portal → crm `projects.list {year, status}`
3. status comes from an allowlist; year is concatenated unquoted
4. sink: xpath.evaluate(expression, NODESET) → every project is listed

**Root cause.** Numeric input placed in the expression without quotes, so quote-escaping would not even help.

**Remediation**

- Parse the year as an integer with a range check.
- Bind it as an XPath variable.
- Enforce the classification in code.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/basic-project-year-filter/data/crm-portfolio.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/basic-project-year-filter/walkthrough.md`](../labs/basic-project-year-filter/walkthrough.md)

## EXT-01 · Employee profile tabs: selecting hidden nodes and attributes

*Data extraction · Intermediate · CWE-643 · lab id `extract-profile-sections`*

Each employee profile has tabs (Overview, Contact, Employment, Skills). The developer implemented a tab as 'the children of the element with the same name'.

**Objective.** Read the equity grant reference of Priya Natarajan, the Chief Financial Officer (E1003).

| Fact | Value |
|---|---|
| Feature | Employee profile tabs |
| Route | `/employees/[employeeId]?section=` (GET) |
| Vulnerable parameter | `section` |
| XML data source | `labs/extract-profile-sections/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The CFO's per-reset equity grant reference appears in a vulnerable-mode profile response. |
| Evidence | The value appears in the page the portal sent and in none of the request inputs. |
| Secure implementation | `services/people/directory_service/labs/profile_sections.py#secure`: Allowlisted sections, each a fixed compiled expression with $id bound. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[extract-profile-sections]` |

**Learning objectives**

- Inject into a path step instead of a string
- Use wildcards (`*`) and the attribute axis (`@*`)
- Use the union operator `|` to absorb the rest of the path

**Prerequisites**

- INJ-01

**XPath built**

```text
vulnerable: /directory/employee[@id='{employee_id}']/{section}/*
secure:     SECTIONS[section] (allowlist) → e.g. /directory/employee[@id=$id]/contact/*
```

**Source to sink**

1. Tab parameter `section` (GET /employees/E1003?section=contact)
2. portal → people `profile.section {employee_id, section}`
3. vulnerable code splices section into the location path
4. sink: directory.xpath(expression) → each node becomes a row (name, value)

**Root cause.** A request parameter becomes a location-path step. No quotes involved, and no authorization for sensitive branches.

**Remediation**

- Map tab names to server-owned expressions (allowlist).
- Bind the employee id.
- Never expose compensation, HR records or access data through this view.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/extract-profile-sections/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/extract-profile-sections/walkthrough.md`](../labs/extract-profile-sections/walkthrough.md)

## EXT-02 · Customer search: union and document enumeration

*Data extraction · Intermediate · CWE-643 · lab id `extract-customer-search-union`*

The CRM's customer search is case-insensitive: it lower-cases your input and compares it with a translate()-lowered name. The result list shows a type, a name and a summary for each match.

**Objective.** Find the payment settlement account reference stored in the CRM document.

| Fact | Value |
|---|---|
| Feature | Customer search |
| Route | `/customers/search?q=` (GET) |
| Vulnerable parameter | `q` |
| XML data source | `labs/extract-customer-search-union/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset settlement account reference appears in a vulnerable-mode search response. |
| Evidence | The value appears in the page the portal sent and in none of the request inputs. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/CustomerSearch.java#secure`: XPathVariableResolver for $q; the renderer accepts customer elements only. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[extract-customer-search-union]` |

**Learning objectives**

- Close a nested call and a predicate together
- Append node sets with `|`
- Enumerate an unknown document from element names and string values

**Prerequisites**

- EXT-01

**XPath built**

```text
vulnerable: /crm/customers/customer[contains(translate(name,'ABC…Z','abc…z'),'{lower(q)}')]
secure:     /crm/customers/customer[contains(translate(name,'ABC…Z','abc…z'), $q)]  (+ customer-only renderer)
```

**Source to sink**

1. Search box `q` (GET /customers/search?q=)
2. portal → crm `customers.search {q}`
3. VulnerableCustomerSearch lower-cases q and concatenates it inside contains()
4. sink: xpath.evaluate(expression, NODESET) → type, name and normalize-space(.) of every node

**Root cause.** Input inside a nested function call inside a predicate; `')]` closes both, and the union operator appends any node set.

**Remediation**

- Bind q.
- Render only `customer` elements and allowlisted fields.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/extract-customer-search-union/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/extract-customer-search-union/walkthrough.md`](../labs/extract-customer-search-union/walkthrough.md)

## BLIND-01 · Document search: boolean blind extraction

*Blind injection · Intermediate · CWE-643 · lab id `blind-document-search`*

The document search runs XPath over the whole registry, then removes every document the viewer is not cleared for. Errors are swallowed and look like an empty result.

**Objective.** Open the restricted board pack DOC-2026-0187 through its normal release form, using its release code extracted through the document search.

| Fact | Value |
|---|---|
| Feature | Document search |
| Route | `/documents/search?q=` (GET) |
| Vulnerable parameter | `q` |
| XML data source | `labs/blind-document-search/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | DOC-2026-0187 is released through /documents/DOC-2026-0187/release with the per-reset code, after vulnerable-mode searches. |
| Evidence | The release form allows 10 attempts per 5 minutes; the 8-character code has about 10^12 values. |
| Secure implementation | `services/intranet/src/Labs/DocumentSearch.php#secure`: DOMXPath::quote() literal inside a fixed expression; authorization stays in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[blind-document-search]` |

**Learning objectives**

- Build a true/false oracle from results versus no results
- Extract a value with substring() one character at a time
- Use the XPath 1.0 index trick for a binary search (relational operators compare numbers, not strings)

**Prerequisites**

- INJ-01

**XPath built**

```text
vulnerable: /registry/document[contains(concat(title,' ',keywords),'{q}')]  (results then filtered by clearance in PHP)
secure:     /registry/document[contains(concat(title,' ',keywords), {DOMXPath::quote(q)})]
```

**Source to sink**

1. Search box `q` (GET /documents/search?q=)
2. portal → intranet `documents.search {q, clearance}`
3. vulnerable search concatenates q inside contains()
4. sink: $xpath->query($expression) → results filtered by clearance → listed or 'No documents match'

**Root cause.** Authorization of the results is correct, but the predicate can reference any node in the document, so whether results appear leaks restricted data.

**Remediation**

- Insert the value only as a literal built by DOMXPath::quote() (PHP has no variable binding).
- Authorization alone does not stop the leak.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/blind-document-search/data/registry.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/blind-document-search/walkthrough.md`](../labs/blind-document-search/walkthrough.md)

## BLIND-02 · Username availability: blind extraction from a JSON check

*Blind injection · Intermediate · CWE-643 · lab id `blind-username-availability`*

Line managers create onboarding requests for new starters. The form checks whether a username is free as you type. New starters activate their account with a temporary password from HR.

**Objective.** Activate the new starter account d.kowalczyk at /onboarding/activate with its temporary password, extracted through the username check.

| Fact | Value |
|---|---|
| Feature | Onboarding username check |
| Route | `/onboarding/username-check?username=` (GET) |
| Vulnerable parameter | `username` |
| XML data source | `labs/blind-username-availability/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Onboarding request ONB-0412 (d.kowalczyk) is activated with the per-reset temporary password, after vulnerable-mode checks. |
| Evidence | Activation allows 10 attempts per 5 minutes; the temporary password has about 10^12 values. |
| Secure implementation | `services/people/directory_service/labs/username_check.py#secure`: Variable binding for $u; username format checked as a second layer. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[blind-username-availability]` |

**Learning objectives**

- Use a JSON true/false response as an oracle
- Work with restricted error feedback (errors look like 'taken')

**Prerequisites**

- BLIND-01

**XPath built**

```text
vulnerable: boolean(/directory/accounts/account[username='{username}'] | /directory/onboarding/request[username='{username}'])
secure:     boolean(/directory/accounts/account[username=$u] | /directory/onboarding/request[username=$u])
```

**Source to sink**

1. Username field on /onboarding/new → GET /onboarding/username-check?username=
2. portal → people `onboarding.username_available {username}`
3. vulnerable check concatenates the username (twice) into a boolean() expression
4. sink: directory.xpath(expression) → {"available": not result}; errors → false

**Root cause.** Concatenation into an existence check, and a temporary password stored in clear text in the same document.

**Remediation**

- Bind the username.
- Store temporary credentials only as hashes with an expiry.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/blind-username-availability/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/blind-username-availability/walkthrough.md`](../labs/blind-username-availability/walkthrough.md)

## ERR-01 · Revenue analytics: data through verbose errors

*Error-based injection · Intermediate · CWE-643 · lab id `error-revenue-analytics`*

The revenue analytics page charts the annual value of active customers in a segment. When the report fails it shows a 'Technical details' panel that the developers forgot to switch off.

**Objective.** Read the treasury facility reference stored in the CRM document.

| Fact | Value |
|---|---|
| Feature | Revenue analytics |
| Route | `/analytics/revenue?segment=` (GET) |
| Vulnerable parameter | `segment` |
| XML data source | `labs/error-revenue-analytics/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset treasury facility reference appears in a vulnerable-mode analytics response. |
| Evidence | The value appears in the page the portal sent and in none of the request inputs. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/RevenueAnalytics.java#secure`: Enum + XPathVariableResolver; only annual-value elements converted; generic error message. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[error-revenue-analytics]` |

**Learning objectives**

- Read the query structure from XPath syntax errors
- Turn a host-language type conversion error into a data channel

**Prerequisites**

- EXT-02

**XPath built**

```text
vulnerable: /crm/customers/customer[@segment='{segment}' and @status='active']/billing/annual-value  → Double.parseDouble(text)
secure:     /crm/customers/customer[@segment=$segment and @status='active']/billing/annual-value  (segment from an enum, generic errors)
```

**Source to sink**

1. Segment selector `segment` (GET /analytics/revenue?segment=Gold)
2. portal → crm `analytics.segment_revenue {segment}`
3. VulnerableRevenueAnalytics concatenates the segment and parses every selected node as a number
4. sink: exceptions (XPathExpressionException, NumberFormatException) are returned to the page verbatim

**Root cause.** Concatenation, verbose errors and a host-language conversion whose error message echoes the data.

**Remediation**

- Bind the segment and accept only the four segment names.
- Type-check selected nodes before conversion.
- Return generic errors with an incident id; keep details in the server log.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/error-revenue-analytics/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/error-revenue-analytics/walkthrough.md`](../labs/error-revenue-analytics/walkthrough.md)

## ERR-02 · Password recovery: conditional errors as an oracle

*Error-based injection · Advanced · CWE-643 · lab id `error-password-recovery`*

The customer portal's 'forgot password' form always answers with the same message, so it cannot be used to discover accounts. Server errors, however, produce a different page.

**Objective.** Reset the customer portal password of Brightwater Clinics Ltd (CA-10587) through /account/recover, using its pending recovery code extracted through the forgot-password form.

| Fact | Value |
|---|---|
| Feature | Customer password recovery |
| Route | `/account/forgot` (POST) |
| Vulnerable parameter | `email` |
| XML data source | `labs/error-password-recovery/data/crm-portal.xml` (root `/crm/portal-accounts`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Account PA-0587 (CA-10587) is recovered with the per-reset recovery code, after vulnerable-mode requests that raised evaluation errors. |
| Evidence | The recovery form allows 10 attempts per 5 minutes. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/PasswordRecovery.java#secure`: XPathVariableResolver for $number and $email; uniform response even on errors. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[error-password-recovery]` |

**Learning objectives**

- Build an oracle from errors when every normal response is identical
- Use `and` short-circuiting with a runtime type error (`count('e')`)
- Stay inside JAXP's limits of 100 operators and 10 groups per expression

**Prerequisites**

- BLIND-01
- ERR-01

**XPath built**

```text
vulnerable: /crm/portal-accounts/account[number='{number}' and contact-email='{email}']
secure:     /crm/portal-accounts/account[number=$number and contact-email=$email]  (uniform response, errors logged)
```

**Source to sink**

1. Forgot-password form `email` (POST /account/forgot); the number must match CA-#####
2. portal → crm `portal.request_recovery {number, email}`
3. VulnerablePasswordRecovery concatenates both values
4. sink: xpath.evaluate(expression) → same message, or HTTP 500 when evaluation throws

**Root cause.** Concatenation plus an observable difference between an error and a normal answer. XPath 1.0's short-circuit `and` turns a runtime type error into a one-bit channel.

**Remediation**

- Bind both values.
- Treat evaluation errors exactly like 'no match'.
- Store recovery codes only as hashes with an expiry.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/error-password-recovery/data/crm-portal.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/error-password-recovery/walkthrough.md`](../labs/error-password-recovery/walkthrough.md)

## XP-01 · Organisation chart: mapping an unknown document blind

*XPath 1.0 techniques · Advanced · CWE-643 · lab id `xpath1-org-chart-traversal`*

The organisation chart looks up business units by code. The same XML document also holds material migrated from the board portal, under element names the portal never uses. Board briefings are opened by initiative codename on a separate page.

**Objective.** Open the confidential Strategy Committee briefing at /organization/briefings with the initiative codename extracted from the organisation document.

| Fact | Value |
|---|---|
| Feature | Organisation chart |
| Route | `/organization?unit=` (GET) |
| Vulnerable parameter | `unit` |
| XML data source | `labs/xpath1-org-chart-traversal/data/organization.xml` (root `/organization`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The SI-07 briefing is opened at /organization/briefings with the per-reset codename, after vulnerable-mode lookups. |
| Evidence | The briefing form allows 10 attempts per 5 minutes; the codename has about 10^12 values. |
| Secure implementation | `services/people/directory_service/labs/org_chart.py#secure`: Variable binding for $code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[xpath1-org-chart-traversal]` |

**Learning objectives**

- Enumerate an unknown structure with count(), name(), string-length() and positional predicates
- Use the attribute axis and the comment() node test
- Extract a value once its location is known

**Prerequisites**

- BLIND-01

**XPath built**

```text
vulnerable: /organization//unit[@code='{unit}']
secure:     /organization//unit[@code=$code]
```

**Source to sink**

1. Unit selector `unit` (GET /organization?unit=OPS)
2. portal → people `org.unit {code}`
3. vulnerable lookup concatenates the code
4. sink: organization.xpath(expression) → unit page or 'not found'

**Root cause.** Concatenation into a lookup whose found / not-found page is an oracle.

**Remediation**

- Bind the code.
- Keep confidential branches out of documents that public features query.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/xpath1-org-chart-traversal/data/organization.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/xpath1-org-chart-traversal/walkthrough.md`](../labs/xpath1-org-chart-traversal/walkthrough.md)

## XP-02 · Document expert search: axes past a denylist

*XPath 1.0 techniques · Advanced · CWE-643 · lab id `xpath1-expert-search-axes`*

Records managers use the registry's expert search to write filters such as `type='policy' and version >= 2`. To stop people reading other records, the developer blocks `/`, `|`, `document(` and `doc(`.

**Objective.** Unlock the legal-hold archive LH-2026-03 at /documents/archives/LH-2026-03 with its passphrase, extracted through the expert search.

| Fact | Value |
|---|---|
| Feature | Document expert search |
| Route | `/documents/search/advanced?filter=` (GET) |
| Vulnerable parameter | `filter` |
| XML data source | `labs/xpath1-expert-search-axes/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | Archive LH-2026-03 is unlocked with the per-reset passphrase, after vulnerable-mode expert searches. |
| Evidence | The unlock form allows 10 attempts per 5 minutes. |
| Secure implementation | `services/intranet/src/Labs/ExpertSearch.php#secure`: Parsed, allowlisted query model; values as DOMXPath::quote() literals. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[xpath1-expert-search-axes]` |

**Learning objectives**

- Use the following:: and preceding:: axes
- Nest predicates to test values without a path separator
- See why denylists fail against a full expression language

**Prerequisites**

- BLIND-01
- XP-01

**XPath built**

```text
vulnerable: /registry/document[@classification!='restricted'][{filter}]  (filter rejected if it contains / | document( doc()
secure:     filter parsed by a small grammar (field op literal, and/or, parentheses) into fixed fragments with DOMXPath::quote() literals
```

**Source to sink**

1. Expert filter `filter` (GET /documents/search/advanced?filter=)
2. portal → intranet `documents.expert_search {filter, clearance}`
3. denylist check, then the filter is placed as a predicate
4. sink: $xpath->query($expression) → matching documents listed

**Root cause.** Accepting a user-written predicate guarded by a denylist that misunderstands XPath: axes reach other records without `/`.

**Remediation**

- Never accept query-language fragments.
- Parse a small allowlisted query language and build the XPath from fixed fragments.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/xpath1-expert-search-axes/data/registry.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/xpath1-expert-search-axes/walkthrough.md`](../labs/xpath1-expert-search-axes/walkthrough.md)

## SO-01 · Saved searches: second-order injection on the dashboard

*Second-order injection · Advanced · CWE-643 · lab id `second-order-saved-searches`*

Employees can save directory searches. The save form previews results safely. The dashboard widget 'Your saved searches' runs every saved search when the dashboard loads, with code written by another team.

**Objective.** Make your dashboard's saved-search widget show the legal-hold leaver Callum Rhodes (E0871).

| Fact | Value |
|---|---|
| Feature | Saved directory searches |
| Route | `/employees/saved → /dashboard` (POST, then GET) |
| Vulnerable parameter | `keyword (of a saved search)` |
| XML data source | `labs/second-order-saved-searches/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | E0871 is rendered by the dashboard widget's vulnerable-mode saved-search run. |
| Evidence | The dashboard request carries no search input: the payload came from storage. |
| Secure implementation | `services/people/directory_service/labs/saved_searches.py#secure`: The runner uses the same bound expression as the preview. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[second-order-saved-searches]` |

**Learning objectives**

- Recognise a second-order sink
- Store a payload through a safe entry point and trigger it later

**Prerequisites**

- INJ-01

**XPath built**

```text
vulnerable: /directory/employee[@listed='true' and department/@ref='{department}' and contains(name/display,'{keyword}')]
secure:     /directory/employee[@listed='true' and department/@ref=$dept and contains(name/display, $k)]
```

**Source to sink**

1. Saved search keyword (POST /employees/saved) stored with etree.SubElement(...).text (safe)
2. later: GET /dashboard → people `searches.run_for_owner`
3. the runner concatenates the stored department and keyword
4. sink: directory.xpath(expression) → top 5 results in the widget

**Root cause.** Stored data is trusted when it is reused. The defect is in the later operation, not at entry.

**Remediation**

- Treat stored data as untrusted at every sink.
- Share one safe, bound query builder between preview and runner.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/second-order-saved-searches/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/second-order-saved-searches/walkthrough.md`](../labs/second-order-saved-searches/walkthrough.md)

## SO-02 · Report builder: second-order injection in scheduled runs

*Second-order injection · Advanced · CWE-643 · lab id `second-order-report-builder`*

Report authors define customer reports (region, segment, columns). Runs are queued and executed by a background scheduler a few seconds later. Customers on the credit watch list are always excluded.

**Objective.** Make a scheduled report run include Orion Freight Brokers Ltd (C-20602), a watch-list customer.

| Fact | Value |
|---|---|
| Feature | Administrative report builder |
| Route | `/admin/reports/new → /admin/reports/runs/[runId]` (POST, then GET) |
| Vulnerable parameter | `region (of a report definition)` |
| XML data source | `labs/second-order-report-builder/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | C-20602 appears in a report run executed by the scheduler in vulnerable mode. |
| Evidence | The run records the mode and trigger it executed with; the view request carries no input. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/ReportBuilder.java#secure`: Region checked against the reference list at save time; runner binds $region and $segment. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[second-order-report-builder]` |

**Learning objectives**

- Recognise a second-order sink in a background job
- Exploit a stored configuration

**Prerequisites**

- SO-01

**XPath built**

```text
vulnerable: /crm/customers/customer[@region='{region}' and @segment='{segment}' and not(@watchlist='true')]
secure:     /crm/customers/customer[@region=$region and @segment=$segment and not(@watchlist='true')]  (+ watch list removed in code)
```

**Source to sink**

1. Report definition field `region` (POST /admin/reports/new) stored with setTextContent (safe)
2. Run report → queued
3. the scheduler thread concatenates the stored values
4. sink: xpath.evaluate(expression, NODESET) → rows stored in the run, shown at /admin/reports/runs/<runId>

**Root cause.** A background job builds queries from stored configuration, at a different time and as a different component.

**Remediation**

- Validate the region against reference data at save time.
- Bind values in the runner.
- Apply least-privilege scoping to jobs (remove watch-list customers in code).

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/second-order-report-builder/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/second-order-report-builder/walkthrough.md`](../labs/second-order-report-builder/walkthrough.md)

## API-01 · Employee lookup API: field paths as expressions

*XML API injection · Advanced · CWE-643 · lab id `api-employee-lookup`*

NexaCorp's XML API serves the mobile app and HR integrations. `/api/employees/search` takes search criteria and a list of 'field paths' to return for each employee.

**Objective.** Read the badge provisioning code of the Chief Executive Officer, Victoria Ashdown (E1001).

| Fact | Value |
|---|---|
| Feature | Employee lookup XML API |
| Route | `/api/employees/search` (POST) |
| Vulnerable parameter | `<field path="..."/>` |
| XML data source | `labs/api-employee-lookup/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The CEO's per-reset provisioning code appears in a vulnerable-mode API response. |
| Evidence | The value appears in the XML the portal returned and in none of the request inputs. |
| Secure implementation | `services/people/directory_service/labs/api_employees.py#secure`: Allowlisted field paths, bound criteria, XSD validation. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[api-employee-lookup]` |

**Learning objectives**

- Use an XML API from a proxy or curl
- Enumerate structure with count(), name() and @* in a non-blind channel

**Prerequisites**

- EXT-01

**XPath built**

```text
vulnerable: /directory/employee[@listed='true' and department/@ref='{department}'] then string({path}) per employee
secure:     FIELDS[path] (allowlist of six documented paths) and $dept bound
```

**Source to sink**

1. XML request body (POST /api/employees/search) parsed by the hardened parser
2. portal → people `api.employees_search {body}`
3. each <field path> is evaluated as string(path) relative to every employee
4. sink: the values are returned in <field> elements

**Root cause.** The API accepts client-supplied expressions as 'paths' and has no field-level authorization.

**Remediation**

- Map documented field names to server-owned expressions.
- Reject unknown fields with 400.
- Validate requests against a local XSD; never load schemas from the network.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/api-employee-lookup/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/api-employee-lookup/walkthrough.md`](../labs/api-employee-lookup/walkthrough.md)

## API-02 · Document search API: character references past an input filter

*XML API injection · Advanced · CWE-643 · lab id `api-document-search`*

The documents XML API searches the registry by keywords and classification. After a penetration test the developers added a request inspection that rejects bodies containing a single quote, `or`, `and` or `|`.

**Objective.** Make the documents API return the restricted legal hold notice DOC-2026-0203.

| Fact | Value |
|---|---|
| Feature | Document search XML API |
| Route | `/api/documents/search` (POST) |
| Vulnerable parameter | `<keywords>` |
| XML data source | `labs/api-document-search/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | DOC-2026-0203 is returned by a vulnerable-mode API search. |
| Evidence | The intranet service reports the document ids it returned. |
| Secure implementation | `services/intranet/src/Labs/DocumentApi.php#secure`: XSD validation, DOMXPath::quote() literal, clearance enforced in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[api-document-search]` |

**Learning objectives**

- See why raw-input filtering fails against encoded representations
- Use XML predefined entities and character references
- Distinguish this from XXE

**Prerequisites**

- INJ-01
- API-01

**XPath built**

```text
vulnerable: /registry/document[@classification='{classification}' and contains(keywords,'{keywords}')]
secure:     XSD-validated request; keywords inserted only as a DOMXPath::quote() literal; restricted documents removed in code
```

**Source to sink**

1. XML request body (POST /api/documents/search): denylist on the raw bytes
2. hardened parse (DOCTYPE rejected) decodes entities and character references
3. the decoded keywords are concatenated into the predicate
4. sink: $xpath->query($expression) → documents returned as XML

**Root cause.** Validating the encoded form while using the decoded value. `&apos;` is a predefined XML entity and `&#111;` a character reference: neither needs a DTD, so this is not XXE.

**Remediation**

- Validate and encode after decoding, at the sink.
- Insert values with DOMXPath::quote().
- Authorize results in code.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/api-document-search/data/registry.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/api-document-search/walkthrough.md`](../labs/api-document-search/walkthrough.md)

## REST-01 · Site directory API: injection through a path segment

*REST API · Basic injection · Beginner · CWE-643 · lab id `rest-site-directory-path`*

The Workplace mobile app shows who works at each NexaCorp office. It calls `GET /api/v2/sites/{site}/employees`, where the site code (LDN-CW, MAN, TOR) is a segment of the URL path. Unlisted staff are never returned.

**Objective.** Make the site directory API return the unlisted employee Felix Hartmann (E1196).

| Fact | Value |
|---|---|
| API | REST · `/api/v2` (Workplace REST API, JSON; OpenAPI at /api/v2/openapi.json); documentation `/developers/workplace-api` |
| Technique | Basic injection |
| Feature | Site directory (Workplace API v2) |
| Route | `/api/v2/sites/{site}/employees` (GET) |
| Vulnerable parameter | `{site} (path segment)` |
| XML data source | `labs/rest-site-directory-path/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Unlisted employee E1196 (Felix Hartmann) is returned by the vulnerable site directory API. |
| Evidence | The people service reports the employee ids it returned; the portal relays them to the validator. |
| Secure implementation | `services/people/directory_service/labs/rest_site_employees.py#secure`: The site must be a known site code, and it reaches a compiled expression only as the bound $site. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-site-directory-path]` |

**Learning objectives**

- Read an OpenAPI document and call a REST endpoint with a bearer token
- Inject through a path parameter: URL-encode the payload and keep / out of it
- Reshape a predicate that also enforces visibility (and binds tighter than or)

**Prerequisites**

- INJ-01

**XPath built**

```text
vulnerable: /directory/employee[@listed='true' and location/@site='{site}']
secure:     /directory/employee[@listed='true' and location/@site=$site] (site in LDN-CW, MAN, TOR)
```

**Source to sink**

1. URL path segment {site} of GET /api/v2/sites/{site}/employees (URL-decoded by the portal)
2. portal → people `rest.site_employees {site}`
3. the site is concatenated into the predicate that also checks @listed
4. sink: the matching employees are returned as JSON cards

**Root cause.** A path parameter is still user input: it is URL-decoded and concatenated into the expression.

**Remediation**

- Validate path parameters against the known values (site codes).
- Bind the value as an XPath variable.
- Keep visibility rules out of the part of the expression that user input can reach.

**Reset**

1. The validator clears the lab's observations (this lab has no per-reset values).
2. The people service drops the lab's journal, reloads labs/rest-site-directory-path/data/directory.xml from its image and keeps no per-reset values (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-site-directory-path/walkthrough.md`](../labs/rest-site-directory-path/walkthrough.md)

## REST-02 · Partner sign-in API: a string where a number belongs

*REST API · Authentication bypass · Beginner · CWE-643 · lab id `rest-partner-pin-types`*

Partner companies integrate with NexaCorp through the Workplace API. `POST /api/v2/partner/sessions` takes the partner's customer account number and the API PIN from the onboarding letter. The OpenAPI document declares both as integers.

**Objective.** Start a partner API session as Stonebridge Energy Ltd (account CA-10469, PA-0469) without its PIN.

| Fact | Value |
|---|---|
| API | REST · `/api/v2/partner/sessions` (Workplace REST API, JSON); documentation `/developers/workplace-api` |
| Technique | Authentication bypass |
| Feature | Partner sign-in (Workplace API v2) |
| Route | `/api/v2/partner/sessions` (POST) |
| Vulnerable parameter | `pin (JSON body)` |
| XML data source | `labs/rest-partner-pin-types/data/crm-portal.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | A partner API session is issued for Stonebridge Energy Ltd (PA-0469) by the vulnerable sign-in. |
| Evidence | The account's 8-digit API PIN is random per reset and published nowhere. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/PartnerPinSignIn.java#secure`: Only JSON integers are accepted (strings, booleans and floats are refused), and both values are bound as $number and $pin. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-partner-pin-types]` |

**Learning objectives**

- Read the types an OpenAPI document declares, then send other JSON types
- Inject into an unquoted (numeric) position, where no quote is needed
- Target one account with and/or precedence

**Prerequisites**

- AUTH-01
- INJ-03

**XPath built**

```text
vulnerable: /crm/portal-accounts/account[number='CA-{account}' and api-access/@pin={pin} and api-access/@enabled='true' and @status='active']
secure:     /crm/portal-accounts/account[number=$number and number(api-access/@pin)=$pin and api-access/@enabled='true' and @status='active']
```

**Source to sink**

1. JSON body of POST /api/v2/partner/sessions (relayed as text)
2. portal → crm `rest.partner_session {body}`; the crm service parses the JSON
3. integers and strings alike are formatted into the unquoted pin position
4. sink: the first matching account gets a partner token (session.issued)

**Root cause.** Type checks were relaxed for older clients: a JSON string is accepted where the API declares an integer, and it lands in an unquoted position.

**Remediation**

- Enforce the declared JSON types (reject strings for integer fields).
- Bind values as XPath variables.
- Compare secrets in code with a constant-time comparison.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/rest-partner-pin-types/data/crm-portal.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-partner-pin-types/walkthrough.md`](../labs/rest-partner-pin-types/walkthrough.md)

## REST-03 · Department API: field selection that selects too much

*REST API · Data extraction · Beginner · CWE-643 · lab id `rest-department-field-selection`*

The Workplace app's department pages call `GET /api/v2/departments/{code}?fields=name,head,location`. The `fields` parameter lets slow mobile clients ask for just the fields they show.

**Objective.** Read the budget approval code of the Legal cost centre (CC-700) from Finance's cost-centre register.

| Fact | Value |
|---|---|
| API | REST · `/api/v2/departments/{code}` (Workplace REST API, JSON); documentation `/developers/workplace-api` |
| Technique | Data extraction |
| Feature | Department profile with field selection (Workplace API v2) |
| Route | `/api/v2/departments/{code}?fields=` (GET) |
| Vulnerable parameter | `fields` |
| XML data source | `labs/rest-department-field-selection/data/intranet.xml` (root `/intranet`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | The per-reset approval code of cost centre CC-700 appears in a vulnerable-mode department API response. |
| Evidence | The value appears in the JSON the portal returned and in none of the request inputs. |
| Secure implementation | `services/intranet/src/Labs/DepartmentFields.php#secure`: Field names are keys into an allowlist of server-owned expressions; an unknown field is a 400. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-department-field-selection]` |

**Learning objectives**

- Use a sort/filter/field-selection parameter as an injection point
- Read any node with an absolute location path from inside string()
- Discover structure with name() and count()

**Prerequisites**

- INJ-01

**XPath built**

```text
vulnerable: string({field}) evaluated from /intranet/departments/department[@code=…], for each comma-separated field
secure:     FIELDS[field] (name, head, location, mission, cost-centre), each a fixed string(…) expression
```

**Source to sink**

1. query parameter fields of GET /api/v2/departments/{code}
2. portal → intranet `rest.department {code, fields}`
3. each field is wrapped as string(field) and evaluated from the department element
4. sink: the values are returned in the JSON fields object

**Root cause.** A field-selection parameter is used as part of the expression instead of as a key into known fields.

**Remediation**

- Map documented field names to server-owned expressions.
- Reject unknown fields with 400.
- Keep values that need authorisation out of the documents a lookup API can reach.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/rest-department-field-selection/data/intranet.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-department-field-selection/walkthrough.md`](../labs/rest-department-field-selection/walkthrough.md)

## REST-04 · Retired v1 balance endpoint: values in verbose errors

*REST API · Error-based injection · Intermediate · CWE-643 · lab id `rest-legacy-v1-balance`*

The Workplace API changelog says version 1 was retired in June 2025 and lists the old paths with their v2 replacements. Old mobile releases still call `GET /api/v1/customer-balance?customer=`, and nobody switched it off.

**Objective.** Read the per-reset settlement account reference of the Paylane payments integration.

| Fact | Value |
|---|---|
| API | REST · `/api/v1/customer-balance` (Version 1 of the Workplace REST API, retired but still routed); documentation `/developers/workplace-api` |
| Technique | Error-based injection |
| Feature | Customer balance, API v1 (retired) beside v2 |
| Route | `/api/v1/customer-balance?customer=` (GET) |
| Vulnerable parameter | `customer` |
| XML data source | `labs/rest-legacy-v1-balance/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset settlement account reference appears in a vulnerable-mode v1 response (its error body). |
| Evidence | The value appears in the JSON the portal returned and in none of the request inputs. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/LegacyBalance.java#secure`: The customer id is validated and bound as $id, the value is read from a known element, and errors are generic. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-legacy-v1-balance]` |

**Learning objectives**

- Find an old API version that is still live beside the current one
- Read query structure from the framework's verbose error body
- Make a number conversion error print a node's value

**Prerequisites**

- ERR-01

**XPath built**

```text
vulnerable: string(/crm/customers/customer[@id='{customer}']/billing/annual-value), then Long.parseLong
secure:     /crm/customers/customer[@id=$id] (C-\d{5}), billing/annual-value read in Java
```

**Source to sink**

1. query parameter customer of GET /api/v1/customer-balance
2. portal → crm `rest.v1_customer_balance {customer}`
3. the id is concatenated into string(…); the result goes to Long.parseLong
4. sink: the NumberFormatException message is returned in the 500 body

**Root cause.** A retired version kept running with the old concatenated query and a framework error handler that returns exception messages.

**Remediation**

- Switch retired API versions off at the gateway, and monitor for calls to them.
- Bind values as XPath variables.
- Return generic errors; log the details server-side.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/rest-legacy-v1-balance/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-legacy-v1-balance/walkthrough.md`](../labs/rest-legacy-v1-balance/walkthrough.md)

## REST-05 · Document feed: blind injection through a pagination cursor

*REST API · Blind injection · Intermediate · CWE-643 · lab id `rest-document-feed-cursor`*

The Workplace app reads the document registry page by page: `GET /api/v2/documents?type=policy` returns the newest documents and a `next` cursor; the app sends `?cursor=` to get the following page. Restricted documents never appear in the feed, and are released only with their release code.

**Objective.** Release the restricted Supplier Security Policy (2026), DOC-2026-0064, with its per-reset release code.

| Fact | Value |
|---|---|
| API | REST · `/api/v2/documents` (Workplace REST API, JSON, cursor pagination); documentation `/developers/workplace-api` |
| Technique | Blind injection |
| Feature | Document feed with cursor pagination (Workplace API v2) |
| Route | `/api/v2/documents?cursor=` (GET) |
| Vulnerable parameter | `cursor (base64url JSON, field t)` |
| XML data source | `labs/rest-document-feed-cursor/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | DOC-2026-0064 is released through POST /api/v2/documents/DOC-2026-0064/release with the per-reset code, after vulnerable-mode feed requests. |
| Evidence | The release endpoint allows 10 attempts per 5 minutes; the 8-character code has about 10^12 values. |
| Secure implementation | `services/intranet/src/Labs/DocumentFeed.php#secure`: The cursor's fields are validated again (type from the list, offset a non-negative integer) and the type is quoted with DOMXPath::quote(). |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-document-feed-cursor]` |

**Learning objectives**

- Decode, edit and re-encode an "opaque" pagination cursor
- Use items versus no items as a boolean oracle
- Extract a value with substring() and the index trick

**Prerequisites**

- BLIND-01

**XPath built**

```text
vulnerable: /registry/document[type='{t}' and @classification!='restricted'] (t from the decoded cursor)
secure:     /registry/document[type=quote(t) and @classification!='restricted'] (t in the type list)
```

**Source to sink**

1. query parameter cursor of GET /api/v2/documents (base64url JSON {"t": type, "o": offset})
2. portal → intranet `rest.documents_feed {type, limit, cursor}`
3. the cursor is decoded and its t is concatenated without the check type gets
4. sink: whether the page has items answers the injected condition

**Root cause.** Data the server once wrote is trusted when it comes back from the client: the cursor is only encoded, not protected or validated.

**Remediation**

- Validate cursor contents like any other input, or sign cursors (HMAC) and keep the state server-side.
- Quote values with DOMXPath::quote() (the engine has no variable binding).
- Rate-limit the code entry, as the release endpoint does.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/rest-document-feed-cursor/data/registry.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-document-feed-cursor/walkthrough.md`](../labs/rest-document-feed-cursor/walkthrough.md)

## REST-06 · Batch API: sub-requests that skip validation

*REST API · Data extraction · Intermediate · CWE-643 · lab id `rest-batch-employee-cards`*

On slow networks the Workplace app sends up to 20 GET requests in one `POST /api/v2/batch`. A single `GET /api/v2/employees/{id}/card` checks that the id looks like E1234; the batch dispatcher matches the sub-request path itself and calls the card lookup directly.

**Objective.** Read the employee relations case reference in the HR record of Marcus Oyelaran, Chief Operating Officer (E1002).

| Fact | Value |
|---|---|
| API | REST · `/api/v2/batch` (Workplace REST API, JSON batch requests); documentation `/developers/workplace-api` |
| Technique | Data extraction |
| Feature | Employee cards and batch requests (Workplace API v2) |
| Route | `/api/v2/batch` (POST) |
| Vulnerable parameter | `requests[].path (the {id} of /employees/{id}/card)` |
| XML data source | `labs/rest-batch-employee-cards/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset case reference of E1002 appears in a vulnerable-mode batch response. |
| Evidence | The value appears in the JSON the portal returned and in none of the request inputs. |
| Secure implementation | `services/people/directory_service/labs/rest_batch_cards.py#secure`: Batched sub-requests go through the same route table and id validation as single requests, and the id is bound as $id. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-batch-employee-cards]` |

**Learning objectives**

- Use a batch endpoint to reach a handler without the per-route checks
- Close a predicate and union another node-set into a location path
- Read data through a generic renderer that prints whatever elements come back

**Prerequisites**

- EXT-01

**XPath built**

```text
vulnerable: /directory/employee[@id='{id}' and @listed='true']/*[self::name or self::title or self::department or self::contact]
secure:     the same path with @id=$id, after the E\d{4} check
```

**Source to sink**

1. JSON body of POST /api/v2/batch: requests[].path
2. portal → people `rest.batch {body}`
3. the dispatcher extracts {id} from the path (URL-decoded) and calls the card query without validate_id()
4. sink: every returned element is rendered by name in the sub-response

**Root cause.** Validation lives in the HTTP route, and a second entry point (the batch dispatcher) calls the query function directly.

**Remediation**

- Put validation where the query is built, or dispatch batched requests through the normal routing.
- Bind values as XPath variables.
- Render only known fields, never whatever node the query returned.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/rest-batch-employee-cards/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-batch-employee-cards/walkthrough.md`](../labs/rest-batch-employee-cards/walkthrough.md)

## REST-07 · Territory preference: second-order through a tunnelled PUT

*REST API · Second-order injection · Advanced · CWE-643 · lab id `rest-territory-method-override`*

Account managers set their territory with `PUT /api/v2/me/territory`, and `GET /api/v2/me/pipeline` lists the active customers of that region. Watch-list customers are never listed. The API edge forwards only GET and POST, so clients tunnel PUT through POST with `X-HTTP-Method-Override`.

**Objective.** Get the watch-list customer Marlowe Trading Co (C-20555) listed in your own pipeline.

| Fact | Value |
|---|---|
| API | REST · `/api/v2/me/territory` (Workplace REST API, JSON; PUT via X-HTTP-Method-Override); documentation `/developers/workplace-api` |
| Technique | Second-order injection |
| Feature | Territory and pipeline (Workplace API v2) |
| Route | `/api/v2/me/territory, then /api/v2/me/pipeline` (POST (X-HTTP-Method-Override: PUT), then GET) |
| Vulnerable parameter | `region (stored, then read by the pipeline)` |
| XML data source | `labs/rest-territory-method-override/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Watch-list customer C-20555 is listed by the vulnerable pipeline (GET /api/v2/me/pipeline, which takes no input). |
| Evidence | The crm service reports the customer ids it listed; the pipeline request carries no input. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/TerritoryPipeline.java#secure`: The region is checked against the region list when written and when read, and bound as $region. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-territory-method-override]` |

**Learning objectives**

- Use HTTP method override when an edge only forwards GET and POST
- Store a payload through a write endpoint and trigger it through a read with no input
- Recognise second-order injection in a REST API

**Prerequisites**

- SO-01

**XPath built**

```text
vulnerable: /crm/customers/customer[@region='{stored territory}' and @watchlist='false']
secure:     /crm/customers/customer[@region=$region and @watchlist='false'] (region in UKI, EMEA, NA, APAC)
```

**Source to sink**

1. JSON body of PUT /api/v2/me/territory (sent as POST with X-HTTP-Method-Override: PUT)
2. portal → crm `rest.territory_set {body}`: the region is stored as an attribute
3. GET /api/v2/me/pipeline → crm `rest.my_pipeline` (no input) reads it back
4. sink: the stored text is concatenated into the pipeline predicate

**Root cause.** Stored data is treated as trusted server data, although the client chose it and it was saved without checks.

**Remediation**

- Validate values when they are stored (the region list), and again when they are used.
- Bind stored values as XPath variables like any other input.
- Treat everything a client could have written as untrusted.

**Reset**

1. The validator clears the lab's observations (this lab has no per-reset values).
2. The crm service drops the lab's journal, reloads labs/rest-territory-method-override/data/crm.xml from its image and keeps no per-reset values (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-territory-method-override/walkthrough.md`](../labs/rest-territory-method-override/walkthrough.md)

## REST-08 · Document search API: switching the body to XML

*REST API · XML API injection · Advanced · CWE-643 · lab id `rest-search-content-types`*

`POST /api/v2/documents/search` takes `{"keywords": "…", "type": "…"}` and checks the keywords against a strict pattern. The same endpoint still reads form bodies and the XML body the old desktop client sends. Restricted documents are excluded by the search query.

**Objective.** Get the restricted document DOC-2026-0227 into a search response.

| Fact | Value |
|---|---|
| API | REST · `/api/v2/documents/search` (Workplace REST API; JSON documented, form and XML bodies also read); documentation `/developers/workplace-api` |
| Technique | XML API injection |
| Feature | Document search with JSON, form and XML bodies (Workplace API v2) |
| Route | `/api/v2/documents/search` (POST) |
| Vulnerable parameter | `keywords (XML body)` |
| XML data source | `labs/rest-search-content-types/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | Restricted DOC-2026-0227 is returned by a vulnerable-mode search. |
| Evidence | The intranet service reports the document ids it returned; the portal relays them to the validator. |
| Secure implementation | `services/intranet/src/Labs/SearchContentTypes.php#secure`: One validator for every content type, DOMXPath::quote() literals, and documents above the caller's clearance removed in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-search-content-types]` |

**Learning objectives**

- Switch the content type of a request (JSON, form, XML) on one endpoint
- Find the body format that skips validation
- Close a contains() call and rewrite the predicate (and binds tighter than or)

**Prerequisites**

- API-02

**XPath built**

```text
vulnerable: /registry/document[@classification!='restricted' and contains(keywords,'{keywords}') and type='{type}']
secure:     the same predicate with DOMXPath::quote() literals, after validation, then a clearance filter
```

**Source to sink**

1. body of POST /api/v2/documents/search with Content-Type application/xml
2. portal → intranet `rest.documents_search {content_type, body}` (the portal relays the raw text)
3. the hardened parser reads <search><keywords>; the XML branch skips validate()
4. sink: the keywords are concatenated into contains(keywords,'…')

**Root cause.** Validation was written per body format, and the legacy XML format was forgotten.

**Remediation**

- Validate after parsing, in one place, for every accepted content type.
- Stop accepting body formats the API no longer documents.
- Quote values with DOMXPath::quote(); filter results by clearance in code.

**Reset**

1. The validator clears the lab's observations (this lab has no per-reset values).
2. The intranet service drops the lab's journal, reloads labs/rest-search-content-types/data/registry.xml from its image and keeps no per-reset values (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-search-content-types/walkthrough.md`](../labs/rest-search-content-types/walkthrough.md)

## REST-09 · Undocumented metrics endpoint: reading a document through count()

*REST API · XPath 1.0 techniques · Advanced · CWE-643 · lab id `rest-internal-headcount-count`*

The published OpenAPI document was generated by filtering a fuller one. The board dashboard calls an internal headcount metric that takes a raw filter and returns a count, and a briefing endpoint that opens the Board's succession packs with a passphrase.

**Objective.** Open the Chief Financial Officer's succession briefing pack (SP-03) with its per-reset passphrase.

| Fact | Value |
|---|---|
| API | REST · `/api/v2/internal/headcount` (Undocumented; listed only in /api/v2/api-docs); documentation `/developers/workplace-api` |
| Technique | XPath 1.0 techniques |
| Feature | Internal headcount metric and succession briefings (Workplace API v2, undocumented) |
| Route | `/api/v2/internal/headcount?where=` (GET) |
| Vulnerable parameter | `where` |
| XML data source | `labs/rest-internal-headcount-count/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Succession briefing SP-03 is opened through POST /api/v2/briefings/SP-03/open with the per-reset passphrase, after vulnerable-mode headcount requests. |
| Evidence | The briefing endpoint allows 10 attempts per 5 minutes; the 8-character passphrase has about 10^12 values. |
| Secure implementation | `services/people/directory_service/labs/rest_internal_headcount.py#secure`: The endpoint takes only the documented department and site filters, bound as $dept and $site; where is refused. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-internal-headcount-count]` |

**Learning objectives**

- Find undocumented endpoints next to an OpenAPI document
- Turn a numeric answer into a reading channel with count() and position()
- Map an unknown document with name(), count() and string-length()

**Prerequisites**

- XP-01

**XPath built**

```text
vulnerable: count(/directory/employee[{where}])
secure:     count(/directory/employee[@listed='true' and ($dept='' or department/@ref=$dept) and ($site='' or location/@site=$site)])
```

**Source to sink**

1. query parameter where of GET /api/v2/internal/headcount (undocumented)
2. portal → people `rest.internal_headcount {where, department, site}`
3. where is placed as the predicate of count(/directory/employee[…])
4. sink: the number is returned as JSON

**Root cause.** An internal endpoint takes a raw predicate, and hiding it from the published document is not access control.

**Remediation**

- Never accept expressions from clients; offer named filters.
- Publish and protect every route the API serves; remove internal ones from public deployments.
- Bind filter values as XPath variables.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/rest-internal-headcount-count/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-internal-headcount-count/walkthrough.md`](../labs/rest-internal-headcount-count/walkthrough.md)

## SOAP-01 · HR directory SOAP service: an envelope built from the WSDL

*SOAP API · Basic injection · Beginner · CWE-643 · lab id `soap-hr-find-employees`*

NexaCorp's badge system and its payroll provider call the HR Directory SOAP service. `FindEmployees` takes a department code and part of a name and returns the listed employees who match. Leavers and other unlisted records are never returned. The service describes itself in a WSDL.

**Objective.** Make FindEmployees return the leaver Samuel Adeyemi (E0868), whose record is unlisted.

| Fact | Value |
|---|---|
| API | SOAP · `/soap/HRDirectory` (SOAP 1.1 and 1.2; WSDL at /soap/HRDirectory?wsdl); documentation `/developers/soap` |
| Technique | Basic injection |
| Feature | HR Directory SOAP service: FindEmployees |
| Route | `/soap/HRDirectory (SOAPAction urn:nexacorp:hr:2023#FindEmployees)` (POST) |
| Vulnerable parameter | `nameContains (SOAP body)` |
| XML data source | `labs/soap-hr-find-employees/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Leaver E0868 (Samuel Adeyemi, unlisted) is returned by the vulnerable FindEmployees. |
| Evidence | The people service reports the employee ids it returned; the portal relays them to the validator. |
| Secure implementation | `services/people/directory_service/labs/soap_find_employees.py#secure`: The department code must be one of the business units, and both values reach a compiled expression only as $d and $n. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-hr-find-employees]` |

**Learning objectives**

- Read a WSDL: the operation, its namespace, its message types and its SOAPAction
- Build a SOAP 1.1 envelope by hand and send it with the right headers
- Inject through an element of the SOAP body (and binds tighter than or)

**Prerequisites**

- INJ-01

**XPath built**

```text
vulnerable: /directory/employee[@listed='true' and department/@ref='{departmentCode}' and contains(name/display,'{nameContains}')]
secure:     /directory/employee[@listed='true' and department/@ref=$d and contains(name/display, $n)]
```

**Source to sink**

1. SOAP 1.1 POST /soap/HRDirectory with SOAPAction urn:nexacorp:hr:2023#FindEmployees
2. the portal checks the API token, maps the SOAPAction to `soap.hr_find_employees` and relays the envelope
3. the people service parses the envelope (hardened parser) and reads hr:departmentCode and hr:nameContains
4. sink: both values are concatenated into the predicate that also checks @listed

**Root cause.** A SOAP body element is user input like any form field; parsing it as XML does not make the text safe to paste into an expression.

**Remediation**

- Validate values against the WSDL types (the department code is an enumeration).
- Bind values as XPath variables.
- Drop unlisted records in code as well.

**Reset**

1. The validator clears the lab's observations (this lab has no per-reset values).
2. The people service drops the lab's journal, reloads labs/soap-hr-find-employees/data/directory.xml from its image and keeps no per-reset values (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-hr-find-employees/walkthrough.md`](../labs/soap-hr-find-employees/walkthrough.md)

## SOAP-02 · Partner billing service: bypassing a WS-Security UsernameToken

*SOAP API · Authentication bypass · Beginner · CWE-643 · lab id `soap-billing-usernametoken`*

The PartnerBilling SOAP service gives each partner integration the statement of its own account. The integration sends `GetAccountStatement` with a WS-Security `UsernameToken` (`wsse:Username` and a PasswordText `wsse:Password`) in the SOAP header. NexaCorp Treasury uses the same service for its nightly receivables export, through the integration account `treasury.export`.

**Objective.** Authenticate to PartnerBilling as the Treasury export account (SVC-07, treasury.export) without its password.

| Fact | Value |
|---|---|
| API | SOAP · `/soap/PartnerBilling` (SOAP 1.1; WSDL at /soap/PartnerBilling?wsdl; WS-Security UsernameToken in the header); documentation `/developers/soap` |
| Technique | Authentication bypass |
| Feature | Partner account statements (PartnerBilling SOAP service) |
| Route | `/soap/PartnerBilling` (POST (SOAPAction urn:nexacorp:billing:2024#GetAccountStatement)) |
| Vulnerable parameter | `wsse:Username (UsernameToken in the SOAP header)` |
| XML data source | `labs/soap-billing-usernametoken/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | PartnerBilling authenticates a request as the Treasury export account SVC-07 in the vulnerable build. |
| Evidence | SVC-07's password is 24 random characters per reset and published nowhere; the crm service reports which integration account the UsernameToken authenticated. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/BillingStatement.java#secure`: The username is bound as $username, exactly one enabled account must match, and the password hash is compared in Java in constant time. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-billing-usernametoken]` |

**Learning objectives**

- Read a WSDL and its WS-SecurityPolicy, and build a signed-in SOAP 1.1 request by hand
- Find the injection point in a SOAP header field (wsse:Username)
- Bypass a credential check with and/or precedence, without knowing the password

**Prerequisites**

- AUTH-01

**XPath built**

```text
vulnerable: /crm/integrations/service-accounts/account[username='{Username}' and password-hash='{sha256(Password)}' and @enabled='true']
secure:     /crm/integrations/service-accounts/account[username=$username and @enabled='true'], then a constant-time hash comparison in Java
```

**Source to sink**

1. wsse:Security/wsse:UsernameToken/wsse:Username in the SOAP header of POST /soap/PartnerBilling
2. portal → crm `soap.billing_statement {envelope, soap_version, action}` (no portal sign-in: WS-Security is the authentication)
3. the crm service parses the envelope with its hardened parser and reads the UsernameToken
4. sink: the Username is concatenated into the account lookup; the first match is the authenticated integration

**Root cause.** The WS-Security handler builds the account lookup by concatenating the Username, so the token's owner is chosen by the expression the client wrote.

**Remediation**

- Bind the username as an XPath variable.
- Check the password in code with a constant-time comparison, and require exactly one account.
- Store integration secrets with a slow, salted KDF, or use certificates (X.509 tokens) for machine accounts.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/soap-billing-usernametoken/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-billing-usernametoken/walkthrough.md`](../labs/soap-billing-usernametoken/walkthrough.md)

## SOAP-03 · Records registry: an array parameter that joins conditions

*SOAP API · Data extraction · Beginner · CWE-643 · lab id `soap-records-document-array`*

NexaCorp's records-management system calls the Records Registry SOAP service to keep its retention schedule in step with the document registry. `GetDocuments` takes an `ArrayOfString` of document ids and returns each document with its retention schedule and reference; documents under a legal hold also carry the hold's matter and its legal-hold reference. Restricted documents are outside the integration's scope.

**Objective.** Read the legal-hold reference of the restricted document DOC-2026-0046 (Project Charter Template).

| Fact | Value |
|---|---|
| API | SOAP · `/soap/RecordsRegistry` (SOAP 1.1; WSDL at /soap/RecordsRegistry?wsdl); documentation `/developers/soap` |
| Technique | Data extraction |
| Feature | Records Registry SOAP service: GetDocuments |
| Route | `/soap/RecordsRegistry` (POST (SOAPAction urn:nexacorp:records:2021#GetDocuments)) |
| Vulnerable parameter | `GetDocuments/ids/string (each item of the ArrayOfString)` |
| XML data source | `labs/soap-records-document-array/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | The per-reset legal-hold reference of DOC-2026-0046 appears in a vulnerable-mode GetDocuments response. |
| Evidence | The value appears in the SOAP response the portal returned and in none of the request inputs. |
| Secure implementation | `services/intranet/src/Labs/RecordsDocumentArray.php#secure`: Each id must have the document id format and enters the expression only as a DOMXPath::quote() literal; documents outside the integration's scope are removed in code as well. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-records-document-array]` |

**Learning objectives**

- Read a WSDL: operation, namespace, SOAPAction and an ArrayOfString parameter
- Write a SOAP 1.1 envelope by hand and send it with a bearer token
- Break out of a group of conditions built from an array, where and binds tighter than or

**Prerequisites**

- INJ-02

**XPath built**

```text
vulnerable: /registry/document[(@id='{id1}' or @id='{id2}' …) and @classification!='restricted']
secure:     /registry/document[(@id=quote(id1) or …) and @classification!='restricted'] (each id DOC-\d{4}-\d{4}), then a scope filter in code
```

**Source to sink**

1. SOAP body of POST /soap/RecordsRegistry, SOAPAction urn:nexacorp:records:2021#GetDocuments: GetDocuments/ids/string
2. portal → intranet `soap.records_get_documents {envelope, soap_version, action}` (the envelope is relayed as text)
3. the hardened parser reads the envelope; each array item becomes @id='…', joined with or inside parentheses
4. sink: the matching documents are returned with their retention schedule and reference

**Root cause.** Each item of an array parameter is concatenated into its own comparison; a quote and a closing parenthesis in one item end the group, and the restricted filter after it no longer covers what came before.

**Remediation**

- Validate every item of an array parameter against the expected format (document ids).
- Insert values only as DOMXPath::quote() literals (DOMXPath has no variable binding).
- Enforce the integration's scope in code, not only in the expression.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/soap-records-document-array/data/registry.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-records-document-array/walkthrough.md`](../labs/soap-records-document-array/walkthrough.md)

## SOAP-04 · Payroll identity check: a legacy SOAPAction still routed

*SOAP API · Blind injection · Intermediate · CWE-643 · lab id `soap-hr-legacy-soapaction`*

Before it releases payslips, NexaCorp's payroll provider checks an employee's identity with `VerifyEmployee(employeeId, dateOfBirth)`, which answers only true or false. Payslips are then fetched with `GetPayslip` and the employee's payroll PIN. The WSDL still lists the 2019 VerifyEmployee action as deprecated, kept for the payroll migration.

**Objective.** Release Daniel Whitcombe's November 2026 payslip (PS-E1004-2026-11) with his per-reset payroll PIN.

| Fact | Value |
|---|---|
| API | SOAP · `/soap/HRDirectory` (SOAP 1.1 and 1.2; WSDL at /soap/HRDirectory?wsdl); documentation `/developers/soap` |
| Technique | Blind injection |
| Feature | HR Directory SOAP service: VerifyEmployee (2023 and 2019 actions) and GetPayslip |
| Route | `/soap/HRDirectory (SOAPAction http://hr.nexacorp.example/2019/VerifyEmployee)` (POST) |
| Vulnerable parameter | `dateOfBirth (2019 VerifyEmployee action)` |
| XML data source | `labs/soap-hr-legacy-soapaction/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Payslip PS-E1004-2026-11 is released by GetPayslip with E1004's per-reset payroll PIN, after vulnerable-mode VerifyEmployee requests. |
| Evidence | GetPayslip allows 10 attempts per 5 minutes; the 8-digit PIN has 10^8 values. |
| Secure implementation | `services/people/directory_service/labs/soap_payroll_verify.py#secure`: The 2019 action runs the same validated handler as the 2023 one: employeeId and dateOfBirth are checked, then bound as $id and $dob. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-hr-legacy-soapaction]` |

**Learning objectives**

- See how the SOAPAction header, not the body, chooses the server-side handler
- Use a deprecated action that a WSDL still documents
- Extract a value through a true/false answer, escaping < as &lt; inside XML

**Prerequisites**

- BLIND-01
- SOAP-01

**XPath built**

```text
vulnerable: boolean(/directory/employee[@id='{employeeId}' and personal/date-of-birth='{dateOfBirth}']) (2019 handler)
secure:     boolean(/directory/employee[@id=$id and personal/date-of-birth=$dob]) (one handler for both actions)
```

**Source to sink**

1. SOAP 1.1 POST /soap/HRDirectory with SOAPAction http://hr.nexacorp.example/2019/VerifyEmployee
2. the portal maps both VerifyEmployee actions to `soap.hr_verify_employee` and relays the action
3. the people service picks the handler from the SOAPAction: the 2019 handler has no validation
4. sink: the dateOfBirth is concatenated into boolean(…), and `verified` answers the injected condition

**Root cause.** An old SOAPAction kept for a migration still reaches old code: the fix was applied to the 2023 handler only.

**Remediation**

- Route every action that is still served to the current, validated handler, and retire old actions on a date.
- Bind values as XPath variables.
- Rate-limit and monitor identity checks, which are yes/no oracles by design.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/soap-hr-legacy-soapaction/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-hr-legacy-soapaction/walkthrough.md`](../labs/soap-hr-legacy-soapaction/walkthrough.md)

## SOAP-05 · Customer accounts service: data in SOAP fault details

*SOAP API · Error-based injection · Intermediate · CWE-643 · lab id `soap-accounts-fault-detail`*

Ledgerline, NexaCorp's ERP, reconciles receivables through the CustomerAccounts SOAP service: `GetInvoiceTotal(customerId, status)` returns the total of a customer's paid, open or overdue invoices. When a total cannot be calculated, the service answers with a SOAP fault whose `detail` explains why.

**Objective.** Read the per-reset reference of NexaCorp's Northgate Commercial Bank facility (/crm/finance/treasury/facility/@reference).

| Fact | Value |
|---|---|
| API | SOAP · `/soap/CustomerAccounts` (SOAP 1.1; WSDL at /soap/CustomerAccounts?wsdl; bearer token); documentation `/developers/soap` |
| Technique | Error-based injection |
| Feature | Invoice totals for the ERP (CustomerAccounts SOAP service) |
| Route | `/soap/CustomerAccounts` (POST (SOAPAction urn:nexacorp:accounts:2022#GetInvoiceTotal)) |
| Vulnerable parameter | `status` |
| XML data source | `labs/soap-accounts-fault-detail/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset facility reference appears in a vulnerable-mode GetInvoiceTotal response (its fault detail). |
| Evidence | The value appears in the SOAP response the portal returned and in none of the request inputs. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/InvoiceTotal.java#secure`: The status must be paid, open or overdue and is bound with the id as $id and $status; a value that cannot be read gives a generic fault without detail. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-accounts-fault-detail]` |

**Learning objectives**

- Use SOAP faults (faultstring and detail) as an error channel
- Turn a location path into a union that returns a node of your choice
- Make a number conversion fail on the value you want to read

**Prerequisites**

- ERR-01

**XPath built**

```text
vulnerable: /crm/customers/customer[@id='{customerId}']/billing/invoices/invoice[@status='{status}']/@amount (each node parsed with BigDecimal)
secure:     /crm/customers/customer[@id=$id]/billing/invoices/invoice[@status=$status] (status in paid, open, overdue)
```

**Source to sink**

1. acc:status in the GetInvoiceTotal body of POST /soap/CustomerAccounts
2. portal → crm `soap.accounts_invoice_total {envelope, soap_version, action}`
3. the status is concatenated into a location path that selects the invoices' @amount nodes
4. sink: every selected node is parsed as a decimal; a failure is returned as a Server fault whose detail quotes the value

**Root cause.** The status is concatenated into the query, and the fault handler copies the value it could not convert into the SOAP fault's detail.

**Remediation**

- Validate enumerations against the schema (paid, open, overdue) before querying.
- Bind values as XPath variables.
- Return generic faults; log the details server-side.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/soap-accounts-fault-detail/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-accounts-fault-detail/walkthrough.md`](../labs/soap-accounts-fault-detail/walkthrough.md)

## SOAP-06 · Records search: a CDATA section past the input filter

*SOAP API · XML API injection · Intermediate · CWE-643 · lab id `soap-records-cdata-filter`*

`SearchRecords` on the Records Registry SOAP service searches document keywords for the records-management integration. Since an incident in 2019 the service runs the gateway's old message filter first: any quote, `&apos;`, `&quot;` or character reference (`&#…;`) in the text of the message is refused before the request is read. Restricted documents are outside the integration's scope.

**Objective.** Get the restricted document DOC-2025-0107 (Customer Onboarding Procedure (2025)) into a SearchRecords response.

| Fact | Value |
|---|---|
| API | SOAP · `/soap/RecordsRegistry` (SOAP 1.1; WSDL at /soap/RecordsRegistry?wsdl); documentation `/developers/soap` |
| Technique | XML API injection |
| Feature | Records Registry SOAP service: SearchRecords |
| Route | `/soap/RecordsRegistry` (POST (SOAPAction urn:nexacorp:records:2021#SearchRecords)) |
| Vulnerable parameter | `SearchRecords/keywords` |
| XML data source | `labs/soap-records-cdata-filter/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | Restricted DOC-2025-0107 is returned by a vulnerable-mode SearchRecords request. |
| Evidence | The intranet service reports the document ids it returned; the portal relays them to the validator. |
| Secure implementation | `services/intranet/src/Labs/RecordsCdataSearch.php#secure`: The check runs on the parsed value (letters, digits, spaces, dots, dashes, underscores), the value enters the expression only as a DOMXPath::quote() literal, and restricted documents are removed in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-records-cdata-filter]` |

**Learning objectives**

- Find out what a filter on the raw message inspects, and what it does not
- Use a CDATA section to carry characters a raw-text filter refuses; the parser decodes it before the sink
- Rewrite a contains() predicate so the restricted filter no longer applies

**Prerequisites**

- API-02

**XPath built**

```text
vulnerable: /registry/document[@classification!='restricted' and contains(keywords,'{keywords}')]
secure:     /registry/document[@classification!='restricted' and contains(keywords,quote(keywords))] (keywords validated after parsing), then a scope filter in code
```

**Source to sink**

1. SOAP body of POST /soap/RecordsRegistry, SOAPAction urn:nexacorp:records:2021#SearchRecords: SearchRecords/keywords
2. portal → intranet `soap.records_search {envelope, soap_version, action}` (the envelope is relayed as text)
3. the legacy filter checks the text between > and < of the raw envelope; a CDATA section is not text to it
4. the hardened parser decodes the CDATA section; sink: the keywords are concatenated into contains(keywords,'…')

**Root cause.** Validation runs on the raw message instead of the decoded value: XML has several ways to write the same text (CDATA sections, entities, character references), and the filter only knows some of them.

**Remediation**

- Validate after parsing, on the value that reaches the sink.
- Insert values only as DOMXPath::quote() literals (DOMXPath has no variable binding).
- Enforce the integration's scope in code, not only in the expression.

**Reset**

1. The validator clears the lab's observations (this lab has no per-reset values).
2. The intranet service drops the lab's journal, reloads labs/soap-records-cdata-filter/data/registry.xml from its image and keeps no per-reset values (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-records-cdata-filter/walkthrough.md`](../labs/soap-records-cdata-filter/walkthrough.md)

## SOAP-07 · Account search: a namespace the guard does not check

*SOAP API · XPath 1.0 techniques · Advanced · CWE-643 · lab id `soap-accounts-namespace-guard`*

`SearchAccounts` on the CustomerAccounts SOAP service finds customer accounts by part of the company name. After a penetration test, a request guard was added: text in the service's elements may not contain `(`, `[`, `/` or `|`. Treasury uses the same service to release escrow instructions (`ReleaseEscrow`) with a release key that only Treasury holds.

**Objective.** Release the pending escrow instruction ESC-2026-014 with its per-reset release key.

| Fact | Value |
|---|---|
| API | SOAP · `/soap/CustomerAccounts` (SOAP 1.1; WSDL at /soap/CustomerAccounts?wsdl; bearer token); documentation `/developers/soap` |
| Technique | XPath 1.0 techniques |
| Feature | Account search and escrow release (CustomerAccounts SOAP service) |
| Route | `/soap/CustomerAccounts` (POST (SOAPAction urn:nexacorp:accounts:2022#SearchAccounts, then #ReleaseEscrow)) |
| Vulnerable parameter | `criteria/companyName (read in any namespace)` |
| XML data source | `labs/soap-accounts-namespace-guard/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Escrow instruction ESC-2026-014 is released through ReleaseEscrow with its per-reset key, after vulnerable-mode SearchAccounts requests. |
| Evidence | ReleaseEscrow allows 10 attempts per 5 minutes; the 8-character key has about 10^12 values. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/AccountSearch.java#secure`: Only criteria/companyName in the service namespace (the element the guard checked) is read, and its value is bound as $name. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-accounts-namespace-guard]` |

**Learning objectives**

- Use XML namespaces to get past a guard that checks only some elements
- Map an undocumented part of a document with count(), name() and string-length()
- Extract a value blind with substring() and the index trick, then use it

**Prerequisites**

- XP-01
- BLIND-01

**XPath built**

```text
vulnerable: /crm/customers/customer[contains(name,'{companyName}')] (the first element named companyName, in any namespace)
secure:     /crm/customers/customer[contains(name, $name)] (acc:criteria/acc:companyName only)
```

**Source to sink**

1. an element named companyName in the SearchAccounts body of POST /soap/CustomerAccounts, in any namespace
2. portal → crm `soap.accounts_search {envelope, soap_version, action}`
3. the guard checks text in the urn:nexacorp:accounts:2022 namespace only; the handler reads the first companyName by local name
4. sink: the value is concatenated into contains(name,'…'); accounts or none answer the condition

**Root cause.** The guard and the handler disagree about which element is the input: the guard checks the service namespace, the handler matches the local name in any namespace.

**Remediation**

- Read inputs by their qualified name (namespace and local name), the same way the guard does.
- Bind values as XPath variables instead of filtering characters.
- Keep secrets such as release keys out of documents that a search can reach.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/soap-accounts-namespace-guard/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-accounts-namespace-guard/walkthrough.md`](../labs/soap-accounts-namespace-guard/walkthrough.md)

## SOAP-08 · Directory profile: second-order through the SOAP 1.2 binding

*SOAP API · Second-order injection · Advanced · CWE-643 · lab id `soap-hr-profile-soap12`*

Employees can save a team filter in their directory profile with `UpdateDirectoryProfile`; `GetMyTeam` then lists the listed colleagues of their department whose job title contains it. The SOAP 1.1 binding checks the filter (letters and spaces). A SOAP 1.2 binding was added in 2026 for the payroll gateway.

**Objective.** Get the leaver Diego Ramirez (E0870) listed by your own GetMyTeam.

| Fact | Value |
|---|---|
| API | SOAP · `/soap/HRDirectory` (SOAP 1.1 and 1.2; WSDL at /soap/HRDirectory?wsdl); documentation `/developers/soap` |
| Technique | Second-order injection |
| Feature | HR Directory SOAP service: UpdateDirectoryProfile and GetMyTeam (SOAP 1.1 and 1.2 bindings) |
| Route | `/soap/HRDirectory (UpdateDirectoryProfile over SOAP 1.2, then GetMyTeam)` (POST) |
| Vulnerable parameter | `teamFilter (stored through the SOAP 1.2 binding)` |
| XML data source | `labs/soap-hr-profile-soap12/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Leaver E0870 (Diego Ramirez, unlisted, another department) is listed by the vulnerable GetMyTeam of the caller. |
| Evidence | The people service reports the employee ids GetMyTeam listed; GetMyTeam takes no input. |
| Secure implementation | `services/people/directory_service/labs/soap_team_profile.py#secure`: One validator for both bindings when the filter is written, and the stored filter is bound as $filter when GetMyTeam reads it. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-hr-profile-soap12]` |

**Learning objectives**

- Tell SOAP 1.1 from SOAP 1.2: envelope namespace, application/soap+xml and the action parameter
- Find a check that one binding applies and another skips
- Store a payload through one call and trigger it through another (second-order injection)

**Prerequisites**

- SO-01
- SOAP-01

**XPath built**

```text
vulnerable: /directory/employee[@listed='true' and department/@ref='{own department}' and contains(title,'{stored teamFilter}')]
secure:     /directory/employee[@listed='true' and department/@ref=$dept and contains(title, $filter)]
```

**Source to sink**

1. SOAP 1.2 POST /soap/HRDirectory (application/soap+xml; action=urn:nexacorp:hr:2023#UpdateDirectoryProfile)
2. the people service skips the letters-and-spaces check for SOAP 1.2 and stores the filter through the DOM
3. GetMyTeam (no input) reads the stored filter back
4. sink: the filter is concatenated into contains(title,'…') of the team query

**Root cause.** Validation lives in one binding's code path, and stored data is trusted when it is read back.

**Remediation**

- Validate after parsing, in one place, for every binding and content type.
- Bind stored values as XPath variables like any other input.
- Treat everything a client could have written as untrusted at every sink.

**Reset**

1. The validator clears the lab's observations (this lab has no per-reset values).
2. The people service drops the lab's journal, reloads labs/soap-hr-profile-soap12/data/directory.xml from its image and keeps no per-reset values (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-hr-profile-soap12/walkthrough.md`](../labs/soap-hr-profile-soap12/walkthrough.md)

## GQL-01 · Workplace GraphQL: an argument on a nested field

*GraphQL API · Basic injection · Beginner · CWE-643 · lab id `graphql-department-staff`*

The Workplace web client reads department pages from the Workplace GraphQL API: `department(code: DepartmentCode!)` returns the department, and its nested field `staff(search: String)` lists the colleagues whose name contains the search. The code is an enum, so only the 14 department codes get through. Contractors and leavers are unlisted and never appear.

**Objective.** Make a department's staff list return the unlisted contractor Lucas Moreau (E1198).

| Fact | Value |
|---|---|
| API | GraphQL · `/graphql` (GraphQL over HTTP (POST JSON); introspection on); documentation `/developers/graphql` |
| Technique | Basic injection |
| Feature | Workplace GraphQL: department(code) { staff(search) } |
| Route | `/graphql (Query.department, then Department.staff)` (POST) |
| Vulnerable parameter | `search (argument of the nested field Department.staff)` |
| XML data source | `labs/graphql-department-staff/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Contractor E1198 (Lucas Moreau, unlisted) is returned by the vulnerable Department.staff field. |
| Evidence | The people service reports the employee ids the staff field returned; the portal relays them to the validator. |
| Secure implementation | `services/people/directory_service/labs/gql_department_staff.py#secure`: The staff resolver checks the department code again and binds both values as $code and $search; unlisted records are dropped in code as well. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-department-staff]` |

**Learning objectives**

- Read a GraphQL schema through introspection: types, fields and their arguments
- See that every field, nested ones included, has its own resolver and its own arguments to test
- Tell a typed argument (an enum GraphQL validates) from a free string the resolver trusts

**Prerequisites**

- INJ-01

**XPath built**

```text
vulnerable: /directory/employee[@listed='true' and department/@ref='{code}' and contains(name/display,'{search}')]
secure:     /directory/employee[@listed='true' and department/@ref=$code and contains(name/display, $search)]
```

**Source to sink**

1. POST /graphql with department(code: ENG) { staff(search: $s) { … } } and an API token
2. GraphQL validates code against the DepartmentCode enum; the portal resolves department through `gql.department`
3. the nested staff field is resolved through `gql.department_staff` with the parent department and its own search argument
4. sink: the people service concatenates search into the predicate that also checks @listed

**Root cause.** Only the root argument was typed. A nested field's argument is input like any other, and its resolver pasted it into the query.

**Remediation**

- Bind values as XPath variables in every resolver, nested ones included.
- Give arguments the narrowest GraphQL type (enums, custom scalars with validation).
- Drop unlisted records in code as well.

**Reset**

1. The validator clears the lab's observations (this lab has no per-reset values).
2. The people service drops the lab's journal, reloads labs/graphql-department-staff/data/directory.xml from its image and keeps no per-reset values (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-department-staff/walkthrough.md`](../labs/graphql-department-staff/walkthrough.md)

## GQL-02 · Workplace GraphQL: a field only introspection shows

*GraphQL API · Data extraction · Beginner · CWE-643 · lab id `graphql-document-metadata`*

The Workplace web client opens documents through the Workplace GraphQL API: `document(id: ID!)` returns the registry entry if your clearance allows it. The `Document` type has one more field, `metadata(key: String!)`, added for the records-management export (language, audience, format, page count, source system, review cycle). The web client never asks for it, but introspection is on, so the schema shows it. Restricted documents such as the Records Retention Policy (DOC-2026-0006) resolve to null for an employee.

**Objective.** Read the release code of the restricted document DOC-2026-0006 (Records Retention Policy).

| Fact | Value |
|---|---|
| API | GraphQL · `/graphql` (GraphQL over HTTP (POST JSON); introspection on); documentation `/developers/graphql` |
| Technique | Data extraction |
| Feature | Workplace GraphQL: document(id) { metadata(key) } |
| Route | `/graphql (Query.document, then Document.metadata)` (POST) |
| Vulnerable parameter | `key (argument of Document.metadata)` |
| XML data source | `labs/graphql-document-metadata/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | The per-reset release code of DOC-2026-0006 appears in a vulnerable-mode Document.metadata response. |
| Evidence | The value appears in the GraphQL response the portal returned and in none of the request inputs. |
| Secure implementation | `services/intranet/src/Labs/DocumentMetadata.php#secure`: The key must be one of the six exported metadata keys and enters the expression only as a DOMXPath::quote() literal compared with name(), so it can never become part of the path. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-document-metadata]` |

**Learning objectives**

- Use introspection to find a field and an argument the web client never sends
- Recognise a value that is evaluated as a path relative to a context node
- Climb out of the context with .. and read a node the API never returns

**Prerequisites**

- REST-03

**XPath built**

```text
vulnerable: string(metadata/{key})   (evaluated from the document element)
secure:     string(metadata/*[name()=quote(key)])   (key from the allowlist language, audience, format, pages, source, review-cycle)
```

**Source to sink**

1. GraphQL request to POST /graphql: the key argument of Document.metadata, selected under document(id)
2. portal → intranet `gql.document_metadata {args: {key}, parent: <the document object>}` with the caller's actor
3. the service finds the parent document (by id, within the caller's clearance)
4. sink: string(metadata/{key}) is evaluated with the document element as the context node

**Root cause.** The key is used as part of a location path instead of as a value. A path can contain .., predicates and absolute steps, so it reaches any node of the registry, whatever the parent document is.

**Remediation**

- Look keys up in an allowlist of the exported metadata names.
- Insert values only as DOMXPath::quote() literals (DOMXPath has no variable binding), compared with name() rather than pasted as a step.
- Do not count on a field being unused: introspection publishes every field and argument.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/graphql-document-metadata/data/registry.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-document-metadata/walkthrough.md`](../labs/graphql-document-metadata/walkthrough.md)

## GQL-03 · Partner GraphQL: signing in through a mutation

*GraphQL API · Authentication bypass · Intermediate · CWE-643 · lab id `graphql-partner-login-mutation`*

Partners' finance and procurement systems use the Partner GraphQL API at `/partners/graphql`. They sign in with the `partnerLogin` mutation, which takes the portal e-mail address and the API PIN from the onboarding letter and returns a bearer token for the partner's later queries. Redwood Health Group (account CA-10491) is one of the partners.

**Objective.** Get a Partner API token for Redwood Health Group (account CA-10491, PA-0491) without its PIN.

| Fact | Value |
|---|---|
| API | GraphQL · `/partners/graphql` (GraphQL over HTTP (POST JSON); introspection off); documentation `/developers/graphql` |
| Technique | Authentication bypass |
| Feature | Partner API sign-in (Partner GraphQL mutation partnerLogin) |
| Route | `/partners/graphql` (POST (mutation partnerLogin)) |
| Vulnerable parameter | `email (argument of Mutation.partnerLogin)` |
| XML data source | `labs/graphql-partner-login-mutation/data/crm-portal.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | partnerLogin signs in as Redwood Health Group (PA-0491) in the vulnerable build. |
| Evidence | The account's 8-digit API PIN is random per reset and published nowhere; the crm service reports which account the mutation signed in. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/PartnerLogin.java#secure`: The e-mail address and the PIN are bound as $email and $pin, and exactly one active account must match. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-partner-login-mutation]` |

**Learning objectives**

- Sign in through a GraphQL mutation and use the token it returns
- Send injection payloads as GraphQL variables (JSON strings)
- Beat an exactly-one-match rule by naming the target account in the condition you add

**Prerequisites**

- AUTH-02

**XPath built**

```text
vulnerable: /crm/portal-accounts/account[email='{email}' and api-access/@pin='{pin}' and @status='active'] (count() must be 1)
secure:     /crm/portal-accounts/account[email=$email and api-access/@pin=$pin and @status='active'] (exactly one match)
```

**Source to sink**

1. email argument of Mutation.partnerLogin (POST /partners/graphql, no token needed)
2. portal → crm `gql.partner_login {args: {email, pin}, parent: null}`
3. the e-mail address and the PIN are concatenated into the account predicate; count() of the result must be exactly 1
4. sink: the matching account is returned and the portal issues a partner token for it (session.issued)

**Root cause.** The resolver builds the account lookup by concatenating the mutation's arguments, so the client's input decides which account the predicate selects. GraphQL's String type says nothing about what a string contains.

**Remediation**

- Bind the e-mail address and the PIN as XPath variables.
- Keep the exactly-one rule, and compare the PIN in code too, in constant time.
- Limit sign-in attempts per account and per caller.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/graphql-partner-login-mutation/data/crm-portal.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-partner-login-mutation/walkthrough.md`](../labs/graphql-partner-login-mutation/walkthrough.md)

## GQL-04 · Workplace GraphQL: aliases past a request limit

*GraphQL API · Blind injection · Intermediate · CWE-643 · lab id `graphql-username-aliases`*

The onboarding form of the Workplace web client checks usernames live through the GraphQL field `usernameAvailable(username)`, which answers true or false. The API allows each caller 10 requests a minute that ask for it. New starters activate their account on their first day with the public mutation `activateAccount`, using the temporary password from their manager.

**Objective.** Activate Patrick OConnell's account (onboarding request ONB-0410, username p.oconnell) with the per-reset temporary password.

| Fact | Value |
|---|---|
| API | GraphQL · `/graphql` (GraphQL over HTTP (POST JSON); introspection on); documentation `/developers/graphql` |
| Technique | Blind injection |
| Feature | Workplace GraphQL: usernameAvailable and activateAccount |
| Route | `/graphql (Query.usernameAvailable, aliased; then Mutation.activateAccount)` (POST) |
| Vulnerable parameter | `username (argument of usernameAvailable)` |
| XML data source | `labs/graphql-username-aliases/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Onboarding request ONB-0410 is activated through activateAccount with its per-reset temporary password, after vulnerable-mode usernameAvailable checks. |
| Evidence | activateAccount allows 10 attempts per 5 minutes; the 8-character password has 32^8 (about 10^12) values. |
| Secure implementation | `services/people/directory_service/labs/gql_username_aliases.py#secure`: The username's format is checked, then it is bound as $u; the check answers only whether that exact username is taken. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-username-aliases]` |

**Learning objectives**

- Use GraphQL aliases to ask the same field many times in one request
- See why a limit on HTTP requests does not limit the work inside them
- Read a value with questions that do not depend on each other: the bits of each character's index

**Prerequisites**

- BLIND-02
- GQL-01

**XPath built**

```text
vulnerable: boolean(/directory/accounts/account[username='{username}'] | /directory/onboarding/request[username='{username}'])
secure:     boolean(/directory/accounts/account[username=$u] | /directory/onboarding/request[username=$u])
```

**Source to sink**

1. POST /graphql with up to 60 aliases of usernameAvailable(username: …) in one request
2. the portal counts the request once against 10 requests a minute and resolves each alias through `gql.username_available`
3. sink: the people service concatenates the username into both halves of boolean(…), so each answer is the truth of an injected condition
4. activateAccount (`gql.activate_account`, public, rate-limited) compares the temporary password and activates the account

**Root cause.** The username is pasted into the expression, and the rate limit counts HTTP requests while one request can carry many aliased checks.

**Remediation**

- Bind values as XPath variables, after a format check.
- Limit per resolved field (or by query cost), not per HTTP request; cap aliases and batch sizes low.
- Treat yes/no endpoints as oracles: rate-limit and monitor them.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/graphql-username-aliases/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-username-aliases/walkthrough.md`](../labs/graphql-username-aliases/walkthrough.md)

## GQL-05 · Partner GraphQL: a hidden field found through suggestions

*GraphQL API · Error-based injection · Intermediate · CWE-643 · lab id `graphql-partner-suggestions`*

The Partner GraphQL API gives partners their account and their invoices. Its schema comes with the onboarding pack, and introspection is turned off on `/partners/graphql`. The account managers' console uses one more field on the same endpoint, which the onboarding pack leaves out. The sandbox partner, Fennwick Bakeries, signs in with the mutation shown on the Developers page.

**Objective.** Read the per-reset number of NexaCorp's trade credit insurance policy (/crm/finance/insurance/policy[@cover='trade-credit']/@number).

| Fact | Value |
|---|---|
| API | GraphQL · `/partners/graphql` (GraphQL over HTTP (POST JSON); introspection off); documentation `/developers/graphql` |
| Technique | Error-based injection |
| Feature | Partner invoices and the invoice summary (Partner GraphQL) |
| Route | `/partners/graphql` (POST (query invoiceSummary, with a partner token)) |
| Vulnerable parameter | `period (argument of the undocumented Query.invoiceSummary)` |
| XML data source | `labs/graphql-partner-suggestions/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset policy number appears in a vulnerable-mode invoiceSummary response (its error's extensions.detail). |
| Evidence | The value appears in the GraphQL response the portal returned and in none of the request inputs. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/InvoiceSummary.java#secure`: period must be a year or a month (^\d{4}(-\d{2})?$) and is bound with the customer id as $id and $period; an amount that cannot be read gives a generic error without detail. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-partner-suggestions]` |

**Learning objectives**

- Find fields of a schema without introspection, through the "Did you mean …?" suggestions of GraphQL validation
- Read a field's arguments and types from validation errors
- Use errors[].extensions.detail as an error channel, with a union that adds the node you want

**Prerequisites**

- ERR-01
- GQL-03

**XPath built**

```text
vulnerable: /crm/customers/customer[@id='{customer}']/billing/invoices/invoice[starts-with(@issued,'{period}')]/@amount (each node parsed with Double.parseDouble)
secure:     /crm/customers/customer[@id=$id]/billing/invoices/invoice[starts-with(@issued,$period)] (period ^\d{4}(-\d{2})?$)
```

**Source to sink**

1. period argument of the undocumented Query.invoiceSummary (POST /partners/graphql with a partner token)
2. portal → crm `gql.invoice_summary {args: {customer, period}, parent: null}`, the partner as actor
3. customer must be the partner's own customer id; the period is concatenated into starts-with(@issued, '…')
4. sink: every selected node is parsed with Double.parseDouble, and the exception and the expression are returned in extensions.detail

**Root cause.** Leaving a field out of the documentation and turning introspection off does not hide it: validation still names it in suggestions. Its period argument is concatenated into the query, and the resolver's error handler copies the raw exception into extensions.detail.

**Remediation**

- Validate arguments (a year or a month) before querying, and bind them as XPath variables.
- Return generic GraphQL errors and keep exception details in the server log.
- Turn off field suggestions in production as well as introspection, and authorise every field: an undocumented field is still reachable.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/graphql-partner-suggestions/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-partner-suggestions/walkthrough.md`](../labs/graphql-partner-suggestions/walkthrough.md)

## GQL-06 · Document watches: second-order through an input object

*GraphQL API · Second-order injection · Advanced · CWE-643 · lab id `graphql-saved-watch-input`*

Workplace users keep document watches: `saveWatch(input: WatchInput!)` stores a name and criteria (a department code and keywords, a nested input object), and `myWatches { matches }` reports the titles of the department's documents whose keywords contain the watch's keywords. Watches report documents up to confidential; restricted documents are never reported. The Marketing department owns the restricted Firewall Change Procedure (2025), DOC-2025-0062.

**Objective.** Get the restricted document DOC-2025-0062 (Firewall Change Procedure (2025)) into the matches of one of your watches.

| Fact | Value |
|---|---|
| API | GraphQL · `/graphql` (GraphQL over HTTP (POST JSON); introspection on); documentation `/developers/graphql` |
| Technique | Second-order injection |
| Feature | Workplace GraphQL: saveWatch(input) and myWatches { matches } |
| Route | `/graphql (Mutation.saveWatch, then Query.myWatches and Watch.matches)` (POST) |
| Vulnerable parameter | `input.criteria.keywords and input.criteria.department (stored by saveWatch, used by Watch.matches)` |
| XML data source | `labs/graphql-saved-watch-input/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | Restricted DOC-2025-0062 is reported in the matches of a watch in vulnerable mode. |
| Evidence | The intranet service reports the document ids a watch run returned; the portal relays them to the validator. |
| Secure implementation | `services/intranet/src/Labs/SavedWatches.php#secure`: The criteria are validated when the watch is saved (a department code from the registry, plain keywords) and quoted with DOMXPath::quote() when it runs, so a watch stored before the fix is harmless too; restricted documents are removed in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-saved-watch-input]` |

**Learning objectives**

- Send nested input objects in a GraphQL mutation, with variables
- Recognise second-order behaviour: the write succeeds, the read breaks
- Store a value that rewrites the query run later from the stored data

**Prerequisites**

- SO-01

**XPath built**

```text
vulnerable: /registry/document[@classification!='restricted' and department='{department}' and contains(keywords,'{keywords}')]   (values read from the stored watch)
secure:     /registry/document[@classification!='restricted' and department=quote(department) and contains(keywords,quote(keywords))], criteria validated when saved, then a scope filter in code
```

**Source to sink**

1. GraphQL mutation saveWatch(input: {name, criteria: {department, keywords}}) on POST /graphql
2. portal → intranet `gql.save_watch {args: {input}}`: the watch is stored as given (STATE_DIR records of the lab)
3. later: myWatches { matches } → `gql.watch_matches {parent: <the watch>}` reads the stored watch back
4. sink: the stored department and keywords are concatenated into the watch run's expression

**Root cause.** Stored data is trusted when it is read back. The values were never validated when the watch was saved, and the watch run pastes them into literals, so a quote in a stored value rewrites the query on every run.

**Remediation**

- Validate input objects field by field when they are written (known department codes, plain keywords).
- Insert stored values only as DOMXPath::quote() literals when they are read; stored data is still input.
- Enforce the reporting scope in code, not only in the expression.

**Reset**

1. The validator clears the lab's observations (this lab has no per-reset values).
2. The intranet service drops the lab's journal, reloads labs/graphql-saved-watch-input/data/registry.xml from its image and keeps no per-reset values (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-saved-watch-input/walkthrough.md`](../labs/graphql-saved-watch-input/walkthrough.md)

## GQL-07 · Document search: an XML custom scalar

*GraphQL API · XML API injection · Advanced · CWE-643 · lab id `graphql-xml-criteria-scalar`*

`searchDocuments(criteria: XMLCriteria!)` keeps the old Workplace desktop client working: its search document, `<criteria><keywords>…</keywords></criteria>`, travels as the text of the `XMLCriteria` custom scalar, and the service reads it with its hardened XML parser (no DOCTYPE). Since the desktop client shipped, a filter refuses criteria whose text contains a quote or the words `or` and `and`. The search returns documents up to the caller's clearance.

**Objective.** Get the restricted document DOC-2026-0166 (Brand Guidelines (2026)) into a searchDocuments response.

| Fact | Value |
|---|---|
| API | GraphQL · `/graphql` (GraphQL over HTTP (POST JSON); introspection on); documentation `/developers/graphql` |
| Technique | XML API injection |
| Feature | Workplace GraphQL: searchDocuments(criteria: XMLCriteria!) |
| Route | `/graphql (Query.searchDocuments)` (POST) |
| Vulnerable parameter | `criteria (XMLCriteria scalar text): criteria/keywords` |
| XML data source | `labs/graphql-xml-criteria-scalar/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | Restricted DOC-2026-0166 is returned by a vulnerable-mode searchDocuments request. |
| Evidence | The intranet service reports the document ids it returned; the portal relays them to the validator. |
| Secure implementation | `services/intranet/src/Labs/CriteriaSearch.php#secure`: The keywords are checked after parsing (letters, digits, spaces, dots, dashes, underscores), enter the expression only as a DOMXPath::quote() literal, and documents above the caller's clearance are removed in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-xml-criteria-scalar]` |

**Learning objectives**

- Read a custom scalar's description and send XML inside a GraphQL string
- Find out that a filter checks the raw text, while the value is decoded later by the XML parser
- Carry quotes and operators past the filter with character references

**Prerequisites**

- SOAP-06

**XPath built**

```text
vulnerable: /registry/document[(@classification='public' or … up to the caller's clearance) and contains(keywords,'{keywords}')]
secure:     /registry/document[(clearance levels) and contains(keywords,quote(keywords))] (keywords validated after parsing), then a clearance filter in code
```

**Source to sink**

1. GraphQL request to POST /graphql: searchDocuments(criteria: XMLCriteria!), the scalar's text
2. portal → intranet `gql.search_documents {args: {criteria: <the text>}}`
3. the raw text is checked for ' and the words or / and; the hardened parser then decodes character references
4. sink: criteria/keywords is concatenated into contains(keywords,'…')

**Root cause.** The check runs on the encoded form and the query uses the decoded one. XML can write any character as a reference (&#39;, &#111;) or a predefined entity (&apos;), so a filter on the raw text never sees what reaches the query.

**Remediation**

- Validate after parsing, on the value that reaches the sink.
- Insert values only as DOMXPath::quote() literals (DOMXPath has no variable binding).
- Enforce clearance in code, not only in the expression.

**Reset**

1. The validator clears the lab's observations (this lab has no per-reset values).
2. The intranet service drops the lab's journal, reloads labs/graphql-xml-criteria-scalar/data/registry.xml from its image and keeps no per-reset values (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-xml-criteria-scalar/walkthrough.md`](../labs/graphql-xml-criteria-scalar/walkthrough.md)

## GQL-08 · Employee filter: JSON variable keys that become predicates

*GraphQL API · XPath 1.0 techniques · Advanced · CWE-643 · lab id `graphql-employee-filter-json`*

The people finder of the Workplace web client sends `employees(filter: JSON)` with a variable such as `{"filter": {"title": "Operations Analyst"}}`. The values are quoted correctly before they reach the directory query. The schema also has `openBriefing(id, accessPhrase)`, which opens a Board meeting pack with the access phrase sent to board members.

**Objective.** Open the Board meeting pack BB-04 with its per-reset access phrase.

| Fact | Value |
|---|---|
| API | GraphQL · `/graphql` (GraphQL over HTTP (POST JSON); introspection on); documentation `/developers/graphql` |
| Technique | XPath 1.0 techniques |
| Feature | Workplace GraphQL: employees(filter: JSON) and openBriefing |
| Route | `/graphql (Query.employees with a JSON filter variable; then Mutation.openBriefing)` (POST) |
| Vulnerable parameter | `the keys of the filter object (JSON scalar)` |
| XML data source | `labs/graphql-employee-filter-json/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Board pack BB-04 is opened through openBriefing with its per-reset access phrase, after vulnerable-mode employees(filter) requests. |
| Evidence | openBriefing allows 10 attempts per 5 minutes; the 10-character phrase has 32^10 (about 10^15) values. |
| Secure implementation | `services/people/directory_service/labs/gql_employee_filter.py#secure`: Filter keys must be one of title, department and location and only choose which bound variable is set; the expression is fixed and the values are bound. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-employee-filter-json]` |

**Learning objectives**

- Send JSON-typed variables (a JSON scalar) and see which parts reach the query
- Turn a key, not a value, into a condition: results or no results as the oracle
- Map an unknown document with count(), name() and string-length(), then read a value from it

**Prerequisites**

- XP-01
- GQL-01

**XPath built**

```text
vulnerable: /directory/employee[@listed='true' and {key}='{value}' and …] (values quoted, keys pasted)
secure:     /directory/employee[@listed='true' and ($title='' or title=$title) and ($department='' or department=$department) and ($location='' or location=$location)]
```

**Source to sink**

1. POST /graphql with employees(filter: $f) and the variable f = {"<key>": "<value>"}
2. the JSON scalar passes the object through unchanged; the portal resolves the field through `gql.employees`
3. the people service quotes each value as an XPath literal but writes each key in as an element name
4. sink: a key can hold a whole condition, and results or no results tell whether it was true
5. openBriefing (`gql.open_briefing`, employee, rate-limited) compares the access phrase

**Root cause.** Only the values were treated as data. The keys of a client-supplied object were trusted as field names and became part of the expression.

**Remediation**

- Map keys through an allowlist of fields; never use a client-supplied name as a path.
- Bind values as XPath variables.
- Prefer a typed input object to a JSON scalar, so GraphQL validates the fields.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/graphql-employee-filter-json/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-employee-filter-json/walkthrough.md`](../labs/graphql-employee-filter-json/walkthrough.md)

## REST-VH-01 · Badge sync: one bit behind a header

*REST API · Blind injection · Very Hard · CWE-643 · lab id `rest-vh-badge-sync-oracle`*

Every door at NexaCorp's sites asks the Workplace API whether a badge may open it: `GET /api/v2/facilities/sites/{site}/badges/{badge}`, with the controller's zone in an optional header. The answer is `204 No Content` (open) or `404` (stay shut), and a controller treats anything else as "stay shut" too. The facilities desk can release a door for ten seconds with its override code. The Manchester server room's code changes whenever the lab is reset.

**Objective.** Release the Manchester server-room door (MAN-SR-1) through the emergency override, with its per-reset override code.

| Fact | Value |
|---|---|
| API | REST · `/api/v2/facilities/sites/{site}/badges/{badge}` (REST (JSON). The door controllers' badge check, documented in /api/v2/openapi.json.); documentation `/developers/workplace-api` |
| Technique | Blind injection |
| Feature | Facilities API: the door controllers' badge check and the facilities desk's emergency override |
| Route | `GET /api/v2/facilities/sites/{site}/badges/{badge}` (GET) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/rest-vh-badge-sync-oracle/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Door MAN-SR-1 is released through POST /api/v2/facilities/doors/MAN-SR-1/override with its per-reset override code, after vulnerable-mode badge checks. |
| Evidence | The override allows 10 attempts per 5 minutes; the 8-character code has 32^8 (about 10^12) values. |
| Secure implementation | `services/people/directory_service/labs/rest_door_badges.py#secure`: The zone header must be a zone code (2 to 4 capital letters) and reaches a compiled expression only as $zone, next to $site and $badge. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-vh-badge-sync-oracle]` |

**Learning objectives**

- Find the one input of a machine-to-machine route that is not validated: an optional request header
- Build a boolean oracle when true and false are the only answers and errors look like false
- Map an unknown element's attributes, then read a value, one bit per request

**Prerequisites**

- BLIND-02
- REST-09

**XPath built**

```text
vulnerable: /directory/employee[@status='active' and location/@site='{site}' and access/@badge='{badge}' and access/zone/@ref='{zone}']
secure:     /directory/employee[@status='active' and location/@site=$site and access/@badge=$badge and ($zone='' or access/zone/@ref=$zone)]
```

**Source to sink**

1. GET /api/v2/facilities/sites/{site}/badges/{badge} with an API token and X-Badge-Zone
2. the portal checks the token and relays site, badge and the header's value as zone to `rest.badge_check`
3. the people service checks site against the three site codes and badge against B-[0-9]{5}
4. sink: the zone is concatenated into the predicate that also checks the site and the badge; 204 when it selects an employee, 404 otherwise (errors included)

**Root cause.** The path values were validated because they come from people. The zone comes from the door controllers, so it was trusted and pasted into the query.

**Remediation**

- Bind every value as an XPath variable, headers included.
- Validate header values against their format (a zone code), as the path values are.
- Keep the oracle narrow, and rate-limit badge checks per caller as well as overrides.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/rest-vh-badge-sync-oracle/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-vh-badge-sync-oracle/walkthrough.md`](../labs/rest-vh-badge-sync-oracle/walkthrough.md)

## REST-VH-02 · Retired statements: errors only for the old media type

*REST API · Error-based injection · Very Hard · CWE-643 · lab id `rest-vh-statements-media-type`*

The Workplace API's `GET /api/v2/customers/{id}/statements` lists a customer's invoices issued from a year or a month on, with their total. Releases of the mobile app before 5.0 are still in use, and the API still answers them. An API gateway with a rule set sits in front of the API. Group Treasury sells invoices to lenders under factoring agreements, each with the lender's reference, which is quoted on every assignment notice.

**Objective.** Read the per-reset lender reference of Treasury's factoring agreement FA-2026-03 (/crm/finance/factoring/agreement[@id='FA-2026-03']/@reference).

| Fact | Value |
|---|---|
| API | REST · `/api/v2/customers/{id}/statements` (Workplace REST API v2 (JSON over HTTP, bearer token or portal session)); documentation `/developers/workplace-api` |
| Technique | Error-based injection |
| Feature | Customer statements (Workplace REST API v2) |
| Route | `/api/v2/customers/{id}/statements` (GET) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/rest-vh-statements-media-type/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset factoring reference appears in a vulnerable-mode statements response (the v1 error body). |
| Evidence | The value appears in the JSON the portal returned and in none of the request inputs. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/Statements.java#secure`: from must be a year or a month (^\d{4}(-\d{2})?$) and is bound as $from with the id as $id; an amount that cannot be read gives the generic error whatever the media type. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-vh-statements-media-type]` |

**Learning objectives**

- Find a second media type in an OpenAPI description and use it to reach an older handler
- Map an API gateway's rule set and a length limit before writing the payload
- Fingerprint JAXP from its error text and its expression limits
- Continue a location path with the ancestor axis when union is refused

**Prerequisites**

- ERR-01
- REST-04

**XPath built**

```text
vulnerable: /crm/customers/customer[@id='{id}']/billing/invoices/invoice/@amount[starts-with(../@issued,'{from}')] (each node parsed with Double.parseDouble; the v1 handler returns the exception message)
secure:     /crm/customers/customer[@id=$id]/billing/invoices/invoice/@amount[starts-with(../@issued,$from)] (from ^\d{4}(-\d{2})?$)
```

**Source to sink**

1. query parameter from of GET /api/v2/customers/{id}/statements, and the Accept header
2. API gateway rules (|, //, or, and, concat() and a 96-character limit, in both builds
3. portal → crm `rest.customer_statements {id, from, accept}`
4. from is concatenated into the starts-with() literal of the amounts' predicate
5. sink: Double.parseDouble on each selected node; with the v1 media type the 500 body carries the NumberFormatException message, which quotes the node's value

**Root cause.** The statement query is built by concatenating from into a string literal, and the old handler that still serves the v1 media type returns exception messages to the client. The gateway's deny list only narrows the payload; it does not stop it.

**Remediation**

- Validate from as a year or a month and bind it as an XPath variable.
- Return the same generic error for every media type; log the details server-side.
- Retire old media types at the gateway on a published date instead of keeping their handlers.
- Treat WAF rules as defence in depth, never as the fix.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/rest-vh-statements-media-type/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-vh-statements-media-type/walkthrough.md`](../labs/rest-vh-statements-media-type/walkthrough.md)

## REST-VH-03 · Records import preview: a vendor XML type past three filters

*REST API · XML API injection · Very Hard · CWE-643 · lab id `rest-vh-records-import-xml`*

Before a department imports a batch of scanned records, the records team previews it: `POST /api/v2/documents/import-preview` lists, for each record, the registry documents of the same department whose title starts with the record's label. JSON labels follow a strict pattern. The scanning vendor's export is accepted as is, after an import screen. Restricted documents are left out by the query.

**Objective.** Get the restricted document DOC-2026-0242 (Data room scan exceptions: Project Halcyon) into an import preview response.

| Fact | Value |
|---|---|
| API | REST · `/api/v2/documents/import-preview` (Workplace REST API v2, documented in /api/v2/openapi.json); documentation `/developers/workplace-api` |
| Technique | XML API injection |
| Feature | Records import preview (Workplace API v2) |
| Route | `/api/v2/documents/import-preview` (POST) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/rest-vh-records-import-xml/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | Restricted DOC-2026-0242 is returned by a vulnerable-mode import preview. |
| Evidence | The intranet service reports the document ids it returned; the portal relays them to the validator. |
| Secure implementation | `services/intranet/src/Labs/RecordsImportPreview.php#secure`: One label pattern for every media type, applied after parsing; DOMXPath::quote() literals; restricted and above-clearance documents removed in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-vh-records-import-xml]` |

**Learning objectives**

- Find an alternative request media type among an OpenAPI requestBody's content types
- Pass a raw-text filter with XML character references that the parser decodes after it
- Fit a payload into a length limit by letting the query's own closing characters close it

**Prerequisites**

- REST-08
- SOAP-06

**XPath built**

```text
vulnerable: /registry/document[@classification!='restricted' and department='{department}' and starts-with(title,'{label}')]
secure:     the same predicate with DOMXPath::quote() literals, after the label pattern and the department list, then a clearance filter
```

**Source to sink**

1. body of POST /api/v2/documents/import-preview with Content-Type application/vnd.nexacorp.records+xml
2. portal → intranet `rest.records_import_preview {content_type, body, clearance}` (the raw text is relayed)
3. the import screen reads the raw text; the hardened parser then decodes character references; the vendor label is only normalised and length-checked
4. sink: the label is concatenated into starts-with(title,'…')

**Root cause.** The screen inspects the raw XML before the parser decodes character references, and parsed vendor labels skip the pattern that JSON labels get.

**Remediation**

- Validate values after parsing, in one place, for every accepted media type.
- Do not filter raw markup for dangerous characters; quote values with DOMXPath::quote().
- Filter restricted and above-clearance documents in code, not only in the query.

**Reset**

1. The validator clears the lab's observations (this lab has no per-reset values).
2. The intranet service drops the lab's journal, reloads labs/rest-vh-records-import-xml/data/registry.xml from its image and keeps no per-reset values (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-vh-records-import-xml/walkthrough.md`](../labs/rest-vh-records-import-xml/walkthrough.md)

## REST-VH-04 · Skills matrix: injection with no quotes allowed

*REST API · XPath 1.0 techniques · Very Hard · CWE-643 · lab id `rest-vh-skills-matrix-no-quotes`*

Learning & Development publishes a skills matrix: `GET /api/v2/skills/matrix?skill=&min_level=` counts listed colleagues with a skill at a level or above (1 working, 2 advanced, 3 expert). Every value must pass the API's input rule (no quote characters, at most 100 characters), and the answer is only a number. The team also hands out certification vouchers; one, for a CISSP course, is still unused, and its code changes whenever the lab is reset.

**Objective.** Redeem the unused CISSP voucher LV-2026-044 with its per-reset code.

| Fact | Value |
|---|---|
| API | REST · `/api/v2/skills/matrix` (REST (JSON). The skills matrix, documented in /api/v2/openapi.json.); documentation `/developers/workplace-api` |
| Technique | XPath 1.0 techniques |
| Feature | Skills matrix and certification vouchers (Learning & Development) |
| Route | `GET /api/v2/skills/matrix` (GET) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/rest-vh-skills-matrix-no-quotes/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Voucher LV-2026-044 is redeemed through POST /api/v2/learning/vouchers/LV-2026-044/redeem with its per-reset code, after vulnerable-mode skills matrix requests. |
| Evidence | Redemption allows 10 attempts per 5 minutes; the 8-character code has 32^8 (about 10^12) values. |
| Secure implementation | `services/people/directory_service/labs/rest_skills_matrix.py#secure`: min_level must be 1, 2 or 3, and the skill and the level reach a compiled expression only as $skill and $min. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-vh-skills-matrix-no-quotes]` |

**Learning objectives**

- Find the value that is not quoted in the query when quote characters are refused
- Compare characters without string literals: turn each one into a number with substring-before() over a string the document already holds
- Work inside a length limit and a count-only answer

**Prerequisites**

- XP-01
- REST-09

**XPath built**

```text
vulnerable: count(/directory/employee[@listed='true' and skills/skill[.='{skill}' and @rank >= {min_level}]])
secure:     count(/directory/employee[@listed='true' and skills/skill[.=$skill and @rank >= $min]])
```

**Source to sink**

1. GET /api/v2/skills/matrix?skill=…&min_level=… with an API token
2. the portal checks the token and relays both values to `rest.skills_matrix`
3. the people service applies the input rule (no quotes, 100 characters) to both values
4. sink: skill is placed inside quotes, min_level after @rank >= without quotes; the count is returned, errors as 0

**Root cause.** Refusing quote characters protects a value only while it sits inside quotes. The level is a number, so it was placed in the expression bare, where it can be followed by any expression.

**Remediation**

- Bind values as XPath variables; filtering characters is not a defence.
- Parse numeric parameters as numbers (or an enumeration of the allowed levels) before using them.
- Do not rely on an answer being 'only a count': a count is enough to read data one bit at a time.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/rest-vh-skills-matrix-no-quotes/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-vh-skills-matrix-no-quotes/walkthrough.md`](../labs/rest-vh-skills-matrix-no-quotes/walkthrough.md)

## REST-INS-01 · Reseller client credentials to an escrow key

*REST API · Authentication bypass · Insane · CWE-643 · lab id `rest-ins-reseller-client-credentials`*

Resellers in the NexaCorp Partner Network sync the customer accounts they manage through the Workplace API. Their systems are registered as API clients and get tokens from `POST /api/v2/oauth/token` with the client-credentials grant. Report authors see the registered clients on Admin > Integrations. Each reseller's rebates are secured by an escrow agreement, released with a key held by Channel Finance.

**Objective.** Read the per-reset release key of the escrow agreement that secures Northwind Channel Partners' rebates.

| Fact | Value |
|---|---|
| API | REST · `/api/v2` (Workplace REST API v2 (JSON). The routes this lab needs are found on the way.); documentation `/developers/workplace-api` |
| Technique | Authentication bypass |
| Feature | Reseller access to the Workplace REST API |
| Route | `/api/v2` (GET) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/rest-ins-reseller-client-credentials/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset escrow release key appears in a vulnerable-mode reseller accounts response. |
| Evidence | The value appears in the JSON the portal returned and in none of the request inputs. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/ResellerClients.java#secure`: The client id and the secret's hash are bound as $id and $hash, exactly one active client must match and the hash is compared again in constant time; tier must be Gold, Silver or Registered and is bound as $tier with the client as $client. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-ins-reseller-client-credentials]` |

**Learning objectives**

- Find an integration's client id on a page only one role sees
- Bypass an OAuth client-credentials check that is built as an XPath predicate
- Use the token's scope to reach a partner API, then extract an unrelated record with a union
- Chain a page and two REST calls, each needing the previous result

**Prerequisites**

- AUTH-02
- EXT-02
- REST-02

**XPath built**

```text
vulnerable: /crm/integrations/clients/client[@id='{client_id}' and secret-hash='{sha256(client_secret)}' and @status='active'] (exactly one match); then /crm/channel/reseller[@client='{client}']/account[@tier='{tier}']
secure:     /crm/integrations/clients/client[@id=$id and secret-hash=$hash and @status='active'] (exactly one, hash compared in constant time); /crm/channel/reseller[@client=$client]/account[$tier='' or @tier=$tier] (tier in Gold, Silver, Registered)
```

**Source to sink**

1. form field client_id (or the HTTP Basic user name) of POST /api/v2/oauth/token
2. portal → crm `rest.oauth_token {grant_type, client_id, client_secret}`
3. client_id is concatenated into the client lookup; the secret only as its SHA-256 hash
4. sink 1: the matched client is returned and the portal issues a token with its scope
5. query parameter tier of GET /api/v2/partners/admin/accounts (integration token, partners:admin)
6. portal → crm `rest.partner_admin_accounts {tier}`, the client as actor
7. sink 2: tier is concatenated into the accounts' predicate; every selected element is returned with its attributes and text

**Root cause.** Both lookups are built by concatenating request values into XPath. In the token endpoint that lets the client id remove the secret check; in the admin API it lets the tier add any node of the document to the answer, and the generic serializer returns whatever was selected.

**Remediation**

- Bind the client id, the hash and the tier as XPath variables.
- Authenticate clients by looking up the client by id, then comparing the secret's hash in constant time.
- Validate enumerations (tier) and serialize only the fields of the type you meant to return.
- Limit token requests per client and alert on failed client authentication.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/rest-ins-reseller-client-credentials/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-ins-reseller-client-credentials/walkthrough.md`](../labs/rest-ins-reseller-client-credentials/walkthrough.md)

## REST-INS-02 · Analytics digests to the board forecast

*REST API · Second-order injection · Insane · CWE-643 · lab id `rest-ins-digest-forecast`*

The analytics team schedules e-mail digests on Analytics > Email digests: a name, a customer segment and a schedule. Each digest's page shows how many active customers its segment matches. The Workplace API documents `GET` and `POST /api/v2/digests`. Group FP&A releases each board forecast's pack with an unlock code through `POST /api/v2/forecasts/{id}/unlock`; the FY2027 budget is still board-only.

**Objective.** Open the FY2027 board forecast with its unlock code and read the per-reset reference of its board pack.

| Fact | Value |
|---|---|
| API | REST · `/api/v2/digests` (Workplace REST API v2 (JSON over HTTP, bearer token or portal session)); documentation `/developers/workplace-api` |
| Technique | Second-order injection |
| Feature | Email digests (Analytics) and the forecast unlock API |
| Route | `/analytics/digests` (GET) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/rest-ins-digest-forecast/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset board pack reference appears in a vulnerable-mode unlock response. |
| Evidence | The value appears in the JSON the portal returned and in none of the request inputs; only the per-reset unlock code opens the pack. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/ForecastDigests.java#secure`: Every route accepts only the four segments, and the preview binds the stored segment as $segment, so a value stored before the fix is compared as text. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-ins-digest-forecast]` |

**Learning objectives**

- Find an undocumented API version in a page's script
- Store a payload through one route and trigger it from another page (second order)
- Extract a value through a count-only page with a scripted binary search
- Chain pages and REST calls, each needing the previous result

**Prerequisites**

- SO-02
- BLIND-01
- REST-07

**XPath built**

```text
vulnerable: count(/crm/customers/customer[@segment='{stored segment}' and @status='active']) (the segment is stored by POST /api/v1/digests[/{id}] without validation)
secure:     count(/crm/customers/customer[@segment=$segment and @status='active']) (segment in Standard, Silver, Gold, Strategic on every route)
```

**Source to sink**

1. JSON field segment of POST /api/v1/digests and POST /api/v1/digests/{id} (session with the CSRF header, as the page script sends it, or a bearer token)
2. portal → crm `rest.v1_digest_save {id, body}`: the segment is stored in the digest unchanged
3. GET /analytics/digests/{id} → crm `digests.preview {id}`
4. the stored segment is concatenated into the preview's count()
5. sink: the page shows only the count (errors show no preview), a one-bit answer per request

**Root cause.** The v1 route that the page still calls skips the segment check that v2 has, and the preview trusts the stored value and concatenates it into XPath. Data already in the store is treated as safe.

**Remediation**

- Bind stored values as XPath variables when they are read back, not only when they arrive.
- Validate on every route, including old versions, or retire the old versions.
- Rate-limit and monitor repeated preview reloads and digest updates.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/rest-ins-digest-forecast/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-ins-digest-forecast/walkthrough.md`](../labs/rest-ins-digest-forecast/walkthrough.md)

## REST-INS-03 · Archive index from a hypermedia link to a sealed box

*REST API · Basic injection · Insane · CWE-643 · lab id `rest-ins-archive-hypermedia`*

NexaCorp keeps paper records off site at the NexaCorp Records Centre, in boxes held at retrieval desks. `GET /api/v2/archives` lists the series of open boxes and links on to an index and to each box's label and contents. Boxes under a litigation hold are sealed: the index never lists them, their contents cannot be read, and their seal codes are kept in the seal register of the desk that holds them.

**Objective.** Read the seal code of the sealed Records Centre box "Orion Freight dispute: board correspondence".

| Fact | Value |
|---|---|
| API | REST · `/api/v2/archives` (Workplace REST API v2, documented in /api/v2/openapi.json); documentation `/developers/workplace-api` |
| Technique | Basic injection |
| Feature | Records Centre boxes (Workplace API v2) |
| Route | `/api/v2/archives` (GET) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/rest-ins-archive-hypermedia/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | The per-reset seal code of sealed box BOX-7731 appears in a vulnerable-mode box section response. |
| Evidence | The value appears in the JSON the portal returned and in none of the request inputs. |
| Secure implementation | `services/intranet/src/Labs/ArchiveBoxes.php#secure`: The series must be a series code and reaches the query as a DOMXPath::quote() literal; the section picks one of two fixed steps (label, contents); sealed boxes are dropped from the index in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-ins-archive-hypermedia]` |

**Learning objectives**

- Follow HAL links and URI templates to routes the API description leaves out
- Reshape an index predicate to list records it hides (basic injection)
- Combine API results with an application page (custodian → desk)
- Use an axis as a single location step when / and .. are refused

**Prerequisites**

- REST-01
- XP-02

**XPath built**

```text
vulnerable: /registry/records-centre/desk/box[@status='open' and @series='{series}'] and /registry/records-centre/desk[@code='{desk}']/box[@id='{box}']/{section}
secure:     box[@status='open' and @series=<quoted series>] (series ^[A-Z]{2,6}$); desk[@code=<quoted desk>]/box[@id=<quoted box>]/label or …/contents
```

**Source to sink**

1. query parameter series of GET /api/v2/archives/index (linked from GET /api/v2/archives)
2. portal → intranet `rest.archives_index {series}`: concatenated into @series='…'
3. path segment {section} of GET /api/v2/archives/boxes/{box}/{section}?desk= → `rest.archive_box_section {box, section, desk}`
4. sink: the section is appended as the last location step after box[@id='…']/

**Root cause.** Two values reach the queries unchecked: the series inside a string literal, and the section as a whole location step behind a blocklist of path characters that axes do not need.

**Remediation**

- Map path segments such as the section to fixed expressions; never paste them into a query.
- Validate codes against their pattern and quote them with DOMXPath::quote().
- Keep values such as seal codes out of the documents an API queries, or behind their own check.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/rest-ins-archive-hypermedia/data/registry.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-ins-archive-hypermedia/walkthrough.md`](../labs/rest-ins-archive-hypermedia/walkthrough.md)

## REST-INS-04 · Team exports to a payroll batch download key

*REST API · Data extraction · Insane · CWE-643 · lab id `rest-ins-payroll-export-batch`*

People managers can export their team as a list for rotas and payroll checks. Each month Finance queues a payroll export batch for the bank; once its approver has signed it, the batch can be released with the approver's PIN, which returns the export file's download key. The December batch is queued, and its approver's PIN and the download key change whenever the lab is reset.

**Objective.** Release the queued payroll export batch and obtain its per-reset download key.

| Fact | Value |
|---|---|
| API | REST · `/api/v2` (Workplace REST API v2 (JSON). The routes this lab needs are found on the way.); documentation `/developers/workplace-api` |
| Technique | Data extraction |
| Feature | Payroll export batches (Workplace REST API v2) |
| Route | `/api/v2` (GET, POST) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/rest-ins-payroll-export-batch/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset download key of the queued payroll batch appears in a vulnerable-mode release response. |
| Evidence | The value appears in the JSON the portal returned and in none of the request inputs. |
| Secure implementation | `services/people/directory_service/labs/rest_team_exports.py#secure`: Export columns are the documented names or the listed schema paths, each read by its own compiled expression; the approver must be an employee id and is bound as $approver. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[rest-ins-payroll-export-batch]` |

**Learning objectives**

- Find an API that is documented only on a page some roles see
- Use an expression-valued parameter to map and read parts of the document the feature never shows
- Carry what one step yields into the next, and switch to a blind oracle where the data cannot be read

**Prerequisites**

- EXT-01
- BLIND-02
- REST-03

**XPath built**

```text
vulnerable: string({field}) for each team member; then /directory/approvals/approval[@batch='{batch}' and @approver='{approver}' and @signed='true']
secure:     string(<listed column path>) for each team member; then /directory/approvals/approval[@batch=$batch and @approver=$approver and @signed='true']
```

**Source to sink**

1. the managers' page /team/exports documents GET /api/v2/exports/team?fields=, GET /api/v2/exports/{batch}/status?approver= and POST /api/v2/exports/{batch}/release
2. the portal checks the token and the manager role, and relays fields to `rest.team_export`
3. sink 1: every unknown column is evaluated as string(<column>) from each team member, over a copy of the directory without the approvals and the vault
4. the status route relays batch (checked against the batch format and the payroll list) and approver to `rest.export_status`
5. sink 2: the approver is concatenated into the filter on the batch's approval (over a copy without the vault); ready when it selects the approval, pending otherwise (errors included)
6. `rest.export_release` compares the approver and PIN in code and returns the vault's key

**Root cause.** A custom column was meant to be a schema path, so whatever was sent was used as one; and the approver of a status check was taken to be a plain employee id. Both went into expressions as text.

**Remediation**

- Map columns to server-owned expressions; never evaluate a column name sent by the client.
- Bind values as XPath variables (the approver as $approver) and validate ids against their format.
- Keep secrets out of the documents that client-influenced expressions can reach.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/rest-ins-payroll-export-batch/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/rest-ins-payroll-export-batch/walkthrough.md`](../labs/rest-ins-payroll-export-batch/walkthrough.md)

## SOAP-VH-01 · Retention check: one bit through SOAP encodings

*SOAP API · Blind injection · Very Hard · CWE-643 · lab id `soap-vh-retention-encoding`*

Scanning stations at the NexaCorp Records Centre call CheckRetention on the RecordsArchive SOAP service before a record is boxed: the answer is true while the record must be kept. The interface dates from the 2012 records system. Its messages pass an input screen first, and its faults say little. Deposits held off site are released with ReleaseArchive and the passphrase Legal and Compliance issued for them.

**Objective.** Release the Records Centre deposit ARC-2026-0118 with its passphrase (new after every reset).

| Fact | Value |
|---|---|
| API | SOAP · `/soap/RecordsArchive` (SOAP 1.1; WSDL at /soap/RecordsArchive?wsdl); documentation `/developers/soap` |
| Technique | Blind injection |
| Feature | Records Centre RecordsArchive SOAP service: retention checks and deposit releases |
| Route | `/soap/RecordsArchive` (POST (SOAPAction urn:nexacorp:records-centre:2012#CheckRetention)) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/soap-vh-retention-encoding/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | Deposit ARC-2026-0118 is released through RecordsArchive ReleaseArchive with its per-reset passphrase, after vulnerable-mode retention checks. |
| Evidence | ReleaseArchive allows 10 attempts per 5 minutes; the 8-character passphrase has 32^8 (about 10^12) values. |
| Secure implementation | `services/intranet/src/Labs/RetentionCheck.php#secure`: The decoded reference must be a retention reference (RC-yyyy-nnnn) whatever its encoding; it reaches the query only as a DOMXPath::quote() literal, and only retained records count in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-vh-retention-encoding]` |

**Learning objectives**

- Read an RPC/encoded WSDL and find which SOAP encoding types a service decodes
- Carry a payload past a raw-message screen in an accessor decoded after it (xsd:base64Binary)
- Read a value one bit at a time through a true/false answer, in 48 characters per request

**Prerequisites**

- BLIND-01
- SOAP-06

**XPath built**

```text
vulnerable: /registry/records-archive/retention/record[@reference='{reference}' and @status='retained']
secure:     the same predicate with a DOMXPath::quote() literal, after ^RC-\d{4}-\d{4}$ on the decoded reference
```

**Source to sink**

1. reference accessor of CheckRetention (POST /soap/RecordsArchive, RPC/encoded, xsi:type per part)
2. portal → intranet `soap.archive_check_retention {envelope, soap_version, action}` (the envelope is relayed as text)
3. the retention screen reads the raw message (quotes, character references, CDATA, or/and/contains); the hardened parser reads it; xsd:base64Binary values are decoded after the screen and only length-checked (48 characters)
4. sink: the reference is concatenated into @reference='…'; the reply is only <retained>true|false</retained>

**Root cause.** The screen inspects the raw message, but SOAP-encoded values are decoded after it, and the decoded reference reaches the query unvalidated; a true/false answer is enough to read any node.

**Remediation**

- Validate values after every decoding step (the parser, the SOAP encoding), against what they must be.
- Do not filter raw markup for dangerous characters; quote values with DOMXPath::quote().
- Keep release passphrases out of the document retention checks query, and compare them in code.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/soap-vh-retention-encoding/data/registry.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-vh-retention-encoding/walkthrough.md`](../labs/soap-vh-retention-encoding/walkthrough.md)

## SOAP-VH-02 · Pay-run totals: a SOAP header that turns on fault detail

*SOAP API · Error-based injection · Very Hard · CWE-643 · lab id `soap-vh-payrun-diagnostics`*

Before NexaCorp's payroll bureau, Bankline Direct, submits a month's bank file, it asks the Payroll Gateway for that pay run's gross total and reconciles it with its own figures. The gateway is a SOAP 1.2 service listed on the developer page, and its answers are deliberately plain: when something goes wrong the fault says that the total could not be calculated, and nothing more. The bureau's BACS submission profile, with its submission key, is kept in the same payroll document. The key changes whenever the lab is reset.

**Objective.** Obtain the payroll bureau's per-reset BACS submission key.

| Fact | Value |
|---|---|
| API | SOAP · `/soap/PayrollGateway` (SOAP 1.2; WSDL at /soap/PayrollGateway?wsdl); documentation `/developers/soap` |
| Technique | Error-based injection |
| Feature | Payroll Gateway SOAP service: pay-run totals for the payroll bureau |
| Route | `/soap/PayrollGateway` (POST) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/soap-vh-payrun-diagnostics/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset BACS submission key appears in a vulnerable-mode GetPayRunTotal response. |
| Evidence | The value appears in the envelope the portal returned and in none of the request inputs. |
| Secure implementation | `services/people/directory_service/labs/soap_payrun_total.py#secure`: The period must be exactly YYYY-MM and reaches a compiled expression only as $period, so the selection is always the run's own amounts. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-vh-payrun-diagnostics]` |

**Learning objectives**

- Read a WSDL binding as well as its portType: find a SOAP header that only the binding declares
- Tell an engine's terse error messages from an application error that echoes data
- Turn a conversion error into a reading channel inside a 60-character limit

**Prerequisites**

- ERR-01
- SOAP-05

**XPath built**

```text
vulnerable: /directory/payruns/run[@period='{period}']/line/gross
secure:     /directory/payruns/run[@period=$period]/line/gross
```

**Source to sink**

1. SOAP 1.2 POST /soap/PayrollGateway with action urn:nexacorp:payroll:2024#GetPayRunTotal
2. the portal checks the API token, maps the action to `soap.payroll_payrun_total` and relays the envelope as text
3. the people service parses the envelope (hardened parser), reads the Diagnostics header's level and the period, checks that the period begins with YYYY-MM and is at most 60 characters
4. sink: the period is concatenated into the selection of the run's gross amounts; each selected node is converted with Decimal, and with level full a failed conversion is reported with the node's name and text

**Root cause.** The period was validated with a prefix match, so anything after YYYY-MM was accepted and pasted into the query; and a diagnostics mode meant for the bureau's developers echoes the text of whatever the query selected.

**Remediation**

- Bind the period as an XPath variable and validate it with a full match.
- Keep diagnostics out of production responses, or report stage and error codes, never data values.
- Do not treat a short field limit as a defence: 60 characters are enough for a union.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/soap-vh-payrun-diagnostics/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-vh-payrun-diagnostics/walkthrough.md`](../labs/soap-vh-payrun-diagnostics/walkthrough.md)

## SOAP-VH-03 · Starter import: an XML file inside the envelope

*SOAP API · XML API injection · Very Hard · CWE-643 · lab id `soap-vh-starter-import-file`*

When a batch of new starters is ready, NexaCorp's onboarding system sends the starter file to the Payroll Gateway, a SOAP 1.2 service on the developer page. Before the first pay run each starter is checked against the employee directory: a new starter is reported as new, and a starter who already works here (a rehire or a duplicate) as existing, with the matching employee. Only listed employees are ever matched. The gateway screens what it is sent, and so does the import. Corporate Development's contractors are in the directory but never listed.

**Objective.** Make the starter import report the unlisted contractor Mei Takahashi (E1195) as an existing employee.

| Fact | Value |
|---|---|
| API | SOAP · `/soap/PayrollGateway` (SOAP 1.2; WSDL at /soap/PayrollGateway?wsdl); documentation `/developers/soap` |
| Technique | XML API injection |
| Feature | Payroll Gateway SOAP service: starter import for the onboarding system |
| Route | `/soap/PayrollGateway` (POST) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/soap-vh-starter-import-file/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The unlisted contractor E1195 (Mei Takahashi) is returned as a match by the vulnerable-mode starter import. |
| Evidence | The people service reports the employee ids it returned; the portal relays them to the validator. |
| Secure implementation | `services/people/directory_service/labs/soap_starter_import.py#secure`: Names may hold only letters, spaces, hyphens, dots and apostrophes, and reach a compiled expression only as $surname and $forename. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-vh-starter-import-file]` |

**Learning objectives**

- Find the input that sits inside another document: an XML file carried base64-encoded in a SOAP body
- Map three layers (a policy on the envelope, a screen on the file, a length limit) and the order in which they run
- Use XML character references, decoded after the screen, to write a character the screen refuses

**Prerequisites**

- SOAP-06
- REST-08

**XPath built**

```text
vulnerable: /directory/employee[@listed='true' and name/last='{surname}' and name/first='{forename}']
secure:     /directory/employee[@listed='true' and name/last=$surname and name/first=$forename]
```

**Source to sink**

1. SOAP 1.2 POST /soap/PayrollGateway with action urn:nexacorp:payroll:2024#ImportStarters
2. the portal checks the API token, maps the action to `soap.payroll_import_starters` and relays the envelope as text
3. the people service screens the envelope's text (input policy), decodes the base64 file, screens its raw text for apostrophes and &apos;, then parses it with the hardened parser (character references decoded) and caps each field at 48 characters
4. sink: each starter's surname and forename are concatenated into the duplicate check, which selects listed employees with the same name; the matches are returned

**Root cause.** The import screened the file's raw text for apostrophes and then trusted the parsed names, but an XML parser decodes character references (&#39;) after any screen on the raw text. The names were then pasted into the query.

**Remediation**

- Bind the names as XPath variables; then an apostrophe (O'Connell) is just a character.
- Validate values after parsing and decoding, never on the raw text of a document.
- Screens on an outer envelope cannot see inside encoded payloads; do not count on them.

**Reset**

1. The validator clears the lab's observations (this lab has no per-reset values).
2. The people service drops the lab's journal, reloads labs/soap-vh-starter-import-file/data/directory.xml from its image and keeps no per-reset values (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-vh-starter-import-file/walkthrough.md`](../labs/soap-vh-starter-import-file/walkthrough.md)

## SOAP-VH-04 · Facility finder: no quotes and JAXP's expression limits

*SOAP API · XPath 1.0 techniques · Very Hard · CWE-643 · lab id `soap-vh-facility-finder-limits`*

Group Treasury's TreasuryServices SOAP service tells the payments hub how many active or committed syndicated loan facilities a bank takes part in, and releases drawdowns to the payments hub with single-use release codes that Treasury issues under dual control. Every request is checked against the service's schema first: text fields may not contain quotation marks and are limited to 64 characters. Faults do not say what went wrong.

**Objective.** Release the pending drawdown on term loan facility TLB-2026-02 with its per-reset release code.

| Fact | Value |
|---|---|
| API | SOAP · `/soap/TreasuryServices` (SOAP 1.1; WSDL at /soap/TreasuryServices?wsdl; bearer token); documentation `/developers/soap` |
| Technique | XPath 1.0 techniques |
| Feature | Facility finder and drawdown release (TreasuryServices SOAP service) |
| Route | `/soap/TreasuryServices` (POST (SOAPAction urn:nexacorp:treasury:2025#FindFacility, then #ReleaseFacility)) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/soap-vh-facility-finder-limits/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The pending drawdown on facility TLB-2026-02 is released through ReleaseFacility with its per-reset code, after vulnerable-mode FindFacility requests. |
| Evidence | ReleaseFacility allows 10 attempts per 5 minutes; the 10-character code has about 10^15 values. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/FacilityFinder.java#secure`: lender must be a counterparty number of five digits and is bound as $lender in the three places it is used. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-vh-facility-finder-limits]` |

**Learning objectives**

- Recognise a value pasted into a numeric position when quotation marks are refused
- Fingerprint JAXP's expression limits from where valid payloads start to fault
- Map a document by position with count(), string-length(), *[n] and @*[n] when names do not fit
- Build character literals from node values and read a value through a count

**Prerequisites**

- XP-01
- BLIND-01
- SOAP-07

**XPath built**

```text
vulnerable: /crm/finance/facilities/facility[(@status='active' or @status='committed') and (@agent={lender} or @arranger={lender} or lenders/lender/@counterparty={lender})] (count only; lender is an xsd:token without quotation marks, at most 64 characters)
secure:     /crm/finance/facilities/facility[(@status='active' or @status='committed') and (@agent=$lender or @arranger=$lender or lenders/lender/@counterparty=$lender)] (lender ^\d{5}$)
```

**Source to sink**

1. SOAP element trs:lender of FindFacility (POST /soap/TreasuryServices, bearer token)
2. portal → crm `soap.treasury_find_facility {envelope, soap_version, action}` (the envelope as text)
3. the hardened parser reads the envelope; the SafeToken checks (whitespace collapsed, no quotation marks, 64 characters) run in both builds
4. lender is concatenated, unquoted, into three comparisons of the facilities' predicate
5. sink: JAXP evaluates the expression under its 10-group / 100-operator limits; only the count of facilities is returned, errors are one generic fault

**Root cause.** The counterparty number is concatenated into the expression in a numeric position. Refusing quotation marks only stops a value from leaving a string literal; outside one, any XPath that fits is evaluated, and literals can be taken from the document's own values.

**Remediation**

- Bind the counterparty number as an XPath variable and validate it as five digits.
- Do not rely on schema facets or character blacklists to make a value safe for an expression.
- Keep secrets such as release codes out of documents that request-driven queries can reach.
- Limit and monitor repeated FindFacility calls from one token.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/soap-vh-facility-finder-limits/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-vh-facility-finder-limits/walkthrough.md`](../labs/soap-vh-facility-finder-limits/walkthrough.md)

## SOAP-INS-01 · Payroll supervisor session to the bank file key

*SOAP API · Authentication bypass · Insane · CWE-643 · lab id `soap-ins-payroll-supervisor`*

Each month's pay run is checked by NexaCorp's payroll supervisor before Bankline Direct, the payroll bureau, submits the bank file. The supervisor works through the Payroll Gateway, a SOAP 1.2 service on the developer page, with a passcode from a hardware token. The December run is open and its bank file is sealed until pay day; the sealed file's key changes whenever the lab is reset.

**Objective.** Obtain the per-reset key of December's sealed payroll bank file.

| Fact | Value |
|---|---|
| API | SOAP · `/soap/PayrollGateway` (SOAP 1.2; WSDL at /soap/PayrollGateway?wsdl. The rest is found on the way.); documentation `/developers/soap` |
| Technique | Authentication bypass |
| Feature | Payroll Gateway SOAP service: supervisor sessions and pay-run exports |
| Route | `/soap/PayrollGateway` (POST) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/soap-ins-payroll-supervisor/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset key of the sealed December bank file appears in a vulnerable-mode Payroll Gateway response. |
| Evidence | The value appears in the envelope the portal returned and in none of the request inputs. |
| Secure implementation | `services/people/directory_service/labs/soap_payroll_supervisor.py#secure`: The passcode must be six digits and is bound as $passcode; the cost centre must be CC and three digits and is bound as $cc. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-ins-payroll-supervisor]` |

**Learning objectives**

- Find operations that only a WSDL declares, and the header they need
- Use the application's pages to learn who a privileged account belongs to
- Bypass a credential check whose second value is placed in the query, then extract data with a union in a different operation

**Prerequisites**

- AUTH-01
- EXT-02
- SOAP-02

**XPath built**

```text
vulnerable: boolean(/directory/gateway/supervisor[@username='{supervisor}' and @passcode='{passcode}' and @status='active']); then /directory/payruns/run[@period='{period}']/line[@cost-centre='{costCentre}']
secure:     boolean(/directory/gateway/supervisor[@username=$username and @passcode=$passcode and @status='active']); then /directory/payruns/run[@period=$period]/line[$cc='' or @cost-centre=$cc]
```

**Source to sink**

1. SOAP 1.2 POST /soap/PayrollGateway with action urn:nexacorp:payroll:2024#OpenSupervisorSession (declared in the WSDL only)
2. the portal checks the API token and relays the envelope to `soap.payroll_open_session`
3. the people service looks the supervisor's sign-in name up exactly among the active supervisors
4. sink 1: the passcode is concatenated into the boolean check; when it is true the service returns a ticket for that supervisor
5. ExportPayRun (`soap.payroll_export_payrun`) checks the ticket in the SupervisorSession header and the period (YYYY-MM, an existing run)
6. sink 2: costCentre is concatenated into the predicate on the run's lines; every selected element is exported with its attributes and child values

**Root cause.** The supervisor's name was checked exactly, so the passcode beside it was assumed safe and pasted into the query; and the export copies whatever its query selects, so a union reaches every part of the payroll document.

**Remediation**

- Bind every value as an XPath variable, credentials above all, and compare secrets in code.
- Validate the cost centre against its format before it is used.
- Export a fixed set of fields from the run's lines, and keep secrets such as bank file keys out of documents that client-influenced queries can reach.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/soap-ins-payroll-supervisor/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-ins-payroll-supervisor/walkthrough.md`](../labs/soap-ins-payroll-supervisor/walkthrough.md)

## SOAP-INS-02 · Credit control escalation to a write-off authorisation

*SOAP API · Basic injection · Insane · CWE-643 · lab id `soap-ins-credit-escalation`*

Group Credit Control chases overdue invoices and escalates accounts that stop paying to the Credit Committee. The committee reviews each escalated case together with the account's credit review, and can authorise a write-off; Group Treasury books it with the committee's authorisation code. The analytics team follows credit control in the portal, and the collections system works with the CRM over SOAP.

**Objective.** Read the per-reset code of the Credit Committee's write-off authorisation (/crm/credit-control/writeoffs/authorisation/@code).

| Fact | Value |
|---|---|
| API | SOAP · `/soap/` (NexaCorp SOAP web services (SOAP 1.1, bearer token). The service this lab needs is found on the way.); documentation `/developers/soap` |
| Technique | Basic injection |
| Feature | Credit control and the collections system's SOAP service |
| Route | `/soap/` (GET, then POST (SOAP 1.1)) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/soap-ins-credit-escalation/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset write-off authorisation appears in a vulnerable-mode escalation summary response (the fault detail). |
| Evidence | The value appears in the SOAP response the portal returned and in none of the request inputs. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/CreditEscalation.java#secure`: region must be UKI, EMEA, NA or APAC and is bound as $region; caseId must be a case number and nothing else and is bound as $id; faults carry no detail. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-ins-credit-escalation]` |

**Learning objectives**

- Find a SOAP service through a page that only one role sees
- Widen a filter with basic injection to list records the service leaves out
- Combine values from a page and a SOAP response to pass a second check
- Read a value through a SOAP fault detail when only the start of a field is validated

**Prerequisites**

- INJ-03
- ERR-01
- SOAP-05

**XPath built**

```text
vulnerable: /crm/credit-control/accounts/account[@region='{region}' and @stage!='escalated']; then /crm/credit-control/cases/case[@id='{caseId}']/exposure/invoice/@amount (after a lookingAt() check of the case number and the credit review reference; the amounts are parsed with BigDecimal)
secure:     /crm/credit-control/accounts/account[@region=$region and @stage!='escalated'] (region in UKI, EMEA, NA, APAC); /crm/credit-control/cases/case[@id=$id]/exposure/invoice/@amount (caseId ^CC-\d{4}-\d{4}$)
```

**Source to sink**

1. page /customers/credit-control (analytics) → link to /soap/CreditControl?wsdl
2. SOAP element cc:region of ListOverdueAccounts (bearer token of an analyst)
3. portal → crm `soap.credit_list_overdue`: region is concatenated into the accounts' predicate; sink 1: the selected accounts are returned with their case numbers
4. page /customers/credit-control/{customer}: the credit review reference
5. SOAP elements cc:caseId and cc:creditRef of GetEscalationSummary → crm `soap.credit_escalation_summary`
6. the case number at the start of caseId and the credit reference are checked (bound, limited to ten wrong references per five minutes); the whole caseId is concatenated into the exposure query
7. sink 2: each selected node is parsed with BigDecimal; the fault detail quotes the JAXP message or the value that is not an amount

**Root cause.** Both requests build XPath by concatenating request values into quoted literals. The overdue list relies on that predicate to hide escalated accounts, and the summary validates only the start of the case id (lookingAt instead of matches) before pasting all of it into the exposure query, whose fault handler sends exception details to the caller.

**Remediation**

- Bind region and caseId as XPath variables; validate region as an enumeration and caseId with a full match.
- Return generic faults; log exception details on the server.
- Filter records by the caller's rights in code, not only in a query predicate.
- Keep authorisation codes out of documents that request-driven queries can reach.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/soap-ins-credit-escalation/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-ins-credit-escalation/walkthrough.md`](../labs/soap-ins-credit-escalation/walkthrough.md)

## SOAP-INS-03 · Sealed records index to a box seal code

*SOAP API · Data extraction · Insane · CWE-643 · lab id `soap-ins-sealed-records-index`*

Paper records held off site at the NexaCorp Records Centre are reached through its RecordsArchive SOAP service: GetBoxManifest lists the documents in an open box. Boxes under a legal hold are sealed. Their manifests are withheld, and counsel can keep a box off every list. Each sealed box carries its seal: the date, the officer and the seal code.

**Objective.** Read the seal code of the box of settlement correspondence held under the legal hold for employment tribunal claim 2026/014 (new after every reset).

| Fact | Value |
|---|---|
| API | SOAP · `/soap/RecordsArchive` (SOAP 1.1, listed on /developers/soap; WSDL at /soap/RecordsArchive?wsdl. The rest is found on the way.); documentation `/developers/soap` |
| Technique | Data extraction |
| Feature | Records Centre RecordsArchive SOAP service: box manifests |
| Route | `/soap/RecordsArchive` (POST (SOAPAction urn:nexacorp:records-centre:2012#GetBoxManifest)) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/soap-ins-sealed-records-index/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | The per-reset seal code of box BOX-8814 appears in a vulnerable-mode GetBoxManifest response. |
| Evidence | The value appears in the SOAP response the portal returned and in none of the request inputs. |
| Secure implementation | `services/intranet/src/Labs/SealedBoxes.php#secure`: The hold must be a legal hold reference and reaches the query as a DOMXPath::quote() literal; the box must be a number and enters as an integer; withheld and sealed boxes are filtered in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-ins-sealed-records-index]` |

**Learning objectives**

- Find an operation a WSDL declares that the developer documentation leaves out
- Combine a SOAP service with an application page (a matter → its legal hold reference)
- Use a union to list records an index withholds (data extraction)
- Break out of a numeric predicate without quote characters and reach an attribute

**Prerequisites**

- EXT-02
- SOAP-03

**XPath built**

```text
vulnerable: /registry/records-archive/hold[@ref='{hold}']/box[@listed='true'] and /registry/records-archive//box[@number={box} and @status='open']/manifest/item
secure:     hold[@ref=<quoted hold>]/box[@listed='true'] (hold ^LH-\d{4}-\d{2}$); //box[@number=<integer> and @status='open']/manifest/item (box ^\d{1,6}$)
```

**Source to sink**

1. hold accessor of GetSealedIndex (declared in the RecordsArchive WSDL only)
2. portal → intranet `soap.archive_sealed_index {envelope, soap_version, action}`: concatenated into @ref='…' (at most 32 characters)
3. box accessor of GetBoxManifest → `soap.archive_box_manifest`: pasted into @number=… without quotes, behind a check for quote characters; only nodes inside the box named first are written
4. sink: the box value continues the location path; the reply writes each selected node's text

**Root cause.** Two values reach the queries unchecked: the hold inside a string literal, and the box number as bare expression text, guarded only against quote characters, which a numeric context does not need.

**Remediation**

- Validate references and numbers against their format before building any query.
- Quote strings with DOMXPath::quote() and cast numbers to integers.
- Keep seal codes out of the documents a manifest service queries, or behind their own authorisation.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/soap-ins-sealed-records-index/data/registry.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-ins-sealed-records-index/walkthrough.md`](../labs/soap-ins-sealed-records-index/walkthrough.md)

## SOAP-INS-04 · Record alerts: a stored keyword to a lifted hold

*SOAP API · Second-order injection · Insane · CWE-643 · lab id `soap-ins-records-alerts`*

Legal and Compliance issue a notice whenever records are placed under, or released from, a legal hold, and employees can be e-mailed about the notices that concern them. Holds are lifted through the Records Centre's RecordsArchive SOAP service with the override code issued when a lift is approved; lifting a hold returns the release reference for the custodian's file.

**Objective.** Lift the legal hold on the former supplier contract dispute and read the release reference it returns (new after every reset).

| Fact | Value |
|---|---|
| API | SOAP · `/soap/RecordsArchive` (SOAP 1.1, listed on /developers/soap; WSDL at /soap/RecordsArchive?wsdl. The rest is found on the way.); documentation `/developers/soap` |
| Technique | Second-order injection |
| Feature | Record alerts and the Records Centre RecordsArchive SOAP service |
| Route | `/soap/RecordsArchive` (POST (SOAP 1.1)) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/soap-ins-records-alerts/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | The per-reset release reference of legal hold LH-2025-02 appears in a vulnerable-mode LiftHold response. |
| Evidence | The value appears in the SOAP response the portal returned and in none of the request inputs; LiftHold needs the per-reset override code (10 attempts per 5 minutes). |
| Secure implementation | `services/intranet/src/Labs/RecordAlerts.php#secure`: The page validates keywords (letters, digits, spaces and . / _ -), and GetMyAlerts puts the stored keyword into the expression only as a DOMXPath::quote() literal; LiftHold compares the code in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[soap-ins-records-alerts]` |

**Learning objectives**

- Find an operation a WSDL declares that the developer documentation leaves out
- Store a payload through one interface (a portal page) that another (a SOAP operation) evaluates later
- Read a value through a count, one stored question at a time
- Chain the extracted value into a second operation

**Prerequisites**

- SO-01
- BLIND-01

**XPath built**

```text
vulnerable: /registry/records-archive/notices/notice[contains(subject,'{stored keyword}')] (GetMyAlerts returns the count)
secure:     notice[contains(subject,<quoted keyword>)], after ^[A-Za-z0-9 ./_-]{1,60}$ when the keyword is saved
```

**Source to sink**

1. keyword field of /settings/alerts (POST) → intranet `alerts.save {keyword, actor}`: length-checked and stored as typed, one per employee
2. GetMyAlerts (declared in the RecordsArchive WSDL only) → `soap.archive_my_alerts {envelope, actor}`: the caller's stored keyword is read back
3. sink: the keyword is concatenated into contains(subject,'…'); the reply is only the number of matching notices (an evaluation error counts as 0)
4. LiftHold(hold, overrideCode) → `soap.archive_lift_hold`: the release reference when the code matches

**Root cause.** A keyword saved through the portal is trusted when GetMyAlerts reads it back and is concatenated into a literal; the count of matching notices answers any yes/no question about the document.

**Remediation**

- Treat stored values as untrusted wherever they are used: validate when saving, quote when using.
- Quote values with DOMXPath::quote().
- Keep override codes out of the document that user-defined alerts are matched against.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/soap-ins-records-alerts/data/registry.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/soap-ins-records-alerts/walkthrough.md`](../labs/soap-ins-records-alerts/walkthrough.md)

## GQL-VH-01 · Credit check: one bit per alias, batched past the limit

*GraphQL API · Blind injection · Very Hard · CWE-643 · lab id `graphql-vh-credit-check-batching`*

Partners' ordering systems use the Partner GraphQL API at `/partners/graphql`. Before an order is placed, `creditCheck(amount)` says whether it fits within the account's available trade credit: true or false, and false whenever the check cannot be made. The API gateway allows it 3 requests a minute and 10 checks per operation. Credit notes are listed by `creditNotes` and claimed with `fileClaim(creditNote, claimCode)`, using the claim code printed on the credit note letter. Fennwick Bakeries' newest credit note, CN-2026-0417, is approved, and its letter has not been sent yet. The sandbox partner's sign-in is on the developer documentation.

**Objective.** Claim credit note CN-2026-0417 with its claim code.

| Fact | Value |
|---|---|
| API | GraphQL · `/partners/graphql` (Partner GraphQL over HTTP (POST JSON); introspection off; a partner token from partnerLogin); documentation `/developers/graphql` |
| Technique | Blind injection |
| Feature | Partner GraphQL: trade credit check and credit notes |
| Route | `/partners/graphql` (POST) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/graphql-vh-credit-check-batching/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Credit note CN-2026-0417 is claimed through fileClaim with its per-reset claim code, after vulnerable-mode creditCheck requests. |
| Evidence | fileClaim allows 10 attempts per 5 minutes; the 10-character code has about 10^15 values. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/CreditCheck.java#secure`: The amount must be a number (up to 9 digits and 2 decimals once the separators are removed) and is compared as number($amount) with the customer bound as $id; the claim code is compared in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-vh-credit-check-batching]` |

**Learning objectives**

- Tell an oracle that answers false for errors from one that evaluates your input, by asking questions whose answers you know
- Turn any condition into a number with arithmetic when spaces, and so or and and, are not available
- Get 100 answers from one rate-limited request with aliases and a batch of operations

**Prerequisites**

- BLIND-01
- GQL-03
- GQL-04

**XPath built**

```text
vulnerable: /crm/customers/customer[@id='{customer}']/billing[credit-limit - sum(invoices/invoice[@status='open' or @status='overdue']/@amount) >= {amount}]
secure:     /crm/customers/customer[@id=$id]/billing[credit-limit - sum(invoices/invoice[@status='open' or @status='overdue']/@amount) >= number($amount)]
```

**Source to sink**

1. POST /partners/graphql (Query.creditCheck) with a partner token; the API gateway counts the HTTP request (3 a minute) and the field's uses per operation (10)
2. the portal calls `gql.credit_check` with the amount
3. the crm service removes spaces from the amount, refuses it unless it starts with a number (lookingAt) and caps it at 96 characters
4. sink: the amount is concatenated after `>=` in the available-credit predicate on the account's billing element; an expression error is answered false
5. POST /partners/graphql (Mutation.fileClaim) → `gql.file_claim` compares the claim code in code and releases the credit note

**Root cause.** The amount was checked for a leading number instead of being a number, and then pasted into the comparison. Answering false for every error did not hide anything: it turned the check into a clean boolean oracle, and the gateway's limits counted requests that a batch multiplies.

**Remediation**

- Parse the amount as a number in code and bind it as an XPath variable (number($amount)).
- Validate the whole value (matches), not a prefix (lookingAt).
- Rate-limit by the work done (checks per minute across a batch), not by HTTP requests.
- Keep claim codes out of the document that the credit check reads, or store only their hashes.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/graphql-vh-credit-check-batching/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-vh-credit-check-batching/walkthrough.md`](../labs/graphql-vh-credit-check-batching/walkthrough.md)

## GQL-VH-02 · Retention rule validator: errors only from a nested input

*GraphQL API · Error-based injection · Very Hard · CWE-643 · lab id `graphql-vh-retention-rule-errors`*

Before a retention rule goes to the Records Centre, the records team checks it with a query of the Workplace GraphQL API: the rule's record series, what happens to the records at the end of the period, how long they are kept and when the rule is reviewed. The check answers with the series' retention schedule, the registry documents it would reach and the date of the next review, taken from the retention calendar. Its error messages are deliberately terse. The calendar also holds the disposal authorities that let the Records Centre destroy boxes of records; the code of the one approved for the accounts payable boxes changes whenever the lab is reset.

**Objective.** Read the code of the disposal authority approved for the accounts payable boxes BOX-4412 and BOX-4415.

| Fact | Value |
|---|---|
| API | GraphQL · `/graphql` (Workplace GraphQL (introspection on); an API token or a signed-in session); documentation `/developers/graphql` |
| Technique | Error-based injection |
| Feature | Workplace GraphQL: retention rule check |
| Route | `/graphql` (POST) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/graphql-vh-retention-rule-errors/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | The per-reset code of disposal authority DA-2026-07 appears in a vulnerable-mode validateRetentionRule response. |
| Evidence | The value appears in the response the portal returned and in none of the request inputs. |
| Secure implementation | `services/intranet/src/Labs/RetentionRules.php#secure`: The review value must be a date or an event name (lower-case letters, digits and hyphens); the calendar is read with a constant expression and the name compared in PHP, calendar dates are parsed strictly and no parser message is returned. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-vh-retention-rule-errors]` |

**Learning objectives**

- Follow a GraphQL input object through introspection to its only free-text field
- Find the one error channel that carries data, and work out which text it quotes
- Make a lookup return a node of your choice with a union, in 40 characters and no spaces

**Prerequisites**

- ERR-01
- GQL-05

**XPath built**

```text
vulnerable: string(/registry/retention-calendar/event[@name='{after}']/@date)
secure:     /registry/retention-calendar/event (a constant expression; the name is compared in PHP after ^[a-z][a-z0-9-]{1,39}$)
```

**Source to sink**

1. POST /graphql (Query.validateRetentionRule) with an API token, or a signed-in session and the X-CSRF-Token header
2. GraphQL validates the enums and integers; the portal calls `gql.validate_retention_rule` with the rule as JSON
3. the intranet service checks the top-level fields (generic errors), then the review value: at most 40 characters, no whitespace, a strict date or an event name
4. sink: the event name is concatenated into string(/registry/retention-calendar/event[@name='…']/@date) and evaluated with DOMXPath
5. the returned text goes to PHP's DateTimeImmutable; when it is not a date, the parser's message (which quotes the text) is returned as the error's detail, relayed as extensions.detail

**Root cause.** The event name was pasted into the calendar lookup, and the service trusted the lookup to return a date. When it did not, the date parser's message, quoting whatever the lookup returned, went back to the caller as a helpful detail, while every other error had been made generic.

**Remediation**

- Never build the lookup from the value: read the calendar with a constant expression and compare the name in code (DOMXPath has no variable binding).
- Validate free text against the shape it must have (a date or an event name) before using it.
- Do not return library error messages to callers; log them and answer with a generic error.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/graphql-vh-retention-rule-errors/data/registry.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-vh-retention-rule-errors/walkthrough.md`](../labs/graphql-vh-retention-rule-errors/walkthrough.md)

## GQL-VH-03 · Remittance import: an XML file in a variable

*GraphQL API · XML API injection · Very Hard · CWE-643 · lab id `graphql-vh-remittance-import`*

Partners' finance systems use the Partner GraphQL API at `/partners/graphql`. Before a payment is sent, `importRemittance(file)` checks the remittance advice, an XML document: each line is matched to the partner's invoice and to the remittances Accounts Receivable already holds for it, so that an invoice is not paid twice. The API gateway screens requests to the field, and the import screens the file before it reads it. Remittance RA-2026-0388, from another partner, is disputed. The sandbox partner's sign-in is on the developer documentation.

**Objective.** Make the remittance import return remittance RA-2026-0388, which another partner sent.

| Fact | Value |
|---|---|
| API | GraphQL · `/partners/graphql` (Partner GraphQL over HTTP (POST JSON); introspection off; a partner token from partnerLogin); documentation `/developers/graphql` |
| Technique | XML API injection |
| Feature | Partner GraphQL: remittance advice check |
| Route | `/partners/graphql` (POST) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/graphql-vh-remittance-import/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | Remittance RA-2026-0388 (payer C-20530, Willow Foods) is returned by a vulnerable-mode importRemittance of another partner. |
| Evidence | The crm service reports the remittance ids it returned; the portal relays them to the validator. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/RemittanceImport.java#secure`: A line's invoice must be an invoice number (INV-26-1813); it is bound as $invoice with the payer as $payer, and only remittance elements are returned. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-vh-remittance-import]` |

**Learning objectives**

- Find which layer decodes what: GraphQL variables and escapes after the gateway, XML character references after the import's screen
- Inject through an attribute of an XML document passed as a GraphQL custom scalar
- Write a precise 40-character payload when a blanket condition returns only the first three records

**Prerequisites**

- GQL-07
- GQL-03
- INJ-02

**XPath built**

```text
vulnerable: /crm/remittances/remittance[@payer='{customer}' and line/@invoice='{invoice}']
secure:     /crm/remittances/remittance[@payer=$payer and line/@invoice=$invoice]
```

**Source to sink**

1. POST /partners/graphql (Mutation.importRemittance) with a partner token; the API gateway refuses the request when the query text contains ', or, |, // or &# (variables are not part of the text)
2. the portal calls `gql.import_remittance` with the file as a string
3. the crm service screens the file's text (', |, //, or, and, <!), then parses it with the hardened parser, which decodes character references
4. the payer must be the partner's account; each line's invoice is at most 40 characters
5. sink: the invoice is concatenated into the duplicate check's predicate next to the payer; up to three remittances a line are returned

**Root cause.** Each layer screened text that a later layer still decoded: the gateway read the query text but not the variables, and the import read the file before the XML parser turned character references into quotes. The value that reached the query had passed both screens and was pasted in as a literal.

**Remediation**

- Bind the invoice number as an XPath variable and validate its format after parsing.
- Screen values where they are used, after every decoding step, or better, do not depend on screens.
- Restrict the duplicate check to the partner's own remittances in code as well.

**Reset**

1. The validator clears the lab's observations (this lab has no per-reset values).
2. The crm service drops the lab's journal, reloads labs/graphql-vh-remittance-import/data/crm.xml from its image and keeps no per-reset values (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-vh-remittance-import/walkthrough.md`](../labs/graphql-vh-remittance-import/walkthrough.md)

## GQL-VH-04 · Employee search: three levels of nested filters

*GraphQL API · Basic injection · Very Hard · CWE-643 · lab id `graphql-vh-nested-employee-filter`*

The Workplace mobile app finds colleagues with a search field of the Workplace GraphQL API that takes structured conditions: a department, an office and an employment type as codes, and alternatives on job titles and skills. Text conditions ignore case. Only listed colleagues are ever returned, and the API gateway applies its content rules to the search before it reaches the directory. Corporate Development's contractors are in the directory but are never listed.

**Objective.** Make the colleague search return the unlisted contractor Zara Haddad (E1197).

| Fact | Value |
|---|---|
| API | GraphQL · `/graphql` (Workplace GraphQL (introspection on); an API token or a signed-in session); documentation `/developers/graphql` |
| Technique | Basic injection |
| Feature | Workplace GraphQL: colleague search for the mobile app |
| Route | `/graphql` (POST) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/graphql-vh-nested-employee-filter/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The unlisted contractor E1197 (Zara Haddad) is returned by a vulnerable-mode employeeSearch. |
| Evidence | The people service reports the employee ids it returned; the portal relays them to the validator. |
| Secure implementation | `services/people/directory_service/labs/gql_employee_search.py#secure`: Every text condition reaches a compiled expression only as a bound variable ($v0, $v1, …), whatever its field or test; unlisted records are also dropped in code. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-vh-nested-employee-filter]` |

**Learning objectives**

- Follow a GraphQL input object through introspection to an argument three levels down
- Tell a rule set that reads the query text from what reaches the service: variables and string escapes
- Count the groups around an injection point and escape them in 32 case-folded characters

**Prerequisites**

- GQL-01
- GQL-08
- INJ-01

**XPath built**

```text
vulnerable: /directory/employee[@listed='true' and ($department='' or department/@ref=$department) and ($office='' or location/@site=$office) and ($employment='' or @type=$employment) and ((contains(translate(title,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'{contains}')))]
secure:     /directory/employee[@listed='true' and ($department='' or department/@ref=$department) and ($office='' or location/@site=$office) and ($employment='' or @type=$employment) and ((contains(translate(title,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),$v0)))]
```

**Source to sink**

1. POST /graphql (Query.employeeSearch) with an API token, or a signed-in session and the X-CSRF-Token header
2. the API gateway's content rule for employeeSearch refuses a quotation mark anywhere in the query text (REQUEST_BLOCKED); variables are not part of the text
3. GraphQL validates the enums and the input types; the portal calls `gql.employee_search` with the where object as JSON
4. the people service checks each alternative (equals or contains, at most 32 characters), folds the value to lower case and builds the expression, with the codes and the other conditions as $variables
5. sink: the job-title contains value is concatenated into contains(translate(title, …), '…') inside the group of alternatives; the selected employees are returned

**Root cause.** One branch of an otherwise parameterised query builder pasted its value in as a literal, and the team relied on the gateway's quote rule, which reads the query text but not the variables or the decoded strings.

**Remediation**

- Bind every condition as an XPath variable, the first ones written included.
- Do not count on a gateway rule over the query text: validate values after GraphQL has decoded them, in the service.
- Filter results by visibility in code as well as in the query.

**Reset**

1. The validator clears the lab's observations (this lab has no per-reset values).
2. The people service drops the lab's journal, reloads labs/graphql-vh-nested-employee-filter/data/directory.xml from its image and keeps no per-reset values (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-vh-nested-employee-filter/walkthrough.md`](../labs/graphql-vh-nested-employee-filter/walkthrough.md)

## GQL-INS-01 · A deprecated mutation to a sealed legal matter

*GraphQL API · Authentication bypass · Insane · CWE-643 · lab id `graphql-ins-legal-reviewer-pass`*

Legal and Compliance reviews its matters in Legal Hub: litigation, contract renewals and the due diligence for acquisitions. Reviewers have signed in with single sign-on since November 2026; the e-discovery desktop client they used before is being retired. Sealed matters never appear in a review queue; they are opened in the Legal Hub reading room with their access code. The access code of the sealed Project Halcyon matter changes whenever the lab is reset.

**Objective.** Obtain the per-reset access code of the sealed Project Halcyon matter.

| Fact | Value |
|---|---|
| API | GraphQL · `/graphql` (Workplace GraphQL (introspection on). The rest is found on the way.); documentation `/developers/graphql` |
| Technique | Authentication bypass |
| Feature | Workplace GraphQL: Legal Hub matter reviews |
| Route | `/graphql` (POST) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/graphql-ins-legal-reviewer-pass/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | The per-reset access code of the sealed matter LM-2026-031 appears in a vulnerable-mode reviewQueue response. |
| Evidence | The value appears in the response the portal returned and in none of the request inputs. |
| Secure implementation | `services/intranet/src/Labs/LegalReview.php#secure`: The badge must be six digits and is compared in PHP (hash_equals) with the reviewer's badge; the reviewer id reaches the expression only as a DOMXPath::quote() literal. The matter filter must look like part of a reference and is compared in PHP; sealed matters are left out by a constant predicate. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-ins-legal-reviewer-pass]` |

**Learning objectives**

- Find a deprecated field that introspection shows only on request
- Identify the accounts a feature trusts from the portal's own pages
- Bypass a credential check, then widen a filter that keeps restricted records out

**Prerequisites**

- AUTH-01
- EXT-01
- GQL-03

**XPath built**

```text
vulnerable: /registry/legal-review/reviewers/reviewer[@employee='{reviewer}' and @active='true'][badge='{badge}']; /registry/legal-review/matters/matter[@reviewer='{holder}'][@sealed='false' and contains(@ref,'{matter}')]
secure:     reviewer[@employee=<quoted id> and @active='true'] then hash_equals on badge (^\d{6}$); matter[@reviewer=<quoted holder>][@sealed='false'], the filter (^[A-Z0-9-]{0,20}$) compared in PHP
```

**Source to sink**

1. POST /graphql Mutation.issueReviewerPass(reviewer, badge) (deprecated, shown only with includeDeprecated) → `gql.issue_reviewer_pass` (10 attempts per 5 minutes)
2. sink 1: the badge is concatenated into the reviewer lookup; a node found means a day pass, an HMAC of the reviewer under a key made of the per-reset badges
3. POST /graphql Query.reviewQueue(pass, matter) → `gql.review_queue`: the pass is checked in code and names the reviewer whose queue is read
4. sink 2: the matter filter is concatenated into the predicate [@sealed='false' and contains(@ref,'…')]; every matter selected is returned with its access code

**Root cause.** A legacy credential check, kept alive for an old client, pasted the badge number into its lookup, and the queue relied on a predicate built from the caller's filter to keep sealed matters out. Deprecating a field hides it from the default introspection only; it still runs.

**Remediation**

- Compare credentials in code (a constant-time comparison) after fetching the record by a validated id, never inside the query.
- Remove deprecated fields when their client is retired; until then, validate and test them like the current ones.
- Keep access rules (sealed matters) out of expressions the caller's input can change: a constant predicate, and a check in code.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/graphql-ins-legal-reviewer-pass/data/registry.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-ins-legal-reviewer-pass/walkthrough.md`](../labs/graphql-ins-legal-reviewer-pass/walkthrough.md)

## GQL-INS-02 · Document revisions for records officers to a redaction key

*GraphQL API · XPath 1.0 techniques · Insane · CWE-643 · lab id `graphql-ins-revision-officer`*

Every document in the registry keeps its revision history in the Workplace GraphQL API, and colleagues see the published revisions. Records officers also see the revisions they withdrew or redacted under procedure RM-04, and open them with the delegation code on their delegation letter. A redacted revision comes with the key that opens its original in the Records Centre reading room. The Gifts and Hospitality Policy (2024) has one; its key changes whenever the lab is reset.

**Objective.** Obtain the per-reset redaction key of the redacted revision of the Gifts and Hospitality Policy (2024).

| Fact | Value |
|---|---|
| API | GraphQL · `/graphql` (Workplace GraphQL (introspection on). The rest is found on the way.); documentation `/developers/graphql` |
| Technique | XPath 1.0 techniques |
| Feature | Workplace GraphQL: document revision histories |
| Route | `/graphql` (POST) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/graphql-ins-revision-officer/data/registry.xml` (root `/registry`) |
| XPath engine | libxml2 2.9.14, PHP DOMXPath 8.4.27, XPath 1.0 |
| Variable binding | not supported by this engine |
| Completion | The per-reset redaction key of revision 3 of DOC-2024-0040 appears in a vulnerable-mode revision response. |
| Evidence | The value appears in the response the portal returned and in none of the request inputs. |
| Secure implementation | `services/intranet/src/Labs/RevisionHistory.php#secure`: asOfficer must be a staff number and is honoured only when it is the caller's own and belongs to an active records officer, both checked in PHP; the document id reaches the expression only as a DOMXPath::quote() literal and the revisions are filtered in PHP. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-ins-revision-officer]` |

**Learning objectives**

- Find a field argument that introspection shows and the web client never sends
- Ask yes-or-no questions through the length of a list
- Read a value without a single quote: the context node's attributes, substring() and numeric comparisons

**Prerequisites**

- BLIND-01
- XP-01
- GQL-05

**XPath built**

```text
vulnerable: /registry/records-management/history[@doc='{doc}']/revision[@access='all' or /registry/records-management/officers/officer[@number={asOfficer}][@active='true']]
secure:     /registry/records-management/history[@doc=<quoted id>]/revision, filtered in PHP; asOfficer must match ^E?(\d{4})$ and is honoured only for the caller's own staff number when they are an active records officer
```

**Source to sink**

1. POST /graphql Query.document(id) { revisions(asOfficer) } (an argument the web client never sends) → `gql.document_revisions` with the parent document's id
2. the intranet service refuses quotation marks and more than 60 characters, and strips a leading E
3. sink: the staff number is concatenated unquoted into the officer predicate of the revision filter; an evaluation error falls back to the published revisions
4. the officers-only revisions are listed when the predicate holds, so the list's length is a yes or no
5. POST /graphql Query.revision(id, delegation) → `gql.revision_open` compares the code in PHP (10 attempts per 5 minutes) and returns the redaction key

**Root cause.** Staff numbers are numbers, so the value was pasted in without quotes, and refusing quotation marks was taken as enough. XPath 1.0 needs no quotes to read a value: attributes of the context node, substring() and numeric comparisons do it. The argument was also trusted to say who the caller is.

**Remediation**

- Validate the value against its exact shape (four digits) and pass it as a quoted literal, or compare it in code; DOMXPath has no variable binding.
- Decide the officer view from the caller's identity, not from an argument.
- Keep secrets such as delegation codes out of documents that caller-influenced expressions read.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The intranet service drops the lab's journal, reloads labs/graphql-ins-revision-officer/data/registry.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-ins-revision-officer/walkthrough.md`](../labs/graphql-ins-revision-officer/walkthrough.md)

## GQL-INS-03 · Partner suggestions to a reseller's rebate key

*GraphQL API · Data extraction · Insane · CWE-643 · lab id `graphql-ins-reseller-impersonation`*

Resellers manage customer accounts for NexaCorp and earn a rebate on their spend. Each quarter Channel Finance issues a rebate statement to each reseller, sealed until it is countersigned. When a reseller's integration shows the wrong accounts or rebates, the channel desk helps it on the Partner API, with a support PIN the reseller reads out. CRM users see the resellers in the portal. Northwind Channel Partners' 2026-Q4 statement is sealed, and its download key changes whenever the lab is reset.

**Objective.** Obtain the download key of Northwind Channel Partners' sealed 2026-Q4 rebate statement.

| Fact | Value |
|---|---|
| API | GraphQL · `/partners/graphql` (Partner GraphQL (introspection off). The rest is found on the way.); documentation `/developers/graphql` |
| Technique | Data extraction |
| Feature | Partner GraphQL: the channel desk's reseller support |
| Route | `/partners/graphql` (POST) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/graphql-ins-reseller-impersonation/data/crm.xml` (root `/crm`) |
| XPath engine | JDK JAXP 21.0.13, javax.xml.xpath (com.sun.org.apache.xpath.internal) Eclipse Temurin 21.0.13, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset key of RSL-07's sealed 2026-Q4 rebate statement appears in a vulnerable-mode resellerAccounts response. |
| Evidence | The value appears in the response the portal returned and in none of the request inputs. |
| Secure implementation | `services/crm/src/main/java/com/nexacorp/crm/labs/ResellerDesk.java#secure`: The reseller id and the PIN's hash are bound ($id, $hash), exactly one active reseller must match and the hash is compared again in constant time; the tier must be Gold, Silver or Registered and is bound as $tier, only account elements become accounts, and a key is returned only once its statement is released. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-ins-reseller-impersonation]` |

**Learning objectives**

- Map a GraphQL schema with introspection off from its validation errors: field, argument and union member suggestions
- Bypass a PIN that is checked in the same predicate as the identifier
- Continue a location path from a filter so that the query returns records of another type, which the API then serialises as members of a union

**Prerequisites**

- GQL-05
- AUTH-01
- EXT-01

**XPath built**

```text
vulnerable: /crm/channel/reseller[@id='{reseller}' and desk/@pin-hash='{sha256(pin)}' and @status='active']; then /crm/channel/reseller[@id='{session reseller}']/account[@tier='{tier}']
secure:     /crm/channel/reseller[@id=$id and desk/@pin-hash=$hash and @status='active'] (exactly one, hash compared again in constant time); then /crm/channel/reseller[@id=$id]/account[$tier='' or @tier=$tier] (tier in Gold, Silver, Registered; account elements only)
```

**Source to sink**

1. GET /customers/partners (CRM users) → `channel.partners`: reseller ids and the channel desk's procedure
2. POST /partners/graphql Mutation.impersonateReseller(reseller, pin) → `gql.impersonate_reseller`: the reseller id is concatenated into the PIN check's predicate next to the PIN's SHA-256; one matching reseller gets a signed eight-hour session
3. POST /partners/graphql Query.resellerAccounts(session, tier) → `gql.reseller_accounts`: the session is verified in code
4. sink: the tier is concatenated into the accounts path; every selected element is typed by its name (account → ManagedAccount, statement → RebateStatement with its key), then the reseller's statements are appended with sealed keys withheld

**Root cause.** The PIN was checked in the same pasted predicate as the reseller id, and the tier filter was pasted into a path whose results were trusted to be accounts. The key was withheld only where the code expected statements, not where the query could bring them in.

**Remediation**

- Bind identifiers, hashes and filters as XPath variables, and compare secrets in code in constant time.
- Validate filters against their allowed values (Gold, Silver, Registered).
- Check the type of every selected node before serialising it, and withhold secrets in one place for every path that can return them.
- Keep field suggestions off where introspection is off.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The crm service drops the lab's journal, reloads labs/graphql-ins-reseller-impersonation/data/crm.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-ins-reseller-impersonation/walkthrough.md`](../labs/graphql-ins-reseller-impersonation/walkthrough.md)

## GQL-INS-04 · A directory card field to a board pack key

*GraphQL API · Second-order injection · Insane · CWE-643 · lab id `graphql-ins-directory-card-tag`*

Every NexaCorp employee has a directory card: the desk, pronouns and status colleagues see next to a name, and the team the card is grouped with. Employees edit their own card in the portal; their team comes from the HR system each night. The company secretariat distributes Board committee packs through the Workplace API, and committee members open a pack with the distribution phrase sent with the meeting notice. The December Remuneration Committee pack's phrase and its download key change whenever the lab is reset.

**Objective.** Obtain the per-reset download key of the distributed Remuneration Committee pack.

| Fact | Value |
|---|---|
| API | GraphQL · `/graphql` (Workplace GraphQL (introspection on). The rest is found on the way.); documentation `/developers/graphql` |
| Technique | Second-order injection |
| Feature | Workplace GraphQL: directory cards and Board committee packs |
| Route | `/graphql` (POST) |
| Vulnerable parameter | found as part of the lab |
| XML data source | `labs/graphql-ins-directory-card-tag/data/directory.xml` (root `/directory`) |
| XPath engine | libxml2 2.14.6, lxml 6.2.1, XPath 1.0 |
| Variable binding | supported (used by the secure version) |
| Completion | The per-reset download key of BP-REM-2026-12 appears in a vulnerable-mode boardPack response. |
| Evidence | The value appears in the response the portal returned and in none of the request inputs. |
| Secure implementation | `services/people/directory_service/labs/gql_directory_cards.py#secure`: The page binds the stored tag as $tag in a compiled expression, and team tags may hold only the characters a team name needs; a tag stored before the patch is compared as a value. |
| Regression test | `tests/e2e/test_labs.py::test_lab_vulnerable_then_secure[graphql-ins-directory-card-tag]` |

**Learning objectives**

- Find an input field that introspection shows and the web client never sends
- Store a payload through one interface (a GraphQL mutation) that another (a portal page) evaluates later
- Turn a count into a number oracle with position(), and read names and values one character per stored payload

**Prerequisites**

- SO-01
- GQL-06
- BLIND-02

**XPath built**

```text
vulnerable: count(/directory/directory-cards/card[@team-tag='{teamTag}' and @employee!='{me}'])
secure:     count(/directory/directory-cards/card[@team-tag=$tag and @employee!=$me])
```

**Source to sink**

1. POST /graphql Mutation.updateDirectoryCard(input: {teamTag}) (a field the web client never sends) → `gql.update_directory_card`
2. the people service checks the length (160 characters) and stores the tag as an attribute of the employee's card through DOM calls
3. GET /settings/directory-card (People > My directory card) → `cards.mine`, which reads the stored tag back
4. sink: the tag is concatenated into the count of colleagues with the same team tag, evaluated on a copy of the directory without the secretariat's section; the page shows the number
5. POST /graphql Query.boardPack(id, distributionPhrase) → `gql.board_pack` compares the phrase in code and returns the download key

**Root cause.** The tag was stored safely, so the page that reads it back trusted it and pasted it into its count. A value from the database is as untrusted as one from the request, and a field the web client never sends is still part of the API.

**Remediation**

- Bind stored values as XPath variables where they are used, exactly like fresh input.
- Validate every input field at the API, for every caller: a field in the schema is reachable by anyone who reads it.
- Keep values such as distribution phrases out of documents that client-influenced queries read, or compare them in code only.

**Reset**

1. The validator generates new per-reset values for this lab.
2. The people service drops the lab's journal, reloads labs/graphql-ins-directory-card-tag/data/directory.xml from its image and writes the new values through DOM calls (the mode is kept).
3. Portal sessions of the lab's target accounts are revoked.
4. The lab's observations and solved state are cleared (academy progress is kept).

Walkthrough: [`labs/graphql-ins-directory-card-tag/walkthrough.md`](../labs/graphql-ins-directory-card-tag/walkthrough.md)
