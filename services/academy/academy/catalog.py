"""Lab catalogue: loads and validates labs/<id>/lab-manifest.yaml (contract §5) and walkthrough.md."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

REQUIRED_KEYS = (
    "id", "number", "code", "title", "category", "category_section", "difficulty", "summary", "scenario",
    "objective", "application", "xml", "engine", "cwe", "learning_objectives", "prerequisites", "secrets",
    "completion", "reset", "secure_implementation", "implementation", "xpath", "source_to_sink", "root_cause",
    "remediation", "hints", "academy", "regression_test", "walkthrough",
)
REQUIRED_NESTED = {
    "application": ("feature", "route", "method", "operations", "vulnerable_parameter", "other_parameters",
                    "accounts"),
    "xml": ("data_source", "document_root", "nodes_of_interest"),
    "engine": ("service", "name", "version", "binding", "binding_version", "xpath_version", "variable_binding"),
    "cwe": ("primary", "related"),
    "completion": ("type", "condition", "evidence"),
    "reset": ("procedure", "datasets"),
    "secure_implementation": ("reference", "summary"),
    "implementation": ("vulnerable", "secure", "region_marker"),
    "xpath": ("vulnerable_template", "secure_template"),
    "academy": ("show_query_log",),
}

# Category title -> (URL slug, one-line description), in catalogue order.
CATEGORIES = {
    "Authentication bypass": ("authentication-bypass", "Credential checks built as XPath predicates."),
    "Basic injection": ("basic-injection", "String and numeric contexts in lookups and filters."),
    "Data extraction": ("data-extraction", "Reading nodes the feature never meant to return."),
    "Blind injection": ("blind-injection", "Boolean oracles: one bit per request."),
    "Error-based injection": ("error-based-injection", "Evaluation errors as a channel."),
    "XPath 1.0 techniques": ("xpath-1-0-techniques", "Axes, functions and the index trick."),
    "Second-order injection": ("second-order-injection", "Stored criteria evaluated later."),
    "XML API injection": ("xml-api-injection", "XML request bodies spliced into expressions."),
    # API labs (PLAN §13): the category is the API; the technique is one of the eight categories above.
    "REST API": ("rest-api", "JSON over HTTP: path, query, body, cursor and batch inputs."),
    "SOAP API": ("soap-api", "SOAP envelopes, WSDLs, headers and faults."),
    "GraphQL API": ("graphql-api", "Queries, mutations, variables and introspection."),
}
CATEGORY_ORDER = list(CATEGORIES)
API_CATEGORIES = {"REST API": "rest", "SOAP API": "soap", "GraphQL API": "graphql"}
API_LABELS = {"rest": "REST", "soap": "SOAP", "graphql": "GraphQL"}
TECHNIQUES = [c for c in CATEGORIES if c not in API_CATEGORIES]
CATEGORY_BY_SLUG = {slug: title for title, (slug, _desc) in CATEGORIES.items()}
DIFFICULTIES = ("Beginner", "Intermediate", "Advanced", "Very Hard", "Insane")
# Levels whose lab page and catalogue entry do not name the vulnerable parameter (templates/hard-labs.md).
HIDDEN_PARAMETER_LEVELS = ("Very Hard", "Insane")
# The engine a learner meets, per data service (the filter and the card badge).
ENGINE_LABELS = {"people": "libxml2 (lxml)", "crm": "JDK JAXP", "intranet": "PHP DOMXPath"}
ENGINE_SLUGS = {"people": "lxml", "crm": "jaxp", "intranet": "domxpath"}
ENGINE_ORDER = ("people", "crm", "intranet")
COMPLETION_TYPES = ("session-as", "record-exposure", "value-disclosure", "blind-use")
COMPLETION_LABELS = {
    "session-as": "NexaCorp Portal issues a session for the designated account",
    "record-exposure": "NexaCorp Portal returns the designated record",
    "value-disclosure": "A per-reset value appears in what NexaCorp Portal sent back, and in none of your inputs",
    "blind-use": "The business action succeeds with the per-reset value, after vulnerable oracle requests",
}
ACCOUNT_PASSWORD_PLACEHOLDER = "LAB_ACCOUNT_PASSWORD"

# The published NexaCorp Portal accounts (synthetic). Every other account has a random, unpublished password.
ACCOUNTS = {
    "jordan.reyes": {"display": "Jordan Reyes", "kind": "Employee", "sign_in": "/login",
                     "role": "Operations Analyst (employee)"},
    "nina.patel": {"display": "Nina Patel", "kind": "Employee", "sign_in": "/login",
                   "role": "Service Delivery Manager (line manager, can onboard new starters)"},
    "leo.martins": {"display": "Leo Martins", "kind": "Employee", "sign_in": "/login",
                    "role": "Reporting Analyst (CRM read, analytics, report author)"},
    "accounts@fennwick-bakeries.example": {"display": "Fennwick Bakeries Ltd", "kind": "Customer",
                                           "sign_in": "/account/login",
                                           "role": "Customer portal user (CA-10023)"},
}
_CODE_REF = re.compile(r"^[\w./-]+#[\w-]+$")
_LAB_CODE = re.compile(r"^[A-Z]+(?:-(?:VH|INS))?-\d{2}$")


class ManifestError(ValueError):
    pass


@dataclass
class Lab:
    data: dict
    walkthrough_md: str
    path: Path

    def __getattr__(self, item):  # template access: lab.title, lab.hints, ...
        try:
            return self.data[item]
        except KeyError as exc:
            raise AttributeError(item) from exc

    @property
    def lab_code(self) -> str:
        return str(self.data["code"])

    @property
    def category_slug(self) -> str:
        return CATEGORIES[self.data["category"]][0]

    @property
    def technique(self) -> str:
        """The injection technique of an API lab (one of the eight technique categories), else empty."""
        return str(self.data.get("technique") or "")

    @property
    def technique_slug(self) -> str:
        return CATEGORIES[self.technique][0] if self.technique else ""

    @property
    def api(self) -> str:
        return str(self.data.get("api") or "")

    @property
    def api_label(self) -> str:
        return API_LABELS.get(self.api, "")

    @property
    def api_entry(self) -> dict:
        return self.data.get("api_entry") or {}

    @property
    def difficulty_class(self) -> str:
        return "b-" + self.data["difficulty"].lower().replace(" ", "-")

    @property
    def hides_parameter(self) -> bool:
        """Very Hard and Insane labs leave finding the vulnerable input to the learner."""
        return self.data["difficulty"] in HIDDEN_PARAMETER_LEVELS

    @property
    def service(self) -> str:
        return self.data["engine"]["service"]

    @property
    def engine_label(self) -> str:
        return ENGINE_LABELS.get(self.service, self.data["engine"]["name"])

    @property
    def engine_slug(self) -> str:
        return ENGINE_SLUGS.get(self.service, self.service)

    @property
    def show_query_log(self) -> bool:
        return bool(self.data["academy"].get("show_query_log"))

    @property
    def portal_path(self) -> str:
        """The application route as a link: the first step of a multi-step route, without the query string
        and without path placeholders such as [employeeId]. API labs open their API's developer page."""
        if self.api_entry.get("docs"):
            return str(self.api_entry["docs"])
        route = str(self.data["application"]["route"]).split("→")[0].strip()
        route = route.split("?")[0].split(" ")[0]
        kept = []
        for segment in route.split("/"):
            if "[" in segment or "<" in segment:
                break
            kept.append(segment)
        path = "/".join(kept) or "/"
        return path if path.startswith("/") else "/" + path

    @property
    def account_rows(self) -> list[dict]:
        rows = []
        for account in self.data["application"]["accounts"] or []:
            info = ACCOUNTS.get(account["username"], {})
            rows.append({"username": account["username"], "role": account.get("role") or info.get("role", ""),
                         "sign_in": info.get("sign_in", "/login"), "kind": info.get("kind", "")})
        return rows


def validate_manifest(data: dict, source: str = "manifest") -> None:
    if not isinstance(data, dict):
        raise ManifestError(f"{source}: not a mapping")
    missing = [key for key in REQUIRED_KEYS if key not in data]
    if missing:
        raise ManifestError(f"{source}: missing keys {missing}")
    for section, keys in REQUIRED_NESTED.items():
        value = data[section]
        if not isinstance(value, dict):
            raise ManifestError(f"{source}: {section} must be a mapping")
        absent = [key for key in keys if key not in value]
        if absent:
            raise ManifestError(f"{source}: {section} missing {absent}")
    if not _LAB_CODE.match(str(data["code"])):
        raise ManifestError(f"{source}: code must look like AUTH-01")
    if data["category"] not in CATEGORIES:
        raise ManifestError(f"{source}: unknown category {data['category']!r}")
    if data["category"] in API_CATEGORIES:
        if data.get("technique") not in TECHNIQUES:
            raise ManifestError(f"{source}: an API lab needs a technique, one of {TECHNIQUES}")
        if data.get("api") != API_CATEGORIES[data["category"]]:
            raise ManifestError(f"{source}: api must be {API_CATEGORIES[data['category']]!r} for {data['category']}")
        entry = data.get("api_entry")
        if not isinstance(entry, dict) or not entry.get("endpoint") or not entry.get("docs"):
            raise ManifestError(f"{source}: api_entry needs endpoint and docs")
    elif "technique" in data or "api" in data:
        raise ManifestError(f"{source}: technique and api are for the API categories only")
    if data["difficulty"] not in DIFFICULTIES:
        raise ManifestError(f"{source}: unknown difficulty {data['difficulty']!r}")
    if data["cwe"]["primary"] != "CWE-643":
        raise ManifestError(f"{source}: cwe.primary must be CWE-643 (XPath injection)")
    if str(data["engine"]["xpath_version"]) != "1.0":
        raise ManifestError(f"{source}: engine.xpath_version must be 1.0")
    if data["engine"]["service"] not in ENGINE_LABELS:
        raise ManifestError(f"{source}: engine.service must be one of {sorted(ENGINE_LABELS)}")
    if data["completion"]["type"] not in COMPLETION_TYPES:
        raise ManifestError(f"{source}: unknown completion type {data['completion']['type']!r}")
    if not isinstance(data["application"]["operations"], list) or not data["application"]["operations"]:
        raise ManifestError(f"{source}: application.operations must be a non-empty list")
    for key in ("hints", "learning_objectives", "prerequisites", "source_to_sink", "remediation"):
        if not isinstance(data[key], list) or not data[key]:
            raise ManifestError(f"{source}: {key} must be a non-empty list")
    if len(data["hints"]) < 3:
        raise ManifestError(f"{source}: at least three hints are required")
    if not isinstance(data["secrets"], list):
        raise ManifestError(f"{source}: secrets must be a list")
    accounts = data["application"]["accounts"]
    if not isinstance(accounts, list):
        raise ManifestError(f"{source}: application.accounts must be a list")
    for account in accounts:
        if not isinstance(account, dict) or account.get("username") not in ACCOUNTS:
            raise ManifestError(f"{source}: unknown account {account!r}")
        if account.get("password") != ACCOUNT_PASSWORD_PLACEHOLDER:
            raise ManifestError(f"{source}: account passwords must be the {ACCOUNT_PASSWORD_PLACEHOLDER} placeholder")
    for kind in ("vulnerable", "secure"):
        if not _CODE_REF.match(str(data["implementation"][kind])):
            raise ManifestError(f"{source}: implementation.{kind} must look like path/to/file#region")


class Catalog:
    def __init__(self, labs_dir: Path):
        self.labs_dir = Path(labs_dir)
        self.labs: list[Lab] = []
        self.by_id: dict[str, Lab] = {}
        self.by_code: dict[str, Lab] = {}
        self.reload()

    def reload(self) -> None:
        labs: list[Lab] = []
        if self.labs_dir.is_dir():
            for manifest in sorted(self.labs_dir.glob("*/lab-manifest.yaml")):
                data = load_manifest_file(manifest)
                walkthrough = manifest.parent / str(data.get("walkthrough") or "walkthrough.md")
                text = walkthrough.read_text(encoding="utf-8") if walkthrough.is_file() else ""
                labs.append(Lab(data=data, walkthrough_md=text, path=manifest.parent))
        labs.sort(key=lambda lab: lab.data["number"])
        self.labs = labs
        self.by_id = {lab.data["id"]: lab for lab in labs}
        self.by_code = {lab.lab_code: lab for lab in labs}

    def get(self, lab_id: str) -> Lab | None:
        return self.by_id.get(lab_id)

    def categories(self) -> list[str]:
        return [c for c in CATEGORY_ORDER if any(lab.category == c for lab in self.labs)]

    def engines(self) -> list[tuple[str, str]]:
        """(slug, label) for the engines present, in a stable order."""
        present = {lab.service for lab in self.labs}
        return [(ENGINE_SLUGS[s], ENGINE_LABELS[s]) for s in ENGINE_ORDER if s in present]


def load_manifest_file(manifest: Path) -> dict:
    data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    validate_manifest(data, str(manifest))
    if data["id"] != manifest.parent.name:
        raise ManifestError(f"{manifest}: id {data['id']!r} does not match its folder name")
    return data
