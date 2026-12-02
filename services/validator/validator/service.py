"""Lab orchestration: per-reset values, data-service seeding and modes, observations, resets, the reconciler."""
from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import rules
from .clients import PortalClient, ServiceClient, ServiceError, Transport
from .config import MODES, SERVICES, Settings
from .manifests import LabSpec, load_labs, op_map
from .rules import LabContext, Observation
from .store import Store, iso

log = logging.getLogger("nexacorp.validator")


class LabService:
    def __init__(self, settings: Settings, store: Store, labs: list[LabSpec] | None = None,
                 transport: Transport | None = None, clock=time.time):
        self.settings = settings
        self.store = store
        self.clock = clock
        self.labs = labs if labs is not None else load_labs(settings.labs_dir)
        self.by_id = {lab.lab_id: lab for lab in self.labs}
        self.by_op = op_map(self.labs)
        self.services = [name for name in SERVICES if any(lab.service == name for lab in self.labs)]
        self.clients = {
            name: ServiceClient(name, settings.service_urls.get(name, f"http://{name}:8700"),
                                settings.control_keys.get(name, ""), transport, timeout=settings.timeout,
                                reset_timeout=settings.reset_timeout, info_timeout=settings.info_timeout)
            for name in SERVICES}
        self.portal = PortalClient(settings.portal_internal_url, settings.lab_control_token, transport,
                                   timeout=settings.timeout)
        self._locks = {lab.lab_id: threading.RLock() for lab in self.labs}
        self._cache_lock = threading.Lock()
        self._service_state: dict[str, dict] = {
            name: {"online": False, "error": "not checked yet", "labs": {}, "checked_at": None} for name in SERVICES}
        self._portal_state: dict = {"reachable": None, "checked_at": None}
        self.ensure_initialized()

    # ------------------------------------------------------------------ plumbing
    def lab(self, lab_id: str) -> LabSpec | None:
        return self.by_id.get(lab_id)

    def labs_of(self, service: str) -> list[LabSpec]:
        return [lab for lab in self.labs if lab.service == service]

    def ensure_initialized(self) -> None:
        for lab in self.labs:
            self.store.create(lab.lab_id, lab.service, self.settings.default_mode)
            state = self.store.get(lab.lab_id)
            if state["service"] != lab.service:
                self.store.update(lab.lab_id, service=lab.service, needs_seed=True)

    def _set_service(self, name: str, online: bool, error: str | None = None, labs: dict | None = None) -> None:
        with self._cache_lock:
            entry = self._service_state[name]
            entry.update(online=online, error=error, checked_at=self.clock())
            if labs is not None:
                entry["labs"] = {k: dict(v) for k, v in labs.items() if isinstance(v, dict)}

    def _note_lab(self, service: str, lab_id: str, **fields) -> None:
        with self._cache_lock:
            self._service_state[service]["labs"].setdefault(lab_id, {}).update(fields)

    def service_state(self, name: str) -> dict:
        with self._cache_lock:
            entry = self._service_state[name]
            return {**entry, "labs": {k: dict(v) for k, v in entry["labs"].items()}}

    # ------------------------------------------------------------------ seeding and modes
    def _push_seed(self, lab: LabSpec, state: dict) -> None:
        """Send the stored per-reset values to the lab's service (a lab that never had values gets its first
        ones here, which starts its first generation)."""
        seed = state["seed"]
        keep_state = seed is not None and not state["needs_seed"]
        if seed is None:
            seed = rules.generate_seed(lab)
            self.store.rotate(lab.lab_id, seed, self.clock())
        # A restarted service lost only its in-memory values: re-apply them and keep the learner's changes.
        self.clients[lab.service].reset_lab(lab.lab_id, seed, keep_state=keep_state)
        self.store.update(lab.lab_id, needs_seed=False, seeded_at=self.clock())

    def _sync_lab(self, lab: LabSpec, lab_status: dict | None) -> dict:
        """Bring one lab of a service in line with the stored state. Raises ServiceError."""
        entry = dict(lab_status or {})
        with self._locks[lab.lab_id]:
            state = self.store.get(lab.lab_id)
            if state["needs_seed"] or state["seed"] is None or not entry.get("seeded"):
                self._push_seed(lab, state)          # the service keeps its mode across a reset
                entry["seeded"] = True
                state = self.store.get(lab.lab_id)
            if entry.get("mode") != state["mode"]:
                self.clients[lab.service].set_mode(lab.lab_id, state["mode"])
                entry["mode"] = state["mode"]
        return entry

    def sync_service(self, name: str) -> bool:
        """One reconciler step for one service: reseed unseeded labs with their stored values, fix modes."""
        try:
            status = self.clients[name].status()
        except ServiceError as exc:
            self._set_service(name, online=False, error=str(exc))
            return False
        labs_status = dict(status.get("labs") or {})
        errors = []
        for lab in self.labs_of(name):
            try:
                labs_status[lab.lab_id] = self._sync_lab(lab, labs_status.get(lab.lab_id))
            except ServiceError as exc:
                errors.append(f"{lab.lab_id}: {exc}")
                log.warning("sync %s on %s failed: %s", lab.lab_id, name, exc)
        self._set_service(name, online=True, error="; ".join(errors) or None, labs=labs_status)
        return True

    def sync_lab(self, lab: LabSpec) -> bool:
        try:
            status = self.clients[lab.service].status()
            entry = self._sync_lab(lab, (status.get("labs") or {}).get(lab.lab_id))
        except ServiceError as exc:
            self._set_service(lab.service, online=False, error=str(exc))
            return False
        self._set_service(lab.service, online=True, labs={**self.service_state(lab.service)["labs"],
                                                          **(status.get("labs") or {}), lab.lab_id: entry})
        return True

    def refresh_portal(self) -> bool:
        reachable = self.portal.reachable()
        with self._cache_lock:
            self._portal_state = {"reachable": reachable, "checked_at": self.clock()}
        return reachable

    def reconcile_once(self) -> None:
        with ThreadPoolExecutor(max_workers=len(self.services) + 1) as pool:
            futures = [pool.submit(self._safe, self.sync_service, name) for name in self.services]
            futures.append(pool.submit(self._safe, self.refresh_portal))
            for future in futures:
                future.result()

    @staticmethod
    def _safe(fn, *args):
        try:
            return fn(*args)
        except Exception:  # the reconciler must keep running whatever a peer answers
            log.exception("reconcile step %s failed", getattr(fn, "__name__", fn))
            return None

    # ------------------------------------------------------------------ views (academy API, contract §4)
    def lab_view(self, lab: LabSpec, detail: bool = False) -> dict:
        state = self.store.get(lab.lab_id)
        service = self.service_state(lab.service)
        lab_status = service["labs"].get(lab.lab_id) or {}
        view = {
            "id": lab.lab_id,
            "code": lab.code,
            "service": lab.service,
            "mode": state["mode"],
            "service_online": service["online"],
            "service_mode": lab_status.get("mode") if service["online"] else None,
            "seeded": bool(service["online"] and lab_status.get("seeded") and not state["needs_seed"]),
            "solved": state["solved"],
            "solved_at": iso(state["solved_at"]),
            "evidence": state["evidence"],
            "last_reset_at": iso(state["last_reset_at"]),
            "generation": state["generation"],      # the lab's reset generation (the academy's solve feed)
            "observations": state["attempts"],
            "blocked": state["blocked"],
            "show_query_log": lab.show_query_log,
        }
        if detail:
            view["activity"] = self.store.activity(lab.lab_id)
            if lab.show_query_log:
                view["expressions"] = self.store.expressions(lab.lab_id)
        return view

    def all_views(self) -> dict:
        with self._cache_lock:
            portal = dict(self._portal_state)
            services = {name: {"online": e["online"], "error": e["error"], "checked_at": iso(e["checked_at"])}
                        for name, e in self._service_state.items() if name in self.services}
        return {"labs": [self.lab_view(lab) for lab in self.labs],
                "portal": {"reachable": portal["reachable"], "checked_at": iso(portal["checked_at"])},
                "services": services}

    def environment(self) -> dict:
        def probe(name: str):
            client = self.clients[name]
            entry: dict = {"health": None, "info": None, "status": None, "errors": {}}
            for key, call in (("health", client.health), ("info", client.info), ("status", client.status)):
                try:
                    entry[key] = call()
                except ServiceError as exc:
                    entry["errors"][key] = str(exc)
            if entry["status"] is not None:
                self._set_service(name, online=True, error=self.service_state(name)["error"],
                                  labs=entry["status"].get("labs") or {})
            return name, entry

        with ThreadPoolExecutor(max_workers=len(self.services) + 1) as pool:
            portal_future = pool.submit(self.refresh_portal)
            services = dict(pool.map(probe, self.services))
            reachable = portal_future.result()
        return {"services": services,
                "portal": {"reachable": reachable, "checked_at": iso(self.clock())}}

    # ------------------------------------------------------------------ academy actions
    def launch(self, lab: LabSpec) -> dict:
        self.store.update(lab.lab_id, mode="vulnerable")
        self.sync_lab(lab)
        return self.lab_view(lab)

    def set_mode(self, lab: LabSpec, mode: str) -> dict:
        if mode not in MODES:
            raise ValueError("mode must be 'vulnerable' or 'secure'")
        self.store.update(lab.lab_id, mode=mode)
        self.sync_lab(lab)
        return self.lab_view(lab)

    def mode_all(self, mode: str) -> tuple[list[dict], list[str]]:
        if mode not in MODES:
            raise ValueError("mode must be 'vulnerable' or 'secure'")
        for lab in self.labs:
            self.store.update(lab.lab_id, mode=mode)
        problems = []
        for name in self.services:
            if not self.sync_service(name):
                problems.append(f"{name} service: {self.service_state(name)['error']} (the mode is applied as soon "
                                "as it answers)")
        return [self.lab_view(lab) for lab in self.labs], problems

    def reset(self, lab: LabSpec, revoke: bool = True) -> tuple[dict, list[str]]:
        """New per-reset values → service reset with the seed → mode → sessions revoked → observations and
        solved state cleared (PLAN §8.3)."""
        problems: list[str] = []
        client = self.clients[lab.service]
        with self._locks[lab.lab_id]:
            seed = rules.generate_seed(lab)
            self.store.rotate(lab.lab_id, seed, self.clock())   # stored first: the reconciler can always push it
            mode = self.store.get(lab.lab_id)["mode"]
            try:
                client.reset_lab(lab.lab_id, seed)
                self.store.update(lab.lab_id, needs_seed=False, seeded_at=self.clock())
                client.set_mode(lab.lab_id, mode)
                self._note_lab(lab.service, lab.lab_id, seeded=True, mode=mode)
            except ServiceError as exc:
                self._note_lab(lab.service, lab.lab_id, seeded=False)
                problems.append(f"{lab.service} service: {exc} (the lab is reseeded as soon as it answers)")
            if revoke and lab.revoke_accounts:
                try:
                    self.portal.revoke(lab.revoke_accounts)
                except ServiceError as exc:
                    problems.append(f"NexaCorp Portal session revocation: {exc}")
            self.store.clear_observations(lab.lab_id)
            self.store.update(lab.lab_id, last_reset_at=self.clock())
        return self.lab_view(lab), problems

    def reset_all(self) -> tuple[list[dict], list[str]]:
        problems: list[str] = []
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda lab: self.reset(lab, revoke=False), self.labs))
        for _view, lab_problems in results:
            problems.extend(lab_problems)
        for name in self.services:
            try:
                self.clients[name].reset_baseline()
            except ServiceError as exc:
                problems.append(f"{name} baseline: {exc}")
        try:
            self.portal.revoke(everything=True)
        except ServiceError as exc:
            problems.append(f"NexaCorp Portal session revocation: {exc}")
        return [self.lab_view(lab) for lab in self.labs], problems

    # ------------------------------------------------------------------ observations (contract §2)
    def observe(self, obs: Observation) -> bool:
        """Store and evaluate one observation. Returns False when the operation belongs to no lab."""
        lab = self.by_op.get(obs.op)
        if lab is None:
            return False
        obs.time = self.clock()
        with self._locks[lab.lab_id]:
            state = self.store.get(lab.lab_id)
            ctx = LabContext(mode=state["mode"], seed=state["seed"], last_reset_at=state["last_reset_at"],
                             oracle_hits=state["oracle_hits"], oracle_errors=state["oracle_errors"])
            verdict = rules.evaluate(lab, obs, ctx)
            hit, error = rules.oracle_contribution(lab, obs, ctx)
            if verdict.solved and self.store.mark_solved(lab.lab_id, obs.time, verdict.evidence):
                log.info("%s solved: %s", lab.lab_id, verdict.evidence)
            self.store.record(lab.lab_id, state["generation"], obs, verdict.outcome, verdict.summary)
            self.store.increment(lab.lab_id, attempts=1, blocked=int(verdict.outcome == "blocked"),
                                 oracle_hits=hit, oracle_errors=error)
        return True


class Reconciler(threading.Thread):
    """Every few seconds: reseed services that lost their values (with the stored ones) and fix modes."""

    def __init__(self, service: LabService, interval: float):
        super().__init__(name="reconciler", daemon=True)
        self.service = service
        self.interval = interval
        self.stopped = threading.Event()

    def run(self) -> None:
        while not self.stopped.is_set():
            try:
                self.service.reconcile_once()
            except Exception:
                log.exception("reconcile pass failed")
            self.stopped.wait(self.interval)

    def stop(self) -> None:
        self.stopped.set()
