"""The employee sidebar: sections and items, filtered by role."""
from __future__ import annotations

from flask import request

from . import auth

# (section, [(label, path, gate or None, icon)])
SECTIONS = [
    ("Home", [("Dashboard", "/dashboard", None, "home"), ("Announcements", "/announcements", None, "megaphone")]),
    ("People", [("Directory", "/employees", None, "users"), ("Saved searches", "/employees/saved", None, "bookmark"),
                ("Onboarding", "/onboarding", "onboarding", "user-plus")]),
    ("Organisation", [("Organisation chart", "/organization", None, "sitemap"),
                      ("Departments", "/departments", None, "building")]),
    ("Customers", [("Accounts", "/customers", "customers", "briefcase"),
                   ("Customer search", "/customers/search", "customers", "search")]),
    ("Projects", [("Portfolio", "/projects", None, "layers")]),
    ("Documents", [("Document registry", "/documents", None, "file"),
                   ("Search", "/documents/search", None, "search"),
                   ("Expert search", "/documents/search/advanced", None, "filter"),
                   ("Legal archives", "/documents/archives", None, "archive")]),
    ("Analytics", [("Overview", "/analytics", "analytics", "chart"),
                   ("Revenue by segment", "/analytics/revenue", "analytics", "bars")]),
    ("Support", [("Service desk queue", "/support", None, "lifebuoy")]),
    ("Admin", [("Report builder", "/admin/reports", "reports", "table"),
               ("Audit log", "/admin/audit", "audit", "shield"),
               ("Users", "/admin/users", "identity", "id"),
               ("Roles", "/admin/roles", "identity", "key")]),
]


def _sections() -> list:
    """SECTIONS plus the sidebar entries of the Very Hard and Insane labs' pages (views/hard_*.py)."""
    from .views import hard_crm, hard_intranet, hard_people
    sections = [(title, list(items)) for title, items in SECTIONS]
    for module in (hard_people, hard_crm, hard_intranet):
        for section, item in module.NAV_ITEMS:
            for title, items in sections:
                if title == section:
                    items.append(item)
                    break
            else:
                sections.append((section, [item]))
    return sections


def _active_path(path: str) -> str | None:
    best = None
    for _, items in _sections():
        for _, target, _, _ in items:
            if path == target or path.startswith(target.rstrip("/") + "/"):
                if best is None or len(target) > len(best):
                    best = target
    return best


def navigation() -> list[dict]:
    active = _active_path(request.path)
    out = []
    for title, items in _sections():
        visible = [
            {"label": label, "path": path, "icon": icon, "active": path == active}
            for label, path, gate, icon in items
            if gate is None or auth.can(gate)
        ]
        if visible:
            out.append({"title": title, "items": visible})
    return out
