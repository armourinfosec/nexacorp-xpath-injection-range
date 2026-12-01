"""Blueprints of NexaCorp Portal, one per area."""
from __future__ import annotations

from flask import request


def page_arg(name: str = "page") -> int:
    try:
        return max(1, min(10000, int(request.args.get(name, "1"))))
    except ValueError:
        return 1


def as_list(value) -> list:
    if isinstance(value, list):
        return [v for v in value if v is not None]
    return []


def dicts(value) -> list[dict]:
    return [v for v in as_list(value) if isinstance(v, dict)]


def error_text(res, fallback: str) -> str:
    """The service's own user-facing message for a failed operation, or a fallback."""
    message = res.message.strip() if res is not None else ""
    return message or fallback


def to_int(value, default: int = 1) -> int:
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return default
