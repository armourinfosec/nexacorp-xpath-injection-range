#!/usr/bin/env python3
"""Generate every XML dataset of the NexaCorp XPath Injection Range.

Deterministic: the same RNG seed always produces byte-identical files (a test regenerates them and
compares). Every name, address, phone number and company is invented. E-mail domains use
`.example`, UK numbers use Ofcom's drama ranges (020 7946 0xxx, 0161 496 0xxx) and Toronto numbers
NANP's fictional 416-555-01xx range.

Per-reset values (passwords of the target accounts, release and recovery codes, references...)
are NEVER written here: the generator leaves an empty placeholder and the data service fills it
in memory when the validator resets the lab. Reading these files never solves a lab.

    python3 tools/generate_data.py            # write all files
    python3 tools/generate_data.py --check    # exit 1 if any file on disk differs
"""
from __future__ import annotations

import argparse
import hashlib
import random
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

SEED = 20261201
ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------------------------- sites
SITES = {
    "LDN-CW": ("London, Canary Wharf", "GB"),
    "MAN": ("Manchester, Spinningfields", "GB"),
    "TOR": ("Toronto, King Street West", "CA"),
}

# code, name, type, parent, head, cost centre, site, description
UNITS = [
    ("EXEC", "Executive Office", "division", None, "E1001", "CC-100", "LDN-CW",
     "Group leadership, strategy and board relations."),
    ("FIN", "Finance", "department", "EXEC", "E1003", "CC-200", "LDN-CW",
     "Financial planning, accounting, treasury and procurement."),
    ("BI", "Business Intelligence", "team", "FIN", "E1021", "CC-210", "LDN-CW",
     "Group reporting, dashboards and analytics."),
    ("OPS", "Operations", "department", "EXEC", "E1020", "CC-300", "MAN",
     "Managed service operations for NexaCorp customers."),
    ("SDM", "Service Delivery", "team", "OPS", "E1077", "CC-310", "MAN",
     "Service delivery management and customer service reviews."),
    ("NOC", "Network Operations Centre", "team", "OPS", "E1022", "CC-320", "MAN",
     "24x7 monitoring and incident response."),
    ("TECH", "Technology", "department", "EXEC", "E1004", "CC-400", "MAN",
     "Platforms, engineering and information security."),
    ("ENG", "Engineering", "team", "TECH", "E1023", "CC-410", "MAN",
     "Internal platforms and customer integrations."),
    ("SEC", "Information Security", "team", "TECH", "E1024", "CC-420", "LDN-CW",
     "Security operations, risk and compliance."),
    ("HR", "People", "department", "EXEC", "E1042", "CC-500", "LDN-CW",
     "Recruitment, onboarding, reward and employee relations."),
    ("SALES", "Sales and Accounts", "department", "EXEC", "E1006", "CC-600", "TOR",
     "New business and account management."),
    ("CS", "Customer Success", "team", "SALES", "E1025", "CC-610", "TOR",
     "Onboarding and adoption for managed service customers."),
    ("LEGAL", "Legal and Compliance", "department", "EXEC", "E1005", "CC-700", "LDN-CW",
     "Contracts, regulatory compliance and records management."),
    ("MKT", "Marketing", "department", "EXEC", "E1007", "CC-800", "LDN-CW",
     "Brand, campaigns and communications."),
]
UNIT = {u[0]: u for u in UNITS}

# Fixed people: id, first, last, title, department, site, manager, grade, start
FIXED = [
    ("E1001", "Victoria", "Ashdown", "Chief Executive Officer", "EXEC", "LDN-CW", None, "X1", "2014-01-06"),
    ("E1002", "Marcus", "Oyelaran", "Chief Operating Officer", "EXEC", "LDN-CW", "E1001", "X1", "2015-04-13"),
    ("E1003", "Priya", "Natarajan", "Chief Financial Officer", "FIN", "LDN-CW", "E1001", "X1", "2019-02-04"),
    ("E1004", "Daniel", "Whitcombe", "Chief Technology Officer", "TECH", "MAN", "E1001", "X1", "2016-09-05"),
    ("E1005", "Helena", "Sorensen", "General Counsel", "LEGAL", "LDN-CW", "E1001", "X2", "2018-06-11"),
    ("E1006", "Rafael", "Ortega", "Chief Commercial Officer", "SALES", "TOR", "E1001", "X1", "2017-03-20"),
    ("E1007", "Imogen", "Clarke", "Director of Marketing", "MKT", "LDN-CW", "E1006", "D2", "2020-01-13"),
    ("E1020", "Gareth", "Lloyd", "Head of Operations", "OPS", "MAN", "E1002", "D2", "2016-05-16"),
    ("E1021", "Aisling", "Murphy", "Head of Business Intelligence", "BI", "LDN-CW", "E1003", "D1", "2019-10-07"),
    ("E1022", "Kwame", "Asante", "NOC Manager", "NOC", "MAN", "E1020", "M2", "2017-08-14"),
    ("E1023", "Sophie", "Lambert", "Engineering Manager", "ENG", "MAN", "E1004", "M2", "2018-02-26"),
    ("E1024", "Ravi", "Menon", "Head of Information Security", "SEC", "LDN-CW", "E1004", "D1", "2019-06-03"),
    ("E1025", "Grace", "Okafor", "Customer Success Manager", "CS", "TOR", "E1006", "M2", "2021-04-19"),
    ("E1042", "Amelia", "Hart", "Director of People Operations", "HR", "LDN-CW", "E1002", "D2", "2016-03-14"),
    ("E1077", "Nina", "Patel", "Service Delivery Manager", "SDM", "MAN", "E1020", "M1", "2018-11-05"),
    ("E1088", "Tomas", "Brennan", "Senior Account Manager", "SALES", "LDN-CW", "E1006", "M1", "2017-07-24"),
    ("E1104", "Jordan", "Reyes", "Operations Analyst", "OPS", "MAN", "E1077", "A2", "2022-09-12"),
    ("E1120", "Leo", "Martins", "Reporting Analyst", "BI", "LDN-CW", "E1021", "A2", "2021-01-18"),
]

# Corporate Development contractors: not listed in the directory (INJ-01 target E1199).
CONTRACTORS = [
    ("E1194", "Oskar", "Brandt", "Integration Consultant"),
    ("E1195", "Mei", "Takahashi", "Due Diligence Analyst"),
    ("E1196", "Felix", "Hartmann", "Financial Modelling Contractor"),
    ("E1197", "Zara", "Haddad", "Contract Legal Counsel"),
    ("E1198", "Lucas", "Moreau", "Programme Manager"),
    ("E1199", "Tomasz", "Wierzbicki", "Integration Lead"),
]

# Leavers retained under legal hold: not listed (SO-01 target E0871).
LEAVERS = [
    ("E0863", "Bethany", "Cole", "Payroll Specialist", "FIN"),
    ("E0864", "Arjun", "Pillai", "Network Engineer", "NOC"),
    ("E0865", "Chloe", "Dubois", "Marketing Executive", "MKT"),
    ("E0866", "Owen", "Price", "Account Executive", "SALES"),
    ("E0867", "Hannah", "Weiss", "Recruitment Partner", "HR"),
    ("E0868", "Samuel", "Adeyemi", "Platform Engineer", "ENG"),
    ("E0869", "Lena", "Novak", "Compliance Analyst", "LEGAL"),
    ("E0870", "Diego", "Ramirez", "Service Desk Lead", "SDM"),
    ("E0871", "Callum", "Rhodes", "Finance Systems Lead", "FIN"),
]

PUBLISHED_ACCOUNTS = {"E1104", "E1077", "E1120"}   # password = LAB_ACCOUNT_PASSWORD (set by the service)
SEEDED_ACCOUNTS = {"E1042"}                          # password set per reset (AUTH-01 target)

FIRST = """Adam Aisha Alexei Alice Amara Ana Andre Anika Ben Bianca Caleb Camila Carlos Chen Chiara
Connor Dalia David Dev Elena Elif Emeka Emily Ethan Fatima Finn Freya Gabriel Hana Harriet Hugo
Ines Isaac Jade Jamal James Jasmine Javier Joel Julia Kai Karin Kate Kenji Laila Laura Leon Lily
Lorenzo Maeve Malik Maria Mateo Maya Mia Mohammed Nadia Naomi Nathan Niamh Noah Nora Olivia Omar
Paolo Pia Quentin Rachel Rhys Rosa Ruby Ryan Sana Sara Seren Simon Sofia Stefan Tara Theo Tobias
Uma Victor Wei Will Yara Yusuf Zoe Ahmed Beatrice Cormac Delia Esther Farah Gianni Ivy Jonah""".split()
LAST = """Abbott Achebe Aldridge Amari Bakshi Barlow Bennett Blake Bowen Castillo Chandra Chow Cooper
Costa Dalton Das Doherty Duarte Ellis Evans Farrell Fischer Fleming Foster Garcia Ghosh Gill Gordon
Gupta Hale Hayes Hughes Ibrahim Iqbal Jansen Jensen Jones Kaur Keane Khan Kowalski Larsen Leclerc
Lewis Lim Lopez Lucas Maddox Mahmood Marsh Mendes Miller Mistry Moran Nakamura Nash Nguyen Nolan
Novak Obi Oliveira Osei Palmer Park Parry Perera Quinn Rahman Reid Rossi Russo Saunders Schmidt
Shah Silva Singh Stewart Sullivan Tan Taylor Thornton Turner Vance Varga Walsh Ward Watts Webb
Wilde Wong Yates Young Zhang Ziegler""".split()

DEPT_TITLES = {
    "EXEC": ["Executive Assistant", "Chief of Staff", "Strategy Analyst"],
    "FIN": ["Financial Analyst", "Management Accountant", "Accounts Payable Officer", "Treasury Analyst",
            "Procurement Specialist", "Payroll Specialist"],
    "BI": ["BI Developer", "Data Analyst", "Reporting Analyst"],
    "OPS": ["Operations Analyst", "Operations Coordinator", "Capacity Planner"],
    "SDM": ["Service Delivery Lead", "Service Desk Analyst", "Problem Manager"],
    "NOC": ["NOC Engineer", "Senior NOC Engineer", "Incident Manager"],
    "TECH": ["Solutions Architect", "Technical Programme Manager"],
    "ENG": ["Software Engineer", "Senior Software Engineer", "Platform Engineer", "QA Engineer"],
    "SEC": ["Security Analyst", "GRC Analyst", "Security Engineer"],
    "HR": ["HR Business Partner", "Talent Acquisition Partner", "People Operations Coordinator"],
    "SALES": ["Account Manager", "Business Development Manager", "Sales Operations Analyst"],
    "CS": ["Customer Success Specialist", "Onboarding Consultant"],
    "LEGAL": ["Commercial Lawyer", "Compliance Analyst", "Records Manager"],
    "MKT": ["Marketing Manager", "Content Designer", "Communications Officer"],
}
DEPT_WEIGHTS = {"EXEC": 3, "FIN": 10, "BI": 6, "OPS": 10, "SDM": 9, "NOC": 10, "TECH": 3, "ENG": 14,
                "SEC": 6, "HR": 7, "SALES": 10, "CS": 6, "LEGAL": 5, "MKT": 6}
DEPT_SKILLS = {
    "EXEC": ["Board reporting", "Stakeholder management", "Strategic planning"],
    "FIN": ["IFRS reporting", "Forecasting", "Accounts payable", "Treasury", "SAP S/4HANA"],
    "BI": ["SQL", "Power BI", "Data modelling", "Python", "Forecasting"],
    "OPS": ["ITIL 4", "Capacity planning", "Vendor management", "Process design"],
    "SDM": ["ITIL 4", "Service reviews", "Problem management", "ServiceNow"],
    "NOC": ["Network monitoring", "Incident response", "Cisco IOS", "Linux"],
    "TECH": ["Solution architecture", "Cloud platforms", "Roadmapping"],
    "ENG": ["Python", "Java", "Kubernetes", "PostgreSQL", "Terraform", "XML integrations"],
    "SEC": ["Threat modelling", "ISO 27001", "SIEM", "Patch management"],
    "HR": ["Employment law", "Recruitment", "Workday", "Reward"],
    "SALES": ["Account planning", "Negotiation", "Salesforce", "Bid management"],
    "CS": ["Customer onboarding", "Adoption planning", "Enablement workshops"],
    "LEGAL": ["Contract law", "GDPR", "Records retention", "Litigation support"],
    "MKT": ["Copywriting", "Campaign planning", "Brand", "Events"],
    "CORPDEV": ["Due diligence", "Integration planning", "Financial modelling"],
}
GRADE_BASE = {"X1": (210000, 260000), "X2": (170000, 200000), "D2": (125000, 150000), "D1": (105000, 125000),
              "M2": (82000, 98000), "M1": (68000, 82000), "A3": (58000, 68000), "A2": (46000, 58000),
              "A1": (34000, 46000), "C1": (60000, 90000)}

REGIONS = ["UKI", "EMEA", "NA", "APAC"]
SEGMENTS = ["Standard", "Silver", "Gold", "Strategic"]
INDUSTRIES = ["Logistics", "Healthcare", "Retail", "Manufacturing", "Financial services", "Education",
              "Hospitality", "Energy", "Public sector", "Media", "Construction", "Food and drink"]
COMPANY_A = """Alder Anchor Apex Arden Ashbury Atlas Beacon Birch Bramble Brightmoor Caldera Calloway
Cobalt Copperleaf Crestline Darrow Eastgate Elmstead Fairhaven Fernhill Foxglove Granite Greystone
Harbour Hartwell Heron Highfield Ironbridge Juniper Kingsmere Lakeside Larkspur Linden Maple Meridian
Millbrook Northfield Oakridge Orchard Pemberton Pinecrest Quayside Redwood Riverside Rowan Saltmarsh
Sandstone Silverbirch Stonebridge Summit Thornbury Tidewater Valemont Westbrook Whitmore Willow""".split()
COMPANY_B = ["Logistics Ltd", "Health Group", "Retail plc", "Engineering Ltd", "Capital Partners",
             "Schools Trust", "Hotels Ltd", "Energy Ltd", "Borough Council", "Media Group", "Construction Ltd",
             "Foods Ltd"]

FIXED_CUSTOMERS = {
    "C-20402": ("Fennwick Bakeries Ltd", "Food and drink", "Standard", "UKI", "fennwick-bakeries.example", False),
    "C-20418": ("Halvorsen Maritime AS", "Logistics", "Strategic", "EMEA", "halvorsen-maritime.example", False),
    "C-20437": ("Brightwater Clinics Ltd", "Healthcare", "Gold", "UKI", "brightwater-clinics.example", False),
    "C-20555": ("Marlowe Trading Co", "Retail", "Standard", "NA", "marlowe-trading.example", True),
    "C-20602": ("Orion Freight Brokers Ltd", "Logistics", "Silver", "EMEA", "orion-freight.example", True),
}

DOC_TYPES = ["policy", "procedure", "guide", "report", "minutes", "template", "contract", "notice"]
POLICY_TITLES = [
    "Information Security Policy", "Acceptable Use Policy", "Travel and Expenses Policy", "Remote Working Policy",
    "Data Protection Policy", "Records Retention Policy", "Anti-Bribery Policy", "Whistleblowing Policy",
    "Password and Authentication Policy", "Supplier Security Policy", "Health and Safety Policy",
    "Flexible Working Policy", "Gifts and Hospitality Policy", "Clear Desk Policy", "Incident Management Policy",
    "Change Management Policy", "Business Continuity Policy", "Equal Opportunities Policy",
]
OTHER_TITLES = {
    "procedure": ["Starter and Leaver Procedure", "Major Incident Procedure", "Purchase Order Procedure",
                  "Customer Onboarding Procedure", "Backup Restore Procedure", "Access Review Procedure",
                  "Expense Claim Procedure", "Firewall Change Procedure"],
    "guide": ["Portal User Guide", "Service Desk Quick Guide", "New Starter Guide", "Brand Guidelines",
              "Reporting Toolkit Guide", "Meeting Room Booking Guide", "Customer Portal Guide"],
    "report": ["Quarterly Service Report", "Capacity Review", "Customer Satisfaction Survey Results",
               "Security Metrics Report", "Annual Report Draft", "Gender Pay Gap Report"],
    "minutes": ["Operations Leadership Minutes", "Change Advisory Board Minutes", "Health and Safety Committee Minutes",
                "Architecture Review Board Minutes"],
    "template": ["Statement of Work Template", "Service Review Template", "Risk Register Template",
                 "Project Charter Template"],
    "contract": ["Master Services Agreement", "Data Processing Agreement", "Framework Agreement",
                 "Software Licence Agreement"],
    "notice": ["Office Move Notice", "Pension Scheme Notice", "Systems Maintenance Notice"],
}


# ------------------------------------------------------------------------------------------ helpers
def ascii_slug(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(c for c in norm.lower() if c.isalnum() or c in ".-")


def sub(parent: ET.Element, tag: str, text=None, **attrs) -> ET.Element:
    el = ET.SubElement(parent, tag, {k.replace("_", "-"): str(v) for k, v in attrs.items()})
    if text is not None:
        el.text = str(text)
    return el


def serialize(root: ET.Element) -> bytes:
    ET.indent(root, space="  ")
    body = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n' + body + "\n").encode("utf-8")


def phone_for(site: str, n: int) -> str:
    if site == "TOR":
        return f"+1 416 555 01{n % 100:02d}"
    if site == "MAN":
        return f"+44 161 496 0{n % 1000:03d}"
    return f"+44 20 7946 0{n % 1000:03d}"


def random_hash(rng: random.Random) -> str:
    return hashlib.sha256(rng.getrandbits(256).to_bytes(32, "big")).hexdigest()


def date(rng: random.Random, y0: int, y1: int) -> str:
    return f"{rng.randint(y0, y1)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"


# ------------------------------------------------------------------------------------------ people
class People:
    def __init__(self, rng: random.Random):
        self.rng = rng
        self.employees: list[dict] = []
        used_names = set()
        used_emails = set()

        def email_for(first: str, last: str) -> str:
            base = f"{ascii_slug(first)}.{ascii_slug(last)}"
            cand, i = base, 2
            while cand in used_emails:
                cand, i = f"{base}{i}", i + 1
            used_emails.add(cand)
            return cand

        for (eid, first, last, title, dept, site, mgr, grade, start) in FIXED:
            used_names.add((first, last))
            self.employees.append(dict(id=eid, first=first, last=last, title=title, dept=dept, site=site,
                                       manager=mgr, grade=grade, start=start, status="active", listed="true",
                                       type="permanent", user=email_for(first, last)))
        fixed_ids = {f[0] for f in FIXED}
        depts = [d for d, w in DEPT_WEIGHTS.items() for _ in range(w)]
        for n in range(1001, 1128):
            eid = f"E{n}"
            if eid in fixed_ids:
                continue
            while True:
                first, last = rng.choice(FIRST), rng.choice(LAST)
                if (first, last) not in used_names:
                    used_names.add((first, last))
                    break
            dept = rng.choice(depts)
            unit = UNIT[dept]
            site = unit[6] if rng.random() < 0.7 else rng.choice(list(SITES))
            title = rng.choice(DEPT_TITLES[dept])
            grade = "A3" if "Senior" in title or "Lead" in title else rng.choice(["A1", "A2", "A2", "A3"])
            self.employees.append(dict(id=eid, first=first, last=last, title=title, dept=dept, site=site,
                                       manager=unit[4], grade=grade, start=date(rng, 2012, 2026),
                                       status="active", listed="true",
                                       type="permanent" if rng.random() < 0.9 else "fixed-term",
                                       user=email_for(first, last)))
        for (eid, first, last, title) in CONTRACTORS:
            self.employees.append(dict(id=eid, first=first, last=last, title=title, dept="CORPDEV", site="LDN-CW",
                                       manager="E1001", grade="C1", start=date(rng, 2026, 2026), status="active",
                                       listed="false", type="contractor", user=email_for(first, last)))
        for (eid, first, last, title, dept) in LEAVERS:
            self.employees.append(dict(id=eid, first=first, last=last, title=title, dept=dept,
                                       site=UNIT[dept][6], manager=UNIT[dept][4], grade="A3",
                                       start=date(rng, 2011, 2018), status="leaver", listed="false",
                                       type="permanent", user=email_for(first, last), left=date(rng, 2025, 2025)))
        self.by_id = {e["id"]: e for e in self.employees}
        # pre-compute random per-employee attributes so every dataset agrees
        for e in self.employees:
            n = int(e["id"][1:])
            e["display"] = f"{e['first']} {e['last']}"
            e["phone"] = phone_for(e["site"], n)
            e["ext"] = f"{4000 + n % 1000:04d}" if e["site"] != "TOR" else f"7{n % 1000:03d}"
            lo, hi = GRADE_BASE.get(e["grade"], (40000, 60000))
            e["base"] = rng.randrange(lo, hi, 500)
            e["bonus"] = {"X1": 60, "X2": 40, "D2": 25, "D1": 20, "M2": 15, "M1": 12}.get(e["grade"], 8)
            pool = DEPT_SKILLS[e["dept"]]
            e["skills"] = rng.sample(pool, k=min(3, len(pool)))
            e["rating"] = rng.choice(["Exceeds", "Meets", "Meets", "Meets", "Developing"])
            e["badge"] = f"B-7{n:04d}"
            e["clearance"] = ("board" if e["grade"] in ("X1", "X2")
                              else ("elevated" if e["dept"] in ("SEC", "FIN", "HR") else "standard"))
            e["fte"] = "1.0" if rng.random() < 0.88 else "0.8"
            e["hash"] = random_hash(rng)
            e["last_login"] = (f"2026-11-{rng.randint(2, 29):02d}T{rng.randint(7, 18):02d}:"
                               f"{rng.randint(0, 59):02d}:{rng.randint(0, 59):02d}Z")
            e["mfa"] = "enrolled" if rng.random() < 0.85 else "not-enrolled"
        assert self.by_id["E1042"]["user"] == "amelia.hart"
        assert self.by_id["E1104"]["user"] == "jordan.reyes"

    def dept_name(self, code: str) -> str:
        if code == "CORPDEV":
            return "Corporate Development"
        if code == "FAC":
            return "Facilities"
        return UNIT[code][1]

    # ---- documents
    def employee_element(self, parent: ET.Element, e: dict) -> ET.Element:
        emp = sub(parent, "employee", id=e["id"], status=e["status"], listed=e["listed"], type=e["type"])
        name = sub(emp, "name")
        sub(name, "first", e["first"])
        sub(name, "last", e["last"])
        sub(name, "display", e["display"])
        sub(emp, "title", e["title"])
        sub(emp, "department", self.dept_name(e["dept"]), ref=e["dept"])
        mgr = e["manager"]
        sub(emp, "manager", self.by_id[mgr]["display"] if mgr else "", ref=mgr or "")
        site_name, country = SITES[e["site"]]
        sub(emp, "location", site_name, site=e["site"], country=country)
        contact = sub(emp, "contact")
        sub(contact, "email", f"{e['user']}@nexacorp.example")
        sub(contact, "phone", e["phone"], type="desk")
        sub(contact, "extension", e["ext"])
        employment = sub(emp, "employment")
        sub(employment, "start-date", e["start"])
        if e.get("left"):
            sub(employment, "end-date", e["left"])
        sub(employment, "grade", e["grade"])
        sub(employment, "contract", e["type"])
        sub(employment, "fte", e["fte"])
        skills = sub(emp, "skills")
        for i, s in enumerate(e["skills"]):
            sub(skills, "skill", s, level=["expert", "advanced", "working"][i % 3])
        comp = sub(emp, "compensation", currency="CAD" if e["site"] == "TOR" else "GBP", band=e["grade"])
        sub(comp, "base", e["base"])
        sub(comp, "bonus-target", f"{e['bonus']}%")
        if e["grade"] in ("X1", "X2"):
            num = int(e["id"][1:])
            ref = "" if e["id"] == "E1003" else f"EQ-{2016 + num % 9}-{num * 7 % 9000 + 1000}"
            sub(comp, "equity", grant_ref=ref, vesting="4y-1y-cliff")
        hr = sub(emp, "hr-record", confidential="true")
        if e["status"] == "leaver":
            hr.set("legal-hold", "true")
        sub(hr, "rating", e["rating"], cycle="2026")
        sub(hr, "notes", "Retained under legal hold (matter LH-2026-03)." if e["status"] == "leaver"
            else "No open employee relations cases.")
        sub(emp, "access", badge=e["badge"], clearance=e["clearance"], provisioning_code="")
        return emp

    def directory(self, *, accounts: bool = False, onboarding: bool = False, saved: bool = False) -> ET.Element:
        root = ET.Element("directory", {"source": "hris-export", "exported": "2026-11-30T02:00:00Z", "schema": "4.2"})
        for e in self.employees:
            self.employee_element(root, e)
        if accounts:
            acc = sub(root, "accounts")
            for e in self.employees:
                a = sub(acc, "account", id="U" + e["id"][1:],
                        status="disabled" if e["status"] == "leaver" else "active")
                sub(a, "username", e["user"])
        if saved:
            ss = sub(root, "saved-searches")
            for sid, owner, name, dept, kw in [
                ("SS-0001", "U1104", "Finance team", "FIN", ""),
                ("SS-0002", "U1104", "Manchester NOC", "NOC", ""),
                ("SS-0003", "U1077", "Service desk", "SDM", ""),
                ("SS-0004", "U1120", "BI colleagues", "BI", ""),
            ]:
                s = sub(ss, "search", id=sid, owner=owner, created="2026-10-02T09:15:00Z")
                sub(s, "name", name)
                sub(s, "department", dept)
                sub(s, "keyword", kw)
        if onboarding:
            ob = sub(root, "onboarding")
            for rid, user, display, title, dept, mgr, status, start in [
                ("ONB-0406", "r.tanaka", "Rina Tanaka", "Service Desk Analyst", "SDM", "E1077", "activated", "2026-10-05"),
                ("ONB-0407", "m.osei", "Michael Osei", "NOC Engineer", "NOC", "E1022", "activated", "2026-10-19"),
                ("ONB-0408", "s.ferreira", "Sofia Ferreira", "Data Analyst", "BI", "E1021", "activated", "2026-11-02"),
                ("ONB-0409", "k.nyambura", "Kendi Nyambura", "Security Analyst", "SEC", "E1024", "pending", "2026-12-14"),
                ("ONB-0410", "p.oconnell", "Patrick OConnell", "Account Manager", "SALES", "E1006", "pending", "2027-01-04"),
                ("ONB-0411", "a.varga", "Anna Varga", "QA Engineer", "ENG", "E1023", "pending", "2027-01-11"),
                ("ONB-0412", "d.kowalczyk", "Dawid Kowalczyk", "Service Delivery Lead (contract)", "SDM", "E1077",
                 "approved", "2026-12-07"),
            ]:
                r = sub(ob, "request", id=rid, status=status, manager=mgr, start=start, department=dept)
                sub(r, "username", user)
                sub(r, "display", display)
                sub(r, "title", title)
                sub(r, "temporary-password", "")
        return root

    def identity(self) -> ET.Element:
        root = ET.Element("identity", {"source": "nexacorp-sso", "exported": "2026-11-30T02:00:00Z"})
        accounts = sub(root, "accounts")
        for e in self.employees:
            uid = "U" + e["id"][1:]
            attrs = dict(id=uid, employee=e["id"], status="disabled" if e["status"] == "leaver" else "active",
                         mfa=e["mfa"])
            if e["id"] in PUBLISHED_ACCOUNTS:
                attrs["published"] = "true"
            a = sub(accounts, "account", **attrs)
            sub(a, "username", e["user"])
            sub(a, "display", e["display"])
            h = "" if e["id"] in PUBLISHED_ACCOUNTS | SEEDED_ACCOUNTS else e["hash"]
            sub(a, "password-hash", h, alg="sha256")
            roles = sub(a, "roles")
            for r in self.roles_for(e):
                sub(roles, "role", ref=r)
            sub(a, "last-login", e["last_login"])
        for uid, user, disp, h in [("U9001", "svc.backup", "Backup service", "1"),
                                   ("U9002", "svc.hris-sync", "HRIS synchronisation", "2"),
                                   ("U9003", "svc.reporting", "Reporting service", "3")]:
            a = sub(accounts, "account", id=uid, employee="", status="active", mfa="not-applicable")
            sub(a, "username", user)
            sub(a, "display", disp)
            sub(a, "password-hash", hashlib.sha256(f"nexacorp-service-{h}-unpublished".encode()).hexdigest(), alg="sha256")
            roles = sub(a, "roles")
            sub(roles, "role", ref="service")
            sub(a, "last-login", "2026-11-30T02:00:00Z")
        roles = sub(root, "roles")
        for rid, name, perms in ROLES:
            r = sub(roles, "role", id=rid)
            sub(r, "name", name)
            for p in perms:
                sub(r, "permission", p)
        return root

    def roles_for(self, e: dict) -> list[str]:
        roles = ["employee"]
        heads = {u[4] for u in UNITS}
        if e["id"] in heads or e["grade"] in ("M1", "M2", "D1", "D2", "X1", "X2"):
            roles.append("manager")
        if e["grade"] in ("X1", "X2"):
            roles.append("executive")
        if e["dept"] == "HR" and e["grade"] in ("D1", "D2"):
            roles += ["hr-director", "audit-viewer"]
        if e["dept"] in ("BI", "FIN", "SALES", "CS"):
            roles.append("crm-read")
        if e["dept"] == "BI":
            roles += ["analytics", "report-author"]
        if e["dept"] == "LEGAL":
            roles.append("records-manager")
        if e["dept"] == "SEC" and e["grade"] in ("D1", "M2"):
            roles += ["it-admin", "audit-viewer"]
        return roles

    def organization(self, *, governance: bool) -> ET.Element:
        root = ET.Element("organization", {"name": "NexaCorp Group plc", "updated": "2026-11-28"})
        nodes: dict[str, ET.Element] = {}
        counts: dict[str, int] = {}
        for e in self.employees:
            if e["status"] == "active" and e["listed"] == "true":
                counts[e["dept"]] = counts.get(e["dept"], 0) + 1
        for code, name, typ, parent, head, cc, site, desc in UNITS:
            holder = root if parent is None else nodes[parent]
            u = sub(holder, "unit", code=code, type=typ)
            sub(u, "name", name)
            sub(u, "head", self.by_id[head]["display"], ref=head)
            sub(u, "cost-centre", cc)
            sub(u, "site", SITES[site][0], ref=site)
            sub(u, "headcount", counts.get(code, 0))
            sub(u, "description", desc)
            nodes[code] = u
        if governance:
            gov = sub(root, "governance")
            gov.append(ET.Comment(" migrated from the board portal 2025-11 "))
            strat = sub(gov, "board-committee", name="Strategy", chair="E1001")
            ini = sub(strat, "initiative", ref="SI-07", status="confidential", opened="2026-09-14")
            sub(ini, "designation", scheme="board", label="")
            brief = sub(ini, "brief")
            sub(brief, "title", "Strategy Committee briefing: proposed acquisition and integration")
            sub(brief, "summary", "Board-only briefing on the proposed acquisition of a regional managed "
                "services provider, integration sequencing and the communication plan for staff and customers.")
            for item in ["Valuation range and financing (treasury facility headroom)",
                         "Integration lead and Corporate Development staffing",
                         "Customer communication plan for Strategic accounts",
                         "Day-one organisation chart and reporting lines"]:
                sub(brief, "item", item)
            audit = sub(gov, "board-committee", name="Audit and Risk", chair="E1005")
            ini2 = sub(audit, "initiative", ref="SI-04", status="closed", opened="2025-03-02")
            sub(ini2, "designation", scheme="board", label="ATLAS-22")
            brief2 = sub(ini2, "brief")
            sub(brief2, "title", "Audit and Risk briefing: records retention review")
            sub(brief2, "summary", "Closed review of records retention and legal hold procedures.")
        return root


ROLES = [
    ("employee", "Employee", ["portal.use", "people.read", "documents.read"]),
    ("manager", "Line manager", ["people.read.team", "onboarding.create"]),
    ("executive", "Executive", ["projects.read.restricted", "documents.read.restricted"]),
    ("hr-director", "HR director", ["people.read.confidential", "onboarding.approve"]),
    ("crm-read", "CRM reader", ["customers.read"]),
    ("analytics", "Analytics", ["analytics.read"]),
    ("report-author", "Report author", ["reports.create", "reports.run"]),
    ("records-manager", "Records manager", ["documents.archives"]),
    ("audit-viewer", "Audit viewer", ["audit.read"]),
    ("it-admin", "IT administrator", ["users.read", "roles.read"]),
    ("service", "Service account", ["api.batch"]),
]


# ------------------------------------------------------------------------------------------ CRM
class Crm:
    def __init__(self, rng: random.Random, people: People):
        self.rng = rng
        self.people = people
        managers = [e for e in people.employees
                    if e["dept"] in ("SALES", "CS") and e["status"] == "active" and e["listed"] == "true"]
        fixed_nums = {int(c[2:]) for c in FIXED_CUSTOMERS}
        pool = sorted(set(rng.sample(range(20401, 20640), 80)) - fixed_nums)
        ids = sorted({f"C-{n}" for n in pool[:59]} | set(FIXED_CUSTOMERS))
        assert len(ids) == 64, len(ids)
        used = set()
        self.customers: list[dict] = []
        for cid in ids:
            if cid in FIXED_CUSTOMERS:
                name, industry, segment, region, domain, watch = FIXED_CUSTOMERS[cid]
            else:
                while True:
                    a = rng.choice(COMPANY_A)
                    bi = rng.randrange(len(COMPANY_B))
                    name = f"{a} {COMPANY_B[bi]}"
                    if name not in used:
                        break
                industry = INDUSTRIES[bi]
                segment = rng.choices(SEGMENTS, weights=[5, 4, 3, 1])[0]
                region = rng.choice(REGIONS)
                domain = ascii_slug(a) + "-" + ascii_slug(COMPANY_B[bi].split()[0]) + ".example"
                watch = False
            used.add(name)
            am = people.by_id["E1088"] if cid == "C-20418" else rng.choice(managers)
            value = {"Standard": (18000, 60000), "Silver": (60000, 140000), "Gold": (140000, 300000),
                     "Strategic": (300000, 650000)}[segment]
            contacts = []
            for i in range(rng.randint(2, 3)):
                f, l = rng.choice(FIRST), rng.choice(LAST)
                if i == 0 and cid == "C-20418":
                    f, l = "Ingrid", "Solberg"
                if i == 0 and cid == "C-20437":
                    f, l = "Eleanor", "Marsh"
                if i == 0 and cid == "C-20402":
                    f, l = "Sam", "Fennwick"
                contacts.append(dict(name=f"{f} {l}", email=f"{ascii_slug(f)}.{ascii_slug(l)}@{domain}",
                                     title=rng.choice(["Finance Director", "IT Manager", "Operations Director",
                                                       "Procurement Lead", "Head of IT", "Office Manager"]),
                                     phone=(f"+44 20 7946 0{rng.randint(100, 999)}" if region in ("UKI", "EMEA")
                                            else f"+1 416 555 01{rng.randint(0, 99):02d}")))
            self.customers.append(dict(
                id=cid, name=name, industry=industry, segment=segment, region=region, domain=domain, watch=watch,
                am=am, value=rng.randrange(value[0], value[1], 500), credit=rng.randrange(25000, 300000, 5000),
                currency={"UKI": "GBP", "EMEA": "EUR", "NA": "CAD", "APAC": "USD"}[region],
                terms=rng.choice(["NET30", "NET30", "NET45", "NET60"]), since=date(rng, 2015, 2025),
                status="active" if (rng.random() < 0.94 or cid in FIXED_CUSTOMERS) else "dormant", contacts=contacts,
                city=rng.choice({"UKI": ["London", "Leeds", "Bristol", "Glasgow", "Belfast"],
                                 "EMEA": ["Oslo", "Rotterdam", "Hamburg", "Lyon", "Gothenburg"],
                                 "NA": ["Toronto", "Chicago", "Boston", "Montreal"],
                                 "APAC": ["Singapore", "Sydney", "Auckland"]}[region]),
            ))
        self.by_id = {c["id"]: c for c in self.customers}
        for c in self.customers:
            c["invoices"] = []
            for _ in range(rng.randint(3, 6)):
                amount = round(c["value"] / 12 * rng.uniform(0.8, 1.2), 2)
                issued = f"2026-{rng.randint(1, 11):02d}-{rng.randint(1, 28):02d}"
                c["invoices"].append(dict(number=f"INV-26-{rng.randint(1000, 9999)}", issued=issued,
                                          amount=f"{amount:.2f}",
                                          status=rng.choice(["paid", "paid", "paid", "open", "overdue"])))
            c["invoices"].sort(key=lambda i: i["issued"])
        # portal accounts: Fennwick first, Halvorsen 7th in document order
        small = sorted(rng.sample(range(10024, 10442), 5))
        large = sorted(set(rng.sample(range(10443, 10999), 40)) - {10587})[:32]
        numbers = sorted([10023] + small + [10442, 10587] + large)
        assert numbers.index(10442) == 6 and len(numbers) == 40
        others = [c for c in self.customers if c["id"] not in ("C-20402", "C-20418", "C-20437")]
        rng.shuffle(others)
        self.accounts: list[dict] = []
        for num in numbers:
            cust = {10023: self.by_id["C-20402"], 10442: self.by_id["C-20418"],
                    10587: self.by_id["C-20437"]}.get(num) or others.pop()
            self.accounts.append(dict(id=f"PA-{num - 10000:04d}", number=f"CA-{num}", cust=cust,
                                      email=f"accounts@{cust['domain']}", contact=cust["contacts"][0]["email"],
                                      hash=random_hash(rng),
                                      status=("locked" if rng.random() < 0.05 and num not in (10023, 10442, 10587)
                                              else "active")))
        # projects
        self.projects = []
        names = ["Service Desk Modernisation", "NOC Tooling Refresh", "Customer Portal 3.0", "Data Centre Exit",
                 "SD-WAN Rollout", "ISO 27001 Recertification", "Finance Systems Upgrade", "HRIS Migration",
                 "Self-Service Analytics", "Zero Trust Access", "Contact Centre Telephony", "Backup Platform Renewal",
                 "Field Engineer App", "Billing Automation", "Supplier Risk Review", "Green Office Programme",
                 "Managed SOC Launch", "Endpoint Fleet Refresh", "Knowledge Base Revamp", "Capacity Forecasting",
                 "Customer Health Scoring", "Contract Lifecycle Management", "Toronto Office Fit-out",
                 "Manchester Engineering Hub", "Incident Postmortem Tooling", "API Gateway Consolidation",
                 "Payroll Outsourcing Review", "Brand Refresh", "Graduate Programme 2027", "Disaster Recovery Test",
                 "Asset Register Cleanse", "Mobile Device Management", "Customer Onboarding Automation",
                 "Records Digitisation", "Partner Portal", "Network Monitoring Upgrade", "Sustainability Reporting",
                 "Cloud Cost Optimisation", "Learning Platform", "Procurement Portal", "Major Incident Drills",
                 "Quarterly Business Reviews", "Service Catalogue Redesign", "Identity Governance",
                 "Warehouse Wi-Fi Programme"]
        restricted = {
            "PRJ-2026-031": ("Project Halcyon", "active", "Confidential acquisition and integration programme."),
            "PRJ-2025-019": ("Project Ember", "closed", "Confidential review of a potential divestment."),
            "PRJ-2027-004": ("Project Northstar", "planned", "Confidential programme for a second acquisition."),
        }
        execs = ["E1001", "E1002", "E1003", "E1004", "E1006"]
        pms = [e["id"] for e in people.employees if e["grade"] in ("M1", "M2", "A3") and e["listed"] == "true"]
        seq = {2025: 1, 2026: 1, 2027: 1}
        for i, nm in enumerate(names):
            year = [2025, 2026, 2026, 2027][i % 4]
            while True:
                pid = f"PRJ-{year}-{seq[year]:03d}"
                seq[year] += rng.randint(1, 3)
                if pid not in restricted:
                    break
            status = {2025: "closed", 2026: rng.choice(["active", "active", "planned"]), 2027: "planned"}[year]
            cust = rng.choice(self.customers) if rng.random() < 0.4 else None
            budget = rng.randrange(40000, 900000, 5000)
            spent_ratio = {"closed": rng.uniform(0.85, 1.05), "active": rng.uniform(0.2, 0.8), "planned": 0}[status]
            self.projects.append(dict(id=pid, name=nm, year=year, status=status, cls="internal",
                                      sponsor=rng.choice(execs), manager=rng.choice(pms), customer=cust,
                                      budget=budget, spent=int(budget * spent_ratio),
                                      progress={"closed": 100, "active": rng.randint(15, 85), "planned": 0}[status],
                                      desc=f"{nm} for NexaCorp Group plc."))
        for pid, (nm, status, desc) in restricted.items():
            self.projects.append(dict(id=pid, name=nm, year=int(pid[4:8]), status=status, cls="restricted",
                                      sponsor="E1001", manager="E1198" if pid == "PRJ-2026-031" else "E1002",
                                      customer=None, budget=rng.randrange(1500000, 4000000, 50000), spent=0,
                                      progress={"active": 35, "closed": 100, "planned": 0}[status], desc=desc))
        self.projects.sort(key=lambda p: p["id"])
        self.tickets = []
        subjects = ["VPN drops every afternoon", "Invoice query", "New starter laptop", "Monthly service report missing",
                    "Firewall rule change", "Backup job failed", "Printer offline at reception",
                    "Password reset for site manager", "Request for additional licences", "Slow response from ERP",
                    "Email delivery delays", "Wi-Fi coverage in warehouse"]
        agents = [e for e in people.employees if e["dept"] == "SDM" and e["listed"] == "true"]
        for n in range(1, 91):
            c = rng.choice(self.customers)
            self.tickets.append(dict(
                id=f"TCK-{24000 + n}", customer=c,
                status=rng.choice(["open", "open", "pending", "resolved", "resolved", "closed"]),
                priority=rng.choice(["P1", "P2", "P3", "P3", "P4"]),
                created=(f"2026-{rng.randint(8, 11):02d}-{rng.randint(1, 28):02d}T{rng.randint(7, 18):02d}:"
                         f"{rng.randint(0, 59):02d}:00Z"),
                subject=rng.choice(subjects), assignee=rng.choice(agents)["display"]))

    def customer_element(self, parent: ET.Element, c: dict) -> ET.Element:
        el = sub(parent, "customer", id=c["id"], segment=c["segment"], region=c["region"], status=c["status"],
                 watchlist="true" if c["watch"] else "false")
        sub(el, "name", c["name"])
        sub(el, "industry", c["industry"])
        sub(el, "account-manager", c["am"]["display"], ref=c["am"]["id"])
        sub(el, "website", "https://www." + c["domain"])
        sub(el, "address", c["city"])
        sub(el, "since", c["since"])
        contacts = sub(el, "contacts")
        for i, ct in enumerate(c["contacts"]):
            x = sub(contacts, "contact", primary="true" if i == 0 else "false")
            sub(x, "name", ct["name"])
            sub(x, "title", ct["title"])
            sub(x, "email", ct["email"])
            sub(x, "phone", ct["phone"])
        billing = sub(el, "billing", currency=c["currency"])
        sub(billing, "terms", c["terms"])
        sub(billing, "annual-value", c["value"])
        sub(billing, "credit-limit", c["credit"])
        inv = sub(billing, "invoices")
        for i in c["invoices"]:
            sub(inv, "invoice", number=i["number"], issued=i["issued"], amount=i["amount"], status=i["status"])
        if c["watch"]:
            sub(el, "credit", "Payment behaviour under review by Finance. Do not extend credit.",
                status="under-review", case=f"CR-2026-{int(c['id'][2:]) % 97 + 10:03d}")
        return el

    def portal_accounts(self, parent: ET.Element, seeded: set) -> None:
        pa = sub(parent, "portal-accounts")
        for a in self.accounts:
            el = sub(pa, "account", id=a["id"], status=a["status"])
            if a["number"] == "CA-10023":
                el.set("published", "true")
            sub(el, "number", a["number"])
            sub(el, "company", a["cust"]["name"], ref=a["cust"]["id"])
            sub(el, "email", a["email"])
            sub(el, "contact-email", a["contact"])
            h = "" if (a["number"] == "CA-10023" or a["id"] in seeded) else a["hash"]
            sub(el, "password-hash", h, alg="sha256")
            sub(el, "recovery", code="", requested="", expires="")

    def portfolio(self, parent: ET.Element) -> None:
        pf = sub(parent, "portfolio")
        for p in self.projects:
            el = sub(pf, "project", id=p["id"], fiscal_year=p["year"], status=p["status"], classification=p["cls"])
            sub(el, "name", p["name"])
            sub(el, "description", p["desc"])
            sub(el, "sponsor", self.people.by_id[p["sponsor"]]["display"], ref=p["sponsor"])
            sub(el, "manager", self.people.by_id[p["manager"]]["display"], ref=p["manager"])
            if p["customer"]:
                sub(el, "customer", p["customer"]["name"], ref=p["customer"]["id"])
            sub(el, "budget", p["budget"], currency="GBP")
            sub(el, "spent", p["spent"], currency="GBP")
            sub(el, "progress", p["progress"])

    def finance(self, parent: ET.Element) -> None:
        fin = sub(parent, "finance")
        tr = sub(fin, "treasury")
        sub(tr, "facility", lender="Northgate Commercial Bank", reference="", limit="15000000", currency="GBP",
            margin="2.15", maturity="2029-06-30")
        sub(tr, "cash-position", "8420000", currency="GBP", date="2026-11-27")
        integ = sub(parent, "integrations")
        pay = sub(integ, "payments", provider="Paylane")
        sub(pay, "settlement", account_ref="", currency="GBP", schedule="daily")
        sub(integ, "erp", vendor="Ledgerline", endpoint="erp.nexacorp.example", sync="hourly")

    def reporting(self, parent: ET.Element) -> None:
        rep = sub(parent, "reporting")
        defs = sub(rep, "definitions")
        runs = sub(rep, "runs")
        for did, owner, name, region, segment in [("RPT-001", "U1021", "EMEA strategic accounts", "EMEA", "Strategic"),
                                                  ("RPT-002", "U1120", "UK and Ireland gold accounts", "UKI", "Gold"),
                                                  ("RPT-003", "U1021", "North America silver accounts", "NA", "Silver")]:
            d = sub(defs, "definition", id=did, owner=owner, created="2026-09-14T10:00:00Z")
            sub(d, "name", name)
            sub(d, "dataset", "customers")
            sub(d, "region", region)
            sub(d, "segment", segment)
            cols = sub(d, "columns")
            for col in ["name", "region", "segment", "account-manager", "annual-value"]:
                sub(cols, "column", col)
            run = sub(runs, "run", id=f"RUN-{did[4:]}1", definition=did, owner=owner, status="complete",
                      mode="baseline", trigger="scheduled", queued="2026-11-28T06:00:00Z",
                      executed="2026-11-28T06:00:04Z")
            for c in self.customers:
                if c["region"] == region and c["segment"] == segment and not c["watch"]:
                    row = sub(run, "row", customer=c["id"])
                    sub(row, "cell", c["name"], name="name")
                    sub(row, "cell", c["region"], name="region")
                    sub(row, "cell", c["segment"], name="segment")
                    sub(row, "cell", c["am"]["display"], name="account-manager")
                    sub(row, "cell", c["value"], name="annual-value")

    def support(self, parent: ET.Element) -> None:
        sup = sub(parent, "support")
        for t in self.tickets:
            c = t["customer"]
            el = sub(sup, "ticket", id=t["id"], customer=c["id"], status=t["status"], priority=t["priority"],
                     created=t["created"])
            sub(el, "subject", t["subject"])
            sub(el, "assignee", t["assignee"])
            sub(el, "message", f"Hello, {c['contacts'][0]['name'].split()[0]} here from {c['name']}. "
                "Could you take a look please?", author="customer", time=t["created"])
            sub(el, "message", "Thanks for raising this. An engineer is looking into it and will update you shortly.",
                author="nexacorp", time=t["created"])

    def document(self, *, customers=True, portal=False, seeded_accounts=frozenset(), portfolio=True,
                 finance=True, reporting=True, support=False) -> ET.Element:
        root = ET.Element("crm", {"tenant": "NexaCorp Group plc", "exported": "2026-11-30T02:00:00Z", "schema": "7.1"})
        if customers:
            cs = sub(root, "customers")
            for c in self.customers:
                self.customer_element(cs, c)
        if portal:
            self.portal_accounts(root, set(seeded_accounts))
        if portfolio:
            self.portfolio(root)
        if finance:
            self.finance(root)
        if reporting:
            self.reporting(root)
        if support:
            self.support(root)
        return root


# ------------------------------------------------------------------------------------------ intranet
class Intranet:
    def __init__(self, rng: random.Random, people: People):
        self.rng = rng
        self.people = people
        self.docs: list[dict] = []
        owners = [e for e in people.employees
                  if e["listed"] == "true" and e["grade"] in ("M1", "M2", "D1", "D2", "X1", "X2")]
        used = set()
        seq = {2024: 1, 2025: 1, 2026: 1}
        fixed = {
            "DOC-2026-0187": dict(title="Board pack: Project Halcyon, December session", type="board-pack",
                                  cls="restricted", owner="E1001", dept="EXEC",
                                  keywords="board acquisition halcyon december", version=2, updated="2026-11-27",
                                  summary="Valuation, financing and integration plan for the proposed acquisition."),
            "DOC-2026-0203": dict(title="Legal hold notice: Orion Freight dispute", type="notice", cls="restricted",
                                  owner="E1005", dept="LEGAL", keywords="legal hold orion dispute preservation",
                                  version=1, updated="2026-11-12",
                                  summary="Preservation notice for records relating to the Orion Freight Brokers dispute."),
        }
        for n in range(178):
            year = rng.choice([2024, 2025, 2026, 2026])
            while True:
                did = f"DOC-{year}-{seq[year]:04d}"
                seq[year] += rng.randint(1, 4)
                if did not in fixed:
                    break
            typ = rng.choices(["policy"] + DOC_TYPES[1:], weights=[6, 4, 3, 3, 3, 2, 2, 1])[0]
            title = rng.choice(POLICY_TITLES) if typ == "policy" else rng.choice(OTHER_TITLES[typ])
            if title in used:
                title = f"{title} ({year})"
            if title in used:
                title = f"{title} rev {n}"
            used.add(title)
            owner = rng.choice(owners)
            cls = rng.choices(["public", "internal", "confidential", "restricted"], weights=[20, 105, 30, 10])[0]
            words = [w.lower() for w in title.replace("(", "").replace(")", "").split() if len(w) > 3]
            updated = date(rng, year, year) if year < 2026 else f"2026-{rng.randint(1, 11):02d}-{rng.randint(1, 28):02d}"
            self.docs.append(dict(id=did, title=title, type=typ, cls=cls, owner=owner["id"], dept=owner["dept"],
                                  keywords=" ".join(words + [typ]), version=rng.randint(1, 6), updated=updated,
                                  summary=f"{title} for NexaCorp Group plc staff. Owned by "
                                          f"{self.people.dept_name(owner['dept'])}.",
                                  status=rng.choice(["published", "published", "published", "draft"])))
        for did, d in fixed.items():
            self.docs.append(dict(id=did, status="published", **d))
        # exactly 12 restricted documents (the two fixed ones included)
        restricted = [d for d in self.docs if d["cls"] == "restricted" and d["id"] not in fixed]
        for d in restricted[10:]:
            d["cls"] = "confidential"
        for d in self.docs:
            if sum(1 for x in self.docs if x["cls"] == "restricted") >= 12:
                break
            if d["cls"] == "internal" and d["type"] in ("report", "minutes", "contract"):
                d["cls"] = "restricted"
        self.docs.sort(key=lambda d: d["id"])
        self.archive_items = {}
        for aid in ("LH-2025-02", "LH-2026-01", "LH-2026-03"):
            pool = [x for x in self.docs if x["type"] in ("contract", "minutes", "report", "notice")]
            self.archive_items[aid] = rng.sample(pool, 4)

    def registry(self) -> ET.Element:
        root = ET.Element("registry", {"system": "NexaCorp Document Registry", "exported": "2026-11-30T02:00:00Z"})
        for d in self.docs:
            el = sub(root, "document", id=d["id"], classification=d["cls"])
            sub(el, "title", d["title"])
            sub(el, "type", d["type"])
            sub(el, "version", d["version"])
            sub(el, "owner", self.people.by_id[d["owner"]]["display"], ref=d["owner"])
            sub(el, "department", d["dept"])
            sub(el, "status", d["status"])
            sub(el, "keywords", d["keywords"])
            sub(el, "summary", d["summary"])
            sub(el, "updated", d["updated"])
            if d["cls"] == "restricted":
                sub(el, "release", code="", attempts="0")
        arch = sub(root, "archives")
        for aid, matter, created in [("LH-2025-02", "Former supplier contract dispute", "2025-05-19"),
                                     ("LH-2026-01", "Employment tribunal claim 2026/014", "2026-02-03"),
                                     ("LH-2026-03", "Orion Freight dispute", "2026-11-12")]:
            a = sub(arch, "archive", id=aid, matter=matter, custodian="LEGAL", created=created, passphrase="")
            for d in self.archive_items[aid]:
                sub(a, "item", d["title"], doc=d["id"])
        return root

    def intranet(self) -> ET.Element:
        root = ET.Element("intranet", {"site": "NexaCorp Intranet", "exported": "2026-11-30T02:00:00Z"})
        deps = sub(root, "departments")
        pages = [(u[0], u[1], u[4], u[5], u[6], u[7], "true") for u in UNITS]
        pages.append(("FAC", "Facilities", "E1002", "CC-900", "LDN-CW",
                      "Offices, health and safety, travel and meeting rooms.", "true"))
        pages.append(("CORPDEV", "Corporate Development", "E1001", "CC-150", "LDN-CW",
                      "Acquisitions, partnerships and integration programmes.", "false"))
        for code, name, head, cc, site, mission, published in pages:
            d = sub(deps, "department", code=code, published=published)
            sub(d, "name", name)
            sub(d, "head", self.people.by_id[head]["display"], ref=head, title=self.people.by_id[head]["title"])
            sub(d, "cost-centre", cc)
            sub(d, "location", SITES[site][0])
            sub(d, "mission", mission)
            members = sub(d, "members")
            for e in self.people.employees:
                if e["dept"] == code and e["status"] == "active":
                    sub(members, "member", e["display"], ref=e["id"], title=e["title"])
            page = sub(d, "page")
            if code == "CORPDEV":
                for para in ["Corporate Development leads NexaCorp's acquisition and partnership programmes.",
                             "Project Halcyon: integration planning workstreams report to the Strategy Committee. "
                             "Contractor access is managed by the programme office; team members are not listed "
                             "in the staff directory.",
                             "Deal room access is by invitation from the Chief Executive's office."]:
                    sub(page, "p", para)
            else:
                sub(page, "p", f"Welcome to the {name} page. {mission}")
                sub(page, "p", f"Contact the {name} team through the IT Service Desk or extension 4000.")
        ann = sub(root, "announcements")
        items = [("Office closure for the holiday period", "FAC", "The London, Manchester and Toronto offices close from 24 December."),
                 ("New expense tool goes live", "FIN", "Expense claims move to the new tool on 1 December."),
                 ("Information Security awareness month", "SEC", "Complete the annual phishing module by 15 December."),
                 ("Welcome to our new starters", "HR", "Please welcome the colleagues who joined in November."),
                 ("Customer Portal 3.0 pilot", "ENG", "Pilot customers will see the new portal from January."),
                 ("Quarterly town hall", "EXEC", "Join Victoria Ashdown for the Q4 town hall on 11 December."),
                 ("NOC rota changes", "NOC", "The overnight rota changes to a four-on four-off pattern."),
                 ("Updated travel policy", "LEGAL", "The Travel and Expenses Policy has been updated."),
                 ("Manchester engineering hub", "TECH", "The new engineering space on floor 6 opens in February."),
                 ("Customer satisfaction results", "CS", "Customer satisfaction rose to 4.6 out of 5 this quarter."),
                 ("Brand refresh preview", "MKT", "See the new templates on the Brand Guidelines page."),
                 ("Payroll date change", "FIN", "December salaries will be paid on 19 December."),
                 ("Service desk hours over the holidays", "SDM", "The service desk stays open 24x7, with reduced staffing."),
                 ("Wellbeing week", "HR", "Sessions on sleep, nutrition and movement all week."),
                 ("Records retention review", "LEGAL", "Department records owners: please review retention schedules."),
                 ("Pension scheme update", "HR", "The pension scheme notice has been published."),
                 ("Cyber Essentials Plus renewed", "SEC", "We renewed Cyber Essentials Plus in November."),
                 ("New meeting room booking system", "FAC", "Rooms are now booked through the portal calendar."),
                 ("Volunteering days", "HR", "Every colleague can take two volunteering days a year."),
                 ("Q3 results", "FIN", "Revenue grew 11% year on year."),
                 ("Toronto office fit-out complete", "FAC", "The Toronto office has reopened on King Street West."),
                 ("Graduate programme 2027", "HR", "Applications for the 2027 graduate programme are open."),
                 ("Major incident drill", "OPS", "A major incident drill takes place on 9 December."),
                 ("Partner portal launch", "SALES", "Partners can now register deals in the partner portal.")]
        for i, (title, dept, body) in enumerate(items):
            a = sub(ann, "announcement", id=f"ANN-2026-{i + 1:03d}",
                    date=f"2026-{11 - i // 8:02d}-{28 - (i % 8) * 3:02d}", department=dept)
            sub(a, "title", title)
            sub(a, "body", body)
        return root


# ------------------------------------------------------------------------------------------ audit
def audit_log(rng: random.Random, people: People, actions: list[str], n: int) -> ET.Element:
    root = ET.Element("audit-log", {"retention": "400d"})
    actors = [e for e in people.employees if e["status"] == "active" and e["listed"] == "true"]
    events = []
    for _ in range(n):
        e = rng.choice(actors)
        events.append((f"2026-{rng.randint(10, 11):02d}-{rng.randint(1, 28):02d}T{rng.randint(6, 20):02d}:"
                       f"{rng.randint(0, 59):02d}:{rng.randint(0, 59):02d}Z",
                       "U" + e["id"][1:], rng.choice(actions),
                       f"10.{rng.choice([20, 30, 40])}.{rng.randint(1, 9)}.{rng.randint(10, 250)}"))
    events.sort()
    for i, (t, actor, action, ip) in enumerate(events, start=1):
        sub(root, "event", seq=i, time=t, actor=actor, action=action, ip=ip)
    return root


# ------------------------------------------------------------------------------------------ main
def build() -> dict:
    rng = random.Random(SEED)
    people = People(rng)
    crm = Crm(rng, people)
    intra = Intranet(rng, people)
    out: dict = {}
    # baselines (pages that are not labs)
    out["services/people/data/baseline/directory.xml"] = people.directory(onboarding=True)
    out["services/people/data/baseline/identity.xml"] = people.identity()
    out["services/people/data/baseline/organization.xml"] = people.organization(governance=False)
    out["services/people/data/baseline/audit-log.xml"] = audit_log(
        rng, people, ["signin.success", "directory.search", "profile.view", "signin.failure"], 200)
    out["services/crm/data/baseline/crm.xml"] = crm.document(portal=True, support=True)
    out["services/crm/data/baseline/audit-log.xml"] = audit_log(
        rng, people, ["customer.view", "report.run", "project.view", "analytics.view"], 200)
    out["services/intranet/data/baseline/intranet.xml"] = intra.intranet()
    out["services/intranet/data/baseline/registry.xml"] = intra.registry()
    out["services/intranet/data/baseline/audit-log.xml"] = audit_log(
        rng, people, ["document.view", "document.search", "department.view", "announcement.view"], 200)

    def lab(lab_id: str, name: str) -> str:
        return f"labs/{lab_id}/data/{name}"

    # lab datasets (labs/<lab-id>/data/)
    out[lab("auth-employee-signin", "identity.xml")] = people.identity()
    out[lab("basic-employee-directory", "directory.xml")] = people.directory()
    out[lab("extract-profile-sections", "directory.xml")] = people.directory()
    out[lab("blind-username-availability", "directory.xml")] = people.directory(accounts=True, onboarding=True)
    out[lab("xpath1-org-chart-traversal", "organization.xml")] = people.organization(governance=True)
    out[lab("second-order-saved-searches", "directory.xml")] = people.directory(saved=True)
    out[lab("api-employee-lookup", "directory.xml")] = people.directory()
    out[lab("auth-customer-portal", "crm-portal.xml")] = crm.document(
        portal=True, seeded_accounts={"PA-0442"}, portfolio=False, finance=False, reporting=False)
    out[lab("basic-project-year-filter", "crm-portfolio.xml")] = crm.document(
        customers=False, finance=False, reporting=False)
    out[lab("extract-customer-search-union", "crm.xml")] = crm.document()
    out[lab("error-revenue-analytics", "crm.xml")] = crm.document()
    out[lab("error-password-recovery", "crm-portal.xml")] = crm.document(
        portal=True, portfolio=False, finance=False, reporting=False)
    out[lab("second-order-report-builder", "crm.xml")] = crm.document()
    out[lab("basic-department-lookup", "intranet.xml")] = intra.intranet()
    out[lab("blind-document-search", "registry.xml")] = intra.registry()
    out[lab("xpath1-expert-search-axes", "registry.xml")] = intra.registry()
    out[lab("api-document-search", "registry.xml")] = intra.registry()

    # API labs (PLAN §13). Generated after every dataset above, so those stay byte-identical. Lab-specific nodes
    # are added by the deterministic functions below; per-reset values are left blank (the services seed them).
    out[lab("rest-site-directory-path", "directory.xml")] = people.directory()
    out[lab("rest-partner-pin-types", "crm-portal.xml")] = with_partner_pins(crm.document(
        portal=True, portfolio=False, finance=False, reporting=False), seeded={"PA-0469"})
    out[lab("rest-department-field-selection", "intranet.xml")] = with_cost_centres(intra.intranet(), seeded="CC-700")
    out[lab("rest-legacy-v1-balance", "crm.xml")] = crm.document()
    out[lab("rest-document-feed-cursor", "registry.xml")] = intra.registry()
    out[lab("rest-batch-employee-cards", "directory.xml")] = with_case_refs(people.directory(), seeded="E1002")
    out[lab("rest-territory-method-override", "crm.xml")] = with_territories(crm.document())
    out[lab("rest-search-content-types", "registry.xml")] = intra.registry()
    out[lab("rest-internal-headcount-count", "directory.xml")] = with_succession(people.directory(), seeded="SP-03")
    # SOAP labs: people (SOAP-01, SOAP-04, SOAP-08)
    out[lab("soap-hr-find-employees", "directory.xml")] = people.directory()
    out[lab("soap-hr-legacy-soapaction", "directory.xml")] = with_payroll(people.directory(), seeded="E1004")
    out[lab("soap-hr-profile-soap12", "directory.xml")] = with_profiles(people.directory())
    # SOAP labs: crm (SOAP-02, SOAP-05, SOAP-07)
    out[lab("soap-billing-usernametoken", "crm.xml")] = with_service_accounts(crm.document(
        portfolio=False, finance=False, reporting=False), seeded="SVC-07")
    out[lab("soap-accounts-fault-detail", "crm.xml")] = crm.document()
    out[lab("soap-accounts-namespace-guard", "crm.xml")] = with_escrow(crm.document(), seeded="ESC-2026-014")
    # SOAP labs: intranet (SOAP-03, SOAP-06)
    out[lab("soap-records-document-array", "registry.xml")] = with_retention(intra.registry(), seeded="DOC-2026-0046")
    out[lab("soap-records-cdata-filter", "registry.xml")] = intra.registry()
    # GraphQL labs: people (GQL-01, GQL-04, GQL-08)
    out[lab("graphql-department-staff", "directory.xml")] = people.directory()
    out[lab("graphql-username-aliases", "directory.xml")] = with_approved_request(
        people.directory(accounts=True, onboarding=True), approved="ONB-0410")
    out[lab("graphql-employee-filter-json", "directory.xml")] = with_board_briefings(people.directory(), seeded="BB-04")
    # GraphQL labs: crm (GQL-03, GQL-05)
    out[lab("graphql-partner-login-mutation", "crm-portal.xml")] = with_partner_pins(crm.document(
        portal=True, portfolio=False, finance=False, reporting=False), seeded={"PA-0491"})
    out[lab("graphql-partner-suggestions", "crm.xml")] = with_insurance(crm.document(portal=True),
                                                                        seeded="trade-credit")
    # GraphQL labs: intranet (GQL-02, GQL-06, GQL-07)
    out[lab("graphql-document-metadata", "registry.xml")] = with_metadata(intra.registry())
    out[lab("graphql-saved-watch-input", "registry.xml")] = intra.registry()
    out[lab("graphql-xml-criteria-scalar", "registry.xml")] = intra.registry()
    # Hard labs (REST): people
    out[lab("rest-vh-badge-sync-oracle", "directory.xml")] = with_door_access(people.directory(), seeded="MAN-SR-1")
    out[lab("rest-vh-skills-matrix-no-quotes", "directory.xml")] = with_learning_vouchers(
        people.directory(), seeded="LV-2026-044")
    out[lab("rest-ins-payroll-export-batch", "directory.xml")] = with_payroll_batches(people.directory())
    # Hard labs (REST): crm (REST-VH-02, REST-INS-01, REST-INS-02)
    out[lab("rest-vh-statements-media-type", "crm.xml")] = with_factoring(crm.document(), seeded="FA-2026-03")
    out[lab("rest-ins-reseller-client-credentials", "crm.xml")] = with_reseller_channel(
        crm.document(portal=True, portfolio=False, reporting=False), seeded="ESC-RSL-0712")
    out[lab("rest-ins-digest-forecast", "crm.xml")] = with_digests_and_forecasts(crm.document(), seeded="FY2027")
    # Hard labs (REST): intranet
    out[lab("rest-vh-records-import-xml", "registry.xml")] = with_import_exception(intra.registry())
    out[lab("rest-ins-archive-hypermedia", "registry.xml")] = with_records_centre(intra.registry(), seeded="BOX-7731")
    # Hard labs (SOAP): people
    out[lab("soap-vh-payrun-diagnostics", "directory.xml")] = with_bureau(with_payruns(people.directory()))
    out[lab("soap-vh-starter-import-file", "directory.xml")] = people.directory()
    out[lab("soap-ins-payroll-supervisor", "directory.xml")] = with_supervisors_and_bank_files(
        with_payruns(people.directory()), seeded="2026-12")
    # Hard labs (SOAP): crm (SOAP-VH-04, SOAP-INS-02)
    out[lab("soap-vh-facility-finder-limits", "crm.xml")] = with_syndicated_facilities(crm.document(),
                                                                                       seeded="TLB-2026-02")
    out[lab("soap-ins-credit-escalation", "crm.xml")] = with_credit_control(crm.document(), seeded="CC-2026-0419")
    # Hard labs (SOAP): intranet
    out[lab("soap-vh-retention-encoding", "registry.xml")] = with_retention_register(
        intra.registry(), seeded="ARC-2026-0118")
    out[lab("soap-ins-sealed-records-index", "registry.xml")] = with_sealed_boxes(intra.registry(), seeded="BOX-8814")
    out[lab("soap-ins-records-alerts", "registry.xml")] = with_hold_notices(intra.registry(), seeded="LH-2025-02")
    # Hard labs (GraphQL): people
    out[lab("graphql-vh-nested-employee-filter", "directory.xml")] = people.directory()
    out[lab("graphql-ins-directory-card-tag", "directory.xml")] = with_directory_cards(
        people.directory(), seeded="BP-REM-2026-12")
    # Hard labs (GraphQL): crm (GQL-VH-01, GQL-VH-03, GQL-INS-03)
    out[lab("graphql-vh-credit-check-batching", "crm.xml")] = with_credit_notes(crm.document(portal=True),
                                                                               seeded="CN-2026-0417")
    out[lab("graphql-vh-remittance-import", "crm.xml")] = with_remittances(crm.document(portal=True))
    out[lab("graphql-ins-reseller-impersonation", "crm.xml")] = with_channel_rebates(
        crm.document(portal=True, portfolio=False, reporting=False), seeded="RSL-07")
    # Hard labs (GraphQL): intranet
    out[lab("graphql-vh-retention-rule-errors", "registry.xml")] = with_retention_calendar(
        intra.registry(), seeded="DA-2026-07")
    out[lab("graphql-ins-legal-reviewer-pass", "registry.xml")] = with_legal_review(intra.registry(),
                                                                                    seeded="LM-2026-031")
    out[lab("graphql-ins-revision-officer", "registry.xml")] = with_revision_history(intra.registry(),
                                                                                     seeded="DOC-2024-0040")
    return {path: serialize(el) for path, el in out.items()}


# ------------------------------------------------------------------------------------------ API lab additions
def stable_code(label: str, alphabet: str, length: int) -> str:
    """A fixed, realistic-looking value derived from a label (not secret: only seeded values are)."""
    digest = hashlib.sha256(("nexacorp-api:" + label).encode()).digest()
    return "".join(alphabet[b % len(alphabet)] for b in digest[:length])


CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def with_partner_pins(root: ET.Element, seeded: set) -> ET.Element:
    """Partner API access for every portal account: an 8-digit PIN without zeros (seeded accounts get theirs per
    reset, from the same alphabet and length)."""
    for account in root.iter("account"):
        if account.find("number") is None:
            continue
        pin = "" if account.get("id") in seeded else stable_code(account.get("id"), "123456789", 8)
        enabled = "true" if account.get("status") == "active" else "false"
        access = ET.Element("api-access", {"pin": pin, "enabled": enabled, "issued": "2026-04-01"})
        account.insert(list(account).index(account.find("password-hash")) + 1, access)
    return root


def with_cost_centres(root: ET.Element, seeded: str) -> ET.Element:
    """Finance's cost-centre register, with the budget approval code of each centre."""
    finance = sub(root, "finance", owner="FIN", updated="2026-11-28")
    centres = sub(finance, "cost-centres")
    for dep in root.iter("department"):
        code = dep.findtext("cost-centre")
        cc = sub(centres, "cost-centre", code=code, department=dep.get("code"))
        sub(cc, "holder", dep.findtext("head"), ref=dep.find("head").get("ref"))
        sub(cc, "budget", 250000 + 50000 * (int(code[3:]) % 9), currency="GBP", year="2026")
        sub(cc, "approval", code="" if code == seeded else "AP-" + stable_code(code, CODE_ALPHABET, 10),
            limit="25000")
    return root


def with_case_refs(root: ET.Element, seeded: str) -> ET.Element:
    """Employee relations case references in the HR records that have an open case."""
    for emp in root.iter("employee"):
        if emp.get("id") == seeded:
            record = emp.find("hr-record")
            record.find("notes").text = "Open employee relations case; see the case reference."
            sub(record, "case-ref", "")
    return root


def with_territories(root: ET.Element) -> ET.Element:
    """Account managers' territory preferences (written by the pipeline API)."""
    reporting = root.find("reporting")
    prefs = sub(reporting, "territories")
    for actor, region in (("U1107", "UKI"), ("U1120", "UKI"), ("U1021", "EMEA")):
        sub(prefs, "territory", actor=actor, region=region, updated="2026-11-02T09:00:00Z")
    return root


def with_succession(root: ET.Element, seeded: str) -> ET.Element:
    """The Board's succession plans. Each briefing pack opens with a passphrase."""
    succession = sub(root, "succession", owner="HR", review="2026-Q4")
    plans = (("SP-01", "E1001", "Chief Executive Officer", "E1002"),
             ("SP-02", "E1002", "Chief Operating Officer", "E1020"),
             ("SP-03", "E1003", "Chief Financial Officer", "E1021"),
             ("SP-04", "E1004", "Chief Technology Officer", "E1024"),
             ("SP-05", "E1006", "Chief Commercial Officer", "E1088"))
    for plan_id, incumbent, role, candidate in plans:
        plan = sub(succession, "plan", id=plan_id, status="board-approved",
                   passphrase="" if plan_id == seeded else "SPX-" + stable_code(plan_id, CODE_ALPHABET, 8))
        sub(plan, "role", role)
        sub(plan, "incumbent", ref=incumbent)
        sub(plan, "candidate", ref=candidate, readiness="ready-in-1-2-years")
    return root


# ------------------------------------------------------------------------------------------ SOAP lab additions
# SOAP helpers: people
SAMPLE_BIRTH_DATES = {"E1104": "1992-04-17"}     # the payroll provider's documented sample (HRDirectory WSDL)
PAYSLIP_EMPLOYEES = ("E1001", "E1002", "E1003", "E1004", "E1005", "E1006", "E1104")


def stable_number(label: str, low: int, high: int) -> int:
    digest = hashlib.sha256(("nexacorp-api:" + label).encode()).digest()
    return low + int.from_bytes(digest[:4], "big") % (high - low + 1)


def with_payroll(root: ET.Element, seeded: str) -> ET.Element:
    """Dates of birth and payroll self-service PINs (the payroll provider's HR feed), and the November payslips."""
    for emp in root.iter("employee"):
        eid = emp.get("id")
        started = int(emp.findtext("employment/start-date")[:4])     # joined between 22 and 38
        dob = SAMPLE_BIRTH_DATES.get(eid) or "%04d-%02d-%02d" % (
            started - stable_number(eid + ":age", 22, 38), stable_number(eid + ":month", 1, 12),
            stable_number(eid + ":day", 1, 28))
        at = list(emp).index(emp.find("employment")) + 1
        personal = ET.Element("personal")
        sub(personal, "date-of-birth", dob)
        payroll = ET.Element("payroll", {"frequency": "monthly", "provider": "Paylane Payroll",
                                         "pin": "" if eid == seeded else stable_code(eid + ":pin", "0123456789", 8)})
        emp.insert(at, personal)
        emp.insert(at + 1, payroll)
    slips = sub(root, "payslips", period="2026-11", paid="2026-11-27", provider="Paylane Payroll")
    for emp in root.iter("employee"):
        if emp.get("id") not in PAYSLIP_EMPLOYEES:
            continue
        gross = round(int(emp.find("compensation/base").text) / 12, 2)
        tax, ni, pension = round(gross * 0.31, 2), round(gross * 0.06, 2), round(gross * 0.05, 2)
        slip = sub(slips, "payslip", id=f"PS-{emp.get('id')}-2026-11", employee=emp.get("id"), period="2026-11")
        for tag, value in (("gross", gross), ("income-tax", tax), ("national-insurance", ni), ("pension", pension),
                           ("net", round(gross - tax - ni - pension, 2))):
            sub(slip, tag, f"{value:.2f}", currency="GBP")
    return root


def with_profiles(root: ET.Element) -> ET.Element:
    """Directory profile preferences (the team filter of "My team"), written by HRDirectory clients."""
    profiles = sub(root, "profiles")
    for owner, team_filter in (("U1077", "Analyst"), ("U1120", "Manager")):
        profile = sub(profiles, "profile", owner=owner, updated="2026-11-12T08:30:00Z")
        sub(profile, "team-filter", team_filter)
    return root

# SOAP helpers: crm
SECRET56 = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"


def with_service_accounts(root: ET.Element, seeded: str) -> ET.Element:
    """Machine accounts of the PartnerBilling SOAP service (WS-Security UsernameToken, PasswordText). Passwords
    are stored as legacy unsalted SHA-256. The published partner integration gets LAB_ACCOUNT_PASSWORD on load;
    the seeded account gets its password per reset."""
    integrations = root.find("integrations")
    if integrations is None:
        integrations = sub(root, "integrations")
    accounts = sub(integrations, "service-accounts", service="PartnerBilling",
                   token_profile="UsernameToken PasswordText")
    customers = {c.get("id"): c.findtext("name") for c in root.iter("customer")}
    partners = ["C-20402"] + [cid for cid in sorted(customers) if cid != "C-20402"
                              and root.find(f"customers/customer[@id='{cid}']").get("watchlist") == "false"][3:7]
    rows = []
    for n, cid in enumerate(partners, start=1):
        # Partners sign their requests with their customer portal login (Fennwick: the published account) or a
        # billing@ address of their own domain.
        website = root.find(f"customers/customer[@id='{cid}']/website").text
        username = ("accounts@" if n == 1 else "billing@") + website.split("://www.", 1)[-1]
        rows.append((f"SVC-0{n}", username, f"{customers[cid]} · billing integration", "customer", cid,
                     "true", n == 1))
    rows += [("SVC-06", "ledgerline.erp", "Ledgerline ERP · invoice sync", "erp", "", "true", False),
             ("SVC-07", "treasury.export", "NexaCorp Treasury · nightly receivables export", "treasury", "",
              "true", False),
             ("SVC-08", "paylane.legacy", "Paylane settlement connector (retired 2025)", "treasury", "", "false",
              False)]
    for sid, username, display, scope, cid, enabled, published in rows:
        account = sub(accounts, "account", id=sid, enabled=enabled, scope=scope)
        if published:
            account.set("published", "true")
        if cid:
            account.set("customer", cid)
        sub(account, "username", username)
        sub(account, "display", display)
        password = "" if (published or sid == seeded) else hashlib.sha256(
            stable_code("svc-password:" + sid, SECRET56, 24).encode()).hexdigest()
        sub(account, "password-hash", password, alg="sha256")
        sub(account, "issued", "2025-0" + str(2 + int(sid[-1]) % 7) + "-14")
    return root


def with_escrow(root: ET.Element, seeded: str) -> ET.Element:
    """Treasury's escrow instructions (not part of any published interface). Each release needs its key."""
    finance = root.find("finance")
    escrow = sub(finance, "escrow", agent="Harbourside Trust Services", account="ESC-GBP-0042")
    rows = (("ESC-2026-011", "Orion Freight Brokers", "1250000", "released"),
            ("ESC-2026-012", "Halvorsen Maritime AS", "480000", "released"),
            ("ESC-2026-013", "Brightwater Clinics", "315000", "pending"),
            ("ESC-2026-014", "Marlowe Trading Co", "2750000", "pending"),
            ("ESC-2026-015", "Stonebridge Energy Ltd", "960000", "pending"))
    for eid, beneficiary, amount, status in rows:
        key = "" if eid == seeded else stable_code("escrow:" + eid, CODE_ALPHABET, 8)
        instruction = sub(escrow, "instruction", id=eid, status=status, release_key=key)
        sub(instruction, "beneficiary", beneficiary)
        sub(instruction, "amount", amount, currency="GBP")
        sub(instruction, "condition", "Completion certificate countersigned by Legal")
    return root


# SOAP helpers: intranet
RETENTION_SCHEDULES = {"policy": ("RS-POL", 10), "procedure": ("RS-PRC", 7), "guide": ("RS-GDE", 5),
                       "report": ("RS-RPT", 7), "minutes": ("RS-MIN", 10), "template": ("RS-TPL", 3),
                       "contract": ("RS-CON", 12), "notice": ("RS-NOT", 10), "board-pack": ("RS-BRD", 15)}


def with_retention(root: ET.Element, seeded: str) -> ET.Element:
    """The records-management view of the registry: each document's retention schedule and reference. Documents
    under a legal hold carry the hold's matter and an LHR- reference; the seeded document joins the 2025 supplier
    dispute hold and gets its reference per reset."""
    holds: dict[str, str] = {}
    for archive in root.iter("archive"):
        if archive.get("id") == "LH-2025-02":
            title = next(d.findtext("title") for d in root.iter("document") if d.get("id") == seeded)
            sub(archive, "item", title, doc=seeded)
        for item in archive.iter("item"):
            holds.setdefault(item.get("doc"), archive.get("id"))
    for doc in root.iter("document"):
        schedule, years = RETENTION_SCHEDULES[doc.findtext("type")]
        attrs = {"schedule": schedule, "years": str(years)}
        held = holds.get(doc.get("id"))
        if held:
            attrs["hold"] = held
        if doc.get("id") == seeded:
            attrs["reference"] = ""
        else:
            prefix = "LHR-" if held else "RET-"
            attrs["reference"] = prefix + stable_code("retention:" + doc.get("id"), CODE_ALPHABET, 10)
        retention = ET.Element("retention", attrs)
        doc.insert(list(doc).index(doc.find("updated")) + 1, retention)
    return root



# ------------------------------------------------------------------------------------------ GraphQL lab additions
# GraphQL helpers: people
def with_approved_request(root: ET.Element, approved: str) -> ET.Element:
    """Onboarding as the new starter's activation day nears: one request approved (its temporary password is set
    when the lab resets), the earlier approved request already activated."""
    for req in root.iterfind("onboarding/request"):
        if req.get("id") == approved:
            req.set("status", "approved")
        elif req.get("status") == "approved":
            req.set("status", "activated")
    return root


def with_board_briefings(root: ET.Element, seeded: str) -> ET.Element:
    """The Board's meeting packs. Each pack opens with an access phrase sent to board members with the papers."""
    section = sub(root, "board-briefings", owner="EXEC", cycle="2026-27")
    packs = (("BB-01", "2026-09-24", "Q2 trading update and full-year outlook", "E1003"),
             ("BB-02", "2026-10-22", "Manchester data centre consolidation", "E1004"),
             ("BB-03", "2026-11-19", "Group pay review 2027", "E1002"),
             ("BB-04", "2026-12-17", "Acquisition of Corvel Analytics: final approval", "E1001"),
             ("BB-05", "2027-01-28", "FY2027 budget and capital plan", "E1003"))
    for brief_id, meeting, title, sponsor in packs:
        brief = sub(section, "briefing", id=brief_id, meeting=meeting, classification="board-only",
                    access_phrase="" if brief_id == seeded else "BRF-" + stable_code("briefing:" + brief_id,
                                                                                     CODE_ALPHABET, 10))
        sub(brief, "title", title)
        sub(brief, "sponsor", ref=sponsor)
        sub(brief, "status", "draft" if meeting > "2027-01-01" else "circulated")
    return root


# GraphQL helpers: crm
INSURANCE = (  # cover, insurer, number prefix, limit, expires
    ("property", "Hartwell Mutual", "HWM-", "12500000", "2027-03-31"),
    ("employers-liability", "Hartwell Mutual", "HWM-", "10000000", "2027-03-31"),
    ("cyber", "Castellan Specialty", "CSL-", "5000000", "2027-05-31"),
    ("professional-indemnity", "Ormsby Vane Underwriting", "OVU-", "5000000", "2027-03-31"),
    ("trade-credit", "Meridian Trade Credit", "MTC-", "4000000", "2027-06-30"),
)


def with_insurance(root: ET.Element, seeded: str) -> ET.Element:
    """The group's insurance programme, kept by Finance beside the treasury facility. The trade-credit policy covers
    customer receivables; its number is quoted on credit-limit requests (the seeded policy gets its number per
    reset, in the same format as the others)."""
    insurance = sub(root.find("finance"), "insurance", broker="Calloway Brooke Insurance Brokers",
                    renewal="2027-03-31")
    for cover, insurer, prefix, limit, expires in INSURANCE:
        number = "" if cover == seeded else prefix + stable_code("policy:" + cover, CODE_ALPHABET, 10)
        sub(insurance, "policy", cover=cover, insurer=insurer, number=number, limit=limit, currency="GBP",
            expires=expires)
    return root

# GraphQL helpers: intranet
METADATA_FORMATS = {"policy": "PDF", "procedure": "PDF", "guide": "PDF", "report": "PDF", "minutes": "DOCX",
                    "template": "DOTX", "contract": "PDF", "notice": "PDF", "board-pack": "PDF"}
METADATA_PAGES = {"policy": (6, 24), "procedure": (4, 18), "guide": (8, 36), "report": (10, 40), "minutes": (2, 8),
                  "template": (1, 4), "contract": (12, 60), "notice": (1, 3), "board-pack": (40, 120)}
METADATA_REVIEW = {"policy": "Annual", "procedure": "Annual", "guide": "Every two years", "report": "None",
                   "minutes": "None", "template": "Every two years", "contract": "On renewal", "notice": "On change",
                   "board-pack": "None"}
METADATA_AUDIENCE = {"public": "Everyone", "internal": "All staff", "confidential": "Department and line managers",
                     "restricted": "Named recipients"}


def with_metadata(root: ET.Element) -> ET.Element:
    """The Workplace API's view of the registry: a metadata block per document (language, audience, file format,
    page count, source system, review cycle). Nothing here is per-reset; the seeded release code stays on the
    document's release element."""
    for doc in root.iter("document"):
        did, typ = doc.get("id"), doc.findtext("type")
        meta = ET.Element("metadata")
        sub(meta, "language", "en-CA" if stable_number("language:" + did, 0, 9) == 0 else "en-GB")
        sub(meta, "audience", METADATA_AUDIENCE[doc.get("classification")])
        sub(meta, "format", METADATA_FORMATS[typ])
        sub(meta, "pages", stable_number("pages:" + did, *METADATA_PAGES[typ]))
        if typ == "board-pack":
            source = "Board portal"
        else:
            source = "SharePoint (migrated 2024)" if stable_number("source:" + did, 0, 3) == 0 else "Document Registry"
        sub(meta, "source", source)
        sub(meta, "review-cycle", METADATA_REVIEW[typ])
        doc.insert(list(doc).index(doc.find("updated")) + 1, meta)
    return root


# Hard lab helpers (REST): people
DOORS = (  # site, door id, zone, name
    ("LDN-CW", "LDN-CW-ENT-1", "GEN", "Main entrance, Canary Wharf"),
    ("LDN-CW", "LDN-CW-SR-1", "SR", "Comms room, level 14"),
    ("LDN-CW", "LDN-CW-EXE-1", "EXE", "Executive floor, level 22"),
    ("MAN", "MAN-ENT-1", "GEN", "Main entrance, Spinningfields"),
    ("MAN", "MAN-SR-1", "SR", "Server room, level 2"),
    ("MAN", "MAN-SEC-1", "SEC", "Security operations office"),
    ("TOR", "TOR-ENT-1", "GEN", "Main entrance, Bay Street"),
    ("TOR", "TOR-SR-1", "SR", "Comms room, level 9"),
)


def with_door_access(root: ET.Element, seeded: str) -> ET.Element:
    """Physical access control as the door controllers see it: the zones each active badge opens, and each site's
    doors with the emergency override code the facilities desk holds (the seeded door's is set at each reset)."""
    for emp in root.iterfind("employee"):
        access = emp.find("access")
        if emp.get("status") != "active" or access is None:
            continue
        dept = emp.find("department").get("ref")
        zones = ["GEN"]
        if dept in ("NOC", "TECH"):
            zones.append("SR")
        if dept == "SEC":
            zones += ["SR", "SEC"]
        if dept == "EXEC":
            zones.append("EXE")
        for zone in zones:
            sub(access, "zone", ref=zone)
    facilities = sub(root, "facilities", system="Paxton Net2", exported="2026-11-30T02:00:00Z")
    sites = {}
    for site, door_id, zone, name in DOORS:
        if site not in sites:
            sites[site] = sub(facilities, "site", code=site)
        sub(sites[site], "door", id=door_id, zone=zone, name=name,
            override_code="" if door_id == seeded else stable_code("door:" + door_id, CODE_ALPHABET, 8))
    return root


VOUCHERS = (  # id, course, provider, redeemed by, redeemed on ("" = still available)
    ("LV-2026-031", "ITIL 4 Managing Professional", "Axelos", "E1104", "2026-03-09"),
    ("LV-2026-036", "AWS Certified Solutions Architect", "Amazon Web Services", "E1028", "2026-05-18"),
    ("LV-2026-039", "PRINCE2 Practitioner", "PeopleCert", "E1058", "2026-07-02"),
    ("LV-2026-041", "Certified Information Privacy Professional", "IAPP", "E1086", "2026-09-21"),
    ("LV-2026-044", "CISSP", "ISC2", "", ""),
)
SKILL_RANKS = {"working": "1", "advanced": "2", "expert": "3"}


def with_learning_vouchers(root: ET.Element, seeded: str) -> ET.Element:
    """The skills matrix (a numeric rank on every skill) and Learning & Development's certification vouchers. Voucher
    codes come from the provider's code policy; the one voucher still available is issued at each reset."""
    for skill in root.iter("skill"):
        skill.set("rank", SKILL_RANKS[skill.get("level")])
    learning = sub(root, "learning", owner="HR", budget_year="2026")
    policy = sub(learning, "voucher-policy", provider="Certora Learning", length="8")
    sub(policy, "charset", CODE_ALPHABET)
    vouchers = sub(learning, "vouchers")
    for voucher_id, course, provider, employee, redeemed in VOUCHERS:
        attrs = {"id": voucher_id, "course": course, "provider": provider,
                 "code": "" if voucher_id == seeded else stable_code("voucher:" + voucher_id, CODE_ALPHABET, 8)}
        if redeemed:
            attrs.update(redeemed=redeemed, employee=employee)
        vouchers.append(ET.Element("voucher", attrs))
    return root


PAYROLL_BATCHES = (  # period, status, employees, total (GBP)
    ("2026-10", "released", "133", "612408.17"),
    ("2026-11", "released", "133", "618932.40"),
    ("2026-12", "queued", "133", "671205.88"),
)


def payroll_batch_id(period: str) -> str:
    return f"PB-{period}-" + stable_code("payroll-batch:" + period, CODE_ALPHABET, 3)


def with_payroll_batches(root: ET.Element) -> ET.Element:
    """Payroll bank files: the batches (in the HR reporting view), the finance director's signed approvals with
    their one-time signing PINs (payroll approvals view), and the bank-file download keys (vault, never queried).
    The queued December batch gets its PIN and its key at each reset."""
    payroll = sub(root, "payroll", provider="Bankline Direct", exported="2026-11-30T02:00:00Z")
    approvals = sub(root, "approvals")
    vault = sub(root, "vault")
    for period, status, employees, total in PAYROLL_BATCHES:
        batch_id = payroll_batch_id(period)
        queued = status == "queued"
        sub(payroll, "batch", id=batch_id, period=period, status=status, approver="E1003", employees=employees,
            total=total, currency="GBP")
        sub(approvals, "approval", batch=batch_id, approver="E1003", signed="true",
            pin="" if queued else "".join(str(stable_number(f"payroll-pin:{period}:{i}", 0, 9)) for i in range(8)))
        sub(vault, "key", batch=batch_id,
            value="" if queued else "DLK-" + stable_code("payroll-key:" + period, CODE_ALPHABET, 12))
    return root


# Hard lab helpers (REST): crm
FACTORING = (("FA-2025-07", "Kestrel Invoice Finance", "closed", "2025-07-01", "4000000"),
             ("FA-2026-01", "Kestrel Invoice Finance", "active", "2026-01-15", "6000000"),
             ("FA-2026-03", "Northgate Commercial Bank", "active", "2026-03-02", "9500000"),
             ("FA-2026-08", "Calder Trade Finance", "pending", "2026-08-19", "3000000"))


def with_factoring(root: ET.Element, seeded: str) -> ET.Element:
    """Treasury's receivables financing: the factoring agreements that sell invoices to lenders. Each agreement has
    the lender's reference, quoted on every assignment notice (the seeded agreement gets its reference per reset)."""
    factoring = sub(root.find("finance"), "factoring", desk="Group Treasury", notices="assignments@nexacorp.example")
    for aid, lender, status, signed, limit in FACTORING:
        ref = "" if aid == seeded else "FAC-" + stable_code("factoring:" + aid, CODE_ALPHABET, 10)
        agreement = sub(factoring, "agreement", id=aid, lender=lender, status=status, signed=signed, limit=limit,
                        currency="GBP", reference=ref)
        sub(agreement, "scope", "UK trade receivables, invoices under 120 days")
    return root


API_CLIENTS = (("erp-ledgerline-sync", "Ledgerline ERP sync", "client_credentials", "finance:read invoices:write",
                "Finance Systems", "active", "2025-02-11"),
               ("bi-warehouse-export", "Data warehouse export", "client_credentials", "reports:read",
                "Commercial Analytics", "active", "2025-06-30"),
               ("crm-mobile-app", "NexaCorp Workplace mobile app", "authorization_code", "workplace",
                "Digital Workplace", "active", "2024-11-04"),
               ("rsl-northwind-sync", "Northwind Channel Partners: account sync", "client_credentials",
                "partners:admin", "Channel Partnerships", "active", "2026-04-22"),
               ("rsl-harbour-legacy", "Harbour Systems: account sync (v1)", "client_credentials", "partners:admin",
                "Channel Partnerships", "revoked", "2023-09-05"))
RESELLERS = (("RSL-04", "Ashgrove Distribution Ltd", "erp-ledgerline-sync", "ESC-RSL-0704"),
             ("RSL-07", "Northwind Channel Partners", "rsl-northwind-sync", "ESC-RSL-0712"),
             ("RSL-09", "Harbour Systems Ltd", "rsl-harbour-legacy", "ESC-RSL-0909"))
CHANNEL_TIERS = ("Gold", "Silver", "Registered")


def with_reseller_channel(root: ET.Element, seeded: str) -> ET.Element:
    """The partner channel: API clients registered for integrations (a SHA-256 hash of each client secret), the
    resellers with the customer accounts they manage, and the escrow agreements that secure the resellers' rebates
    (the seeded agreement gets its release key per reset)."""
    clients = sub(root.find("integrations"), "clients", issuer="https://portal.nexacorp.example/api/v2/oauth/token")
    for cid, name, grant, scope, owner, status, created in API_CLIENTS:
        client = sub(clients, "client", id=cid, status=status)
        sub(client, "name", name)
        sub(client, "grant", grant)
        sub(client, "scope", scope)
        sub(client, "owner", owner)
        sub(client, "created", created)
        secret = stable_code("client-secret:" + cid, CODE_ALPHABET + "abcdefghijkmnpqrstuvwxyz", 40)
        sub(client, "secret-hash", hashlib.sha256(secret.encode()).hexdigest(), alg="sha256")
    accounts = root.find("portal-accounts").findall("account")
    channel = sub(root, "channel", programme="NexaCorp Partner Network")
    for i, (rid, name, client, escrow) in enumerate(RESELLERS):
        reseller = sub(channel, "reseller", id=rid, client=client, escrow=escrow)
        sub(reseller, "name", name)
        for j, account in enumerate(accounts[i * 6:i * 6 + 6]):
            managed = sub(reseller, "account", number=account.findtext("number"),
                          tier=CHANNEL_TIERS[(i + j) % len(CHANNEL_TIERS)], status=account.get("status"))
            sub(managed, "company", account.findtext("company"))
            sub(managed, "rebate-rate", f"{2 + (i + 2 * j) % 5}.5")
    escrow = sub(root.find("finance"), "escrow", agent="Harbourside Trust Services", account="ESC-GBP-0057")
    for rid, name, _client, eid in RESELLERS:
        key = "" if eid == seeded else "RK-" + stable_code("reseller-escrow:" + eid, CODE_ALPHABET, 10)
        agreement = sub(escrow, "agreement", id=eid, reseller=rid, status="active", release_key=key)
        sub(agreement, "beneficiary", name)
        sub(agreement, "amount", str(150000 + 25000 * len(name)), currency="GBP")
        sub(agreement, "condition", "Quarterly rebate statement countersigned by Channel Finance")
    return root


DIGESTS = (("D-0101", "U1120", "Gold accounts weekly", "Gold", "Mondays 07:00"),
           ("D-0102", "U1021", "Strategic accounts watch", "Strategic", "Daily 06:30"),
           ("D-0103", "U1120", "Silver renewals", "Silver", "Fridays 16:00"))


def with_digests_and_forecasts(root: ET.Element, seeded: str) -> ET.Element:
    """Analytics e-mail digests (a saved customer segment and a schedule per digest) and Group FP&A's board
    forecasts, each released to the board with an unlock code (the seeded forecast gets its unlock code and its
    board pack reference per reset)."""
    digests = sub(root.find("reporting"), "digests")
    for did, owner, name, segment, schedule in DIGESTS:
        digest = sub(digests, "digest", id=did, owner=owner, created="2026-10-05T09:00:00Z")
        sub(digest, "name", name)
        sub(digest, "segment", segment)
        sub(digest, "schedule", schedule)
    forecasts = sub(root.find("finance"), "forecasts", owner="Group FP&A")
    for fid, title, status, pages in (("FY2026", "FY2026 reforecast (Q3)", "published", "36"),
                                      ("FY2027", "FY2027 budget and three-year plan", "board-only", "58")):
        code = "" if fid == seeded else stable_code("forecast-code:" + fid, CODE_ALPHABET, 8)
        ref = "" if fid == seeded else "FCR-" + stable_code("forecast-ref:" + fid, CODE_ALPHABET, 10)
        forecast = sub(forecasts, "forecast", id=fid, status=status, unlock_code=code)
        sub(forecast, "title", title)
        sub(forecast, "board-pack", reference=ref, pages=pages)
    return root


# Hard lab helpers (REST): intranet
def _registry_document(root: ET.Element, did: str, cls: str, title: str, typ: str, owner: tuple, dept: str,
                       keywords: str, summary: str, updated: str) -> ET.Element:
    """A registry document shaped like Intranet.registry()'s, inserted in id order before <archives>."""
    el = ET.Element("document", {"id": did, "classification": cls})
    for tag, text, attrs in (("title", title, {}), ("type", typ, {}), ("version", "1", {}),
                             ("owner", owner[1], {"ref": owner[0]}), ("department", dept, {}),
                             ("status", "published", {}), ("keywords", keywords, {}), ("summary", summary, {}),
                             ("updated", updated, {})):
        child = ET.SubElement(el, tag, attrs)
        child.text = text
    if cls == "restricted":
        ET.SubElement(el, "release", {"code": "", "attempts": "0"})
    position = next(i for i, child in enumerate(list(root)) if child.tag != "document" or child.get("id") > did)
    root.insert(position, el)
    return el


def with_import_exception(root: ET.Element) -> ET.Element:
    """REST-VH-03: the registry the records import preview checks for duplicates, with the scanning vendor's
    exception log for the Project Halcyon data room (restricted: the preview must never list it)."""
    _registry_document(root, "DOC-2026-0242", "restricted", "Data room scan exceptions: Project Halcyon", "report",
                       ("E1001", "Victoria Ashdown"), "EXEC", "halcyon data room scanning exceptions report",
                       "Pages the scanning vendor could not capture from the Project Halcyon data room, with the "
                       "reasons and the replacement copies requested.", "2026-11-28")
    return root


# REST-INS-03: the off-site records centre. Desk code = site + department; TOR-LEGAL holds only sealed boxes.
RECORDS_DESKS = [
    ("LDN-CW-FIN", "LDN-CW", "FIN", [
        ("BOX-0412", "FIN", "open", "E1003", "Accounts payable 2019 to 2020"),
        ("BOX-0415", "FIN", "open", "E1003", "Year-end audit working papers 2021")]),
    ("LDN-CW-LEGAL", "LDN-CW", "LEGAL", [
        ("BOX-0520", "PUB", "open", "E1005", "Superseded group policies 2018"),
        ("BOX-7702", "LIT", "sealed", "E1055", "Former supplier contract dispute")]),
    ("MAN-OPS", "MAN", "OPS", [
        ("BOX-0631", "OPS", "open", "E1020", "Service desk ticket exports 2022"),
        ("BOX-0634", "OPS", "open", "E1020", "Change advisory board minutes 2023")]),
    ("TOR-CS", "TOR", "CS", [
        ("BOX-0702", "CS", "open", "E1025", "Customer onboarding files 2021")]),
    ("TOR-LEGAL", "TOR", "LEGAL", [
        ("BOX-7718", "LIT", "sealed", "E1015", "Employment tribunal claim 2026/014"),
        ("BOX-7731", "LIT", "sealed", "E1015", "Orion Freight dispute: board correspondence")]),
]
RECORDS_TYPES = {"FIN": ("report", "contract"), "PUB": ("policy",), "OPS": ("procedure", "report"),
                 "CS": ("contract", "report"), "LIT": ("contract", "minutes", "notice")}
RECORDS_SERIES = {"FIN": "Finance records", "PUB": "Published policies", "OPS": "Operations records",
                  "CS": "Customer records", "LIT": "Litigation holds"}


def with_records_centre(root: ET.Element, seeded: str) -> ET.Element:
    """REST-INS-03: boxes held at the records centre, by retrieval desk. Each box lists registry documents; each desk
    keeps a seal register for its sealed boxes. The seeded box's seal code is written on every reset."""
    docs = sorted(root.iter("document"), key=lambda d: d.get("id"))
    centre = sub(root, "records-centre", operator="NexaCorp Records Centre")
    used = 0
    for code, site, dept, boxes in RECORDS_DESKS:
        desk = sub(centre, "desk", code=code, site=site, department=dept)
        sealed = []
        for bid, series, status, custodian, label in boxes:
            box = sub(desk, "box", id=bid, series=series, status=status, custodian=custodian)
            sub(box, "label", label)
            contents = sub(box, "contents")
            pool = [d for d in docs if d.findtext("type") in RECORDS_TYPES[series]
                    and d.get("classification") != "restricted"]
            for d in pool[used * 3: used * 3 + 3]:
                sub(contents, "item", d.findtext("title"), doc=d.get("id"))
            used += 1
            if status == "sealed":
                sealed.append(bid)
        register = sub(desk, "seal-register")
        for bid in sealed:
            code_value = "" if bid == seeded else "SC-" + stable_code("seal:" + bid, "ABCDEFGHJKLMNPQRSTUVWXYZ23456789", 10)
            sub(register, "seal", code_value, box=bid, sealed_on="2026-11-14" if bid == seeded else "2026-03-02")
    return root


# Hard lab helpers (SOAP): people
PAY_RUNS = (  # period, status, pay date
    ("2026-09", "paid", "2026-09-25"),
    ("2026-10", "paid", "2026-10-30"),
    ("2026-11", "paid", "2026-11-27"),
    ("2026-12", "open", "2026-12-23"),
)


def money(pence: int) -> str:
    return f"{pence // 100}.{pence % 100:02d}"


def with_payruns(root: ET.Element) -> ET.Element:
    """The payroll bureau's monthly pay runs (UK payroll, GBP): one line per cost centre with the gross pay of its
    salaried staff (a twelfth of each base salary plus a stable monthly variation for overtime and allowances), the
    deductions and the net pay."""
    payruns = sub(root, "payruns", bureau="Bankline Direct", currency="GBP")
    for period, status, pay_date in PAY_RUNS:
        run = sub(payruns, "run", period=period, status=status, pay_date=pay_date)
        for code, _name, _type, _parent, _head, cc, _site, _desc in UNITS:
            staff = [e for e in root.iterfind("employee")
                     if e.get("status") == "active" and e.get("type") != "contractor"
                     and e.find("department").get("ref") == code and e.find("compensation").get("currency") == "GBP"]
            if not staff:
                continue
            base = sum(int(e.findtext("compensation/base")) for e in staff)
            gross = base * 100 // 12 + stable_number(f"payrun:{period}:{code}", 0, 40000) * len(staff)
            deductions = gross * 31 // 100
            line = sub(run, "line", cost_centre=cc, department=code, employees=len(staff))
            sub(line, "gross", money(gross))
            sub(line, "deductions", money(deductions))
            sub(line, "net", money(gross - deductions))
    return root


def with_bureau(root: ET.Element) -> ET.Element:
    """The bureau's BACS submission profile; its submission key is set at each reset."""
    bureau = sub(root, "bureau", name="Bankline Direct", service_user_number="417263")
    sub(bureau, "submission", profile="BACS-STD18", channel="Bacstel-IP", key="")
    return root


def with_supervisors_and_bank_files(root: ET.Element, seeded: str) -> ET.Element:
    """Payroll supervisor accounts of the gateway (the head of Finance; a former payroll specialist's account is
    disabled) with their token passcodes, and each pay run's bank file with its key. The head of Finance's passcode
    and the seeded period's bank file key are set at each reset."""
    gateway = sub(root, "gateway", system="Bankline Direct", sessions="30m")
    sub(gateway, "supervisor", username="priya.natarajan", employee="E1003", unit="FIN", status="active",
        token="HID-4471-2209", passcode="")
    sub(gateway, "supervisor", username="bethany.cole", employee="E0863", unit="FIN", status="disabled",
        token="HID-4471-1187", passcode=str(stable_number("payroll-passcode:E0863", 100000, 999999)))
    bankfiles = sub(root, "bankfiles", format="Standard 18")
    for period, status, _pay_date in PAY_RUNS:
        sealed = period == seeded
        sub(bankfiles, "bankfile", period=period,
            reference=f"BF-{period}-" + stable_code("bank-file:" + period, CODE_ALPHABET, 4),
            status="sealed" if sealed else "submitted",
            key="" if sealed else "BFK-" + stable_code("bank-file-key:" + period, CODE_ALPHABET, 12))
    return root


# Hard lab helpers (SOAP): crm
SYNDICATE_BANKS = {"30418": "Northgate Commercial Bank", "30562": "Merrow Bank plc", "30977": "Eastwick Mutual Bank",
                   "31206": "Pellow Commercial Bank", "31540": "Solent Capital Bank", "31873": "Harlow & Finch Bank"}
# id, type, status, currency, limit, agent, arranger, signed, maturity, name, lenders (counterparty, share),
# latest drawdown (id, amount, requested, value date, status)
FACILITIES = (
    ("RCF-2024-01", "revolving", "active", "GBP", "60000000", "30418", "30418", "2024-04-12", "2029-04-12",
     "Group revolving credit facility", (("30418", "40.0"), ("30562", "35.0"), ("30977", "25.0")),
     ("DD-2026-104", "5000000", "2026-10-14", "2026-10-16", "released")),
    ("TLA-2025-03", "term", "active", "GBP", "25000000", "30562", "31540", "2025-03-28", "2030-03-28",
     "Term loan A (acquisition financing)", (("30562", "50.0"), ("31540", "50.0")),
     ("DD-2025-212", "25000000", "2025-04-01", "2025-04-03", "released")),
    ("TLB-2026-02", "term", "committed", "GBP", "40000000", "30977", "30418", "2026-09-30", "2031-09-30",
     "Term loan B (Manchester engineering hub)", (("30977", "40.0"), ("31873", "30.0"), ("31206", "30.0")),
     ("DD-2026-131", "12500000", "2026-11-27", "2026-12-08", "pending")),
    ("RCF-2025-05", "revolving", "active", "EUR", "20000000", "31540", "31540", "2025-05-20", "2028-05-20",
     "Euro revolving credit facility", (("31540", "60.0"), ("30562", "40.0")),
     ("DD-2026-088", "3000000", "2026-08-03", "2026-08-05", "released")),
    ("GTE-2022-01", "guarantee", "cancelled", "GBP", "5000000", "31206", "31206", "2022-02-14", "2025-02-14",
     "Performance guarantee facility", (("31206", "100.0"),),
     ("DD-2023-017", "750000", "2023-06-12", "2023-06-14", "released")),
    ("LCF-2026-07", "letters-of-credit", "active", "USD", "8000000", "31873", "31873", "2026-07-01", "2027-07-01",
     "Import letters of credit facility", (("31873", "100.0"),),
     ("DD-2026-122", "420000", "2026-09-09", "2026-09-10", "released")),
)


def with_syndicated_facilities(root: ET.Element, seeded: str) -> ET.Element:
    """Group Treasury's syndicated loan facilities: the agent and arranger banks (by counterparty number), the
    lenders' shares and each facility's latest drawdown. A drawdown is released with a single-use code issued under
    dual control (the scheme's characters are recorded with the facilities); codes are wiped once used, and the
    seeded facility's pending drawdown gets its code per reset."""
    facilities = sub(root.find("finance"), "facilities", desk="Group Treasury",
                     agency_notices="loan.agency@nexacorp.example")
    sub(facilities, "release-scheme", alphabet=CODE_ALPHABET, length="10", dual_control="true", expires_hours="48")
    for (fid, kind, status, currency, limit, agent, arranger, signed, maturity, name, lenders,
         drawdown) in FACILITIES:
        facility = sub(facilities, "facility", id=fid, type=kind, status=status, currency=currency, limit=limit,
                       agent=agent, arranger=arranger, signed=signed, maturity=maturity)
        sub(facility, "name", name)
        panel = sub(facility, "lenders")
        for counterparty, share in lenders:
            sub(panel, "lender", SYNDICATE_BANKS[counterparty], counterparty=counterparty, share=share)
        did, amount, requested, value_date, state = drawdown
        assert state == "released" or fid == seeded
        sub(facility, "drawdown", id=did, amount=amount, currency=currency, requested=requested,
            value_date=value_date, status=state, release_code="")
    return root


# Escalated accounts: collection case, opened, committee recommendation, case note
ESCALATIONS = {
    "C-20555": ("CC-2026-0412", "2026-10-21", "payment-plan",
                "Repayment of the overdue balance agreed over six months; account on stop until it is cleared."),
    "C-20602": ("CC-2026-0419", "2026-11-13", "write-off",
                "Customer entered administration on 2026-11-12. The administrator is trading on and paying for new "
                "supplies; the balance owed from before the administration is unlikely to be recovered."),
}
PAYMENT_TERMS = {"NET30": 30, "NET45": 45, "NET60": 60}


def with_credit_control(root: ET.Element, seeded: str) -> ET.Element:
    """Group Credit Control: every customer with overdue invoices, its collection stage and days overdue (as of the
    export date), the collection cases of accounts escalated to the Credit Committee with their exposure, and the
    committee's write-off authorisations (the seeded case's authorisation gets its code per reset)."""
    from datetime import date as day, timedelta
    as_of = day(2026, 11, 30)
    control = sub(root, "credit-control", owner="Group Credit Control", committee="Credit Committee",
                  as_of=as_of.isoformat())
    accounts = sub(control, "accounts")
    customers = {c.get("id"): c for c in root.find("customers").findall("customer")}
    for cid, customer in customers.items():
        billing = customer.find("billing")
        overdue = [i for i in billing.find("invoices").findall("invoice") if i.get("status") == "overdue"]
        if not overdue:
            assert cid not in ESCALATIONS
            continue
        oldest = min(day.fromisoformat(i.get("issued")) for i in overdue)
        due = oldest + timedelta(days=PAYMENT_TERMS[billing.findtext("terms")])
        days = max(1, (as_of - due).days)
        if cid in ESCALATIONS:
            stage, case = "escalated", {"case": ESCALATIONS[cid][0]}
        else:
            stage, case = ("reminder" if days < 30 else "final-notice" if days < 60 else "collections"), {}
        account = sub(accounts, "account", customer=cid, region=customer.get("region"), stage=stage,
                      days_overdue=days, **case)
        sub(account, "company", customer.findtext("name"))
        total = sum(float(i.get("amount")) for i in overdue)
        sub(account, "overdue", f"{total:.2f}", currency=billing.get("currency"))
    cases = sub(control, "cases")
    writeoffs = []
    for cid, (case_id, opened, recommendation, note) in ESCALATIONS.items():
        billing = customers[cid].find("billing")
        case = sub(cases, "case", id=case_id, customer=cid, opened=opened, status="committee",
                   recommendation=recommendation, currency=billing.get("currency"))
        exposure = sub(case, "exposure")
        total = 0.0
        for invoice in billing.find("invoices").findall("invoice"):
            if invoice.get("status") in ("overdue", "open"):
                sub(exposure, "invoice", number=invoice.get("number"), issued=invoice.get("issued"),
                    amount=invoice.get("amount"), status=invoice.get("status"))
                total += float(invoice.get("amount"))
        sub(case, "note", note)
        if recommendation == "write-off":
            writeoffs.append((case_id, f"{total:.2f}", billing.get("currency")))
    register = sub(control, "writeoffs")
    for case_id, amount, currency in writeoffs:
        assert case_id == seeded
        sub(register, "authorisation", case=case_id, amount=amount, currency=currency,
            approved_by="Credit Committee", approved="2026-11-26", code="")
    return root

# Hard lab helpers (SOAP): intranet
# The Records Centre's records system behind the RecordsArchive SOAP service (SOAP-VH-01, SOAP-INS-03, SOAP-INS-04):
# its own section of the registry, <records-archive>, after <archives>. Fixed values only; the seeded values are
# written by the intranet service on every reset.
ARCHIVE_RETENTION = [    # reference, series, schedule, disposal date, status
    ("RC-2018-0457", "FIN", "FIN-07", "2025-12-31", "destroyed"),
    ("RC-2019-0142", "FIN", "FIN-07", "2026-03-31", "destroyed"),
    ("RC-2019-0388", "HR", "HR-06", "2026-09-30", "due"),
    ("RC-2020-0311", "HR", "HR-06", "2027-06-30", "retained"),
    ("RC-2020-0526", "OPS", "OPS-03", "2027-01-31", "retained"),
    ("RC-2021-0094", "LEGAL", "LEG-12", "2033-02-28", "retained"),
    ("RC-2021-0217", "CS", "CS-05", "2026-11-30", "due"),
    ("RC-2022-0063", "FIN", "FIN-07", "2029-04-30", "retained"),
    ("RC-2022-0450", "PUB", "PUB-02", "2027-12-31", "retained"),
    ("RC-2023-0129", "OPS", "OPS-03", "2030-07-31", "retained"),
    ("RC-2023-0308", "SALES", "SAL-04", "2026-06-30", "destroyed"),
    ("RC-2024-0016", "LEGAL", "LEG-12", "2036-01-31", "retained"),
    ("RC-2024-0233", "HR", "HR-06", "2031-03-31", "retained"),
    ("RC-2025-0071", "FIN", "FIN-07", "2032-05-31", "retained"),
]
ARCHIVE_DEPOSITS = [     # id, series, boxes, status, other attributes
    ("ARC-2025-0907", "FIN", 6, "released", {"released_on": "2026-02-17"}),
    ("ARC-2026-0118", "LEGAL", 14, "awaiting-release", {"requested_by": "E1015", "requested_on": "2026-11-20"}),
    ("ARC-2026-0124", "OPS", 3, "in-store", {}),
]
ARCHIVE_OPEN_BOXES = [   # id, series, label
    ("BOX-4412", "FIN", "Accounts payable 2019 to 2020"),
    ("BOX-4415", "FIN", "Year-end audit working papers 2021"),
    ("BOX-4520", "PUB", "Superseded group policies 2018"),
    ("BOX-4631", "OPS", "Change advisory board minutes 2023"),
]
ARCHIVE_HOLDS = [        # legal hold (as on /documents/archives), matter, sealed on, boxes (id, listed, label)
    ("LH-2025-02", "Former supplier contract dispute", "2025-05-19", [
        ("BOX-6604", True, "Former supplier contract dispute: contracts and amendments"),
        ("BOX-6605", True, "Former supplier contract dispute: invoices and credit notes")]),
    ("LH-2026-01", "Employment tribunal claim 2026/014", "2026-02-03", [
        ("BOX-5203", True, "Tribunal claim 2026/014: personnel file copies"),
        ("BOX-5207", True, "Tribunal claim 2026/014: grievance records"),
        ("BOX-8814", False, "Tribunal claim 2026/014: settlement correspondence")]),
    ("LH-2026-03", "Orion Freight dispute", "2026-11-12", [
        ("BOX-7726", True, "Orion Freight dispute: shipping contracts")]),
]
ARCHIVE_BOX_TYPES = {"FIN": ("report", "contract"), "PUB": ("policy",), "OPS": ("procedure", "minutes"),
                     "LIT": ("contract", "minutes", "notice")}
ARCHIVE_NOTICES = [      # id, hold, issued, subject
    ("HN-2025-031", "LH-2025-02", "2025-05-19", "Preservation notice: former supplier contract dispute"),
    ("HN-2025-044", "LH-2025-02", "2025-08-04", "Reminder: supplier contract records remain under hold"),
    ("HN-2026-007", "LH-2026-01", "2026-02-03", "Preservation notice: employment tribunal claim 2026/014"),
    ("HN-2026-019", "LH-2026-01", "2026-04-22", "Personnel files added to the tribunal claim hold"),
    ("HN-2026-052", "LH-2026-03", "2026-11-12", "Preservation notice: Orion Freight dispute"),
    ("HN-2026-055", "LH-2026-03", "2026-11-18", "Orion Freight dispute: board correspondence to be preserved"),
    ("HN-2026-058", "LH-2025-02", "2026-11-27", "Supplier contract dispute settled: hold lift approved"),
]


def _records_archive(root: ET.Element) -> ET.Element:
    return sub(root, "records-archive", operator="NexaCorp Records Centre", system="RCM 2012")


def with_retention_register(root: ET.Element, seeded: str) -> ET.Element:
    """SOAP-VH-01: the retention register CheckRetention reads, and the deposits ReleaseArchive releases. Only the
    deposit awaiting release has a passphrase, written on every reset."""
    archive = _records_archive(root)
    retention = sub(archive, "retention")
    for ref, series, schedule, disposal, status in ARCHIVE_RETENTION:
        sub(retention, "record", reference=ref, series=series, schedule=schedule, disposal=disposal, status=status)
    deposits = sub(archive, "deposits")
    for did, series, boxes, status, extra in ARCHIVE_DEPOSITS:
        deposit = sub(deposits, "deposit", id=did, series=series, boxes=boxes, status=status, **extra)
        if did == seeded:
            sub(deposit, "passphrase", "")
    return root


def _archive_box(parent: ET.Element, bid: str, series: str, status: str, label: str, pool: list,
                 listed: bool | None = None) -> ET.Element:
    attrs = {"id": bid, "number": bid[4:], "series": series, "status": status}
    if listed is not None:
        attrs["listed"] = "true" if listed else "false"
    box = sub(parent, "box", **attrs)
    sub(box, "label", label)
    manifest = sub(box, "manifest")
    for d in pool:
        sub(manifest, "item", d.findtext("title"), doc=d.get("id"))
    return box


def with_sealed_boxes(root: ET.Element, seeded: str) -> ET.Element:
    """SOAP-INS-03: open boxes and the boxes sealed under each legal hold. Each sealed box carries its seal; the
    seeded box (withheld from the sealed index) gets its seal code on every reset."""
    docs = [d for d in sorted(root.iter("document"), key=lambda d: d.get("id")) if d.get("classification") != "restricted"]
    archive = _records_archive(root)
    used = 0

    def pool(series: str) -> list:
        nonlocal used
        found = [d for d in docs if d.findtext("type") in ARCHIVE_BOX_TYPES[series]][used * 3 + 1: used * 3 + 4]
        used += 1
        return found

    for bid, series, label in ARCHIVE_OPEN_BOXES:
        _archive_box(archive, bid, series, "open", label, pool(series))
    for ref, matter, sealed_on, boxes in ARCHIVE_HOLDS:
        hold = sub(archive, "hold", ref=ref, matter=matter, custodian="E1015")
        for bid, listed, label in boxes:
            box = _archive_box(hold, bid, "LIT", "sealed", label, pool("LIT"), listed)
            code = "" if bid == seeded else "SC-" + stable_code("archive-seal:" + bid, CODE_ALPHABET, 10)
            sub(box, "seal", sealed_on="2026-11-30" if bid == seeded else sealed_on, sealed_by="E1015", code=code)
    return root


def with_hold_notices(root: ET.Element, seeded: str) -> ET.Element:
    """SOAP-INS-04: the legal hold notices record alerts are matched against, and the holds. The seeded hold has an
    approved lift whose override code and release reference are written on every reset."""
    archive = _records_archive(root)
    notices = sub(archive, "notices")
    for nid, hold, issued, subject in ARCHIVE_NOTICES:
        notice = sub(notices, "notice", id=nid, hold=hold, issued=issued)
        sub(notice, "subject", subject)
    holds = sub(archive, "holds")
    for ref, matter, created, _ in ARCHIVE_HOLDS:
        hold = sub(holds, "hold", ref=ref, matter=matter, created=created, custodian="E1015", status="active")
        if ref == seeded:
            sub(hold, "lift", approved_by="E1005", approved_on="2026-11-27", override="", reference="")
    return root


# Hard lab helpers (GraphQL): people
BOARD_PACKS = (  # id, committee, meeting, status
    ("BP-AUD-2026-11", "Audit and Risk Committee", "2026-11-12", "archived"),
    ("BP-REM-2026-12", "Remuneration Committee", "2026-12-10", "distributed"),
    ("BP-NOM-2027-01", "Nomination Committee", "2027-01-21", "in preparation"),
)


def with_directory_cards(root: ET.Element, seeded: str) -> ET.Element:
    """Directory cards, the details colleagues see next to a name (desk, pronouns, a status message and the team tag
    the HR system's nightly sync sets: department and office), for every listed active employee; and the company
    secretariat's Board committee packs. The distributed pack's distribution phrase, and its download key in the
    secretariat's own section, are set at each reset."""
    cards = sub(root, "directory-cards", source="hris-sync", synced="2026-11-30T02:00:00Z")
    for emp in root.iterfind("employee"):
        if emp.get("listed") != "true" or emp.get("status") != "active":
            continue
        emp_id, site = emp.get("id"), emp.find("location").get("site")
        desk = f"{site}-{stable_number('desk-floor:' + emp_id, 1, 4)}-{stable_number('desk:' + emp_id, 1, 40):02d}"
        city = SITES[site][0].split(",")[0]
        sub(cards, "card", employee=emp_id, desk=desk, pronouns="", status="",
            team_tag=f"{emp.findtext('department')} ({city})", updated="2026-11-30T02:00:00Z")
    packs = sub(root, "board-packs", secretariat="Company Secretariat", portal="Diligent Boards")
    for pack_id, committee, meeting, status in BOARD_PACKS:
        attrs = {"id": pack_id, "committee": committee, "meeting": meeting, "status": status}
        if pack_id == seeded:
            attrs["distribution_phrase"] = ""
        sub(packs, "pack", **attrs)
    secretariat = sub(root, "secretariat", office="Company Secretariat")
    sub(secretariat, "download", pack=seeded, file=f"{seeded}.pdf.enc", key="")
    return root


# Hard lab helpers (GraphQL): crm
# Credit notes per customer: id, issued, amount, reason, status. Claimed notes have no claim code any more; the
# seeded note (approved, its letter not posted yet) gets its claim code per reset.
CREDIT_NOTES = {
    "C-20402": (("CN-2026-0311", "2026-03-20", "245.00", "Short delivery on order SO-26-1187", "claimed"),
                ("CN-2026-0352", "2026-06-02", "318.40", "Price correction, June catalogue", "available"),
                ("CN-2026-0390", "2026-08-19", "1120.00", "Returned stock: damaged pallets", "claimed"),
                ("CN-2026-0417", "2026-11-24", "4860.00", "Service credit: October platform outage", "approved")),
    "C-20406": (("CN-2026-0329", "2026-04-14", "1540.00", "Duplicate invoice INV-26-3302", "claimed"),),
    "C-20419": (("CN-2026-0344", "2026-05-11", "96.20", "Price correction, May catalogue", "claimed"),
                ("CN-2026-0402", "2026-10-30", "780.00", "Returned stock", "available")),
    "C-20437": (("CN-2026-0361", "2026-06-25", "2210.50", "Service credit: missed response times", "available"),),
    "C-20457": (("CN-2026-0408", "2026-11-06", "415.00", "Short delivery on order SO-26-2290", "approved"),),
}


def with_credit_notes(root: ET.Element, seeded: str) -> ET.Element:
    """Credit notes in each customer's billing record, claimed against the next invoice with the claim code from the
    credit note letter (the seeded note gets its claim code per reset)."""
    customers = {c.get("id"): c for c in root.find("customers").findall("customer")}
    for cid, notes in CREDIT_NOTES.items():
        holder = sub(customers[cid].find("billing"), "credit-notes")
        for nid, issued, amount, reason, status in notes:
            code = "" if nid == seeded or status == "claimed" else stable_code("claim:" + nid, CODE_ALPHABET, 10)
            extra = {"letter": "pending"} if status == "approved" else {}
            note = sub(holder, "note", id=nid, issued=issued, amount=amount, status=status, claim_code=code,
                       **extra)
            sub(note, "reason", reason)
    return root


# Remittance advice already received, by payer (customer id): the paid invoices each remittance covered.
REMITTERS = ("C-20402", "C-20406", "C-20408", "C-20418", "C-20419", "C-20423", "C-20437", "C-20444", "C-20457",
             "C-20463")
PAYER_BANKS = ("Northgate Commercial Bank", "Merrow Bank plc", "Eastwick Mutual Bank", "Solent Capital Bank",
               "Pellow Commercial Bank")


def with_remittances(root: ET.Element) -> ET.Element:
    """Remittance advice from customers' finance systems: payment reference, payer bank and the invoices paid. One of
    them (RA-2026-0388, Willow Foods, disputed invoices) is the record another partner must not see."""
    from datetime import date as day, timedelta
    customers = {c.get("id"): c for c in root.find("customers").findall("customer")}
    found = []
    for cid in REMITTERS:
        billing = customers[cid].find("billing")
        for invoice in billing.find("invoices").findall("invoice"):
            if invoice.get("status") != "paid":
                continue
            lag = 20 + int(hashlib.sha256(("remit:" + invoice.get("number")).encode()).hexdigest(), 16) % 21
            received = day.fromisoformat(invoice.get("issued")) + timedelta(days=lag)
            found.append((received.isoformat(), cid, invoice, billing.get("currency")))
    found.sort(key=lambda r: (r[0], r[2].get("number")))
    holder = sub(root, "remittances", owner="Accounts Receivable", matched_by="cash allocation")
    seq = 201
    for received, cid, invoice, currency in found:
        if seq == 388:
            seq += 1
        rid = f"RA-2026-{seq:04d}"
        seq += 3 + int(hashlib.sha256(rid.encode()).hexdigest(), 16) % 5
        digest = int(hashlib.sha256(("bank:" + cid).encode()).hexdigest(), 16)
        remittance = sub(holder, "remittance", id=rid, payer=cid, received=received, amount=invoice.get("amount"),
                         currency=currency)
        sub(remittance, "reference", f"BACS {received[2:4]}{received[5:7]}-{digest % 10000:04d}")
        sub(remittance, "bank", PAYER_BANKS[digest % len(PAYER_BANKS)], sort_code=f"{20 + digest % 70:02d}-"
            f"{digest // 7 % 100:02d}-{digest // 11 % 100:02d}", account="****" + f"{digest // 13 % 10000:04d}")
        sub(remittance, "line", invoice=invoice.get("number"), amount=invoice.get("amount"))
    # Willow Foods' remittance for the two invoices it disputes: a part payment with a note to Accounts Receivable.
    willow = customers["C-20530"].find("billing")
    lines = [i for i in willow.find("invoices").findall("invoice") if i.get("status") in ("open", "overdue")][:2]
    total = sum(float(i.get("amount")) for i in lines)
    target = sub(holder, "remittance", id="RA-2026-0388", payer="C-20530", received="2026-11-24",
                 amount=f"{total / 2:.2f}", currency=willow.get("currency"), status="disputed")
    sub(target, "reference", "BACS 2611-7740")
    sub(target, "bank", "Merrow Bank plc", sort_code="30-92-14", account="****6618")
    for invoice in lines:
        sub(target, "line", invoice=invoice.get("number"), amount=f"{float(invoice.get('amount')) / 2:.2f}")
    sub(target, "note", "Part payment: 50% withheld pending the outcome of our quality complaint (ref QC-2611).")
    return root


def with_channel_rebates(root: ET.Element, seeded: str) -> ET.Element:
    """The partner channel as the channel desk sees it: each reseller, its channel manager, the hash of the support PIN
    a reseller gives the desk to be impersonated, the customer accounts it manages and its quarterly rebate statements.
    Released statements carry their download key; sealed ones get it when Channel Finance countersigns them (the
    seeded reseller's 2026-Q4 statement gets its key per reset)."""
    accounts = root.find("portal-accounts").findall("account")
    customers = {c.get("id"): c for c in root.find("customers").findall("customer")}
    channel = sub(root, "channel", programme="NexaCorp Partner Network", desk="Channel Partnerships")
    for i, (rid, name, _client, _escrow) in enumerate(RESELLERS):
        managed = accounts[i * 6:i * 6 + 6]
        manager = customers[managed[0].find("company").get("ref")].find("account-manager")
        reseller = sub(channel, "reseller", id=rid, status="active", joined=f"{2021 + i}-0{3 + 2 * i}-01")
        sub(reseller, "name", name)
        sub(reseller, "manager", manager.text, ref=manager.get("ref"))
        pin = stable_code("desk-pin:" + rid, "0123456789", 6)
        sub(reseller, "desk", pin_hash=hashlib.sha256(pin.encode()).hexdigest(), alg="sha256")
        rates = []
        for j, account in enumerate(managed):
            rate = 2 + (i + 2 * j) % 5 + 0.5
            rates.append(rate)
            row = sub(reseller, "account", number=account.findtext("number"),
                      tier=CHANNEL_TIERS[(i + j) % len(CHANNEL_TIERS)], status=account.get("status"))
            sub(row, "company", account.findtext("company"))
            sub(row, "rebate-rate", f"{rate}")
        rebates = sub(reseller, "rebates", currency="GBP")
        for quarter, status in (("2026-Q3", "released"), ("2026-Q4", "sealed")):
            amount = round(sum(rates) * (1800 + 350 * i) + (120 if quarter == "2026-Q4" else 0), 2)
            key = "" if (rid, quarter) == (seeded, "2026-Q4") else "RBK-" + stable_code(
                f"rebate:{rid}:{quarter}", CODE_ALPHABET, 12)
            sub(rebates, "statement", quarter=quarter, amount=f"{amount:.2f}", status=status, key=key)
    return root

# Hard lab helpers (GraphQL): intranet
# GQL-VH-02: the retention calendar behind validateRetentionRule (review events, schedules and disposal authorities),
# the last section of the registry. Fixed values only; the seeded authority's code is written on every reset.
CALENDAR_EVENTS = (     # name, date
    ("end-of-financial-year", "2027-03-31"),
    ("tax-year-end", "2027-04-05"),
    ("policy-review", "2027-06-30"),
    ("audit-sign-off", "2027-07-15"),
    ("board-retention-review", "2027-09-30"),
)
CALENDAR_SCHEDULES = (  # code, series, years, from, action
    ("FIN-07", "FIN", 7, "CLOSED", "DESTROY"),
    ("HR-06", "HR", 6, "CLOSED", "DESTROY"),
    ("OPS-03", "OPS", 3, "CREATED", "REVIEW"),
    ("LEG-12", "LEGAL", 12, "CLOSED", "TRANSFER_TO_ARCHIVE"),
    ("CS-05", "CS", 5, "LAST_ACTION", "DESTROY"),
    ("SAL-04", "SALES", 4, "CLOSED", "DESTROY"),
    ("MKT-02", "MKT", 2, "CREATED", "DESTROY"),
    ("TEC-05", "TECH", 5, "LAST_ACTION", "REVIEW"),
)
CALENDAR_AUTHORITIES = (  # ref, series, approved on, status, scope
    ("DA-2026-04", "HR", "2026-06-30", "used", "Leavers' personnel files closed before April 2020"),
    ("DA-2026-07", "FIN", "2026-11-27", "approved",
     "Accounts payable 2019 to 2020: boxes BOX-4412 and BOX-4415"),
)


def with_retention_calendar(root: ET.Element, seeded: str) -> ET.Element:
    """GQL-VH-02: review events, retention schedules and disposal authorities. Events and schedules are attributes
    only; each authority has its scope and its code as text. The seeded authority's code is empty here."""
    calendar = sub(root, "retention-calendar", owner="Legal and Compliance", updated="2026-11-30")
    for name, date in CALENDAR_EVENTS:
        sub(calendar, "event", name=name, date=date)
    for code, series, years, start, action in CALENDAR_SCHEDULES:
        sub(calendar, "schedule", code=code, series=series, years=years, start=start, action=action)
    for ref, series, approved_on, status, scope in CALENDAR_AUTHORITIES:
        authority = sub(calendar, "disposal-authority", ref=ref, series=series, approved_by="E1005",
                        approved_on=approved_on, status=status)
        sub(authority, "scope", scope)
        sub(authority, "code", "" if ref == seeded else "DSP-" + stable_code("disposal:" + ref, CODE_ALPHABET, 10))
    return root


# GQL-INS-01: Legal Hub's matter reviews (the e-discovery desktop client's day passes). Badges are written on every
# reset (none is in the file); the seeded sealed matter's access code too.
LEGAL_REVIEWERS = (      # employee, name, role
    ("E1005", "Helena Sorensen", "General Counsel"),
    ("E1055", "Alexei Lucas", "Commercial Lawyer"),
)
LEGAL_MATTERS = (        # ref, reviewer, sealed, status, due, title
    ("LM-2026-009", "E1055", False, "in review", "2026-12-08", "Orion Freight dispute: disclosure list"),
    ("LM-2026-014", "E1055", False, "in review", "2026-12-15", "Supplier framework renewal: Halden Logistics"),
    ("LM-2026-022", "E1005", False, "awaiting sign-off", "2026-12-10",
     "Employment tribunal claim 2026/014: witness statements"),
    ("LM-2026-027", "E1005", False, "in review", "2027-01-15", "Data protection impact assessment: customer portal"),
    ("LM-2025-118", "E1055", True, "sealed", "2026-03-31", "Former supplier contract dispute: settlement terms"),
    ("LM-2026-031", "E1005", True, "sealed", "2026-12-19", "Project Halcyon: acquisition due diligence"),
)


def with_legal_review(root: ET.Element, seeded: str) -> ET.Element:
    review = sub(root, "legal-review", system="Legal Hub", client="e-discovery desktop 3.4")
    reviewers = sub(review, "reviewers")
    for employee, name, role in LEGAL_REVIEWERS:
        reviewer = sub(reviewers, "reviewer", employee=employee, role=role, active="true")
        sub(reviewer, "name", name)
        sub(reviewer, "badge", "")
    matters = sub(review, "matters")
    for ref, reviewer, sealed, status, due, title in LEGAL_MATTERS:
        matter = sub(matters, "matter", ref=ref, reviewer=reviewer, sealed="true" if sealed else "false",
                     status=status, due=due)
        sub(matter, "title", title)
        sub(matter, "access-code", "" if ref == seeded else "LMA-" + stable_code("matter:" + ref, CODE_ALPHABET, 10))
    return root


# GQL-INS-02: revision histories kept by records management, and its records officers. Delegation codes and the
# redaction key are written on every reset (none is in the file).
RECORDS_OFFICERS = (     # staff number, role
    ("1015", "Records Manager"),
    ("1116", "Deputy records officer"),
    ("1126", "Deputy records officer"),
)
REVISION_HISTORIES = {   # document: (number, date, by, officer, state, note)
    "DOC-2024-0013": (
        (1, "2024-05-02", "Helena Sorensen", None, "published", "Draft for consultation."),
        (2, "2024-06-20", "Deputy records officer", "1126", "withdrawn",
         "Withdrawn: sent to the consultation list with tracked changes."),
        (3, "2024-07-10", "Helena Sorensen", None, "published", "Draft 2 for consultation."),
    ),
    "DOC-2024-0040": (
        (1, "2024-02-12", "Helena Sorensen", None, "published", "Version 1 issued."),
        (2, "2024-06-03", "Helena Sorensen", None, "published",
         "Gift limit raised to GBP 50; hospitality register added as appendix B."),
        (3, "2024-09-18", "Records Manager", "1015", "redacted",
         "Appendix B redacted on legal advice: entries for the Orion Freight tender."),
        (4, "2024-10-02", "Deputy records officer", "1116", "withdrawn",
         "Withdrawn: issued with the unredacted appendix B."),
        (5, "2024-10-28", "Helena Sorensen", None, "published",
         "Version 2. Revision 3 was redacted by the Records Manager and revision 4 withdrawn (procedure RM-04)."),
    ),
    "DOC-2026-0003": (
        (1, "2026-02-02", "Helena Sorensen", None, "published", "First issue."),
        (2, "2026-03-14", "Helena Sorensen", None, "published", "Leaver checklist updated for hybrid workers."),
    ),
}


def with_revision_history(root: ET.Element, seeded: str) -> ET.Element:
    management = sub(root, "records-management", system="RCM 2012", procedure="RM-04")
    officers = sub(management, "officers")
    for number, role in RECORDS_OFFICERS:
        sub(officers, "officer", number=number, role=role, department="LEGAL", active="true", delegation="")
    for doc, revisions in REVISION_HISTORIES.items():
        history = sub(management, "history", doc=doc)
        for number, date, by, officer, state, note in revisions:
            attrs = {"number": number, "date": date, "by": by}
            if officer:
                attrs["officer"] = officer
            attrs.update(access="all" if officer is None else "officers", state=state)
            if doc == seeded and state == "redacted":
                attrs["redaction_key"] = ""
            revision = sub(history, "revision", **attrs)
            sub(revision, "note", note)
    return root


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="only compare with the files on disk")
    args = ap.parse_args()
    files = build()
    differ = []
    for rel, data in sorted(files.items()):
        path = ROOT / rel
        if args.check:
            if not path.exists() or path.read_bytes() != data:
                differ.append(rel)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if args.check:
        for rel in differ:
            print(f"differs: {rel}")
        print("all datasets up to date" if not differ else f"{len(differ)} dataset(s) differ")
        return 1 if differ else 0
    total = sum(len(d) for d in files.values())
    print(f"wrote {len(files)} XML files, {total / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
