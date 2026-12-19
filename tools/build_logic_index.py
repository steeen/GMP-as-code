"""Generates docs/logic-index.md: one page to find where each GMP rule lives in the code.

Per branch and per topic it lists every requirement with its source paragraph, the DMN decisions that implement it,
the Python reference function and the test cases, each as a link to the exact line. A second table per branch goes the
other way: from a paragraph of the regulation to the requirements that cite it.

Sources : register/*.yaml (requirements, executable, decision), docs/glossary.md (topic names per id prefix),
          traceability.csv, traceability_annex11.csv, traceability_annex15.csv (DMN decisions, reference functions,
          cases, results, gate decisions), the DMN files, the reference modules and the source extracts (line numbers).
Outputs : docs/logic-index.md
          docs/decision-tables/<dmn file>.md   every DMN decision table as a readable table, one page per DMN file

Nothing in the output is typed by hand: every name, link and line number is read from the files above, so the index
cannot drift from the code.

Usage:  python tools/build_logic_index.py          regenerate docs/logic-index.md
        python tools/build_logic_index.py --check  exit 1 if an output is out of date or a stale page exists (used in CI)
"""
import csv
import html
import re
import xml.etree.ElementTree as ET
import sys
from collections import OrderedDict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = "docs/logic-index.md"
TABLES_DIR = "docs/decision-tables"
DMN_NS = {"d": "https://www.omg.org/spec/DMN/20191111/MODEL/"}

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
            links.append(f"[{cell(name)}]({readable(path, decs[name][0])})")
        out.append(f"[`{Path(path).name}`](../{path}): " + ", ".join(links))
    return "<br>".join(out)


def dmn_links_b1(req, row):
    paths = [p.strip() for p in row["rule"].split("|") if p.strip().endswith(".dmn")]
    out = []
    for path in paths:
        decs = dmn_decisions(path)
        # every decision of the file in order, except those named after another requirement (shared files)
        chosen = [(name, did) for name, (did, ln) in decs.items()
                  if not any(other != req["id"] and other in name for other in re.findall(r"A1-[A-Z]+-\d+", name))]
        links = ", ".join(f"[{cell(name)}]({readable(path, did)})" for name, did in chosen)
        out.append(f"[`{Path(path).name}`](../{path}): {links}")
    return "<br>".join(out) if out else None


def readable(dmn_path, decision_id):
    """Link from docs/logic-index.md to the readable version of one decision table."""
    return f"decision-tables/{Path(dmn_path).stem}.md#{decision_id.lower()}"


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


# --- readable decision tables ------------------------------------------------------------
HIT_POLICY = {
    "FIRST": "**First match**: the rows are read from top to bottom and the first row whose conditions all hold gives the result.",
    "UNIQUE": "**Unique match**: at most one row can match the inputs; that row gives the result.",
    "COLLECT": "**Collect**: every row whose conditions hold applies, and all their results are collected.",
}

LEGEND = [
    "## How to read these tables",
    "",
    "- Each row is one rule. Read it from left to right: **if** every condition in the *When* columns holds, **then** the",
    "  *Then* columns give the result. *Why* is the explanation stored with the row in the DMN file.",
    "- **any** means the row puts no condition on that input.",
    "- `yes` / `no` are true / false; **empty** means no value (null).",
    "- `≤ cleaned_on` compares the input with another input; `X contains v` means the list X holds the value v, `X lacks v` that it does not.",
    "- A `status` of `findings` means \"no outcome yet, continue with the next table\"; any other status is the outcome itself.",
    "- The Python glue named at the top of each page does what a table cannot: it checks the inputs, walks through lists,",
    "  counts and does date and decimal arithmetic. Every step from conditions to an outcome is in the tables.",
    "",
]


def _strip_prose(text):
    """The short explanation of a description: the text before the generated regulatory prose."""
    text = " ".join((text or "").split())
    text = text.split(" || ")[0]
    for marker in (" Hit policy ", " Requirements:", " Requirement ", " Source:"):
        if marker in text and not text.startswith(marker.strip()):
            text = text.split(marker)[0]
    return text.strip()


def _segment(text, label, stops=(" Interpretations:", " Basis:")):
    text = " ".join((text or "").split())
    if label not in text:
        return None
    seg = text.split(label, 1)[1]
    for stop in stops:
        seg = seg.split(stop)[0]
    return seg.strip().rstrip(".")


def feel(expr):
    """A FEEL cell in plainer words, for a reader who is not a developer."""
    e = " ".join((expr or "").split())
    if e in ("-", ""):
        return "any"
    if e == "true":
        return "`yes`"
    if e == "false":
        return "`no`"
    if e == "null":
        return "**empty**"
    e = re.sub(r'not\(list contains\((\w+), "([^"]+)"\)\)', r"\1 lacks \2", e)
    e = re.sub(r'list contains\((\w+), "([^"]+)"\)', r"\1 contains \2", e)
    e = e.replace("<=", "≤").replace(">=", "≥").replace("!=", "≠")
    e = re.sub(r'"([^"]*)"', r"\1", e)
    return "`" + e.replace("|", "\\|").replace("`", "'") + "`"


def _register_index():
    """Requirement id -> (title, severity) and field name -> [(register path, meaning)] from all registers."""
    reqs, fields = {}, {}

    def add(name, path, meaning):
        fields.setdefault(name, [])
        if (path, meaning) not in fields[name]:
            fields[name].append((path, " ".join(str(meaning).split())))

    def flat(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                if isinstance(v, (str, int, float, bool)):
                    add(k, ".".join(path + [k]), v)
                else:
                    flat(v, path + [k])
        elif isinstance(node, list):
            for x in node:
                flat(x, path)

    for b in BRANCHES:
        reg = yaml.safe_load(read(b["register"]))
        conv = reg.get("conventions", {})
        for key in ("export_model", "config_model"):
            if key in conv:
                flat(conv[key], [b["register"].split("/")[-1].split(".")[0] + ":" + key])
        for name, spec in (conv.get("company_parameters") or {}).items():
            if isinstance(spec, dict):
                add(name, "company_parameters." + name,
                    f"company parameter, no default: {spec.get('type', '')}; {spec.get('ref', '')}".strip("; "))
        for name, meaning in (conv.get("derived") or {}).items():
            if isinstance(meaning, str):
                add(name, "derived." + name, meaning)
        for r in reg["requirements"]:
            reqs[r["id"]] = (r["title"], r.get("severity", "mandatory" if r.get("executable") else "—"))
            for sec in ("inputs", "parameters"):
                for name, meaning in (r.get(sec) or {}).items():
                    if isinstance(meaning, (str, int, float)):
                        add(name, f"{r['id']}.{sec}.{name}", meaning)
    return reqs, fields


REQS, FIELDS = None, None


def field_meaning(label, req_ids):
    """Meaning of a DMN input from the register, or None when the Python glue computes it.

    The DMN input name is either a register field name, or a register field name with the object it belongs to in front
    (event_cleaned_on = cleaned_on of a cleaning event). A prefix is accepted only when it names a section of the
    register path, so a short field name never picks up a meaning from an unrelated section."""
    parts = label.split("_")
    for k in range(len(parts)):
        name, prefix = "_".join(parts[k:]), "_".join(parts[:k])
        cands = FIELDS.get(name, [])
        if k:
            cands = [c for c in cands if any(seg.rstrip("s").endswith(prefix) or seg.startswith(prefix)
                                             for seg in re.split(r"[.:]", c[0]))]
        if not cands:
            continue
        own = [c for c in cands if c[0].split(".")[0] in req_ids]
        return (own or cands)[0]
    return None


def render_dmn(path, back):
    root = ET.parse(ROOT / path).getroot()
    lines_of = {did: ln for name, (did, ln) in dmn_decisions(path).items()}
    stem = Path(path).stem
    out = [
        f"# {root.get('name')} — readable decision tables",
        "",
        f"<!-- Generated by tools/build_logic_index.py from {path}. Do not edit by hand. -->",
        "",
        f"Source: [`{path}`](../../{path}) (DMN 1.3, XML). Back to the [logic index](../logic-index.md)"
        + (f" ({back})" if back else "") + ".",
        "",
    ]
    desc = _strip_prose(root.findtext("d:description", default="", namespaces=DMN_NS))
    if desc:
        out += [desc, ""]
    out += LEGEND
    decisions = root.findall("d:decision", DMN_NS)
    produced_by = {}  # output name -> (decision id, decision name) of the table in this file that produces it
    for d in decisions:
        t = d.find("d:decisionTable", DMN_NS)
        for o in (t.findall("d:output", DMN_NS) if t is not None else []):
            produced_by.setdefault(o.get("name") or o.get("label"), (d.get("id"), d.get("name")))
    out += ["## Decisions in this file", ""]
    for d in decisions:
        out.append(f"- [{cell(d.get('name'))}](#{d.get('id').lower()})")
    out.append("")
    for d in decisions:
        did, name = d.get("id"), d.get("name")
        ddesc_raw = d.findtext("d:description", default="", namespaces=DMN_NS)
        out += [f'<a id="{did.lower()}"></a>', "", f"## {name}", ""]
        req_ids = [r for r in dict.fromkeys(re.findall(r"(?:A1|A15|CS)-[A-Z]+-\d+", name)) if r in REQS]
        for r in req_ids:
            title, sev = REQS[r]
            out += [f"Part of **[{r}](../logic-index.md#{anchor(r)})** — {cell(title)} *({sev})*", ""]
        ddesc = _strip_prose(ddesc_raw)
        if ddesc:
            out += [ddesc, ""]
        for label, title in (("Gate decisions:", "Gate decisions"), ("Interpretations:", "Interpretations")):
            seg = _segment(ddesc_raw, label, stops=(" Interpretations:", " Basis:") if label != "Interpretations:" else (" Basis:",))
            if seg:
                out += [f"*{title}:* {seg}", ""]
        table = d.find("d:decisionTable", DMN_NS)
        if table is None:
            out += ["(no decision table)", ""]
            continue
        hp = table.get("hitPolicy", "UNIQUE")
        out += [HIT_POLICY.get(hp, hp) + f" XML: [line {lines_of[did]}](../../{path}#L{lines_of[did]}).", ""]
        inputs = [i.get("label") for i in table.findall("d:input", DMN_NS)]
        outputs = [o.get("label") or o.get("name") for o in table.findall("d:output", DMN_NS)]
        head = ["#"] + [f"When `{i}`" for i in inputs] + [f"Then `{o}`" for o in outputs] + ["Why"]
        out += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        for n, r in enumerate(table.findall("d:rule", DMN_NS), 1):
            ins = [feel(e.findtext("d:text", default="", namespaces=DMN_NS)) for e in r.findall("d:inputEntry", DMN_NS)]
            outs = [feel(e.findtext("d:text", default="", namespaces=DMN_NS)) for e in r.findall("d:outputEntry", DMN_NS)]
            why = cell(_strip_prose(r.findtext("d:description", default="", namespaces=DMN_NS)))
            out.append("| " + " | ".join([str(n)] + ins + outs + [why]) + " |")
        out += ["", "<details>", "<summary>What the inputs mean</summary>", ""]
        for i in inputs:
            src = produced_by.get(i)
            m = field_meaning(i, req_ids)
            if src and src[0] != did:
                out.append(f"- `{i}`: the result of the table [{cell(src[1])}](#{src[0].lower()}) on this page.")
            elif m:
                out.append(f"- `{i}`: {' '.join(m[1].split())} *(register: `{m[0]}`)*")
            else:
                out.append(f"- `{i}`: worked out by the Python glue from the register fields; see the explanation above.")
        out += ["", "</details>", ""]
    return "\n".join(out).rstrip() + "\n"


def build_tables():
    """One readable page per DMN file, keyed by output path."""
    global REQS, FIELDS
    REQS, FIELDS = _register_index()
    pages = {}
    reqs_per_file = {}
    for b in BRANCHES:
        _, trace = traceability(b["traceability"])
        for req, row in trace.items():
            spec = row.get("dmn_decisions") or row.get("rule") or ""
            for path in re.findall(r"rules/[\w.]+\.dmn", spec):
                reqs_per_file.setdefault(path, [])
                if req not in reqs_per_file[path]:
                    reqs_per_file[path].append(req)
    for path in sorted(str(p.relative_to(ROOT)) for p in (ROOT / "rules").glob("*.dmn")):
        reqs = reqs_per_file.get(path, [])
        back = ", ".join(f"[{r}](../logic-index.md#{anchor(r)})" for r in sorted(reqs))
        pages[f"{TABLES_DIR}/{Path(path).stem}.md"] = render_dmn(path, back)
    return pages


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
        "New to the project, or not a GMP or software specialist? Start with [how the rules work](how-the-rules-work.md).",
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
        "**What DMN is.** DMN (Decision Model and Notation) is an open standard of the Object Management Group for writing",
        "decisions as decision tables: each row says \"if these conditions hold, this is the outcome\". It is not a",
        "programming language. A `.dmn` file is XML that tools such as Camunda Modeler or [demo.bpmn.io](https://demo.bpmn.io/dmn)",
        "show as tables; the conditions in the cells are written in FEEL, a small expression language of the standard. The",
        "same tables are generated here as readable pages in [`decision-tables/`](decision-tables/), one page per DMN file.",
        "",
        "In the tables below, **Paragraph** opens the extract row, **DMN decisions** opens the readable decision table (the file name opens the XML),",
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
    outputs = {OUT: build()}
    outputs.update(build_tables())
    existing = {str(p.relative_to(ROOT)) for p in (ROOT / TABLES_DIR).glob("*.md")} if (ROOT / TABLES_DIR).exists() else set()
    stale_pages = sorted(existing - set(outputs))
    if "--check" in sys.argv:
        stale = [p for p, c in outputs.items() if not (ROOT / p).exists() or (ROOT / p).read_text(encoding="utf-8") != c]
        if stale or stale_pages:
            print("FAIL — out of date, run `python tools/build_logic_index.py`:", ", ".join(stale + stale_pages))
            sys.exit(1)
        print(f"PASS — {OUT} and {len(outputs) - 1} decision table pages are up to date")
        return
    (ROOT / TABLES_DIR).mkdir(exist_ok=True)
    for p in stale_pages:
        (ROOT / p).unlink()
    for p, c in outputs.items():
        (ROOT / p).write_text(c, encoding="utf-8")
    print(f"written: {OUT} and {len(outputs) - 1} pages in {TABLES_DIR}/")


if __name__ == "__main__":
    main()
