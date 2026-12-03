# XPath 1.0 reference

Every lab in this range runs on an engine that implements **XPath 1.0** (W3C Recommendation, 16 November 1999)
and nothing newer: libxml2 through lxml in the `people` service, the JDK's built-in JAXP implementation in `crm`,
and PHP's `DOMXPath` on libxml2 in `intranet`. This page covers the parts of the language that matter for
injection and for safe use, with the differences between the three engines. Examples use this range's documents
where that helps; their structure is described in [xml-data-model.md](xml-data-model.md).

## Data model

XPath sees a document as a tree of **nodes**. There are seven node types:

| Node type | What it is | String-value | Name |
|---|---|---|---|
| Root | The document itself, above the document element. `/` selects it. | The text of every text node in the document, in document order | none |
| Element | `<employee …>…</employee>` | The text of every text-node descendant, in document order | the element name |
| Attribute | `id="E1003"` | The attribute value | the attribute name |
| Text | Character data between tags | The characters | none |
| Namespace | An in-scope namespace binding | The namespace URI | the prefix |
| Processing instruction | `<?target data?>` | The data after the target | the target |
| Comment | `<!-- … -->` | The text between `<!--` and `-->` | none |

Things that surprise people:

* `/` is the **root node**, not the document element. The document element is `/*` (here `/directory`, `/crm`,
  `/registry` and so on).
* **Attributes and namespace nodes are not children.** `*` and `node()` on the child axis never select them; use
  the attribute axis (`@*`).
* The string-value of an element includes the text of **all** its descendants. The datasets are pretty-printed,
  so it also includes the whitespace-only text nodes between child elements. `normalize-space()` removes that
  noise.
* **Document order** is the order in which the start of each node appears in the serialised document. An
  element comes before its attributes, its attributes before its children.

### The four types

Every expression evaluates to one of four types:

| Type | Values |
|---|---|
| node-set | An unordered collection of distinct nodes (returned in document order by every engine here) |
| boolean | `true` or `false` |
| number | An IEEE 754 double, including `NaN`, `Infinity`, `-Infinity` and negative zero |
| string | A sequence of characters |

## Location paths

A location path is a series of **steps** separated by `/`. Each step is `axis::node-test[predicate]…`. A path
starting with `/` is absolute (from the root node); otherwise it is relative to the context node.

```text
/child::directory/child::employee[attribute::id='E1003']/child::title
/directory/employee[@id='E1003']/title                  (the same, abbreviated)
```

| Abbreviation | Means |
|---|---|
| `name` | `child::name` (the child axis is the default) |
| `@name` | `attribute::name` |
| `.` | `self::node()` |
| `..` | `parent::node()` |
| `//` | `/descendant-or-self::node()/` |

`//employee[1]` and `(//employee)[1]` differ: the first selects every `employee` that is the first `employee` child
of its parent, the second selects the first `employee` in the whole document. A parenthesised expression followed
by a predicate is a **filter expression**.

### The 13 axes

| Axis | Direction | Selects | Example |
|---|---|---|---|
| `child` | forward | Children of the context node | `/directory/employee` |
| `descendant` | forward | Children, their children and so on | `/organization/descendant::unit` |
| `descendant-or-self` | forward | The context node and its descendants | `/organization//unit` |
| `parent` | reverse | The parent | `/directory/employee[1]/name/..` |
| `ancestor` | reverse | Parent, grandparent and so on up to the root | `//unit[@code='SDM']/ancestor::unit` |
| `ancestor-or-self` | reverse | The context node and its ancestors | `ancestor-or-self::unit/@code` |
| `following-sibling` | forward | Later siblings | `/directory/employee[1]/following-sibling::employee[1]` |
| `preceding-sibling` | reverse | Earlier siblings | `count(preceding-sibling::employee)` |
| `following` | forward | Every node after the context node in document order, **excluding** its descendants | `following::announcement[1]` |
| `preceding` | reverse | Every node before the context node in document order, **excluding** its ancestors | `preceding::unit[1]` |
| `attribute` | forward | Attributes of the context element | `@*`, `attribute::listed` |
| `namespace` | forward | Namespace nodes of the context element | `namespace::*` |
| `self` | forward | The context node | `self::employee` |

`following` and `preceding` never select attribute or namespace nodes. Together, `ancestor`, `descendant`,
`following`, `preceding` and `self` partition the document (ignoring attribute and namespace nodes).

### Node tests

| Test | Matches |
|---|---|
| `employee` | Nodes of the axis's principal type with that name (elements; attributes on the attribute axis) |
| `*` | Every node of the principal type: every element, or every attribute on the attribute axis |
| `prefix:*`, `prefix:name` | Names in a namespace (the prefix must be registered by the application) |
| `node()` | Any node |
| `text()` | Text nodes |
| `comment()` | Comment nodes |
| `processing-instruction()`, `processing-instruction('target')` | Processing instructions |

### Predicates and `position()`

A predicate filters the node-set selected by a step. Inside it, the **context position** (`position()`) is the
node's position in that node-set along the axis direction, counting from 1, and the **context size** is `last()`.
On a reverse axis (`ancestor`, `ancestor-or-self`, `preceding`, `preceding-sibling`), position 1 is the nearest
node.

* If a predicate evaluates to a **number**, it is true when the number equals the position: `[3]` means
  `[position()=3]`. This also applies to any expression that happens to return a number, so
  `[string-length(title)]` is a position test, not a "title is not empty" test.
* Any other result is converted with `boolean()`: `[@listed]` keeps nodes that have the attribute,
  `[name/display]` keeps nodes with that child.
* Several predicates filter one after another. In `step[A][B]`, `position()` inside `B` counts only the nodes
  that survived `A`. `step[A][2]` is the second node that satisfies `A`; `step[2][A]` is the second node, if it
  satisfies `A`.

## Operators and precedence

From the **lowest** precedence to the **highest**. All binary operators are left-associative.

| Level | Operators | Notes |
|---|---|---|
| 1 (lowest) | `or` | |
| 2 | `and` | `and` binds tighter than `or`: `a or b and c` is `a or (b and c)` |
| 3 | `=`, `!=` | |
| 4 | `<`, `<=`, `>`, `>=` | Always numeric when neither side is a node-set |
| 5 | `+`, `-` | `-` needs a space after a name, because `a-b` is a single name |
| 6 | `*`, `div`, `mod` | Division is `div`, never `/`. `mod` keeps the sign of the dividend: `-5 mod 2` is `-1`. |
| 7 | unary `-` | |
| 8 (highest) | `\|` (union) | Both operands must be node-sets: `1 \| 2` is a type error |

Consequences:

* `3 > 2 > 1` is `(3 > 2) > 1`, that is `true() > 1`, that is `1 > 1`: **false**.
* `-a | b` is `-(a | b)`.
* Parentheses override everything: `(a or b) and c`.
* Inside an XML document (an XSLT stylesheet, or an expression sent in an XML request), `<` must be written
  `&lt;` and `&` must be written `&amp;`.

## Type conversions

| Function | From node-set | From number | From string | From boolean |
|---|---|---|---|---|
| `string()` | String-value of the **first** node in document order; `''` if empty | Integers without a decimal point; `NaN`, `Infinity`, `-Infinity`; both zeros as `0` | unchanged | `'true'` or `'false'` |
| `number()` | `number(string(node-set))` | unchanged | Optional whitespace, optional `-`, digits with an optional `.`; anything else is `NaN` (no exponent notation) | `1` or `0` |
| `boolean()` | True if not empty | True unless zero or `NaN` | True if not empty | unchanged |

Note that `boolean('false')` is **true**: it is a non-empty string.

### Comparisons

When **neither** operand is a node-set:

* `=` and `!=`: if either side is a boolean, both are converted to booleans; otherwise, if either is a number,
  both become numbers; otherwise both are compared as strings. So `'1' = 1` is true and `true() = 'x'` is true.
* `<`, `<=`, `>`, `>=`: **both sides are converted to numbers**. `'10' > '9'` is true, but `'b' > 'a'` is
  `NaN > NaN`, which is **false**. Letters cannot be compared by order, which is why blind extraction uses the
  [index trick](#the-index-trick).

When **one or both** operands are node-sets, the comparison is **existential**:

| Comparison | True when |
|---|---|
| node-set `=` string | **some** node's string-value equals the string |
| node-set `=` number | **some** node's string-value, converted to a number, equals the number |
| node-set `=` boolean | `boolean(node-set)` equals the boolean |
| node-set `=` node-set | **some** pair of nodes, one from each side, has equal string-values |

The same holds for `!=` and the relational operators. So `X != 'a'` is **not** `not(X = 'a')`:

* if `X` holds `a` and `b`, both `X = 'a'` and `X != 'a'` are true;
* if `X` is empty (the attribute does not exist), both are false, while `not(X = 'a')` is true.

### Short-circuit evaluation

`and` and `or` evaluate their left operand first. The right operand of `and` is **not evaluated** when the left
one is false; the right operand of `or` is not evaluated when the left one is true (XPath 1.0, section 3.4). A
runtime error on the right-hand side therefore happens only when the left-hand side lets evaluation reach it:

```text
false() and count('e')     → false, no error
true()  and count('e')     → error: count() needs a node-set
```

Errors found while compiling the expression (syntax errors, and in JAXP unknown function names) happen whatever
the left-hand side says.

## The core function library

XPath 1.0 has exactly **27** functions. Arguments shown as `node-set?` default to the context node.

### Node-set functions

| Function | Returns | Example → result |
|---|---|---|
| `last()` | The context size | `/directory/employee[last()]` → the last employee |
| `position()` | The context position | `/directory/employee[position() <= 3]` → the first three employees |
| `count(node-set)` | The number of nodes | `count(/intranet/announcements/announcement)` → `24` |
| `id(object)` | Elements whose **ID-typed** attribute has one of the given values | `id('E1003')` → an empty node-set here: an attribute is ID-typed only when a DTD declares it (or it is `xml:id`), and this range's documents have no DTD |
| `local-name(node-set?)` | The local part of the first node's name | `local-name(/*)` → `'directory'` |
| `namespace-uri(node-set?)` | The namespace URI of the first node's name | `namespace-uri(/*)` → `''` (no namespaces in this range) |
| `name(node-set?)` | The qualified name of the first node | `name(/directory/employee[1]/@*[1])` → `'id'` |

### String functions

| Function | Returns | Example → result |
|---|---|---|
| `string(object?)` | The argument converted to a string | `string(/directory/employee[@id='E1003']/title)` → `'Chief Financial Officer'` |
| `concat(string, string, string*)` | The arguments joined (two or more) | `concat('O', "'", 'Brien')` → `O'Brien` |
| `starts-with(string, string)` | True if the first starts with the second | `starts-with('DOC-2026-0187', 'DOC-2026')` → `true` |
| `contains(string, string)` | True if the first contains the second | `contains('NexaCorp Portal', 'Corp')` → `true` |
| `substring-before(string, string)` | The part before the first occurrence, or `''` | `substring-before('2026-11-27', '-')` → `'2026'` |
| `substring-after(string, string)` | The part after the first occurrence, or `''` | `substring-after('2026-11-27', '-')` → `'11-27'` |
| `substring(string, number, number?)` | Characters from a 1-based start, for an optional length; both numbers are rounded | `substring('12345', 2, 3)` → `'234'`; `substring('12345', 1.5, 2.6)` → `'234'`; `substring('12345', 0, 3)` → `'12'` |
| `string-length(string?)` | The number of characters | `string-length('NexaCorp')` → `8` |
| `normalize-space(string?)` | Leading and trailing whitespace removed, inner runs collapsed to one space | `normalize-space('  London,   Canary Wharf ')` → `'London, Canary Wharf'` |
| `translate(string, string, string)` | Each character of the second argument replaced by the character at the same position in the third; characters with no counterpart are removed | `translate('NexaCorp', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')` → `'nexacorp'`; `translate('E-1003', '-', '')` → `'E1003'` |

### Boolean functions

| Function | Returns | Example → result |
|---|---|---|
| `boolean(object)` | The argument converted to a boolean | `boolean(/directory/employee[@id='E9999'])` → `false` |
| `not(boolean)` | The negation | `/directory/employee[not(@listed='true')]` |
| `true()` | `true` | `true() or count('e')` → `true` (the right side is not evaluated) |
| `false()` | `false` | `false() and count('e')` → `false` |
| `lang(string)` | True if the nearest `xml:lang` of the context node matches the language or a sub-language | `lang('en')` → `false` here: no document in this range sets `xml:lang` |

### Number functions

| Function | Returns | Example → result |
|---|---|---|
| `number(object?)` | The argument converted to a number | `number(' 42 ')` → `42`; `number('12abc')` → `NaN`; `number(true())` → `1` |
| `sum(node-set)` | The sum of the nodes' string-values as numbers; `NaN` if any is not a number | `sum(/crm/customers/customer/billing/annual-value)` |
| `floor(number)` | The largest integer not greater than the argument | `floor(-1.5)` → `-2` |
| `ceiling(number)` | The smallest integer not less than the argument | `ceiling(1.2)` → `2` |
| `round(number)` | The closest integer; halves round towards positive infinity | `round(2.5)` → `3`; `round(-2.5)` → `-2` |

## String literals and quoting

* A literal is written in single or double quotes: `'Gold'` or `"Gold"`.
* There is **no escape sequence**. A literal cannot contain its own quote character, so `'it''s'` and `'it\'s'`
  are both syntax errors.
* A value containing one kind of quote is written with the other kind: `"it's"`.
* A value containing both kinds is built with `concat()`:

```text
concat('She said "it', "'", 's fine"')        → She said "it's fine"
```

This is what `DOMXPath::quote()` (PHP 8.4) produces for such a value, and it is why concatenating input between
quotes is never safe: there is nothing to escape the quote *with*.

Every layer around the expression adds its own encoding: a URL encodes spaces as `%20` or `+` and `'` as `%27`;
an XML request or SOAP envelope encodes `'` as `&apos;` or `&#39;`, or carries it inside a CDATA section; JSON (REST
bodies, GraphQL variables) and GraphQL string literals encode it as `'`; a SOAP-encoded part typed
`xsd:base64Binary`, or a file carried inside a message, is base64. Those encodings are removed before the value
reaches XPath, so a check that reads the encoded form never sees what the expression receives.

## No comments

XPath 1.0 has **no comment syntax**. `(: … :)` is XPath 2.0 and is a syntax error here. Whatever follows an
injection point is always evaluated, so an injected payload must leave the rest of the expression valid: re-open a
literal, a parenthesis or a predicate for the application's suffix to close, or absorb a trailing path with a
union.

## The index trick

Relational operators compare numbers only, so a character cannot be compared with `<` or `>`. Its **position in an
alphabet** can:

```text
string-length(substring-before('ABCDEFGHJKLMNPQRSTUVWXYZ23456789', substring(X, n, 1)))
```

returns the 0-based index of the `n`-th character of `X` in the alphabet. Comparing that number with `< k` halves
the candidates on each request:

| Request | Condition | If true | If false |
|---|---|---|---|
| 1 | `… < 16` | index 0–15 | index 16–31 |
| 2 | `… < 8` (or `< 24`) | 0–7 | 8–15 |
| 3–5 | and so on | | |

Five requests identify one of 32 symbols, so an 8-character value takes about 40. Two cautions:

* `substring-before()` returns `''` both when the character is the **first** in the alphabet and when it is **not
  in the alphabet at all** (or when `X` is shorter than `n`). Check the length of `X` first, and confirm each
  character with `substring(X, n, 1) = 'c'`.
* The alphabet must contain every symbol the value can use. Most per-reset values in this range use 32-symbol
  alphabets; PINs and some codes are digits only, and a few passwords use larger alphabets. Each value's alphabet
  is listed in [xml-data-model.md](xml-data-model.md#per-reset-values). `translate()` can fold case first if
  needed.

## Per-engine notes

| | libxml2 via lxml (`people`) | JDK 21 JAXP (`crm`) | PHP DOMXPath (`intranet`) |
|---|---|---|---|
| Versions | lxml 6.2.1, whose wheel bundles libxml2 2.14.6 | The JDK 21 runtime of `eclipse-temurin:21-jre`; implementation `com.sun.org.apache.xpath.internal.jaxp.XPathFactoryImpl`, an internal fork of Apache Xalan-J's XPath | PHP 8.4.27 (`php:8.4.27-apache`) with ext-dom on the image's libxml2 (Debian package; `/healthz` reports the exact version) |
| XPath version | 1.0 | 1.0 | 1.0 |
| Variable binding | Yes: `$name` with keyword arguments | Yes: `XPathVariableResolver` | **No** |
| Extension functions | None: evaluated with `regexp=False` (no EXSLT regular expressions), no extension functions, no namespace map | None: `FEATURE_SECURE_PROCESSING` is on and no function resolver is set | None: `registerPhpFunctions()` is never called |
| Error type | `lxml.etree.XPathEvalError` | `XPathExpressionException` wrapping a `TransformerException` | `query()` returns `false` and libxml2 reports the error |

### libxml2 via lxml (people)

* Compiled, bound expressions:

```python
ACCOUNT = etree.XPath("/identity/accounts/account[username=$u and @status='active']", regexp=False)
nodes = ACCOUNT(doc, u=username)          # username is a value, never syntax
```

* Results are Python values: a list for a node-set, `float` for numbers, `bool`, and strings for string results.
* Messages are terse:

| Situation | Message |
|---|---|
| Predicate not closed | `Invalid predicate` |
| Literal not closed | `Unfinished literal` |
| Any other syntax error | `Invalid expression` |
| Wrong argument type, for example `count('e')` or `1 \| 2` | `Invalid type` |
| Function that does not exist in XPath 1.0 | `Unregistered function: lower-case` |

* libxml2 looks a function up when the call is **evaluated**, so an unknown function behind a false `and` raises
  nothing.

### JDK 21 JAXP (crm)

* Bound expressions use a variable resolver:

```java
XPath xp = XPathFactory.newDefaultInstance().newXPath();
xp.setXPathVariableResolver(name -> Map.of("email", email).get(name.getLocalPart()));
NodeList nodes = (NodeList) xp.evaluate(
        "/crm/portal-accounts/account[email=$email and @status='active']", doc, XPathConstants.NODESET);
```

* `FEATURE_SECURE_PROCESSING` is enabled on the factory. With it, the JDK refuses extension functions.
* **Expression limits.** The JDK enforces processing limits on every expression it compiles. The range keeps
  the defaults in both modes:

| Property | Default | Limits | Error when exceeded |
|---|---|---|---|
| `jdk.xml.xpathExprGrpLimit` | 10 | Parenthesised groups `( … )` per expression | `JAXP0801001` (… *groups that exceeds the '10' limit* …) |
| `jdk.xml.xpathExprOpLimit` | 100 | Operators per expression | `JAXP0801002` (… *operators that exceeds the '100' limit* …) |
| `jdk.xml.xpathTotalOpLimit` | 10000 | Operators in all the expressions of an XSLT stylesheet | Not reached here: the range uses no XSLT |

  The parentheses of a function call and the brackets of a predicate are not groups. The operator count includes
  location steps and predicates as well as `and`, `or`, comparisons, arithmetic and `|`, so long payloads reach
  the limit sooner than a count of the visible operators suggests. Every payload in the walkthroughs and tests is
  written to fit.
* Messages are descriptive. ERR-01, REST-04, SOAP-05, GQL-05, REST-VH-02 (for old clients only) and SOAP-INS-02
  return them to the caller on purpose, as an error detail, an error body or a SOAP fault detail:

| Situation | Message |
|---|---|
| Predicate not closed | `Expected ], but found:` |
| Literal not closed | `misquoted literal... expected single quote!` |
| Other syntax errors | `A location path was expected, but the following token was encountered:` |
| Wrong argument type, for example `count('e')` | `Can not convert #STRING to a NodeList!` |
| Function that does not exist in XPath 1.0 | `Could not find function: lower-case` (raised while compiling) |

### PHP DOMXPath (intranet)

* DOMXPath has **no variable binding**. A value can enter an expression only as a literal, so the secure code
  either keeps input out of the expression entirely (a constant expression, then a comparison in PHP) or inserts
  a literal built by `DOMXPath::quote()`, which PHP added in 8.4 (present in the image: PHP 8.4.27 on libxml2
  2.9.14). `quote()` returns `'…'`, `"…"` or a `concat()` call, whichever the value needs. An equivalent local
  helper, `xpath_literal()`, is kept and tested as a fallback.

```php
$expression = '/registry/document[contains(concat(title," ",keywords),' . DOMXPath::quote($q) . ')]';
$nodes = $xpath->query($expression);
```

* `registerPhpFunctions()` is never called. With it, `php:function('…')` would let an expression call PHP
  functions, which would turn an XPath injection into code execution.
* `registerNamespace()` never receives input.
* The engine is libxml2, so its messages are the same family as lxml's. The intranet never shows them: when an
  expression fails, its vulnerable features fail closed (no results, or a generic error). The one error message
  that does reach the caller on purpose is not the engine's: in GQL-VH-02, PHP's date parser reports the text the
  lookup returned when that text is not a date.

## Not in XPath 1.0

XPath 2.0, 3.0 and 3.1 added many features. **None of them exist in this range**, and an expression that uses
them fails (`Unregistered function: …` in libxml2, `Could not find function: …` in JAXP, or a syntax error):

| Not in XPath 1.0 | Use instead |
|---|---|
| `lower-case()`, `upper-case()` | `translate(s, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')` |
| `matches()`, `replace()`, `tokenize()` | `contains()`, `starts-with()`, `substring-before()`, `substring-after()`, `translate()` |
| `ends-with(s, t)` | `substring(s, string-length(s) - string-length(t) + 1) = t` |
| `string-join()`, `codepoints-to-string()` | none |
| `if (…) then … else …` | none |
| `for`, `some`, `every` | none (existential comparisons cover some uses of `some`) |
| Sequences, `(1, 2, 3)` | none; only node-sets |
| `(: comments :)` | none |
| `doc()` / `document()` | none. `document()` is an XSLT function, not an XPath one, and `doc()` is XPath 2.0. |

## Namespaces (background)

None of the documents the labs query use XML namespaces, so no expression in this range needs a prefix, and the
`people` service refuses namespaced XML API requests. Namespaces do appear in requests: SOAP envelopes and the
SOAP services' operation elements are namespaced, and the services read them with their DOM and ElementTree APIs
(by namespace URI and local name), never with XPath. SOAP-07 turns on that difference: its guard checks one
namespace while the handler reads an element of the same local name in any namespace. In real systems namespaces
change both queries and injections:

* With a **default namespace** (`<directory xmlns="urn:example:hr">`), `/directory/employee` matches nothing,
  because an unprefixed name in XPath 1.0 always means "no namespace". The application must register a prefix
  (`namespaces={'hr': 'urn:example:hr'}` in lxml, a `NamespaceContext` in JAXP, `registerNamespace()` in PHP) and
  write `/hr:directory/hr:employee`.
* Without a registered prefix, the only way to name such elements is by local name:
  `/*[local-name()='directory']/*[local-name()='employee']`. Injection payloads against namespaced documents use
  this form, and `namespace-uri()` and the `namespace` axis reveal the URIs.
* A prefix registered from user input would let the input choose namespaces; never register one from input.
