"""Loads the parts of labs/<id>/lab-manifest.yaml the validator needs (contract §5).

The validator reads `application.operations`, `engine.service`, `secrets`, `completion` and
`academy.show_query_log`. Every operation belongs to exactly one lab: an observation is mapped to its
lab by the operation name alone.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .config import SERVICES

COMPLETION_TYPES = ("session-as", "record-exposure", "value-disclosure", "blind-use")
EVENT_TYPES = ("session.issued", "account.activated", "recovery.completed", "document.released",
               "archive.unlocked", "briefing.opened")
# Portal account ids: employees U####, customer portal accounts PA-####. Their sessions are revoked on reset.
ACCOUNT_ID = re.compile(r"(?:U\d{4}|PA-\d{4})")


class ManifestError(ValueError):
    pass


@dataclass(frozen=True)
class SecretSpec:
    name: str
    alphabet: str
    length: int
    prefix: str = ""


@dataclass(frozen=True)
class Completion:
    type: str
    ops: tuple = ()
    event: str = ""
    object: str = ""
    secret: str = ""
    trigger: str = ""
    oracle_ops: tuple = ()
    require_error: bool = False


@dataclass(frozen=True)
class LabSpec:
    lab_id: str
    number: int
    code: str
    title: str
    difficulty: str
    service: str
    operations: tuple
    secrets: tuple
    completion: Completion
    show_query_log: bool = False

    @property
    def revoke_accounts(self) -> list[str]:
        """Portal accounts whose sessions a reset revokes: the designated account of the session-as and
        blind-use labs, when that object is a portal account (AUTH-01, AUTH-02, ERR-02)."""
        c = self.completion
        if c.type in ("session-as", "blind-use") and ACCOUNT_ID.fullmatch(c.object or ""):
            return [c.object]
        return []


def _str_tuple(value) -> tuple:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(str(v) for v in value)


def parse_manifest(data: dict, source: str = "manifest") -> LabSpec:
    if not isinstance(data, dict):
        raise ManifestError(f"{source}: not a mapping")
    try:
        app = data["application"]
        comp = data["completion"]
        secrets = tuple(
            SecretSpec(name=str(s["name"]), alphabet=str(s["alphabet"]), length=int(s["length"]),
                       prefix=str(s.get("prefix") or ""))
            for s in (data.get("secrets") or []))
        completion = Completion(
            type=str(comp["type"]),
            ops=_str_tuple(comp.get("ops")),
            event=str(comp.get("event") or ""),
            object=str(comp.get("object") or ""),
            secret=str(comp.get("secret") or ""),
            trigger=str(comp.get("trigger") or ""),
            oracle_ops=_str_tuple(comp.get("oracle_ops")),
            require_error=bool(comp.get("require_error", False)),
        )
        lab = LabSpec(
            lab_id=str(data["id"]),
            number=int(data["number"]),
            code=str(data["code"]),
            title=str(data.get("title") or data["code"]),
            difficulty=str(data.get("difficulty") or ""),
            service=str(data["engine"]["service"]),
            operations=_str_tuple(app["operations"]),
            secrets=secrets,
            completion=completion,
            show_query_log=bool((data.get("academy") or {}).get("show_query_log", False)),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ManifestError(f"{source}: missing or invalid field ({exc})") from None
    _check(lab, source)
    return lab


def _check(lab: LabSpec, source: str) -> None:
    c = lab.completion
    if lab.service not in SERVICES:
        raise ManifestError(f"{source}: engine.service must be one of {SERVICES}")
    if not lab.operations:
        raise ManifestError(f"{source}: application.operations is empty")
    if len(set(lab.operations)) != len(lab.operations):
        raise ManifestError(f"{source}: an operation is listed twice")
    if c.type not in COMPLETION_TYPES:
        raise ManifestError(f"{source}: unknown completion type {c.type!r}")
    for secret in lab.secrets:
        if not secret.alphabet or secret.length < 4:
            raise ManifestError(f"{source}: secret {secret.name} needs an alphabet and a length of 4 or more")
    if c.type in ("session-as", "record-exposure", "value-disclosure"):
        if not c.ops:
            raise ManifestError(f"{source}: completion.ops is required for {c.type}")
    if c.type in ("session-as", "blind-use") and (c.event not in EVENT_TYPES or not c.object):
        raise ManifestError(f"{source}: {c.type} needs a known completion.event and a completion.object")
    if c.type == "record-exposure" and not c.object:
        raise ManifestError(f"{source}: record-exposure needs completion.object")
    if c.type == "value-disclosure" and c.secret not in {s.name for s in lab.secrets}:
        raise ManifestError(f"{source}: completion.secret must name one of the lab's secrets")
    if c.type == "blind-use" and not c.oracle_ops:
        raise ManifestError(f"{source}: blind-use needs completion.oracle_ops")
    unknown = [op for op in (*c.ops, *c.oracle_ops) if op not in lab.operations]
    if unknown:
        raise ManifestError(f"{source}: completion refers to operations outside application.operations: {unknown}")


def load_labs(labs_dir: Path) -> list[LabSpec]:
    labs: list[LabSpec] = []
    labs_dir = Path(labs_dir)
    if not labs_dir.is_dir():
        return labs
    for manifest in sorted(labs_dir.glob("*/lab-manifest.yaml")):
        data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        lab = parse_manifest(data, str(manifest))
        if lab.lab_id != manifest.parent.name:
            raise ManifestError(f"{manifest}: id {lab.lab_id!r} does not match its folder")
        labs.append(lab)
    labs.sort(key=lambda lab: lab.number)
    op_map(labs)  # fails on an operation claimed by two labs
    return labs


def op_map(labs: list[LabSpec]) -> dict[str, LabSpec]:
    """operation -> the one lab that owns it."""
    mapping: dict[str, LabSpec] = {}
    for lab in labs:
        for op in lab.operations:
            if op in mapping:
                raise ManifestError(f"operation {op!r} is claimed by both {mapping[op].lab_id} and {lab.lab_id}")
            mapping[op] = lab
    return mapping
