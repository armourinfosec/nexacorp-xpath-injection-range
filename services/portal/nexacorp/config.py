"""Runtime settings, read once from the environment."""
from __future__ import annotations

import os

PUBLIC_PORT = 8000
INTERNAL_PORT = 9000

SESSION_COOKIE = "nexacorp_portal_sid"
SESSION_LIFETIME = 8 * 3600          # seconds
API_TOKEN_LIFETIME = 8 * 3600        # tokens issued by POST /api/auth/token
PERSONAL_TOKEN_LIFETIME = 90 * 86400  # tokens created under /settings/api-tokens
MAX_BODY_BYTES = 64 * 1024
SERVICE_TIMEOUT = 10.0
OBSERVER_TIMEOUT = 2.0
OUTPUT_TEXT_LIMIT = 256 * 1024


def load() -> dict:
    env = os.environ.get
    return {
        "PEOPLE_URL": env("PEOPLE_URL", "http://people:8700").rstrip("/"),
        "CRM_URL": env("CRM_URL", "http://crm:8700").rstrip("/"),
        "INTRANET_URL": env("INTRANET_URL", "http://intranet:8700").rstrip("/"),
        "VALIDATOR_URL": env("VALIDATOR_URL", "http://validator:7100").rstrip("/"),
        "SERVICE_KEY": env("SERVICE_KEY", ""),
        "OBSERVER_TOKEN": env("OBSERVER_TOKEN", ""),
        "LAB_CONTROL_TOKEN": env("LAB_CONTROL_TOKEN", ""),
        "SECRET_KEY": env("PORTAL_SECRET_KEY", "") or os.urandom(32).hex(),
        "DATABASE_PATH": env("DATABASE_PATH", "/data/portal.db"),
        "MAX_CONTENT_LENGTH": MAX_BODY_BYTES,
        # Flask's own cookie session is never used (sessions are server-side), but if anything ever
        # touched it, its cookie would still carry the shared-host prefix.
        "SESSION_COOKIE_NAME": "nexacorp_portal_aux",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
    }
