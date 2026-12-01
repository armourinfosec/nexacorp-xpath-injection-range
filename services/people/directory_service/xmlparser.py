"""Hardened XML parsing for every document this service reads.

One parser configuration is used for everything: the datasets in the image, the state snapshots on the
volume and the XML bodies that API clients send. It never resolves entities, never loads a DTD, never
touches the network, drops processing instructions and keeps libxml2's default size and depth limits.
A document that carries a document type declaration is refused outright, before and after parsing.
XInclude is never processed (``xinclude()`` is not called anywhere) and XSLT is not used.
"""
from __future__ import annotations

import re
from pathlib import Path

from lxml import etree

MAX_BODY_BYTES = 64 * 1024              # API bodies
MAX_DOCUMENT_BYTES = 4 * 1024 * 1024    # datasets and snapshots

PARSER_SETTINGS = dict(
    resolve_entities=False,
    no_network=True,
    load_dtd=False,
    dtd_validation=False,
    attribute_defaults=False,
    huge_tree=False,
    remove_pis=True,
    collect_ids=False,
)

XINCLUDE_NAMESPACES = {"http://www.w3.org/2001/XInclude", "http://www.w3.org/2003/XInclude"}

_DECLARATION = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)


class XMLRejected(ValueError):
    """The document was refused. ``str(error)`` is a message that is safe to show to API clients."""


def new_parser() -> etree.XMLParser:
    # A fresh parser per call: lxml parsers must not be shared between threads.
    return etree.XMLParser(**PARSER_SETTINGS)


def parse_untrusted(raw: bytes, max_bytes: int = MAX_BODY_BYTES, *, namespaces: bool = False) -> etree._ElementTree:
    """Parse ``raw`` with the hardened parser, or raise :class:`XMLRejected`.

    Request bodies and datasets use no XML namespaces, so a namespaced node is refused unless
    ``namespaces`` is set (only for the service's own XSD file). XInclude is refused in every case.
    """
    if not isinstance(raw, (bytes, bytearray)):
        raise XMLRejected("The request body must be an XML document.")
    if len(raw) > max_bytes:
        raise XMLRejected("The request body is too large.")
    if not raw.strip():
        raise XMLRejected("The request body is empty.")
    # First line of defence: no DTD or entity declaration may appear at all.
    if _DECLARATION.search(raw):
        raise XMLRejected("Document type declarations are not allowed.")
    try:
        root = etree.fromstring(bytes(raw), new_parser())
    except etree.XMLSyntaxError:
        raise XMLRejected("The request body is not well-formed XML.") from None
    tree = root.getroottree()
    # Second line: an encoding the byte check could not read (UTF-16, for example) still has no DTD.
    info = tree.docinfo
    if info.doctype or info.internalDTD is not None or info.externalDTD is not None or info.system_url:
        raise XMLRejected("Document type declarations are not allowed.")
    for node in root.iter():
        if not isinstance(node.tag, str):
            continue                     # comments
        if node.tag.startswith("{"):
            if node.tag[1:].split("}", 1)[0] in XINCLUDE_NAMESPACES:
                raise XMLRejected("XInclude is not allowed.")
            if not namespaces:
                raise XMLRejected("XML namespaces are not supported.")
        if not namespaces and any(name.startswith("{") for name in node.attrib):
            raise XMLRejected("XML namespaces are not supported.")
    return tree


def load_document(path: Path, *, namespaces: bool = False) -> etree._ElementTree:
    """Load a dataset, snapshot or schema file (at most 4 MB) with the same hardened parser."""
    with open(path, "rb") as fh:
        raw = fh.read(MAX_DOCUMENT_BYTES + 1)
    try:
        return parse_untrusted(raw, MAX_DOCUMENT_BYTES, namespaces=namespaces)
    except XMLRejected as exc:
        raise XMLRejected(f"{path.name}: {exc}") from None


def serialize(tree: etree._ElementTree | etree._Element) -> bytes:
    root = tree.getroot() if isinstance(tree, etree._ElementTree) else tree
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True)


def parser_info() -> dict:
    return {
        "resolve_entities": False,
        "load_dtd": False,
        "network": False,
        "doctype": "rejected",
        "max_body_bytes": MAX_BODY_BYTES,
        "max_document_bytes": MAX_DOCUMENT_BYTES,
        "extension_functions": "none",
    }
