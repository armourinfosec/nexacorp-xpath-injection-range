"""Routes of the XPath Range academy (NexaCorp Security Academy)."""
from __future__ import annotations

import re
import time

from flask import (Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request,
                   url_for)
from markupsafe import Markup, escape

from . import mdrender
from .catalog import (ACCOUNTS, CATEGORIES, CATEGORY_BY_SLUG, COMPLETION_LABELS, DIFFICULTIES, ENGINE_LABELS)
from .clients import ServiceError
from .codeview import render_region

bp = Blueprint("academy", __name__)

STATUS_LABELS = {"not_started": "Not started", "in_progress": "In progress", "solved": "Solved"}
# docs/<slug>.md -> title, in reading order. Other docs/*.md files are listed after these.
DOC_TITLES = {
    "architecture": "Architecture",
    "installation": "Installation",
    "lab-catalog": "Lab catalogue",
    "xpath-injection-fundamentals": "XPath injection fundamentals",
    "xpath-1.0-reference": "XPath 1.0 reference",
    "xml-data-model": "XML data model",
    "xml-parser-security": "XML parser security",
    "remediation": "Remediation",
    "security-model": "Security model",
    "troubleshooting": "Troubleshooting",
}
_DOC_SLUG = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_LAB_REF = re.compile(r"^[A-Z]+(?:-(?:VH|INS))?-\d{2}$")
LABS_TTL = 3.0
ENV_TTL = 10.0


def _catalog():
    return current_app.extensions["catalog"]


def _store():
    return current_app.extensions["store"]


def _settings():
    return current_app.extensions["settings"]


def _validator():
    return current_app.extensions["validator"]


def _lab_or_404(lab_id: str):
    lab = _catalog().get(lab_id)
    if lab is None:
        abort(404)
    return lab


# ---------------------------------------------------------------------------
# Template filters
# ---------------------------------------------------------------------------
@bp.app_template_filter("md")
def _md_filter(text: str) -> Markup:
    return Markup(mdrender.render(text or ""))


@bp.app_template_filter("portal_urls")
def _portal_urls_filter(text: str) -> str:
    """Walkthroughs show the portal at its default address; point them at the address this run is bound to
    (./nexacorp up [address] sets PUBLIC_PORTAL_URL)."""
    return (text or "").replace("http://127.0.0.1:8780", _settings().public_portal_url)


@bp.app_template_filter("inline")
def _inline_filter(text) -> Markup:
    """One manifest line: `code` spans only, everything else escaped."""
    escaped = str(escape(text if text is not None else ""))
    return Markup(re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped))


@bp.app_template_filter("when")
def _when(value: str | None) -> str:
    if not value:
        return "—"
    return str(value).replace("T", " ").replace("+00:00", " UTC").replace("Z", " UTC")


@bp.app_template_filter("day")
def _day(value: str | None) -> str:
    return str(value)[:10] if value else ""


@bp.app_template_filter("size")
def _size(value) -> str:
    """65536 -> 64 KB, 4194304 -> 4 MB"""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return "—"
    for unit, factor in (("MB", 1024 * 1024), ("KB", 1024)):
        if n >= factor and n % factor == 0:
            return f"{n // factor} {unit}"
    return f"{n} bytes"


@bp.app_template_filter("clock")
def _clock(value: str | None) -> str:
    """2026-12-01T14:02:11Z -> 14:02:11"""
    return str(value)[11:19] if value and len(str(value)) >= 19 else (value or "—")


# ---------------------------------------------------------------------------
# Validator state, cached briefly per app so every page stays fast
# ---------------------------------------------------------------------------
def _cached(key: str, ttl: float, loader):
    cache = current_app.extensions["cache"]
    with cache["lock"]:
        entry = cache["entries"].get(key)
        if entry is not None and time.monotonic() - entry[0] < ttl:
            return entry[1]
    try:
        value = loader()
    except ServiceError:
        value = None
    with cache["lock"]:
        cache["entries"][key] = (time.monotonic(), value)
    return value


def _invalidate() -> None:
    cache = current_app.extensions["cache"]
    with cache["lock"]:
        cache["entries"].clear()


def validator_overview() -> dict | None:
    """GET /v1/labs: {"labs": [...], "portal": {...}, "services": {...}} or None when unreachable."""
    return _cached("labs", LABS_TTL, lambda: _validator().labs())


def validator_states() -> dict[str, dict] | None:
    overview = validator_overview()
    if overview is None:
        return None
    return {lab["id"]: lab for lab in overview.get("labs", []) if isinstance(lab, dict) and "id" in lab}


def _sync(states: dict[str, dict] | None) -> None:
    """Record first solves reported by the validator, and labs the learner has started using."""
    if not states:
        return
    store = _store()
    known = _catalog().by_id
    for lab_id, state in states.items():
        if lab_id not in known:
            continue
        if state.get("solved"):
            store.mark_solved(lab_id, state.get("evidence"), state.get("solved_at"), generation=state.get("generation"))
        elif (state.get("observations") or 0) > 0:
            store.mark_started(lab_id)


@bp.app_context_processor
def _inject_env_pills():
    overview = validator_overview()
    total = len(_catalog().labs)
    if overview is None:
        pills = [{"state": "bad", "text": "NexaCorp Portal: unreachable",
                  "title": "The validator did not answer: is the range running (./nexacorp status)?"},
                 {"state": "warn", "text": f"{total} labs", "title": "Validator unreachable: live lab state unavailable"}]
    else:
        reachable = (overview.get("portal") or {}).get("reachable")
        if reachable is True:
            portal = {"state": "ok", "text": "NexaCorp Portal: running", "title": "NexaCorp Portal answers"}
        elif reachable is False:
            portal = {"state": "bad", "text": "NexaCorp Portal: unreachable",
                      "title": "The portal did not answer the validator"}
        else:
            portal = {"state": "warn", "text": "NexaCorp Portal: starting", "title": "Not checked yet"}
        pills = [portal, {"state": "ok", "text": f"{total} labs", "title": "Validator ready"}]
    return {"env_pills": pills}


# ---------------------------------------------------------------------------
# Labs page
# ---------------------------------------------------------------------------
def first_sentence(text: str) -> str:
    text = " ".join(str(text or "").split())
    match = re.search(r"^(.+?[.!?])(\s|$)", text)
    return match.group(1) if match else text


def _search_blob(lab) -> str:
    engine = lab.engine
    parts = [lab.title, lab.summary, lab.application["route"], lab.application["feature"], lab.category,
             lab.cwe["primary"], *(lab.cwe["related"] or []), lab.engine_label, engine["name"], engine["binding"],
             lab.lab_code, lab.id, lab.difficulty, lab.technique, lab.api_label, lab.api_entry.get("endpoint", "")]
    if not lab.hides_parameter:     # Very Hard and Insane labs: the search must not point at the way in either
        parts += [lab.application["vulnerable_parameter"], *lab.application["operations"]]
    return " ".join(str(p) for p in parts).lower()


def _statuses(progress: dict) -> dict[str, str]:
    return {lab.id: progress.get(lab.id, {}).get("status", "not_started") for lab in _catalog().labs}


@bp.get("/")
def catalog():
    catalog = _catalog()
    states = validator_states()
    _sync(states)
    statuses = _statuses(_store().all_progress())
    category = CATEGORY_BY_SLUG.get(request.args.get("category", ""), "")
    difficulty = request.args.get("difficulty", "")
    status_filter = request.args.get("status", "")
    engine = request.args.get("engine", "")
    query = request.args.get("q", "").strip()[:100]
    labs = catalog.labs
    if category:
        labs = [lab for lab in labs if lab.category == category]
    if difficulty in DIFFICULTIES:
        labs = [lab for lab in labs if lab.difficulty == difficulty]
    if status_filter in STATUS_LABELS:
        labs = [lab for lab in labs if statuses[lab.id] == status_filter]
    if engine:
        labs = [lab for lab in labs if lab.engine_slug == engine]
    if query:
        labs = [lab for lab in labs if query.lower() in _search_blob(lab)]
    solved = sum(1 for lab in catalog.labs if statuses[lab.id] == "solved")
    in_progress = sum(1 for lab in catalog.labs if statuses[lab.id] == "in_progress")

    def tally(members):
        return {"total": len(members), "solved": sum(1 for lab in members if statuses[lab.id] == "solved")}

    category_stats = [(CATEGORIES[c][0], c, tally([lab for lab in catalog.labs if lab.category == c]))
                      for c in catalog.categories()]
    difficulty_stats = [(d, tally([lab for lab in catalog.labs if lab.difficulty == d])) for d in DIFFICULTIES]
    cards = [{"lab": lab, "status": statuses[lab.id], "summary": first_sentence(lab.summary),
              "search": _search_blob(lab), "mode": (states or {}).get(lab.id, {}).get("mode")} for lab in labs]
    total = len(catalog.labs)
    percent = round(100 * solved / total) if total else 0
    return render_template(
        "catalog.html", cards=cards, status_labels=STATUS_LABELS, category_stats=category_stats,
        difficulty_stats=difficulty_stats, difficulties=DIFFICULTIES, engines=catalog.engines(),
        active_category=CATEGORIES[category][0] if category else "", active_difficulty=difficulty,
        active_status=status_filter, active_engine=engine, query=query, total=total, solved=solved,
        in_progress=in_progress, percent=percent, validator_online=states is not None)


# ---------------------------------------------------------------------------
# Lab page, live status and actions
# ---------------------------------------------------------------------------
OFFLINE_STATE = {"online": False, "mode": None, "seeded": False, "service_online": False, "solved": False,
                 "solved_at": None, "evidence": None, "observations": None, "blocked": None, "last_reset_at": None,
                 "activity": [], "expressions": []}


def _lab_state(lab) -> dict:
    try:
        state = _validator().lab(lab.id)
    except ServiceError as exc:
        return {**OFFLINE_STATE, "error": str(exc)}
    state["online"] = True
    state.setdefault("activity", [])
    state.setdefault("expressions", [])
    return state


def _record_if_solved(lab, state: dict) -> bool:
    if not state.get("online"):
        return False
    if state.get("solved"):
        return _store().mark_solved(lab.id, state.get("evidence"), state.get("solved_at"),
                                    generation=state.get("generation"))
    if (state.get("observations") or 0) > 0:
        _store().mark_started(lab.id)
    return False


def state_line(lab, state: dict) -> str:
    service = f"the {lab.service} service ({lab.engine_label})"
    if not state.get("online"):
        return "Validator unreachable: start the range with ./nexacorp up."
    if not state.get("service_online"):
        return f"Not running: {service} is not answering."
    if not state.get("seeded"):
        return f"Not seeded yet: the validator applies this lab's per-reset values to {service} within seconds."
    if state.get("mode") == "secure":
        return f"Running secure: the patched build on {service}."
    return f"Running vulnerable: the vulnerable build on {service}."


def check_result(lab, state: dict, progress: dict) -> dict:
    """The live "Check your solution" box: kind (ok, info, fail, err), title, body and an optional log line."""
    accounts = lab.account_rows
    as_who = f" as {accounts[0]['username']}" if accounts else ""
    if not state.get("online"):
        return {"kind": "err", "title": "Validator unreachable",
                "body": "Start the range with ./nexacorp up; this box updates by itself.", "log": ""}
    if state.get("solved"):
        return {"kind": "ok", "title": "Lab solved",
                "body": "Now run the patched build and replay the same request: it should fail while the feature "
                        "keeps working.", "log": state.get("evidence") or ""}
    if state.get("mode") == "secure":
        return {"kind": "info", "title": "Patched build running",
                "body": "Requests are recorded as blocked and never complete the lab. Launch the lab to switch back "
                        "to the vulnerable build.", "log": ""}
    if not state.get("service_online"):
        return {"kind": "err", "title": f"The {lab.service} service is not answering",
                "body": "Check ./nexacorp status; the validator reapplies this lab's values when it is back.",
                "log": ""}
    if not state.get("seeded"):
        return {"kind": "info", "title": "Waiting for the lab",
                "body": "The validator is applying this lab's per-reset values; this takes a few seconds.", "log": ""}
    if progress.get("status") == "solved":
        return {"kind": "info", "title": f"Solved before ({_day(progress.get('solved_at'))})",
                "body": "The lab was reset since. Solve it again to see fresh evidence; your progress is kept.",
                "log": progress.get("solved_evidence") or ""}
    seen = state.get("observations") or 0
    if seen == 0:
        return {"kind": "info", "title": "Waiting for activity",
                "body": f"No request to this feature since the last reset. Use NexaCorp Portal{as_who}; completion "
                        "is detected automatically.", "log": ""}
    return {"kind": "fail", "title": "Not solved yet",
            "body": f"{seen} request{'s' if seen != 1 else ''} observed since the last reset; none met the completion "
                    "condition yet.", "log": ""}


def _prerequisites(lab) -> list[dict]:
    by_code = _catalog().by_code
    items = []
    for item in lab.prerequisites:
        text = str(item)
        other = by_code.get(text) if _LAB_REF.match(text) else None
        items.append({"text": text, "lab": other})
    return items


@bp.get("/labs/<lab_id>")
def lab_detail(lab_id: str):
    lab = _lab_or_404(lab_id)
    store = _store()
    state = _lab_state(lab)
    _record_if_solved(lab, state)
    progress = store.progress(lab.id)
    sources = _settings().sources_dir
    code = {"vulnerable": render_region(sources, lab.implementation["vulnerable"]),
            "secure": render_region(sources, lab.implementation["secure"])}
    revealed = lab.hints[: progress.get("hints_revealed", 0)]
    labs = _catalog().labs
    index = labs.index(lab)
    return render_template(
        "lab.html", lab=lab, state=state, progress=progress, code=code, revealed_hints=revealed,
        display_status=progress.get("status", "not_started"), status_labels=STATUS_LABELS,
        completion_label=COMPLETION_LABELS.get(lab.completion["type"], lab.completion["type"]),
        check=check_result(lab, state, progress), state_line=state_line(lab, state),
        prerequisites=_prerequisites(lab), engine_labels=ENGINE_LABELS,
        prev_lab=labs[index - 1] if index > 0 else None,
        next_lab=labs[index + 1] if index + 1 < len(labs) else None)


@bp.get("/labs/<lab_id>/status")
def lab_status(lab_id: str):
    lab = _lab_or_404(lab_id)
    state = _lab_state(lab)
    newly_solved = _record_if_solved(lab, state)
    progress = _store().progress(lab.id)
    body = {
        "lab_id": lab.id,
        "validator_online": bool(state.get("online")),
        "mode": state.get("mode"),
        "seeded": bool(state.get("seeded")),
        "solved": bool(state.get("solved")),
        "evidence": state.get("evidence"),
        "observations": state.get("observations"),
        "blocked": state.get("blocked"),
        "last_reset_at": state.get("last_reset_at"),
        "progress_status": progress["status"],
        "progress_label": STATUS_LABELS.get(progress["status"], progress["status"]),
        "solved_at": progress.get("solved_at"),
        "newly_solved": newly_solved,
        "state_line": state_line(lab, state),
        "result": check_result(lab, state, progress),
        "activity": [{"time": a.get("time"), "op": a.get("op"), "status": a.get("status"),
                      "mode": "blocked" if a.get("blocked") else "vulnerable", "summary": a.get("summary")}
                     for a in (state.get("activity") or [])[:15]],
    }
    if lab.show_query_log:
        body["expressions"] = [{"time": e.get("time"), "expression": e.get("expression"),
                                "mode": "blocked" if e.get("mode") == "secure" else "vulnerable"}
                               for e in (state.get("expressions") or [])[:8]]
    return jsonify(body)


def _back_to_lab(lab, anchor: str = "status"):
    return redirect(url_for("academy.lab_detail", lab_id=lab.id) + f"#{anchor}")


@bp.post("/labs/<lab_id>/launch")
def lab_launch(lab_id: str):
    lab = _lab_or_404(lab_id)
    try:
        _validator().launch(lab.id)
    except ServiceError as exc:
        flash(f"Could not launch the lab: {exc}. Is the range running (./nexacorp status)?", "error")
        return _back_to_lab(lab)
    _invalidate()
    _store().mark_started(lab.id)
    _store().log(lab.id, "launched", "Vulnerable build running")
    flash(f"Lab running against the vulnerable build. Open NexaCorp Portal at {lab.portal_path} to start.", "success")
    return _back_to_lab(lab)


@bp.post("/labs/<lab_id>/mode")
def lab_mode(lab_id: str):
    lab = _lab_or_404(lab_id)
    mode = request.form.get("mode", "")
    if mode not in ("vulnerable", "secure"):
        abort(400, description="Unknown build.")
    try:
        _validator().set_mode(lab.id, mode)
    except ServiceError as exc:
        flash(f"Could not switch the build: {exc}", "error")
        return _back_to_lab(lab)
    _invalidate()
    _store().log(lab.id, "mode", f"Switched to the {mode} build")
    if mode == "secure":
        flash("Patched build running. Replay your request: it should now fail while the feature keeps working. "
              "Completion is never recorded against the secure implementation.", "info")
    else:
        flash("Vulnerable build running.", "info")
    return _back_to_lab(lab)


@bp.post("/labs/<lab_id>/reset")
def lab_reset(lab_id: str):
    lab = _lab_or_404(lab_id)
    try:
        result = _validator().reset(lab.id)
    except ServiceError as exc:
        _store().log(lab.id, "reset-failed", str(exc))
        flash(f"Reset failed: {exc}", "error")
        return _back_to_lab(lab)
    _invalidate()
    _store().mark_reset(lab.id)
    problems = result.get("problems") or []
    if problems:
        _store().log(lab.id, "reset-incomplete", "; ".join(problems))
        flash("Reset recorded, with warnings: " + "; ".join(problems), "error")
    else:
        _store().log(lab.id, "reset", "New per-reset values, dataset reloaded, observations cleared")
        flash("Lab reset: new per-reset values, the dataset reloaded and its sessions signed out. Your progress "
              "is kept.", "success")
    return _back_to_lab(lab)


@bp.post("/labs/<lab_id>/hints")
def lab_hint(lab_id: str):
    lab = _lab_or_404(lab_id)
    _store().reveal_hint(lab.id, len(lab.hints))
    return redirect(url_for("academy.lab_detail", lab_id=lab.id) + "#hints")


def _next_page():
    target = request.form.get("next", "")
    return url_for("academy.environment_page" if target == "environment" else "academy.progress_page")


@bp.post("/labs/reset-all")
def reset_all():
    try:
        result = _validator().reset_all()
    except ServiceError as exc:
        flash(f"Could not reset the labs: {exc}", "error")
        return redirect(_next_page())
    _invalidate()
    problems = result.get("problems") or []
    _store().log(None, "reset-all", "Every lab reset" + (" with warnings" if problems else ""))
    if problems:
        flash("Some labs could not be fully reset: " + " | ".join(problems), "error")
    else:
        flash(f"All {len(_catalog().labs)} labs reset, the baseline data restored and every portal session signed "
              "out. Progress is kept.", "success")
    return redirect(_next_page())


@bp.post("/labs/mode-all")
def mode_all():
    mode = request.form.get("mode", "")
    if mode not in ("vulnerable", "secure"):
        abort(400, description="Unknown build.")
    try:
        result = _validator().mode_all(mode)
    except ServiceError as exc:
        flash(f"Could not switch the labs: {exc}", "error")
        return redirect(_next_page())
    _invalidate()
    _store().log(None, "mode-all", f"Every lab switched to the {mode} build")
    problems = result.get("problems") or []
    if problems:
        flash("Switched, with warnings: " + " | ".join(problems), "error")
    else:
        flash(f"Every lab now runs the {mode} build.", "success")
    return redirect(_next_page())


# ---------------------------------------------------------------------------
# Progress
# ---------------------------------------------------------------------------
@bp.get("/progress")
def progress_page():
    catalog = _catalog()
    _sync(validator_states())
    progress = _store().all_progress()
    rows = []
    for lab in catalog.labs:
        p = progress.get(lab.id, {"status": "not_started"})
        rows.append({"lab": lab, "p": p, "status": p.get("status", "not_started")})
    solved = sum(1 for row in rows if row["status"] == "solved")
    return render_template("progress.html", rows=rows, solved=solved, total=len(rows),
                           status_labels=STATUS_LABELS, activity=_store().activity(limit=40),
                           labs_by_id=catalog.by_id)


def _seen_at_the_clear() -> dict[str, dict]:
    """Each lab's state as the validator reports it right now (read fresh, not from the pages' cache): the solve a
    lab has in its current generation is the one its clear covers. Empty when the validator cannot be asked; the time
    of the clear decides then. Only a reading: clearing progress resets no lab."""
    try:
        overview = _validator().labs()
    except ServiceError:
        return {}
    known = _catalog().by_id
    return {lab["id"]: lab for lab in (overview or {}).get("labs", [])
            if isinstance(lab, dict) and lab.get("id") in known}


@bp.post("/progress/reset")
def progress_reset():
    lab_id = request.form.get("lab_id") or None
    if lab_id and _catalog().get(lab_id) is None:
        abort(404)
    _store().reset_progress(lab_id, _seen_at_the_clear())
    _invalidate()
    flash("Progress cleared." if not lab_id else "Progress for this lab cleared.", "success")
    return redirect(url_for("academy.progress_page"))


# ---------------------------------------------------------------------------
# Accounts and environment
# ---------------------------------------------------------------------------
@bp.get("/accounts")
def accounts_page():
    catalog = _catalog()
    rows = []
    for username, info in ACCOUNTS.items():
        labs = [lab for lab in catalog.labs
                if any(a["username"] == username for a in lab.application["accounts"] or [])]
        rows.append({"username": username, **info, "labs": labs})
    no_account = [lab for lab in catalog.labs if not lab.application["accounts"]]
    return render_template("accounts.html", rows=rows, no_account=no_account)


@bp.get("/environment")
def environment_page():
    catalog = _catalog()
    env = _cached("env", ENV_TTL, lambda: _validator().environment())
    states = validator_states()
    services = []
    for name, label in ENGINE_LABELS.items():
        entry = ((env or {}).get("services") or {}).get(name) or {}
        health = entry.get("health") or {}
        info = entry.get("info") or {}
        services.append({
            "name": name, "label": label, "online": bool(entry.get("health") or entry.get("status")),
            "health": health, "info": info, "parser": info.get("parser") or {}, "process": info.get("process") or {},
            "errors": entry.get("errors") or {}, "labs": [lab for lab in catalog.labs if lab.service == name],
        })
    return render_template("environment.html", env=env, services=services, states=states or {},
                           validator_online=states is not None,
                           portal=(env or {}).get("portal") or {}, labs=catalog.labs)


# ---------------------------------------------------------------------------
# Documentation (repository docs copied into the image)
# ---------------------------------------------------------------------------
def _doc_title(slug: str, path) -> str:
    if slug in DOC_TITLES:
        return DOC_TITLES[slug]
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("# "):
                return line[2:].strip()
    except OSError:
        pass
    return slug.replace("-", " ").capitalize()


def _available_docs() -> list[tuple[str, str]]:
    docs_dir = _settings().docs_dir
    if not docs_dir.is_dir():
        return []
    present = {p.stem: p for p in docs_dir.glob("*.md") if p.is_file() and _DOC_SLUG.match(p.stem)}
    ordered = [slug for slug in DOC_TITLES if slug in present]
    ordered += sorted(slug for slug in present if slug not in DOC_TITLES and slug.lower() != "readme")
    return [(slug, _doc_title(slug, present[slug])) for slug in ordered]


@bp.get("/docs")
def docs_index():
    return render_template("docs.html", docs=_available_docs(), doc=None)


@bp.get("/docs/<slug>")
def docs_page(slug: str):
    docs = dict(_available_docs())
    if slug not in docs:
        abort(404)
    text = (_settings().docs_dir / f"{slug}.md").read_text(encoding="utf-8")
    text = re.sub(r"\]\((?:\./)?([a-z0-9][a-z0-9._-]*)\.md(#[^)]*)?\)",
                  lambda m: f"](/docs/{m.group(1)}{m.group(2) or ''})", text)
    return render_template("docs.html", docs=list(docs.items()), doc={"slug": slug, "title": docs[slug], "text": text})


@bp.get("/healthz")
def healthz():
    return jsonify({"ok": True, "service": "academy", "labs": len(_catalog().labs)})


@bp.app_errorhandler(404)
def not_found(_exc):
    return render_template("error.html", code=404, message="That page does not exist."), 404


@bp.app_errorhandler(400)
def bad_request(exc):
    return render_template("error.html", code=400, message=getattr(exc, "description", "Bad request")), 400
