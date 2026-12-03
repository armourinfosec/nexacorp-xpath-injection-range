#!/usr/bin/env python3
"""Generate docs/lab-catalog.md and the README lab table from labs/*/lab-manifest.yaml.

    python3 tools/generate_lab_catalog.py           # write docs/lab-catalog.md and update README.md
    python3 tools/generate_lab_catalog.py --check   # exit 1 when either file is out of date

Needs PyYAML (python3 -m pip install pyyaml).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
README_START = "<!-- lab-table:start -->"
README_END = "<!-- lab-table:end -->"
ENGINE_LABEL = {"people": "libxml2 (lxml)", "crm": "JDK JAXP", "intranet": "PHP DOMXPath"}
API_LABEL = {"rest": "REST", "soap": "SOAP", "graphql": "GraphQL"}



HIDDEN_PARAMETER_LEVELS = ("Very Hard", "Insane")


def parameter(m: dict) -> str:
    """Very Hard and Insane labs do not name their vulnerable parameter (templates/hard-labs.md)."""
    if m["difficulty"] in HIDDEN_PARAMETER_LEVELS:
        return "found as part of the lab"
    return f"`{esc(m['application']['vulnerable_parameter'])}`"


def category(m: dict) -> str:
    """An API lab's category is its API; the technique it teaches follows it."""
    return f"{m['category']} · {m['technique']}" if m.get("technique") else m["category"]


def load() -> list[dict]:
    labs = [yaml.safe_load(p.read_text()) for p in sorted(ROOT.glob("labs/*/lab-manifest.yaml"))]
    return sorted(labs, key=lambda m: m["number"])


def esc(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def readme_table(labs: list[dict]) -> str:
    rows = ["| # | Lab | Category | Difficulty | Feature (route) | Engine |", "|---|---|---|---|---|---|"]
    for m in labs:
        rows.append(f"| {m['code']} | {esc(m['title'])} | {category(m)} | {m['difficulty']} | "
                    f"{esc(m['application']['feature'])} (`{esc(m['application']['route'])}`) | "
                    f"{ENGINE_LABEL[m['engine']['service']]} |")
    return "\n".join(rows)


def catalog(labs: list[dict]) -> str:
    out = ["# Lab catalogue", "",
           "Generated from `labs/*/lab-manifest.yaml` by `tools/generate_lab_catalog.py`. Do not edit by hand.", "",
           f"{len(labs)} labs. Every lab uses **CWE-643** (Improper Neutralization of Data within XPath Expressions) "
           "and runs on an XPath **1.0** engine. Completion is observed from NexaCorp Portal's behaviour, never from "
           "the text you typed.", "",
           "| # | Code · lab id | Title | Category | Difficulty | Route | Vulnerable parameter | XML data source | "
           "XPath engine | Completion |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for m in labs:
        e = m["engine"]
        out.append(
            f"| {m['number']} | {m['code']} · `{m['id']}` | {esc(m['title'])} | {category(m)} ({m['category_section']}) | "
            f"{m['difficulty']} | `{esc(m['application']['route'])}` | {parameter(m)} | "
            f"`{m['xml']['data_source']}` | {e['name']} {e['version']} via {esc(e['binding'])} · XPath {e['xpath_version']} | "
            f"{esc(m['completion']['condition'])} |")
    for m in labs:
        e = m["engine"]
        out += ["", f"## {m['code']} · {m['title']}", "",
                f"*{category(m)} · {m['difficulty']} · {m['cwe']['primary']} · lab id `{m['id']}`*", "",
                m["scenario"], "", f"**Objective.** {m['objective']}", "",
                "| Fact | Value |", "|---|---|",
                *([f"| API | {API_LABEL[m['api']]} · `{esc(m['api_entry']['endpoint'])}` "
                   f"({esc(m['api_entry']['description'])}); documentation `{m['api_entry']['docs']}` |",
                   f"| Technique | {m['technique']} |"] if m.get("api") else []),
                f"| Feature | {esc(m['application']['feature'])} |",
                f"| Route | `{esc(m['application']['route'])}` ({m['application']['method']}) |",
                f"| Vulnerable parameter | {parameter(m)} |",
                f"| XML data source | `{m['xml']['data_source']}` (root `{m['xml']['document_root']}`) |",
                f"| XPath engine | {e['name']} {e['version']}, {esc(e['binding'])} {esc(e['binding_version'])}, XPath {e['xpath_version']} |",
                f"| Variable binding | {'supported (used by the secure version)' if e['variable_binding'] else 'not supported by this engine'} |",
                f"| Completion | {esc(m['completion']['condition'])} |",
                f"| Evidence | {esc(m['completion']['evidence'])} |",
                f"| Secure implementation | `{m['secure_implementation']['reference']}`: {esc(m['secure_implementation']['summary'])} |",
                f"| Regression test | `{m['regression_test']}` |",
                "", "**Learning objectives**", ""]
        out += [f"- {x}" for x in m["learning_objectives"]]
        out += ["", "**Prerequisites**", ""] + [f"- {x}" for x in m["prerequisites"]]
        out += ["", "**XPath built**", "", "```text", f"vulnerable: {m['xpath']['vulnerable_template']}",
                f"secure:     {m['xpath']['secure_template']}", "```", "",
                "**Source to sink**", ""] + [f"{i}. {s}" for i, s in enumerate(m["source_to_sink"], 1)]
        out += ["", f"**Root cause.** {m['root_cause']}", "", "**Remediation**", ""]
        out += [f"- {x}" for x in m["remediation"]]
        out += ["", "**Reset**", ""] + [f"{i}. {s}" for i, s in enumerate(m["reset"]["procedure"], 1)]
        out += ["", f"Walkthrough: [`labs/{m['id']}/walkthrough.md`](../labs/{m['id']}/walkthrough.md)"]
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    labs = load()
    cat_path = ROOT / "docs" / "lab-catalog.md"
    readme_path = ROOT / "README.md"
    new_cat = catalog(labs)
    readme = readme_path.read_text() if readme_path.exists() else ""
    new_readme = readme
    if README_START in readme and README_END in readme:
        head, rest = readme.split(README_START, 1)
        _, tail = rest.split(README_END, 1)
        new_readme = f"{head}{README_START}\n{readme_table(labs)}\n{README_END}{tail}"
    if args.check:
        stale = []
        if not cat_path.exists() or cat_path.read_text() != new_cat:
            stale.append("docs/lab-catalog.md")
        if new_readme != readme:
            stale.append("README.md")
        print("catalogue up to date" if not stale else "out of date: " + ", ".join(stale))
        return 1 if stale else 0
    cat_path.parent.mkdir(exist_ok=True)
    cat_path.write_text(new_cat)
    if new_readme != readme:
        readme_path.write_text(new_readme)
    print(f"wrote docs/lab-catalog.md ({len(labs)} labs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
