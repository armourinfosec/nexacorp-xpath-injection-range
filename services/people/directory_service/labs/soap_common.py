"""Shared pieces of the HRDirectory SOAP operations (PLAN §13): reading the envelope the portal relays, and
writing SOAP 1.1 and 1.2 responses and faults.

The portal picks the operation from the SOAPAction header (SOAP 1.1) or the ``action`` parameter of the content
type (SOAP 1.2) and relays ``{envelope, soap_version, action}``. The envelope is parsed here with the service's
hardened parser (no DTD, no entities, no network). Responses are built element by element with lxml and
returned in the ``{status, content_type, body}`` form that the portal relays unchanged.
"""
from __future__ import annotations

from lxml import etree

from ..common import OpContext, xml_safe
from ..xmlparser import XMLRejected, parse_untrusted

HR_NS = "urn:nexacorp:hr:2023"
HR_LEGACY_NS = "http://hr.nexacorp.example/2019/"
ENVELOPE_NS = {"1.1": "http://schemas.xmlsoap.org/soap/envelope/", "1.2": "http://www.w3.org/2003/05/soap-envelope"}
CONTENT_TYPE = {"1.1": "text/xml; charset=utf-8", "1.2": "application/soap+xml; charset=utf-8"}
FAULT_CODES = {"1.1": {"Client": "Client", "Server": "Server", "VersionMismatch": "VersionMismatch"},
               "1.2": {"Client": "Sender", "Server": "Receiver", "VersionMismatch": "VersionMismatch"}}
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
NOT_PARSED = "The message could not be parsed."


class SoapFault(Exception):
    """A fault returned to the caller. ``code`` is Client, Server or VersionMismatch (SOAP 1.1 names)."""

    namespace = HR_NS          # of the detail's elements
    prefix: str | None = None

    def __init__(self, code: str, message: str, kind: str = "bad_request", detail: dict | None = None):
        super().__init__(message)
        self.code, self.message, self.kind, self.detail = code, message, kind, detail


class Request:
    """One SOAP request: its version, the operation element of the Body and the optional Header."""

    def __init__(self, ctx: OpContext):
        self.version = ctx.param("soap_version") if ctx.param("soap_version") in ENVELOPE_NS else "1.1"
        self.action = ctx.param("action").strip().strip('"')
        try:
            root = parse_untrusted(ctx.param("envelope").encode("utf-8"), namespaces=True).getroot()
        except XMLRejected:
            raise SoapFault("Client", NOT_PARSED) from None
        envelope_ns = ENVELOPE_NS[self.version]
        if etree.QName(root).localname != "Envelope":
            raise SoapFault("Client", "The message is not a SOAP envelope.")
        if etree.QName(root).namespace != envelope_ns:
            raise SoapFault("VersionMismatch", f"This endpoint expects a SOAP {self.version} envelope.")
        self.header = root.find(f"{{{envelope_ns}}}Header")
        body = root.find(f"{{{envelope_ns}}}Body")
        operation = next((c for c in body if isinstance(c.tag, str)), None) if body is not None else None
        if operation is None:
            raise SoapFault("Client", "The SOAP Body is empty.")
        self.operation = operation
        self.namespace = etree.QName(operation).namespace or ""
        self.name = etree.QName(operation).localname

    def expect(self, name: str, namespaces: tuple = (HR_NS,)) -> None:
        """The Body must hold the operation the SOAPAction named, in one of its namespaces."""
        if self.name != name or self.namespace not in namespaces:
            raise SoapFault("Client", f"The Body does not contain a {name} request.")

    def field(self, name: str) -> str:
        """The text of a child of the operation element (qualified in the operation's namespace)."""
        node = self.operation.find(f"{{{self.namespace}}}{name}") if self.namespace else self.operation.find(name)
        return "" if node is None or node.text is None else node.text

    def items(self, name: str, item: str) -> list[str]:
        holder = self.operation.find(f"{{{self.namespace}}}{name}")
        if holder is None:
            return []
        return [n.text or "" for n in holder.iterfind(f"{{{self.namespace}}}{item}")]


def _envelope(version: str) -> tuple[etree._Element, etree._Element]:
    ns = ENVELOPE_NS[version]
    env = etree.Element(f"{{{ns}}}Envelope", nsmap={"soap": ns})
    return env, etree.SubElement(env, f"{{{ns}}}Body")


def _text(value) -> str:
    value = "" if value is None else str(value)
    return value if xml_safe(value) else ""


def _fill(parent: etree._Element, ns: str, values: dict) -> None:
    """Children of ``parent``: a dict nests, a list of (name, attrs, dict) tuples repeats, anything else is text."""
    for name, value in values.items():
        if isinstance(value, list):
            holder = etree.SubElement(parent, f"{{{ns}}}{name}")
            for item_name, attrs, children in value:
                item = etree.SubElement(holder, f"{{{ns}}}{item_name}", {k: _text(v) for k, v in attrs.items()})
                _fill(item, ns, children)
        elif isinstance(value, dict):
            _fill(etree.SubElement(parent, f"{{{ns}}}{name}"), ns, value)
        else:
            etree.SubElement(parent, f"{{{ns}}}{name}").text = _text(value)


def _serialize(env: etree._Element) -> str:
    return etree.tostring(env, encoding="UTF-8", xml_declaration=True).decode("utf-8")


def response(req: Request, values: dict, namespace: str | None = None, prefix: str = "hr") -> dict:
    """``<{Operation}Response>`` in the request's namespace (or ``namespace``), with ``values`` as children."""
    ns = namespace or req.namespace or HR_NS
    env, body = _envelope(req.version)
    out = etree.SubElement(body, f"{{{ns}}}{req.name}Response", nsmap={prefix: ns})
    _fill(out, ns, values)
    return {"status": 200, "content_type": CONTENT_TYPE[req.version], "body": _serialize(env)}


def _detail_nsmap(fault_: SoapFault) -> dict | None:
    return {fault_.prefix: fault_.namespace} if fault_.prefix else None


def fault(ctx: OpContext, fault_: SoapFault, version: str | None = None) -> dict:
    version = version if version in ENVELOPE_NS else (
        ctx.param("soap_version") if ctx.param("soap_version") in ENVELOPE_NS else "1.1")
    ctx.error_kind = fault_.kind
    ns = ENVELOPE_NS[version]
    code = FAULT_CODES[version][fault_.code]
    env, body = _envelope(version)
    node = etree.SubElement(body, f"{{{ns}}}Fault")
    if version == "1.1":
        etree.SubElement(node, "faultcode").text = f"soap:{code}"
        etree.SubElement(node, "faultstring").text = fault_.message
        if fault_.detail:
            _fill(etree.SubElement(node, "detail", nsmap=_detail_nsmap(fault_)), fault_.namespace, fault_.detail)
        status = 500
    else:
        etree.SubElement(etree.SubElement(node, f"{{{ns}}}Code"), f"{{{ns}}}Value").text = f"soap:{code}"
        etree.SubElement(etree.SubElement(node, f"{{{ns}}}Reason"), f"{{{ns}}}Text",
                         {XML_LANG: "en"}).text = fault_.message
        if fault_.detail:
            _fill(etree.SubElement(node, f"{{{ns}}}Detail", nsmap=_detail_nsmap(fault_)), fault_.namespace,
                  fault_.detail)
        status = 400 if code == "Sender" else 500
    return {"status": status, "content_type": CONTENT_TYPE[version], "body": _serialize(env)}


def handle(ctx: OpContext, run) -> dict:
    """Parse the request, run ``run(ctx, req)`` and turn a SoapFault into a fault response."""
    req = None
    try:
        req = Request(ctx)
        return run(ctx, req)
    except SoapFault as exc:
        return fault(ctx, exc, req.version if req is not None else None)
