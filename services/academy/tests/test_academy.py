"""Academy tests: manifests, the shared layout and brand, themes, lab pages, actions, live status, docs.

They run on the host (from app/: ``python3 -m pytest -q services/academy/tests``) and inside the image with
the network disabled:
    docker run --rm --network none --read-only --tmpfs /tmp nexacorp-xpath-injection-range/academy:1.0 \
        python -m pytest -q -p no:cacheprovider /opt/academy/tests

The validator is replaced by an in-process fake; the real lab manifests are used.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from academy import CSP, create_app, mdrender  # noqa: E402
from academy.catalog import Catalog, ManifestError, validate_manifest  # noqa: E402
from academy.clients import ServiceError  # noqa: E402
from academy.codeview import extract_region, render_region  # noqa: E402
from academy.config import load_settings  # noqa: E402
from academy.screenshot_preview import OfflineValidator, build_app  # noqa: E402
from academy.screenshot_preview import main as preview_main  # noqa: E402

FIXTURES = HERE / "fixtures"
PKG = HERE.parent / "academy"
STATIC = PKG / "static"
PASSWORD = "Test-Pass!42"

# SHA-256 of the shared files in /e-data/Pentest-lab/templates (copied unchanged, checked in the image too).
SHARED_SHA256 = {
    "academy.css": "681b5f38473207a95249ae240fc3c22694dc10376f6e610da6b096732e843e71",
    "theme.js": "443aeeadded273b1423354d313604a8397be626fe6b0ea96abd7758477872afb",
    "brand/armour-infosec-on-dark-320.png": "c858b67ae695a13f9ccddf118b14d200fba6288a5b31fa4851037fb72d65822a",
    "brand/armour-infosec-shield-32.png": "61afef09126604281f5f6c8ec6664509dc75204077d96e71b345a0bda9db1be2",
    "brand/armour-infosec-shield-192.png": "2f1b6e6a5abbd967dd295373f2f1be8f5cc429423329004df544d22946590fbb",
}
BEGINNER_CODES = {"AUTH-01", "INJ-01", "INJ-02", "INJ-03", "REST-01", "REST-02", "REST-03", "SOAP-01", "SOAP-02",
                  "SOAP-03", "GQL-01", "GQL-02"}
# The eight technique categories, then the API categories (PLAN §13), in catalogue order.
TECHNIQUES = ["Authentication bypass", "Basic injection", "Data extraction", "Blind injection",
              "Error-based injection", "XPath 1.0 techniques", "Second-order injection", "XML API injection"]
API_CATEGORIES = ["REST API", "SOAP API", "GraphQL API"]
CATEGORIES = TECHNIQUES + API_CATEGORIES
LAB_COUNT = 66
HEX_COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b")
FUNC_COLOUR = re.compile(r"\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch)\(", re.I)
NAMED_COLOUR = re.compile(r"(?<![-\w])(?:white|black|red|green|blue|gray|grey|silver|orange|purple|yellow|"
                          r"transparent)(?![-\w])", re.I)


def labs_dir() -> Path:
    candidates = [Path(os.environ["LABS_DIR"])] if os.environ.get("LABS_DIR") else []
    candidates += [Path("/opt/nexacorp/labs"), HERE.parent.parent.parent / "labs"]
    for candidate in candidates:
        if candidate.is_dir() and list(candidate.glob("*/lab-manifest.yaml")):
            return candidate
    pytest.skip("lab manifests not found")


LABS_DIR = labs_dir()


# ---------------------------------------------------------------------------- a small DOM for structure checks
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class Node:
    def __init__(self, tag, attrs, parent=None):
        self.tag, self.attrs, self.parent = tag, dict(attrs), parent
        self.children: list[Node] = []
        self.content: list = []          # text and child nodes, in document order

    @property
    def classes(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())

    def iter(self):
        yield self
        for child in self.children:
            yield from child.iter()

    def find_all(self, tag=None, cls=None, **attrs):
        return [n for n in self.iter() if (tag is None or n.tag == tag) and (cls is None or cls in n.classes)
                and all(n.attrs.get(k) == v for k, v in attrs.items())]

    def find(self, tag=None, cls=None, **attrs):
        found = self.find_all(tag, cls, **attrs)
        return found[0] if found else None

    def all_text(self) -> str:
        return "".join(c if isinstance(c, str) else c.all_text() for c in self.content)

    def append(self, child: "Node") -> None:
        self.children.append(child)
        self.content.append(child)


class Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {})
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.cur)
        self.cur.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.append(Node(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        node = self.cur
        while node is not self.root and node.tag != tag:
            node = node.parent
        if node is not self.root:
            self.cur = node.parent

    def handle_data(self, data):
        self.cur.content.append(data)


def dom(html: str) -> Node:
    builder = Builder()
    builder.feed(html)
    return builder.root


# ---------------------------------------------------------------------------- fake validator
class FakeValidator(OfflineValidator):
    """The preview's offline validator, plus call recording, solving and an off switch."""

    def __init__(self, labs_dir_: Path):
        super().__init__(labs_dir_)
        self.online = True
        self.calls: list[tuple] = []
        self.activity: dict[str, list] = {}
        self.expressions: dict[str, list] = {}

    def _check(self):
        if not self.online:
            raise ServiceError("the validator is unreachable (connection refused)")

    def health(self):
        self._check()
        return super().health()

    def labs(self):
        self._check()
        return super().labs()

    def lab(self, lab_id):
        self._check()
        state = super().lab(lab_id)
        state["activity"] = list(self.activity.get(lab_id, []))
        if state["show_query_log"]:
            state["expressions"] = list(self.expressions.get(lab_id, []))
        return state

    def launch(self, lab_id):
        self._check()
        self.calls.append(("launch", lab_id))
        return super().launch(lab_id)

    def set_mode(self, lab_id, mode):
        self._check()
        self.calls.append(("mode", lab_id, mode))
        return super().set_mode(lab_id, mode)

    def reset(self, lab_id):
        self._check()
        self.calls.append(("reset", lab_id))
        return super().reset(lab_id)

    def reset_all(self):
        self._check()
        self.calls.append(("reset-all",))
        return super().reset_all()

    def mode_all(self, mode):
        self._check()
        self.calls.append(("mode-all", mode))
        return super().mode_all(mode)

    def environment(self):
        self._check()
        return super().environment()

    def solve(self, lab_id, evidence="E1199 rendered by directory.search at 14:02:11"):
        self.states[lab_id].update(solved=True, solved_at="2026-12-01T14:02:11Z", evidence=evidence, observations=3)


class Env:
    def __init__(self, tmp_path: Path, labs: Path = LABS_DIR, docs: Path | None = None,
                 sources: Path | None = None, portal_url: str = "http://127.0.0.1:8780"):
        self.settings = load_settings(
            secret_key="test-secret", database_path=tmp_path / "academy.db", labs_dir=labs,
            docs_dir=docs or (tmp_path / "no-docs"), sources_dir=sources or (FIXTURES / "sources"),
            validator_url="http://validator.invalid", academy_token="academy-tok",
            public_portal_url=portal_url, account_password=PASSWORD)
        self.validator = FakeValidator(labs)
        self.app = create_app(self.settings, validator=self.validator)
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        self.catalog: Catalog = self.app.extensions["catalog"]
        self.store = self.app.extensions["store"]

    def get(self, path: str, status: int = 200) -> str:
        response = self.client.get(path)
        assert response.status_code == status, (path, response.status_code)
        return response.get_data(as_text=True)

    def csrf(self) -> str:
        self.get("/")
        with self.client.session_transaction() as sess:
            return sess["csrf_token"]

    def post(self, path: str, data: dict | None = None, csrf: bool = True):
        body = dict(data or {})
        if csrf:
            body["csrf_token"] = self.csrf()
        return self.client.post(path, data=body)

    def lab_id(self, code: str) -> str:
        return self.catalog.by_code[code].id

    def invalidate(self):
        self.app.extensions["cache"]["entries"].clear()


@pytest.fixture()
def env(tmp_path):
    return Env(tmp_path, docs=FIXTURES / "docs")


def all_pages(e: Env) -> list[str]:
    pages = ["/", "/progress", "/accounts", "/environment", "/docs", "/docs/xpath-1.0-reference"]
    return pages + [f"/labs/{lab.id}" for lab in e.catalog.labs]


# ---------------------------------------------------------------------------- manifests
def test_all_manifests_load_and_validate():
    catalog = Catalog(LABS_DIR)
    assert len(catalog.labs) == LAB_COUNT
    assert [lab.number for lab in catalog.labs] == list(range(1, LAB_COUNT + 1))
    assert len({lab.lab_code for lab in catalog.labs}) == LAB_COUNT
    for lab in catalog.labs:
        assert lab.cwe["primary"] == "CWE-643"
        assert str(lab.engine["xpath_version"]) == "1.0"
        assert lab.walkthrough == "walkthrough.md"
        for account in lab.application["accounts"]:
            assert account["password"] == "LAB_ACCOUNT_PASSWORD"
    assert Counter(lab.difficulty for lab in catalog.labs) == {"Beginner": 12, "Intermediate": 15, "Advanced": 15, "Very Hard": 12, "Insane": 12}
    assert [c for c in CATEGORIES if any(lab.category == c for lab in catalog.labs)] == CATEGORIES
    assert {lab.category for lab in catalog.labs} == set(CATEGORIES)
    assert {lab.lab_code for lab in catalog.labs if lab.show_query_log} == BEGINNER_CODES
    assert {lab.lab_code for lab in catalog.labs if lab.difficulty == "Beginner"} == BEGINNER_CODES
    assert [label for _slug, label in catalog.engines()] == ["libxml2 (lxml)", "JDK JAXP", "PHP DOMXPath"]


def test_api_labs_name_their_api_and_technique():
    catalog = Catalog(LABS_DIR)
    api_labs = [lab for lab in catalog.labs if lab.category in API_CATEGORIES]
    rest = [lab for lab in api_labs if lab.category == "REST API" and not lab.hides_parameter]
    assert [lab.lab_code for lab in rest] == [f"REST-0{n}" for n in range(1, 10)]
    assert [lab.difficulty for lab in rest] == ["Beginner"] * 3 + ["Intermediate"] * 3 + ["Advanced"] * 3
    assert [lab.number for lab in rest] == list(range(18, 27))          # after the 17 existing labs
    assert Counter(lab.engine["service"] for lab in rest) == {"people": 3, "crm": 3, "intranet": 3}
    soap = [lab for lab in api_labs if lab.category == "SOAP API" and not lab.hides_parameter]
    assert [lab.lab_code for lab in soap] == [f"SOAP-0{n}" for n in range(1, 9)]
    assert [lab.difficulty for lab in soap] == ["Beginner"] * 3 + ["Intermediate"] * 3 + ["Advanced"] * 2
    assert [lab.number for lab in soap] == list(range(27, 35))
    assert Counter(lab.engine["service"] for lab in soap) == {"people": 3, "crm": 3, "intranet": 2}
    gql = [lab for lab in api_labs if lab.category == "GraphQL API" and not lab.hides_parameter]
    assert [lab.lab_code for lab in gql] == [f"GQL-0{n}" for n in range(1, 9)]
    assert [lab.difficulty for lab in gql] == ["Beginner"] * 2 + ["Intermediate"] * 3 + ["Advanced"] * 3
    assert [lab.number for lab in gql] == list(range(35, 43))
    assert Counter(lab.engine["service"] for lab in gql) == {"people": 3, "crm": 2, "intranet": 3}
    # Very Hard and Insane (PLAN §14): after the existing labs, by API type, then level
    hard = [lab for lab in api_labs if lab.hides_parameter]
    assert [lab.lab_code for lab in hard] == [f"{api}-{lvl}-0{n}" for api in ("REST", "SOAP", "GQL")
                                              for lvl in ("VH", "INS") for n in range(1, 5)]
    assert [lab.number for lab in hard] == list(range(43, 67))
    assert [lab.difficulty for lab in hard] == (["Very Hard"] * 4 + ["Insane"] * 4) * 3
    for api, spread in (("REST API", {"people": 3, "crm": 3, "intranet": 2}),
                        ("SOAP API", {"people": 3, "crm": 2, "intranet": 3}),
                        ("GraphQL API", {"people": 2, "crm": 3, "intranet": 3})):
        assert Counter(lab.engine["service"] for lab in hard if lab.category == api) == spread
        assert len({lab.technique for lab in hard if lab.category == api}) == 8      # every category once
    entry = {"REST API": ("rest", "REST", ("/api/",)), "SOAP API": ("soap", "SOAP", ("/soap/",)),
             "GraphQL API": ("graphql", "GraphQL", ("/graphql", "/partners/graphql"))}
    for lab in api_labs:
        api, label, prefixes = entry[lab.category]
        assert lab.technique in TECHNIQUES and lab.api == api and lab.api_label == label
        assert lab.api_entry["endpoint"].startswith(prefixes) and lab.api_entry["docs"].startswith("/developers/")
        assert lab.portal_path == lab.api_entry["docs"]
    # every technique category is taught through the APIs at least once
    assert {lab.technique for lab in api_labs} == set(TECHNIQUES)
    for lab in catalog.labs:
        if lab.category in TECHNIQUES:
            assert not lab.technique and "api" not in lab.data


def test_very_hard_and_insane_levels(tmp_path):
    """The two levels above Advanced (templates/hard-labs.md): codes like REST-VH-01, their badge classes, and the
    vulnerable parameter kept off the page."""
    data = yaml.safe_load((LABS_DIR / "rest-site-directory-path" / "lab-manifest.yaml").read_text(encoding="utf-8"))
    for code, level, badge in (("REST-VH-01", "Very Hard", "b-very-hard"), ("SOAP-INS-04", "Insane", "b-insane")):
        lab = yaml.safe_load(yaml.safe_dump(data))
        lab.update(id=f"x-{code.lower()}", code=code, difficulty=level)
        folder = tmp_path / code / "labs" / lab["id"]
        folder.mkdir(parents=True)
        (folder / "lab-manifest.yaml").write_text(yaml.safe_dump(lab), encoding="utf-8")
        (folder / "walkthrough.md").write_text("# Walkthrough\n", encoding="utf-8")
        loaded = Catalog(tmp_path / code / "labs").labs[0]
        assert loaded.lab_code == code and loaded.difficulty_class == badge and loaded.hides_parameter
    assert not Catalog(LABS_DIR).by_code["REST-09"].hides_parameter
    css = (STATIC / "academy.css").read_text(encoding="utf-8")
    assert ".b-very-hard { background: var(--violet-bg); color: var(--violet); }" in css
    assert ".b-insane { background: var(--insane-bg); color: var(--insane); }" in css
    assert "--insane: #fff1f2; --insane-bg: #881337;" in css


def test_hard_labs_ship_their_solution_script_in_the_walkthrough():
    """Very Hard and Insane labs: labs/<id>/solution.py is the reference solution (the end-to-end test runs it), and
    the walkthrough ends with that exact script. Their manifests record the level's rules or the chain."""
    for lab in Catalog(LABS_DIR).labs:
        if not lab.hides_parameter:
            continue
        script = (LABS_DIR / lab.id / "solution.py").read_text(encoding="utf-8")
        walkthrough = (LABS_DIR / lab.id / "walkthrough.md").read_text(encoding="utf-8")
        assert "## Solution script" in walkthrough and script.rstrip("\n") in walkthrough, lab.id
        assert walkthrough.rstrip().endswith("```"), lab.id
        assert lab.api and lab.technique, lab.id
        if lab.difficulty == "Very Hard":
            assert len(lab.data["very_hard_rules"]) >= 2, lab.id
        else:
            assert len(lab.data["chain"]) >= 3 and len(set(lab.data["techniques"])) >= 2 and lab.data["way_in"], lab.id


def test_api_lab_without_a_technique_is_rejected(tmp_path):
    data = yaml.safe_load((LABS_DIR / "rest-site-directory-path" / "lab-manifest.yaml").read_text(encoding="utf-8"))
    for mutate in (lambda d: d.pop("technique"), lambda d: d.update(technique="REST API"),
                   lambda d: d.update(api="soap"), lambda d: d.pop("api_entry")):
        broken = yaml.safe_load(yaml.safe_dump(data))
        mutate(broken)
        folder = tmp_path / "labs" / broken["id"]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "lab-manifest.yaml").write_text(yaml.safe_dump(broken), encoding="utf-8")
        with pytest.raises(ManifestError):
            Catalog(tmp_path / "labs")
    plain = _manifest()
    plain["technique"] = "Basic injection"
    folder = tmp_path / "plain" / plain["id"]
    folder.mkdir(parents=True)
    (folder / "lab-manifest.yaml").write_text(yaml.safe_dump(plain), encoding="utf-8")
    with pytest.raises(ManifestError):
        Catalog(tmp_path / "plain")


def _manifest(code_dir="auth-employee-signin") -> dict:
    return yaml.safe_load((LABS_DIR / code_dir / "lab-manifest.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("mutate", [
    lambda d: d.pop("scenario"),
    lambda d: d["xml"].pop("document_root"),
    lambda d: d["engine"].pop("variable_binding"),
    lambda d: d["cwe"].update(primary="CWE-89"),
    lambda d: d["engine"].update(xpath_version="2.0"),
    lambda d: d.update(difficulty="Expert"),
    lambda d: d.update(category="SQL injection"),
    lambda d: d["completion"].update(type="payload-match"),
    lambda d: d["application"]["accounts"].append({"username": "mallory", "password": "LAB_ACCOUNT_PASSWORD"}),
    lambda d: d["application"]["accounts"].append({"username": "jordan.reyes", "password": "NexaCorp!2026"}),
    lambda d: d["implementation"].update(vulnerable="auth_signin.py"),
    lambda d: d.update(hints=["one"]),
])
def test_validate_manifest_rejects(mutate):
    data = _manifest()
    validate_manifest(data)
    mutate(data)
    with pytest.raises(ManifestError):
        validate_manifest(data)


# ---------------------------------------------------------------------------- shared files and colours
def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_shared_files_are_byte_identical_to_the_templates():
    for name, digest in SHARED_SHA256.items():
        assert _sha256(STATIC / name) == digest, name


def test_lab_specific_css_uses_tokens_only():
    css = (STATIC / "lab.css").read_text(encoding="utf-8")
    assert css.startswith("/* lab-specific */")
    assert "var(--" in css
    for pattern in (HEX_COLOUR, FUNC_COLOUR, NAMED_COLOUR):
        assert not pattern.search(css), pattern.pattern


def test_no_raw_colours_in_templates_or_javascript():
    files = list((PKG / "templates").glob("*.html")) + [STATIC / "academy.js"]
    assert len(files) >= 8
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert not HEX_COLOUR.search(text), path.name
        assert not FUNC_COLOUR.search(text), path.name
        assert not re.search(r"\b(?:fill|stroke|color|background)\s*[:=]\s*[\"']?(?!none|currentColor)[a-z#]",
                             text, re.I), path.name


# ---------------------------------------------------------------------------- page shell on every page
def check_shell(html: str, page: str) -> Node:
    root = dom(html)
    head, body = root.find("head"), root.find("body")
    assert head is not None and body is not None, page

    warning = body.find("div", cls="warning-bar")
    assert warning is not None and warning.attrs.get("role") == "note", page
    assert warning.find("strong").all_text() == "Intentionally vulnerable training environment."
    assert "NexaCorp Portal contains deliberate XPath injection vulnerabilities" in warning.all_text()
    assert "127.0.0.1" in warning.all_text() and "never expose it to a network" in warning.all_text()

    topbar = body.find("header", cls="topbar")
    assert topbar is not None, page
    brand = topbar.find("a", cls="brand")
    assert brand is not None and brand.attrs["href"] == "/"
    logo = brand.find("img", cls="brand-logo")
    assert logo.attrs == {"class": "brand-logo", "src": "/static/brand/armour-infosec-on-dark-320.png",
                          "alt": "Armour Infosec", "width": "157", "height": "24"}
    assert brand.find("span", cls="brand-sep").attrs.get("aria-hidden") == "true"
    assert "XPath Range" in brand.all_text() and brand.find("small").all_text() == "NexaCorp Security Academy"
    nav = topbar.find("nav", cls="top-links")
    assert [a.all_text() for a in nav.find_all("a")] == ["Labs", "Progress", "Accounts", "Environment", "Docs"]
    assert len([a for a in nav.find_all("a") if "active" in a.classes]) <= 1

    env_div = topbar.find("div", cls="env")
    assert env_div.find_all("span", cls="pill"), page
    last = env_div.children[-1]
    assert last.tag == "button" and "theme-toggle" in last.classes and "data-theme-toggle" in last.attrs, page
    assert last.attrs.get("aria-pressed") == "false" and last.attrs.get("aria-label") == "Dark theme"
    assert any("Open NexaCorp Portal ↗" in a.all_text() and a.attrs["href"].startswith("http://127.0.0.1:8780")
               for a in env_div.find_all("a"))

    # theme.js: a plain same-origin script in <head>, before the stylesheet
    head_tags = [n for n in head.children if n.tag in ("script", "link")]
    first_script = next(i for i, n in enumerate(head_tags) if n.tag == "script")
    first_css = next(i for i, n in enumerate(head_tags) if n.tag == "link" and n.attrs.get("rel") == "stylesheet")
    script = head_tags[first_script]
    assert first_script < first_css, page
    assert script.attrs == {"src": "/static/theme.js"}, page
    sheets = [n.attrs["href"] for n in head_tags if n.attrs.get("rel") == "stylesheet"]
    assert sheets == ["/static/academy.css", "/static/lab.css"]
    icons = {(n.attrs.get("sizes"), n.attrs.get("href")) for n in head.find_all("link", rel="icon")}
    assert icons == {("32x32", "/static/brand/armour-infosec-shield-32.png"),
                     ("192x192", "/static/brand/armour-infosec-shield-192.png")}

    # the solve-notification script: same origin, in <head> right after theme.js, deferred, academy surface
    solve = head_tags[first_script + 1]
    assert solve.tag == "script" and solve.attrs.get("src") == "/__solve/notify.js", page
    assert solve.attrs.get("data-surface") == "academy" and "defer" in solve.attrs, page
    for node in root.find_all("script"):
        src = node.attrs.get("src", "")
        assert src.startswith("/static/") or src == "/__solve/notify.js", page
        assert not node.all_text().strip(), f"inline script on {page}"
    assert not re.search(r"\sstyle\s*=", html, re.I), f"style attribute on {page}"
    assert not re.search(r"\son[a-z]+\s*=", html), f"inline handler on {page}"
    assert root.find("main", cls="container") is not None
    footer = root.find("footer", cls="footer")
    assert footer is not None and "container" in footer.classes
    assert "never by matching what you typed" in footer.all_text()
    return root


def test_every_page_renders_with_the_shared_layout(env):
    for page in all_pages(env):
        check_shell(env.get(page), page)
    check_shell(env.get("/no-such-page", 404), "404")


def test_layout_also_holds_with_the_validator_offline(env):
    env.validator.online = False
    for page in all_pages(env):
        root = check_shell(env.get(page), page)
        assert "NexaCorp Portal: unreachable" in root.find("div", cls="env").all_text()


def test_active_nav_link(env):
    def active(page):
        nav = dom(env.get(page)).find("nav", cls="top-links")
        return [a.all_text() for a in nav.find_all("a") if "active" in a.classes]

    assert active("/") == ["Labs"]
    assert active("/labs/auth-employee-signin") == ["Labs"]
    assert active("/progress") == ["Progress"]
    assert active("/environment") == ["Environment"]
    assert active("/docs/remediation") == ["Docs"]


def test_env_pills(env):
    text = dom(env.get("/")).find("div", cls="env").all_text()
    assert "NexaCorp Portal: running" in text and f"{LAB_COUNT} labs" in text
    env.validator.portal_reachable = False
    env.invalidate()
    assert "NexaCorp Portal: unreachable" in dom(env.get("/")).find("div", cls="env").all_text()


def test_csp_and_cookies(env):
    response = env.client.get("/")
    assert response.headers["Content-Security-Policy"] == CSP
    assert CSP == ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                   "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
    cookies = response.headers.getlist("Set-Cookie")
    assert cookies, "the session (CSRF token) cookie is set on the first visit"
    for cookie in cookies:
        assert cookie.split("=", 1)[0].startswith("nexacorp_")
        assert "HttpOnly" in cookie
    assert cookies[0].startswith("nexacorp_academy_sid=")
    for path in ("/labs/auth-employee-signin", "/labs/auth-employee-signin/status", "/static/academy.css"):
        assert env.client.get(path).headers["Content-Security-Policy"] == CSP


# ---------------------------------------------------------------------------- Labs page
def test_catalog_structure(env):
    root = dom(env.get("/"))
    hero = root.find("section", cls="hero")
    cards = [n for n in hero.children if "card" in n.classes]
    assert len(cards) == 2
    assert cards[0].find("h1").all_text() == "XPath injection labs"
    assert [b.find("span").all_text() for b in cards[0].find_all("div", cls="bar-line")] == CATEGORIES
    ring = cards[1].find("svg", cls="ring")
    assert ring.find("circle", cls="ring-track") is not None and ring.find("circle", cls="ring-fill") is not None
    assert "fill" not in ring.find("text").attrs
    assert [b.find("span").all_text() for b in cards[1].find_all("div", cls="bar-line")] == \
        ["Beginner", "Intermediate", "Advanced", "Very Hard", "Insane"]
    levels = [o.all_text() for o in root.find("select", id="f-difficulty").find_all("option")]
    assert levels == ["All difficulties", "Beginner", "Intermediate", "Advanced", "Very Hard", "Insane"]
    chips = root.find("div", cls="filters").find_all("button", cls="chip")
    assert chips[0].all_text() == "All categories" and "on" in chips[0].classes
    assert [c.all_text() for c in chips[1:]] == [
        "Authentication bypass (2)", "Basic injection (3)", "Data extraction (2)", "Blind injection (2)",
        "Error-based injection (2)", "XPath 1.0 techniques (2)", "Second-order injection (2)", "XML API injection (2)",
        "REST API (17)", "SOAP API (16)", "GraphQL API (16)"]
    engines = [o.all_text() for o in root.find("select", id="f-engine").find_all("option")]
    assert engines == ["All engines", "libxml2 (lxml)", "JDK JAXP", "PHP DOMXPath"]
    statuses = [o.all_text().strip() for o in root.find("select", id="f-status").find_all("option")]
    assert statuses == ["Any status", "Not started", "In progress", "Solved"]
    assert root.find("input", id="f-search").attrs["placeholder"] == "Search labs, routes, CWE…"
    grid = root.find("div", id="lab-grid")
    assert "labs" in grid.classes
    lab_cards = grid.find_all("a", cls="lab-card")
    assert [c.find("span", cls="lab-num").all_text() for c in lab_cards] == \
        [lab.lab_code for lab in env.catalog.labs]
    first = lab_cards[0]
    assert first.find("span", cls="b-not_started").all_text() == "Not started"
    assert first.find("h3").all_text() == env.catalog.labs[0].title
    meta = [b.all_text() for b in first.find("div", cls="meta").find_all("span", cls="badge")]
    assert meta == ["Authentication bypass", "Beginner", "CWE-643", "libxml2 (lxml)"]
    # an API lab: its technique is a second category badge, right after the API category badge
    api_card = grid.find("a", cls="lab-card", href="/labs/rest-legacy-v1-balance")
    api_meta = [b.all_text() for b in api_card.find("div", cls="meta").find_all("span", cls="badge")]
    assert api_meta == ["REST API", "Error-based injection", "Intermediate", "CWE-643", "JDK JAXP"]
    assert "b-technique" in api_card.find("div", cls="meta").find_all("span", cls="badge")[1].classes
    # one flat grid: no per-category section headings
    assert not root.find("main").find_all("h2")
    assert len(root.find_all("div", cls="labs")) == 1


def test_catalog_server_side_filters(env):
    def count(query):
        return len(dom(env.get("/?" + query)).find("div", id="lab-grid").find_all("a", cls="lab-card"))

    assert count("category=blind-injection") == 2
    assert count("difficulty=Beginner") == 12
    assert count("difficulty=Very Hard") == 12
    assert count("difficulty=Insane") == 12
    assert count("engine=domxpath") == 20
    assert count("engine=jaxp") == 22
    assert count("engine=lxml") == 24
    assert count("category=rest-api") == 17
    assert count("category=soap-api") == 16
    assert count("category=graphql-api") == 16
    assert count("q=Error-based") == 8            # ERR-01, ERR-02, REST-04, SOAP-05, GQL-05, the three VH-02
    assert count("q=min_level") == 0               # a Very Hard lab's vulnerable parameter is not searchable
    assert count("q=/partners/graphql") == 5      # GQL-03, GQL-05, GQL-VH-01, GQL-VH-03, GQL-INS-03
    assert count("q=/soap/HRDirectory") == 3      # the API entry point is searchable
    assert count("q=CWE-643") == LAB_COUNT
    assert count("q=org.unit") == 1
    assert count("status=solved") == 0


def test_secure_lab_is_flagged_on_its_card(env):
    env.validator.set_mode("basic-department-lookup", "secure")
    card = dom(env.get("/")).find("a", cls="lab-card", href="/labs/basic-department-lookup")
    assert card.find("span", cls="b-active").all_text() == "Patched build"


# ---------------------------------------------------------------------------- lab page
def test_lab_page_structure(env):
    lab = env.catalog.by_code["EXT-01"]
    root = dom(env.get(f"/labs/{lab.id}"))
    head = root.find("div", cls="lab-head")
    assert re.sub(r"\s+", " ", head.find("div", cls="crumbs").all_text()).strip() == "Labs / Data extraction / EXT-01"
    assert head.find("h1").all_text() == lab.title
    badges = [b.all_text() for b in head.find_all("span", cls="badge")]
    assert badges == ["Not started", "Data extraction", "Intermediate", "CWE-643"]
    main_col = root.find("div", cls="cols-2").children[0]
    titles = [h.all_text() for h in main_col.find_all("h2")]
    assert titles[:5] == ["Scenario", "Lab details", "Learning objectives", "Prerequisites", "Accounts"]
    facts = [dt.all_text() for dt in main_col.find("dl", cls="facts").find_all("dt")]
    assert facts == ["Application route", "Feature", "Vulnerable input", "XML data source", "XPath engine",
                     "Variable binding", "Completion condition", "How completion is observed"]
    summaries = [s.all_text().strip() for s in main_col.find_all("summary")]
    assert summaries == ["Hints (4)", "Solution walkthrough", "Source-to-sink data flow", "Root cause and remediation",
                         "Vulnerable and secure implementation (source)", "Reset procedure and manifest", "Activity"]
    assert "open" in main_col.find("details", id="hints").attrs
    accounts = main_col.find("table", cls="tbl")
    assert [th.all_text() for th in accounts.find_all("th")] == ["Username", "Password", "Role in this lab"]
    assert "jordan.reyes" in accounts.all_text() and PASSWORD in accounts.all_text()
    walkthrough = Path(env.catalog.labs_dir if hasattr(env.catalog, "labs_dir") else "") / lab.id / "walkthrough.md"
    if walkthrough.is_file():
        assert "Goal:" in main_col.all_text() and "Walkthrough coming soon" not in main_col.all_text()
    else:
        assert "Walkthrough coming soon" in main_col.all_text()

    side = root.find("aside", id="status")
    assert {"card", "card-pad", "stack", "sticky"} <= side.classes
    assert side.find("h2").all_text() == "Lab environment"
    buttons = [(b.all_text().strip(), b.classes) for b in side.find_all(cls="btn")]
    assert [t for t, _ in buttons] == ["Launch lab", "Run against the patched build", "Reset lab",
                                       "Open NexaCorp Portal ↗", "On", "Off", "Desktop alerts"]
    assert "btn-primary" in buttons[0][1] and "btn-secondary" in buttons[1][1] and "btn-danger" in buttons[2][1]
    assert all("btn-block" in classes for _, classes in buttons[:4] + buttons[6:])
    # the solve-notification switch after "Open NexaCorp Portal", before the rule above "Check your solution"
    switch = side.find("div", cls="solve-switch")
    assert switch is not None and "data-solve-switch" in switch.attrs and switch.attrs.get("role") == "group"
    assert switch.attrs.get("aria-label") == "Solve message in NexaCorp Portal"
    assert [(b.attrs.get("data-solve-value"), b.attrs.get("aria-pressed")) for b in switch.find_all("button")] == \
        [("on", "true"), ("off", "false")]
    assert any("data-solve-desktop" in b.attrs for b in side.find_all("button"))
    head_script = root.find("head").find_all("script")[1]
    assert head_script.attrs.get("data-lab") == lab.id
    portal_link = side.find("a", cls="btn")
    assert portal_link.attrs["href"] == "http://127.0.0.1:8780/employees"
    assert side.find("hr") is not None
    assert [h.all_text() for h in side.find_all("h2")] == ["Lab environment", "Check your solution"]
    assert "Completion is detected automatically from NexaCorp Portal's behaviour." in side.all_text()
    result = side.find("div", id="check-result")
    assert "result" in result.classes and "info" in result.classes
    nav = [a.all_text() for a in root.find_all("a", cls="btn-secondary") if "lab" in a.all_text()]
    assert nav == ["← Previous lab", "Next lab →"]


def test_lab_details_engine_facts(env):
    text = dom(env.get(f"/labs/{env.lab_id('INJ-02')}")).find("dl", cls="facts").all_text()
    assert "PHP DOMXPath 8.4.27" in text and "XPath 1.0" in text and "Not supported by this engine" in text
    text = dom(env.get(f"/labs/{env.lab_id('AUTH-02')}")).find("dl", cls="facts").all_text()
    assert "JDK JAXP 21" in text and "Supported" in text


def test_no_account_needed_for_auth01(env):
    html = env.get("/labs/auth-employee-signin")
    assert "No account needed" in html


def test_api_lab_page_names_its_api_entry_point_and_technique(env):
    lab = env.catalog.by_code["REST-07"]
    root = dom(env.get(f"/labs/{lab.id}"))
    head = root.find("div", cls="lab-head")
    assert re.sub(r"\s+", " ", head.find("div", cls="crumbs").all_text()).strip() == "Labs / REST API / REST-07"
    badges = head.find_all("span", cls="badge")
    assert [b.all_text() for b in badges] == ["Not started", "REST API", "Second-order injection", "Advanced", "CWE-643"]
    assert "b-technique" in badges[2].classes
    main_col = root.find("div", cls="cols-2").children[0]
    facts = main_col.find("dl", cls="facts")
    names = [dt.all_text() for dt in facts.find_all("dt")]
    assert names[:4] == ["API", "API documentation", "Technique", "Application route"]
    values = [dd.all_text() for dd in facts.find_all("dd")]
    assert values[0].startswith("REST · /api/v2/me/territory")
    assert values[2] == "Second-order injection"
    docs = [a for a in facts.find_all("a") if a.all_text() == "/developers/workplace-api"]
    assert docs and docs[0].attrs["href"] == "http://127.0.0.1:8780/developers/workplace-api"
    assert 'href="http://127.0.0.1:8780/developers/workplace-api"' in env.get(f"/labs/{lab.id}")


def test_soap_lab_page_names_its_wsdl_service(env):
    lab = env.catalog.by_code["SOAP-08"]
    root = dom(env.get(f"/labs/{lab.id}"))
    badges = [b.all_text() for b in root.find("div", cls="lab-head").find_all("span", cls="badge")]
    assert badges == ["Not started", "SOAP API", "Second-order injection", "Advanced", "CWE-643"]
    values = [dd.all_text() for dd in root.find("dl", cls="facts").find_all("dd")]
    assert values[0].startswith("SOAP · /soap/HRDirectory") and "?wsdl" in values[0]
    assert 'href="http://127.0.0.1:8780/developers/soap"' in env.get(f"/labs/{lab.id}")


def test_very_hard_and_insane_lab_pages_keep_the_way_in_hidden(env):
    for code, level, badge in (("REST-VH-04", "Very Hard", "b-very-hard"), ("REST-INS-04", "Insane", "b-insane")):
        lab = env.catalog.by_code[code]
        html = env.get(f"/labs/{lab.id}")
        root = dom(html)
        badges = root.find("div", cls="lab-head").find_all("span", cls="badge")
        assert [b.all_text() for b in badges][3] == level and badge in badges[3].classes
        facts = root.find("dl", cls="facts")
        names = [dt.all_text() for dt in facts.find_all("dt")]
        values = [dd.all_text() for dd in facts.find_all("dd")]
        assert values[names.index("Vulnerable input")] == "Found as part of the lab"
        assert f"<code>{lab.application['vulnerable_parameter']}</code>" not in html
    progress = dom(env.get("/progress"))
    assert progress.find("span", cls="b-insane") is not None and progress.find("span", cls="b-very-hard") is not None


def test_graphql_lab_page_names_its_endpoint(env):
    lab = env.catalog.by_code["GQL-03"]
    root = dom(env.get(f"/labs/{lab.id}"))
    badges = [b.all_text() for b in root.find("div", cls="lab-head").find_all("span", cls="badge")]
    assert badges == ["Not started", "GraphQL API", "Authentication bypass", "Intermediate", "CWE-643"]
    values = [dd.all_text() for dd in root.find("dl", cls="facts").find_all("dd")]
    assert values[0].startswith("GraphQL · /partners/graphql") and "introspection off" in values[0]
    assert 'href="http://127.0.0.1:8780/developers/graphql"' in env.get(f"/labs/{lab.id}")


def test_prerequisite_lab_codes_link_to_their_labs(env):
    root = dom(env.get(f"/labs/{env.lab_id('ERR-02')}"))
    links = {a.all_text(): a.attrs["href"] for a in root.find_all("a") if a.all_text() in ("BLIND-01", "ERR-01")}
    assert links == {"BLIND-01": "/labs/blind-document-search", "ERR-01": "/labs/error-revenue-analytics"}


def test_portal_links_drop_query_placeholders(env):
    expected = {"AUTH-01": "/login", "INJ-02": "/departments", "EXT-01": "/employees",
                "SO-01": "/employees/saved", "SO-02": "/admin/reports/new", "XP-01": "/organization",
                "BLIND-02": "/onboarding/username-check", "API-01": "/api/employees/search"}
    for code, path in expected.items():
        assert env.catalog.by_code[code].portal_path == path, code
        assert f'href="http://127.0.0.1:8780{path}"' in env.get(f"/labs/{env.lab_id(code)}")


def test_query_log_only_on_the_beginner_labs(env):
    for lab in env.catalog.labs:
        env.validator.expressions[lab.id] = [{"time": "2026-12-01T14:02:11Z", "mode": "vulnerable",
                                              "expression": f"/expr-for-{lab.lab_code}"}]
        html = env.get(f"/labs/{lab.id}")
        shown = "XPath expression built" in html
        assert shown == (lab.lab_code in BEGINNER_CODES), lab.lab_code
        assert (f"/expr-for-{lab.lab_code}" in html) == shown
        if shown:
            assert "Shown for Beginner labs only" in html


def test_no_lab_page_has_a_submission_form(env):
    for lab in env.catalog.labs:
        root = dom(env.get(f"/labs/{lab.id}"))
        for form in root.find_all("form"):
            assert form.attrs["method"] == "post"
            assert not form.attrs["action"].endswith("/submit")
            for field in form.find_all("input"):
                assert field.attrs.get("type") == "hidden", (lab.lab_code, field.attrs)
                assert field.attrs.get("name") in ("csrf_token", "mode")
        assert not root.find_all("textarea") and not root.find_all("select")
        assert root.find("aside", id="status").find("input", type="text") is None


def test_walkthrough_rendered_when_present(tmp_path):
    labs = tmp_path / "labs"
    shutil.copytree(LABS_DIR, labs, ignore=shutil.ignore_patterns("data", "walkthrough.md"))
    (labs / "basic-employee-directory" / "walkthrough.md").write_text(
        "# Walkthrough\n\nSearch for `x') or ('1'='1`.\n\n```xpath\n/directory/employee\n```\n", encoding="utf-8")
    e = Env(tmp_path, labs=labs)
    html = e.get("/labs/basic-employee-directory")
    assert "<code>x&#39;) or (&#39;1&#39;=&#39;1</code>" in html or "<code>x') or ('1'='1</code>" in html
    assert "Walkthrough coming soon" not in html
    assert "Walkthrough coming soon" in e.get("/labs/auth-employee-signin")


def test_code_view_regions(env):
    root = dom(env.get("/labs/auth-employee-signin"))
    files = [n.all_text() for n in root.find_all("div", cls="file")]
    assert any(t.startswith("Vulnerable") and "services/people/directory_service/labs/auth_signin.py:6-11" in t
               for t in files), files
    assert any(t.startswith("Secure") and "auth_signin.py:16-18" in t for t in files), files
    vulnerable = root.find("div", cls="code-vulnerable")
    sinks = [n.all_text() for n in vulnerable.find_all("span", cls="sink")]
    assert len(sinks) == 1 and "identity.xpath(expression)" in sinks[0]
    # JAXP and DOMXPath sources
    jaxp = dom(env.get(f"/labs/{env.lab_id('AUTH-02')}")).find("div", cls="code-vulnerable")
    assert any("xpath.evaluate(" in n.all_text() for n in jaxp.find_all("span", cls="sink"))
    php = dom(env.get(f"/labs/{env.lab_id('INJ-02')}")).find("div", cls="code-vulnerable")
    assert any("$xp->query(" in n.all_text() for n in php.find_all("span", cls="sink"))
    # a lab whose source is not in this build
    assert "is not included in this build" in env.get(f"/labs/{env.lab_id('XP-01')}")


def test_extract_region_and_traversal():
    src = "a\n    # @region vulnerable\n\n    x = 1\n    y = 2\n    # @endregion\n"
    lines, first = extract_region(src, "vulnerable")
    assert lines == ["x = 1", "y = 2"] and first == 4
    assert extract_region(src, "secure") is None
    entry = render_region(FIXTURES / "sources", "../../test_academy.py#vulnerable")
    assert entry["available"] is False and "outside" in entry["reason"]


# ---------------------------------------------------------------------------- live status and progress
def test_status_waiting_then_not_yet_then_solved(env):
    lab = "basic-employee-directory"
    data = env.client.get(f"/labs/{lab}/status").get_json()
    assert data["result"]["kind"] == "info" and data["result"]["title"] == "Waiting for activity"
    assert data["state_line"].startswith("Running vulnerable")
    assert data["expressions"] == []
    env.validator.states[lab]["observations"] = 4
    data = env.client.get(f"/labs/{lab}/status").get_json()
    assert data["result"]["kind"] == "fail" and data["progress_status"] == "in_progress"
    env.validator.solve(lab)
    data = env.client.get(f"/labs/{lab}/status").get_json()
    assert data["solved"] and data["newly_solved"] and data["result"]["kind"] == "ok"
    assert data["result"]["log"] == "E1199 rendered by directory.search at 14:02:11"
    assert data["progress_status"] == "solved" and data["solved_at"] == "2026-12-01T14:02:11Z"
    again = env.client.get(f"/labs/{lab}/status").get_json()
    assert again["newly_solved"] is False
    root = dom(env.get(f"/labs/{lab}"))
    assert root.find("span", id="progress-badge").all_text() == "Solved"
    assert root.find("small", id="solved-at").all_text() == "Solved 2026-12-01"
    assert "ok" in root.find("div", id="check-result").classes


def test_status_secure_unseeded_offline(env):
    lab = "basic-project-year-filter"
    env.validator.set_mode(lab, "secure")
    data = env.client.get(f"/labs/{lab}/status").get_json()
    assert data["result"]["kind"] == "info" and data["state_line"].startswith("Running secure")
    assert "expressions" in data
    env.validator.set_mode(lab, "vulnerable")
    env.validator.states[lab]["seeded"] = False
    data = env.client.get(f"/labs/{lab}/status").get_json()
    assert data["state_line"].startswith("Not seeded") and data["result"]["kind"] == "info"
    env.validator.online = False
    data = env.client.get(f"/labs/{lab}/status").get_json()
    assert data["validator_online"] is False and data["result"]["kind"] == "err"
    assert "expressions" not in env.client.get("/labs/error-password-recovery/status").get_json()


def test_solved_labs_are_recorded_from_the_catalog(env):
    env.validator.solve("auth-customer-portal", "session issued for PA-0442 by portal.signin at 14:02:11")
    env.validator.states["blind-document-search"]["observations"] = 2
    root = dom(env.get("/"))
    card = root.find("a", cls="lab-card", href="/labs/auth-customer-portal")
    assert card.find("span", cls="b-solved").all_text() == "Solved"
    assert root.find("a", cls="lab-card", href="/labs/blind-document-search").find("span", cls="b-in_progress")
    assert f"1 / {LAB_COUNT}" in root.find("section", cls="hero").all_text()
    progress = env.store.progress("auth-customer-portal")
    assert progress["status"] == "solved" and progress["solved_at"] == "2026-12-01T14:02:11Z"
    # a later reset in the validator keeps the learner's progress
    env.validator.reset("auth-customer-portal")
    env.invalidate()
    env.get("/")
    assert env.store.progress("auth-customer-portal")["status"] == "solved"


def test_activity_table(env):
    lab = "auth-employee-signin"
    env.validator.activity[lab] = [
        {"time": "2026-12-01T14:02:11Z", "op": "auth.signin", "mode": "secure", "blocked": True, "status": 200,
         "summary": "blocked"},
        {"time": "2026-12-01T14:01:00Z", "op": "auth.signin", "mode": "vulnerable", "blocked": False, "status": 302,
         "summary": "auth.signin: no session issued"}]
    root = dom(env.get(f"/labs/{lab}"))
    rows = root.find("tbody", id="activity-body").find_all("tr")
    assert [r.find_all("td")[0].all_text() for r in rows] == ["14:02:11", "14:01:00"]
    assert [r.find_all("td")[2].all_text() for r in rows] == ["blocked", "vulnerable"]
    data = env.client.get(f"/labs/{lab}/status").get_json()
    assert [a["mode"] for a in data["activity"]] == ["blocked", "vulnerable"]


# ---------------------------------------------------------------------------- actions and CSRF
def test_actions_require_csrf(env):
    paths = ["/labs/auth-employee-signin/launch", "/labs/auth-employee-signin/mode",
             "/labs/auth-employee-signin/reset", "/labs/auth-employee-signin/hints", "/labs/reset-all",
             "/labs/mode-all", "/progress/reset"]
    for path in paths:
        assert env.post(path, {"mode": "secure"}, csrf=False).status_code == 400, path
        response = env.client.post(path, data={"mode": "secure", "csrf_token": "forged"})
        assert response.status_code == 400, path
    assert env.validator.calls == []


def test_lab_actions(env):
    lab = "basic-department-lookup"
    r = env.post(f"/labs/{lab}/mode", {"mode": "secure"})
    assert r.status_code == 302 and env.validator.calls[-1] == ("mode", lab, "secure")
    assert env.post(f"/labs/{lab}/mode", {"mode": "off"}).status_code == 400
    r = env.post(f"/labs/{lab}/launch")
    assert r.status_code == 302 and r.headers["Location"].startswith(f"/labs/{lab}")
    assert env.validator.calls[-1] == ("launch", lab) and env.validator.states[lab]["mode"] == "vulnerable"
    assert env.store.progress(lab)["status"] == "in_progress"
    r = env.post(f"/labs/{lab}/reset")
    assert r.status_code == 302 and env.validator.calls[-1] == ("reset", lab)
    assert env.store.progress(lab)["resets"] == 1
    assert env.post("/labs/nope/reset").status_code == 404


def test_hints_are_revealed_one_at_a_time(env):
    lab = env.catalog.get("auth-employee-signin")
    assert not dom(env.get(f"/labs/{lab.id}")).find_all("div", cls="hint")
    env.post(f"/labs/{lab.id}/hints")
    hints = dom(env.get(f"/labs/{lab.id}")).find_all("div", cls="hint")
    assert len(hints) == 1 and "amelia.hart" in hints[0].all_text()
    for _ in range(10):
        env.post(f"/labs/{lab.id}/hints")
    assert env.store.progress(lab.id)["hints_revealed"] == len(lab.hints)
    assert "All hints revealed." in env.get(f"/labs/{lab.id}")


def test_environment_wide_actions(env):
    r = env.post("/labs/reset-all", {"next": "environment"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/environment")
    assert env.validator.calls[-1] == ("reset-all",)
    r = env.post("/labs/mode-all", {"mode": "secure"})
    assert r.headers["Location"].endswith("/progress")
    assert env.validator.calls[-1] == ("mode-all", "secure")
    assert all(s["mode"] == "secure" for s in env.validator.states.values())
    assert env.post("/labs/mode-all", {"mode": "x"}).status_code == 400


def test_actions_with_the_validator_offline(env):
    env.validator.online = False
    r = env.post("/labs/auth-employee-signin/launch")
    assert r.status_code == 302
    assert "Could not launch the lab" in env.get("/labs/auth-employee-signin")


def test_progress_page_and_reset(env):
    env.validator.solve("auth-employee-signin", "session issued for U1042 by auth.signin at 14:02:11")
    root = dom(env.get("/progress"))
    head = root.find("div", cls="page-head")
    assert head.find("h1").all_text() == "Progress"
    assert head.find("button", cls="btn-danger").all_text() == "Reset all progress"
    table = root.find("table", cls="tbl")
    assert [th.all_text() for th in table.find_all("th")][:5] == ["#", "Lab", "Category", "Difficulty", "Status"]
    assert len(table.find("tbody").find_all("tr")) == LAB_COUNT
    actions = [b.all_text() for b in root.find("div", cls="actions-row").find_all("button")]
    assert actions == ["Reset all labs", "All labs vulnerable", "All labs secure", "On", "Off", "Desktop alerts"]
    switch = root.find("div", cls="actions-row").find("div", cls="solve-switch")
    assert switch is not None and switch.attrs.get("aria-label") == "Solve message in NexaCorp Portal"
    assert env.store.progress("auth-employee-signin")["status"] == "solved"
    env.validator.reset("auth-employee-signin")   # the validator no longer reports it solved
    env.invalidate()
    env.post("/progress/reset")
    assert env.store.progress("auth-employee-signin")["status"] == "not_started"


# ---------------------------------------------------------------------------- accounts, environment, docs
def test_accounts_page(env):
    root = dom(env.get("/accounts"))
    rows = root.find("table", cls="tbl").find("tbody").find_all("tr")
    users = [r.find("code").all_text() for r in rows]
    assert users == ["jordan.reyes", "nina.patel", "leo.martins", "accounts@fennwick-bakeries.example"]
    text = root.all_text()
    assert text.count(PASSWORD) == 4
    nina = rows[1].all_text()
    assert "BLIND-02" in nina and "INJ-01" not in nina
    customer = rows[3].all_text()
    assert "AUTH-02" in customer and "ERR-02" in customer and "/account/login" in customer


def test_environment_page(env):
    root = dom(env.get("/environment"))
    text = root.all_text()
    assert "libxml2 2.14.6" in text and "JDK JAXP" in text and "PHP DOMXPath" in text
    assert "rejected" in text and "64 KB" in text and "4 MB" in text and "blocked" in text
    assert len(root.find_all("tr")) >= 3 + 3 + 17
    assert [b.all_text() for b in root.find_all("button", cls="btn-secondary")] == \
        ["Reset all labs", "All labs vulnerable", "All labs secure"]
    env.validator.online = False
    env.invalidate()
    assert "Unreachable" in env.get("/environment")


def test_docs(env, tmp_path):
    root = dom(env.get("/docs"))
    assert [a.all_text() for a in root.find("nav", cls="docs-nav").find_all("a")] == \
        ["XPath 1.0 reference", "Remediation"]
    html = env.get("/docs/xpath-1.0-reference")
    article = dom(html).find("article", cls="prose")
    assert article.find("a", href="/docs/remediation#binding") is not None
    assert article.find("table") is not None and article.find("pre") is not None
    assert "<script>" not in html.split("<main", 1)[1] and "onclick" not in html and "style=" not in html
    env.get("/docs/nope", 404)
    env.get("/docs/..%2F..%2Fetc%2Fpasswd", 404)
    bare = Env(tmp_path / "bare")
    assert "not included in this build yet" in bare.get("/docs")


def test_markdown_renderer_strips_inline_styles_and_scripts():
    out = mdrender.render('<p style="color:red" onmouseover="x()">hi</p>\n\n<script>alert(1)</script>\n\n| a |\n|:-:|\n| b |')
    assert "style=" not in out and "<script" not in out and "onmouseover" not in out
    fallback = mdrender.render_fallback("# T\n\n- `a`\n- b\n\n```\n<x>\n```")
    assert "<h1>T</h1>" in fallback and "<code>a</code>" in fallback and "&lt;x&gt;" in fallback


def test_workers_share_a_session_key_without_the_env_setting(tmp_path, monkeypatch):
    monkeypatch.delenv("ACADEMY_SECRET_KEY", raising=False)
    first = load_settings(database_path=tmp_path / "academy.db").secret_key
    second = load_settings(database_path=tmp_path / "academy.db").secret_key
    assert first == second and len(first) == 64
    monkeypatch.setenv("ACADEMY_SECRET_KEY", "from-env")
    assert load_settings(database_path=tmp_path / "academy.db").secret_key == "from-env"


def test_healthz(env):
    assert env.client.get("/healthz").get_json() == {"ok": True, "service": "academy", "labs": LAB_COUNT}


# ---------------------------------------------------------------------------- screenshot preview
def test_screenshot_preview_app_renders_the_labs_page(tmp_path):
    app = build_app(tmp_path / "preview.db")
    client = app.test_client()
    root = dom(client.get("/").get_data(as_text=True))
    assert len(root.find("div", id="lab-grid").find_all("a", cls="lab-card")) == LAB_COUNT
    assert "NexaCorp Portal: running" in root.find("div", cls="env").all_text()
    assert client.get("/environment").status_code == 200
    assert client.get("/labs/xpath1-org-chart-traversal").status_code == 200


def test_screenshot_preview_binds_to_loopback_only(capsys):
    assert preview_main(["--host", "0.0.0.0", "--port", "8791"]) == 2


def test_links_follow_the_bound_address(tmp_path):
    """./nexacorp up 192.168.1.7: every absolute link to the portal uses that address, and the Environment page says
    where the range is published (PUBLIC_PORTAL_URL comes from BIND_ADDRESS in docker-compose.yml)."""
    e = Env(tmp_path, portal_url="http://192.168.1.7:8780")
    for page in ("/", "/labs/auth-employee-signin", "/accounts"):
        html = e.get(page)
        assert "http://192.168.1.7:8780/" in html, page
        assert "http://127.0.0.1:8780" not in html, page
    env_page = e.get("/environment")
    assert "<code>192.168.1.7</code>" in env_page and "returns it to 127.0.0.1" in env_page


def test_default_links_stay_on_loopback(env):
    assert "http://127.0.0.1:8780/" in env.get("/")
    env_page = env.get("/environment")
    assert "<code>127.0.0.1</code>" in env_page and "returns it to 127.0.0.1" not in env_page
