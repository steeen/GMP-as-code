"""Generates docs/ambiguities.md: every point where the GMP texts in scope are vague, silent or open to
interpretation, how the project handled it, the source paragraph text next to it, and where it is implemented.

Sources (read only, never changed):
  register/annex1.yaml          branch 1 (Annex 1): conventions, open norms, company inputs
  register/annex11_part11.yaml  branch 2 (Annex 11 / Part 11): gate decisions, interpretations, open norms, parameters
  register/annex15.yaml         branch 3 (Annex 15 / 211 / FDA PV / HBEL): idem, plus company methods and non-checks
  source/annex1_extract.md, source/annex11_part11_extract.md, source/annex15_extract.md
                                paragraph text (summaries), verification status and strength
  rules/*.dmn, reference/annex1.py, reference/annex11.py, reference/annex15.py
                                where each requirement is implemented (DMN decision, reference function)

The three registers store this information differently; each structure is read by its own function below. If a
structure this script relies on is missing or malformed, it stops with an error instead of skipping it. Branches 1
and 2 must have both implementations for every executable requirement; a missing branch 3 implementation is shown
as "not yet implemented". The file has no date of its own: the same inputs always
give the same file.

Usage:  python tools/build_ambiguities.py          write docs/ambiguities.md
        python tools/build_ambiguities.py --check  exit 1 if the committed file differs (CI)
"""
from __future__ import annotations

import ast
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs/ambiguities.md"
NOT_YET = "not yet implemented"
COLLAPSE_AFTER = 6  # more source paragraphs than this go into a <details> block


def fail(msg: str):
    raise SystemExit(f"build_ambiguities: {msg}")


def need(obj, key, where):
    if not isinstance(obj, dict) or key not in obj or obj[key] in (None, "", [], {}):
        fail(f"missing or empty '{key}' in {where}")
    return obj[key]


def one_line(text) -> str:
    return " ".join(str(text).split())


def cell(text) -> str:
    return one_line(text).replace("|", "\\|")


# ------------------------------------------------------------------ register line numbers (for links)
def key_lines(path: Path) -> dict:
    root = yaml.compose(path.read_text(encoding="utf-8"))
    lines = {}

    def get(node, key):
        for k, v in node.value:
            if k.value == key:
                return k, v
        return None, None

    _, conv = get(root, "conventions")
    if conv is not None:
        for section in ("decisions", "interpretations", "company_parameters", "company_methods"):
            _, sec = get(conv, section)
            if sec is not None:
                for k, _v in sec.value:
                    lines[(section, k.value)] = k.start_mark.line + 1
        for section in ("comparison", "no_growth", "not_checked"):
            k, _v = get(conv, section)
            if k is not None:
                lines[(section, None)] = k.start_mark.line + 1
    _, reqs = get(root, "requirements")
    if reqs is None:
        fail(f"{path.name}: no 'requirements' list")
    for item in reqs.value:
        k, v = get(item, "id")
        lines[("requirement", v.value)] = k.start_mark.line + 1
    return lines


# ------------------------------------------------------------------ source extracts
def read_extract(path: Path) -> dict:
    """First-column paragraph id -> {line, text, status, strength}.

    Columns are found by the header row of each table ("Paragraph", "Content ...", optional "Strength", optional
    "Verification"). The extracts carry a verification status per row ("verified against source/official/<file>
    (<date>)" or "not verified verbatim") and a strength per row (must, should, may, recommendation, statement,
    definition); branches 1 and 2 since the prose retrofit (gate 1 Q1, 2026-12-23). A file without a verification
    column may instead state once, in its 'Status:' line, that every row is a summary and not the verbatim text.
    A file with neither is an error."""
    text = path.read_text(encoding="utf-8")
    status_line = next((l for l in text.splitlines() if l.startswith("Status:")), "")
    whole_file_summary = "not the verbatim text" in status_line
    rows = {}
    header = None
    for n, line in enumerate(text.splitlines(), 1):
        if not line.startswith("|"):
            header = None if not line.strip() else header
            continue
        cols = [c.strip() for c in line.strip().strip("|").split("|")]
        if cols and cols[0] == "Paragraph":
            header = {name.split(" ")[0].lower(): i for i, name in enumerate(cols)}
            continue
        if len(cols) < 3 or set(cols[0]) <= set("-: ") or cols[0] == "Src":
            continue
        if re.fullmatch(r"S\d+.*", cols[0]):  # source list of the branch 3 extract
            continue
        h = header or {}
        ver = cols[h["verification"]] if "verification" in h and h["verification"] < len(cols) else cols[-1]
        strength = cols[h["strength"]] if "strength" in h and h["strength"] < len(cols) else None
        if ver.startswith("verified against "):
            status = "summary, " + ver
        elif "not verified verbatim" in ver:
            status = "summary, not verified verbatim"
        elif whole_file_summary:
            status = "summary, not verified verbatim"
        else:
            fail(f"{path.name}: row '{cols[0]}' has no verification status and the file has no 'Status:' line saying "
                 "it is not the verbatim text")
        rows.setdefault(cols[0], dict(line=n, text=cols[h.get("content", 1)], status=status, strength=strength))
    if not rows:
        fail(f"{path.name}: no paragraph rows found")
    return rows


# ------------------------------------------------------------------ implementations
def dmn_index() -> dict:
    """requirement id -> ['rules/<file>.dmn: <decision id>', ...], from every decision whose name names the id."""
    out = {}
    for f in sorted((ROOT / "rules").glob("*.dmn")):
        for el in ET.parse(f).getroot().iter():
            if el.tag.endswith("}decision") or el.tag == "decision":
                for rid in re.findall(r"\b(?:A1|CS|A15)-[A-Z]+-\d{2}\b", el.get("name", "")):
                    out.setdefault(rid, []).append(f"rules/{f.name}: {el.get('id')}")
    return out


def reference_index(path: Path) -> tuple[dict, set]:
    """(requirement id -> [function] from @_register(Spec("<id>", ...)) decorators, all top-level function names)."""
    if not path.exists():
        return {}, set()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    by_req, names = {}, set()
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        names.add(node.name)
        for dec in node.decorator_list:
            if (isinstance(dec, ast.Call) and dec.args and isinstance(dec.args[0], ast.Call)
                    and getattr(dec.args[0].func, "id", None) == "Spec" and dec.args[0].args
                    and isinstance(dec.args[0].args[0], ast.Constant)):
                by_req.setdefault(dec.args[0].args[0].value, []).append(node.name)
    return by_req, names


DMN = dmn_index()


# ------------------------------------------------------------------ branch model
class Branch:
    def __init__(self, key, title, register, extract, reference, sep, tolerate_missing_impl):
        self.key, self.title, self.sep = key, title, sep
        self.register_rel, self.extract_rel, self.reference_rel = register, extract, reference
        self.register = ROOT / register
        self.tolerate = tolerate_missing_impl
        if not self.register.exists():
            fail(f"register not found: {register}")
        if not (ROOT / extract).exists():
            fail(f"source extract not found: {extract}")
        self.data = yaml.safe_load(self.register.read_text(encoding="utf-8"))
        if not isinstance(self.data, dict):
            fail(f"{register}: not a mapping")
        self.version = need(need(self.data, "catalog", register), "register_version", f"{register} catalog")
        self.reqs = need(self.data, "requirements", register)
        if not isinstance(self.reqs, list):
            fail(f"{register}: requirements is not a list")
        self.by_id = {}
        for r in self.reqs:
            for k in ("id", "title", "source", "type", "executable"):
                if k not in r:
                    fail(f"{register}: requirement {r.get('id', '?')} has no '{k}'")
            need(r["source"], "paragraph", f"{register} {r['id']}.source")
            self.by_id[r["id"]] = r
        self.lines = key_lines(self.register)
        self.rows = read_extract(ROOT / extract)
        self.ref_by_req, self.ref_names = reference_index(ROOT / reference)
        self.open_decisions, self.decisions, self.interpretations = [], [], []
        self.methods, self.open_norms, self.parameters, self.non_checks = [], [], [], []
        for r in self.reqs:  # fail early on missing implementations in finished branches
            self.implementation(r["id"])

    # ---- links and text
    def reg_link(self, label, section, key=None):
        line = self.lines.get((section, key))
        if line is None:
            fail(f"{self.register_rel}: no line found for {section} {key}")
        return f"[{label}](../{self.register_rel}#L{line})"

    def req_link(self, rid):
        if rid not in self.by_id:
            fail(f"{self.register_rel}: unknown requirement {rid}")
        return self.reg_link(rid, "requirement", rid)

    def paragraphs(self, rid):
        return [p.strip() for p in str(self.by_id[rid]["source"]["paragraph"]).split(self.sep) if p.strip()]

    def para_link(self, p):
        row = self.rows.get(p)
        if row is None:
            if self.key == "B1":  # branch 1 also cites free text such as "table 5 note 2"; shown unlinked
                return p
            fail(f"{self.register_rel}: paragraph '{p}' has no row in {self.extract_rel}")
        return f"[{p}](../{self.extract_rel}?plain=1#L{row['line']})"

    def paras_of(self, rids):
        seen = []
        for rid in rids:
            for p in self.paragraphs(rid):
                if p not in seen:
                    seen.append(p)
        return seen

    def paras_in_text(self, text):
        """Paragraph ids of this branch's extract that a free text cites literally, in order of appearance."""
        found = []
        for pid in self.rows:
            for m in re.finditer(rf"(?<![\w.]){re.escape(pid)}(?![\w.(])", text):
                found.append((m.start(), pid))
        return [p for _, p in sorted(found)]

    def source_lines(self, paras) -> list[str]:
        """Blockquote with the extract text of each paragraph, next to the item."""
        quoted = []
        for p in paras:
            row = self.rows.get(p)
            if row is None:
                if self.key == "B1":
                    quoted.append(f"> **{p}**: no row of its own in the extract (part of a cited table or note).")
                    continue
                fail(f"{self.register_rel}: paragraph '{p}' has no row in {self.extract_rel}")
            label = (f"strength *{row['strength']}*; " if row.get("strength") else "") + row["status"]
            quoted.append(f"> **{self.para_link(p)}** ({label}): {one_line(row['text'])}")
        if not quoted:
            return []
        out = []
        if len(quoted) > COLLAPSE_AFTER:
            out += [f"<details><summary>Source text ({len(quoted)} paragraphs)</summary>", ""]
        for q in quoted:
            out += [q, ">"]
        out.pop()
        if len(quoted) > COLLAPSE_AFTER:
            out += ["", "</details>"]
        return out + [""]

    def source_cell(self, *rids):
        parts = []
        for p in self.paras_of(rids):
            row = self.rows.get(p)
            if row is None:
                if self.key == "B1":
                    continue
                fail(f"{self.register_rel}: paragraph '{p}' has no row in {self.extract_rel}")
            parts.append(f"{p}" + (f" [{row['strength']}]" if row.get("strength") else "") + f": {row['text']}")
        return cell(" / ".join(parts)) if parts else "—"

    def source_heading(self) -> str:
        """Column heading for quoted extract text: says whether every row of this branch's extract is verified."""
        if self.rows and all(r["status"].startswith("summary, verified against") for r in self.rows.values()):
            return "Source text (summary verified against the official text; [strength])"
        return "Source text (summary, not verified verbatim)"

    # ---- implementation
    def implementation(self, rid) -> str:
        r = self.by_id[rid]
        if not r["executable"]:
            return "not executable (no implementation; QA)"
        dmn = DMN.get(rid, [])
        ref = self.ref_by_req.get(rid) or ([r["decision"]] if r.get("decision") in self.ref_names else [])
        parts = []
        if dmn:
            parts.append("DMN " + ", ".join(f"`{d}`" for d in dmn))
        elif self.tolerate:
            parts.append(f"DMN {NOT_YET}")
        else:
            fail(f"{rid}: executable but no DMN decision in rules/*.dmn names it")
        if ref:
            parts.append("reference " + ", ".join(f"`{self.reference_rel}: {f}`" for f in ref))
        elif self.tolerate:
            parts.append(f"reference {NOT_YET}")
        else:
            fail(f"{rid}: executable but no function in {self.reference_rel} implements it")
        return "; ".join(parts)

    def impl_table(self, rids) -> list[str]:
        out = ["| Requirement | Paragraph | Implemented in |", "|---|---|---|"]
        for rid in rids:
            out.append(f"| {self.req_link(rid)} | {', '.join(self.para_link(p) for p in self.paragraphs(rid))} "
                       f"| {cell(self.implementation(rid))} |")
        return out + [""]


# ------------------------------------------------------------------ shared readers (branches 2 and 3)
OPTION_SPLIT = " · "


def mentions(text, did):
    sentences = re.split(r"(?<=[.;])\s+", one_line(text))
    return [s for s in sentences if re.search(rf"\b{re.escape(did)}\b", s)]


def read_decisions(b: Branch, has_options: bool):
    conv = need(b.data, "conventions", b.register_rel)
    for did, d in need(conv, "decisions", f"{b.register_rel} conventions").items():
        where = f"{b.register_rel} conventions.decisions.{did}"
        question, affects, effect = need(d, "question", where), need(d, "affects", where), need(d, "effect", where)
        for rid in affects:
            if rid not in b.by_id:
                fail(f"{where}: affects unknown requirement {rid}")
        tagged = sorted(r["id"] for r in b.reqs if did in (r.get("gate_decisions") or []))
        if sorted(affects) != tagged:
            fail(f"{where}: affects {sorted(affects)} but requirements with gate_decisions {did} are {tagged}")
        options = []
        if has_options:
            options = [o.strip() for o in str(need(d, "options", where)).split(OPTION_SPLIT)]
        elif "options" in d:
            fail(f"{where}: unexpected 'options' (branch 2 decisions store the option only in 'chosen')")
        reading = [(rid, " ".join(mentions(b.by_id[rid].get("interpretation", ""), did))) for rid in affects]
        reading = [(rid, s) for rid, s in reading if s]
        text = " ".join(map(str, (question, effect, d.get("chosen", ""), " ".join(options))))
        paras = b.paras_of(affects) + [p for p in b.paras_in_text(text) if p not in b.paras_of(affects)]
        item = dict(id=did, question=question, affects=affects, effect=effect, options=options, reading=reading,
                    paras=paras)
        status = d.get("status", "decided")
        if status == "open":
            for k in ("recommendation", "current"):
                item[k] = need(d, k, where)
            if "chosen" in d:
                fail(f"{where}: open decision with a 'chosen' option")
            b.open_decisions.append(item)
        elif status == "decided":
            for k in ("chosen", "date", "decided_by"):
                item[k] = need(d, k, where)
            b.decisions.append(item)
        else:
            fail(f"{where}: unknown status '{status}'")


def read_interpretations(b: Branch):
    for icid, text in need(b.data["conventions"], "interpretations", f"{b.register_rel} conventions").items():
        if not re.fullmatch(r"IC-\d+", icid):
            fail(f"{b.register_rel}: interpretation id '{icid}' is not IC-nn")
        users = [r["id"] for r in b.reqs if re.search(rf"\b{icid}\b", yaml.safe_dump(r))]
        b.interpretations.append(dict(id=icid, link=b.reg_link(icid, "interpretations", icid), text=one_line(text),
                                      users=users, paras=b.paras_in_text(one_line(text))))


def read_open_norms(b: Branch):
    for r in b.reqs:
        if r["type"] == "open_norm":
            if r["executable"]:
                fail(f"{b.register_rel}: {r['id']} is an open_norm but executable")
            b.open_norms.append((r["id"], r["title"], need(r, "implementation_note", f"{b.register_rel} {r['id']}")))


def read_parameters(b: Branch):
    params = need(b.data["conventions"], "company_parameters", f"{b.register_rel} conventions")
    used = {}
    for r in b.reqs:
        for p in (r.get("parameters") or {}):
            if p not in params:
                fail(f"{b.register_rel}: {r['id']} uses parameter {p} not declared in conventions.company_parameters")
            if "no default" not in str(r["parameters"][p]):
                fail(f"{b.register_rel}: {r['id']} parameter {p} is not marked 'no default'")
            used.setdefault(p, []).append(r["id"])
    for name, spec in params.items():
        where = f"{b.register_rel} conventions.company_parameters.{name}"
        for k in ("type", "origin", "ref"):
            need(spec, k, where)
        if name not in used:
            fail(f"{where}: declared but used by no requirement")
        b.parameters.append(dict(name=name, link=b.reg_link(f"`{name}`", "company_parameters", name),
                                 type=spec["type"], open=f"{spec['ref']} (origin: {spec['origin']})",
                                 used=used[name]))


# ------------------------------------------------------------------ branch-specific readers
def read_branch1(b: Branch):
    """Branch 1 predates the gate workflow: no conventions.decisions, interpretations or company_parameters.
    Its interpretation choices are conventions.comparison and conventions.no_growth, plus the 'open_norm' text of
    parameterised requirements; its company choices are optional inputs of the requirements."""
    conv = need(b.data, "conventions", b.register_rel)
    for key in ("decisions", "interpretations", "company_parameters", "company_methods"):
        if key in conv:
            fail(f"{b.register_rel}: conventions.{key} now exists; extend read_branch1 to read it")
    numeric = [r["id"] for r in b.reqs if r["type"] == "numeric_limit"]
    if not numeric:
        fail(f"{b.register_rel}: no numeric_limit requirements for conventions.comparison")
    for key in ("comparison", "no_growth"):
        text = one_line(need(conv, key, b.register_rel))
        users = numeric if key == "comparison" else [r for r in numeric if "table_6" in str(b.by_id[r]["source"])
                                                     or "table_2" in str(b.by_id[r]["source"])]
        if not users:
            fail(f"{b.register_rel}: no requirement uses conventions.{key}")
        b.interpretations.append(dict(id=f"conventions.{key}", link=b.reg_link(f"conventions.{key}", key),
                                      text=text, users=users, paras=b.paras_of(users)))
    for r in b.reqs:
        if r.get("open_norm"):
            b.interpretations.append(dict(id=r["id"], link=b.req_link(r["id"]), text=one_line(r["open_norm"]),
                                          users=[r["id"]], paras=b.paragraphs(r["id"])))
    read_open_norms(b)
    expected = {  # company inputs: fixed list, each must still exist in the register
        "company_limit": "Limit for cells Annex 1 leaves 'not predetermined' (grade D in operation)",
        "stricter_action_limit": "Stricter action limit than Table 5 or 6 (9.9 allows it)",
        "alert_level": "Alert level, which Annex 1 requires but does not quantify (9.9, 9.10)",
        "consecutive_threshold": "Number of consecutive low >= 5 um counts that triggers an investigation",
    }
    for name, label in expected.items():
        users = [r["id"] for r in b.reqs if name in (r.get("inputs") or {})]
        if not users:
            fail(f"{b.register_rel}: company input '{name}' is used by no requirement")
        b.parameters.append(dict(name=name, link=f"`{name}`", type=one_line(b.by_id[users[0]]["inputs"][name]),
                                 open=label, used=users))


def read_branch2(b: Branch):
    conv = need(b.data, "conventions", b.register_rel)
    if "company_methods" in conv:
        fail(f"{b.register_rel}: conventions.company_methods now exists; extend read_branch2 to read it")
    read_decisions(b, has_options=False)
    read_interpretations(b)
    read_open_norms(b)
    read_parameters(b)


def read_branch3(b: Branch):
    conv = need(b.data, "conventions", b.register_rel)
    read_decisions(b, has_options=True)
    read_interpretations(b)
    read_open_norms(b)
    read_parameters(b)
    forms = need(conv, "forms", b.register_rel)
    method_reqs = need(need(forms, "company_method", f"{b.register_rel} conventions.forms"), "requirements",
                       f"{b.register_rel} conventions.forms.company_method")
    for mid, m in need(conv, "company_methods", b.register_rel).items():
        where = f"{b.register_rel} conventions.company_methods.{mid}"
        b.methods.append(dict(id=mid, link=b.reg_link(mid, "company_methods", mid), status=need(m, "status", where),
                              origin=need(m, "origin", where), formulas=need(m, "formulas", where),
                              used=method_reqs))
    text = need(conv, "not_checked", b.register_rel)
    items = re.findall(r"^N(\d+)\.\s+(.*?)(?=^N\d+\.|\Z)", text, flags=re.M | re.S)
    if not items:
        fail(f"{b.register_rel}: conventions.not_checked has no 'N<n>.' items")
    b.non_checks = [(f"N{n}", one_line(t), b.paras_in_text(one_line(t))) for n, t in items]


BRANCHES = [
    (lambda: Branch("B1", "Branch 1: cleanrooms and environmental monitoring (EU GMP Annex 1)",
                    "register/annex1.yaml", "source/annex1_extract.md", "reference/annex1.py", ",", False),
     read_branch1),
    (lambda: Branch("B2", "Branch 2: computerised systems (EU GMP Annex 11, 21 CFR Part 11)",
                    "register/annex11_part11.yaml", "source/annex11_part11_extract.md", "reference/annex11.py", ";",
                    False), read_branch2),
    (lambda: Branch("B3", "Branch 3: qualification and validation (EU GMP Annex 15, 21 CFR 211, FDA Process "
                          "Validation, EMA HBEL)",
                    "register/annex15.yaml", "source/annex15_extract.md", "reference/annex15.py", ";", True),
     read_branch3),
]


# ------------------------------------------------------------------ rendering
def render() -> str:
    branches = []
    for make, reader in BRANCHES:
        b = make()
        reader(b)
        branches.append(b)

    o: list[str] = []
    w = o.append
    w("# Where the regulations are vague, silent or open to interpretation")
    w("")
    w("<!-- Generated by tools/build_ambiguities.py from the registers, the source extracts and the implementations. "
      "Do not edit by hand; CI runs `python tools/build_ambiguities.py --check`. -->")
    w("")
    w("This document collects, per branch, every point where the GMP texts in scope leave room for interpretation, "
      "and what the project did with it. Nothing is filled in silently: each point is a gate decision taken by "
      "Steven, an interpretation written into the register, a company method, a company parameter without default, "
      "or an open norm left to QA.")
    w("")
    w("Each item shows three things side by side, the way an inspector would read it:")
    w("")
    w("1. **The text**: the paragraph as it stands in the source extract, linked to its row. The extracts are "
      "summaries in our own words. Each quote states its verification status: *verified against* the official text "
      "in `source/official/` (branches 1 and 2: `checks/extract_review.md`; branch 3: "
      "`docs/verbatim-check-annex15.md`), or *not verified verbatim*. Each quote also gives the strength of the "
      "official wording: *must*, *should*, *may*, *recommendation* (FDA guidance \"should\", not required; "
      "branch 3 only), *statement* or *definition*.")
    w("2. **The reading**: the decision or interpretation, linked to its id in the register.")
    w("3. **The code**: the DMN decision and the Python reference function that implement it. Where an "
      f"implementation does not exist yet, the item says \"{NOT_YET}\".")
    w("")
    w("Registers read: " + ", ".join(f"`{b.register_rel}` v{b.version}" for b in branches) + ".")
    w("")
    w("## Summary")
    w("")
    w("| Branch | Gate decisions taken | Gate decisions open | Cross-cutting interpretations | Company methods "
      "| Open norms (not executable) | Company parameters |")
    w("|---|---|---|---|---|---|---|")
    tot = [0] * 6
    for b in branches:
        row = [len(b.decisions), len(b.open_decisions), len(b.interpretations), len(b.methods),
               len(b.open_norms), len(b.parameters)]
        tot = [x + y for x, y in zip(tot, row)]
        w(f"| [{b.key}](#{b.key.lower()}) | " + " | ".join(map(str, row)) + " |")
    w("| **Total** | " + " | ".join(f"**{x}**" for x in tot) + " |")
    w("")
    w("How to read the columns:")
    w("")
    w("- **Gate decisions**: questions the text does not settle, put to Steven at gate 2 with options and a "
      "recommendation. *Open* means not yet decided; the register then applies a stated current behaviour.")
    w("- **Cross-cutting interpretations**: readings that apply to many requirements (for branch 1, the conventions "
      "in the register header and the `open_norm` notes).")
    w("- **Company methods**: calculations no source in scope prescribes, implemented as the company's method and "
      "labelled as such.")
    w("- **Open norms**: requirements with words such as \"appropriate\", \"where justified\" or \"periodically\" "
      "and no measurable criterion. They stay in the register for traceability but are not executed.")
    w("- **Company parameters**: values the text leaves to the company (intervals, thresholds). They have no "
      "default; a check without its parameter does not pass silently.")
    w("")

    w("## Open decisions")
    w("")
    opened = [(b, d) for b in branches for d in b.open_decisions]
    if not opened:
        w("None.")
        w("")
    for b, d in opened:
        w(f"### {b.key} {d['id']}: {one_line(d['question'])}")
        w("")
        o.extend(b.source_lines(d["paras"]))
        w(f"- **Register:** {b.reg_link(d['id'], 'decisions', d['id'])} in `{b.register_rel}`")
        w("- **Options:**")
        for opt in d["options"]:
            w(f"  - {one_line(opt)}")
        w(f"- **Recommendation:** {one_line(d['recommendation'])}")
        w(f"- **What happens now:** option {one_line(d['current'])} applies until Steven decides. {one_line(d['effect'])}")
        for rid, s in d["reading"]:
            w(f"- **Register reading ({rid}):** {s}")
        w("")
        o.extend(b.impl_table(d["affects"]))

    for b in branches:
        w(f'<a id="{b.key.lower()}"></a>')
        w("")
        w(f"## {b.title}")
        w("")
        w(f"Register: [`{b.register_rel}`](../{b.register_rel}) v{b.version}. "
          f"Source text: [`{b.extract_rel}`](../{b.extract_rel}). Reference implementation: `{b.reference_rel}`"
          + (f" ({NOT_YET})" if not (ROOT / b.reference_rel).exists() else "") + ".")
        w("")

        w(f"### {b.key} decisions taken")
        w("")
        if b.key == "B1":
            w("Branch 1 was built before the gate workflow; its register has no `conventions.decisions`. Its "
              "interpretation choices are the conventions and notes in the next section, explained in "
              "[explanation.md](explanation.md).")
            w("")
        for d in b.decisions:
            w(f"#### {b.key} {d['id']}: {one_line(d['question'])}")
            w("")
            o.extend(b.source_lines(d["paras"]))
            w(f"- **Register:** {b.reg_link(d['id'], 'decisions', d['id'])}")
            if d["options"]:
                w(f"- **Options put to the gate:** {'; '.join(one_line(x) for x in d['options'])}")
            w(f"- **Chosen:** {one_line(d['chosen'])} (decided by {d['decided_by']}, {d['date']})")
            w(f"- **Effect in the register:** {one_line(d['effect'])}")
            for rid, s in d["reading"]:
                w(f"- **Why ({rid}):** {s}")
            w("")
            o.extend(b.impl_table(d["affects"]))

        w(f"### {b.key} cross-cutting interpretations")
        w("")
        for it in b.interpretations:
            w(f"#### {b.key} {it['link']}")
            w("")
            o.extend(b.source_lines(it["paras"]))
            w(f"- **Reading:** {it['text']}")
            if it["users"]:
                w("")
                o.extend(b.impl_table(it["users"]))
            else:
                w(f"- **Implemented in:** every check of the branch (no single requirement names it)")
                w("")

        w(f"### {b.key} company methods")
        w("")
        if not b.methods:
            w("None: every calculation in this branch comes from the text itself.")
            w("")
        for m in b.methods:
            w(f"#### {b.key} {m['link']}")
            w("")
            o.extend(b.source_lines(b.paras_of(m["used"])))
            w(f"- **Status:** {one_line(m['status'])}")
            w(f"- **Origin:** {one_line(m['origin'])}")
            w("- **Formulas:**")
            for fid, f in m["formulas"].items():
                w(f"  - `{fid}`: `{one_line(f)}`")
            w("")
            o.extend(b.impl_table(m["used"]))

        w(f"### {b.key} open norms left to the company")
        w("")
        w("Not executable: no implementation; QA judges these against the text.")
        w("")
        w(f"| Requirement | Paragraph | {b.source_heading()} | Why it is not executable |")
        w("|---|---|---|---|")
        for rid, _title, note in b.open_norms:
            w(f"| {b.req_link(rid)} | {', '.join(b.para_link(p) for p in b.paragraphs(rid))} "
              f"| {b.source_cell(rid)} | {cell(note)} |")
        w("")

        w(f"### {b.key} company parameters")
        w("")
        w("No parameter has a default value. Without it, the check does not pass: it gives `parameter_missing`"
          + (" or `limit_not_set`." if b.key == "B1" else "."))
        w("")
        w(f"| Parameter | Type | What the text leaves open | Used by | {b.source_heading()} "
          "| Implemented in |")
        w("|---|---|---|---|---|---|")
        for p in b.parameters:
            w(f"| {p['link']} | {cell(p['type'])} | {cell(p['open'])} | "
              f"{', '.join(b.req_link(r) for r in p['used'])} | "
              f"{b.source_cell(*p['used'])} | "
              f"{cell(' / '.join(f'{r}: {b.implementation(r)}' for r in p['used']))} |")
        w("")

        if b.non_checks:
            w(f"### {b.key} deliberate non-checks")
            w("")
            w(f"Points the register knowingly does not check ({b.reg_link('conventions.not_checked', 'not_checked')}), "
              "often because the text gives no limit or the export has no field for it. Not implemented by design.")
            w("")
            w(f"| Id | What is not checked and why | {b.source_heading()} |")
            w("|---|---|---|")
            for nid, text, paras in b.non_checks:
                src = " / ".join(f"{p}" + (f" [{b.rows[p]['strength']}]" if b.rows[p].get("strength") else "")
                                 + f": {b.rows[p]['text']}" for p in paras) or "—"
                w(f"| {nid} | {cell(text)} | {cell(src)} |")
            w("")

    w("---")
    w("")
    w("Learning and demonstration project, not a validated GxP system. Source paragraphs are summaries from the "
      "extracts in `source/`, not the verbatim regulation; the verbatim texts of branch 3 are in `source/official/`.")
    w("")
    return "\n".join(o)


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != text:
            print(f"{OUT.relative_to(ROOT)} is out of date: run python tools/build_ambiguities.py")
            return 1
        print(f"{OUT.relative_to(ROOT)} is up to date")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
