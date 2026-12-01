"""Customers (CRM readers): accounts list, account pages and customer search."""
from __future__ import annotations

from flask import Blueprint, abort, render_template, request

from .. import auth, services
from ..presentation import REGIONS, SEGMENTS
from . import as_list, error_text, page_arg, to_int

bp = Blueprint("customers", __name__)


@bp.get("/customers")
@auth.gate_required("customers")
def listing():
    segment = request.args.get("segment", "")
    region = request.args.get("region", "")
    segment = segment if segment in SEGMENTS else ""
    region = region if region in dict(REGIONS) else ""
    page = page_arg()
    result = services.data("crm", "customers_list", {"segment": segment, "region": region, "page": page})
    return render_template("customers/list.html", customers=as_list(result.get("customers")), segment=segment,
                           region=region, page=to_int(result.get("page"), page),
                           pages=to_int(result.get("pages"), 1), total=result.get("total"))


@bp.get("/customers/search")
@auth.gate_required("customers")
def search():
    if "q" not in request.args:
        return render_template("customers/search.html", q=None, results=None, error=None)
    q = request.args.get("q", "")
    res = services.op("crm", "customers.search", {"q": q})
    results = [r for r in as_list(res.result.get("results")) if isinstance(r, dict)] if res.ok else []
    error = None if res.ok else error_text(res, "The search couldn't be completed. Try different words.")
    return render_template("customers/search.html", q=q, results=results, error=error)


@bp.get('/customers/<re("C-[0-9]{5}"):customer_id>')
@auth.gate_required("customers")
def detail(customer_id: str):
    try:
        result = services.data("crm", "customer", {"id": customer_id})
    except services.ServiceError as exc:
        if exc.kind in ("not_found", "forbidden", "validation"):
            abort(404)
        raise
    customer = result.get("customer")
    if not isinstance(customer, dict):
        abort(404)
    tab = request.args.get("tab", "overview")
    return render_template("customers/detail.html", customer=customer, tab=tab)
