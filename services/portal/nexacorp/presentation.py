"""Template filters, reference data and the server-rendered SVG charts."""
from __future__ import annotations

import datetime as dt
import re

DEPARTMENTS = [
    ("EXEC", "Executive Office"),
    ("FIN", "Finance"),
    ("BI", "Business Intelligence"),
    ("OPS", "Operations"),
    ("SDM", "Service Delivery"),
    ("NOC", "Network Operations Centre"),
    ("TECH", "Technology"),
    ("ENG", "Engineering"),
    ("SEC", "Information Security"),
    ("HR", "People"),
    ("SALES", "Sales and Accounts"),
    ("CS", "Customer Success"),
    ("LEGAL", "Legal and Compliance"),
    ("MKT", "Marketing"),
]
DEPARTMENT_NAMES = dict(DEPARTMENTS)
# Display names, including units that publish intranet pages but have no directory searches (Facilities).
DEPARTMENT_LABELS = dict(DEPARTMENTS, FAC="Facilities")
SEGMENTS = ["Standard", "Silver", "Gold", "Strategic"]
REGIONS = [("UKI", "UK and Ireland"), ("EMEA", "Europe, Middle East and Africa"), ("NA", "North America"),
           ("APAC", "Asia Pacific")]
REGION_NAMES = dict(REGIONS)
# Billing currency of each sales region, for lists that carry the region but not the currency.
REGION_CURRENCY = {"UKI": "GBP", "EMEA": "EUR", "NA": "CAD", "APAC": "USD"}
REPORT_COLUMNS = [("name", "Customer name"), ("region", "Region"), ("segment", "Segment"),
                  ("account-manager", "Account manager"), ("annual-value", "Annual value"),
                  ("industry", "Industry")]
PROJECT_STATUSES = [("all", "All statuses"), ("active", "Active"), ("planned", "Planned"), ("closed", "Closed")]
PROJECT_YEARS = ["2024", "2025", "2026", "2027"]
DOCUMENT_TYPES = [("", "All types"), ("policy", "Policies"), ("procedure", "Procedures"), ("guide", "Guides"),
                  ("report", "Reports"), ("minutes", "Minutes"), ("template", "Templates"),
                  ("contract", "Contracts"), ("notice", "Notices")]
ROLE_NAMES = {
    "employee": "Employee", "manager": "Line manager", "executive": "Executive", "hr-director": "HR director",
    "crm-read": "CRM reader", "analytics": "Analytics", "report-author": "Report author",
    "records-manager": "Records manager", "audit-viewer": "Audit viewer", "it-admin": "IT administrator",
    "service": "Service account", "customer": "Customer",
}
ACRONYMS = {"fte", "id", "mfa", "ip", "api", "url", "uk", "it", "hr", "crm"}
CURRENCY = {"GBP": "£", "EUR": "€", "USD": "US$", "CAD": "CA$"}

_BADGES = {
    "active": "green", "published": "green", "paid": "green", "complete": "green", "completed": "green",
    "resolved": "green", "activated": "green", "approved": "blue", "enrolled": "green", "open": "blue",
    "planned": "blue", "queued": "amber", "running": "amber", "pending": "amber", "draft": "amber",
    "overdue": "red", "failed": "red", "error": "red", "locked": "red", "disabled": "grey", "closed": "grey",
    "dormant": "grey", "leaver": "grey", "not-enrolled": "amber",
    "public": "green", "internal": "blue", "confidential": "amber", "restricted": "red",
    "strategic": "plum", "gold": "amber", "silver": "grey", "standard": "blue",
    "p1": "red", "p2": "amber", "p3": "blue", "p4": "grey",
}


def humanise(label) -> str:
    text = str(label or "").strip().lstrip("@")
    text = re.sub(r"[-_]+", " ", text)
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text).strip()
    if not text:
        return ""
    words = [w.upper() if w in ACRONYMS else w for w in text.lower().split(" ")]
    lowered = " ".join(words)
    return lowered[0].upper() + lowered[1:]


def badge_class(value) -> str:
    return "badge badge-" + _BADGES.get(str(value or "").strip().lower(), "grey")


def name_of(value) -> str:
    if isinstance(value, dict):
        return str(value.get("display") or value.get("name") or value.get("id") or "")
    if value is None:
        return ""
    return str(value)


def id_of(value) -> str:
    if isinstance(value, dict):
        return str(value.get("id") or value.get("ref") or "")
    return ""


def _number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        text = str(value).replace(",", "").strip()
        return float(text) if "." in text else int(text)
    except (TypeError, ValueError):
        return None


def number(value) -> str:
    n = _number(value)
    if n is None:
        return "" if value is None else str(value)
    if isinstance(n, float) and not n.is_integer():
        return f"{n:,.2f}"
    return f"{int(n):,}"


def money(value, currency: str | None = "GBP") -> str:
    n = _number(value)
    if n is None:
        return "" if value is None else str(value)
    symbol = CURRENCY.get(str(currency or "GBP").upper(), str(currency or "") + " ")
    if isinstance(n, float) and not n.is_integer():
        return f"{symbol}{n:,.2f}"
    return f"{symbol}{int(n):,}"


def compact_money(value, currency: str | None = "GBP") -> str:
    n = _number(value)
    if n is None:
        return "" if value is None else str(value)
    symbol = CURRENCY.get(str(currency or "GBP").upper(), "")
    if abs(n) >= 1_000_000:
        return f"{symbol}{n / 1_000_000:.1f}m"
    if abs(n) >= 10_000:
        return f"{symbol}{n / 1000:.0f}k"
    return f"{symbol}{int(n):,}"


def date(value) -> str:
    if not value:
        return ""
    text = str(value)
    try:
        if "T" in text:
            moment = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
            return moment.strftime("%-d %b %Y, %H:%M")
        return dt.date.fromisoformat(text[:10]).strftime("%-d %b %Y")
    except ValueError:
        return text


def timestamp(value) -> str:
    try:
        return dt.datetime.fromtimestamp(int(value), dt.timezone.utc).strftime("%-d %b %Y, %H:%M UTC")
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def department_name(code) -> str:
    return DEPARTMENT_LABELS.get(str(code or ""), str(code or ""))


def region_name(code) -> str:
    return REGION_NAMES.get(str(code or ""), str(code or ""))


def currency_of(record) -> str:
    """A customer's billing currency: its own, its billing block's, or its region's."""
    if not isinstance(record, dict):
        return "GBP"
    billing = record.get("billing") if isinstance(record.get("billing"), dict) else {}
    region = REGION_CURRENCY.get(str(record.get("region") or ""))
    for value in (record.get("currency"), billing.get("currency"), region):
        if isinstance(value, str) and value.strip():
            return value.strip().upper()
    return "GBP"


def count_of(value) -> str:
    """A count given either as a number or as the list itself; empty when neither."""
    if isinstance(value, (list, tuple)):
        return number(len(value))
    return number(value) if _number(value) is not None else ""


_ISO_DATE = r"\d{4}-\d{2}-\d{2}(T[0-9:.]+(Z|[+-]\d{2}:\d{2})?)?"


def fact_value(value, label="") -> str:
    """A profile fact as shown: ISO dates in dated rows are written out, everything else as recorded."""
    if value is None:
        return ""
    text = str(value)
    if "date" in str(label or "").lower() and re.fullmatch(_ISO_DATE, text.strip()):
        return date(text.strip())
    return text


def initials(name) -> str:
    parts = [p for p in re.split(r"\s+", str(name or "").strip()) if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def role_name(role) -> str:
    return ROLE_NAMES.get(str(role), humanise(role))


def bar_chart(rows, label_key: str = "label", value_key: str = "value", width: int = 640,
              max_rows: int = 40, money_currency: str | None = None) -> dict:
    """Geometry for a horizontal bar chart rendered as inline SVG by the ``bar_chart`` macro."""
    items = []
    for row in list(rows or [])[:max_rows]:
        if not isinstance(row, dict):
            continue
        value = _number(row.get(value_key))
        if value is None:
            continue
        label = name_of(row.get(label_key))
        items.append((label, float(value)))
    label_w, bar_h, gap, top = min(190, int(width * 0.32)), 18, 10, 8
    plot_w = width - label_w - 90
    peak = max([v for _, v in items] + [0]) or 1
    bars = []
    for i, (label, value) in enumerate(items):
        y = top + i * (bar_h + gap)
        w = max(2.0, plot_w * max(value, 0) / peak)
        shown = compact_money(value, money_currency) if money_currency else number(value)
        bars.append({
            "label": label if len(label) <= 28 else label[:27] + "…",
            "full": label, "value": shown, "y": y, "w": round(w, 1), "text_y": y + bar_h - 5,
            "value_x": round(label_w + w + 8, 1),
        })
    height = top * 2 + max(1, len(items)) * (bar_h + gap)
    return {"width": width, "height": height, "label_w": label_w, "bar_h": bar_h, "bars": bars,
            "empty": not bars}


def register(app) -> None:
    app.jinja_env.filters.update(
        humanise=humanise, badge=badge_class, name_of=name_of, id_of=id_of, number=number, money=money,
        compact_money=compact_money, date=date, timestamp=timestamp, department_name=department_name,
        initials=initials, role_name=role_name, region_name=region_name, currency_of=currency_of,
        count_of=count_of, fact_value=fact_value,
    )
    app.jinja_env.globals.update(
        DEPARTMENTS=DEPARTMENTS, SEGMENTS=SEGMENTS, REGIONS=REGIONS, REPORT_COLUMNS=REPORT_COLUMNS,
        PROJECT_STATUSES=PROJECT_STATUSES, PROJECT_YEARS=PROJECT_YEARS, DOCUMENT_TYPES=DOCUMENT_TYPES,
        bar_chart=bar_chart,
    )
