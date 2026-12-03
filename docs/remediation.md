# Remediation

Every lab ships a **secure implementation** next to the vulnerable one, in the same image. The dashboard's *Run
against the patched build* switches the lab to it, so you can replay your request and watch it fail while the
feature keeps working. The two implementations accept the same legitimate input and return the same legitimate
output; the regression tests check that parity.

No secure implementation relies on input filtering as its main defence. The main defence is always one of:
variable binding (lxml, JAXP), a constant server-controlled expression (PHP), an allowlisted mapping from request
fields to fixed expressions, or authorization enforced in code after selection. Type and format validation is a
second layer, never the first.

## General rules

### 1. Bind values as XPath variables where the engine supports it

The expression is a constant written by the developer; user input arrives as the value of a `$variable` and can
never become syntax. lxml and JAXP both support this.

**Python (lxml):**

```python
from lxml import etree

ACCOUNT = etree.XPath("/identity/accounts/account[username=$u and @status='active']", regexp=False)

nodes = ACCOUNT(doc, u=username)      # compiled once; the value is passed as a keyword argument
```

`doc.xpath("…[username=$u]", u=username)` works too. Compiling with `etree.XPath` once, at import time, makes it
obvious that the expression contains no input.

**Java (JAXP):**

```java
XPath xp = XPathFactory.newDefaultInstance().newXPath();
Map<String, Object> vars = Map.of("email", email);
xp.setXPathVariableResolver(name -> vars.get(name.getLocalPart()));

NodeList nodes = (NodeList) xp.evaluate(
        "/crm/portal-accounts/account[email=$email and @status='active']", doc, XPathConstants.NODESET);
```

Bind numbers as numbers (`Double`), not as strings, so comparisons behave numerically. `XPath` objects are not
thread-safe: create one per call.

.NET's `System.Xml.XPath` can bind variables too, through a custom `XsltContext`; the principle is the same.

### 2. In PHP, keep input out of the expression, or quote it with `DOMXPath::quote()`

`DOMXPath` has no variable binding. Two safe patterns:

```php
// a) Constant expression, comparison in PHP
foreach ($xpath->query("/intranet/departments/department[@published='true']") as $department) {
    if ($department->getAttribute('code') === $code) {
        return $department;
    }
}

// b) A literal built by the engine's own API (PHP 8.4+)
$expression = '/registry/document[contains(concat(title," ",keywords),' . DOMXPath::quote($q) . ')]';
```

`DOMXPath::quote()` returns `'value'`, `"value"`, or a `concat()` of both kinds of literal when the value holds
both quote characters. On older PHP versions, use an equivalent helper with its own tests (this range ships one,
`xpath_literal()`, as a fallback). Never call `registerPhpFunctions()`, and never pass input to
`registerNamespace()`.

### 3. Keep the structure of the expression on the server

Values can be bound; **syntax cannot**. A location step, an axis, a field path, an operator or a whole predicate
taken from a request can never be made safe by escaping. Map the user's choice to a server-owned expression:

```python
SECTIONS = {
    "contact":    etree.XPath("/directory/employee[@id=$id]/contact/*"),
    "employment": etree.XPath("/directory/employee[@id=$id]/employment/*"),
    "skills":     etree.XPath("/directory/employee[@id=$id]/skills/*"),
}
query = SECTIONS.get(section)          # anything else has no expression at all
```

### 4. Offer an allowlisted query model instead of a query language

If users really need flexible filters, parse a small grammar (fields, operators, literals, `and`/`or`,
parentheses), check every field against an allowlist, and assemble the XPath from fixed fragments with quoted or
bound values. Never accept XPath fragments, however they are filtered.

### 5. Enforce authorization in code

A condition inside the query (`@listed='true'`, `@classification!='restricted'`) is not access control: it sits in
the same expression as the input, so the input can override it. Select, then check each result in code against
the caller's rights. Authorization of the *results* does not stop a blind leak, though (BLIND-01): the query must
also be safe.

### 6. Validate type and format as a second layer

Parse numbers as numbers (with a range), accept enumerations only from their fixed list, check codes and usernames
against a pattern, and validate XML requests against a local XSD after parsing. This narrows what reaches the
query but is never the reason it is safe.

### 7. Return generic errors

Show users a generic message with an incident id and keep the exception and the expression in the server log.
Make an evaluation error indistinguishable from "no match" wherever the answer itself is sensitive (sign-in,
recovery, lookups).

### 8. Treat stored data as untrusted at every sink

Data that was stored safely is still user input when a dashboard, report or scheduled job reads it back. Use the
same bound query builder for previews, runners and jobs, and validate stored criteria against reference data when
they are saved.

### 9. Keep credentials and secrets out of queries and queried documents

Look an account up by a bound identifier and check the password in code with a constant-time comparison. Store
passwords with a slow, salted key-derivation function, and temporary passwords and recovery codes only as hashes
with an expiry. Keep confidential branches out of documents that public features query.

### 10. Why denylists and filters fail

* **XPath has no escape sequence.** Doubling a quote (`''`) or adding a backslash does not escape it; it produces
  a syntax error or a different expression.
* **Many contexts need no quote.** Numeric values, path steps and whole predicates are injectable without one.
* **The language has many spellings.** Axes (`following::`, `preceding::`) reach other records without `/`;
  `concat()` builds any string; `translate()` changes case. XP-02's denylist forbids `/` and `|` and is still
  bypassed.
* **Layers decode.** URL encoding, and in XML requests predefined entities and character references, are removed
  *after* a raw-input filter has looked. API-02's filter checks the bytes, the XPath receives the decoded text.
* **Lowercasing or length limits change nothing structural.** EXT-02 lowercases its input and is still
  injectable.

### 11. Harden the XML parser too

XPath injection and XXE are different flaws, and the fix for one does not fix the other. See
[xml-parser-security.md](xml-parser-security.md).

## Lab by lab

`{…}` marks a value inserted by the vulnerable code. The source of both implementations is shown on each lab's
page in the dashboard.

### AUTH-01 · Employee sign-in (lxml)

**Vulnerable:**

```text
/identity/accounts/account[username='{username}' and password-hash='{sha256(password)}' and @status='active']
```

The first account selected gets the session.

**Secure:**

```python
ACCOUNT_BY_USERNAME = etree.XPath("/identity/accounts/account[username=$u and @status='active']", regexp=False)

nodes = ACCOUNT_BY_USERNAME(doc, u=username)
if len(nodes) != 1:
    return None
stored = nodes[0].findtext("password-hash")
if not stored or not hmac.compare_digest(stored.encode(), legacy_hash(password).encode()):
    return None
```

**Remediation:** bind the username as `$u`; verify the password in code with a constant-time comparison; give the
same message for unknown users and wrong passwords; migrate the legacy unsalted SHA-256 to a slow, salted KDF.

### AUTH-02 · Customer portal sign-in (JAXP)

**Vulnerable:**

```text
count(/crm/portal-accounts/account[email='{email}' and password-hash='{sha256(password)}' and @status='active']) = 1
```

then the same expression selects the account. The only check on the e-mail is that it contains `@`.

**Secure:**

```text
/crm/portal-accounts/account[email=$email and @status='active']
```

with `$email` supplied by an `XPathVariableResolver`. Exactly one account must match, and the password is compared
in Java in constant time (`MessageDigest.isEqual`).

**Remediation:** bind the e-mail; compare the password in code. A result-count check limits the *shape* of the
result, not who chooses it, so it is not a defence against injection.

### INJ-01 · Employee directory (lxml)

**Vulnerable:**

```text
/directory/employee[@listed='true' and contains(name/display,'{q}')]
```

**Secure:**

```python
LISTED_BY_NAME = etree.XPath("/directory/employee[@listed='true' and contains(name/display, $q)]", regexp=False)

found = LISTED_BY_NAME(doc, q=q[:100])
employees = [emp for emp in found if emp.get("listed") == "true"]   # visibility enforced again in code
```

**Remediation:** bind `q`; enforce visibility in code after selection, not only inside the query string; cap the
input length.

### INJ-02 · Department lookup (DOMXPath)

**Vulnerable:**

```text
/intranet/departments/department[@code='{code}' and @published='true']      → first node only
```

**Secure:** a constant expression, with the code compared in PHP:

```php
if (preg_match('/^[A-Z]{2,10}$/', $code) !== 1) {       // second layer only
    return null;
}
foreach ($xpath->query("/intranet/departments/department[@published='true']") as $department) {
    if ($department->getAttribute('code') === $code) {
        return $department;
    }
}
```

**Remediation:** DOMXPath cannot bind variables, so keep user input out of the expression entirely; otherwise
insert it only through `DOMXPath::quote()`. Showing only the first match does not limit what an injected predicate
selects.

### INJ-03 · Project portfolio year filter (JAXP)

**Vulnerable:**

```text
/crm/portfolio/project[@classification='internal' and @status='{status}' and @fiscal-year={year}]
```

`status` comes from a fixed list; `year` is placed **unquoted**.

**Secure:**

```text
/crm/portfolio/project[@classification='internal' and @status=$status and @fiscal-year=$year]
```

The year is parsed with `Integer.parseInt` and must be between 2018 and 2030; it is bound as a number. Restricted
projects are removed in code unless the viewer is an executive.

**Remediation:** parse and range-check numeric input, bind values of every type, and enforce classification in
code. Escaping quotes would not have helped: there were none.

### EXT-01 · Employee profile tabs (lxml)

**Vulnerable:**

```text
/directory/employee[@id='{employee_id}']/{section}/*
```

The route only accepts employee ids of the form `E` followed by four digits, but `section` becomes a location-path
step.

**Secure:** each tab maps to a fixed, compiled expression with the id bound:

```python
SECTIONS = {
    "contact":    etree.XPath("/directory/employee[@id=$id]/contact/*"),
    "employment": etree.XPath("/directory/employee[@id=$id]/employment/*"),
    "skills":     etree.XPath("/directory/employee[@id=$id]/skills/*"),
}
```

An unknown section returns *not found*. Compensation, HR records and access data have no expression at all, so no
viewer can reach them through this page.

**Remediation:** map user choices to server-owned expressions; never splice path syntax; bind the employee id.

### EXT-02 · Customer search (JAXP)

**Vulnerable:**

```text
/crm/customers/customer[contains(translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'{lower(q)}')]
```

A generic renderer then shows the type, name and a summary of **any** node returned.

**Secure:**

```text
/crm/customers/customer[contains(translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'), $q)]
```

`$q` is bound, and the renderer accepts only `customer` elements and renders allowlisted fields.

**Remediation:** bind values; check the type of every result before rendering it; render from an allowlist.

### BLIND-01 · Document search (DOMXPath)

**Vulnerable:**

```text
/registry/document[contains(concat(title,' ',keywords),'{q}')]
```

The results are then filtered by the viewer's clearance in PHP, and errors are shown as an empty result.

**Secure:**

```php
$expression = "/registry/document[contains(concat(title,' ',keywords)," . DOMXPath::quote($q) . ")]";
```

The structure is fixed, the value enters only as a literal made by the engine's own API, and the clearance check
stays in code.

**Remediation:** quote or bind values; never let input supply syntax. Filtering the results was correct but not
enough: the predicate could still test any node in the document, and whether results appeared leaked it.

### BLIND-02 · Username availability (lxml)

**Vulnerable:**

```text
boolean(/directory/accounts/account[username='{username}'] | /directory/onboarding/request[username='{username}'])
```

The answer is JSON `{"available": …}`; an XPath error reads as "taken".

**Secure:**

```python
USERNAME_TAKEN = etree.XPath(
    "boolean(/directory/accounts/account[username=$u] | /directory/onboarding/request[username=$u])",
    regexp=False)
USERNAME_FORMAT = re.compile(r"[a-z][a-z0-9.\-]{2,30}")       # second layer, checked first
```

**Remediation:** bind the username. Store temporary credentials only as hashes with an expiry, never in clear
text in a document other features query.

### ERR-01 · Revenue analytics (JAXP)

**Vulnerable:**

```text
/crm/customers/customer[@segment='{segment}' and @status='active']/billing/annual-value
```

Every selected node is converted with `Double.parseDouble()`, and exceptions (with the expression) are shown in a
*Technical details* panel.

**Secure:**

```text
/crm/customers/customer[@segment=$segment and @status='active']/billing/annual-value
```

* `segment` must be one of `Standard`, `Silver`, `Gold` or `Strategic`, and is bound as `$segment`;
* only `annual-value` elements are converted;
* failures return *Report unavailable (incident NCX-…)*, with the details in the service log only.

**Remediation:** bind values; type-check results before converting them; return generic errors with an incident
id; keep diagnostics server-side.

### ERR-02 · Password recovery (JAXP)

**Vulnerable:**

```text
/crm/portal-accounts/account[number='{number}' and contact-email='{email}']
```

The normal answer is always the same message, but an evaluation error becomes an HTTP 500.

**Secure:**

```text
/crm/portal-accounts/account[number=$number and contact-email=$email]
```

Both values are bound. An evaluation error is logged and answered with the **same** message as a match or a miss.

**Remediation:** bind values; treat errors exactly like "no match"; store recovery codes only as hashes with an
expiry.

### XP-01 · Organisation chart (lxml)

**Vulnerable:**

```text
/organization//unit[@code='{unit}']
```

The page shows the unit or *not found*; errors look like *not found*.

**Secure:**

```python
UNIT_BY_CODE = etree.XPath("/organization//unit[@code=$code]", regexp=False)
UNIT_CODE = re.compile(r"[A-Z]{2,10}")                         # second layer, checked first
```

**Remediation:** bind the code. Keep confidential branches out of documents that public features query: separate
the data, so that even a future flaw cannot reach it.

### XP-02 · Document expert search (DOMXPath)

**Vulnerable:**

```text
/registry/document[@classification!='restricted'][{filter}]
```

The filter is rejected only if it contains `/`, `|`, `document(` or `doc(`.

**Secure:** the filter is **parsed** by a small grammar and the XPath is assembled from fixed fragments:

```text
expr := term (("and" | "or") term)*
term := "(" expr ")" | "not" "(" expr ")"
      | ("contains" | "starts-with") "(" field "," string ")"
      | field ("=" | "!=" | "<" | "<=" | ">" | ">=") (string | number)
field := type | owner | title | keywords | version | status | department | updated
```

Every string is inserted as a `DOMXPath::quote()` literal, nesting depth is limited, and anything else is refused.
The restricted classification is applied outside the user's part of the expression.

**Remediation:** never accept query-language fragments; offer a parsed, allowlisted query model. A denylist cannot
describe a language this expressive: axes reach other records without `/`.

### SO-01 · Saved searches (lxml)

**Vulnerable** (the dashboard widget's runner, not the save form):

```text
/directory/employee[@listed='true' and department/@ref='{department}' and contains(name/display,'{keyword}')]
```

Saving is safe in both builds: the search is stored with `etree.SubElement(…).text`, the department must be one of
the 14 unit codes, and the form's preview already uses bound variables.

**Secure:**

```python
SEARCH = etree.XPath("/directory/employee[@listed='true' and department/@ref=$dept"
                     " and contains(name/display, $k)]", regexp=False)

found = SEARCH(doc, dept=department, k=keyword)
employees = [emp for emp in found if emp.get("listed") == "true"]
```

**Remediation:** treat stored data as untrusted at every sink; share one safe, bound query builder between the
preview and the runner.

### SO-02 · Report builder (JAXP)

**Vulnerable** (the scheduler thread that executes queued runs):

```text
/crm/customers/customer[@region='{region}' and @segment='{segment}' and not(@watchlist='true')]
```

The report definition was stored safely (`createElement`, `setTextContent`); the scheduler concatenates it later.

**Secure:**

* when the report is saved, the region must be one of the reference codes `UKI`, `EMEA`, `NA` or `APAC`;
* the runner binds both values:
  `/crm/customers/customer[@region=$region and @segment=$segment and not(@watchlist='true')]`;
* watch-list customers are removed in code as well.

**Remediation:** validate stored configuration against reference data at save time; bind values in every job;
give background jobs least-privilege scoping in code.

### API-01 · Employee lookup API (lxml)

**Vulnerable:**

```text
/directory/employee[@listed='true' and department/@ref='{department}']
```

then, for every employee and every requested field, `string({path})`, with the path taken from
`<field path="…"/>`.

**Secure:**

```python
EMPLOYEES_IN = etree.XPath("/directory/employee[@listed='true' and department/@ref=$dept]", regexp=False)
FIELDS = {
    "name/display":  etree.XPath("string(name/display)"),
    "title":         etree.XPath("string(title)"),
    "department":    etree.XPath("string(department)"),
    "contact/email": etree.XPath("string(contact/email)"),
    "contact/phone": etree.XPath("string(contact/phone)"),
    "location":      etree.XPath("string(location)"),
}
```

A field name is a key into the allowlist and is never evaluated; an unknown field gets a 400 XML error. The request
is validated against a local XSD first, and the department is bound as `$dept`.

**Remediation:** never evaluate client-supplied expressions; map documented field names to server-owned
expressions; validate requests against a local schema that is never loaded from the network.

### API-02 · Document search API (DOMXPath)

**Vulnerable:**

```text
/registry/document[@classification='{classification}' and contains(keywords,'{keywords}')]
```

Before parsing, a "request inspection" rejects raw bodies containing `'`, the words `or` or `and`, or `|`. The
parser then decodes predefined entities and character references, and the decoded keywords are concatenated.

**Secure:**

```php
$expression = '/registry/document[@classification=' . DOMXPath::quote($classification)
    . ' and contains(keywords,' . DOMXPath::quote($keywords) . ')]';
```

The decoded request is first validated against a local XSD (`schemas/document-search.xsd`, read from the image),
and documents above the caller's clearance are removed in code. The secure build does not depend on the denylist.

**Remediation:** validate and encode **after** decoding, at the sink; insert values only as quoted literals;
authorize results in code. This is XPath injection, not XXE: see
[xml-parser-security.md](xml-parser-security.md#xpath-injection-is-not-xxe).

## REST API labs

The REST labs (PLAN §13) teach the same techniques through the Workplace REST API. The general rules above apply
unchanged; the API adds its own lessons: validate every entry point (path segments, cursors, batch sub-requests,
every accepted content type), enforce the types the API documents, switch retired versions off, and never publish
an endpoint by hiding it from the OpenAPI document.

### REST-01 · Site directory (Workplace API v2) (lxml)

**Vulnerable:**

```text
/directory/employee[@listed='true' and location/@site='{site}']
```

**Secure:** The site must be a known site code, and it reaches a compiled expression only as the bound $site.

```text
/directory/employee[@listed='true' and location/@site=$site] (site in LDN-CW, MAN, TOR)
```

**Root cause:** A path parameter is still user input: it is URL-decoded and concatenated into the expression.

**Remediation:** validate path parameters against the known values (site codes); bind the value as an XPath variable; keep visibility rules out of the part of the expression that user input can reach.

### REST-02 · Partner sign-in (Workplace API v2) (JAXP)

**Vulnerable:**

```text
/crm/portal-accounts/account[number='CA-{account}' and api-access/@pin={pin} and api-access/@enabled='true' and @status='active']
```

**Secure:** Only JSON integers are accepted (strings, booleans and floats are refused), and both values are bound as $number and $pin.

```text
/crm/portal-accounts/account[number=$number and number(api-access/@pin)=$pin and api-access/@enabled='true' and @status='active']
```

**Root cause:** Type checks were relaxed for older clients: a JSON string is accepted where the API declares an integer, and it lands in an unquoted position.

**Remediation:** enforce the declared JSON types (reject strings for integer fields); bind values as XPath variables; compare secrets in code with a constant-time comparison.

### REST-03 · Department profile with field selection (Workplace API v2) (DOMXPath)

**Vulnerable:**

```text
string({field}) evaluated from /intranet/departments/department[@code=…], for each comma-separated field
```

**Secure:** Field names are keys into an allowlist of server-owned expressions; an unknown field is a 400.

```text
FIELDS[field] (name, head, location, mission, cost-centre), each a fixed string(…) expression
```

**Root cause:** A field-selection parameter is used as part of the expression instead of as a key into known fields.

**Remediation:** map documented field names to server-owned expressions; reject unknown fields with 400; keep values that need authorisation out of the documents a lookup API can reach.

### REST-04 · Customer balance, API v1 (retired) beside v2 (JAXP)

**Vulnerable:**

```text
string(/crm/customers/customer[@id='{customer}']/billing/annual-value), then Long.parseLong
```

**Secure:** The customer id is validated and bound as $id, the value is read from a known element, and errors are generic.

```text
/crm/customers/customer[@id=$id] (C-\d{5}), billing/annual-value read in Java
```

**Root cause:** A retired version kept running with the old concatenated query and a framework error handler that returns exception messages.

**Remediation:** switch retired API versions off at the gateway, and monitor for calls to them; bind values as XPath variables; return generic errors; log the details server-side.

### REST-05 · Document feed with cursor pagination (Workplace API v2) (DOMXPath)

**Vulnerable:**

```text
/registry/document[type='{t}' and @classification!='restricted'] (t from the decoded cursor)
```

**Secure:** The cursor's fields are validated again (type from the list, offset a non-negative integer) and the type is quoted with DOMXPath::quote().

```text
/registry/document[type=quote(t) and @classification!='restricted'] (t in the type list)
```

**Root cause:** Data the server once wrote is trusted when it comes back from the client: the cursor is only encoded, not protected or validated.

**Remediation:** validate cursor contents like any other input, or sign cursors (HMAC) and keep the state server-side; quote values with DOMXPath::quote() (the engine has no variable binding); rate-limit the code entry, as the release endpoint does.

### REST-06 · Employee cards and batch requests (Workplace API v2) (lxml)

**Vulnerable:**

```text
/directory/employee[@id='{id}' and @listed='true']/*[self::name or self::title or self::department or self::contact]
```

**Secure:** Batched sub-requests go through the same route table and id validation as single requests, and the id is bound as $id.

```text
the same path with @id=$id, after the E\d{4} check
```

**Root cause:** Validation lives in the HTTP route, and a second entry point (the batch dispatcher) calls the query function directly.

**Remediation:** put validation where the query is built, or dispatch batched requests through the normal routing; bind values as XPath variables; render only known fields, never whatever node the query returned.

### REST-07 · Territory and pipeline (Workplace API v2) (JAXP)

**Vulnerable:**

```text
/crm/customers/customer[@region='{stored territory}' and @watchlist='false']
```

**Secure:** The region is checked against the region list when written and when read, and bound as $region.

```text
/crm/customers/customer[@region=$region and @watchlist='false'] (region in UKI, EMEA, NA, APAC)
```

**Root cause:** Stored data is treated as trusted server data, although the client chose it and it was saved without checks.

**Remediation:** validate values when they are stored (the region list), and again when they are used; bind stored values as XPath variables like any other input; treat everything a client could have written as untrusted.

### REST-08 · Document search with JSON, form and XML bodies (Workplace API v2) (DOMXPath)

**Vulnerable:**

```text
/registry/document[@classification!='restricted' and contains(keywords,'{keywords}') and type='{type}']
```

**Secure:** One validator for every content type, DOMXPath::quote() literals, and documents above the caller's clearance removed in code.

```text
the same predicate with DOMXPath::quote() literals, after validation, then a clearance filter
```

**Root cause:** Validation was written per body format, and the legacy XML format was forgotten.

**Remediation:** validate after parsing, in one place, for every accepted content type; stop accepting body formats the API no longer documents; quote values with DOMXPath::quote(); filter results by clearance in code.

### REST-09 · Internal headcount metric and succession briefings (Workplace API v2, undocumented) (lxml)

**Vulnerable:**

```text
count(/directory/employee[{where}])
```

**Secure:** The endpoint takes only the documented department and site filters, bound as $dept and $site; where is refused.

```text
count(/directory/employee[@listed='true' and ($dept='' or department/@ref=$dept) and ($site='' or location/@site=$site)])
```

**Root cause:** An internal endpoint takes a raw predicate, and hiding it from the published document is not access control.

**Remediation:** never accept expressions from clients; offer named filters; publish and protect every route the API serves; remove internal ones from public deployments; bind filter values as XPath variables.

## SOAP API labs

The SOAP labs teach the same techniques through four SOAP services. Their own lessons: the SOAPAction and the
binding (1.1 or 1.2) must not change which checks run; validate the parsed values, not the raw envelope (CDATA,
character references and namespaces all change the raw text without changing the value); keep fault details
generic; and authenticate WS-Security tokens in code, not in the query.

### SOAP-01 · HR Directory SOAP service: FindEmployees (lxml)

**Vulnerable:**

```text
/directory/employee[@listed='true' and department/@ref='{departmentCode}' and contains(name/display,'{nameContains}')]
```

**Secure:** The department code must be one of the business units, and both values reach a compiled expression only as $d and $n.

```text
/directory/employee[@listed='true' and department/@ref=$d and contains(name/display, $n)]
```

**Root cause:** A SOAP body element is user input like any form field; parsing it as XML does not make the text safe to paste into an expression.

**Remediation:** validate values against the WSDL types (the department code is an enumeration); bind values as XPath variables; drop unlisted records in code as well.

### SOAP-02 · Partner account statements (PartnerBilling SOAP service) (JAXP)

**Vulnerable:**

```text
/crm/integrations/service-accounts/account[username='{Username}' and password-hash='{sha256(Password)}' and @enabled='true']
```

**Secure:** The username is bound as $username, exactly one enabled account must match, and the password hash is compared in Java in constant time.

```text
/crm/integrations/service-accounts/account[username=$username and @enabled='true'], then a constant-time hash comparison in Java
```

**Root cause:** The WS-Security handler builds the account lookup by concatenating the Username, so the token's owner is chosen by the expression the client wrote.

**Remediation:** bind the username as an XPath variable; check the password in code with a constant-time comparison, and require exactly one account; store integration secrets with a slow, salted KDF, or use certificates (X.509 tokens) for machine accounts.

### SOAP-03 · Records Registry SOAP service: GetDocuments (DOMXPath)

**Vulnerable:**

```text
/registry/document[(@id='{id1}' or @id='{id2}' …) and @classification!='restricted']
```

**Secure:** Each id must have the document id format and enters the expression only as a DOMXPath::quote() literal; documents outside the integration's scope are removed in code as well.

```text
/registry/document[(@id=quote(id1) or …) and @classification!='restricted'] (each id DOC-\d{4}-\d{4}), then a scope filter in code
```

**Root cause:** Each item of an array parameter is concatenated into its own comparison; a quote and a closing parenthesis in one item end the group, and the restricted filter after it no longer covers what came before.

**Remediation:** validate every item of an array parameter against the expected format (document ids); insert values only as DOMXPath::quote() literals (DOMXPath has no variable binding); enforce the integration's scope in code, not only in the expression.

### SOAP-04 · HR Directory SOAP service: VerifyEmployee (2023 and 2019 actions) and GetPayslip (lxml)

**Vulnerable:**

```text
boolean(/directory/employee[@id='{employeeId}' and personal/date-of-birth='{dateOfBirth}']) (2019 handler)
```

**Secure:** The 2019 action runs the same validated handler as the 2023 one: employeeId and dateOfBirth are checked, then bound as $id and $dob.

```text
boolean(/directory/employee[@id=$id and personal/date-of-birth=$dob]) (one handler for both actions)
```

**Root cause:** An old SOAPAction kept for a migration still reaches old code: the fix was applied to the 2023 handler only.

**Remediation:** route every action that is still served to the current, validated handler, and retire old actions on a date; bind values as XPath variables; rate-limit and monitor identity checks, which are yes/no oracles by design.

### SOAP-05 · Invoice totals for the ERP (CustomerAccounts SOAP service) (JAXP)

**Vulnerable:**

```text
/crm/customers/customer[@id='{customerId}']/billing/invoices/invoice[@status='{status}']/@amount (each node parsed with BigDecimal)
```

**Secure:** The status must be paid, open or overdue and is bound with the id as $id and $status; a value that cannot be read gives a generic fault without detail.

```text
/crm/customers/customer[@id=$id]/billing/invoices/invoice[@status=$status] (status in paid, open, overdue)
```

**Root cause:** The status is concatenated into the query, and the fault handler copies the value it could not convert into the SOAP fault's detail.

**Remediation:** validate enumerations against the schema (paid, open, overdue) before querying; bind values as XPath variables; return generic faults; log the details server-side.

### SOAP-06 · Records Registry SOAP service: SearchRecords (DOMXPath)

**Vulnerable:**

```text
/registry/document[@classification!='restricted' and contains(keywords,'{keywords}')]
```

**Secure:** The check runs on the parsed value (letters, digits, spaces, dots, dashes, underscores), the value enters the expression only as a DOMXPath::quote() literal, and restricted documents are removed in code.

```text
/registry/document[@classification!='restricted' and contains(keywords,quote(keywords))] (keywords validated after parsing), then a scope filter in code
```

**Root cause:** Validation runs on the raw message instead of the decoded value: XML has several ways to write the same text (CDATA sections, entities, character references), and the filter only knows some of them.

**Remediation:** validate after parsing, on the value that reaches the sink; insert values only as DOMXPath::quote() literals (DOMXPath has no variable binding); enforce the integration's scope in code, not only in the expression.

### SOAP-07 · Account search and escrow release (CustomerAccounts SOAP service) (JAXP)

**Vulnerable:**

```text
/crm/customers/customer[contains(name,'{companyName}')] (the first element named companyName, in any namespace)
```

**Secure:** Only criteria/companyName in the service namespace (the element the guard checked) is read, and its value is bound as $name.

```text
/crm/customers/customer[contains(name, $name)] (acc:criteria/acc:companyName only)
```

**Root cause:** The guard and the handler disagree about which element is the input: the guard checks the service namespace, the handler matches the local name in any namespace.

**Remediation:** read inputs by their qualified name (namespace and local name), the same way the guard does; bind values as XPath variables instead of filtering characters; keep secrets such as release keys out of documents that a search can reach.

### SOAP-08 · HR Directory SOAP service: UpdateDirectoryProfile and GetMyTeam (SOAP 1.1 and 1.2 bindings) (lxml)

**Vulnerable:**

```text
/directory/employee[@listed='true' and department/@ref='{own department}' and contains(title,'{stored teamFilter}')]
```

**Secure:** One validator for both bindings when the filter is written, and the stored filter is bound as $filter when GetMyTeam reads it.

```text
/directory/employee[@listed='true' and department/@ref=$dept and contains(title, $filter)]
```

**Root cause:** Validation lives in one binding's code path, and stored data is trusted when it is read back.

**Remediation:** validate after parsing, in one place, for every binding and content type; bind stored values as XPath variables like any other input; treat everything a client could have written as untrusted at every sink.

## GraphQL API labs

The GraphQL labs teach the same techniques through the Workplace GraphQL API (`/graphql`) and the partner API
(`/partners/graphql`). Their own lessons: a resolver's arguments are inputs like any other, whatever the schema
says about their type (a custom scalar or an input object can carry anything a client writes); enforce limits per
field use, not per HTTP request, because aliases and batches put many uses in one request; turning introspection
off does not hide a schema while error messages still suggest field names; and keep evaluation errors out of
`extensions`.

### GQL-01 · Workplace GraphQL: department(code) { staff(search) } (lxml)

**Vulnerable:**

```text
/directory/employee[@listed='true' and department/@ref='{code}' and contains(name/display,'{search}')]
```

**Secure:** The staff resolver checks the department code again and binds both values as $code and $search; unlisted records are dropped in code as well.

```text
/directory/employee[@listed='true' and department/@ref=$code and contains(name/display, $search)]
```

**Root cause:** Only the root argument was typed. A nested field's argument is input like any other, and its resolver pasted it into the query.

**Remediation:** bind values as XPath variables in every resolver, nested ones included; give arguments the narrowest GraphQL type (enums, custom scalars with validation); drop unlisted records in code as well.

### GQL-02 · Workplace GraphQL: document(id) { metadata(key) } (DOMXPath)

**Vulnerable:**

```text
string(metadata/{key})   (evaluated from the document element)
```

**Secure:** The key must be one of the six exported metadata keys and enters the expression only as a DOMXPath::quote() literal compared with name(), so it can never become part of the path.

```text
string(metadata/*[name()=quote(key)])   (key from the allowlist language, audience, format, pages, source, review-cycle)
```

**Root cause:** The key is used as part of a location path instead of as a value. A path can contain .., predicates and absolute steps, so it reaches any node of the registry, whatever the parent document is.

**Remediation:** look keys up in an allowlist of the exported metadata names; insert values only as DOMXPath::quote() literals (DOMXPath has no variable binding), compared with name() rather than pasted as a step; do not count on a field being unused: introspection publishes every field and argument.

### GQL-03 · Partner API sign-in (Partner GraphQL mutation partnerLogin) (JAXP)

**Vulnerable:**

```text
/crm/portal-accounts/account[email='{email}' and api-access/@pin='{pin}' and @status='active'] (count() must be 1)
```

**Secure:** The e-mail address and the PIN are bound as $email and $pin, and exactly one active account must match.

```text
/crm/portal-accounts/account[email=$email and api-access/@pin=$pin and @status='active'] (exactly one match)
```

**Root cause:** The resolver builds the account lookup by concatenating the mutation's arguments, so the client's input decides which account the predicate selects. GraphQL's String type says nothing about what a string contains.

**Remediation:** bind the e-mail address and the PIN as XPath variables; keep the exactly-one rule, and compare the PIN in code too, in constant time; limit sign-in attempts per account and per caller.

### GQL-04 · Workplace GraphQL: usernameAvailable and activateAccount (lxml)

**Vulnerable:**

```text
boolean(/directory/accounts/account[username='{username}'] | /directory/onboarding/request[username='{username}'])
```

**Secure:** The username's format is checked, then it is bound as $u; the check answers only whether that exact username is taken.

```text
boolean(/directory/accounts/account[username=$u] | /directory/onboarding/request[username=$u])
```

**Root cause:** The username is pasted into the expression, and the rate limit counts HTTP requests while one request can carry many aliased checks.

**Remediation:** bind values as XPath variables, after a format check; limit per resolved field (or by query cost), not per HTTP request; cap aliases and batch sizes low; treat yes/no endpoints as oracles: rate-limit and monitor them.

### GQL-05 · Partner invoices and the invoice summary (Partner GraphQL) (JAXP)

**Vulnerable:**

```text
/crm/customers/customer[@id='{customer}']/billing/invoices/invoice[starts-with(@issued,'{period}')]/@amount (each node parsed with Double.parseDouble)
```

**Secure:** period must be a year or a month (^\d{4}(-\d{2})?$) and is bound with the customer id as $id and $period; an amount that cannot be read gives a generic error without detail.

```text
/crm/customers/customer[@id=$id]/billing/invoices/invoice[starts-with(@issued,$period)] (period ^\d{4}(-\d{2})?$)
```

**Root cause:** Leaving a field out of the documentation and turning introspection off does not hide it: validation still names it in suggestions. Its period argument is concatenated into the query, and the resolver's error handler copies the raw exception into extensions.detail.

**Remediation:** validate arguments (a year or a month) before querying, and bind them as XPath variables; return generic GraphQL errors and keep exception details in the server log; turn off field suggestions in production as well as introspection, and authorise every field: an undocumented field is still reachable.

### GQL-06 · Workplace GraphQL: saveWatch(input) and myWatches { matches } (DOMXPath)

**Vulnerable:**

```text
/registry/document[@classification!='restricted' and department='{department}' and contains(keywords,'{keywords}')]   (values read from the stored watch)
```

**Secure:** The criteria are validated when the watch is saved (a department code from the registry, plain keywords) and quoted with DOMXPath::quote() when it runs, so a watch stored before the fix is harmless too; restricted documents are removed in code.

```text
/registry/document[@classification!='restricted' and department=quote(department) and contains(keywords,quote(keywords))], criteria validated when saved, then a scope filter in code
```

**Root cause:** Stored data is trusted when it is read back. The values were never validated when the watch was saved, and the watch run pastes them into literals, so a quote in a stored value rewrites the query on every run.

**Remediation:** validate input objects field by field when they are written (known department codes, plain keywords); insert stored values only as DOMXPath::quote() literals when they are read; stored data is still input; enforce the reporting scope in code, not only in the expression.

### GQL-07 · Workplace GraphQL: searchDocuments(criteria: XMLCriteria!) (DOMXPath)

**Vulnerable:**

```text
/registry/document[(@classification='public' or … up to the caller's clearance) and contains(keywords,'{keywords}')]
```

**Secure:** The keywords are checked after parsing (letters, digits, spaces, dots, dashes, underscores), enter the expression only as a DOMXPath::quote() literal, and documents above the caller's clearance are removed in code.

```text
/registry/document[(clearance levels) and contains(keywords,quote(keywords))] (keywords validated after parsing), then a clearance filter in code
```

**Root cause:** The check runs on the encoded form and the query uses the decoded one. XML can write any character as a reference (&#39;, &#111;) or a predefined entity (&apos;), so a filter on the raw text never sees what reaches the query.

**Remediation:** validate after parsing, on the value that reaches the sink; insert values only as DOMXPath::quote() literals (DOMXPath has no variable binding); enforce clearance in code, not only in the expression.

### GQL-08 · Workplace GraphQL: employees(filter: JSON) and openBriefing (lxml)

**Vulnerable:**

```text
/directory/employee[@listed='true' and {key}='{value}' and …] (values quoted, keys pasted)
```

**Secure:** Filter keys must be one of title, department and location and only choose which bound variable is set; the expression is fixed and the values are bound.

```text
/directory/employee[@listed='true' and ($title='' or title=$title) and ($department='' or department=$department) and ($location='' or location=$location)]
```

**Root cause:** Only the values were treated as data. The keys of a client-supplied object were trusted as field names and became part of the expression.

**Remediation:** map keys through an allowlist of fields; never use a client-supplied name as a path; bind values as XPath variables; prefer a typed input object to a JSON scalar, so GraphQL validates the fields.

## Very Hard and Insane API labs

The Very Hard and Insane labs (PLAN §14) put the same bug behind realistic layers: filters and normalisation, weak
oracles, engine limits, unusual inputs and multi-step chains. None of those layers is the fix. In every one of them the
fix is the same as for the simpler labs: keep the input out of the expression (bind it as a variable, or quote it with
`DOMXPath::quote()` on DOMXPath), validate the value after every decoding step, and enforce access in code.

### REST-VH-01 · Facilities API: the door controllers' badge check and the facilities desk's emergency override (lxml)

**Why it is Very Hard:** Weak oracle: the badge check answers 204 or 404 with an empty or fixed body, and a filter that fails to evaluate is also 404, so each request gives one bit and errors look exactly like false; Unusual way in: the injectable value is the optional X-Badge-Zone header that only door controllers send; the site and badge in the path are validated.

**Vulnerable:**

```text
/directory/employee[@status='active' and location/@site='{site}' and access/@badge='{badge}' and access/zone/@ref='{zone}']
```

**Secure:** The zone header must be a zone code (2 to 4 capital letters) and reaches a compiled expression only as $zone, next to $site and $badge.

```text
/directory/employee[@status='active' and location/@site=$site and access/@badge=$badge and ($zone='' or access/zone/@ref=$zone)]
```

**Root cause:** The path values were validated because they come from people. The zone comes from the door controllers, so it was trusted and pasted into the query.

**Remediation:** bind every value as an XPath variable, headers included; validate header values against their format (a zone code), as the path values are; keep the oracle narrow, and rate-limit badge checks per caller as well as overrides.

### REST-VH-02 · Customer statements (Workplace REST API v2) (JAXP)

**Why it is Very Hard:** Layered defences: an API gateway rule set refuses |, //, or, and and concat( in the request, and from is limited to 96 characters, so the payload is a single short location path; Quirk to identify first: the error text (JAXP's misquoted-literal message and its JAXP0801001 group limit) shows the engine and its 10-group / 100-operator limits, and the selected node must fail Double.parseDouble to be echoed; Unusual way in: only requests with Accept: application/vnd.nexacorp.v1+json reach the old handler that returns the exception message; JSON clients get a generic error.

**Vulnerable:**

```text
/crm/customers/customer[@id='{id}']/billing/invoices/invoice/@amount[starts-with(../@issued,'{from}')] (each node parsed with Double.parseDouble; the v1 handler returns the exception message)
```

**Secure:** from must be a year or a month (^\d{4}(-\d{2})?$) and is bound as $from with the id as $id; an amount that cannot be read gives the generic error whatever the media type.

```text
/crm/customers/customer[@id=$id]/billing/invoices/invoice/@amount[starts-with(../@issued,$from)] (from ^\d{4}(-\d{2})?$)
```

**Root cause:** The statement query is built by concatenating from into a string literal, and the old handler that still serves the v1 media type returns exception messages to the client. The gateway's deny list only narrows the payload; it does not stop it.

**Remediation:** validate from as a year or a month and bind it as an XPath variable; return the same generic error for every media type; log the details server-side; retire old media types at the gateway on a published date instead of keeping their handlers; treat WAF rules as defence in depth, never as the fix.

### REST-VH-03 · Records import preview (Workplace API v2) (DOMXPath)

**Why it is Very Hard:** Layered defences: a pattern on JSON labels, a raw-text screen on vendor files (quotes, &apos;, &quot;, markup declarations, |, the words or, and, not), a 30-character limit on each decoded label and a department list all stand between the label and the query; Unusual way in: the injectable body is the scanning vendor's media type application/vnd.nexacorp.records+xml, listed only among the OpenAPI request body types.

**Vulnerable:**

```text
/registry/document[@classification!='restricted' and department='{department}' and starts-with(title,'{label}')]
```

**Secure:** One label pattern for every media type, applied after parsing; DOMXPath::quote() literals; restricted and above-clearance documents removed in code.

```text
the same predicate with DOMXPath::quote() literals, after the label pattern and the department list, then a clearance filter
```

**Root cause:** The screen inspects the raw XML before the parser decodes character references, and parsed vendor labels skip the pattern that JSON labels get.

**Remediation:** validate values after parsing, in one place, for every accepted media type; do not filter raw markup for dangerous characters; quote values with DOMXPath::quote(); filter restricted and above-clearance documents in code, not only in the query.

### REST-VH-04 · Skills matrix and certification vouchers (Learning & Development) (lxml)

**Why it is Very Hard:** Layered defences: every value passes an input rule (letters, digits, spaces and a short list of punctuation, no quote characters, at most 100 characters), so no string literal can be written and payloads stay short; Weak oracle: the matrix answers with a count only, and a filter that fails to evaluate counts nobody, so an error and a false condition look the same.

**Vulnerable:**

```text
count(/directory/employee[@listed='true' and skills/skill[.='{skill}' and @rank >= {min_level}]])
```

**Secure:** min_level must be 1, 2 or 3, and the skill and the level reach a compiled expression only as $skill and $min.

```text
count(/directory/employee[@listed='true' and skills/skill[.=$skill and @rank >= $min]])
```

**Root cause:** Refusing quote characters protects a value only while it sits inside quotes. The level is a number, so it was placed in the expression bare, where it can be followed by any expression.

**Remediation:** bind values as XPath variables; filtering characters is not a defence; parse numeric parameters as numbers (or an enumeration of the allowed levels) before using them; do not rely on an answer being 'only a count': a count is enough to read data one bit at a time.

### REST-INS-01 · Reseller access to the Workplace REST API (JAXP)

**Chain:** page: Admin > Integrations (leo.martins) lists the API clients without secrets: rsl-northwind-sync, Northwind Channel Partners' account sync, has partners:admin; the page names the token endpoint → REST: POST /api/v2/oauth/token with client_id=rsl-northwind-sync' or 'a'='b and any secret matches that one client; the portal issues a partners:admin access token → REST: GET /api/v2/partners/admin/accounts with the token: reseller RSL-07, its six accounts and its escrow agreement, ESC-RSL-0712 → REST: tier=x'] | //*[@id='ESC-RSL-0712 adds the escrow agreement to the result; the record serializer returns its per-reset release key.

**Vulnerable:**

```text
/crm/integrations/clients/client[@id='{client_id}' and secret-hash='{sha256(client_secret)}' and @status='active'] (exactly one match); then /crm/channel/reseller[@client='{client}']/account[@tier='{tier}']
```

**Secure:** The client id and the secret's hash are bound as $id and $hash, exactly one active client must match and the hash is compared again in constant time; tier must be Gold, Silver or Registered and is bound as $tier with the client as $client.

```text
/crm/integrations/clients/client[@id=$id and secret-hash=$hash and @status='active'] (exactly one, hash compared in constant time); /crm/channel/reseller[@client=$client]/account[$tier='' or @tier=$tier] (tier in Gold, Silver, Registered)
```

**Root cause:** Both lookups are built by concatenating request values into XPath. In the token endpoint that lets the client id remove the secret check; in the admin API it lets the tier add any node of the document to the answer, and the generic serializer returns whatever was selected.

**Remediation:** bind the client id, the hash and the tier as XPath variables; authenticate clients by looking up the client by id, then comparing the secret's hash in constant time; validate enumerations (tier) and serialize only the fields of the type you meant to return; limit token requests per client and alert on failed client authentication.

### REST-INS-02 · Email digests (Analytics) and the forecast unlock API (JAXP)

**Chain:** page: Analytics > Email digests (leo.martins) loads hard-crm-digests.js, which saves digests through POST /api/v1/digests[/{id}]; the documented POST /api/v2/digests refuses any other segment → REST: POST /api/v1/digests stores the segment as sent, for example Gold' and (<condition>) and 'a'='a → page: /analytics/digests/{id} counts the active customers of the stored segment and shows only the count: 12 when the condition is true, 0 when it is false. Updating the digest and reloading reads the FY2027 unlock code one answer at a time → REST: POST /api/v2/forecasts/FY2027/unlock with the code returns the board pack's per-reset reference.

**Vulnerable:**

```text
count(/crm/customers/customer[@segment='{stored segment}' and @status='active']) (the segment is stored by POST /api/v1/digests[/{id}] without validation)
```

**Secure:** Every route accepts only the four segments, and the preview binds the stored segment as $segment, so a value stored before the fix is compared as text.

```text
count(/crm/customers/customer[@segment=$segment and @status='active']) (segment in Standard, Silver, Gold, Strategic on every route)
```

**Root cause:** The v1 route that the page still calls skips the segment check that v2 has, and the preview trusts the stored value and concatenates it into XPath. Data already in the store is treated as safe.

**Remediation:** bind stored values as XPath variables when they are read back, not only when they arrive; validate on every route, including old versions, or retire the old versions; rate-limit and monitor repeated preview reloads and digest updates.

### REST-INS-03 · Records Centre boxes (Workplace API v2) (DOMXPath)

**Chain:** REST: GET /api/v2/archives gives the series and _links.index (/api/v2/archives/index{?series}); the open boxes' links show desk codes as <site>-<department> → REST: GET /api/v2/archives/index?series=' or @status='sealed lists the sealed boxes: BOX-7731 (Orion Freight dispute), custodian E1015, desk withheld → page: /employees/E1015 (Caleb Rahman, Records Manager) gives Legal and Compliance in Toronto; with /api/v2/sites that is desk TOR-LEGAL, which the box routes require → REST: GET /api/v2/archives/boxes/BOX-7731/following-sibling::seal-register?desk=TOR-LEGAL: an axis in the section step reaches the desk's seal register and returns the per-reset seal code.

**Vulnerable:**

```text
/registry/records-centre/desk/box[@status='open' and @series='{series}'] and /registry/records-centre/desk[@code='{desk}']/box[@id='{box}']/{section}
```

**Secure:** The series must be a series code and reaches the query as a DOMXPath::quote() literal; the section picks one of two fixed steps (label, contents); sealed boxes are dropped from the index in code.

```text
box[@status='open' and @series=<quoted series>] (series ^[A-Z]{2,6}$); desk[@code=<quoted desk>]/box[@id=<quoted box>]/label or …/contents
```

**Root cause:** Two values reach the queries unchecked: the series inside a string literal, and the section as a whole location step behind a blocklist of path characters that axes do not need.

**Remediation:** map path segments such as the section to fixed expressions; never paste them into a query; validate codes against their pattern and quote them with DOMXPath::quote(); keep values such as seal codes out of the documents an API queries, or behind their own check.

### REST-INS-04 · Payroll export batches (Workplace REST API v2) (lxml)

**Chain:** page: Signed in as the manager nina.patel, the Team exports page documents GET /api/v2/exports/team?fields= (custom columns are HR export schema paths) and the batch status and release routes, but no batch id → REST: Custom columns are evaluated from each team member's record, and absolute paths read the whole directory: the payroll section gives the queued batch's id and its approver → REST: The status check's approver is placed in the filter on the batch's approval; ready or pending is one bit per request and reads the approver's per-reset PIN → REST: The release, with the approver and the PIN, returns the batch's per-reset download key.

**Vulnerable:**

```text
string({field}) for each team member; then /directory/approvals/approval[@batch='{batch}' and @approver='{approver}' and @signed='true']
```

**Secure:** Export columns are the documented names or the listed schema paths, each read by its own compiled expression; the approver must be an employee id and is bound as $approver.

```text
string(<listed column path>) for each team member; then /directory/approvals/approval[@batch=$batch and @approver=$approver and @signed='true']
```

**Root cause:** A custom column was meant to be a schema path, so whatever was sent was used as one; and the approver of a status check was taken to be a plain employee id. Both went into expressions as text.

**Remediation:** map columns to server-owned expressions; never evaluate a column name sent by the client; bind values as XPath variables (the approver as $approver) and validate ids against their format; keep secrets out of the documents that client-influenced expressions can reach.

### SOAP-VH-01 · Records Centre RecordsArchive SOAP service: retention checks and deposit releases (DOMXPath)

**Why it is Very Hard:** Layered defences: a screen on the raw message (quotes, character references, CDATA sections and the words or, and, contains), SOAP-encoded values decoded only after it, and a 48-character limit on the decoded reference stand between the reference and the query; Weak oracle: CheckRetention answers only <retained>true|false</retained> and generic faults, so the passphrase is read one bit per request.

**Vulnerable:**

```text
/registry/records-archive/retention/record[@reference='{reference}' and @status='retained']
```

**Secure:** The decoded reference must be a retention reference (RC-yyyy-nnnn) whatever its encoding; it reaches the query only as a DOMXPath::quote() literal, and only retained records count in code.

```text
the same predicate with a DOMXPath::quote() literal, after ^RC-\d{4}-\d{4}$ on the decoded reference
```

**Root cause:** The screen inspects the raw message, but SOAP-encoded values are decoded after it, and the decoded reference reaches the query unvalidated; a true/false answer is enough to read any node.

**Remediation:** validate values after every decoding step (the parser, the SOAP encoding), against what they must be; do not filter raw markup for dangerous characters; quote values with DOMXPath::quote(); keep release passphrases out of the document retention checks query, and compare them in code.

### SOAP-VH-02 · Payroll Gateway SOAP service: pay-run totals for the payroll bureau (lxml)

**Why it is Very Hard:** Unusual way in: fault detail is returned only to callers that send the Diagnostics SOAP header, which the WSDL declares in the SOAP 1.2 binding of GetPayRunTotal and nowhere else; without it every failure is the same Receiver fault; Quirk to identify first: the engine's own errors are terse ("Invalid predicate", nothing of the data), so the useful error is the service's: the Decimal conversion of each selected amount reports the node and its text; Layered defences: the period only has to begin with YYYY-MM, but every value is capped at 60 characters and only the first node that fails to convert is reported, so the payload reads one value per request.

**Vulnerable:**

```text
/directory/payruns/run[@period='{period}']/line/gross
```

**Secure:** The period must be exactly YYYY-MM and reaches a compiled expression only as $period, so the selection is always the run's own amounts.

```text
/directory/payruns/run[@period=$period]/line/gross
```

**Root cause:** The period was validated with a prefix match, so anything after YYYY-MM was accepted and pasted into the query; and a diagnostics mode meant for the bureau's developers echoes the text of whatever the query selected.

**Remediation:** bind the period as an XPath variable and validate it with a full match; keep diagnostics out of production responses, or report stage and error codes, never data values; do not treat a short field limit as a defence: 60 characters are enough for a union.

### SOAP-VH-03 · Payroll Gateway SOAP service: starter import for the onboarding system (lxml)

**Why it is Very Hard:** Unusual way in: the injectable value is inside an import file, an XML starter file carried base64-encoded in the SOAP body of ImportStarters; Layered defences: the gateway's input policy screens the envelope's text (quotes, their character references, or/and between spaces), the import's own screen refuses apostrophes and &apos; in the file's raw text, and each field is capped at 48 characters once parsed; character references are decoded by the parser after both screens.

**Vulnerable:**

```text
/directory/employee[@listed='true' and name/last='{surname}' and name/first='{forename}']
```

**Secure:** Names may hold only letters, spaces, hyphens, dots and apostrophes, and reach a compiled expression only as $surname and $forename.

```text
/directory/employee[@listed='true' and name/last=$surname and name/first=$forename]
```

**Root cause:** The import screened the file's raw text for apostrophes and then trusted the parsed names, but an XML parser decodes character references (&#39;) after any screen on the raw text. The names were then pasted into the query.

**Remediation:** bind the names as XPath variables; then an apostrophe (O'Connell) is just a character; validate values after parsing and decoding, never on the raw text of a document; screens on an outer envelope cannot see inside encoded payloads; do not count on them.

### SOAP-VH-04 · Facility finder and drawdown release (TreasuryServices SOAP service) (JAXP)

**Why it is Very Hard:** Layered defences: the schema type refuses quotation marks and caps the value at 64 characters, and the value is pasted three times into an expression that already uses 2 of JAXP's 10 groups and 23 of its 100 operators, so a payload has 2 groups and 25 operators to spend, and no room for names; Weak oracle: the answer is only the number of matching facilities, and every evaluation error is the same generic fault without detail; Quirk to identify first: valid payloads fault once they use a third group or a 26th operator (JAXP's secure-processing limits, which count steps, predicates and function calls, over the three copies), and JAXP's DOM orders attributes by name, so positional @*[n] steps have to be mapped on the engine itself.

**Vulnerable:**

```text
/crm/finance/facilities/facility[(@status='active' or @status='committed') and (@agent={lender} or @arranger={lender} or lenders/lender/@counterparty={lender})] (count only; lender is an xsd:token without quotation marks, at most 64 characters)
```

**Secure:** lender must be a counterparty number of five digits and is bound as $lender in the three places it is used.

```text
/crm/finance/facilities/facility[(@status='active' or @status='committed') and (@agent=$lender or @arranger=$lender or lenders/lender/@counterparty=$lender)] (lender ^\d{5}$)
```

**Root cause:** The counterparty number is concatenated into the expression in a numeric position. Refusing quotation marks only stops a value from leaving a string literal; outside one, any XPath that fits is evaluated, and literals can be taken from the document's own values.

**Remediation:** bind the counterparty number as an XPath variable and validate it as five digits; do not rely on schema facets or character blacklists to make a value safe for an expression; keep secrets such as release codes out of documents that request-driven queries can reach; limit and monitor repeated FindFacility calls from one token.

### SOAP-INS-01 · Payroll Gateway SOAP service: supervisor sessions and pay-run exports (lxml)

**Chain:** SOAP: GET /soap/PayrollGateway?wsdl declares OpenSupervisorSession (sign-in name and token passcode, returns a ticket) and ExportPayRun (with the ticket in the SupervisorSession header); pay runs are supervised by the head of the Finance department → page: /organization?unit=FIN names the head of Finance, Priya Natarajan; her profile (/employees/E1003) gives the e-mail address, whose local part is the sign-in name priya.natarajan → SOAP: OpenSupervisorSession looks the sign-in name up exactly but places the passcode in the check as text: x' or '1'='1 opens priya.natarajan's supervisor session and returns its ticket → SOAP: ExportPayRun, with the ticket, places costCentre in the predicate as text and exports every selected element as stored: a union with the document's last section returns the bank files, and the sealed December file's key.

**Vulnerable:**

```text
boolean(/directory/gateway/supervisor[@username='{supervisor}' and @passcode='{passcode}' and @status='active']); then /directory/payruns/run[@period='{period}']/line[@cost-centre='{costCentre}']
```

**Secure:** The passcode must be six digits and is bound as $passcode; the cost centre must be CC and three digits and is bound as $cc.

```text
boolean(/directory/gateway/supervisor[@username=$username and @passcode=$passcode and @status='active']); then /directory/payruns/run[@period=$period]/line[$cc='' or @cost-centre=$cc]
```

**Root cause:** The supervisor's name was checked exactly, so the passcode beside it was assumed safe and pasted into the query; and the export copies whatever its query selects, so a union reaches every part of the payroll document.

**Remediation:** bind every value as an XPath variable, credentials above all, and compare secrets in code; validate the cost centre against its format before it is used; export a fixed set of fields from the run's lines, and keep secrets such as bank file keys out of documents that client-influenced queries can reach.

### SOAP-INS-02 · Credit control and the collections system's SOAP service (JAXP)

**Chain:** page: Customers > Credit control (leo.martins) lists the overdue accounts still with Credit Control, says two accounts are with the Credit Committee, and links /soap/CreditControl?wsdl: ListOverdueAccounts(region) and GetEscalationSummary(caseId, creditRef) → SOAP: ListOverdueAccounts with region x' or 'a'='a' or 'a'=' lists every overdue account, the two escalated ones too, with their case numbers (CC-2026-0412 and CC-2026-0419) → page: /customers/credit-control/C-20602, the escalated account's credit file, gives its credit review reference (CR-2026-048), which the summary requires with the case number → SOAP: GetEscalationSummary only checks that caseId starts with a case number; the rest reaches the exposure query, and caseId CC-2026-0419' and 1=0] | /crm/credit-control/writeoffs/authorisation/@code | /x[@y=' makes the AmountConversionFault detail quote the per-reset authorisation code.

**Vulnerable:**

```text
/crm/credit-control/accounts/account[@region='{region}' and @stage!='escalated']; then /crm/credit-control/cases/case[@id='{caseId}']/exposure/invoice/@amount (after a lookingAt() check of the case number and the credit review reference; the amounts are parsed with BigDecimal)
```

**Secure:** region must be UKI, EMEA, NA or APAC and is bound as $region; caseId must be a case number and nothing else and is bound as $id; faults carry no detail.

```text
/crm/credit-control/accounts/account[@region=$region and @stage!='escalated'] (region in UKI, EMEA, NA, APAC); /crm/credit-control/cases/case[@id=$id]/exposure/invoice/@amount (caseId ^CC-\d{4}-\d{4}$)
```

**Root cause:** Both requests build XPath by concatenating request values into quoted literals. The overdue list relies on that predicate to hide escalated accounts, and the summary validates only the start of the case id (lookingAt instead of matches) before pasting all of it into the exposure query, whose fault handler sends exception details to the caller.

**Remediation:** bind region and caseId as XPath variables; validate region as an enumeration and caseId with a full match; return generic faults; log exception details on the server; filter records by the caller's rights in code, not only in a query predicate; keep authorisation codes out of documents that request-driven queries can reach.

### SOAP-INS-03 · Records Centre RecordsArchive SOAP service: box manifests (DOMXPath)

**Chain:** SOAP: GET /soap/RecordsArchive?wsdl declares GetSealedIndex(hold): the boxes sealed under a legal hold, for counsel; boxes withheld by counsel are not listed → page: /documents/archives lists the legal holds by matter: employment tribunal claim 2026/014 is LH-2026-01 → SOAP: GetSealedIndex(LH-2026-01']/box|/x[@y=') lists every box of the hold, including BOX-8814 (settlement correspondence), withheld from the index, with its number and seal → SOAP: GetBoxManifest(8814]/seal/@*|/x[0): the number is pasted in without quotes, so ] and | reshape the path to the box's seal; the reply lists its attributes and the per-reset seal code.

**Vulnerable:**

```text
/registry/records-archive/hold[@ref='{hold}']/box[@listed='true'] and /registry/records-archive//box[@number={box} and @status='open']/manifest/item
```

**Secure:** The hold must be a legal hold reference and reaches the query as a DOMXPath::quote() literal; the box must be a number and enters as an integer; withheld and sealed boxes are filtered in code.

```text
hold[@ref=<quoted hold>]/box[@listed='true'] (hold ^LH-\d{4}-\d{2}$); //box[@number=<integer> and @status='open']/manifest/item (box ^\d{1,6}$)
```

**Root cause:** Two values reach the queries unchecked: the hold inside a string literal, and the box number as bare expression text, guarded only against quote characters, which a numeric context does not need.

**Remediation:** validate references and numbers against their format before building any query; quote strings with DOMXPath::quote() and cast numbers to integers; keep seal codes out of the documents a manifest service queries, or behind their own authorisation.

### SOAP-INS-04 · Record alerts and the Records Centre RecordsArchive SOAP service (DOMXPath)

**Chain:** SOAP: GET /soap/RecordsArchive?wsdl declares GetMyAlerts (your alert keyword and how many legal hold notices mention it; the keyword is set in the portal under Record alerts) and LiftHold(hold, overrideCode) → page: /settings/alerts stores the record alert keyword with only a length check: ~') or 1=1 or (' is saved as typed → SOAP: GetMyAlerts pastes the stored keyword into contains(subject,'…') and returns only the count (7 or 0); one stored keyword per question reads the 8-character override code of the approved lift (//@override) → SOAP: LiftHold(LH-2025-02, override code), the former supplier contract dispute's hold on /documents/archives, returns the per-reset release reference.

**Vulnerable:**

```text
/registry/records-archive/notices/notice[contains(subject,'{stored keyword}')] (GetMyAlerts returns the count)
```

**Secure:** The page validates keywords (letters, digits, spaces and . / _ -), and GetMyAlerts puts the stored keyword into the expression only as a DOMXPath::quote() literal; LiftHold compares the code in code.

```text
notice[contains(subject,<quoted keyword>)], after ^[A-Za-z0-9 ./_-]{1,60}$ when the keyword is saved
```

**Root cause:** A keyword saved through the portal is trusted when GetMyAlerts reads it back and is concatenated into a literal; the count of matching notices answers any yes/no question about the document.

**Remediation:** treat stored values as untrusted wherever they are used: validate when saving, quote when using; quote values with DOMXPath::quote(); keep override codes out of the document that user-defined alerts are matched against.

### GQL-VH-01 · Partner GraphQL: trade credit check and credit notes (JAXP)

**Why it is Very Hard:** Weak oracle: creditCheck answers only true or false, and false also when the expression fails, so one check is one bit and a broken payload looks like an order that does not fit; Layered defences: the API gateway allows creditCheck 3 requests a minute and 10 uses per operation (a batch of up to 10 operations is one request), and the service removes spaces from the amount (so or and and cannot be written), checks only that it starts with a number and caps it at 96 characters, which leaves room for one short relative path per check.

**Vulnerable:**

```text
/crm/customers/customer[@id='{customer}']/billing[credit-limit - sum(invoices/invoice[@status='open' or @status='overdue']/@amount) >= {amount}]
```

**Secure:** The amount must be a number (up to 9 digits and 2 decimals once the separators are removed) and is compared as number($amount) with the customer bound as $id; the claim code is compared in code.

```text
/crm/customers/customer[@id=$id]/billing[credit-limit - sum(invoices/invoice[@status='open' or @status='overdue']/@amount) >= number($amount)]
```

**Root cause:** The amount was checked for a leading number instead of being a number, and then pasted into the comparison. Answering false for every error did not hide anything: it turned the check into a clean boolean oracle, and the gateway's limits counted requests that a batch multiplies.

**Remediation:** parse the amount as a number in code and bind it as an XPath variable (number($amount)); validate the whole value (matches), not a prefix (lookingAt); rate-limit by the work done (checks per minute across a batch), not by HTTP requests; keep claim codes out of the document that the credit check reads, or store only their hashes.

### GQL-VH-02 · Workplace GraphQL: retention rule check (DOMXPath)

**Why it is Very Hard:** Unusual way in: the only free text of validateRetentionRule is three levels down a nested input (rule.schedule.review.after); every top-level field is an enum or a number; Quirk to identify first: the expression's own errors are generic; the one channel is PHP's date parser, whose message in extensions.detail quotes the text the calendar lookup returned (not the text sent), so the lookup must be made to return text that is not a date; Layered defences: generic errors at the top level, at most 40 characters and no whitespace, so the payload reaches the data with unions and /*/*[last()] instead of named paths.

**Vulnerable:**

```text
string(/registry/retention-calendar/event[@name='{after}']/@date)
```

**Secure:** The review value must be a date or an event name (lower-case letters, digits and hyphens); the calendar is read with a constant expression and the name compared in PHP, calendar dates are parsed strictly and no parser message is returned.

```text
/registry/retention-calendar/event (a constant expression; the name is compared in PHP after ^[a-z][a-z0-9-]{1,39}$)
```

**Root cause:** The event name was pasted into the calendar lookup, and the service trusted the lookup to return a date. When it did not, the date parser's message, quoting whatever the lookup returned, went back to the caller as a helpful detail, while every other error had been made generic.

**Remediation:** never build the lookup from the value: read the calendar with a constant expression and compare the name in code (DOMXPath has no variable binding); validate free text against the shape it must have (a date or an event name) before using it; do not return library error messages to callers; log them and answer with a generic error.

### GQL-VH-03 · Partner GraphQL: remittance advice check (JAXP)

**Why it is Very Hard:** Layered defences: the API gateway refuses ', or, |, // and &# in the query text; the import refuses ', |, //, or, and and <! in the file's text; invoice numbers are at most 40 characters, and at most three earlier remittances come back per line, so a blanket condition shows only the three oldest; Unusual way in: the injectable value is an attribute in an XML document, passed as the XMLDocument custom scalar of a mutation; Quirk to identify first: the order of decoding. GraphQL decodes variables and \u escapes after the gateway's screen, and the XML parser decodes character references (&#39;, &#32;) after the import's screen.

**Vulnerable:**

```text
/crm/remittances/remittance[@payer='{customer}' and line/@invoice='{invoice}']
```

**Secure:** A line's invoice must be an invoice number (INV-26-1813); it is bound as $invoice with the payer as $payer, and only remittance elements are returned.

```text
/crm/remittances/remittance[@payer=$payer and line/@invoice=$invoice]
```

**Root cause:** Each layer screened text that a later layer still decoded: the gateway read the query text but not the variables, and the import read the file before the XML parser turned character references into quotes. The value that reached the query had passed both screens and was pasted in as a literal.

**Remediation:** bind the invoice number as an XPath variable and validate its format after parsing; screen values where they are used, after every decoding step, or better, do not depend on screens; restrict the duplicate check to the partner's own remittances in code as well.

### GQL-VH-04 · Workplace GraphQL: colleague search for the mobile app (lxml)

**Why it is Very Hard:** Unusual way in: the injectable value is three levels down a nested input object (where.or[].title.contains); the top-level fields are enums, and the other three text conditions are bound; Layered defences: the API gateway refuses quotation marks in the query text (variables and \u0027 escapes decode after it), the service folds the value to lower case and caps it at 32 characters, and the value sits inside two groups of parentheses under the listed check.

**Vulnerable:**

```text
/directory/employee[@listed='true' and ($department='' or department/@ref=$department) and ($office='' or location/@site=$office) and ($employment='' or @type=$employment) and ((contains(translate(title,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'{contains}')))]
```

**Secure:** Every text condition reaches a compiled expression only as a bound variable ($v0, $v1, …), whatever its field or test; unlisted records are also dropped in code.

```text
/directory/employee[@listed='true' and ($department='' or department/@ref=$department) and ($office='' or location/@site=$office) and ($employment='' or @type=$employment) and ((contains(translate(title,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),$v0)))]
```

**Root cause:** One branch of an otherwise parameterised query builder pasted its value in as a literal, and the team relied on the gateway's quote rule, which reads the query text but not the variables or the decoded strings.

**Remediation:** bind every condition as an XPath variable, the first ones written included; do not count on a gateway rule over the query text: validate values after GraphQL has decoded them, in the service; filter results by visibility in code as well as in the query.

### GQL-INS-01 · Workplace GraphQL: Legal Hub matter reviews (DOMXPath)

**Chain:** GraphQL: Introspection with includeDeprecated shows Mutation.issueReviewerPass(reviewer, badge), issued to the General Counsel or a commercial lawyer, and Query.reviewQueue(pass, matter), which leaves sealed matters out → page: /departments?code=LEGAL lists Legal and Compliance: Helena Sorensen (E1005), General Counsel, and Alexei Lucas (E1055), Commercial Lawyer → GraphQL: issueReviewerPass(reviewer: E1005, badge: x' or '1'='1) issues the General Counsel's day pass without the badge number → GraphQL: reviewQueue(pass, matter: ') or ('1'='1) lists the General Counsel's sealed matters too, with LM-2026-031's per-reset access code.

**Vulnerable:**

```text
/registry/legal-review/reviewers/reviewer[@employee='{reviewer}' and @active='true'][badge='{badge}']; /registry/legal-review/matters/matter[@reviewer='{holder}'][@sealed='false' and contains(@ref,'{matter}')]
```

**Secure:** The badge must be six digits and is compared in PHP (hash_equals) with the reviewer's badge; the reviewer id reaches the expression only as a DOMXPath::quote() literal. The matter filter must look like part of a reference and is compared in PHP; sealed matters are left out by a constant predicate.

```text
reviewer[@employee=<quoted id> and @active='true'] then hash_equals on badge (^\d{6}$); matter[@reviewer=<quoted holder>][@sealed='false'], the filter (^[A-Z0-9-]{0,20}$) compared in PHP
```

**Root cause:** A legacy credential check, kept alive for an old client, pasted the badge number into its lookup, and the queue relied on a predicate built from the caller's filter to keep sealed matters out. Deprecating a field hides it from the default introspection only; it still runs.

**Remediation:** compare credentials in code (a constant-time comparison) after fetching the record by a validated id, never inside the query; remove deprecated fields when their client is retired; until then, validate and test them like the current ones; keep access rules (sealed matters) out of expressions the caller's input can change: a constant predicate, and a check in code.

### GQL-INS-02 · Workplace GraphQL: document revision histories (DOMXPath)

**Chain:** GraphQL: Introspection shows Document.revisions(asOfficer) and revision(id, delegation: DLG- followed by 8 digits); the published history of DOC-2024-0040 says the Records Manager redacted revision 3 → page: /departments?code=LEGAL names the Records Manager, Caleb Rahman (E1015): staff number 1015 → GraphQL: revisions(asOfficer: "1015 and <condition>") lists five revisions when the condition holds and three when it does not; quotes are refused, so the delegation code's digits are read with substring(@delegation,5)>=n, 27 questions → GraphQL: revision(id: DOC-2024-0040-R3, delegation) returns the per-reset redaction key.

**Vulnerable:**

```text
/registry/records-management/history[@doc='{doc}']/revision[@access='all' or /registry/records-management/officers/officer[@number={asOfficer}][@active='true']]
```

**Secure:** asOfficer must be a staff number and is honoured only when it is the caller's own and belongs to an active records officer, both checked in PHP; the document id reaches the expression only as a DOMXPath::quote() literal and the revisions are filtered in PHP.

```text
/registry/records-management/history[@doc=<quoted id>]/revision, filtered in PHP; asOfficer must match ^E?(\d{4})$ and is honoured only for the caller's own staff number when they are an active records officer
```

**Root cause:** Staff numbers are numbers, so the value was pasted in without quotes, and refusing quotation marks was taken as enough. XPath 1.0 needs no quotes to read a value: attributes of the context node, substring() and numeric comparisons do it. The argument was also trusted to say who the caller is.

**Remediation:** validate the value against its exact shape (four digits) and pass it as a quoted literal, or compare it in code; DOMXPath has no variable binding; decide the officer view from the caller's identity, not from an argument; keep secrets such as delegation codes out of documents that caller-influenced expressions read.

### GQL-INS-03 · Partner GraphQL: the channel desk's reseller support (JAXP)

**Chain:** page: Customers > Partner network (/customers/partners, CRM users such as leo.martins) lists the resellers with their ids (Northwind Channel Partners is RSL-07) and says the channel desk impersonates a reseller on the Partner API with the support PIN the reseller reads out → GraphQL: With introspection off, validation errors suggest impersonateReseller(reseller: ID!, pin: String!) and resellerAccounts(session: String!, tier), and name the union's types ManagedAccount and RebateStatement → GraphQL: impersonateReseller(reseller: "RSL-07' or 'a'='a", pin: any) returns a session for RSL-07: the id is pasted into the PIN check's predicate → GraphQL: resellerAccounts(session, tier: "x' or 1=1]/../rebates/statement[@quarter='2026-Q4") returns the sealed 2026-Q4 rebate statement with its per-reset key, which the list withholds.

**Vulnerable:**

```text
/crm/channel/reseller[@id='{reseller}' and desk/@pin-hash='{sha256(pin)}' and @status='active']; then /crm/channel/reseller[@id='{session reseller}']/account[@tier='{tier}']
```

**Secure:** The reseller id and the PIN's hash are bound ($id, $hash), exactly one active reseller must match and the hash is compared again in constant time; the tier must be Gold, Silver or Registered and is bound as $tier, only account elements become accounts, and a key is returned only once its statement is released.

```text
/crm/channel/reseller[@id=$id and desk/@pin-hash=$hash and @status='active'] (exactly one, hash compared again in constant time); then /crm/channel/reseller[@id=$id]/account[$tier='' or @tier=$tier] (tier in Gold, Silver, Registered; account elements only)
```

**Root cause:** The PIN was checked in the same pasted predicate as the reseller id, and the tier filter was pasted into a path whose results were trusted to be accounts. The key was withheld only where the code expected statements, not where the query could bring them in.

**Remediation:** bind identifiers, hashes and filters as XPath variables, and compare secrets in code in constant time; validate filters against their allowed values (Gold, Silver, Registered); check the type of every selected node before serialising it, and withhold secrets in one place for every path that can return them; keep field suggestions off where introspection is off.

### GQL-INS-04 · Workplace GraphQL: directory cards and Board committee packs (lxml)

**Chain:** GraphQL: Introspection shows DirectoryCardInput.teamTag (set by the HR system's nightly sync; the card editor on People > My directory card sends only pronouns, desk and statusMessage), and boardPacks and boardPack(id, distributionPhrase); boardPacks lists BP-REM-2026-12 as distributed → GraphQL: updateDirectoryCard(input: {teamTag}) stores any text up to 160 characters as typed: x' or 1=1 or 'a'='b is saved → page: /settings/directory-card pastes the stored tag into count(…card[@team-tag='…' and @employee!='E1104']) and shows only the number; x' or position()<=(N) or 'a'='b makes it N, so one stored tag and one page load read the pack's unlisted attribute name (distribution-phrase) and its value, one character each → GraphQL: boardPack(id: BP-REM-2026-12, distributionPhrase) returns the pack's per-reset download key.

**Vulnerable:**

```text
count(/directory/directory-cards/card[@team-tag='{teamTag}' and @employee!='{me}'])
```

**Secure:** The page binds the stored tag as $tag in a compiled expression, and team tags may hold only the characters a team name needs; a tag stored before the patch is compared as a value.

```text
count(/directory/directory-cards/card[@team-tag=$tag and @employee!=$me])
```

**Root cause:** The tag was stored safely, so the page that reads it back trusted it and pasted it into its count. A value from the database is as untrusted as one from the request, and a field the web client never sends is still part of the API.

**Remediation:** bind stored values as XPath variables where they are used, exactly like fresh input; validate every input field at the API, for every caller: a field in the schema is reachable by anyone who reads it; keep values such as distribution phrases out of documents that client-influenced queries read, or compare them in code only.
