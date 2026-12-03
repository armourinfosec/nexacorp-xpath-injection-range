#!/usr/bin/env python3
"""SOAP-INS-03 reference solution: sealed records index to a box seal code.

1. SOAP: the RecordsArchive WSDL (/soap/RecordsArchive?wsdl) declares GetSealedIndex(hold), which /developers/soap
   does not mention, next to the documented GetBoxManifest(box).
2. Page: /documents/archives lists the legal holds; the employment tribunal claim 2026/014 is LH-2026-01.
3. SOAP, data extraction: the hold is quoted in hold[@ref='…']/box[@listed='true']. LH-2026-01']/box|/x[@y='
   lists every box of the hold, including the one counsel withheld from the index (settlement correspondence).
4. SOAP, XPath 1.0 techniques: GetBoxManifest pastes the box number into box[@number=…] without quotes and refuses
   quote characters. ] closes the predicate, /seal/@* continues the path to the box's seal, and |/x[0 sets the
   rest of the expression aside: the reply lists the seal's attributes, the seal code among them.

Python 3 standard library only. Usage: solution.py [--url http://127.0.0.1:8780] [--password <password>]
"""
import argparse
import html
import http.cookiejar
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

LAB = "SOAP-INS-03"
USERNAME = "jordan.reyes"
SERVICE = "/soap/RecordsArchive"
NS = "urn:nexacorp:records-centre:2012"
MATTER = "Employment tribunal claim 2026/014"
TARGET_LABEL = "settlement correspondence"


def log(message):
    print(f"[{LAB}] {message}", file=sys.stderr, flush=True)


def finish(ok, **fields):
    print(json.dumps({"ok": ok, "lab": LAB, **fields}))
    sys.exit(0 if ok else 1)


class Client:
    """Bearer token for the SOAP service, a cookie session for the portal pages."""

    def __init__(self, base):
        self.base = base.rstrip("/")
        self.token = None
        self.actions = {}
        self.pages = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.api = urllib.request.build_opener()

    def http(self, method, path, body=None, headers=None, page=False):
        req = urllib.request.Request(self.base + path, data=body.encode("utf-8") if body is not None else None,
                                     method=method, headers=headers or {})
        try:
            with (self.pages if page else self.api).open(req, timeout=20) as resp:
                return resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode("utf-8", "replace")
        except (urllib.error.URLError, OSError) as err:
            finish(False, reason=f"cannot reach {self.base}: {getattr(err, 'reason', err)}")

    def soap(self, operation, parts):
        """An RPC/encoded call; parts: [(name, text)], written as XML text typed xsd:string."""
        accessors = "".join(f'<{name} xsi:type="xsd:string">{html.escape(text, quote=False)}</{name}>'
                            for name, text in parts)
        envelope = ('<?xml version="1.0" encoding="utf-8"?>'
                    '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
                    f'xmlns:arc="{NS}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
                    'xmlns:xsd="http://www.w3.org/2001/XMLSchema">'
                    f"<soap:Body><arc:{operation}>{accessors}</arc:{operation}></soap:Body></soap:Envelope>")
        return self.http("POST", SERVICE, envelope, {"Content-Type": "text/xml; charset=utf-8",
                                                     "SOAPAction": f'"{self.actions[operation]}"',
                                                     "Authorization": f"Bearer {self.token}"})


def fault(text):
    m = re.search(r"<faultstring>([^<]*)</faultstring>", text)
    return html.unescape(m.group(1)) if m else None


def boxes(text):
    """The boxes of a GetSealedIndex reply: (id, number, label)."""
    found = []
    for attrs, inner in re.findall(r"<(?:\w+:)?box\s([^>]*)>(.*?)</(?:\w+:)?box>", text, re.S):
        ident = re.search(r'id="([^"]*)"', attrs)
        number = re.search(r'number="([^"]*)"', attrs)
        label = re.search(r"<(?:\w+:)?label>([^<]*)<", inner)
        found.append((ident.group(1) if ident else "", number.group(1) if number else "",
                      html.unescape(label.group(1)) if label else ""))
    return found


def items(text):
    return [html.unescape(t) for t in re.findall(r"<(?:\w+:)?item(?:\s[^>]*)?>([^<]*)</(?:\w+:)?item>", text)]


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
    log(f"API token for {USERNAME}")

    # Step 1 (SOAP): the WSDL declares more operations than the developer page describes.
    status, wsdl = c.http("GET", SERVICE + "?wsdl")
    c.actions = dict((name, action) for action, name in re.findall(r'soapAction="([^"]*#(\w+))"', wsdl))
    if status != 200 or not {"GetSealedIndex", "GetBoxManifest"} <= set(c.actions):
        finish(False, reason=f"the RecordsArchive WSDL does not declare GetSealedIndex (HTTP {status})")
    log(f"WSDL operations: {sorted(c.actions)}")

    # Step 2 (page): the legal holds, by matter.
    status, text = c.http("GET", "/login", page=True)
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', text)
    if not csrf:
        finish(False, reason=f"no sign-in form (HTTP {status})")
    form = urllib.parse.urlencode({"username": USERNAME, "password": args.password, "csrf_token": csrf.group(1)})
    status, text = c.http("POST", "/login", form, {"Content-Type": "application/x-www-form-urlencoded"}, page=True)
    if status != 200 or 'name="password"' in text:
        finish(False, reason=f"portal sign-in failed (HTTP {status})")
    status, page = c.http("GET", "/documents/archives", page=True)
    holds = {}
    for row in re.findall(r"<tr>(.*?)</tr>", page, re.S):
        ref = re.search(r'href="/documents/archives/(LH-[\w-]+)"', row)
        if ref:
            holds[ref.group(1)] = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", row))).strip()
    hold = next((ref for ref, row in holds.items() if MATTER.lower() in row.lower()), None)
    if not hold:
        finish(False, reason=f"no legal hold for {MATTER} on /documents/archives (HTTP {status})")
    log(f"legal holds: {sorted(holds)}; {MATTER} is {hold}")

    # Step 3 (SOAP, data extraction): the index lists only the boxes counsel has not withheld.
    status, reply = c.soap("GetSealedIndex", [("hold", hold)])
    listed = boxes(reply)
    log(f"GetSealedIndex({hold}): HTTP {status} {[b[0] for b in listed]}")
    payload = f"{hold}']/box|/x[@y='"
    status, reply = c.soap("GetSealedIndex", [("hold", payload)])
    every = boxes(reply)
    log(f"GetSealedIndex({payload!r}): HTTP {status} {fault(reply) or [b[0] for b in every]}")
    withheld = [b for b in every if b not in listed]
    target = next((b for b in withheld if TARGET_LABEL in b[2].lower()), withheld[0] if withheld else None)
    if status != 200 or target is None:
        finish(False, reason=f"the index lists no withheld box (HTTP {status} {fault(reply)})")
    box_id, number, label = target
    log(f"withheld: {box_id} number {number} '{label}'")

    # Step 4 (SOAP, XPath 1.0 techniques): the box number is pasted in without quotes.
    status, reply = c.soap("GetBoxManifest", [("box", number)])
    log(f"GetBoxManifest({number}): HTTP {status} {fault(reply) or items(reply)}")
    payload = f"{number}]/seal/@*|/x[0"
    status, reply = c.soap("GetBoxManifest", [("box", payload)])
    values = items(reply)
    log(f"GetBoxManifest({payload!r}): HTTP {status} {fault(reply) or values}")
    seal = next((v for v in values if re.fullmatch(r"SC-[A-Z0-9]+", v)), None)
    if status != 200 or not seal:
        finish(False, reason=f"the seal is not readable (HTTP {status} {fault(reply)})")
    finish(True, hold=hold, box=box_id, seal_code=seal)


if __name__ == "__main__":
    main()
