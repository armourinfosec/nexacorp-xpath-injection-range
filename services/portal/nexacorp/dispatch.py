"""Route each request to the public or the internal app by the port it arrived on.

The port is read from the accepted socket itself (never from the Host header), so the internal
API is unreachable on the public port and the portal is unreachable on the internal port.
"""
from __future__ import annotations

from .config import INTERNAL_PORT


def local_port(environ) -> int | None:
    sock = environ.get("gunicorn.socket")
    if sock is None:
        return None
    try:
        return int(sock.getsockname()[1])
    except (OSError, IndexError, TypeError, ValueError):
        return None


class PortDispatcher:
    def __init__(self, public, internal, internal_port: int = INTERNAL_PORT):
        self.public = public
        self.internal = internal
        self.internal_port = internal_port

    def __call__(self, environ, start_response):
        app = self.internal if local_port(environ) == self.internal_port else self.public
        return app(environ, start_response)
