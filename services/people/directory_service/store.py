"""Documents held in memory: one per lab, plus the baseline documents of the non-lab pages.

Each lab owns its own copy of its dataset, its mode, a ``seeded`` flag and the time of its last reset.
Per-reset values arrive from the validator and are written through DOM calls only. Labs whose data
changes at run time (saved searches, onboarding) and the baseline audit log keep a snapshot on the state
volume. A snapshot never holds a per-reset value: every seeded field is blanked in the copy that is
written, so nothing on disk can reveal one.
"""
from __future__ import annotations

import copy
import hashlib
import logging
import os
import tempfile
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from lxml import etree

from .ratelimit import RateLimiter
from .xmlparser import MAX_DOCUMENT_BYTES, XMLRejected, load_document, serialize

log = logging.getLogger("people.store")

MODES = ("vulnerable", "secure")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------------------------ settings
def _repo_app_dir() -> Path:
    return Path(__file__).resolve().parents[3]


@dataclass
class Settings:
    service_key: str = ""
    control_key: str = ""
    lab_password: str = "NexaCorp!2026"
    default_mode: str = "vulnerable"
    data_dir: Path = field(default_factory=lambda: Path("/opt/nexacorp/data"))
    labs_dir: Path = field(default_factory=lambda: Path("/opt/nexacorp/labs"))
    state_dir: Path = field(default_factory=lambda: Path("/var/lib/nexacorp/state"))

    @classmethod
    def from_env(cls, overrides: dict | None = None) -> "Settings":
        env = dict(os.environ)
        env.update({k: str(v) for k, v in (overrides or {}).items()})
        app_dir = _repo_app_dir()
        data_dir = Path(env.get("DATA_DIR") or "/opt/nexacorp/data")
        if not data_dir.is_dir():
            data_dir = app_dir / "services" / "people" / "data" / "baseline"
        labs_dir = Path(env.get("LABS_DIR") or "/opt/nexacorp/labs")
        if not labs_dir.is_dir():
            labs_dir = app_dir / "labs"
        mode = env.get("NEXACORP_DEFAULT_MODE", "vulnerable")
        return cls(
            service_key=env.get("SERVICE_KEY", ""),
            control_key=env.get("CONTROL_KEY", ""),
            lab_password=env.get("LAB_ACCOUNT_PASSWORD") or "NexaCorp!2026",
            default_mode=mode if mode in MODES else "vulnerable",
            data_dir=data_dir,
            labs_dir=labs_dir,
            state_dir=Path(env.get("STATE_DIR") or "/var/lib/nexacorp/state"),
        )


# ------------------------------------------------------------------------------------------ seeds
@dataclass(frozen=True)
class SeedTarget:
    """Where a per-reset value lives: an element (its text) or one of its attributes."""

    name: str
    path: str                     # ElementPath from the root element to the target element
    attribute: str | None = None  # None: the element's text
    scrub: str | None = None      # in snapshots, blank every element matching this path (default: path)

    def write(self, root: etree._Element, value: str) -> None:
        node = root.find(self.path)
        if node is None:
            raise LookupError(f"seed target {self.name} is missing from the dataset")
        if self.attribute:
            node.set(self.attribute, value)
        else:
            node.text = value

    def blank(self, root: etree._Element) -> None:
        for node in root.iterfind(self.scrub or self.path):
            if self.attribute:
                if node.get(self.attribute) is not None:
                    node.set(self.attribute, "")
            else:
                node.text = ""


@dataclass(frozen=True)
class LabSpec:
    lab_id: str
    dataset: str
    seeds: tuple[SeedTarget, ...] = ()
    mutable: bool = False          # keeps a snapshot on the state volume
    identity: bool = False         # holds sign-in accounts (published passwords are set on load)


LAB_SPECS: dict[str, LabSpec] = {spec.lab_id: spec for spec in (
    LabSpec("auth-employee-signin", "identity.xml", identity=True, seeds=(
        SeedTarget("password", "accounts/account[@id='U1042']/password-hash"),)),
    LabSpec("basic-employee-directory", "directory.xml"),
    LabSpec("extract-profile-sections", "directory.xml", seeds=(
        SeedTarget("grant_ref", "employee[@id='E1003']/compensation/equity", "grant-ref"),)),
    LabSpec("blind-username-availability", "directory.xml", mutable=True, seeds=(
        SeedTarget("temporary_password", "onboarding/request[@id='ONB-0412']/temporary-password",
                   scrub="onboarding/request/temporary-password"),)),
    LabSpec("xpath1-org-chart-traversal", "organization.xml", seeds=(
        SeedTarget("codename", "governance/board-committee/initiative[@ref='SI-07']/designation", "label"),)),
    LabSpec("second-order-saved-searches", "directory.xml", mutable=True),
    LabSpec("api-employee-lookup", "directory.xml", seeds=(
        SeedTarget("provisioning_code", "employee[@id='E1001']/access", "provisioning-code"),)),
    # API labs (PLAN §13)
    LabSpec("rest-site-directory-path", "directory.xml"),
    LabSpec("rest-batch-employee-cards", "directory.xml", seeds=(
        SeedTarget("case_ref", "employee[@id='E1002']/hr-record/case-ref"),)),
    LabSpec("rest-internal-headcount-count", "directory.xml", seeds=(
        SeedTarget("passphrase", "succession/plan[@id='SP-03']", "passphrase"),)),
    LabSpec("soap-hr-find-employees", "directory.xml"),
    LabSpec("soap-hr-legacy-soapaction", "directory.xml", seeds=(
        SeedTarget("payroll_pin", "employee[@id='E1004']/payroll", "pin"),)),
    LabSpec("soap-hr-profile-soap12", "directory.xml", mutable=True),
    LabSpec("graphql-department-staff", "directory.xml"),
    LabSpec("graphql-username-aliases", "directory.xml", mutable=True, seeds=(
        SeedTarget("temporary_password", "onboarding/request[@id='ONB-0410']/temporary-password",
                   scrub="onboarding/request/temporary-password"),)),
    LabSpec("graphql-employee-filter-json", "directory.xml", seeds=(
        SeedTarget("access_phrase", "board-briefings/briefing[@id='BB-04']", "access-phrase"),)),
    # Very Hard and Insane REST labs (PLAN §14)
    LabSpec("rest-vh-badge-sync-oracle", "directory.xml", seeds=(
        SeedTarget("override_code", "facilities/site/door[@id='MAN-SR-1']", "override-code"),)),
    LabSpec("rest-vh-skills-matrix-no-quotes", "directory.xml", seeds=(
        SeedTarget("voucher_code", "learning/vouchers/voucher[@id='LV-2026-044']", "code"),)),
    LabSpec("rest-ins-payroll-export-batch", "directory.xml", seeds=(
        SeedTarget("approval_pin", "approvals/approval[@batch='PB-2026-12-JT6']", "pin"),
        SeedTarget("download_key", "vault/key[@batch='PB-2026-12-JT6']", "value"))),
    # Very Hard and Insane SOAP labs (PLAN §14): the PayrollGateway service
    LabSpec("soap-vh-payrun-diagnostics", "directory.xml", seeds=(
        SeedTarget("submission_key", "bureau/submission", "key"),)),
    LabSpec("soap-vh-starter-import-file", "directory.xml"),
    LabSpec("soap-ins-payroll-supervisor", "directory.xml", seeds=(
        SeedTarget("supervisor_passcode", "gateway/supervisor[@username='priya.natarajan']", "passcode"),
        SeedTarget("bank_file_key", "bankfiles/bankfile[@period='2026-12']", "key"))),
    # Very Hard and Insane GraphQL labs (PLAN §14)
    LabSpec("graphql-vh-nested-employee-filter", "directory.xml"),
    LabSpec("graphql-ins-directory-card-tag", "directory.xml", mutable=True, seeds=(
        SeedTarget("distribution_phrase", "board-packs/pack[@id='BP-REM-2026-12']", "distribution-phrase"),
        SeedTarget("pack_key", "secretariat/download[@pack='BP-REM-2026-12']", "key"))),
)}


def _seed_value(target: SeedTarget, value: str) -> str:
    """Seeds of the AUTH lab are passwords: the dataset stores their legacy SHA-256 hash."""
    return sha256_hex(value) if target.name == "password" else value


def set_published_passwords(tree: etree._ElementTree, password: str) -> None:
    digest = sha256_hex(password)
    for account in tree.getroot().iterfind("accounts/account[@published='true']"):
        node = account.find("password-hash")
        if node is not None:
            node.text = digest


# ------------------------------------------------------------------------------------------ files
def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def remove_file(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def _write_snapshot(path: Path, root: etree._Element) -> None:
    data = serialize(root)
    if len(data) > MAX_DOCUMENT_BYTES:
        log.warning("snapshot %s not written: %d bytes exceeds the document limit", path.name, len(data))
        return
    write_atomic(path, data)


# ------------------------------------------------------------------------------------------ labs
class Lab:
    def __init__(self, spec: LabSpec, settings: Settings, limiter: RateLimiter):
        self.spec = spec
        self.settings = settings
        self.limiter = limiter
        self.lock = threading.RLock()
        self.mode = settings.default_mode
        self.seeded = False
        self.last_reset_at: str | None = None
        self.tree: etree._ElementTree | None = None
        self.nodes = 0          # kept up to date so status() never waits behind a running operation
        with self.lock:
            self._load(use_snapshot=True)

    @property
    def lab_id(self) -> str:
        return self.spec.lab_id

    @property
    def dataset_path(self) -> Path:
        return self.settings.labs_dir / self.spec.lab_id / "data" / self.spec.dataset

    @property
    def snapshot_path(self) -> Path:
        return self.settings.state_dir / f"{self.spec.lab_id}.xml"

    @property
    def root(self) -> etree._Element:
        return self.tree.getroot()

    def _load(self, use_snapshot: bool) -> None:
        tree = None
        if self.spec.mutable and use_snapshot and self.snapshot_path.is_file():
            try:
                tree = load_document(self.snapshot_path)
            except (OSError, XMLRejected) as exc:
                log.warning("ignoring the snapshot of %s: %s", self.lab_id, exc)
        if tree is None:
            tree = load_document(self.dataset_path)
        if self.spec.identity:
            set_published_passwords(tree, self.settings.lab_password)
        self.tree = tree
        self.nodes = sum(1 for _ in tree.getroot().iter())

    def reset(self, seed: dict[str, str], keep_state: bool = False) -> None:
        """Reset the lab to its pristine dataset and apply the seed. With keep_state (the validator reseeding a
        restarted service with the values it already holds) the snapshot of learner changes is kept: only the
        per-reset values are written again."""
        with self.lock:
            if not keep_state:
                remove_file(self.snapshot_path)
            self._load(use_snapshot=keep_state)
            for target in self.spec.seeds:
                value = seed.get(target.name, "")
                if value:
                    target.write(self.root, _seed_value(target, value))
            self.seeded = True
            if not keep_state:
                self.last_reset_at = utc_now()
                self.limiter.clear(self.lab_id)

    def set_mode(self, mode: str) -> None:
        self.mode = mode        # read once per operation, at its start: no lock needed

    def persist(self) -> None:
        """Write the lab's snapshot after a change, with every per-reset value blanked."""
        if not self.spec.mutable:
            return
        with self.lock:
            self.nodes = sum(1 for _ in self.root.iter())
            clone = copy.deepcopy(self.root)
            for target in self.spec.seeds:
                target.blank(clone)
            _write_snapshot(self.snapshot_path, clone)

    def status(self) -> dict:
        return {"mode": self.mode, "seeded": self.seeded, "last_reset_at": self.last_reset_at, "nodes": self.nodes}


# ------------------------------------------------------------------------------------------ baseline
class Baseline:
    """Documents behind the non-lab pages. The audit log is the only one that changes."""

    FILES = {"directory": "directory.xml", "identity": "identity.xml",
             "organization": "organization.xml", "audit": "audit-log.xml"}

    def __init__(self, settings: Settings):
        self.settings = settings
        self.lock = threading.RLock()
        self.docs: dict[str, etree._ElementTree] = {}
        with self.lock:
            self._load(use_snapshot=True)

    @property
    def audit_snapshot_path(self) -> Path:
        return self.settings.state_dir / "baseline-audit-log.xml"

    def _load(self, use_snapshot: bool) -> None:
        docs = {}
        for key, name in self.FILES.items():
            docs[key] = None
            if key == "audit" and use_snapshot and self.audit_snapshot_path.is_file():
                try:
                    docs[key] = load_document(self.audit_snapshot_path)
                except (OSError, XMLRejected) as exc:
                    log.warning("ignoring the audit snapshot: %s", exc)
            if docs[key] is None:
                docs[key] = load_document(self.settings.data_dir / name)
        set_published_passwords(docs["identity"], self.settings.lab_password)
        self.docs = docs

    def reset(self) -> None:
        with self.lock:
            remove_file(self.audit_snapshot_path)
            self._load(use_snapshot=False)

    def persist_audit(self) -> None:
        with self.lock:
            _write_snapshot(self.audit_snapshot_path, self.docs["audit"].getroot())

    def __getitem__(self, key: str) -> etree._ElementTree:
        return self.docs[key]


# ------------------------------------------------------------------------------------------ store
class Store:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.limiter = RateLimiter()
        self.labs = {lab_id: Lab(spec, settings, self.limiter) for lab_id, spec in LAB_SPECS.items()}
        self.baseline = Baseline(settings)
