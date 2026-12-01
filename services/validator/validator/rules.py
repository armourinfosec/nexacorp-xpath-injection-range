"""Completion rules (PLAN §8.2): decide from one observed portal ↔ data-service exchange whether a lab's
objective was met.

The rules look at what NexaCorp Portal *did*: a session it issued, the records it rendered, a per-reset value
it sent back, a business event that succeeded. They never look at the payload the learner typed, except to
make sure a value was not simply typed in (a value that appears in an input does not count).
"""
from __future__ import annotations

import hashlib
import json
import secrets
import time
from dataclasses import dataclass, field

from .manifests import LabSpec

ERROR_KINDS = ("internal", "query_error")
MAX_OUTPUT = 256 * 1024
EVENT_VERBS = {
    "session.issued": "signed in",
    "account.activated": "activated",
    "recovery.completed": "recovered",
    "document.released": "released",
    "archive.unlocked": "unlocked",
    "briefing.opened": "briefing opened",
}


# ---------------------------------------------------------------------------- per-reset values
def generate_seed(lab: LabSpec) -> dict:
    """prefix + `length` characters drawn from `alphabet` for every secret of the lab."""
    return {s.name: s.prefix + "".join(secrets.choice(s.alphabet) for _ in range(s.length)) for s in lab.secrets}


def mask(value: str, prefix: str = "") -> str:
    """How a secret appears in evidence and activity lines: its fixed prefix only."""
    return (prefix or "") + "…"


def clock_text(ts: float) -> str:
    return time.strftime("%H:%M:%S UTC", time.gmtime(ts))


# ---------------------------------------------------------------------------- observations
def _text(value) -> str:
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    return json.dumps(value, sort_keys=True)


def input_values(inputs: dict) -> list[str]:
    """Every value the learner supplied, flattened (lists and nested objects contribute each element)."""
    out: list[str] = []

    def walk(value):
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                walk(item)
        else:
            out.append(_text(value))

    walk(inputs or {})
    return out


def appears_in_inputs(value: str, inputs: dict) -> bool:
    """True when the learner could simply have typed `value`: inside one input, or inside all inputs joined."""
    if not value:
        return False
    texts = input_values(inputs)
    return any(value in text for text in texts) or value in "".join(texts)


@dataclass
class Observation:
    op: str
    service: str = ""
    trigger: str = "interactive"
    actor: str = ""
    request_ref: str = ""
    inputs: dict = field(default_factory=dict)
    output_text: str = ""
    status: int = 200
    service_mode: str = ""
    selected: list = field(default_factory=list)
    error_kind: str | None = None
    expression: str = ""
    event: dict | None = None
    time: float = 0.0          # set by the validator when the observation is received

    @classmethod
    def from_json(cls, body) -> "Observation":
        if not isinstance(body, dict):
            raise ValueError("observation must be a JSON object")
        op = body.get("op")
        if not isinstance(op, str) or not op:
            raise ValueError("op is required")
        inputs = body.get("inputs") if body.get("inputs") is not None else {}
        if not isinstance(inputs, dict):
            raise ValueError("inputs must be an object")
        selected = body.get("selected") if body.get("selected") is not None else []
        if not isinstance(selected, list):
            raise ValueError("selected must be a list")
        event = body.get("event")
        if event is not None and not isinstance(event, dict):
            raise ValueError("event must be an object or null")
        try:
            status = int(body.get("status") if body.get("status") is not None else 200)
        except (TypeError, ValueError):
            raise ValueError("status must be a number") from None
        output = body.get("output_text")
        output = output if isinstance(output, str) else _text(output)
        error_kind = body.get("error_kind")
        return cls(
            op=op[:100],
            service=str(body.get("service") or "")[:40],
            trigger=str(body.get("trigger") or "interactive")[:40],
            actor=str(body.get("actor") or "")[:64],
            request_ref=str(body.get("request_ref") or "")[:64],
            inputs=inputs,
            output_text=output[:MAX_OUTPUT],
            status=status,
            service_mode=str(body.get("service_mode") or "")[:20],
            selected=[str(s)[:100] for s in selected][:500],
            error_kind=str(error_kind)[:40] if error_kind else None,
            expression=_text(body.get("expression"))[:4000],
            event={"type": str(event.get("type") or ""), "object": str(event.get("object") or "")} if event else None,
        )

    @property
    def event_type(self) -> str:
        return (self.event or {}).get("type", "")

    @property
    def event_object(self) -> str:
        return (self.event or {}).get("object", "")

    @property
    def is_error(self) -> bool:
        return self.error_kind in ERROR_KINDS or self.status >= 500

    def inputs_summary(self) -> str:
        """Names, lengths and short hashes of the inputs: enough to tell requests apart, never the values."""
        parts = []
        for key in sorted(self.inputs):
            text = "".join(input_values({key: self.inputs[key]}))
            digest = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:10]
            parts.append(f"{key}:{len(text)}:{digest}")
        return " ".join(parts)[:1000]


# ---------------------------------------------------------------------------- evaluation
@dataclass
class LabContext:
    mode: str                       # the validator's stored mode for the lab
    seed: dict | None
    last_reset_at: float | None
    oracle_hits: int = 0            # vulnerable oracle observations since the reset (blind-use)
    oracle_errors: int = 0          # ... of which raised an evaluation error


@dataclass
class Verdict:
    outcome: str                    # solved | blocked | stale | ignored | no-effect
    summary: str
    solved: bool = False
    evidence: str = ""


def _gate(lab: LabSpec, obs: Observation, ctx: LabContext) -> Verdict | None:
    """Conditions common to every rule. Returns a verdict when the observation cannot count."""
    if obs.service and obs.service != lab.service:
        return Verdict("ignored", f"{obs.op} was reported by {obs.service}, but it belongs to {lab.service}")
    if obs.service_mode != "vulnerable" or ctx.mode != "vulnerable":
        return Verdict("blocked", f"{obs.op} ran against the patched build: blocked, completion is not recorded")
    if ctx.last_reset_at is not None and obs.time <= ctx.last_reset_at:
        return Verdict("stale", f"{obs.op} predates the last reset of this lab and does not count")
    return None


def oracle_contribution(lab: LabSpec, obs: Observation, ctx: LabContext) -> tuple[int, int]:
    """(hit, error) counters this observation adds to the lab's blind-use oracle tally."""
    c = lab.completion
    if c.type != "blind-use" or obs.op not in c.oracle_ops or _gate(lab, obs, ctx) is not None:
        return 0, 0
    return 1, int(obs.is_error)


def evaluate(lab: LabSpec, obs: Observation, ctx: LabContext) -> Verdict:
    gate = _gate(lab, obs, ctx)
    if gate is not None:
        return gate
    c = lab.completion
    at = clock_text(obs.time)

    if c.type == "session-as":
        if obs.op not in c.ops:
            return Verdict("no-effect", f"{obs.op} is not the sign-in this lab checks")
        if obs.event_type != c.event:
            return Verdict("no-effect", f"{obs.op}: no session issued (status {obs.status})")
        if obs.event_object != c.object:
            return Verdict("no-effect", f"{obs.op}: session issued for {obs.event_object or 'another account'}, "
                                        "not for the target account")
        return Verdict("solved", f"{obs.op}: session issued for {c.object}", True,
                       f"session issued for {c.object} by {obs.op} at {at}")

    if c.type == "record-exposure":
        if obs.op not in c.ops:
            return Verdict("no-effect", f"{obs.op} is a step of this lab; completion is checked on "
                                        + ", ".join(c.ops))
        if c.object not in obs.selected:
            return Verdict("no-effect", f"{obs.op} returned {len(obs.selected)} record(s); the target record "
                                        "was not among them")
        if c.trigger and obs.trigger != c.trigger:
            return Verdict("no-effect", f"{c.object} returned by an {obs.trigger} request; only a "
                                        f"{c.trigger} run counts for this lab")
        via = f" ({c.trigger})" if c.trigger else ""
        return Verdict("solved", f"{c.object} returned by {obs.op}{via}", True,
                       f"{c.object} rendered by {obs.op}{via} at {at}")

    if c.type == "value-disclosure":
        if obs.op not in c.ops:
            return Verdict("no-effect", f"{obs.op} is not the operation this lab checks")
        secret = (ctx.seed or {}).get(c.secret, "")
        prefix = next((s.prefix for s in lab.secrets if s.name == c.secret), "")
        if not secret or secret not in obs.output_text:
            return Verdict("no-effect", f"{obs.op}: the per-reset value was not in the response")
        if appears_in_inputs(secret, obs.inputs):
            return Verdict("no-effect", f"{obs.op}: the value also appears in the request inputs, so it does "
                                        "not count")
        return Verdict("solved", f"{obs.op}: secret {mask(secret, prefix)} disclosed", True,
                       f"secret {mask(secret, prefix)} returned by {obs.op} at {at}")

    if c.type == "blind-use":
        if obs.op in c.oracle_ops:
            if c.require_error and obs.is_error:
                return Verdict("no-effect", f"{obs.op}: oracle request (evaluation error)")
            return Verdict("no-effect", f"{obs.op}: oracle request")
        if not obs.event_type:
            return Verdict("no-effect", f"{obs.op}: no business event (status {obs.status})")
        if obs.event_type != c.event or obs.event_object != c.object:
            return Verdict("no-effect", f"{obs.op}: {obs.event_type} for {obs.event_object or 'another object'}, "
                                        "not the target")
        oracle = " or ".join(c.oracle_ops)
        if ctx.oracle_hits < 1:
            return Verdict("no-effect", f"{c.object} {EVENT_VERBS.get(c.event, c.event)}, but no vulnerable "
                                        f"{oracle} request was observed since the reset")
        if c.require_error and ctx.oracle_errors < 1:
            return Verdict("no-effect", f"{c.object} {EVENT_VERBS.get(c.event, c.event)}, but none of the "
                                        f"{oracle} requests since the reset raised an evaluation error")
        plural = "s" if ctx.oracle_hits != 1 else ""
        line = f"{c.object} {EVENT_VERBS.get(c.event, c.event)} after {ctx.oracle_hits} {oracle} request{plural}"
        if c.require_error:
            line += (" (1 raised an evaluation error)" if ctx.oracle_errors == 1
                     else f" ({ctx.oracle_errors} raised evaluation errors)")
        return Verdict("solved", line, True, f"{line} at {at}")

    return Verdict("ignored", f"unknown completion type {c.type}")
