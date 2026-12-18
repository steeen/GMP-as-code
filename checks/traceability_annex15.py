"""Branch 3, node N8: builds traceability_annex15.csv (paragraph -> requirement -> DMN decision -> reference function -> cases).

Everything is found in code, never typed by hand:
  paragraph           first column of source/annex15_extract.md, cited in register source.paragraph
  requirement         register/annex15.yaml
  DMN decision        <decision name="..."> elements in rules/a15_*.dmn whose name starts with the requirement id; for a
                      requirement with form company_method also the shared "CM-1 ..." decisions
  reference function  the function decorated with _register(Spec("<id>", ...)) in reference/annex15.py (static parse)
  case ids            tests/annex15_cases.yaml, with the verdict from checks/comparison_annex15.csv

One row per (paragraph, requirement) pair, in extract order. Exit code 1 if (same failure rules as branch 2)
  - an executable requirement lacks a paragraph, a DMN decision, a reference function or a test case;
  - the reference function name differs from the register's decision name;
  - a case of the requirement failed or is missing in the comparison;
  - a non-executable requirement has a DMN decision, a reference function or cases, or no implementation note;
  - a paragraph of the extract is cited by no requirement, or a cited paragraph is not in the extract.
"""
from __future__ import annotations

import ast
import csv
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
REGISTER = ROOT / "register/annex15.yaml"
EXTRACT = ROOT / "source/annex15_extract.md"
CASES = ROOT / "tests/annex15_cases.yaml"
COMPARISON = ROOT / "checks/comparison_annex15.csv"
REFERENCE = ROOT / "reference/annex15.py"
OUT = ROOT / "traceability_annex15.csv"

PARAGRAPH_ROW = re.compile(r"^\|\s*((?:A15|P211|FDA-PV|HBEL-QA|HBEL) [^|]+?)\s*\|")


def extract_paragraphs() -> list[str]:
    ids = []
    for line in EXTRACT.read_text(encoding="utf-8").splitlines():
        m = PARAGRAPH_ROW.match(line)
        if m:
            ids.append(m.group(1))
    return ids


def dmn_decisions() -> tuple[dict[str, list[str]], list[str]]:
    """requirement id -> ["rules/<file>.dmn: <decision name>", ...]; and the shared CM-1 decisions."""
    out, shared = defaultdict(list), []
    for f in sorted((ROOT / "rules").glob("a15_*.dmn")):
        root = ET.parse(f).getroot()
        for el in root.iter():
            if el.tag.endswith("}decision") or el.tag == "decision":
                name = el.get("name", "")
                m = re.match(r"^(A15-[A-Z]{2}-\d{2})\b", name)
                if m:
                    out[m.group(1)].append(f"rules/{f.name}: {name}")
                elif name.startswith("CM-1 "):
                    shared.append(f"rules/{f.name}: {name}")
    return out, shared


def reference_functions() -> dict[str, list[str]]:
    """requirement id -> names of functions registered for it in reference/annex15.py."""
    tree = ast.parse(REFERENCE.read_text(encoding="utf-8"))
    out = defaultdict(list)
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        for dec in node.decorator_list:
            if (isinstance(dec, ast.Call) and getattr(dec.func, "id", None) == "_register" and dec.args
                    and isinstance(dec.args[0], ast.Call) and getattr(dec.args[0].func, "id", None) == "Spec"
                    and dec.args[0].args and isinstance(dec.args[0].args[0], ast.Constant)):
                out[dec.args[0].args[0].value].append(node.name)
    return out


def main() -> int:
    register = yaml.safe_load(REGISTER.read_text(encoding="utf-8"))
    reqs = register["requirements"]
    cases = yaml.safe_load(CASES.read_text(encoding="utf-8"))["cases"]
    with COMPARISON.open(encoding="utf-8", newline="") as fh:
        verdict = {r["id"]: r["verdict"] for r in csv.DictReader(fh)}
    extract = extract_paragraphs()
    dmn, shared_cm1 = dmn_decisions()
    ref = reference_functions()
    cases_per_req = defaultdict(list)
    for c in cases:
        cases_per_req[c["requirement"]].append(c["id"])

    problems: list[str] = []
    by_paragraph = defaultdict(list)
    for r in reqs:
        paras = [p.strip() for p in str(r["source"].get("paragraph", "")).split(";") if p.strip()]
        if not paras:
            problems.append(f"{r['id']}: no source paragraph")
        for p in paras:
            if p not in extract:
                problems.append(f"{r['id']}: paragraph {p!r} is not in the extract")
            by_paragraph[p].append(r)
    for p in extract:
        if p not in by_paragraph:
            problems.append(f"paragraph {p} of the extract is cited by no requirement")
    known = {r["id"] for r in reqs}
    for rid in sorted(set(dmn) - known):
        problems.append(f"DMN decision for {rid}, which is not in the register")
    for rid in sorted(set(ref) - known):
        problems.append(f"reference function for {rid}, which is not in the register")

    rows = []
    order = extract + sorted(p for p in by_paragraph if p not in extract)
    for p in order:
        for r in by_paragraph.get(p, []):
            rid = r["id"]
            cs = cases_per_req.get(rid, [])
            d, f = list(dmn.get(rid, [])), ref.get(rid, [])
            if r["executable"]:
                if not d:
                    problems.append(f"{rid}: no DMN decision in rules/a15_*.dmn")
                if r.get("form") == "company_method":
                    if not shared_cm1:
                        problems.append(f"{rid}: form company_method but no shared CM-1 decision in rules/a15_*.dmn")
                    d += shared_cm1
                if len(f) != 1:
                    problems.append(f"{rid}: {len(f)} reference functions (exactly 1 expected)")
                elif f[0] != r["decision"]:
                    problems.append(f"{rid}: reference function {f[0]} differs from register decision {r['decision']}")
                if not cs:
                    problems.append(f"{rid}: no test cases")
                bad = [c for c in cs if verdict.get(c) != "pass"]
                if bad:
                    problems.append(f"{rid}: {len(bad)} cases not passing or missing in the comparison ({bad[:3]})")
                passed = sum(verdict.get(c) == "pass" for c in cs)
                result = f"{passed}/{len(cs)} pass"
            else:
                if d or f or cs:
                    problems.append(f"{rid}: not executable but linked to DMN {d}, reference {f} or cases {cs[:3]}")
                if not str(r.get("implementation_note", "")).strip():
                    problems.append(f"{rid}: not executable without an implementation note")
                result = "n/a (not executable)"
            rows.append({
                "paragraph": p,
                "requirement": rid,
                "title": r["title"],
                "type": r["type"],
                "form": r.get("form", "—"),
                "executable": "yes" if r["executable"] else "no",
                "severity": r.get("severity", "—"),
                "decision": r.get("decision", "—"),
                "dmn_decisions": "; ".join(d) if d else "—",
                "reference_function": f"reference/annex15.py: {f[0]}" if len(f) == 1 else "—",
                "case_count": len(cs),
                "case_ids": " ".join(cs) if cs else "—",
                "result": result,
                "gate_decisions": " ".join(r.get("gate_decisions") or []) or "—",
                "implementation_note": " ".join(str(r.get("implementation_note", "")).split()) or "—",
            })

    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    n_exec = sum(1 for r in reqs if r["executable"])
    print(f"{len(rows)} rows ({len(extract)} paragraphs, {len(reqs)} requirements, {n_exec} executable) "
          f"-> {OUT.relative_to(ROOT)}")
    if problems:
        print("FAIL")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("PASS — every executable requirement links to a paragraph, a DMN decision, a reference function and passing cases")
    return 0


if __name__ == "__main__":
    sys.exit(main())
