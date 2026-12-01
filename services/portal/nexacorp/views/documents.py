"""Documents: the registry, document pages and release, search, expert search and legal archives."""
from __future__ import annotations

from flask import Blueprint, abort, render_template, request

from .. import auth, services
from ..presentation import DOCUMENT_TYPES
from . import as_list, error_text, page_arg, to_int

bp = Blueprint("documents", __name__)

DOC_ID = 'DOC-[0-9]{4}-[0-9]{4}'
ARCHIVE_ID = 'LH-[0-9]{4}-[0-9]{2}'


@bp.get("/documents")
@auth.employee_required
def registry():
    doc_type = request.args.get("type", "")
    doc_type = doc_type if doc_type in dict(DOCUMENT_TYPES) else ""
    page = page_arg()
    result = services.data("intranet", "documents_list",
                           {"type": doc_type, "page": page, "clearance": auth.clearance()})
    return render_template("documents/list.html", documents=as_list(result.get("documents")), doc_type=doc_type,
                           page=to_int(result.get("page"), page), pages=to_int(result.get("pages"), 1),
                           total=result.get("total"))


def _load(document_id: str) -> dict:
    try:
        return services.data("intranet", "document", {"id": document_id, "clearance": auth.clearance()})
    except services.ServiceError as exc:
        if exc.kind in ("not_found", "validation"):
            abort(404)
        if exc.kind == "forbidden":
            abort(403)
        raise


@bp.get(f'/documents/<re("{DOC_ID}"):document_id>')
@auth.employee_required
def detail(document_id: str):
    result = _load(document_id)
    document = result.get("document") if isinstance(result.get("document"), dict) else {}
    if result.get("restricted") is True or document.get("restricted") is True:
        return render_template("documents/restricted.html", document=document, document_id=document_id, error=None)
    if not document:
        abort(404)
    return render_template("documents/detail.html", document=document, released=False)


@bp.post(f'/documents/<re("{DOC_ID}"):document_id>/release')
@auth.employee_required
def release(document_id: str):
    code = request.form.get("code", "")
    if not code.strip():
        result = _load(document_id)
        document = result.get("document") if isinstance(result.get("document"), dict) else {}
        return render_template("documents/restricted.html", document=document, document_id=document_id,
                               error="Enter the release code from your invitation."), 400
    res = services.op("intranet", "documents.release", {"id": document_id, "code": code})
    document = res.result.get("document") if res.ok else None
    if isinstance(document, dict):
        services.audit("intranet", "document.released", f"document={document_id}")
        return render_template("documents/detail.html", document=document, released=True)
    services.audit("intranet", "document.release_failed", f"document={document_id}")
    summary = _load(document_id)
    shown = summary.get("document") if isinstance(summary.get("document"), dict) else {}
    status = 429 if res.kind == "rate_limited" else 200
    return render_template("documents/restricted.html", document=shown, document_id=document_id,
                           error=error_text(res, "That release code isn't valid for this document.")), status


@bp.get("/documents/search")
@auth.employee_required
def search():
    if "q" not in request.args:
        return render_template("documents/search.html", q=None, documents=None)
    q = request.args.get("q", "")
    res = services.op("intranet", "documents.search", {"q": q, "clearance": auth.clearance()})
    documents = as_list(res.result.get("documents")) if res.ok else []
    return render_template("documents/search.html", q=q, documents=documents)


@bp.get("/documents/search/advanced")
@auth.employee_required
def advanced():
    if "filter" not in request.args:
        return render_template("documents/advanced.html", filter=None, documents=None, error=None)
    expression = request.args.get("filter", "")
    res = services.op("intranet", "documents.expert_search", {"filter": expression, "clearance": auth.clearance()})
    documents = as_list(res.result.get("documents")) if res.ok else []
    error = None if res.ok else error_text(res, "That filter isn't valid. Check the field names and quotes.")
    return render_template("documents/advanced.html", filter=expression, documents=documents, error=error)


@bp.get("/documents/archives")
@auth.employee_required
def archives():
    result = services.data("intranet", "archives_list", {})
    return render_template("documents/archives.html", archives=as_list(result.get("archives")))


@bp.route(f'/documents/archives/<re("{ARCHIVE_ID}"):archive_id>', methods=["GET", "POST"])
@auth.employee_required
def archive(archive_id: str):
    listing = services.data("intranet", "archives_list", {})
    summary = next((a for a in as_list(listing.get("archives"))
                    if isinstance(a, dict) and a.get("id") == archive_id), None)
    if summary is None:
        abort(404)
    unlocked, error, status = None, None, 200
    if request.method == "POST":
        passphrase = request.form.get("passphrase", "")
        if not passphrase:
            error = "Enter the archive passphrase."
        else:
            res = services.op("intranet", "archives.unlock", {"id": archive_id, "passphrase": passphrase})
            unlocked = res.result.get("archive") if res.ok else None
            if isinstance(unlocked, dict):
                services.audit("intranet", "archive.unlocked", f"archive={archive_id}")
            else:
                unlocked = None
                error = error_text(res, "That passphrase isn't correct for this archive.")
                status = 429 if res.kind == "rate_limited" else 200
    return render_template("documents/archive.html", summary=summary, archive=unlocked, error=error), status
