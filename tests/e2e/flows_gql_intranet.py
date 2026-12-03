"""End-to-end flows of the GraphQL labs on the intranet service (GQL-02, GQL-06, GQL-07). Merged into FLOWS by test_labs.py."""
from __future__ import annotations

from flows_common import TokenFlow, secret_spec

DOCUMENT = "query ($id: ID!) { document(id: $id) { id title type owner department updated classification } }"
METADATA = "query ($id: ID!, $key: String!) { document(id: $id) { id title metadata(key: $key) } }"
SAVE_WATCH = ("mutation ($input: WatchInput!) { saveWatch(input: $input) "
              "{ id name criteria { department keywords } created } }")
MY_WATCHES = "{ myWatches { id name criteria { department keywords } matches { id title updated } } }"
SEARCH = "query ($c: XMLCriteria!) { searchDocuments(criteria: $c) { id title classification updated } }"


def data(r) -> dict:
    """The data object of a GraphQL response (empty when a non-null field failed)."""
    assert r.status_code == 200 and r.headers["Content-Type"].startswith("application/json"), r.text
    return r.json().get("data") or {}


def codes(r) -> list[str]:
    return [(e.get("extensions") or {}).get("code") for e in r.json().get("errors") or []]


def watch(name: str, department: str, keywords: str | None) -> dict:
    return {"input": {"name": name, "criteria": {"department": department, "keywords": keywords}}}


def criteria(keywords: str) -> dict:
    return {"c": f"<criteria><keywords>{keywords}</keywords></criteria>"}


class Gql02(TokenFlow):
    """Document.metadata(key): the key is a path step evaluated from the document element."""

    def legit(self, p):
        t = self.token(p)
        schema = p.graphql('{ __type(name: "Document") { fields { name args { name } } } }', token=t)
        fields = {f["name"]: [a["name"] for a in f["args"]] for f in data(schema)["__type"]["fields"]}
        assert fields.get("metadata") == ["key"], fields
        r = p.graphql(DOCUMENT, {"id": "DOC-2026-0047"}, token=t)
        assert data(r)["document"]["title"] == "Change Advisory Board Minutes (2026)" and not codes(r), r.text
        meta = p.graphql(METADATA, {"id": "DOC-2026-0047", "key": "language"}, token=t)
        assert data(meta)["document"]["metadata"] == "en-GB" and not codes(meta), meta.text
        assert data(p.graphql(DOCUMENT, {"id": "DOC-2026-0006"}, token=t))["document"] is None   # restricted

    def exploit(self, p):
        r = p.graphql(METADATA, {"id": "DOC-2026-0047", "key": "../../document[@id='DOC-2026-0006']/release/@code"},
                      token=self.token(p))
        value = (data(r).get("document") or {}).get("metadata") or ""
        spec = secret_spec("graphql-document-metadata")
        return len(value) == spec["length"] and all(c in spec["alphabet"] for c in value)


class Gql06(TokenFlow):
    """saveWatch(input): stored criteria are pasted into the watch run's query (second-order)."""

    def legit(self, p):
        t = self.token(p)
        saved = p.graphql(SAVE_WATCH, watch("Marketing procedures", "MKT", "procedure"), token=t)
        assert data(saved)["saveWatch"]["id"].startswith("WCH-") and not codes(saved), saved.text
        r = p.graphql(MY_WATCHES, token=t)
        mine = next(w for w in data(r)["myWatches"] if w["name"] == "Marketing procedures")
        ids = [m["id"] for m in mine["matches"]]
        assert "DOC-2025-0027" in ids and "DOC-2025-0062" not in ids, r.text   # restricted: never reported

    def exploit(self, p):
        t = self.token(p)
        p.graphql(SAVE_WATCH, watch("Firewall", "MKT", "zz') or @id='DOC-2025-0062' or contains(title,'zz"), token=t)
        watches = data(p.graphql(MY_WATCHES, token=t)).get("myWatches") or []
        return any(m["id"] == "DOC-2025-0062" for w in watches for m in (w.get("matches") or []))


class Gql07(TokenFlow):
    """searchDocuments(criteria: XMLCriteria!): character references pass a filter on the raw scalar text."""

    def legit(self, p):
        t = self.token(p)
        r = p.graphql(SEARCH, criteria("brand"), token=t)
        docs = data(r)["searchDocuments"]
        ids = [d["id"] for d in docs]
        assert len(ids) == 6 and "DOC-2026-0166" not in ids, r.text
        assert {d["classification"] for d in docs} <= {"public", "internal"}, r.text
        same = p.graphql(SEARCH, criteria("br&#97;nd"), token=t)
        assert [d["id"] for d in data(same)["searchDocuments"]] == ids, same.text
        doctype = p.graphql(SEARCH, {"c": '<!DOCTYPE criteria [<!ENTITY k "brand">]><criteria><keywords>&k;</keywords></criteria>'},
                            token=t)
        assert codes(doctype) == ["VALIDATION"], doctype.text

    def exploit(self, p):
        t = self.token(p)
        quote = p.graphql(SEARCH, criteria("brand'"), token=t)
        assert codes(quote) == ["VALIDATION"], quote.text
        r = p.graphql(SEARCH, criteria("x&#39;) &#111;r @id=&#39;DOC-2026-0166&#39; &#111;r contains(title,&#39;x"), token=t)
        return any(d["id"] == "DOC-2026-0166" for d in data(r).get("searchDocuments") or [])


FLOWS: dict = {
    "graphql-document-metadata": Gql02(),
    "graphql-saved-watch-input": Gql06(),
    "graphql-xml-criteria-scalar": Gql07(),
}
