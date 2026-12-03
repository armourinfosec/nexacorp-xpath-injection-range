# XPath injection fundamentals

XPath is the query language for XML documents. Applications use it to find accounts in a single sign-on export,
records in a CRM extract, pages in a content store or fields in an XML API request. When an application builds
an XPath expression by pasting user input into a string, the input can change the expression's structure: end a
string literal, add an `or` condition, select a different branch of the document or call another function. That
is **XPath injection**, catalogued as **CWE-643: Improper Neutralization of Data within XPath Expressions**.

Every lab in this range is an instance of CWE-643 on a real XPath **1.0** engine. The language itself is
summarised in [xpath-1.0-reference.md](xpath-1.0-reference.md).

```text
expression = "/identity/accounts/account[username='" + username + "' and password-hash='" + h + "' and @status='active']"
                                                     ^^^^^^^^^^^^
                                          everything here is parsed as XPath, not as data
```

## How it differs from SQL injection

The idea is the same as SQL injection, and the payloads look similar, but the language underneath is very
different. Habits from SQL injection often fail here.

| | SQL injection | XPath 1.0 injection |
|---|---|---|
| Comments | `--`, `#`, `/* */` cut off the rest of the query | **There is no comment syntax.** `(: … :)` belongs to XPath 2.0. Whatever you inject must leave the rest of the expression balanced. |
| Several statements | Stacked queries (`; DROP …`) on some drivers | One expression, evaluated once. XPath 1.0 cannot modify the document, call procedures or run anything. |
| Access control | Database users, grants, views, row-level security | **None.** An expression can reach every node of the document it runs on, including attributes and comments. |
| Combining results | `UNION SELECT` with a matching column count and types | The node-set union operator `\|`. It joins node-sets of any shape; what you see depends on how the application renders the nodes it gets back. |
| Metadata | `information_schema`, system tables | The document describes itself: `name()`, `local-name()`, `count()`, `string-length()`, positional predicates and the attribute axis map an unknown structure. |
| Missing names | Referencing an unknown table or column is an error | Referencing an element or attribute that does not exist is **not an error**. It is an empty node-set, which compares as false. Probing names is therefore silent. |
| Types | Mostly strict | Implicit conversions everywhere. Relational operators (`<`, `>`) convert strings to numbers, so `'b' > 'a'` is false. |
| Errors | Usually visible during development | Engine-dependent. libxml2's messages are terse (`Invalid expression`, `Invalid predicate`); JAXP's are descriptive (`Expected ], but found:`). Many applications swallow both and show an empty result. |
| Escaping | `''` inside a literal, or backslashes on some engines | **No escape sequence at all.** A literal simply cannot contain its own quote character. Doubling a quote produces two adjacent literals, which is a syntax error. |
| Scope | Often the whole database server | One document. XPath 1.0 has no way to open another document (`document()` belongs to XSLT), so an injection reads only the document the vulnerable feature queries. |

## Injection contexts

Where the input lands decides what you have to type to escape it. Each row shows the vulnerable template of a lab
in this range; `{…}` marks the inserted value.

| Context | Example in this range | What leaves the context |
|---|---|---|
| String literal in a predicate | INJ-02: `/intranet/departments/department[@code='{code}' and @published='true']` | A quote of the same kind as the one that opened the literal |
| Function argument | INJ-01: `/directory/employee[@listed='true' and contains(name/display,'{q}')]` | The quote, then the closing parenthesis |
| Nested call inside a predicate | EXT-02: `/crm/customers/customer[contains(translate(name,'ABC…Z','abc…z'),'{q}')]` | The quote, the parenthesis and the bracket |
| Numeric value | INJ-03: `/crm/portfolio/project[… and @fiscal-year={year}]` | Nothing: the value is not quoted, so no quote is needed and escaping quotes would not help |
| A JSON string where a number belongs | REST-02: `/crm/portal-accounts/account[number='CA-{account}' and api-access/@pin={pin} and …]` | Nothing, as for a numeric value: the API accepts a string and pastes it unquoted |
| Location-path step | EXT-01: `/directory/employee[@id='{employee_id}']/{section}/*` | No quote at all: steps, wildcards (`*`, `@*`), axes and the union operator `\|` are all syntax |
| Whole predicate | XP-02: `/registry/document[@classification!='restricted'][{filter}]` | The input *is* a predicate, guarded only by a denylist |
| Whole predicate inside `count()` | REST-09: `count(/directory/employee[{where}])` | The input *is* a predicate, but only a number comes back |
| Element name taken from a key | GQL-08: `/directory/employee[@listed='true' and {key}='{value}' and …]`, values quoted, keys pasted | The key is a path, so anything that is valid before `='…'` |
| List items joined into one predicate | SOAP-03: `/registry/document[(@id='{id1}' or @id='{id2}' …) and @classification!='restricted']` | A quote in any one item; the items share the parentheses |
| Whole expression | API-01: `string({path})`, evaluated for every employee; REST-03: `string({field})` for each selected field | The input *is* an expression |
| Value inside an XML request | API-02: `<keywords>` → `/registry/document[@classification='{classification}' and contains(keywords,'{keywords}')]` (also REST-08, SOAP-06, GQL-07) | As a function argument, but the XML parser decodes `&apos;`, character references such as `&#39;` and CDATA sections before the value is concatenated |
| Value decoded from a token | REST-05: `/registry/document[type='{t}' and @classification!='restricted']`, `t` from a base64url JSON cursor | As a string literal, once the cursor is decoded |
| Value inserted twice | BLIND-02: `boolean(/directory/accounts/account[username='{username}'] \| /directory/onboarding/request[username='{username}'])` | As a string literal, but the payload must keep **both** copies valid |
| Stored value (second order) | SO-01: a saved search's keyword; SO-02: a report definition's region; REST-07, SOAP-08 and GQL-06: a stored preference, team filter or watch | Whatever context the *later* query uses |

### Keeping the expression balanced

Because there is no comment syntax, the text after your input is always evaluated. Payloads are written so that
the application's own suffix completes them. Three shapes cover most string contexts:

* re-open a literal that the suffix closes: `x' or <condition> or 'a'='b` ends with `'a'='b`, and the
  application's closing `'` completes the `'b'`;
* re-open a parenthesis inside a function argument: `x') or ('1'='1` leaves `('1'='1` for the suffix `')`;
* in a path, absorb the suffix with a union: a trailing `| /x` turns an appended `/*` into `/x/*`, which simply
  selects nothing.

### Precedence decides what the payload means

In XPath 1.0, `and` binds tighter than `or`. With a predicate such as `[a='{input}' and b='secret']`, the classic
SQL payload `' or '1'='1` produces:

```text
[a='' or '1'='1' and b='secret']   is read as   [a='' or ('1'='1' and b='secret')]
```

The `b='secret'` check is still applied, so the payload selects nothing (or only what already matched). A
payload has to be built with the real grouping in mind. Several labs teach this deliberately.

## Detection

**Behavioural probes.** Send the same request three ways and compare status, length, content and timing:

1. a normal value;
2. the value with a single quote added, then with a double quote;
3. a value that keeps the syntax valid but changes the logic, as a true/false pair.

| Context | True probe | False probe |
|---|---|---|
| String literal | `FIN' and 'a'='a` | `FIN' and 'a'='b` |
| Function argument | `policy') and ('a'='a` | `policy') and ('a'='b` |
| Numeric | `2026 and 1=1` | `2026 and 1=2` |

If the true probe behaves like the normal value and the false probe like "nothing found", the input reaches an
expression. Errors may be visible (a stack trace, a *Technical details* panel, an HTTP 500, a SOAP fault's detail,
a GraphQL error's `extensions`), but often they are swallowed and look exactly like "no results".

**Is it XPath?** Conditions that only XPath understands confirm the language: `count(/*)=1` is true in every XML
document, `string-length('ab')=2` is true, and `name(/*)` names the root element. Functions that exist only in
XPath 2.0 identify a 1.0 engine by failing: `lower-case('A')` gives `Unregistered function: lower-case` in libxml2
and `Could not find function: lower-case` in JAXP. Error messages such as `Invalid predicate`, `Unfinished literal`,
`Expected ], but found:` or `misquoted literal... expected single quote!` name the engine family.

**Source review.** Look for expressions assembled with string concatenation, formatting or interpolation and
passed to an XPath API:

| Language | Sinks | Unsafe pattern |
|---|---|---|
| Python (lxml) | `tree.xpath(expr)`, `etree.XPath(expr)`, `XPathEvaluator` | `f"…[username='{u}']"`, `%`, `+`, `.format()` |
| Java (JAXP) | `XPath.evaluate(expr, …)`, `XPath.compile(expr)` | `"…[email='" + email + "']"` |
| PHP (DOMXPath) | `$xpath->query($expr)`, `$xpath->evaluate($expr)` | `"…[@code='" . $code . "']"`, `"…{$code}…"` |

Also look for features that accept *paths*, *filters* or *field selectors* from clients, for denylists that try to
clean XPath input, and for `registerPhpFunctions()` or extension functions, which make the impact worse.

## The eight categories, mapped to this range

| Category | What it means | Labs |
|---|---|---|
| Authentication bypass | A credential check is an XPath predicate; the injection selects an account without its password. | AUTH-01 (lxml), AUTH-02 (JAXP), REST-02 (JAXP), SOAP-02 (JAXP), GQL-03 (JAXP), REST-INS-01 (JAXP), SOAP-INS-01 (lxml), GQL-INS-01 (DOMXPath) |
| Basic injection | The input rewrites a lookup or filter so that it returns records the feature hides. | INJ-01 (lxml), INJ-02 (DOMXPath), INJ-03 (JAXP), REST-01 (lxml), SOAP-01 (lxml), GQL-01 (lxml), GQL-VH-04 (lxml), REST-INS-03 (DOMXPath), SOAP-INS-02 (JAXP) |
| Data extraction | The injection selects other nodes or attributes and the page renders them. | EXT-01 (lxml), EXT-02 (JAXP), REST-03 (DOMXPath), REST-06 (lxml), SOAP-03 (DOMXPath), GQL-02 (DOMXPath), REST-INS-04 (lxml), SOAP-INS-03 (DOMXPath), GQL-INS-03 (JAXP) |
| Blind injection | Nothing is rendered, but a two-state difference (results or none, `true` or `false`) answers yes/no questions about any node. | BLIND-01 (DOMXPath), BLIND-02 (lxml), REST-05 (DOMXPath), SOAP-04 (lxml), GQL-04 (lxml), REST-VH-01 (lxml), SOAP-VH-01 (DOMXPath), GQL-VH-01 (JAXP) |
| Error-based injection | Error messages print data, or the presence of an error answers yes/no questions. | ERR-01 (JAXP), ERR-02 (JAXP), REST-04 (JAXP), SOAP-05 (JAXP), GQL-05 (JAXP), REST-VH-02 (JAXP), SOAP-VH-02 (lxml), GQL-VH-02 (DOMXPath) |
| XPath 1.0 techniques | The language itself is the tool: mapping an unknown document, axes past a denylist. | XP-01 (lxml), XP-02 (DOMXPath), REST-09 (lxml), SOAP-07 (JAXP), GQL-08 (lxml), REST-VH-04 (lxml), SOAP-VH-04 (JAXP), GQL-INS-02 (DOMXPath) |
| Second-order injection | The input is stored safely and later concatenated by another component. | SO-01 (lxml), SO-02 (JAXP), REST-07 (JAXP), SOAP-08 (lxml), GQL-06 (DOMXPath), REST-INS-02 (JAXP), SOAP-INS-04 (DOMXPath), GQL-INS-04 (lxml) |
| XML API injection | The injection travels inside an XML request: client-supplied paths, or entity and character references past a filter. | API-01 (lxml), API-02 (DOMXPath), REST-08 (DOMXPath), SOAP-06 (DOMXPath), GQL-07 (DOMXPath), REST-VH-03 (DOMXPath), SOAP-VH-03 (lxml), GQL-VH-03 (JAXP) |

The REST, SOAP and GraphQL labs (categories `REST API`, `SOAP API` and `GraphQL API`) are listed under the
technique each one teaches. An Insane lab is listed under its primary technique; its chain uses at least one more.
The [lab catalogue](lab-catalog.md) lists each lab's route, parameter, engine and completion condition (for the
Very Hard and Insane labs, the documented starting point only).

## Impact

What an XPath injection can do depends on the document and on what the application does with the result:

* **Authentication bypass.** Sign in as any account in the document, often the first one in document order (an
  administrator) or a chosen one.
* **Disclosure of the whole document.** Every element, attribute and comment of the queried document is
  readable, including data the feature was never meant to show: compensation, access codes, confidential
  branches.
* **Bypass of business rules.** Visibility flags and classifications that live in the same predicate as the
  input (`@listed='true'`, `@published='true'`) are overridden.
* **Blind extraction.** Secrets the application never displays can be read one character at a time through any
  observable difference.
* **Persistence.** A stored payload fires every time a dashboard, report or job runs it.
* **Denial of service.** Expensive expressions (`//*//*//*`) can tie up the service, within whatever limits it
  has.

What XPath 1.0 on its own cannot do: write or delete data, run code, read files, open network connections or open
another document. The impact grows when an application adds those abilities: PHP's `registerPhpFunctions()`
exposes PHP functions to expressions, EXSLT and engine extension functions add regular expressions and more, and
XSLT's `document()` opens other documents. None of these are available in this range; see
[security-model.md](security-model.md).

## Blind techniques

### Boolean oracles

Any two-state difference is an oracle: results versus *No documents match*, `{"available": true}` versus
`false`, a unit page versus *Not found*, one HTTP status versus another, a match count versus 0. Start from a value
that is known to be true and add a condition:

```text
<known value>' and <condition> and 'a'='a
```

When the condition holds, the page looks like the known value; when it does not, it looks like "nothing found".
The condition can reference **any** node of the document, not only the records the feature returns: authorization
applied to the results does not stop the leak.

### Mapping an unknown document

Ask one question per request, with `X` standing for the node you are exploring and `n` for your guess:

| Question | Condition |
|---|---|
| How many children does the root element have? | `count(/*/*)=n` |
| How long is the name of the k-th one? | `string-length(name(/*/*[k]))=n` |
| What is the first letter of that name? | `substring(name(/*/*[k]),1,1)='c'` |
| Does a node hold comments? | `count(X/comment())=n` |
| How many attributes does a node have, and what is the second one called? | `count(X/@*)=n`, then the letters of `name(X/@*[2])` |
| How long is a value? | `string-length(X)=n` |

Counting first and then narrowing with `<` on numbers (`count(…) < 5`) keeps the number of requests low:
relational operators work normally on numbers.

### Extracting characters: the index trick

The obvious binary search, `substring(X,1,1) > 'M'`, does not work: relational operators convert both strings to
numbers, a letter becomes `NaN`, and every comparison is false. Compare **positions in an alphabet** instead:

```text
string-length(substring-before('ABCDEFGHJKLMNPQRSTUVWXYZ23456789', substring(X,1,1))) < 16
```

`substring-before()` returns the part of the alphabet before the character, so its length is the character's
index. Halving the range each time finds one of 32 symbols in 5 requests, and an 8-character value in about 40.
Confirm the result with a final equality test, because `substring-before()` also returns an empty string when the
character is the first in the alphabet or is not in it at all.

### Error oracles through short-circuit evaluation

XPath 1.0 evaluates `and` and `or` from left to right and stops as soon as the result is known: the right operand
of `and` is not evaluated when the left one is false. A **runtime** error on the right-hand side therefore fires
only when the left-hand side is true:

```text
<condition> and count('e')
```

`count()` needs a node-set; given a string, JAXP raises `Can not convert #STRING to a NodeList!` and libxml2
raises `Invalid type`. If the application turns an evaluation error into a different response (an HTTP 500, an
error page) while every normal answer is identical, the error itself is the oracle.

Only errors raised during evaluation work. Syntax errors are raised when the expression is compiled, whatever the
condition says. JAXP also rejects unknown functions at compile time, so `lower-case()` cannot serve as a
conditional error there.

### Request budgets

On JAXP, every expression must fit inside the JDK's default limits of 10 parenthesised groups and 100 operators.
Long payloads fail with `JAXP0801001` or `JAXP0801002`; keep oracle payloads compact. The operations that accept
an extracted value (releases, activations, briefings, unlocks, claims and the like) allow 10 attempts per 5
minutes per lab, in both builds, and a lab reset clears the count, so extract the value through the oracle first
and use it once.

GraphQL adds limits per caller in the portal, which a lab reset does not clear: `usernameAvailable` (GQL-04)
answers 10 requests a minute and at most 60 uses in one request, and the credit check of GQL-VH-01 answers 3
requests a minute and at most 10 uses in one operation. A batch of up to 10 operations in one HTTP request counts
as one request.

## Second-order injection

In a second-order injection the request that carries the payload is harmless where it arrives. The value is
stored correctly (as text, through DOM calls) and the feature that stores it may even preview it safely. The
vulnerable code is a *different* operation that runs later and trusts what is stored: a dashboard widget, a
scheduled report, a nightly job.

* **Finding it.** Follow every stored field to every place it is read. A quote that is accepted without complaint
  on save and breaks something elsewhere is the classic sign.
* **Timing.** The effect appears when the later operation runs, not when you submit. In this range the dashboard
  widget runs when you open `/dashboard`, queued report runs are executed by a scheduler thread within a few
  seconds, and the API labs evaluate the stored value when you call the operation that reads it: the pipeline
  (REST-07), `GetMyTeam` (SOAP-08) or a watch's `matches` (GQL-06). In REST-INS-02, SOAP-INS-04 and GQL-INS-04 the
  value is stored through one interface and evaluated by another (a page or an API); finding that second place is
  part of the chain.
* **Validation.** The validator counts these labs only from the later operation: the dashboard widget's run
  (SO-01), a scheduler run you open (SO-02), the operation that reads the stored value (REST-07, SOAP-08, GQL-06).
  A payload that merely echoes on the save page never counts. The three Insane chains count only their last step,
  which returns the secret.

## How to approach a lab

1. **Read the scenario and the objective** on the lab page, and sign in with the listed account.
2. **Use the feature normally** first. Note the parameters, what the page shows, and what "no result" looks like.
3. **Form a hypothesis** about the expression behind the feature: which document, which predicate, which context
   your input lands in. The twelve Beginner labs show the built expression under *XPath expression built*; the
   others do not.
4. **Probe** with quotes and with true/false pairs, as above. An intercepting proxy (Burp Suite, ZAP) makes
   comparing responses easy.
5. **Build a balanced payload** that respects precedence and the application's suffix.
6. **Watch the lab page.** *Check your solution* shows the live status; the validator decides from what NexaCorp
   Portal actually did, never from the text you typed.
7. **Replay against the patched build.** *Run against the patched build* switches the lab to its secure
   implementation; send the same request and see it fail while the feature keeps working. Then read the
   vulnerable and secure source side by side and [remediation.md](remediation.md).
8. **Use the hints one at a time** if you are stuck, and **reset** the lab to start again with new values.

### Very Hard and Insane labs

The lab page of these two levels names the feature and its documented starting point, but not the vulnerable
input, and never shows the built expression.

* **Very Hard** labs have one injection, behind at least two of: layered defences (filters, normalisation, length
  or character limits, a rule set in front of the API), a weak oracle (one bit, or errors suppressed), an engine or
  parser quirk to identify first, and an unusual way in. Map each layer separately: which characters, words and
  lengths are refused, and where. Expect to script the extraction.
* **Insane** labs are chains of at least three steps and at least two techniques. Finding the way in (an
  undocumented route, a field only introspection shows, a WSDL operation, a page only one role sees) is part of
  the lab. Each step yields what the next one needs, and only the last step returns the secret.
* Every walkthrough of these levels ends with a complete solution script, `labs/<lab-id>/solution.py` (Python
  standard library only; run it with `--url` and `--password`). The test suite runs the same script end to end
  against both builds: it solves the lab on the vulnerable build and exits with code 1 on the patched one.
