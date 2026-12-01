"""Analytics: the commercial overview and revenue by segment."""
from __future__ import annotations

from flask import Blueprint, render_template, request

from .. import auth, services
from ..presentation import SEGMENTS
from . import as_list, dicts, error_text

bp = Blueprint("analytics", __name__)


def _totals(result: dict) -> dict:
    """Headline figures: a ``totals`` block when there is one, else the top-level numbers."""
    if isinstance(result.get("totals"), dict):
        return result["totals"]
    return {key: value for key, value in result.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)}


@bp.get("/analytics")
@auth.gate_required("analytics")
def overview():
    result = services.data("crm", "analytics_overview", {})
    return render_template("analytics/overview.html", overview=result,
                           by_segment=dicts(result.get("by_segment")), by_region=dicts(result.get("by_region")),
                           by_industry=dicts(result.get("by_industry")),
                           top_customers=dicts(result.get("top_customers")), totals=_totals(result))


@bp.get("/analytics/revenue")
@auth.gate_required("analytics")
def revenue():
    segment = request.args.get("segment", "Gold")
    res = services.op("crm", "analytics.segment_revenue", {"segment": segment})
    report, error, detail = None, None, None
    if res.ok:
        report = res.result
        report["rows"] = [r for r in as_list(res.result.get("rows")) if isinstance(r, dict)]
    elif res.kind == "report_error":
        error = "This report could not be generated."
        detail = res.detail
    else:
        error = error_text(res, "This report could not be generated.")
    segments = SEGMENTS if segment in SEGMENTS else SEGMENTS + [segment]
    return render_template("analytics/revenue.html", segment=segment, segments=segments, report=report,
                           error=error, detail=detail)
