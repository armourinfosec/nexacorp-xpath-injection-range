"""Validator tests: completion rules, seeds, resets, the reconciler, the op → lab map and API authentication.

They run on the host (from app/: ``python3 -m pytest -q services/validator/tests``) and inside the image with
the network disabled:
    docker run --rm --network none --read-only --tmpfs /tmp nexacorp-xpath-injection-range/validator:1.0 \
        python -m pytest -q -p no:cacheprovider /opt/validator/tests

The data services and the portal are replaced by a fake HTTP transport; the real lab manifests are used.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from validator import create_app  # noqa: E402
from validator.clients import ServiceError, requests_transport  # noqa: E402
from validator.config import load_settings  # noqa: E402
from validator.manifests import ManifestError, load_labs, op_map, parse_manifest  # noqa: E402
from validator.reset import main as reset_main  # noqa: E402
from validator.rules import Observation, appears_in_inputs, generate_seed  # noqa: E402
from validator.service import LabService  # noqa: E402
from validator.store import Store  # noqa: E402

ACADEMY = {"X-Academy-Token": "academy-tok"}
OBSERVER = {"X-Observer-Token": "observer-tok"}
URLS = {"people": "http://people:8700", "crm": "http://crm:8700", "intranet": "http://intranet:8700"}
KEYS = {"people": "people-key", "crm": "crm-key", "intranet": "intranet-key"}


def labs_dir() -> Path:
    candidates = [Path(os.environ["LABS_DIR"])] if os.environ.get("LABS_DIR") else []
    candidates += [Path("/opt/nexacorp/labs"), HERE.parent.parent.parent / "labs"]
    for candidate in candidates:
        if candidate.is_dir() and list(candidate.glob("*/lab-manifest.yaml")):
            return candidate
    pytest.skip("lab manifests not found")


LABS_DIR = labs_dir()


# ---------------------------------------------------------------------------- fake peers
class FakeDataService:
    """people, crm or intranet: the control API of contract §1.1, in memory."""

    def __init__(self, name: str, key: str, lab_ids: list[str], mode: str = "vulnerable"):
        self.name = name
        self.key = key
        self.online = True
        self.labs = {lab_id: {"mode": mode, "seeded": False, "seed": None} for lab_id in lab_ids}
        self.calls: list[tuple] = []

    def restart(self, mode: str = "vulnerable") -> None:
        for lab in self.labs.values():
            lab.update(mode=mode, seeded=False, seed=None)

    def handle(self, method: str, path: str, headers: dict, body):
        if path == "/healthz" and method == "GET":
            return 200, {"ok": True, "service": self.name, "engine": "libxml2", "engine_version": "2.14.6",
                         "binding": "lxml", "binding_version": "6.2.1", "xpath_version": "1.0"}
        if headers.get("X-NexaCorp-Control-Key") != self.key:
            return 401, {"ok": False, "error": {"kind": "unauthorized"}}
        self.calls.append((method, path, body))
        if path == "/v1/control/status" and method == "GET":
            return 200, {"service": self.name, "labs": {
                lab_id: {"mode": s["mode"], "seeded": s["seeded"], "last_reset_at": None, "nodes": 100}
                for lab_id, s in self.labs.items()}}
        if path == "/v1/control/info" and method == "GET":
            return 200, {"service": self.name, "engine": "libxml2", "xpath_version": "1.0", "variable_binding": True,
                         "parser": {"resolve_entities": False, "load_dtd": False, "network": False},
                         "process": {"uid": 10001, "read_only_root": True, "egress": False}}
        if path == "/v1/control/baseline/reset" and method == "POST":
            return 200, {"ok": True}
        parts = path.split("/")
        if len(parts) == 6 and parts[:4] == ["", "v1", "control", "labs"] and method == "POST":
            lab = self.labs.get(parts[4])
            if lab is None:
                return 404, {"ok": False, "error": {"kind": "not_found"}}
            if parts[5] == "reset":
                lab.update(seed=dict(body["seed"]), seeded=True)
                return 200, {"ok": True}
            if parts[5] == "mode" and body.get("mode") in ("vulnerable", "secure"):
                lab["mode"] = body["mode"]
                return 200, {"ok": True, "mode": body["mode"]}
        return 404, {"ok": False, "error": {"kind": "not_found"}}


class FakePortal:
    def __init__(self, token: str):
        self.token = token
        self.online = True
        self.revoked: list = []

    def handle(self, method, path, headers, body):
        if path == "/internal/sessions/revoke" and method == "POST":
            if headers.get("X-Lab-Control-Token") != self.token:
                return 401, {"ok": False, "error": {"kind": "unauthorized"}}
            self.revoked.append(body)
            return 200, {"ok": True}
        return 404, {"ok": False}


class FakeTransport:
    """Routes the validator's HTTP calls to the fakes by host; an offline peer raises ServiceError."""

    def __init__(self, peers: dict):
        self.peers = peers
        self.log: list[tuple] = []

    def __call__(self, method, url, headers, body, timeout):
        parts = urlsplit(url)
        peer = self.peers.get(parts.netloc)
        self.log.append((method, url))
        if peer is None or not peer.online:
            raise ServiceError("unreachable (ConnectionError)")
        return peer.handle(method, parts.path, headers, body)


class Clock:
    def __init__(self, start: float = 1_800_000_000.0):
        self.now = start

    def __call__(self) -> float:
        self.now += 0.5          # time moves forward a little on every reading
        return self.now


class Env:
    def __init__(self, tmp_path: Path, default_mode: str = "vulnerable"):
        self.settings = load_settings(
            database_path=tmp_path / "validator.db", labs_dir=LABS_DIR, service_urls=dict(URLS),
            control_keys=dict(KEYS), observer_token="observer-tok", academy_token="academy-tok",
            lab_control_token="control-tok", portal_internal_url="http://portal:9000", default_mode=default_mode)
        labs = load_labs(LABS_DIR)
        self.services = {name: FakeDataService(name, KEYS[name], [lab.lab_id for lab in labs if lab.service == name])
                         for name in URLS}
        self.portal = FakePortal("control-tok")
        self.transport = FakeTransport({**{f"{n}:8700": s for n, s in self.services.items()},
                                        "portal:9000": self.portal})
        self.clock = Clock()
        self.service = LabService(self.settings, Store(self.settings.database_path), transport=self.transport,
                                  clock=self.clock)
        app = create_app(self.settings, service=self.service)
        app.config["TESTING"] = True
        self.client = app.test_client()

    def state(self, lab_id: str) -> dict:
        return self.service.store.get(lab_id)

    def seed(self, lab_id: str) -> dict:
        return self.state(lab_id)["seed"]

    def solved(self, lab_id: str) -> bool:
        return self.state(lab_id)["solved"]

    def observe(self, op: str, expect: int = 200, **fields) -> dict:
        lab = self.service.by_op.get(op)
        body = {"op": op, "service": lab.service if lab else "people", "trigger": "interactive",
                "actor": "U1104", "request_ref": "r-1", "inputs": {}, "output_text": "", "status": 200,
                "service_mode": "vulnerable", "selected": [], "error_kind": None, "expression": "", "event": None}
        body.update(fields)
        response = self.client.post("/v1/observations", json=body, headers=OBSERVER)
        assert response.status_code == expect, response.get_data(as_text=True)
        return response.get_json()

    def lab_json(self, lab_id: str) -> dict:
        response = self.client.get(f"/v1/labs/{lab_id}", headers=ACADEMY)
        assert response.status_code == 200
        return response.get_json()


@pytest.fixture()
def env(tmp_path):
    e = Env(tmp_path)
    e.service.reconcile_once()          # first pass: every lab gets its first values
    return e


# ---------------------------------------------------------------------------- manifests and op map
def test_real_manifests_load():
    labs = load_labs(LABS_DIR)
    assert len(labs) == 58
    assert [lab.number for lab in labs] == list(range(1, 59))
    assert {lab.service for lab in labs} == {"people", "crm", "intranet"}
    assert {lab.completion.type for lab in labs} == {"session-as", "record-exposure", "value-disclosure",
                                                     "blind-use"}


def test_op_map_covers_every_manifest_op_exactly_once():
    labs = load_labs(LABS_DIR)
    mapping = op_map(labs)
    raw_ops = []
    for manifest in sorted(LABS_DIR.glob("*/lab-manifest.yaml")):
        data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        for op in data["application"]["operations"]:
            raw_ops.append(op)
            assert mapping[op].lab_id == data["id"]
    assert len(raw_ops) == len(set(raw_ops)) == len(mapping)


def test_op_claimed_by_two_labs_is_rejected():
    first = yaml.safe_load((LABS_DIR / "auth-employee-signin" / "lab-manifest.yaml").read_text())
    second = yaml.safe_load((LABS_DIR / "basic-employee-directory" / "lab-manifest.yaml").read_text())
    second["application"]["operations"].append("auth.signin")
    with pytest.raises(ManifestError):
        op_map([parse_manifest(first), parse_manifest(second)])


def test_manifest_rejects_unknown_completion_type():
    data = yaml.safe_load((LABS_DIR / "auth-employee-signin" / "lab-manifest.yaml").read_text())
    data["completion"]["type"] = "payload-match"
    with pytest.raises(ManifestError):
        parse_manifest(data)


def test_revoke_targets():
    labs = {lab.code: lab for lab in load_labs(LABS_DIR)}
    assert labs["AUTH-01"].revoke_accounts == ["U1042"]
    assert labs["AUTH-02"].revoke_accounts == ["PA-0442"]
    assert labs["ERR-02"].revoke_accounts == ["PA-0587"]
    assert labs["BLIND-02"].revoke_accounts == []
    assert labs["INJ-01"].revoke_accounts == []
    assert labs["REST-02"].revoke_accounts == ["PA-0469"]   # partner API tokens of the target
    assert labs["REST-07"].revoke_accounts == []
    assert labs["SOAP-02"].revoke_accounts == []        # an integration account: no portal session to revoke
    assert labs["GQL-03"].revoke_accounts == ["PA-0491"]   # the partner token partnerLogin issued


# ---------------------------------------------------------------------------- seeds
def test_seeds_follow_manifest_alphabets_and_lengths(env):
    for lab in env.service.labs:
        seed = env.seed(lab.lab_id)
        assert set(seed) == {s.name for s in lab.secrets}
        for spec in lab.secrets:
            value = seed[spec.name]
            assert value.startswith(spec.prefix)
            body = value[len(spec.prefix):]
            assert len(body) == spec.length and set(body) <= set(spec.alphabet)
        # the service received exactly the stored values
        assert env.services[lab.service].labs[lab.lab_id]["seed"] == seed


def test_seeds_rotate_on_reset(env):
    for lab in env.service.labs:
        if not lab.secrets:
            continue
        before = env.seed(lab.lab_id)
        r = env.client.post(f"/v1/labs/{lab.lab_id}/reset", headers=ACADEMY)
        assert r.status_code == 200 and r.get_json()["ok"] is True
        after = env.seed(lab.lab_id)
        assert after != before
        assert env.services[lab.service].labs[lab.lab_id]["seed"] == after


def test_generate_seed_distribution():
    lab = next(lab for lab in load_labs(LABS_DIR) if lab.code == "BLIND-01")
    values = {generate_seed(lab)["release_code"] for _ in range(50)}
    assert len(values) == 50


# ---------------------------------------------------------------------------- session-as
def test_session_as_solves_on_a_session_for_the_target(env):
    env.observe("auth.signin", inputs={"username": "amelia.hart' or 'a'='b", "password": "x"},
                event={"type": "session.issued", "object": "U1042"}, status=302)
    assert env.solved("auth-employee-signin")
    data = env.lab_json("auth-employee-signin")
    assert data["solved"] and data["solved_at"] and "session issued for U1042" in data["evidence"]


def test_session_as_needs_the_designated_account(env):
    env.observe("auth.signin", event={"type": "session.issued", "object": "U1104"})
    env.observe("auth.signin", event=None, status=200, error_kind="invalid_credentials")
    assert not env.solved("auth-employee-signin")


def test_session_as_secure_mode_never_solves(env):
    env.observe("auth.signin", service_mode="secure", event={"type": "session.issued", "object": "U1042"})
    assert not env.solved("auth-employee-signin")
    data = env.lab_json("auth-employee-signin")
    assert data["blocked"] == 1 and data["activity"][0]["blocked"] is True


def test_stored_mode_must_also_be_vulnerable(env):
    env.client.post("/v1/labs/auth-employee-signin/mode", json={"mode": "secure"}, headers=ACADEMY)
    # a service that wrongly reports "vulnerable" while the validator's record says secure
    env.observe("auth.signin", service_mode="vulnerable", event={"type": "session.issued", "object": "U1042"})
    assert not env.solved("auth-employee-signin")


def test_op_of_another_lab_does_not_solve(env):
    # AUTH-01's account signed in through AUTH-02's operation: it belongs to AUTH-02, which wants PA-0442
    env.observe("portal.signin", event={"type": "session.issued", "object": "U1042"})
    assert not env.solved("auth-employee-signin") and not env.solved("auth-customer-portal")
    # INJ-01's record reported by INJ-02's operation
    env.observe("departments.lookup", selected=["E1199"])
    assert not env.solved("basic-employee-directory")
    # AUTH-02 solves only through its own operation
    env.observe("portal.signin", event={"type": "session.issued", "object": "PA-0442"})
    assert env.solved("auth-customer-portal")


def test_unknown_operation_is_ignored(env):
    assert env.observe("no.such.op", expect=202)["accepted"] is False


def test_observation_answer_carries_no_lab_wording(env):
    body = env.observe("auth.signin", event={"type": "session.issued", "object": "U1042"})
    assert body == {"ok": True, "accepted": True}


# ---------------------------------------------------------------------------- record exposure
def test_record_exposure(env):
    env.observe("directory.search", inputs={"q": "smith"}, selected=["E1001", "E1002"])
    assert not env.solved("basic-employee-directory")
    env.observe("directory.search", inputs={"q": "x') or ('1'='1"}, selected=["E1001", "E1199"],
                service_mode="secure")
    assert not env.solved("basic-employee-directory")
    env.observe("directory.search", inputs={"q": "x') or ('1'='1"}, selected=["E1001", "E1199"])
    assert env.solved("basic-employee-directory")
    assert "E1199 rendered by directory.search" in env.state("basic-employee-directory")["evidence"]


def test_so01_needs_the_dashboard_trigger(env):
    lab = "second-order-saved-searches"
    env.observe("searches.preview", selected=["E0871"])                       # not the checked operation
    env.observe("searches.run_for_owner", trigger="interactive", selected=["E0871"])
    assert not env.solved(lab)
    env.observe("searches.run_for_owner", trigger="dashboard", selected=["E0871"], service_mode="secure")
    assert not env.solved(lab)
    env.observe("searches.run_for_owner", trigger="dashboard", selected=["E1001", "E0871"])
    assert env.solved(lab)


def test_so02_needs_a_scheduled_run_viewed(env):
    lab = "second-order-report-builder"
    env.observe("reports.run_view", trigger="interactive", selected=["C-20602"])
    env.observe("reports.create", trigger="interactive", selected=["C-20602"])
    assert not env.solved(lab)
    env.observe("reports.run_view", trigger="scheduled-view", selected=["C-20401", "C-20602"])
    assert env.solved(lab)


# ---------------------------------------------------------------------------- value disclosure
def test_value_disclosure_solves_on_genuine_output(env):
    lab = "extract-profile-sections"
    secret = env.seed(lab)["grant_ref"]
    env.observe("profile.section", inputs={"employee_id": "E1003", "section": "contact'] | //equity/@grant-ref | x['"},
                output_text=f"<td>Grant reference</td><td>{secret}</td>")
    assert env.solved(lab)
    evidence = env.state(lab)["evidence"]
    assert evidence.startswith("secret EQ-… returned by profile.section") and secret not in evidence


def test_value_disclosure_typed_in_does_not_count(env):
    lab = "extract-profile-sections"
    secret = env.seed(lab)["grant_ref"]
    env.observe("profile.section", inputs={"section": secret}, output_text=f"<p>{secret}</p>")
    env.observe("profile.section", inputs={"section": f"x{secret}y"}, output_text=f"<p>{secret}</p>")
    # split across two inputs and joined in the output
    env.observe("profile.section", inputs={"employee_id": secret[:6], "section": secret[6:]},
                output_text=f"<p>{secret}</p>")
    # inside a list input
    env.observe("profile.section", inputs={"section": ["a", secret]}, output_text=f"<p>{secret}</p>")
    assert not env.solved(lab)


def test_value_disclosure_secure_mode_and_other_labs(env):
    lab = "extract-customer-search-union"
    secret = env.seed(lab)["account_ref"]
    env.observe("customers.search", service_mode="secure", output_text=secret)
    assert not env.solved(lab)
    # EXT-02's value shown by EXT-01's operation does not solve EXT-02 (nor EXT-01)
    env.observe("profile.section", output_text=secret)
    assert not env.solved(lab) and not env.solved("extract-profile-sections")
    # a value of another lab does not solve this one
    env.observe("customers.search", output_text=env.seed("error-revenue-analytics")["facility_reference"])
    assert not env.solved(lab)
    env.observe("customers.search", inputs={"q": "x') or 1=1 or ('"}, output_text=f"<td>{secret}</td>")
    assert env.solved(lab)


def test_value_disclosure_old_value_after_reset(env):
    lab = "error-revenue-analytics"
    old = env.seed(lab)["facility_reference"]
    env.client.post(f"/v1/labs/{lab}/reset", headers=ACADEMY)
    env.observe("analytics.segment_revenue", output_text=f"report_error: {old}")
    assert not env.solved(lab)
    env.observe("analytics.segment_revenue", output_text=f"report_error: {env.seed(lab)['facility_reference']}")
    assert env.solved(lab)


def test_api01_value_in_xml_output(env):
    lab = "api-employee-lookup"
    code = env.seed(lab)["provisioning_code"]
    env.observe("api.employees_search", trigger="api", inputs={"body": "<employeeSearch>...</employeeSearch>"},
                output_text=f"<employeeSearchResponse><v>{code}</v></employeeSearchResponse>")
    assert env.solved(lab)


# ---------------------------------------------------------------------------- blind use
def test_blind_use_needs_a_preceding_oracle(env):
    lab = "blind-document-search"
    release = {"type": "document.released", "object": "DOC-2026-0187"}
    env.observe("documents.release", event=release)
    assert not env.solved(lab)
    # an oracle request against the patched build does not count
    env.observe("documents.search", service_mode="secure", inputs={"q": "x"})
    env.observe("documents.release", event=release)
    assert not env.solved(lab)
    for i in range(3):
        env.observe("documents.search", inputs={"q": f"a' and substring(//release/@code,1,1)='{i}"})
    env.observe("documents.release", event={"type": "document.released", "object": "DOC-2026-0001"})
    assert not env.solved(lab)
    env.observe("documents.release", event=release)
    assert env.solved(lab)
    assert "DOC-2026-0187 released after 3 documents.search requests" in env.state(lab)["evidence"]


def test_blind_use_event_from_a_secure_run_does_not_count(env):
    lab = "blind-username-availability"
    env.observe("onboarding.username_available", inputs={"username": "x' or '1'='1"})
    env.observe("onboarding.activate", service_mode="secure", event={"type": "account.activated", "object": "ONB-0412"})
    assert not env.solved(lab)
    env.observe("onboarding.activate", event={"type": "account.activated", "object": "ONB-0412"})
    assert env.solved(lab)


def test_err02_oracle_must_have_raised_an_error(env):
    lab = "error-password-recovery"
    recovered = {"type": "recovery.completed", "object": "PA-0587"}
    env.observe("portal.request_recovery", inputs={"number": "CA-10587", "email": "a"})
    env.observe("portal.request_recovery", inputs={"number": "CA-10587", "email": "b"}, error_kind="validation",
                status=400)
    env.observe("portal.recover", event=recovered)
    assert not env.solved(lab)
    env.observe("portal.request_recovery", inputs={"email": "x' and count('e') and '"}, status=500,
                error_kind="internal", service_mode="secure")
    env.observe("portal.recover", event=recovered)
    assert not env.solved(lab)
    env.observe("portal.request_recovery", inputs={"email": "x' and count('e') and '"}, status=500,
                error_kind="internal")
    env.observe("portal.recover", event=recovered)
    assert env.solved(lab)
    assert "(1 raised an evaluation error)" in env.state(lab)["evidence"]


def test_xp_labs_blind_use(env):
    env.observe("org.unit", inputs={"code": "OPS"})
    env.observe("org.open_briefing", event={"type": "briefing.opened", "object": "SI-07"})
    assert env.solved("xpath1-org-chart-traversal")
    env.observe("archives.unlock", event={"type": "archive.unlocked", "object": "LH-2026-03"})
    assert not env.solved("xpath1-expert-search-axes")
    env.observe("documents.expert_search", inputs={"filter": "x"})
    env.observe("archives.unlock", event={"type": "archive.unlocked", "object": "LH-2026-03"})
    assert env.solved("xpath1-expert-search-axes")


def test_oracle_before_the_reset_does_not_count(env):
    lab = "blind-document-search"
    env.observe("documents.search", inputs={"q": "x"})
    env.client.post(f"/v1/labs/{lab}/reset", headers=ACADEMY)
    env.observe("documents.release", event={"type": "document.released", "object": "DOC-2026-0187"})
    assert not env.solved(lab)


# ---------------------------------------------------------------------------- timing: observations before the reset
def test_observation_that_predates_the_last_reset_does_not_count(env):
    lab = "basic-employee-directory"
    env.client.post(f"/v1/labs/{lab}/reset", headers=ACADEMY)
    reset_at = env.state(lab)["last_reset_at"]
    env.clock.now = reset_at - 30          # the observation is stamped before the reset completed
    env.observe("directory.search", selected=["E1199"])
    assert not env.solved(lab)
    assert env.lab_json(lab)["activity"][0]["outcome"] == "stale"
    env.clock.now = reset_at + 5
    env.observe("directory.search", selected=["E1199"])
    assert env.solved(lab)


# ---------------------------------------------------------------------------- resets
def test_reset_one_lab(env):
    lab = "auth-employee-signin"
    env.observe("auth.signin", event={"type": "session.issued", "object": "U1042"}, expression="/identity/x")
    assert env.solved(lab) and env.lab_json(lab)["activity"]
    before = env.seed(lab)
    r = env.client.post(f"/v1/labs/{lab}/reset", headers=ACADEMY).get_json()
    assert r["ok"] is True and r["problems"] == [] and r["solved"] is False and r["evidence"] is None
    assert env.seed(lab) != before
    people = env.services["people"]
    assert ("POST", f"/v1/control/labs/{lab}/reset", {"seed": env.seed(lab)}) in people.calls
    assert ("POST", f"/v1/control/labs/{lab}/mode", {"mode": "vulnerable"}) in people.calls
    assert env.portal.revoked[-1] == {"accounts": ["U1042"]}
    detail = env.lab_json(lab)
    assert detail["activity"] == [] and detail["expressions"] == [] and detail["observations"] == 0


def test_reset_blind02_revokes_nothing_specific(env):
    env.client.post("/v1/labs/blind-username-availability/reset", headers=ACADEMY)
    env.client.post("/v1/labs/basic-employee-directory/reset", headers=ACADEMY)
    assert env.portal.revoked == []


def test_reset_with_service_offline_reseeds_later(env):
    lab = env.service.lab("extract-profile-sections")
    env.services["people"].online = False
    r = env.client.post(f"/v1/labs/{lab.lab_id}/reset", headers=ACADEMY).get_json()
    assert r["ok"] is False and r["problems"] and r["seeded"] is False
    assert env.state(lab.lab_id)["needs_seed"]
    env.services["people"].online = True
    env.service.reconcile_once()
    assert not env.state(lab.lab_id)["needs_seed"]
    assert env.services["people"].labs[lab.lab_id]["seed"] == env.seed(lab.lab_id)
    assert env.lab_json(lab.lab_id)["seeded"] is True


def test_reset_all(env):
    seeds = {lab.lab_id: env.seed(lab.lab_id) for lab in env.service.labs}
    for lab in env.service.labs:
        env.service.store.update(lab.lab_id, solved_at=1.0, evidence="x")
    r = env.client.post("/v1/reset-all", headers=ACADEMY).get_json()
    assert r["ok"] is True and len(r["labs"]) == 58 and not any(v["solved"] for v in r["labs"])
    for name, svc in env.services.items():
        assert ("POST", "/v1/control/baseline/reset", {}) in svc.calls
    assert env.portal.revoked == [{"all": True}]
    for lab in env.service.labs:
        if lab.secrets:
            assert env.seed(lab.lab_id) != seeds[lab.lab_id]


def test_reset_cli(env, capsys):
    assert reset_main(["nope"], service=env.service) == 2
    before = env.seed("api-employee-lookup")
    assert reset_main(["api-employee-lookup"], service=env.service) == 0
    assert env.seed("api-employee-lookup") != before
    assert reset_main(["all"], service=env.service) == 0
    assert "Reset 58 labs" in capsys.readouterr().out


# ---------------------------------------------------------------------------- reconciler
def test_first_reconcile_seeds_every_lab_and_sets_modes(tmp_path):
    e = Env(tmp_path, default_mode="secure")
    for lab in e.service.labs:
        assert e.state(lab.lab_id)["seed"] is None
    e.service.reconcile_once()
    for lab in e.service.labs:
        remote = e.services[lab.service].labs[lab.lab_id]
        assert remote["seeded"] and remote["seed"] == e.seed(lab.lab_id) and remote["mode"] == "secure"
        assert e.lab_json(lab.lab_id)["seeded"] is True


def test_reconciler_reseeds_a_restarted_service_with_the_stored_values(env):
    lab = "blind-document-search"
    stored = env.seed(lab)
    reset_at = env.state(lab)["last_reset_at"]
    env.observe("documents.search", inputs={"q": "x"})
    intranet = env.services["intranet"]
    intranet.restart()                       # the container restarted: values gone, seeded false
    assert intranet.labs[lab]["seed"] is None
    env.service.reconcile_once()
    assert intranet.labs[lab]["seed"] == stored and intranet.labs[lab]["seeded"]
    assert env.seed(lab) == stored and env.state(lab)["last_reset_at"] == reset_at   # not a reset
    # the learner's earlier oracle requests still count
    env.observe("documents.release", event={"type": "document.released", "object": "DOC-2026-0187"})
    assert env.solved(lab)


def test_reconciler_fixes_a_mode_mismatch(env):
    env.client.post("/v1/labs/basic-project-year-filter/mode", json={"mode": "secure"}, headers=ACADEMY)
    crm = env.services["crm"]
    assert crm.labs["basic-project-year-filter"]["mode"] == "secure"
    crm.restart(mode="vulnerable")           # e.g. recreated with NEXACORP_DEFAULT_MODE=vulnerable
    env.service.reconcile_once()
    assert crm.labs["basic-project-year-filter"]["mode"] == "secure"
    assert crm.labs["basic-project-year-filter"]["seeded"]          # reseeded with the stored values too
    assert crm.labs["basic-project-year-filter"]["seed"] == env.seed("basic-project-year-filter")


def test_reconciler_tolerates_services_being_down(env):
    for svc in env.services.values():
        svc.online = False
    env.portal.online = False
    env.service.reconcile_once()             # must not raise
    data = env.client.get("/v1/labs", headers=ACADEMY).get_json()
    assert data["portal"]["reachable"] is False
    assert all(lab["seeded"] is False for lab in data["labs"])
    assert data["services"]["people"]["online"] is False


def test_launch_switches_back_to_vulnerable(env):
    lab = "basic-department-lookup"
    env.client.post(f"/v1/labs/{lab}/mode", json={"mode": "secure"}, headers=ACADEMY)
    assert env.services["intranet"].labs[lab]["mode"] == "secure"
    r = env.client.post(f"/v1/labs/{lab}/launch", headers=ACADEMY).get_json()
    assert r["mode"] == "vulnerable" and r["seeded"] is True
    assert env.services["intranet"].labs[lab]["mode"] == "vulnerable"


def test_mode_all(env):
    r = env.client.post("/v1/mode-all", json={"mode": "secure"}, headers=ACADEMY).get_json()
    assert r["ok"] is True and all(v["mode"] == "secure" for v in r["labs"])
    assert all(s["mode"] == "secure" for svc in env.services.values() for s in svc.labs.values())
    assert env.client.post("/v1/mode-all", json={"mode": "off"}, headers=ACADEMY).status_code == 400


# ---------------------------------------------------------------------------- academy API
def test_labs_listing_fields(env):
    data = env.client.get("/v1/labs", headers=ACADEMY).get_json()
    assert len(data["labs"]) == 58 and data["portal"]["reachable"] is True
    for view in data["labs"]:
        assert {"id", "mode", "seeded", "solved", "solved_at", "evidence", "last_reset_at", "observations",
                "blocked"} <= set(view)


def test_query_log_only_for_labs_that_show_it(env):
    env.observe("directory.search", expression="/directory/employee[@listed='true' and contains(name, 'x')]")
    env.observe("profile.section", expression="/directory/employee[@id='E1003']/x")
    shown = env.lab_json("basic-employee-directory")
    assert shown["expressions"][0]["expression"].startswith("/directory/employee[@listed")
    assert "expressions" not in env.lab_json("extract-profile-sections")
    with_log = {lab.code for lab in env.service.labs if "expressions" in env.lab_json(lab.lab_id)}
    assert with_log == {"AUTH-01", "INJ-01", "INJ-02", "INJ-03", "REST-01", "REST-02", "REST-03",
                        "SOAP-01", "SOAP-02", "SOAP-03", "GQL-01", "GQL-02"}


def test_activity_newest_first(env):
    env.observe("directory.search", inputs={"q": "a"})
    env.observe("directory.search", inputs={"q": "b"}, service_mode="secure", status=200)
    activity = env.lab_json("basic-employee-directory")["activity"]
    assert [a["mode"] for a in activity] == ["secure", "vulnerable"]
    assert {"time", "op", "mode", "status", "summary"} <= set(activity[0])


def test_secrets_never_reach_the_academy(env):
    for lab in env.service.labs:
        text = str(env.lab_json(lab.lab_id)) + str(env.client.get("/v1/labs", headers=ACADEMY).get_json())
        for value in env.seed(lab.lab_id).values():
            assert value not in text


def test_observations_are_capped_per_lab(env):
    for i in range(210):
        env.observe("departments.lookup", inputs={"code": str(i)})
    assert env.service.store.count("basic-department-lookup") == 200
    assert env.lab_json("basic-department-lookup")["observations"] == 210


def test_environment(env):
    data = env.client.get("/v1/environment", headers=ACADEMY).get_json()
    assert set(data["services"]) == {"people", "crm", "intranet"}
    people = data["services"]["people"]
    assert people["health"]["xpath_version"] == "1.0" and people["info"]["process"]["uid"] == 10001
    assert "auth-employee-signin" in people["status"]["labs"]
    assert data["portal"]["reachable"] is True
    env.services["crm"].online = False
    data = env.client.get("/v1/environment", headers=ACADEMY).get_json()
    assert data["services"]["crm"]["health"] is None and data["services"]["crm"]["errors"]


# ---------------------------------------------------------------------------- authentication and input
def test_tokens_required(env):
    client = env.client
    assert client.get("/healthz").status_code == 200
    assert client.post("/v1/observations", json={"op": "auth.signin"}).status_code == 401
    assert client.post("/v1/observations", json={"op": "auth.signin"}, headers=ACADEMY).status_code == 401
    assert client.post("/v1/observations", json={"op": "auth.signin"},
                       headers={"X-Observer-Token": "observer-tok-wrong"}).status_code == 401
    assert client.get("/v1/labs").status_code == 401
    assert client.get("/v1/labs", headers=OBSERVER).status_code == 401
    assert client.get("/v1/labs/auth-employee-signin", headers={"X-Academy-Token": ""}).status_code == 401
    for path in ("/v1/labs/auth-employee-signin/launch", "/v1/labs/auth-employee-signin/reset",
                 "/v1/labs/auth-employee-signin/mode", "/v1/reset-all", "/v1/mode-all"):
        assert client.post(path, json={"mode": "secure"}, headers={"X-Academy-Token": "wrong"}).status_code == 401
    assert client.get("/v1/environment").status_code == 401
    assert client.get("/v1/labs/nope", headers=ACADEMY).status_code == 404
    assert not env.solved("auth-employee-signin")


def test_empty_configured_token_locks_the_api(tmp_path):
    e = Env(tmp_path)
    e.settings.academy_token = ""
    assert e.client.get("/v1/labs", headers={"X-Academy-Token": ""}).status_code == 401


def test_bad_observation_bodies(env):
    post = lambda body: env.client.post("/v1/observations", json=body, headers=OBSERVER).status_code  # noqa: E731
    assert env.client.post("/v1/observations", data="x", headers=OBSERVER).status_code == 400
    assert post({"inputs": {}}) == 400
    assert post({"op": "auth.signin", "inputs": []}) == 400
    assert post({"op": "auth.signin", "selected": "E1199"}) == 400
    assert post({"op": "auth.signin", "event": "session.issued"}) == 400
    assert env.client.post("/v1/labs/auth-employee-signin/mode", json={"mode": "x"}, headers=ACADEMY).status_code == 400


def test_appears_in_inputs():
    assert appears_in_inputs("123", {"a": "x123y"})
    assert appears_in_inputs("1234", {"a": "12", "b": "34"})
    assert appears_in_inputs("abc", {"a": ["x", {"y": "abc"}]})
    assert not appears_in_inputs("1234", {"a": "1200+34"})
    assert not appears_in_inputs("", {"a": ""})


def test_observation_parsing():
    obs = Observation.from_json({"op": "directory.search", "inputs": {"n": 5}, "status": "500",
                                 "error_kind": "internal", "output_text": None, "selected": [1, "E2"]})
    assert obs.status == 500 and obs.is_error and obs.output_text == "" and obs.selected == ["1", "E2"]
    assert "n:1:" in obs.inputs_summary() and "5" not in obs.inputs_summary().split(":")[1:2]


def test_requests_transport_reports_unreachable_peers():
    with pytest.raises(ServiceError):
        requests_transport("GET", "http://127.0.0.1:9/healthz", {}, None, 1.0)
