# Numbers that shape the range

NexaCorp XPath Injection Range is a training platform, not a game. This sheet lists the values that decide how
it behaves. `mechanics.json` holds the same values, and each entry names the file it comes from. Nothing here is
estimated.

## Labs

| Value | Amount | Source |
|---|---|---|
| Labs | 66 (17 on the portal's pages and XML API, 17 on the REST API, 16 on the SOAP services, 16 on the GraphQL API; 24 of the API labs Very Hard or Insane) | `labs/*/lab-manifest.yaml` |
| Authentication bypass / Basic / Data extraction / Blind | 2 / 3 / 2 / 2 | manifest `category` |
| Error-based / XPath 1.0 techniques / Second-order / XML APIs | 2 / 2 / 2 / 2 | manifest `category` |
| REST API / SOAP API / GraphQL API | 17 / 16 / 16 | manifest `category` |
| REST API labs per technique | Authentication bypass 2, Basic injection 2, Data extraction 3, Blind injection 2, Error-based injection 2, XPath 1.0 techniques 2, Second-order injection 2, XML API injection 2 | manifest `technique` |
| SOAP API labs per technique | Authentication bypass 2, Basic injection 2, Data extraction 2, Blind injection 2, Error-based injection 2, XPath 1.0 techniques 2, Second-order injection 2, XML API injection 2 | manifest `technique` |
| GraphQL API labs per technique | Authentication bypass 2, Basic injection 2, Data extraction 2, Blind injection 2, Error-based injection 2, XPath 1.0 techniques 2, Second-order injection 2, XML API injection 2 | manifest `technique` |
| Beginner / Intermediate / Advanced / Very Hard / Insane | 12 / 15 / 15 / 12 / 12 | manifest `difficulty` |
| Engines | libxml2 2.14.6 via lxml 6.2.1 (24 labs), JDK 21.0.13 JAXP (22), PHP 8.4.27 DOMXPath on libxml2 2.9.14 (20) | manifest `engine`, measured in the images |
| XPath version | 1.0 for every lab | manifest `engine.xpath_version` |
| Labs whose secure build uses variable binding | 46 (lxml and JAXP); the 20 DOMXPath labs use constant expressions or `DOMXPath::quote()` literals | manifest `engine.variable_binding` |
| Labs that show the built XPath in the dashboard | 12 (the Beginner labs) | manifest `academy.show_query_log` |
| Hints per lab | 3–5, revealed one at a time | manifest `hints` |
| CWE | CWE-643 for every lab (no XXE, so no CWE-611) | manifest `cwe` |

## Validation

| Value | Amount | Source |
|---|---|---|
| Target account passwords (AUTH-01, AUTH-02) | 24 random characters per reset, never shown | manifest `secrets` |
| Release, recovery and codename (BLIND-01, ERR-02, XP-01) | 8 characters from 32 symbols (`A–Z`, `2–9`, no `I O 0 1`) per reset | manifest `secrets` |
| Temporary password and passphrase (BLIND-02, XP-02, GQL-04) | 8 characters from 32 symbols (`a–z`, `2–9`, no `l o`) per reset | manifest `secrets` |
| References (EXT-01, EXT-02, ERR-01, API-01, REST-03, REST-04, REST-06) | prefix + 10 characters from 32 symbols per reset | manifest `secrets` |
| Release code and passphrase (REST-05, REST-09) | 8 characters from 32 symbols (`A–Z`, `2–9`, no `I O 0 1`; REST-09 after `SPX-`) per reset | manifest `secrets` |
| Partner API PIN (REST-02) | 8 digits from `1–9` per reset | manifest `secrets` |
| SOAP values (SOAP-02 password; SOAP-03 `LHR-`, SOAP-05 `TRF-` references; SOAP-04 payroll PIN; SOAP-07 release key) | 24 characters from 56 symbols; prefix + 10 from 32 symbols; 8 digits; 8 from 32 symbols | manifest `secrets` |
| GraphQL values (GQL-02 release code; GQL-03 partner PIN; GQL-05 `MTC-` policy number, GQL-08 `BRF-` access phrase) | 8 from 32 symbols; 8 digits from `1–9`; prefix + 10 from 32 symbols | manifest `secrets` |
| Very Hard and Insane values (REST-VH-01, REST-VH-02, REST-VH-04, REST-INS-01, REST-INS-02, REST-INS-03, REST-INS-04, SOAP-VH-01, SOAP-VH-02, SOAP-VH-04, SOAP-INS-01, SOAP-INS-02, SOAP-INS-03, SOAP-INS-04, GQL-VH-01, GQL-VH-02, GQL-INS-01, GQL-INS-02, GQL-INS-03, GQL-INS-04) | 10 characters from 32 symbols; 6 digits; 8 characters from 32 lower-case symbols; 8 characters from 32 symbols; 8 digits; `BFK-` + 12 characters from 32 symbols; `BPK-` + 12 characters from 32 symbols; `BSK-` + 10 characters from 32 symbols; `DLG-` + 8 digits; `DLK-` + 12 characters from 32 symbols; `DSP-` + 10 characters from 32 symbols; `FAC-` + 10 characters from 32 symbols; `FCR-` + 10 characters from 32 symbols; `LMA-` + 10 characters from 32 symbols; `RBK-` + 12 characters from 32 symbols; `RDK-` + 10 characters from 32 symbols; `RK-` + 10 characters from 32 symbols; `RR-` + 10 characters from 32 symbols; `SC-` + 10 characters from 32 symbols; `WOA-` + 10 characters from 32 symbols | manifest `secrets` |
| Completion rules | session-as, record-exposure, value-disclosure, blind-use | manifest `completion.type`, validator |
| Values typed into an input | never count (checked per field and joined) | validator (value-disclosure rule) |
| Attempts on the actions that take an extracted code, PIN or reference (forms and API operations: release, recovery, activation, briefing, archive, claim, override and the like) | 10 per 5 minutes per lab, both builds | data services (rate limiter) |

## Timing and limits

| Value | Amount | Source |
|---|---|---|
| Validator reconciler (reseeds restarted services) | every 5 s | validator |
| SO-02 report scheduler | every 2 s | crm service |
| Dashboard status poll | every 3 s | academy `academy.js` |
| Portal session lifetime | 8 h | portal |
| XML request body limit | 64 KB (gateway, portal and data services) | `services/gateway/nginx.conf`, services |
| GraphQL username check (`usernameAvailable`) | 10 requests a minute per caller, at most 60 uses in one request | `services/portal/nexacorp/graphql/workplace.people.json` |
| GraphQL credit check (`creditCheck`, Partner API) | 3 requests a minute per caller, at most 10 uses in one operation | `services/portal/nexacorp/graphql/partners.hard-crm.json` |
| GraphQL batch | at most 10 operations per request | `services/portal/nexacorp/views/graphql.py` |
| XML dataset limit | 4 MB per document | data services' parsers |
| JAXP expression limits | 10 groups, 100 operators per expression (JDK 21 defaults) | crm regression tests |
| Container memory limits | 1,536 MB in total | `docker-compose.yml` |

## Network

| Value | Amount | Source |
|---|---|---|
| NexaCorp Portal | `127.0.0.1:8780` | `.env.example` |
| Training dashboard | `127.0.0.1:8790` | `.env.example` |
| Range subnets | `172.30.80.0/24`–`172.30.83.0/24` | `.env.example` |
| Test project subnets | `172.30.86.0/24`–`172.30.89.0/24` | `nexacorp` (test) |
