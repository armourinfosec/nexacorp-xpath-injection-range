# XML parser security

**There is no XXE anywhere in this range.** The vulnerable mode is vulnerable to XPath injection only. Every XML
parser is hardened identically in the vulnerable and the secure build, so switching a lab's mode never changes how
XML is parsed. CWE-611 (XML External Entity reference) is not used by any lab.

## Where XML is parsed

| What | Parsed by | When |
|---|---|---|
| Lab datasets (`labs/<lab-id>/data/*.xml`) and baseline datasets | each data service | at start and on every reset |
| State snapshots (journals) | each data service | at start |
| XML API request bodies: `POST /api/employees/search` (API-01) | `people` | per request |
| XML API request bodies: `POST /api/documents/search` (API-02) | `intranet` | per request |

NexaCorp Portal **never parses XML**. For the two XML API routes it checks the caller's token and forwards the raw
body, at most 64 KB, to the data service as a string. A static test in the portal suite fails if the portal
imports an XML or XPath library.

## Hardening per engine

### `people`: lxml on libxml2

One parser configuration is used for everything the service reads: datasets, snapshots and API bodies.

```python
etree.XMLParser(
    resolve_entities=False,    # never expand entities
    no_network=True,           # never fetch anything over the network
    load_dtd=False,            # never load an external DTD
    dtd_validation=False,
    attribute_defaults=False,  # never apply DTD attribute defaults
    huge_tree=False,           # keep libxml2's default depth and size limits
    remove_pis=True,           # drop processing instructions
    collect_ids=False,
)
```

Around the parser:

* a request body over 64 KB, or a document over 4 MB, is refused before parsing;
* any `<!DOCTYPE` or `<!ENTITY` declaration in the raw bytes is refused before parsing;
* after parsing, a document with a doctype, an internal or external DTD subset, or a system URL is refused as
  well, which also covers encodings the byte check cannot read;
* elements in the XInclude namespaces are refused (and `xinclude()` is never called);
* API requests in any XML namespace are refused;
* a fresh parser is created per call, because lxml parsers must not be shared between threads.

XPath is evaluated with `regexp=False` (no EXSLT regular expressions), with no extension functions and no
namespace map. `lxml.etree.XSLT` is never used. The secure build of API-01 validates requests against a local XSD
file from the image; no schema is ever fetched.

With `resolve_entities=False`, lxml leaves entity references unexpanded but **keeps the DOCTYPE** in the parsed
tree. That is why the service refuses DOCTYPE declarations explicitly instead of relying on the parser options
alone.

### `crm`: JAXP (`DocumentBuilderFactory`)

```java
DocumentBuilderFactory f = DocumentBuilderFactory.newDefaultInstance();
f.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
f.setFeature(XMLConstants.FEATURE_SECURE_PROCESSING, true);
f.setFeature("http://xml.org/sax/features/external-general-entities", false);
f.setFeature("http://xml.org/sax/features/external-parameter-entities", false);
f.setFeature("http://apache.org/xml/features/nonvalidating/load-external-dtd", false);
f.setFeature("http://apache.org/xml/features/dom/defer-node-expansion", false);
f.setXIncludeAware(false);
f.setExpandEntityReferences(false);
f.setAttribute(XMLConstants.ACCESS_EXTERNAL_DTD, "");
f.setAttribute(XMLConstants.ACCESS_EXTERNAL_SCHEMA, "");
f.setValidating(false);
```

Around the parser:

* documents over 4 MB are refused; request bodies over 64 KB are refused with 413 before they are read;
* the entity resolver throws for any external resource, and every parse error is fatal;
* after parsing, a document with a doctype is refused, and so is any element in the XInclude namespace;
* the serialiser that writes snapshots uses a `TransformerFactory` with secure processing on and no external DTD
  or stylesheet access.

The `XPathFactory` has `FEATURE_SECURE_PROCESSING` on, which disables extension functions. No function resolver or
namespace context is set; only the secure code sets a variable resolver. The JDK's default XPath expression
limits (`jdk.xml.xpathExprGrpLimit=10`, `jdk.xml.xpathExprOpLimit=100`) stay in force.

The crm service has no XML API: its operations take JSON. It parses only its own datasets and snapshots.

### `intranet`: PHP `DOMDocument`

```php
libxml_use_internal_errors(true);
libxml_set_external_entity_loader(static fn (): mixed => null);   // nothing external can ever load
$document->loadXML($xml, LIBXML_NONET);
```

* `loadXML()` is called with `LIBXML_NONET` only. The service never passes `LIBXML_NOENT`, `LIBXML_DTDLOAD`,
  `LIBXML_DTDATTR`, `LIBXML_DTDVALID`, `LIBXML_XINCLUDE` or `LIBXML_PARSEHUGE`, so libxml2's default depth and
  text limits stay on.
* Bodies over 64 KB and documents over 4 MB are refused.
* Any `<!DOCTYPE` or `<!ENTITY` in the raw text is refused before parsing, and a parsed document with
  `$document->doctype !== null` is refused after it.
* Only UTF-8 is accepted (a valid UTF-8 check, no NUL bytes, and any encoding declaration must say UTF-8), so the
  text checks cannot be bypassed with another encoding.
* Elements in the XInclude namespaces are refused, and `xinclude()` is never called.
* `registerPhpFunctions()` is never called, so `php:function` is unreachable from any expression.
* The secure build of API-02 validates requests against a local XSD file from the image.

Refused documents get a reason (`too_large`, `doctype`, `encoding`, `malformed`, `xinclude`) and a generic message.

## Why each setting matters

| Setting | Attack it prevents |
|---|---|
| No entity resolution, no external general entities | `<!ENTITY x SYSTEM "file:///etc/passwd">`: reading local files into the document |
| No external parameter entities, no external DTD loading | Out-of-band exfiltration through a DTD fetched from an attacker's server |
| No network access (`no_network`, `LIBXML_NONET`, `ACCESS_EXTERNAL_DTD=""`, a null entity loader) | Server-side request forgery from the parser |
| DOCTYPE refused outright | Every DTD-based attack at once, including internal entity expansion such as *billion laughs* |
| XInclude off and XInclude elements refused | Including local files with `<xi:include href="…"/>` |
| Default size and depth limits, plus 64 KB and 4 MB caps | Memory and CPU exhaustion from huge or deeply nested documents |
| UTF-8 only (intranet), post-parse doctype check (people) | Hiding a DOCTYPE from a byte-level check with UTF-16 or another encoding |
| No extension functions, `registerPhpFunctions()` never called, no XSLT | Turning an XPath injection into code execution or file access |
| No file names or paths from input | Loading any document the request chooses |

## Size limits

| Limit | Where |
|---|---|
| 64 KB request body | the gateway (`client_max_body_size 64k`), the portal and each data service (413 above it) |
| 4 MB per dataset or snapshot | each data service's parser |
| libxml2's default depth and text limits | `huge_tree=False` in lxml; no `LIBXML_PARSEHUGE` in PHP |
| 512 characters per input parameter | the data services, in both modes |

Each data service reports the settings in force at `GET /v1/control/info` (`resolve_entities`, `load_dtd`,
`network`, `doctype: "rejected"`, the size limits and `extension_functions: "none"`). The dashboard's
**Environment** page shows these self-reports.

## The XXE probe set

For every XML entry point, in **both modes**, the service suites send the following and require a rejection, no
file content in the response, no outbound connection, and a healthy service afterwards:

* an external general entity (`file:///etc/hostname`);
* an external parameter entity;
* an external DTD;
* a *billion laughs* internal entity;
* an XInclude element;
* an `http://` DTD pointing at the isolated network's gateway address;
* an oversized body.

The end-to-end suite (`tests/e2e/test_parsers.py`) sends the same set through NexaCorp Portal to
`/api/employees/search` and `/api/documents/search` in both modes. For example, this body is refused with a
generic error before anything is resolved:

```xml
<?xml version="1.0"?>
<!DOCTYPE employeeSearch [ <!ENTITY host SYSTEM "file:///etc/hostname"> ]>
<employeeSearch><criteria><department>&host;</department></criteria></employeeSearch>
```

Even a parser that tried to fetch the `http://` DTD could not connect: the data services sit on `xmlnet`, an
internal network whose gateway is isolated, with no route to the host or the internet.

## XPath injection is not XXE

The two are often confused because both involve XML. They are different flaws in different components:

| | XPath injection (CWE-643) | XXE (CWE-611) |
|---|---|---|
| Where the flaw is | How the application **builds a query** from input | How the **parser** treats DTDs and entities in a document |
| What the attacker controls | Part of an XPath expression | Part of an XML document |
| Needs a DTD | No | Yes: external entities and parameter entities are declared in a DTD |
| Typical impact | Reading or selecting nodes of the queried document, bypassing checks | Reading local files, server-side request forgery, denial of service |
| Fix | Bind or quote values, server-owned expressions | Disable DTDs and external entities in the parser |

**API-02 is XPath injection, not XXE.** Its request body can carry `&apos;`, `&#39;` or `&#111;` inside
`<keywords>`:

* `&apos;` is one of XML's five **predefined entities** (`&lt;`, `&gt;`, `&amp;`, `&apos;`, `&quot;`). They are
  part of XML itself and are recognised without any declaration.
* `&#39;` and `&#111;` are **character references**: a decimal (or, with `&#x…;`, hexadecimal) code point.
  Every conforming parser decodes them, with no DTD involved.

The parser in API-02 still refuses any DOCTYPE in both modes. The flaw is that the vulnerable build checks the
**raw** request bytes with a denylist, while the XPath receives the **decoded** text. Validating one form and using
another is the root cause; the fix is to validate after decoding and insert the value only as a quoted literal.
See [remediation.md](remediation.md#api-02--document-search-api-domxpath).

This range has no XXE module. Every parser setting above is the same in the vulnerable and the secure build.
