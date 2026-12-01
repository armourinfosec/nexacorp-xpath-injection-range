"""Static guard: the portal never parses XML and never evaluates query expressions itself."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

PORTAL = Path(__file__).resolve().parents[1]
FORBIDDEN_IMPORT = re.compile(r"^\s*(?:import|from)\s+(lxml|xml|defusedxml)\b", re.M)
FORBIDDEN_TEXT = re.compile(r"xpath|lxml|defusedxml|elementtree|minidom|expat|xml\.etree|xml\.dom|xml\.sax", re.I)


def portal_files():
    for path in sorted(PORTAL.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(PORTAL)
        if rel.parts[0] == "tests" or "__pycache__" in rel.parts or path.suffix == ".pyc":
            continue
        yield rel, path


def test_portal_has_files_to_check():
    names = {str(rel) for rel, _ in portal_files()}
    assert "nexacorp/services.py" in names and "nexacorp/static/css/portal.css" in names
    assert any(n.startswith("nexacorp/templates/") for n in names)


def test_no_xml_parser_imports():
    offenders = []
    for rel, path in portal_files():
        if path.suffix == ".py" and FORBIDDEN_IMPORT.search(path.read_text(encoding="utf-8")):
            offenders.append(str(rel))
    assert not offenders, f"XML parser imported in: {offenders}"


def test_no_query_language_or_parser_mentions():
    offenders = []
    for rel, path in portal_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        for match in FORBIDDEN_TEXT.finditer(text):
            offenders.append(f"{rel}: {match.group(0)}")
    assert not offenders, offenders


def test_no_dynamic_code_execution():
    pattern = re.compile(r"\b(eval|exec|compile)\s*\(|__import__|importlib|pickle|subprocess|os\.system")
    offenders = [str(rel) for rel, path in portal_files()
                 if path.suffix == ".py" and pattern.search(path.read_text(encoding="utf-8"))]
    assert not offenders, offenders


def test_requirements_are_pinned_and_xml_free():
    if not (PORTAL / "requirements.txt").exists():
        pytest.skip("requirements.txt is not shipped inside the image")
    lines = [l.strip() for l in (PORTAL / "requirements.txt").read_text().splitlines() if l.strip()]
    assert lines
    for line in lines:
        assert re.fullmatch(r"[A-Za-z0-9_.-]+==[0-9][A-Za-z0-9.]*", line), line
        assert not re.match(r"(lxml|defusedxml|xmltodict|beautifulsoup4|elementpath)\b", line, re.I), line
