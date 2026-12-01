"""Command-line reset, used by ``./nexacorp reset``.

    python -m validator.reset <lab-id>     reset one lab: new per-reset values, service reseeded, sessions revoked
    python -m validator.reset all          reset every lab, the services' baselines, and revoke every session
"""
from __future__ import annotations

import sys

from .config import load_settings
from .service import LabService
from .store import Store


def main(argv: list[str], service: LabService | None = None) -> int:
    target = argv[0] if argv else "all"
    if service is None:
        settings = load_settings()
        service = LabService(settings, Store(settings.database_path, settings.keep_observations))
    if target == "all":
        views, problems = service.reset_all()
        print(f"Reset {len(views)} labs, the baseline data of {', '.join(service.services)} and every portal session.")
    else:
        lab = service.lab(target)
        if lab is None:
            known = ", ".join(lab.lab_id for lab in service.labs)
            print(f"Unknown lab {target!r}. Known labs: {known}", file=sys.stderr)
            return 2
        _view, problems = service.reset(lab)
        print(f"Reset {lab.code} {lab.lab_id}.")
    for problem in problems:
        print(f"  warning: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
