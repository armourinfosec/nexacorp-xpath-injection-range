"""Seeds, snapshots and resets: per-reset values never reach the state volume."""
from __future__ import annotations

import hashlib

from conftest import ALL_LABS, JORDAN, LAB_PASSWORD, NINA, SEEDS


def every_seed_value() -> list[str]:
    values = []
    for seed in SEEDS.values():
        for value in seed.values():
            values += [value, hashlib.sha256(value.encode()).hexdigest()]
    return values


def state_files(state_dir):
    return sorted(p for p in state_dir.rglob("*") if p.is_file())


def test_labs_start_unseeded_in_default_mode(make_service):
    svc = make_service(NEXACORP_DEFAULT_MODE="secure")
    status = svc.control("GET", "status").get_json()
    assert status["service"] == "people"
    assert set(status["labs"]) == set(ALL_LABS)
    for lab in status["labs"].values():
        assert lab["mode"] == "secure" and lab["seeded"] is False and lab["last_reset_at"] is None
        assert lab["nodes"] > 50


def test_reset_seeds_through_the_dom_and_keeps_the_mode(svc):
    svc.mode("api-employee-lookup", "secure")
    svc.reset("api-employee-lookup")
    lab = svc.control("GET", "status").get_json()["labs"]["api-employee-lookup"]
    assert lab["mode"] == "secure" and lab["seeded"] is True
    assert lab["last_reset_at"].endswith("Z") and len(lab["last_reset_at"]) == 20
    store = svc.app.config["STORE"]
    access = store.labs["api-employee-lookup"].root.find("employee[@id='E1001']/access")
    assert access.get("provisioning-code") == SEEDS["api-employee-lookup"]["provisioning_code"]
    identity = store.labs["auth-employee-signin"].root
    published = identity.find("accounts/account[@id='U1104']/password-hash").text
    assert published == hashlib.sha256(LAB_PASSWORD.encode()).hexdigest()


def test_seeded_values_never_reach_the_state_volume(svc, state_dir):
    for lab in ALL_LABS:
        svc.reset(lab)
    nodes_before = svc.control("GET", "status").get_json()["labs"]["blind-username-availability"]["nodes"]
    # Mutations of every mutable dataset, and of the baseline audit log.
    svc.op("onboarding.create", NINA, display="Lena Fischer", username="l.fischer", title="Analyst",
           department="SDM", start="2027-02-01")
    nodes_after = svc.control("GET", "status").get_json()["labs"]["blind-username-availability"]["nodes"]
    assert nodes_after == nodes_before + 5
    svc.op("searches.save", JORDAN, name="Leavers", department="FIN", keyword="zz') or (@status='leaver")
    svc.data("audit_append", action="signin.success", actor="U1104", ip="10.20.4.17", detail="Signed in")
    files = state_files(state_dir)
    names = {p.name for p in files}
    assert {"blind-username-availability.xml", "second-order-saved-searches.xml", "baseline-audit-log.xml"} <= names
    secrets = every_seed_value()
    for path in files:
        content = path.read_text(encoding="utf-8")
        for secret in secrets:
            assert secret not in content, (path.name, secret)
    # The in-memory document still holds the seed: only the written copy is blanked.
    blind = svc.app.config["STORE"].labs["blind-username-availability"].root
    assert blind.findtext("onboarding/request[@id='ONB-0412']/temporary-password") == \
        SEEDS["blind-username-availability"]["temporary_password"]
    assert not [p for p in files if p.name.endswith(".tmp")]


def test_snapshots_survive_a_restart_and_reset_drops_them(make_service, state_dir):
    svc = make_service()
    svc.reset("second-order-saved-searches")
    svc.reset("blind-username-availability")
    svc.op("searches.save", JORDAN, name="Security", department="SEC", keyword="")
    svc.op("onboarding.create", NINA, display="Lena Fischer", username="l.fischer", title="Analyst",
           department="SDM", start="2027-02-01")

    again = make_service()
    names = [s["name"] for s in again.op("searches.list", JORDAN)["result"]["searches"]]
    assert names == ["Finance team", "Manchester NOC", "Security"]
    ids = [r["id"] for r in again.op("onboarding.requests", NINA)["result"]["requests"]]
    assert "ONB-0413" in ids
    # After a restart the lab is unseeded: the blanked temporary password matches nothing.
    reply = again.op("onboarding.activate", None, username="d.kowalczyk",
                     temporary_password=SEEDS["blind-username-availability"]["temporary_password"],
                     new_password="a-new-long-password")
    assert reply["error"]["kind"] == "invalid_code"

    again.reset("second-order-saved-searches")
    again.reset("blind-username-availability")
    assert not (state_dir / "second-order-saved-searches.xml").exists()
    assert not (state_dir / "blind-username-availability.xml").exists()
    names = [s["name"] for s in again.op("searches.list", JORDAN)["result"]["searches"]]
    assert names == ["Finance team", "Manchester NOC"]


def test_baseline_reset_drops_the_audit_snapshot(svc, state_dir):
    svc.data("audit_append", action="profile.view", actor="U1104", ip="10.20.4.17", detail="E1003")
    assert (state_dir / "baseline-audit-log.xml").exists()
    assert svc.data("audit", limit=1)["result"]["events"][0]["detail"] == "E1003"
    r = svc.control("POST", "baseline/reset", {})
    assert r.status_code == 200 and r.get_json() == {"ok": True}
    assert not (state_dir / "baseline-audit-log.xml").exists()
    newest = svc.data("audit", limit=1)["result"]["events"][0]
    assert newest["seq"] == 200 and newest["detail"] == ""


def test_corrupt_snapshot_is_ignored(make_service, state_dir):
    (state_dir / "second-order-saved-searches.xml").write_text('<!DOCTYPE x [<!ENTITY a "b">]><directory/>')
    svc = make_service()
    names = [s["name"] for s in svc.op("searches.list", JORDAN)["result"]["searches"]]
    assert names == ["Finance team", "Manchester NOC"]


def test_reset_validates_the_seed(svc):
    for seed in (["x"], {"grant_ref": 5}, {"grant_ref": "x" * 300}, {"grant_ref": "bad\x00value"}):
        r = svc.control("POST", "labs/extract-profile-sections/reset", {"seed": seed})
        assert r.status_code == 400


def test_reseed_with_keep_state_keeps_learner_changes(make_service, state_dir):
    """The validator reseeds a restarted service with "keep_state": the snapshot survives, the values return."""
    svc = make_service()
    svc.reset("second-order-saved-searches")
    svc.reset("blind-username-availability")
    svc.op("searches.save", JORDAN, name="Security", department="SEC", keyword="")

    again = make_service()
    for lab in ("second-order-saved-searches", "blind-username-availability"):
        r = again.control("POST", f"labs/{lab}/reset", {"seed": SEEDS.get(lab, {}), "keep_state": True})
        assert r.status_code == 200 and r.get_json() == {"ok": True}
    assert (state_dir / "second-order-saved-searches.xml").exists()
    names = [s["name"] for s in again.op("searches.list", JORDAN)["result"]["searches"]]
    assert names == ["Finance team", "Manchester NOC", "Security"]
    # the per-reset value is back in memory, so the approved request can be activated again
    reply = again.op("onboarding.activate", None, username="d.kowalczyk",
                     temporary_password=SEEDS["blind-username-availability"]["temporary_password"],
                     new_password="a-new-long-password")
    assert reply["ok"] is True
