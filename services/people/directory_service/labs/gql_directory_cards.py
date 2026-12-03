"""Directory cards and the company secretariat's Board committee packs (PLAN §14, GQL-INS-04).

- ``myDirectoryCard`` (operation ``gql.directory_card``) and ``updateDirectoryCard(input)``
  (``gql.update_directory_card``): the signed-in employee's card. The Workplace web client sends pronouns, desk and
  statusMessage; the HR system's nightly sync sends teamTag through the same mutation. Values are stored as
  attributes through DOM calls.
- ``cards.mine``: the portal's Directory card page, with the number of colleagues who share the card's team tag.
- ``boardPacks`` (``gql.board_packs``) and ``boardPack(id, distributionPhrase)`` (``gql.board_pack``): the
  committee packs, and the download of a distributed pack with the phrase the secretariat sends to its members.

The team-mates count reads a copy of the directory without the secretariat's section; the download key is read by
``boardPack`` only, in Python.
"""
from __future__ import annotations

import copy
import hmac
import math
import re
from datetime import datetime, timedelta, timezone

from lxml import etree

from ..common import EMPLOYEE_ID, OpContext, OpError, XPathFailure, compiled, evaluate, text_of, xml_safe
from ..store import utc_now
from .gql_common import args, text_arg

FIELDS = {  # GraphQL input field -> (card attribute, longest value, label)
    "pronouns": ("pronouns", 30, "Pronouns"),
    "desk": ("desk", 20, "Desk"),
    "statusMessage": ("status", 120, "Status message"),
    "teamTag": ("team-tag", 160, "Team tag"),
}
RATE_LIMITED = "Too many attempts. Try again in a few minutes."
CARD = compiled("/directory/directory-cards/card[@employee=$me]")
EMPLOYEE = compiled("/directory/employee[@id=$me]")
PACKS = compiled("/directory/board-packs/pack")
DOWNLOADS = compiled("/directory/secretariat/download")


def _me(ctx: OpContext) -> str:
    employee = str((ctx.actor or {}).get("employee") or "")
    if (ctx.actor or {}).get("kind") != "employee" or not EMPLOYEE_ID.fullmatch(employee):
        raise OpError("forbidden", "Directory cards are for employee accounts.")
    return employee


def _card(ctx: OpContext, me: str) -> etree._Element | None:
    ctx.record(CARD.path)
    found = CARD(ctx.doc, me=me)
    return found[0] if found else None


def _card_out(ctx: OpContext, card: etree._Element, me: str) -> dict:
    found = EMPLOYEE(ctx.doc, me=me)
    return {"employeeId": me, "displayName": text_of(found[0], "name/display") if found else "",
            "pronouns": card.get("pronouns", ""), "desk": card.get("desk", ""),
            "statusMessage": card.get("status", ""), "teamTag": card.get("team-tag", ""),
            "updated": card.get("updated", "")}


def _view(ctx: OpContext) -> etree._ElementTree:
    """A copy of the lab's directory without the company secretariat's section."""
    root = copy.deepcopy(ctx.doc.getroot())
    for node in root.findall("secretariat"):
        root.remove(node)
    return etree.ElementTree(root)


def _number(value) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, float) and math.isfinite(value):
        return int(value)
    return 0


# @region vulnerable
def vulnerable_tag(value: str) -> str:
    """Team tags are free text from the HR system: kept as sent, length checked."""
    return value


def vulnerable_team_mates(ctx: OpContext, view: etree._ElementTree, me: str, tag: str) -> int:
    """The Directory card page counts the colleagues whose card has the same team tag."""
    # Root cause: the tag was stored safely, but here it is trusted and pasted into the query (second-order
    # injection). The page shows only the count, which still answers any question asked through it.
    expr = f"count(/directory/directory-cards/card[@team-tag='{tag}' and @employee!='{me}'])"
    ctx.record(expr)
    return _number(evaluate(view, expr))
# @endregion


# @region secure
TEAM_TAG = re.compile(r"[A-Za-z0-9 &(),./-]{1,160}")
TEAM_MATES = compiled("count(/directory/directory-cards/card[@team-tag=$tag and @employee!=$me])")


def secure_tag(value: str) -> str:
    """Defence in depth: a team tag is a team's name, so the characters a name needs are all it may hold."""
    if not TEAM_TAG.fullmatch(value):
        raise OpError("validation", "Team tags may use letters, digits, spaces and & ( ) , . / - only.")
    return value


def secure_team_mates(ctx: OpContext, view: etree._ElementTree, me: str, tag: str) -> int:
    """Defence: a stored value is as untrusted as fresh input; the tag reaches the query only as $tag."""
    ctx.record(TEAM_MATES.path)
    return _number(TEAM_MATES(view, tag=tag, me=me))
# @endregion


def directory_card(ctx: OpContext) -> dict:
    me = _me(ctx)
    card = _card(ctx, me)
    ctx.select(me)
    return {"data": _card_out(ctx, card, me) if card is not None else None}


def update_directory_card(ctx: OpContext) -> dict:
    me = _me(ctx)
    values = args(ctx).get("input")
    if not isinstance(values, dict):
        raise OpError("validation", "input must be an object.")
    changes = {}
    for name, (attribute, longest, label) in FIELDS.items():
        if values.get(name) is None:
            continue
        try:
            value = text_arg(values, name, longest).strip()
        except OpError:
            raise OpError("validation", f"{label} can be up to {longest} characters.") from None
        if not xml_safe(value):
            raise OpError("validation", f"{label} contains characters that are not allowed.")
        if name == "teamTag" and value:
            value = (vulnerable_tag if ctx.mode == "vulnerable" else secure_tag)(value)
        changes[attribute] = value
    if not changes:
        raise OpError("validation", "Send at least one field to change.")
    card = _card(ctx, me)
    if card is None:
        holder = ctx.doc.getroot().find("directory-cards")
        if holder is None:
            holder = etree.SubElement(ctx.doc.getroot(), "directory-cards")
        card = etree.SubElement(holder, "card", employee=me, desk="", pronouns="", status="")
        card.set("team-tag", "")
    for attribute, value in changes.items():
        card.set(attribute, value)          # stored through DOM calls: nothing is interpreted here
    card.set("updated", utc_now())
    ctx.lab.persist()
    ctx.select(me)
    return {"data": _card_out(ctx, card, me)}


def my_card(ctx: OpContext) -> dict:
    """The portal's Directory card page: the card, and how many colleagues share its team tag."""
    me = _me(ctx)
    card = _card(ctx, me)
    if card is None:
        return {"card": None, "team_mates": None}
    tag = card.get("team-tag", "")
    mates = 0
    if tag:
        try:
            mates = (vulnerable_team_mates if ctx.mode == "vulnerable" else secure_team_mates)(
                ctx, _view(ctx), me, tag)
        except XPathFailure:
            ctx.error_kind = "query_error"
            mates = None
    ctx.select(me)
    return {"card": _card_out(ctx, card, me), "team_mates": mates}


def _pack_out(pack: etree._Element) -> dict:
    return {"id": pack.get("id", ""), "committee": pack.get("committee", ""), "meetingDate": pack.get("meeting", ""),
            "status": pack.get("status", "")}


def board_packs(ctx: OpContext) -> dict:
    _me(ctx)
    ctx.record(PACKS.path)
    packs = sorted(PACKS(ctx.doc), key=lambda p: p.get("meeting", ""), reverse=True)
    ctx.select(*(p.get("id", "") for p in packs))
    return {"data": [_pack_out(p) for p in packs]}


def board_pack(ctx: OpContext) -> dict:
    _me(ctx)
    values = args(ctx)
    pack_id = text_arg(values, "id", 32).strip()
    phrase = text_arg(values, "distributionPhrase", 64).strip()
    if not pack_id or not phrase:
        raise OpError("validation", "Give the pack and its distribution phrase.")
    ctx.record(PACKS.path)
    pack = next((p for p in PACKS(ctx.doc) if p.get("id") == pack_id), None)
    if pack is None:
        raise OpError("not_found", "There is no Board pack with that id.")
    if pack.get("status") != "distributed":
        raise OpError("validation", "Only distributed packs can be downloaded here; archived packs are in the "
                                    "board portal.")
    if not ctx.store.limiter.allow(ctx.lab.lab_id):
        raise OpError("rate_limited", RATE_LIMITED)
    stored = pack.get("distribution-phrase") or ""
    if not stored or not hmac.compare_digest(stored.encode(), phrase.encode()):
        raise OpError("invalid_code", "That distribution phrase doesn't open this pack.")
    ctx.record(DOWNLOADS.path)
    download = next((d for d in DOWNLOADS(ctx.doc) if d.get("pack") == pack_id), None)
    key = (download.get("key") or "") if download is not None else ""
    if not key:
        raise OpError("validation", "This pack has no download yet.")
    ctx.select(pack_id)
    expires = (datetime.now(timezone.utc) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"data": {**_pack_out(pack), "file": download.get("file", ""), "downloadKey": key, "expires": expires}}
