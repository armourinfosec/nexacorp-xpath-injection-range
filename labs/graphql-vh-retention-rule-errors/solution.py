#!/usr/bin/env python3
"""GQL-VH-02 reference solution: the retention rule validator, read through the errors of a nested input.

1. Introspection: Query.validateRetentionRule(rule: RetentionRuleInput!). Every top-level field of the rule is an
   enum or a number; the only free text is three levels down, rule.schedule.review.after (a date or the name of
   an event in the retention calendar).
2. Fingerprint: errors are generic, except one: when the looked-up review date is not a date, extensions.detail
   carries PHP's date parser message, which quotes the text the lookup returned (not the text sent).
3. The event name is pasted into the calendar lookup. With at most 40 characters and no spaces, a union returns
   the last section of the registry instead of a date, and the parser's message quotes all of its text.
4. The disposal authority for the accounts payable boxes is in that text, with its code.

Python 3 standard library only. Usage: solution.py [--url http://127.0.0.1:8780] [--password <password>]
"""
import argparse
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request

LAB = "GQL-VH-02"
USERNAME = "jordan.reyes"
MAX_AFTER = 40
CHECK = ("query ($rule: RetentionRuleInput!) { validateRetentionRule(rule: $rule) "
         "{ valid schedule recordsAffected nextReview warnings } }")
TYPE = ("query ($name: String!) { __type(name: $name) { name inputFields { name "
        "type { kind name ofType { kind name ofType { kind name } } } } } }")
PARSER = re.compile(r"^Failed to parse time string \((.*)\) at position \d+", re.S)


def log(message):
    print(f"[{LAB}] {message}", file=sys.stderr, flush=True)


def finish(ok, **fields):
    print(json.dumps({"ok": ok, "lab": LAB, **fields}))
    sys.exit(0 if ok else 1)


class Client:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.token = None
        self.calls = 0

    def http(self, method, path, body=None, headers=None):
        req = urllib.request.Request(self.base + path, data=body.encode("utf-8") if body is not None else None,
                                     method=method, headers=headers or {})
        self.calls += 1
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode("utf-8", "replace")
        except (urllib.error.URLError, OSError) as err:
            finish(False, reason=f"cannot reach {self.base}: {getattr(err, 'reason', err)}")

    def graphql(self, query, variables=None):
        status, text = self.http("POST", "/graphql", json.dumps({"query": query, "variables": variables or {}}),
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {self.token}"})
        try:
            return json.loads(text)
        except ValueError:
            finish(False, reason=f"/graphql did not answer JSON (HTTP {status})")


def unwrap(kind):
    """The named type inside NON_NULL and LIST wrappers."""
    while kind and not kind.get("name"):
        kind = kind.get("ofType")
    return (kind or {}).get("name")


def rule(after):
    return {"rule": {"series": "FIN", "action": "DESTROY",
                     "schedule": {"years": 7, "from": "CLOSED", "review": {"after": after}}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://127.0.0.1:8780")
    parser.add_argument("--password", default=os.environ.get("LAB_ACCOUNT_PASSWORD"))
    args = parser.parse_args()
    if not args.password:
        print("Give --password or set LAB_ACCOUNT_PASSWORD (the lab account password from the dashboard).",
              file=sys.stderr)
        sys.exit(2)
    c = Client(args.url)
    status, text = c.http("POST", "/api/auth/token",
                          f"<tokenRequest><username>{USERNAME}</username><password>{html.escape(args.password)}"
                          "</password></tokenRequest>", {"Content-Type": "application/xml"})
    token = re.search(r'token="([^"]+)"', text)
    if status != 200 or not token:
        finish(False, reason=f"API sign-in failed (HTTP {status})")
    c.token = token.group(1)

    # Step 1: introspection, down to the only free-text field of the rule.
    path, type_name = [], "RetentionRuleInput"
    for wanted in ("schedule", "review", "after"):
        fields = ((c.graphql(TYPE, {"name": type_name}).get("data") or {}).get("__type") or {}).get("inputFields") or []
        field = next((f for f in fields if f["name"] == wanted), None)
        if field is None:
            finish(False, reason=f"{type_name} has no {wanted} field")
        path.append(wanted)
        type_name = unwrap(field["type"])
    log(f"free text at rule.{'.'.join(path)} ({type_name})")
    normal = c.graphql(CHECK, rule("end-of-financial-year"))
    log(f"end-of-financial-year: {json.dumps(normal.get('data'))}")

    def detail(after):
        if len(after) > MAX_AFTER or " " in after:
            finish(False, reason=f"value over {MAX_AFTER} characters or with a space: {after}")
        errors = c.graphql(CHECK, rule(after)).get("errors") or [{}]
        text = (errors[0].get("extensions") or {}).get("detail") or ""
        quoted = PARSER.match(text)
        return quoted.group(1) if quoted else None, errors[0].get("message")

    # Step 2: the lookup can be made to return something that is not a date (an event's name).
    name, message = detail("x'or'1'='1']/@name|/x[@y='")
    if name is None:
        finish(False, reason=f"no parser detail for an injected event name ({message})")
    log(f"the date parser quotes the looked-up text: {name!r}")

    # Step 3: the registry's last section, all of its text, in one error.
    section, message = detail("']|/*/*[last()]|/x[@y='")
    if not section:
        finish(False, reason=f"the last section could not be read ({message})")
    lines = [line.strip() for line in section.splitlines() if line.strip()]
    log(f"last section: {lines}")

    # Step 4: the authority whose scope names the accounts payable boxes, then its code.
    for i, line in enumerate(lines):
        if "Accounts payable" in line and i + 1 < len(lines) and re.fullmatch(r"DSP-[A-Z0-9]{10}", lines[i + 1]):
            log(f"{c.calls} requests")
            finish(True, scope=line, disposal_code=lines[i + 1])
    finish(False, reason="no disposal authority for the accounts payable boxes in the last section")


if __name__ == "__main__":
    main()
