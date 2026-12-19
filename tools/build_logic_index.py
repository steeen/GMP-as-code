"""Generates docs/logic-index.md: one page to find where each GMP rule lives in the code.

Per branch and per topic it lists every requirement with its source paragraph, the DMN decisions that implement it,
the Python reference function and the test cases, each as a link to the exact line. A second table per branch goes the
other way: from a paragraph of the regulation to the requirements that cite it.

Sources : register/*.yaml (requirements, executable, decision), docs/glossary.md (topic names per id prefix),
          traceability.csv, traceability_annex11.csv, traceability_annex15.csv (DMN decisions, reference functions,
          cases, results, gate decisions), the DMN files, the reference modules and the source extracts (line numbers).
Output  : docs/logic-index.md

Nothing in the output is typed by hand: every name, link and line number is read from the files above, so the index
cannot drift from the code.

Usage:  python tools/build_logic_index.py          regenerate docs/logic-index.md
        python tools/build_logic_index.py --check  exit 1 if docs/logic-index.md is out of date (used in CI)
"""
import csv
import re
import sys
from collections import OrderedDict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = "docs/logic-index.md"

BRANCHES = [
    {
        "key": "b1",
        "title": "Branch 1 — Cleanrooms and environmental monitoring (EU GMP Annex 1)",
        "register": "register/annex1.yaml",
        "extract": "source/annex1_extract.md",
        "traceability": "traceability.csv",
        "reference": "reference/annex1.py",
        "glossary_section": None,
        "docs": [("explanation", "explanation.md")],
    },
    {
        "key": "b2",
        "title": "Branch 2 — Computerised systems (EU GMP Annex 11, 21 CFR Part 11)",
        "register": "register/annex11_part11.yaml",
        "extract": "source/annex11_part11_extract.md",
        "traceability": "traceability_annex11.csv",
        "reference": "reference/annex11.py",
        "glossary_section": "## Requirement id prefixes (branch 2)",
        "docs": [("explanation", "explanation-annex11.md"), ("verification report", "annex11-verification-report.md")],
    },
    {
        "key": "b3",
        "title": "Branch 3 — Qualification and validation (EU GMP Annex 15, 21 CFR 211, FDA PV 2011, EMA HBEL)",
        "register": "register/annex15.yaml",
        "extract": "source/annex15_extract.md",
        "traceability": "traceability_annex15.csv",
        "reference": "reference/annex15.py",
        "glossary_section": "## Requirement id prefixes (branch 3)",
        "docs": [("explanation", "explanation-annex15.md"), ("verification report", "annex15-verification-report.md")],
    },
]

# Branch 1 has no prefix table in the glossary; its topics are named after the branch 1 decisions in the glossary.
B1_TOPICS = {
    "A1-CLS": "classification",
    "A1-QUAL": "qualification",
    "A1-REQ": "requalification",
    "A1-CU": "clean-up",
    "A1-EM": "environmental monitoring",
}


# --- readers -----------------------------------------------------------------------------
def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def glossary_topics(section):
    """Prefix -> area from a 'Requirement id prefixes' table of docs/glossary.md."""
    text = read("docs/glossary.md")
    start = text.index(section)
    topics = {}
    for line in text[start:].splitlines()[1:]:
        if line.startswith("## "):
            break
        m = re.match(r"\|\s*`([A-Z0-9-]+)`\s*\|\s*(.+?)\s*\|$", line)
        if m:
            topics[m.group(1)] = m.group(2)
    if not topics:
        sys.exit(f"FAIL — no prefix table found under {section!r} in docs/glossary.md")
    return topics


def extract_lines(path):
    """Paragraph id -> line number of its row in a source extract (first column)."""
    lines = {}
    for n, line in enumerate(read(path).splitlines(), 1):
        m = re.match(r"\|\s*([^|]+?)\s*\|", line)
        if m and m.group(1) not in lines:
            lines[m.group(1)] = n
    return lines


def dmn_decisions(path):
    """Decision name -> (decision id, line) for one DMN file."""
    out = OrderedDict()
    for n, line in enumerate(read(path).splitlines(), 1):
        m = re.search(r'<decision id="([^"]+)" name="([^"]+)"', line)
        if m:
            out[m.group(2)] = (m.group(1), n)
    return out


def line_of(path, pattern):
    for n, line in enumerate(read(path).splitlines(), 1):
        if re.search(pattern, line):
            return n
    return None


def traceability(path):
    with open(ROOT / path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    by_req = OrderedDict()
    for r in rows:
        by_req.setdefault(r["requirement"], r)
    return rows, by_req


# --- helpers -----------------------------------------------------------------------------
def anchor(req_id):
    return req_id.lower()


def paragraphs(req):
    # branches 2 and 3 separate ids with "; " (register convention); branch 1 uses ", "
    return [p.strip() for p in re.split(r"[;,]", str(req["source"]["paragraph"])) if p.strip()]


def cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def para_links(req, ext_path, ext_lines):
    out = []
    for p in paragraphs(req):
        n = ext_lines.get(p)
        out.append(f"[{cell(p)}](../{ext_path}?plain=1#L{n})" if n else cell(p))
    return ", ".join(out)


def dmn_links_b23(row):
    """'rules/x.dmn: name; rules/x.dmn: name' -> links per file, decisions with line numbers."""
    spec = row.get("dmn_decisions", "—")
    if spec in ("", "—"):
        return None
    per_file = OrderedDict()
    for part in spec.split("; "):
        path, name = part.split(": ", 1)
        per_file.setdefault(path, []).append(name)
    out = []
    for path, names in per_file.items():
        decs = dmn_decisions(path)
        links = []
        for name in names:
            if name not in decs:
                sys.exit(f"FAIL — decision {name!r} named in traceability not found in {path}")
            links.append(f"[{cell(name)}](../{path}#L{decs[name][1]})")
        out.append(f"`{Path(path).name}`: " + ", ".join(links))
    return "<br>".join(out)


def dmn_links_b1(req, row):
    paths = [p.strip() for p in row["rule"].split("|") if p.strip().endswith(".dmn")]
    out = []
    for path in paths:
        decs = dmn_decisions(path)
        # every decision of the file in order, except those named after another requirement (shared files)
        chosen = [(name, ln) for name, (did, ln) in decs.items()
                  if not any(other != req["id"] and other in name for other in re.findall(r"A1-[A-Z]+-\d+", name))]
        links = ", ".join(f"[{cell(name)}](../{path}#L{ln})" for name, ln in chosen)
        out.append(f"`{Path(path).name}`: {links}")
    return "<br>".join(out) if out else None


def reference_link(branch, req, row):
    ref = branch["reference"]
    if branch["key"] == "b1":
        fn = req.get("decision")
        n = line_of(ref, rf"^def {re.escape(fn)}\(") if fn else None
    else:
        spec = row.get("reference_function", "—")
        if spec in ("", "—"):
            return None
        fn = spec.split(": ", 1)[1]
        n = line_of(ref, rf'_register\(Spec\("{re.escape(req["id"])}"')
    if not n:
        sys.exit(f"FAIL — reference function for {req['id']} not found in {ref}")
    return f"[`{fn}`](../{ref}#L{n})"


def cases_cell(branch, row):
    if branch["key"] == "b1":
        m = re.match(r"(\d+) cases", row.get("test_cases", ""))
        count = m.group(1) if m else "?"
        return f"{count} · {cell(row.get('result', ''))}"
    return f"{row['case_count']} · {cell(row['result'])}"


def topic_of(req_id, topics):
    prefix = req_id.rsplit("-", 1)[0]
    if prefix not in topics:
        sys.exit(f"FAIL — prefix {prefix} of {req_id} has no topic name in docs/glossary.md")
    return prefix, topics[prefix]


# --- build -------------------------------------------------------------------------------
def build_branch(branch):
    reg = yaml.safe_load(read(branch["register"]))
    reqs = reg["requirements"]
    topics = B1_TOPICS if branch["key"] == "b1" else glossary_topics(branch["glossary_section"])
    ext_lines = extract_lines(branch["extract"])
    _, trace = traceability(branch["traceability"])

    groups = OrderedDict()
    for r in reqs:
        prefix, name = topic_of(r["id"], topics)
        groups.setdefault((prefix, name), []).append(r)

    n_exec = sum(1 for r in reqs if r.get("executable"))
    docs = " · ".join(f"[{label}]({path})" for label, path in branch["docs"])
    lines = [
        f'<a id="{branch['key']}"></a>',
        "",
        f"## {branch['title']}",
        "",
        f"Register [`{branch['register']}`](../{branch['register']}) · extract [`{branch['extract']}`](../{branch['extract']})"
        f" · reference [`{branch['reference']}`](../{branch['reference']}) · traceability"
        f" [`{branch['traceability']}`](../{branch['traceability']}) · {docs}",
        "",
        f"{len(reqs)} requirements, {n_exec} executable.",
        "",
        "| Topic | Requirements | Executable |",
        "|---|---|---|",
    ]
    for (prefix, name), rs in groups.items():
        slug = f"{branch['key']}-{prefix.lower()}"
        lines.append(f"| [{cell(name)}](#{slug}) | {len(rs)} | {sum(1 for r in rs if r.get('executable'))} |")
    lines.append("")

    for (prefix, name), rs in groups.items():
        slug = f"{branch['key']}-{prefix.lower()}"
        lines += [f'<a id="{slug}"></a>', "", f"### {prefix} — {name}", ""]
        exe = [r for r in rs if r.get("executable")]
        non = [r for r in rs if not r.get("executable")]
        if exe:
            sev = branch["key"] != "b1"
            head = "| Requirement | What it checks | Paragraph | DMN decisions | Python reference | Cases |"
            if sev:
                head = "| Requirement | What it checks | Severity | Paragraph | DMN decisions | Python reference | Cases | Gate decisions |"
            lines += [head, "|" + "---|" * head.count(" | ") + "---|"]
            for r in exe:
                row = trace.get(r["id"])
                if row is None:
                    sys.exit(f"FAIL — {r['id']} missing from {branch['traceability']}")
                dmn = dmn_links_b1(r, row) if branch["key"] == "b1" else dmn_links_b23(row)
                parts = [
                    f'<a id="{anchor(r["id"])}"></a>**{r["id"]}**',
                    cell(r["title"]),
                ]
                if sev:
                    parts.append(cell(row["severity"]))
                parts += [
                    para_links(r, branch["extract"], ext_lines),
                    dmn or "—",
                    reference_link(branch, r, row) or "—",
                    cases_cell(branch, row),
                ]
                if sev:
                    parts.append(cell(row.get("gate_decisions", "—")) or "—")
                lines.append("| " + " | ".join(parts) + " |")
            lines.append("")
        if non:
            lines += [
                "<details>",
                f"<summary>{len(non)} not executable (open norm, company decision or QA judgement)</summary>",
                "",
                "| Requirement | Title | Paragraph |",
                "|---|---|---|",
            ]
            for r in non:
                lines.append(
                    f'| <a id="{anchor(r["id"])}"></a>{r["id"]} | {cell(r["title"])} | '
                    f"{para_links(r, branch['extract'], ext_lines)} |"
                )
            lines += ["", "</details>", ""]

    # paragraph -> requirements, in the order of the extract
    by_para = OrderedDict()
    for r in reqs:
        for p in paragraphs(r):
            by_para.setdefault(p, []).append(r["id"])
    ordered = sorted(by_para, key=lambda p: ext_lines.get(p, 10**9))
    lines += [
        "<details>",
        f"<summary>By paragraph: from a paragraph of the regulation to the requirements that cite it ({len(ordered)} paragraphs)</summary>",
        "",
        "| Paragraph | Requirements |",
        "|---|---|",
    ]
    for p in ordered:
        n = ext_lines.get(p)
        plink = f"[{cell(p)}](../{branch['extract']}?plain=1#L{n})" if n else cell(p)
        lines.append(f"| {plink} | " + ", ".join(f"[{i}](#{anchor(i)})" for i in by_para[p]) + " |")
    lines += ["", "</details>", ""]
    return lines


def build():
    out = [
        "# Logic index — where each GMP rule lives in the code",
        "",
        "<!-- Generated by tools/build_logic_index.py from the registers, the glossary, the traceability matrices, the DMN",
        "     files, the reference modules and the source extracts. Do not edit by hand. -->",
        "",
        "Use this page to go from a topic or a paragraph of the regulation to the code that checks it, in one click.",
        "",
        "## How one rule is built",
        "",
        "| Step | What | Where |",
        "|---|---|---|",
        "| 1 | The regulation, paragraph by paragraph | `source/*_extract.md` (verbatim texts in `source/official/`) |",
        "| 2 | The requirement: inputs, outcomes and the rule in words. **The only specification.** | `register/*.yaml` |",
        "| 3a | Implementation 1: DMN decision tables, readable in Camunda Modeler or demo.bpmn.io | `rules/*.dmn`, generated by `rules/generate_*dmn.py`, run by `rules/dmn_engine.py`, `rules/annex11_dmn.py`, `rules/annex15_dmn.py` (input validation and calculations around the tables) |",
        "| 3b | Implementation 2: independent Python reference, built without seeing the DMN | `reference/annex1.py`, `reference/annex11.py`, `reference/annex15.py` |",
        "| 4 | Test cases with expected outcomes, written from the register only | `tests/*cases.yaml`, generated by `tests/generate_*cases.py` |",
        "| 5 | Both implementations against the expected outcomes, case by case | `checks/compare*.py` → `checks/comparison*.csv` |",
        "| 6 | Paragraph → requirement → DMN decision → reference function → cases | `traceability*.csv`, and this page |",
        "",
        "In the tables below, **Paragraph** opens the extract row, **DMN decisions** opens the decision table at its line,",
        "**Python reference** opens the function, and **Cases** gives the number of test cases and how many pass in the",
        "comparison. **Gate decisions** are the decisions Steven took on ambiguous points (see",
        "[ambiguities](ambiguities.md)). Not executable requirements are folded under each topic.",
        "",
        "## Branches",
        "",
    ]
    for b in BRANCHES:
        out.append(f"- [{b['title']}](#{b['key']})")
    out.append("")
    for b in BRANCHES:
        out += build_branch(b)
    return "\n".join(out).rstrip() + "\n"


def main():
    content = build()
    path = ROOT / OUT
    if "--check" in sys.argv:
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            print(f"FAIL — {OUT} is out of date, run `python tools/build_logic_index.py`")
            sys.exit(1)
        print(f"PASS — {OUT} is up to date")
        return
    path.write_text(content, encoding="utf-8")
    print("written:", OUT)


if __name__ == "__main__":
    main()
