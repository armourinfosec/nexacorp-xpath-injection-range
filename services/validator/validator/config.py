"""Runtime configuration of the validator (environment variables only)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

_PKG_DIR = Path(__file__).resolve().parent
_APP_DIR = _PKG_DIR.parent.parent.parent  # services/validator/validator -> app/

SERVICES = ("people", "crm", "intranet")
MODES = ("vulnerable", "secure")


@dataclass
class Settings:
    database_path: Path
    labs_dir: Path
    service_urls: dict = field(default_factory=dict)   # people -> http://people:8700
    control_keys: dict = field(default_factory=dict)   # people -> PEOPLE_CONTROL_KEY
    observer_token: str = ""
    academy_token: str = ""
    lab_control_token: str = ""
    portal_internal_url: str = "http://portal:9000"
    default_mode: str = "vulnerable"
    timeout: float = 4.0            # status, mode, health
    reset_timeout: float = 15.0     # a lab reset reloads a dataset
    info_timeout: float = 6.0       # /v1/control/info probes egress for one second
    reconcile_interval: float = 5.0
    keep_observations: int = 200


def _labs_dir() -> Path:
    if os.environ.get("LABS_DIR"):
        return Path(os.environ["LABS_DIR"])
    for candidate in (Path("/opt/nexacorp/labs"), _APP_DIR / "labs"):
        if candidate.is_dir():
            return candidate
    return Path("/opt/nexacorp/labs")


def load_settings(**overrides) -> Settings:
    env = os.environ
    mode = env.get("NEXACORP_DEFAULT_MODE", "vulnerable").strip().lower()
    settings = Settings(
        database_path=Path(env.get("DATABASE_PATH", "/data/validator.db")),
        labs_dir=_labs_dir(),
        service_urls={name: env.get(f"{name.upper()}_URL", f"http://{name}:8700").rstrip("/") for name in SERVICES},
        control_keys={name: env.get(f"{name.upper()}_CONTROL_KEY", "") for name in SERVICES},
        # Empty tokens lock the corresponding API (fail closed); compose always sets them.
        observer_token=env.get("OBSERVER_TOKEN", ""),
        academy_token=env.get("ACADEMY_TOKEN", ""),
        lab_control_token=env.get("LAB_CONTROL_TOKEN", ""),
        portal_internal_url=env.get("PORTAL_INTERNAL_URL", "http://portal:9000").rstrip("/"),
        default_mode=mode if mode in MODES else "vulnerable",
        reconcile_interval=float(env.get("RECONCILE_INTERVAL", "5")),
    )
    for key, value in overrides.items():
        setattr(settings, key, value)
    return settings
