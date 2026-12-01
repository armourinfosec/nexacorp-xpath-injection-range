"""WSGI entry point for gunicorn: the portal on :8000 and the internal API on :9000."""
from __future__ import annotations

from . import create_app, create_internal_app
from .dispatch import PortDispatcher

application = PortDispatcher(create_app(), create_internal_app())
