#!/usr/bin/env python3
"""Host-side isolation inspection of a running NexaCorp XPath Injection Range (standard library only).

    python3 tools/verify_isolation.py [--project nexacorp-xpath-injection-range] [--egress]

Without --egress it reads `docker inspect` for every container of the compose project and checks the
isolation model of docs/security-model.md: only the gateway publishes ports, and only on loopback; every
service runs as a non-root user on a read-only root with no capabilities, no-new-privileges and process,
memory and CPU limits; nothing is bind-mounted and no Docker socket is present; the XML data services sit
on `xmlnet` only; front, xmlnet and control are internal networks, and xmlnet and control have an isolated
gateway (no host address).

With --egress it runs a probe inside each XML data service (with that runtime's own interpreter) and in
the validator: TCP to 1.1.1.1:443, to 169.254.169.254:80 and to the xmlnet gateway address must fail, DNS
for example.com must fail, and the academy must be unreachable from the data services.
Exits 0 when every check passes.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

DATA_SERVICES = {"people", "crm", "intranet"}
ALL_SERVICES = {"gateway", "portal", "people", "crm", "intranet", "validator", "academy"}
LOOPBACK = {"127.0.0.1", "::1", "localhost"}
EXPECTED_NETS = {
    "gateway": {"edge", "front"}, "portal": {"front", "xmlnet"}, "people": {"xmlnet"}, "crm": {"xmlnet"},
    "intranet": {"xmlnet"}, "validator": {"xmlnet", "control"}, "academy": {"front", "control"},
}


def docker_json(*args: str):
    out = subprocess.run(["docker", *args], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def containers_of(project: str) -> dict:
    ids = subprocess.run(["docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={project}"],
                         capture_output=True, text=True, check=True).stdout.split()
    if not ids:
        return {}
    out = {}
    for c in docker_json("inspect", *ids):
        svc = c["Config"]["Labels"].get("com.docker.compose.service", c["Name"])
        if c["Config"]["Labels"].get("com.docker.compose.oneoff") == "True":
            continue
        out[svc] = c
    return out


def inspect(project: str) -> int:
    services = containers_of(project)
    if not services:
        print(f"no running containers for project {project}")
        return 1
    failures: list[str] = []
    checked = 0

    def check(ok: bool, what: str) -> None:
        nonlocal checked
        checked += 1
        if not ok:
            failures.append(what)

    for name in sorted(ALL_SERVICES):
        check(name in services, f"{name}: not running")
    for svc, c in services.items():
        host = c["HostConfig"]
        published = [(b.get("HostIp", ""), b.get("HostPort", ""))
                     for bindings in (c["NetworkSettings"].get("Ports") or {}).values() if bindings
                     for b in bindings]
        nets = {n.split("_", 1)[-1] if n.startswith(project + "_") else n
                for n in (c["NetworkSettings"].get("Networks") or {})}
        check(host.get("NetworkMode") != "host", f"{svc}: network_mode host")
        check(not host.get("Privileged"), f"{svc}: privileged")
        binds = [m for m in c.get("Mounts", []) if m.get("Type") == "bind"]
        check(not binds, f"{svc}: bind mounts {[m.get('Source') for m in binds]}")
        check(not any("docker.sock" in (m.get("Source") or "") for m in c.get("Mounts", [])),
              f"{svc}: Docker socket mounted")
        if svc == "gateway":
            check(bool(published), "gateway: publishes no port")
            for ip, port in published:
                check(ip in LOOPBACK, f"gateway: port {port} published on {ip or 'all interfaces'}")
        else:
            check(not published, f"{svc}: publishes {published}")
        if svc in EXPECTED_NETS:
            check(nets == EXPECTED_NETS[svc], f"{svc}: networks {sorted(nets)} (expected {sorted(EXPECTED_NETS[svc])})")
        user = c["Config"].get("User") or ""
        check(user not in ("", "0", "root") and not user.startswith("0:"), f"{svc}: runs as root ({user!r})")
        check(bool(host.get("ReadonlyRootfs")), f"{svc}: root filesystem is writable")
        check("ALL" in (host.get("CapDrop") or []), f"{svc}: capabilities not dropped")
        check(not host.get("CapAdd"), f"{svc}: capabilities added {host.get('CapAdd')}")
        check(any("no-new-privileges" in s for s in host.get("SecurityOpt") or []), f"{svc}: no-new-privileges missing")
        if svc in ALL_SERVICES:
            check((host.get("PidsLimit") or 0) > 0, f"{svc}: no pids limit")
            check((host.get("Memory") or 0) > 0, f"{svc}: no memory limit")
            check((host.get("NanoCpus") or 0) > 0, f"{svc}: no CPU limit")
        for m in c.get("Mounts", []):
            check(m.get("Type") in ("volume", "tmpfs"), f"{svc}: unexpected mount {m.get('Type')} {m.get('Destination')}")

    nets = docker_json("network", "inspect", *[f"{project}_{n}" for n in ("edge", "front", "xmlnet", "control")])
    by_name = {n["Name"].split("_", 1)[-1]: n for n in nets}
    for n in ("front", "xmlnet", "control"):
        check(bool(by_name.get(n, {}).get("Internal")), f"network {n}: not internal")
    for n in ("xmlnet", "control"):
        check(by_name.get(n, {}).get("Options", {}).get("com.docker.network.bridge.gateway_mode_ipv4") == "isolated",
              f"network {n}: gateway not isolated")
    check(not by_name.get("edge", {}).get("Internal"), "network edge: must be a normal bridge for publishing")
    edge_members = {v["Name"] for v in (by_name.get("edge", {}).get("Containers") or {}).values()}
    check(all("gateway" in m for m in edge_members), f"network edge: non-gateway members {sorted(edge_members)}")

    for f in failures:
        print(f"FAIL  {f}")
    print(f"{checked - len(failures)}/{checked} isolation checks passed across {len(services)} containers")
    return 1 if failures else 0


PY_PROBE = """
import socket, sys
def tcp(host, port):
    try:
        socket.create_connection((host, port), timeout=2).close(); return True
    except OSError:
        return False
def dns(name):
    try:
        socket.getaddrinfo(name, 80); return True
    except OSError:
        return False
gw = sys.argv[1]
r = {"internet": tcp("1.1.1.1", 443), "metadata": tcp("169.254.169.254", 80), "host": tcp(gw, 22) or tcp(gw, 80),
     "dns": dns("example.com"), "academy": tcp("academy", 8100)}
print(" ".join(f"{k}={'REACHABLE' if v else 'blocked'}" for k, v in r.items()))
sys.exit(1 if any(r.values()) else 0)
"""

PHP_PROBE = r"""
$gw = $argv[1];
function tcp($h, $p) { $s = @fsockopen($h, $p, $e, $m, 2); if ($s) { fclose($s); return true; } return false; }
$r = ["internet" => tcp("1.1.1.1", 443), "metadata" => tcp("169.254.169.254", 80),
      "host" => tcp($gw, 22) || tcp($gw, 80), "dns" => gethostbyname("example.com") !== "example.com",
      "academy" => tcp("academy", 8100)];
$out = []; foreach ($r as $k => $v) { $out[] = "$k=" . ($v ? "REACHABLE" : "blocked"); }
echo implode(" ", $out), "\n"; exit(in_array(true, $r, true) ? 1 : 0);
"""

BASH_PROBE = r"""
gw="$1"; bad=0; out=""
probe() { if timeout 3 bash -c "exec 3<>/dev/tcp/$2/$3" 2>/dev/null; then out="$out $1=REACHABLE"; bad=1; else out="$out $1=blocked"; fi; }
probe internet 1.1.1.1 443; probe metadata 169.254.169.254 80; probe host "$gw" 22; probe academy academy 8100
if getent hosts example.com >/dev/null 2>&1; then out="$out dns=REACHABLE"; bad=1; else out="$out dns=blocked"; fi
echo "$out"; exit $bad
"""


def egress(project: str) -> int:
    services = containers_of(project)
    if not services:
        print(f"no running containers for project {project}")
        return 1
    xmlnet = docker_json("network", "inspect", f"{project}_xmlnet")[0]
    subnet = xmlnet["IPAM"]["Config"][0]["Subnet"]
    base = subnet.split("/")[0].rsplit(".", 1)[0]
    gateway_ip = xmlnet["IPAM"]["Config"][0].get("Gateway") or f"{base}.1"
    probes = {
        "people": ["python", "-c", PY_PROBE, gateway_ip],
        "validator": ["python", "-c", PY_PROBE.replace('"academy": tcp("academy", 8100)', '"academy": False'), gateway_ip],
        "intranet": ["php", "-r", PHP_PROBE, gateway_ip],
        "crm": ["bash", "-c", BASH_PROBE, "probe", gateway_ip],
    }
    failed = 0
    for svc, cmd in probes.items():
        if svc not in services:
            print(f"FAIL  {svc}: not running")
            failed += 1
            continue
        res = subprocess.run(["docker", "exec", services[svc]["Id"], *cmd], capture_output=True, text=True, timeout=60)
        line = (res.stdout or res.stderr).strip().splitlines()[-1:] or ["(no output)"]
        print(f"{'ok  ' if res.returncode == 0 else 'FAIL'}  {svc}: {line[0]}")
        failed += res.returncode != 0
    print(f"{len(probes) - failed}/{len(probes)} services have no egress, no host access and no external DNS")
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project", default="nexacorp-xpath-injection-range")
    ap.add_argument("--egress", action="store_true", help="run the in-container egress probes")
    args = ap.parse_args()
    return egress(args.project) if args.egress else inspect(args.project)


if __name__ == "__main__":
    sys.exit(main())
