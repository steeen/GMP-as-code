"""Authoring tool: writes the DMN 1.3 files rules/a11_*.dmn for branch 2
(EU GMP Annex 11 (2011) and 21 CFR Part 11) from register/annex11_part11.yaml.

Everything that comes from the register is read from it, never typed here:
  - company parameter ranges (conventions.company_parameters, "integer a..b");
  - severity per requirement;
  - applies_if conditions (parsed: "path == value" / "path contains value", joined by " and ");
  - vocabularies (gmp/admin/read-only permission groups, owner-only components);
  - required value sets written in the rules as "required = {...}" or "values of {...}";
  - finding paths written in the rules as quoted strings ("security.lockout_threshold");
  - the minimum component count of CS-ES-07 (">= N" in its rule).
Vocabulary values named in a rule's prose (for example edit_audit_trail in CS-AT-02) are written here,
but each is asserted to be (a) a value of the right vocabulary and (b) a word of that requirement's rule
text, so a typo stops the script. rules/test_annex11_smoke.py checks the generated files against the
register again, independently of this script.

Provenance (prose next to code), generated, never typed here: every decision table and every rule row carries the
requirement id(s) it implements with their severity, the source paragraph ids of those requirements (register
source.paragraph, "; "-separated) with the extract text, strength and verification of each paragraph
(source/annex11_part11_extract.md, columns Paragraph | Content | Type | Strength | Src | Verification), the gate
decisions (conventions.decisions, with the chosen option on decision level), the interpretations (IC-xx) the
requirement's rule or interpretation text cites, and the basis flags (severity recommendation/mixed under D2, open
norm made concrete by company parameters, gate decisions, interpretation text in the register), flagged as
interpretation. Tables that implement a register convention (E3, severity routing) carry the convention ids
instead; the rows of 'Company parameter ranges' and 'Severity per requirement' carry the provenance of the
requirements that use that parameter or have that severity. The prose is added by annotate() after a model is
built, so the tables themselves are untouched.

The .dmn files are the executable source of truth; this script does not run during evaluation.
Variable names in the DMN are the register paths with "." replaced by "_"
(security.lockout_threshold -> security_lockout_threshold).

Usage:  python3 rules/generate_annex11_dmn.py
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from generate_dmn import ANY, Model, q

HERE = Path(__file__).resolve().parent
REGISTER = HERE.parent / "register" / "annex11_part11.yaml"
EXTRACT = HERE.parent / "source" / "annex11_part11_extract.md"

REG = yaml.safe_load(REGISTER.read_text(encoding="utf-8"))
CONV = REG["conventions"]
VOC = CONV["vocabularies"]
REQ = {r["id"]: r for r in REG["requirements"]}
EXECUTABLE = [r["id"] for r in REG["requirements"] if r.get("executable")]
DECISIONS = CONV["decisions"]
VERSION = REG["catalog"]["register_version"]

NS_OLD = "https://gmp-as-code/annex1/"
NS_NEW = "https://gmp-as-code/annex11/"


def v(path: str) -> str:
    """DMN variable name of a register path."""
    return path.replace(".", "_")


def rule_text(rid: str) -> str:
    return REQ[rid]["rule"]


def quoted(rid: str) -> list[str]:
    """Quoted strings in the rule text, in order of appearance (finding paths and values)."""
    return re.findall(r'"([^"]+)"', rule_text(rid))


def named(rid: str, vocab: str, *values: str) -> list[str]:
    """Vocabulary values named in a rule's prose: assert they exist in the vocabulary and in the rule."""
    for value in values:
        assert value in VOC[vocab], (rid, value, vocab)
        assert re.search(rf"\b{re.escape(value)}\b", rule_text(rid)), (rid, value)
    return list(values)


def required_set(rid: str) -> list[str]:
    m = re.search(r"(?:required = |values of )\{([^}]*)\}", rule_text(rid))
    assert m, rid
    return [x.strip() for x in m.group(1).split(",")]


def contains(var: str, value: str) -> str:
    return f'list contains({var}, {q(value)})'


def any_of(var: str, values) -> str:
    return "(" + " or ".join(contains(var, x) for x in values) + ")"


def title(rid: str) -> str:
    return f"{rid} {REQ[rid]['decision']}"


def lst(*items: str) -> str:
    return "[" + ", ".join(q(x) for x in items) + "]"


EMPTY = "[]"
FINDINGS = q("findings")


# ============================================================ extract and provenance
def parse_extract() -> dict[str, tuple[str, str, str]]:
    """paragraph id -> (content, verification, strength) from the tables of source/annex11_part11_extract.md
    (columns: Paragraph | Content | Type | Strength | Src | Verification)."""
    out = {}
    for line in EXTRACT.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| "):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 6 or cells[0] in ("Paragraph", "Src") or set(cells[0]) <= set("-"):
            continue
        out[cells[0]] = (cells[1], cells[5], cells[3])
    return out


EXTRACT_ROWS = parse_extract()


def paragraphs(rid: str) -> list[str]:
    return [p.strip() for p in REQ[rid]["source"]["paragraph"].split(";")]


def interpretation_ids(rid: str) -> list[str]:
    text = " ".join(str(REQ[rid].get(k, "")) for k in ("rule", "interpretation"))
    return sorted(set(re.findall(r"IC-\d{2}", text)))


def basis_flags(rid: str) -> list[str]:
    r = REQ[rid]
    flags = []
    if r.get("severity") == "recommendation":
        flags.append("interpretation: reported as recommendation (D2, conventions.severity S2)")
    elif r.get("severity") == "mixed":
        flags.append("interpretation: mixed severity (D2, conventions.severity S3)")
    params = list(r.get("parameters") or {})
    if params and r.get("type") == "open_norm_parameterised":
        flags.append("interpretation: open norm made concrete by company parameters (" + ", ".join(params) + ")")
    elif params:
        flags.append("company parameters (" + ", ".join(params) + ")")
    if r.get("gate_decisions"):
        flags.append("interpretation: shaped by gate decisions " + ", ".join(r["gate_decisions"]))
    if r.get("interpretation"):
        flags.append("interpretation text in the register")
    return flags or ["regulation text as written (no interpretation recorded)"]


def decision_label(d: str, long: bool) -> str:
    spec = DECISIONS[d]
    if spec.get("status") == "open":
        return (f"{d} (OPEN, not decided; current behaviour {spec['current']}"
                + (f": {spec['question']}" if long else "") + ")")
    return f"{d} (chosen: {spec['chosen']})" if long else d


def provenance(rids: list[str], long: bool) -> str:
    paras = list(dict.fromkeys(p for rid in rids for p in paragraphs(rid)))
    decs = list(dict.fromkeys(d for rid in rids for d in REQ[rid].get("gate_decisions") or []))
    ics = sorted({i for rid in rids for i in interpretation_ids(rid)})
    parts = ["Requirements: " + ", ".join(f"{r} ({REQ[r]['severity']})" for r in rids) + "."]
    src = []
    for p in paras:
        content, verification, strength = EXTRACT_ROWS[p]
        src.append(f'{p} [{strength}] [{verification}]: "{content}"')
    parts.append("Source: " + " | ".join(src) + ".")
    parts.append("Gate decisions: " + (", ".join(decision_label(d, long) for d in decs) if decs else "none") + ".")
    parts.append("Interpretations: " + (", ".join(ics) if ics else "none") + ".")
    parts.append("Basis: " + " | ".join(f"{rid}: " + "; ".join(basis_flags(rid)) for rid in rids) + ".")
    return " ".join(parts)


def convention_provenance(ids: str) -> str:
    return (f"Register convention ({ids}) of register/annex11_part11.yaml v{VERSION}; evaluation mechanics, "
            "no source paragraph of its own. Basis: register convention.")


def param_users(name: str) -> list[str]:
    users = [r for r in EXECUTABLE if name in (REQ[r].get("parameters") or {})]
    assert users, name
    return users


# decision id -> convention ids, for the shared tables of a11_common.dmn
CONVENTION_TABLES = {"parameter_check": "evaluation_order E3, validation V8",
                     "finding_routing": "severity S1-S3, D2",
                     "outcome_from_findings": "severity S1-S3, D2"}
# decision id -> (convention ids, requirements of a row from its first input entry)
ROW_KEYED_TABLES = {"parameter_ranges": ("company_parameters, validation V8", param_users),
                    "severity": ("severity S1-S5, D2", lambda rid: [rid])}
RID_IN_NAME = re.compile(r"(CS-[A-Z]{2}-\d{2})\b")


def annotate(m: Model) -> Model:
    """Appends the provenance to the file, every decision and every rule row (descriptions only)."""
    file_rids: list[str] = []
    for d in m.decisions:
        if d["id"] in CONVENTION_TABLES:
            text = convention_provenance(CONVENTION_TABLES[d["id"]])
            d["description"] += " " + text
            d["rules"] = [(i, o, f"{n or 'Rule row'} || {text}") for i, o, n in d["rules"]]
            continue
        if d["id"] in ROW_KEYED_TABLES:
            ids, users = ROW_KEYED_TABLES[d["id"]]
            d["description"] += " " + convention_provenance(ids)
            rows = []
            for i, o, n in d["rules"]:
                rids = users(i[0].strip('"'))
                file_rids += rids
                rows.append((i, o, f"{n or 'Rule row'} || {provenance(rids, long=False)}"))
            d["rules"] = rows
            continue
        if d["id"].startswith("scope_"):
            rids = scopes()[d["id"][len("scope_"):]][1]
        else:
            rids = [RID_IN_NAME.match(d["name"]).group(1)]
        file_rids += rids
        d["description"] += " " + provenance(rids, long=True)
        short = provenance(rids, long=False)
        d["rules"] = [(i, o, f"{n or 'Rule row'} || {short}") for i, o, n in d["rules"]]
    m.doc += " " + provenance([r for r in EXECUTABLE if r in file_rids], long=True)
    return m


def model(ident: str, name: str, rids: list[str], extra: str = "") -> Model:
    doc = (f"Implements {', '.join(rids)} of register/annex11_part11.yaml v{REG['catalog']['register_version']} "
           f"(decisions: {', '.join(REQ[r]['decision'] for r in rids)}). Variable names are register paths with "
           "'.' replaced by '_'. Python glue (rules/annex11_dmn.py) validates the inputs (V1-V8), orders the "
           "evaluation (E1-E3), iterates lists and does date arithmetic; every mapping from conditions to an "
           "outcome or finding is in the tables below. Output 'status' = 'findings' means: continue to the "
           "severity tables in a11_common.dmn; any other value is the outcome itself. " + extra)
    return Model(ident, name, doc)


def add_inputs(m: Model, items) -> None:
    seen = {i[1] for i in m.inputs}
    for name, tr in items:
        if name not in seen:
            m.input_data(name, tr)
            seen.add(name)


# ============================================================ common: parameters, severity
def model_common() -> Model:
    m = Model("a11_common", "Annex 11 / Part 11 common tables: parameter ranges, E3, severity",
              "Shared tables of register/annex11_part11.yaml: conventions.company_parameters (ranges, V8), the "
              "E3 step for requirements whose rule is '1. E1-E3.', and conventions.severity (S1-S3). Used by every "
              "executable requirement: " + ", ".join(EXECUTABLE) + ".")
    add_inputs(m, [("parameter_name", "string"), ("parameter_status", "string"), ("requirement_id", "string"),
                   ("finding_label", "string"), ("mandatory_finding_count", "number"),
                   ("recommendation_finding_count", "number")])
    rules = []
    for name, spec in CONV["company_parameters"].items():
        mm = re.fullmatch(r"integer (\d+)\.\.(\d+)", spec["type"])
        assert mm, (name, spec)
        rules.append(([q(name)], [mm.group(1), mm.group(2)], f"{name}: {spec['type']} (no default)"))
    m.decision("parameter_ranges", "Company parameter ranges",
               "conventions.company_parameters: allowed integer range per company parameter (V8). A parameter "
               "that is present but not an integer within [minimum, maximum] is invalid_input; absent is "
               "parameter_missing. No parameter has a default.",
               "UNIQUE", [("parameter_name", "string")], [("minimum", "number"), ("maximum", "number")],
               rules, required_inputs=["parameter_name"])
    m.decision("parameter_check", "Company parameter check (E3)",
               "E3 for requirements whose rule starts with '1. E1-E3.' and that have parameters (CS-AC-06, "
               "CS-PW-03, CS-PW-04, CS-PW-05). parameter_status comes from the V8 validation in the glue: "
               "'invalid' (some parameter present but out of range), else 'missing' (some parameter absent), "
               "else 'valid'.",
               "FIRST", [("parameter_status", "string")], [("status", "string")],
               [([q("invalid")], [q("invalid_input")], "E3: any parameter present and invalid -> invalid_input"),
                ([q("missing")], [q("parameter_missing")], "E3: then any parameter absent -> parameter_missing"),
                ([ANY], [FINDINGS], "E3 passed: continue with the rule steps")],
               required_inputs=["parameter_status"])
    m.decision("severity", "Severity per requirement",
               "Severity of every executable requirement (conventions.severity, decision D2).",
               "UNIQUE", [("requirement_id", "string")], [("severity", "string")],
               [([q(r)], [q(REQ[r]["severity"])], REQ[r]["title"]) for r in EXECUTABLE],
               required_inputs=["requirement_id"])
    m.decision("finding_routing", "Finding routing (S1-S3)",
               "Which output list a finding goes to. finding_label is null for requirements whose rule does not "
               "label findings; only severity mixed (CS-AT-08) labels them.",
               "FIRST", [("severity", "string"), ("finding_label", "string")], [("findings_list", "string")],
               [([q("mandatory"), ANY], [q("findings_mandatory")], "S1: findings of a mandatory requirement"),
                ([q("recommendation"), ANY], [q("findings_recommendation")],
                 "S2: findings of a recommendation requirement"),
                ([q("mixed"), q("mandatory")], [q("findings_mandatory")], "S3: finding labelled mandatory"),
                ([q("mixed"), q("recommendation")], [q("findings_recommendation")],
                 "S3: finding labelled recommendation")],
               required_decisions=["severity"], required_inputs=["finding_label"])
    m.decision("outcome_from_findings", "Outcome from findings (S1-S3)",
               "Outcome once the rule steps have produced their findings (routed by 'Finding routing').",
               "FIRST", [("mandatory_finding_count", "number"), ("recommendation_finding_count", "number")],
               [("outcome", "string")],
               [(["> 0", ANY], [q("non_compliant")], "S1/S3: any mandatory finding -> non_compliant"),
                ([ANY, "> 0"], [q("recommendation_not_met")],
                 "S2/S3: otherwise any recommendation finding -> recommendation_not_met"),
                ([ANY, ANY], [q("compliant")], "No finding -> compliant")],
               required_inputs=["mandatory_finding_count", "recommendation_finding_count"])
    return m


# ============================================================ applicability (E1)
COND = re.compile(r"^([a-z_]+\.[a-z_]+) (==|contains) ([a-z_]+)$")


def parse_applies_if(text: str) -> list[tuple[str, str, str]]:
    out = []
    for part in text.split(" and "):
        mm = COND.match(part.strip())
        assert mm, part
        out.append(mm.groups())
    return out


def literal(path: str, value: str) -> str:
    return value if value in ("true", "false") else q(value)


def satisfied(cond) -> str:
    path, op, value = cond
    return literal(path, value) if op == "==" else contains(v(path), value)


def violated(cond) -> str:
    path, op, value = cond
    return f"not({literal(path, value)})" if op == "==" else f"not({contains(v(path), value)})"


# scope id per applies_if text (names only; the conditions are parsed from the register)
SCOPE_NAMES = {
    "system.holds_batch_release_records == true": "batch_release_records",
    "system.used_for_batch_certification == true": "batch_certification",
    "system.electronic_signatures_used == true": "electronic_signatures",
    "system.electronic_signatures_used == true and signatures.method == non_biometric":
        "non_biometric_signatures",
    "system.electronic_signatures_used == true and signatures.method == non_biometric and signatures.components "
    "contains user_id and signatures.components contains password": "part11_300_scope",
    "system.electronic_signatures_used == true and signatures.method == non_biometric and signatures.components "
    "contains user_id and signatures.components contains password and security.password_authentication == local":
        "part11_300_scope_local_passwords",
}


def scopes() -> dict[str, tuple[str, list[str]]]:
    """scope name -> (applies_if text, requirement ids); every applies_if of the register must be named."""
    out: dict[str, tuple[str, list[str]]] = {}
    for rid in EXECUTABLE:
        text = REQ[rid].get("applies_if")
        if text:
            name = SCOPE_NAMES[text]
            out.setdefault(name, (text, []))[1].append(rid)
    return out


def model_applicability() -> Model:
    sc = scopes()
    all_rids = sorted({r for _, rids in sc.values() for r in rids})
    m = Model("a11_applicability", "Annex 11 / Part 11 applicability (applies_if, E1)",
              "applies_if conditions of " + ", ".join(all_rids) + ", one table per distinct applies_if. E1: the "
              "glue validates the input of each condition in order and calls the table after each validation; "
              "inputs not yet validated are null. 'pending' = the next condition's input has not been validated "
              "yet; 'not_applicable' = a condition is false (stop); 'applicable' = all conditions are true.")
    for name, (text, rids) in sc.items():
        conds = parse_applies_if(text)
        paths = list(dict.fromkeys(c[0] for c in conds))
        add_inputs(m, [(v(p), "string" if p.endswith("components") or "method" in p or "authentication" in p
                        else "boolean") for p in paths])
        rules = []
        done: dict[str, list[str]] = {p: [] for p in paths}   # satisfied tests per column so far

        def entries(override_path=None, override=None):
            row = []
            for p in paths:
                if p == override_path:
                    row.append(override)
                elif done[p]:
                    row.append(" and ".join(done[p]))
                else:
                    row.append(ANY)
            return row

        for k, cond in enumerate(conds, start=1):
            path = cond[0]
            if not done[path] and all(c[0] != path for c in conds[:k - 1]):
                rules.append((entries(path, "null"), [q("pending")],
                              f"Input of condition {k} ({path}) not validated yet"))
            prefix = done[path] + [violated(cond)]
            rules.append((entries(path, " and ".join(prefix)), [q("not_applicable")],
                          f"Condition {k} false: {' '.join(cond)}"))
            done[path].append(satisfied(cond))
        rules.append((entries(), [q("applicable")], "All conditions true"))
        m.decision(f"scope_{name}", f"Applicability {name}",
                   f"applies_if \"{text}\" of {', '.join(rids)}. Hit policy FIRST, conditions left to right.",
                   "FIRST", [(v(p), "string" if "components" in p or "method" in p or "authentication" in p
                              else "boolean") for p in paths],
                   [("applicability", "string")], rules, required_inputs=[v(p) for p in paths])
    return m


# ============================================================ building blocks
def single_finding_table(m: Model, rid: str, col: tuple[str, str], ok_entry: str, finding: str,
                         extra_steps=(), extra_cols=(), step_note="") -> None:
    """FIRST table: [ok] -> no finding; otherwise -> [finding]. extra_steps are rules placed before."""
    cols = list(extra_cols) + [col]
    pad = [ANY] * len(extra_cols)
    rules = list(extra_steps) + [
        (pad + [ok_entry], [FINDINGS, EMPTY], f"{step_note or 'Rule'}: compliant condition holds, no finding"),
        (pad + [ANY], [FINDINGS, lst(finding)], f"Otherwise finding {finding}"),
    ]
    m.decision(v(rid), title(rid), f"Rule of {rid} ({REQ[rid]['title']}). Hit policy FIRST.",
               "FIRST", cols, [("status", "string"), ("findings", None)], rules,
               required_inputs=[c[0] for c in cols])


def collect_table(m: Model, rid: str, cols, rules, label: bool = False, desc: str = "") -> None:
    outs = [("finding", "string")] + ([("finding_label", "string")] if label else [])
    rules = list(rules) + [([ANY] * len(cols), ["null"] * len(outs),
                            "Always matches; its null finding is dropped (no finding)")]
    m.decision(v(rid), title(rid),
               f"Rule of {rid} ({REQ[rid]['title']}). Hit policy COLLECT: every matching rule adds its finding. "
               + desc, "COLLECT", cols, outs, rules, required_inputs=[c[0] for c in cols])


def item_table(m: Model, ident: str, name: str, desc: str, cols, rules, scope: bool = False,
               ) -> None:
    outs = ([("in_scope", "boolean")] if scope else []) + [("is_finding", "boolean")]
    m.decision(ident, name, desc + " Hit policy FIRST. The glue calls this table once per list element and "
               "reports the element's key (user_id, role_id, record type name or change_id) when is_finding is true.",
               "FIRST", cols, outs, rules, required_inputs=[c[0] for c in cols])


def count_gate(m: Model, rid: str, count_var: str, desc: str) -> None:
    m.decision(v(rid) + "_scope", f"{rid} scope", desc, "FIRST", [(count_var, "number")],
               [("status", "string")],
               [(["0"], [q("not_applicable")], "No element in scope -> not_applicable"),
                ([ANY], [FINDINGS], "Continue: findings from the per-element table")],
               required_inputs=[count_var])


def interval_tables(m: Model, rid: str, last_path: str, param: str, finding: str) -> None:
    """Interval requirements (form interval): pre-checks (steps 2-5) and status (steps 6-8)."""
    last = v(last_path)
    add_inputs(m, [("system_operational_since", "date"), ("evaluation_date", "date"), (last, "date"),
                   ("parameter_status", "string"), ("computed_due_date", "date"),
                   ("due_date_in_range", "boolean")])
    m.decision(v(rid) + "_pre", f"{rid} pre-checks and base",
               f"Steps 2-5 of {rid}: not yet in GMP use, date after the evaluation date, E3 for {param}, "
               "base of the interval (IC-06). Hit policy FIRST.",
               "FIRST", [("system_operational_since", "date"), (last, "date"), ("parameter_status", "string")],
               [("status", "string"), ("base_date", "date")],
               [(["> evaluation_date", ANY, ANY], [q("not_applicable"), "null"],
                 "Step 2: operational_since > evaluation_date -> not_applicable"),
                ([ANY, "> evaluation_date", ANY], [q("invalid_input"), "null"],
                 f"Step 3: {last_path} after evaluation_date -> invalid_input"),
                ([ANY, ANY, q("invalid")], [q("invalid_input"), "null"], f"Step 4 (E3): {param} invalid"),
                ([ANY, ANY, q("missing")], [q("parameter_missing"), "null"], f"Step 4 (E3): {param} absent"),
                ([ANY, "null", ANY], [FINDINGS, "system_operational_since"],
                 "Step 5: never done -> base = operational_since (IC-06)"),
                ([ANY, ANY, ANY], [FINDINGS, last], f"Step 5: base = {last_path}")],
               required_inputs=["system_operational_since", last, "parameter_status", "evaluation_date"])
    m.decision(v(rid) + "_status", f"{rid} status",
               f"Steps 6-8 of {rid}. The glue computes computed_due_date = base_date + {param} calendar days; "
               "due_date_in_range is false when that date would be after 9999-12-31 (value_ranges.date_arithmetic). "
               "The interval is met on its due date. due_date is null on every outcome other than compliant and "
               "non_compliant.",
               "FIRST", [("due_date_in_range", "boolean"), ("evaluation_date", "date")],
               [("status", "string"), ("due_date", "date"), ("findings", None)],
               [([q_bool(False), ANY], [q("invalid_input"), "null", EMPTY],
                 "Step 6: due date after 9999-12-31 -> invalid_input"),
                ([ANY, "<= computed_due_date"], [FINDINGS, "computed_due_date", EMPTY],
                 "Step 7: evaluation_date <= due_date -> compliant"),
                ([ANY, ANY], [FINDINGS, "computed_due_date", lst(finding)],
                 f"Step 7: otherwise non_compliant, finding {finding}")],
               required_inputs=["due_date_in_range", "evaluation_date", "computed_due_date"])


def q_bool(b: bool) -> str:
    return "true" if b else "false"


def bool_requirement(m: Model, rid: str, path: str, good: bool, finding: str | None = None) -> None:
    add_inputs(m, [(v(path), "boolean")])
    single_finding_table(m, rid, (v(path), "boolean"), q_bool(good), finding or path)


# ============================================================ VA
def model_va() -> Model:
    rids = ["CS-VA-01", "CS-VA-02"]
    m = model("a11_va", "CS-VA Validation of application and infrastructure", rids)
    add_inputs(m, [("system_operational_since", "date"), ("evaluation_date", "date"),
                   ("system_validation_status", "string"), ("system_infrastructure_qualified", "boolean")])
    # The compliant value 'validated' is read from the rule text ("validation_status == validated").
    ok = re.search(r"validation_status == ([a-z_]+)", rule_text("CS-VA-01")).group(1)
    single_finding_table(m, "CS-VA-01", ("system_validation_status", "string"), q(ok), quoted("CS-VA-01")[0],
                         extra_cols=[("system_operational_since", "date")],
                         extra_steps=[(["> evaluation_date", ANY], [q("not_applicable"), EMPTY],
                                       "Step 2: operational_since > evaluation_date -> not_applicable")],
                         step_note="Step 3/4")
    m.decisions[-1]["req_i"].append("evaluation_date")
    assert "infrastructure_qualified == true" in rule_text("CS-VA-02")
    single_finding_table(m, "CS-VA-02", ("system_infrastructure_qualified", "boolean"), "true",
                         quoted("CS-VA-02")[0], extra_cols=[("system_operational_since", "date")],
                         extra_steps=[(["> evaluation_date", ANY], [q("not_applicable"), EMPTY],
                                       "Step 2: operational_since > evaluation_date -> not_applicable")],
                         step_note="Step 3/4")
    m.decisions[-1]["req_i"].append("evaluation_date")
    return m


# ============================================================ DA, BK, RC
def model_data() -> Model:
    rids = ["CS-DA-02", "CS-BK-01", "CS-BK-02", "CS-RC-01", "CS-RC-02", "CS-RC-03"]
    m = model("a11_data", "CS-DA / CS-BK / CS-RC Manual entry checks, backup and restore, record copies", rids)
    # CS-DA-02
    add_inputs(m, [("record_gmp_relevant", "boolean"), ("record_critical_manual_entry", "boolean"),
                   ("record_manual_entry_accuracy_check", "string"), ("critical_record_type_count", "number")])
    none = "none"
    assert "manual_entry_accuracy_check == none" in rule_text("CS-DA-02")
    item_table(m, "cs_da_02_item", "CS-DA-02 per record type",
               "Steps 2 and 4 of CS-DA-02: in_scope = GMP-relevant record type with critical manual entry (set C); "
               "finding = in C and manual_entry_accuracy_check == none.",
               [("record_gmp_relevant", "boolean"), ("record_critical_manual_entry", "boolean"),
                ("record_manual_entry_accuracy_check", "string")],
               [(["true", "true", q(none)], ["true", "true"], "Step 4: in C without accuracy check -> finding"),
                (["true", "true", ANY], ["true", "false"], "In C with second_person or electronic check"),
                ([ANY, ANY, ANY], ["false", "false"], "Not in C (not GMP-relevant or not critical; IC-04)")],
               scope=True)
    count_gate(m, "CS-DA-02", "critical_record_type_count", "Step 3 of CS-DA-02: C empty -> not_applicable.")
    # CS-BK-01
    p = "max_backup_interval_hours"
    f_sched, f_int = quoted("CS-BK-01")
    add_inputs(m, [("backup_scheduled", "boolean"), ("backup_interval_hours", "number"),
                   ("parameter_status", "string"), (p, "number")])
    m.decision("cs_bk_01", title("CS-BK-01"), "Steps 1-5 of CS-BK-01. Hit policy FIRST.", "FIRST",
               [("backup_scheduled", "boolean"), ("backup_interval_hours", "number"), ("parameter_status", "string")],
               [("status", "string"), ("findings", None)],
               [(["true", "null", ANY], [q("invalid_input"), EMPTY],
                 "Step 1: scheduled == true and interval_hours == null -> invalid_input"),
                ([ANY, ANY, q("invalid")], [q("invalid_input"), EMPTY], f"Step 2 (E3): {p} invalid"),
                ([ANY, ANY, q("missing")], [q("parameter_missing"), EMPTY], f"Step 2 (E3): {p} absent"),
                (["false", ANY, ANY], [FINDINGS, lst(f_sched)], f"Step 3: not scheduled -> finding {f_sched}"),
                ([ANY, f"<= {p}", ANY], [FINDINGS, EMPTY], f"Step 4: interval_hours <= {p} -> compliant"),
                ([ANY, ANY, ANY], [FINDINGS, lst(f_int)], f"Step 5: otherwise finding {f_int}")],
               required_inputs=["backup_scheduled", "backup_interval_hours", "parameter_status", p])
    # CS-BK-02
    interval_tables(m, "CS-BK-02", "backup.last_successful_restore_test_date", "restore_test_interval_days",
                    quoted("CS-BK-02")[0])
    # CS-RC-01..03
    assert "human_readable == true" in rule_text("CS-RC-01")
    bool_requirement(m, "CS-RC-01", "records_export.human_readable", True, quoted("CS-RC-01")[0])
    assert "electronic == true" in rule_text("CS-RC-02")
    bool_requirement(m, "CS-RC-02", "records_export.electronic", True, quoted("CS-RC-02")[0])
    assert "printout_shows_changes == true" in rule_text("CS-RC-03")
    bool_requirement(m, "CS-RC-03", "records_export.printout_shows_changes", True, quoted("CS-RC-03")[0])
    return m


# ============================================================ AT
def model_at() -> Model:
    rids = [f"CS-AT-0{i}" for i in range(1, 10)]
    m = model("a11_at", "CS-AT Audit trail", rids)
    add_inputs(m, [("record_gmp_relevant", "boolean"), ("record_audit_trail_enabled", "boolean"),
                   ("record_reason_for_change_required", "boolean"), ("record_retention_days", "number"),
                   ("audit_trail_retention_days", "number"), ("gmp_relevant_record_type_count", "number"),
                   ("role_permissions", "string"), ("user_status", "string"),
                   ("user_effective_permissions", "string"), ("audit_trail_events", "string"),
                   ("audit_trail_fields", "string"), ("audit_trail_export_human_readable", "boolean"),
                   ("audit_trail_export_electronic", "boolean")])
    # CS-AT-01
    item_table(m, "cs_at_01_item", "CS-AT-01 per record type",
               "Steps 2-3 of CS-AT-01: in_scope = gmp_relevant; finding = gmp_relevant and audit trail disabled.",
               [("record_gmp_relevant", "boolean"), ("record_audit_trail_enabled", "boolean")],
               [(["true", "false"], ["true", "true"], "Step 3: GMP-relevant, audit trail disabled -> finding"),
                (["true", ANY], ["true", "false"], "GMP-relevant, audit trail enabled"),
                ([ANY, ANY], ["false", "false"], "Not GMP-relevant: ignored (IC-04)")], scope=True)
    count_gate(m, "CS-AT-01", "gmp_relevant_record_type_count",
               "Step 2 of CS-AT-01: no GMP-relevant record type -> not_applicable.")
    # CS-AT-02
    perms = named("CS-AT-02", "permissions", "edit_audit_trail", "delete_audit_trail")
    item_table(m, "cs_at_02_item", "CS-AT-02 per role",
               "Step 2 of CS-AT-02: a role whose permissions contain edit_audit_trail or delete_audit_trail.",
               [("role_permissions", "string")],
               [([any_of("role_permissions", perms)], ["true"], "Role can edit or delete audit trail entries"),
                ([ANY], ["false"], "No finding")])
    # CS-AT-03
    setting = named("CS-AT-03", "permissions", "disable_audit_trail", "change_system_time")
    item_table(m, "cs_at_03_item", "CS-AT-03 per user",
               "Step 2 of CS-AT-03: active user whose effective permissions contain (disable_audit_trail or "
               "change_system_time) and at least one value of gmp_permissions ("
               + ", ".join(VOC["gmp_permissions"]) + ").",
               [("user_status", "string"), ("user_effective_permissions", "string")],
               [([q("active"), any_of("user_effective_permissions", setting) + " and "
                  + any_of("user_effective_permissions", VOC["gmp_permissions"])], ["true"],
                 "Active GMP user who can disable the audit trail or change the system time"),
                ([ANY, ANY], ["false"], "No finding (disabled accounts are ignored, IC-08)")])
    # CS-AT-04, CS-AT-05
    for rid, var in [("CS-AT-04", "audit_trail_events"), ("CS-AT-05", "audit_trail_fields")]:
        vocab = var
        req = required_set(rid)
        assert set(req) <= set(VOC[vocab]), rid
        collect_table(m, rid, [(var, "string")],
                      [([f"not({contains(var, x)})"], [q(x)], f"Required value {x} missing") for x in req],
                      desc=f"Required = {{{', '.join(req)}}} (step 2); each missing value is a finding (step 3).")
    # CS-AT-06
    item_table(m, "cs_at_06_item", "CS-AT-06 per record type",
               "Steps 2-3 of CS-AT-06: in_scope = gmp_relevant; finding = gmp_relevant and no enforced reason.",
               [("record_gmp_relevant", "boolean"), ("record_reason_for_change_required", "boolean")],
               [(["true", "false"], ["true", "true"], "Step 3: GMP-relevant, reason not required -> finding"),
                (["true", ANY], ["true", "false"], "GMP-relevant, reason required"),
                ([ANY, ANY], ["false", "false"], "Not GMP-relevant: ignored (IC-04)")], scope=True)
    count_gate(m, "CS-AT-06", "gmp_relevant_record_type_count",
               "Step 2 of CS-AT-06: no GMP-relevant record type -> not_applicable.")
    # CS-AT-07
    item_table(m, "cs_at_07_item", "CS-AT-07 per record type",
               "Steps 3-4 of CS-AT-07. null retention = indefinite. A record type retained longer than the audit "
               "trail (or indefinitely while the audit trail is not) is a finding.",
               [("record_gmp_relevant", "boolean"), ("audit_trail_retention_days", "number"),
                ("record_retention_days", "number")],
               [(["false", ANY, ANY], ["false", "false"], "Not GMP-relevant: ignored (IC-04)"),
                (["true", "null", ANY], ["true", "false"], "Step 3: audit trail retained indefinitely -> no finding"),
                (["true", ANY, "null"], ["true", "true"], "Step 4: record retained indefinitely -> finding"),
                (["true", ANY, "> audit_trail_retention_days"], ["true", "true"],
                 "Step 4: record retention > audit trail retention -> finding"),
                (["true", ANY, ANY], ["true", "false"], "Record retention <= audit trail retention")], scope=True)
    count_gate(m, "CS-AT-07", "gmp_relevant_record_type_count",
               "Step 2 of CS-AT-07: G (GMP-relevant record types) empty -> not_applicable.")
    # CS-AT-08 (mixed)
    f_hr, f_el = quoted("CS-AT-08")[:2]
    assert "mandatory finding" in rule_text("CS-AT-08") and "recommendation finding" in rule_text("CS-AT-08")
    collect_table(m, "CS-AT-08",
                  [("audit_trail_export_human_readable", "boolean"), ("audit_trail_export_electronic", "boolean")],
                  [(["false", ANY], [q(f_hr), q("mandatory")], f"Step 2: {f_hr} false -> mandatory finding"),
                   ([ANY, "false"], [q(f_el), q("recommendation")],
                    f"Step 3: {f_el} false -> recommendation finding (D2)")],
                  label=True, desc="Severity mixed: each finding carries its label (step 4, S3).")
    # CS-AT-09
    interval_tables(m, "CS-AT-09", "audit_trail.last_review_date", "audit_trail_review_interval_days",
                    quoted("CS-AT-09")[0])
    return m


# ============================================================ TM
def model_tm() -> Model:
    rids = ["CS-TM-01", "CS-TM-02", "CS-TM-03"]
    m = model("a11_tm", "CS-TM Time stamps and clock", rids)
    add_inputs(m, [("time_timestamp_source", "string")])
    assert "timestamp_source == system_clock" in rule_text("CS-TM-01")
    single_finding_table(m, "CS-TM-01", ("time_timestamp_source", "string"), q("system_clock"),
                         quoted("CS-TM-01")[0])
    assert "timestamps_include_utc_offset == true" in rule_text("CS-TM-02")
    bool_requirement(m, "CS-TM-02", "time.timestamps_include_utc_offset", True, quoted("CS-TM-02")[0])
    assert "clock_synchronised == true" in rule_text("CS-TM-03")
    bool_requirement(m, "CS-TM-03", "time.clock_synchronised", True, quoted("CS-TM-03")[0])
    return m


# ============================================================ CC, PR
def model_cc_pr() -> Model:
    rids = ["CS-CC-01", "CS-PR-01"]
    m = model("a11_cc_pr", "CS-CC / CS-PR Change control reference and periodic evaluation", rids)
    add_inputs(m, [("change_control_ref_is_null", "boolean"), ("change_control_ref_visible_length", "number")])
    item_table(m, "cs_cc_01_item", "CS-CC-01 per change",
               "Step 2 of CS-CC-01. The glue passes whether change_control_ref is null and its visible length = "
               "number of characters other than space, tab, carriage return and line feed.",
               [("change_control_ref_is_null", "boolean"), ("change_control_ref_visible_length", "number")],
               [(["true", ANY], ["true"], "change_control_ref is null -> finding"),
                ([ANY, "0"], ["true"], "Empty or whitespace-only reference -> finding"),
                ([ANY, ANY], ["false"], "Reference present")])
    interval_tables(m, "CS-PR-01", "periodic_review.last_date", "periodic_review_interval_days",
                    quoted("CS-PR-01")[0])
    return m


# ============================================================ AC
def model_ac() -> Model:
    rids = [f"CS-AC-0{i}" for i in range(1, 7)]
    m = model("a11_ac", "CS-AC Access control", rids)
    add_inputs(m, [("security_authentication_required", "boolean"), ("security_anonymous_access_enabled", "boolean"),
                   ("user_status", "string"), ("user_has_approval_record", "boolean"),
                   ("user_unapproved_role_count", "number"), ("user_shared", "boolean"),
                   ("user_effective_permissions", "string"), ("security_access_change_events_logged", "string"),
                   ("security_account_deletion_possible", "boolean"),
                   ("security_session_inactivity_timeout_minutes", "number"),
                   ("security_timeout_user_can_disable", "boolean"), ("max_inactivity_timeout_minutes", "number")])
    # CS-AC-01
    f_auth, f_anon = quoted("CS-AC-01")[:2]
    collect_table(m, "CS-AC-01", [("security_authentication_required", "boolean"),
                                  ("security_anonymous_access_enabled", "boolean")],
                  [(["false", ANY], [q(f_auth)], f"{f_auth} is false"),
                   ([ANY, "true"], [q(f_anon)], f"{f_anon} is true")])
    # CS-AC-02
    item_table(m, "cs_ac_02_item", "CS-AC-02 per user",
               "Steps 2-3 of CS-AC-02. The glue passes whether an approved_access entry with the same user_id "
               "(exact) exists and how many of the user's roles are not in that entry's roles.",
               [("user_status", "string"), ("user_has_approval_record", "boolean"),
                ("user_unapproved_role_count", "number")],
               [([q("active"), "false", ANY], ["true"], "Active user without approval record (D7) -> finding"),
                ([q("active"), "true", "> 0"], ["true"], "Active user holding a role that was not approved"),
                ([ANY, ANY, ANY], ["false"], "No finding (subset of approved roles, or disabled account)")])
    # CS-AC-03
    not_read_only = [p for p in VOC["permissions"] if p not in VOC["read_only_permissions"]]
    item_table(m, "cs_ac_03_item", "CS-AC-03 per user",
               "Step 2 of CS-AC-03: active shared account whose effective permissions contain any value not in "
               "read_only_permissions (" + ", ".join(VOC["read_only_permissions"]) + "). The list in the cell is "
               "vocabularies.permissions minus read_only_permissions.",
               [("user_status", "string"), ("user_shared", "boolean"), ("user_effective_permissions", "string")],
               [([q("active"), "true", any_of("user_effective_permissions", not_read_only)], ["true"],
                 "Active shared account with a permission beyond read-only (D4)"),
                ([ANY, ANY, ANY], ["false"], "No finding")])
    # CS-AC-04
    item_table(m, "cs_ac_04_item", "CS-AC-04 per user",
               "Step 2 of CS-AC-04: active user with at least one admin_permissions value and at least one "
               "gmp_permissions value.",
               [("user_status", "string"), ("user_effective_permissions", "string")],
               [([q("active"), any_of("user_effective_permissions", VOC["admin_permissions"]) + " and "
                  + any_of("user_effective_permissions", VOC["gmp_permissions"])], ["true"],
                 "Active user who is both administrator and GMP user (IC-07)"),
                ([ANY, ANY], ["false"], "No finding")])
    # CS-AC-05
    req = required_set("CS-AC-05")
    added = re.search(r"add ([a-z_]+) if account_deletion_possible == true", rule_text("CS-AC-05")).group(1)
    assert set(req + [added]) <= set(VOC["access_change_events"])
    var = "security_access_change_events_logged"
    collect_table(m, "CS-AC-05", [(var, "string"), ("security_account_deletion_possible", "boolean")],
                  [([f"not({contains(var, x)})", ANY], [q(x)], f"Required event {x} not logged") for x in req]
                  + [([f"not({contains(var, added)})", "true"], [q(added)],
                      f"{added} required because account deletion is possible, not logged")],
                  desc=f"Step 2: required = {{{', '.join(req)}}}, plus {added} if account_deletion_possible.")
    # CS-AC-06 (E3 via a11_common 'Company parameter check (E3)')
    f_to, f_dis = quoted("CS-AC-06")[:2]
    p = "max_inactivity_timeout_minutes"
    collect_table(m, "CS-AC-06", [(v(f_to), "number"), (v(f_dis), "boolean")],
                  [(["null", ANY], [q(f_to)], "Step 2: no time-out -> finding"),
                   ([f"> {p}", ANY], [q(f_to)], f"Step 2: time-out > {p} -> finding"),
                   ([ANY, "true"], [q(f_dis)], "Step 3: users can disable the time-out -> finding")],
                  desc="E3 (parameter check) runs before, in a11_common.dmn.")
    m.decisions[-1]["req_i"].append(p)
    return m


# ============================================================ PW
def model_pw() -> Model:
    rids = ["CS-PW-01", "CS-PW-02", "CS-PW-03", "CS-PW-04", "CS-PW-05", "CS-PW-06", "CS-PW-07", "CS-PW-10"]
    m = model("a11_pw", "CS-PW Identification codes and passwords", rids,
              "Applicability (D3, IC-10) is in a11_applicability.dmn.")
    add_inputs(m, [("user_id_key_account_count", "number")])
    # CS-PW-01
    item_table(m, "cs_pw_01_item", "CS-PW-01 per account",
               "Steps 2-3 of CS-PW-01. The glue groups all accounts (active and disabled, IC-08) by user_id_key "
               "(ASCII A-Z -> a-z only, IC-09) and passes the size of the account's group.",
               [("user_id_key_account_count", "number")],
               [(["> 1"], ["true"], "Collision: more than one account with the same user_id_key -> finding"),
                ([ANY], ["false"], "Unique user id")])
    # CS-PW-02
    pa, pc = "max_password_age_days", "credential_review_interval_days"
    f_cr, f_age = quoted("CS-PW-02")[:2]
    add_inputs(m, [("credential_review_last_date", "date"), ("parameter_status", "string"),
                   ("security_password_max_age_days", "number"), (pa, "number"),
                   ("system_operational_since", "date"), ("evaluation_date", "date"),
                   ("periodic_check_needed", "boolean"), ("due_date_in_range", "boolean"),
                   ("computed_due_date", "date")])
    m.decision("cs_pw_02_pre", "CS-PW-02 pre-checks and base",
               "Steps 1-5 of CS-PW-02 (D6a, D8). Hit policy FIRST. A null password_max_age_days (never expires) "
               f"does not satisfy '<= {pa}'.",
               "FIRST", [("credential_review_last_date", "date"), ("parameter_status", "string"),
                         ("security_password_max_age_days", "number"), ("system_operational_since", "date")],
               [("status", "string"), ("periodic_check_needed", "boolean"), ("base_date", "date")],
               [(["> evaluation_date", ANY, ANY, ANY], [q("invalid_input"), "false", "null"],
                 "Step 1: credential_review.last_date after evaluation_date -> invalid_input"),
                ([ANY, q("invalid"), ANY, ANY], [q("invalid_input"), "false", "null"],
                 "Step 2 (E3): a parameter invalid (both are required)"),
                ([ANY, q("missing"), ANY, ANY], [q("parameter_missing"), "false", "null"],
                 "Step 2 (E3): a parameter absent (both are required)"),
                ([ANY, ANY, f"<= {pa}", ANY], [FINDINGS, "false", "null"],
                 f"Step 3: password_max_age_days <= {pa} -> compliant"),
                ([ANY, ANY, ANY, "> evaluation_date"], [q("not_applicable"), "false", "null"],
                 "Step 4: no or too long expiry and operational_since > evaluation_date -> not_applicable"),
                (["null", ANY, ANY, ANY], [FINDINGS, "true", "system_operational_since"],
                 "Step 5: never checked -> base = operational_since"),
                ([ANY, ANY, ANY, ANY], [FINDINGS, "true", "credential_review_last_date"],
                 "Step 5: base = credential_review.last_date")],
               required_inputs=["credential_review_last_date", "parameter_status", "security_password_max_age_days",
                                pa, "system_operational_since", "evaluation_date"])
    m.decision("cs_pw_02_status", "CS-PW-02 status",
               f"Steps 5-7 of CS-PW-02. The glue computes computed_due_date = base_date + {pc} calendar days "
               "(due_date_in_range false if after 9999-12-31). No due_date output (see the register).",
               "FIRST", [("periodic_check_needed", "boolean"), ("due_date_in_range", "boolean"),
                         ("evaluation_date", "date")],
               [("status", "string"), ("findings", None)],
               [(["false", ANY, ANY], [FINDINGS, EMPTY], "Step 3 applied: expiry within the maximum"),
                ([ANY, "false", ANY], [q("invalid_input"), EMPTY], "Step 5: due date after 9999-12-31"),
                ([ANY, ANY, "<= computed_due_date"], [FINDINGS, EMPTY],
                 "Step 6: periodic credential check current -> compliant"),
                ([ANY, ANY, ANY], [FINDINGS, lst(f_cr, f_age)], "Step 7: otherwise non_compliant")],
               required_inputs=["periodic_check_needed", "due_date_in_range", "evaluation_date", "computed_due_date"])
    # CS-PW-03, 04, 05 (E3 via a11_common)
    add_inputs(m, [("security_password_min_length", "number"), ("min_password_length", "number"),
                   ("security_password_character_classes_required", "number"),
                   ("min_password_character_classes", "number"), ("security_lockout_threshold", "number"),
                   ("max_failed_login_attempts", "number")])
    assert "password_min_length >= min_password_length" in rule_text("CS-PW-03")
    single_finding_table(m, "CS-PW-03", ("security_password_min_length", "number"), ">= min_password_length",
                         quoted("CS-PW-03")[0], step_note="Step 2")
    m.decisions[-1]["req_i"].append("min_password_length")
    assert "password_character_classes_required >= min_password_character_classes" in rule_text("CS-PW-04")
    single_finding_table(m, "CS-PW-04", ("security_password_character_classes_required", "number"),
                         ">= min_password_character_classes", quoted("CS-PW-04")[0], step_note="Step 2")
    m.decisions[-1]["req_i"].append("min_password_character_classes")
    f_lock = quoted("CS-PW-05")[0]
    assert "lockout_threshold == null or lockout_threshold > max_failed_login_attempts" in rule_text("CS-PW-05")
    m.decision("cs_pw_05", title("CS-PW-05"), "Steps 2-3 of CS-PW-05 (D6b: no lockout is non_compliant). "
               "Hit policy FIRST.", "FIRST", [("security_lockout_threshold", "number")],
               [("status", "string"), ("findings", None)],
               [(["null"], [FINDINGS, lst(f_lock)], "Step 2: no lockout -> finding"),
                (["> max_failed_login_attempts"], [FINDINGS, lst(f_lock)],
                 "Step 2: threshold above the maximum -> finding"),
                ([ANY], [FINDINGS, EMPTY], "Step 3: compliant")],
               required_inputs=["security_lockout_threshold", "max_failed_login_attempts"])
    # CS-PW-06, 07
    assert "failed_logins_logged == true" in rule_text("CS-PW-06")
    bool_requirement(m, "CS-PW-06", "security.failed_logins_logged", True, quoted("CS-PW-06")[0])
    assert "alert_on_lockout == true" in rule_text("CS-PW-07")
    bool_requirement(m, "CS-PW-07", "security.alert_on_lockout", True, quoted("CS-PW-07")[0])
    # CS-PW-10
    interval_tables(m, "CS-PW-10", "credential_review.last_date", pc, quoted("CS-PW-10")[0])
    return m


# ============================================================ ES
def model_es() -> Model:
    rids = [f"CS-ES-{i:02d}" for i in range(1, 11)]
    m = model("a11_es", "CS-ES Electronic signatures", rids,
              "Applicability is in a11_applicability.dmn.")
    disp = "signatures_display_fields"
    add_inputs(m, [(disp, "string")])
    # CS-ES-01, 03
    for rid, value in [("CS-ES-01", "printed_name"), ("CS-ES-03", "meaning")]:
        named(rid, "signature_display_fields", value)
        assert quoted(rid) == [value], rid
        single_finding_table(m, rid, (disp, "string"), contains(disp, value), value)
    # CS-ES-02
    req = required_set("CS-ES-02")
    assert set(req) <= set(VOC["signature_display_fields"])
    collect_table(m, "CS-ES-02", [(disp, "string")],
                  [([f"not({contains(disp, x)})"], [q(x)], f"{x} not displayed") for x in req],
                  desc=f"Step 2: values of {{{', '.join(req)}}} not in display_fields.")
    # CS-ES-04, 05: findings are the input paths
    for rid, bad in [("CS-ES-04", False), ("CS-ES-05", True)]:
        paths = [k for k in REQ[rid]["inputs"] if k.startswith("signatures.")]
        add_inputs(m, [(v(p), "boolean") for p in paths])
        collect_table(m, rid, [(v(p), "boolean") for p in paths],
                      [([q_bool(bad) if j == i else ANY for j in range(len(paths))], [q(p)],
                        f"{p} is {q_bool(bad)}") for i, p in enumerate(paths)],
                      desc="Findings are the paths of the failing inputs (step 2).")
    # CS-ES-06
    add_inputs(m, [("user_shared", "boolean"), ("user_distinct_person_count", "number"), ("user_status", "string"),
                   ("user_effective_permissions", "string")])
    sign = named("CS-ES-06", "permissions", "sign")[0]
    item_table(m, "cs_es_06_item", "CS-ES-06 per account",
               "Steps 2-4 of CS-ES-06 (D4). The glue passes the number of distinct person_ids of the account.",
               [("user_shared", "boolean"), ("user_distinct_person_count", "number"), ("user_status", "string"),
                ("user_effective_permissions", "string")],
               [(["false", "> 1", ANY, ANY], ["true"],
                 "Step 2 (A): non-shared account (any status) assigned to more than one person -> finding"),
                (["true", ANY, q("active"), contains("user_effective_permissions", sign)], ["true"],
                 "Step 3 (B): active shared account that can sign -> finding"),
                ([ANY, ANY, ANY, ANY], ["false"], "No finding")])
    # CS-ES-07
    n = re.search(r"components >= (\d+)", rule_text("CS-ES-07")).group(1)
    add_inputs(m, [("signatures_distinct_component_count", "number")])
    single_finding_table(m, "CS-ES-07", ("signatures_distinct_component_count", "number"), f">= {n}",
                         quoted("CS-ES-07")[0], step_note="Step 2 (count computed by the glue)")
    # CS-ES-08
    f_first, f_nc = quoted("CS-ES-08")[:2]
    cols = [("first_signing_extra_count", "number"), ("first_signing_missing_count", "number"),
            ("non_continuous_signing_extra_count", "number"), ("non_continuous_signing_missing_count", "number")]
    add_inputs(m, cols)
    m.decision("cs_es_08", title("CS-ES-08"),
               "Steps 1-4 of CS-ES-08. The glue counts, per list, the values that are not in components (extra) and "
               "the values of components that are not in the list (missing). Hit policy FIRST.",
               "FIRST", cols, [("status", "string"), ("findings", None)],
               [(["> 0", ANY, ANY, ANY], [q("invalid_input"), EMPTY],
                 "Step 1: first_signing_components has a value not in components -> invalid_input"),
                ([ANY, ANY, "> 0", ANY], [q("invalid_input"), EMPTY],
                 "Step 1: non_continuous_signing_components has a value not in components -> invalid_input"),
                ([ANY, "> 0", ANY, "> 0"], [FINDINGS, lst(f_first, f_nc)], "Step 3: both lists incomplete"),
                ([ANY, "> 0", ANY, ANY], [FINDINGS, lst(f_first)], f"Step 3: {f_first} incomplete"),
                ([ANY, ANY, ANY, "> 0"], [FINDINGS, lst(f_nc)], f"Step 3: {f_nc} incomplete"),
                ([ANY, ANY, ANY, ANY], [FINDINGS, EMPTY], "Step 4: compliant")],
               required_inputs=[c[0] for c in cols])
    # CS-ES-09
    f_sub = quoted("CS-ES-09")[0]
    sub = "signatures_subsequent_signing_components"
    add_inputs(m, [("subsequent_signing_extra_count", "number"), (sub, "string")])
    for x in VOC["owner_only_components"]:
        assert x in rule_text("CS-ES-09")
    m.decision("cs_es_09", title("CS-ES-09"),
               "Steps 1-4 of CS-ES-09 (D5). owner_only_components = " + ", ".join(VOC["owner_only_components"])
               + ". Hit policy FIRST.", "FIRST",
               [("subsequent_signing_extra_count", "number"), (sub, "string")],
               [("status", "string"), ("findings", None)],
               [(["> 0", ANY], [q("invalid_input"), EMPTY],
                 "Step 1: subsequent_signing_components has a value not in components -> invalid_input"),
                ([ANY, any_of(sub, VOC["owner_only_components"])], [FINDINGS, EMPTY],
                 "Step 3: at least one owner-only component -> compliant"),
                ([ANY, ANY], [FINDINGS, lst(f_sub)], "Step 4: otherwise (also an empty list) -> finding")],
               required_inputs=["subsequent_signing_extra_count", sub])
    # CS-ES-10
    sob = named("CS-ES-10", "permissions", "sign_on_behalf")[0]
    add_inputs(m, [("role_permissions", "string"), ("security_passwords_retrievable", "boolean")])
    item_table(m, "cs_es_10_item", "CS-ES-10 per role", "Step 2 of CS-ES-10: role whose permissions contain "
               "sign_on_behalf.", [("role_permissions", "string")],
               [([contains("role_permissions", sob)], ["true"], "Role can sign on behalf of another user"),
                ([ANY], ["false"], "No finding")])
    f_pw = quoted("CS-ES-10")[0]
    single_finding_table(m, "CS-ES-10", ("security_passwords_retrievable", "boolean"), "false", f_pw,
                         step_note="Step 2 (system part)")
    return m


# ============================================================ BR
def model_br() -> Model:
    rids = ["CS-BR-01", "CS-BR-02"]
    m = model("a11_br", "CS-BR Batch release", rids, "Applicability is in a11_applicability.dmn.")
    add_inputs(m, [("user_status", "string"), ("user_effective_permissions", "string"),
                   ("user_qualified_person", "boolean"), ("signatures_batch_release_requires_signature", "boolean"),
                   ("system_electronic_signatures_used", "boolean")])
    rb = named("CS-BR-01", "permissions", "release_batch")[0]
    item_table(m, "cs_br_01_item", "CS-BR-01 per user",
               "Step 2 of CS-BR-01: active user who can release batches and is not a Qualified Person.",
               [("user_status", "string"), ("user_effective_permissions", "string"),
                ("user_qualified_person", "boolean")],
               [([q("active"), contains("user_effective_permissions", rb), "false"], ["true"],
                 "Active non-QP user with release_batch -> finding"),
                ([ANY, ANY, ANY], ["false"], "No finding")])
    f = quoted("CS-BR-02")[0]
    assert "batch_release_requires_signature == true and electronic_signatures_used == false" in rule_text("CS-BR-02")
    m.decision("cs_br_02", title("CS-BR-02"), "Steps 1-3 of CS-BR-02. Hit policy FIRST.", "FIRST",
               [("signatures_batch_release_requires_signature", "boolean"),
                ("system_electronic_signatures_used", "boolean")],
               [("status", "string"), ("findings", None)],
               [(["true", "false"], [q("invalid_input"), EMPTY],
                 "Step 1: signature required but electronic signatures not used -> invalid_input (inconsistent)"),
                (["true", ANY], [FINDINGS, EMPTY], "Step 3: batch release requires a signature -> compliant"),
                ([ANY, ANY], [FINDINGS, lst(f)], f"Step 3: otherwise finding {f}")],
               required_inputs=["signatures_batch_release_requires_signature", "system_electronic_signatures_used"])
    return m


FILES = {
    "a11_common.dmn": model_common,
    "a11_applicability.dmn": model_applicability,
    "a11_va_validation.dmn": model_va,
    "a11_da_bk_rc_data_backup_copies.dmn": model_data,
    "a11_at_audit_trail.dmn": model_at,
    "a11_tm_time.dmn": model_tm,
    "a11_cc_pr_change_review.dmn": model_cc_pr,
    "a11_ac_access.dmn": model_ac,
    "a11_pw_passwords.dmn": model_pw,
    "a11_es_signatures.dmn": model_es,
    "a11_br_batch_release.dmn": model_br,
}


def build(name: str) -> str:
    return annotate(FILES[name]()).xml().replace(NS_OLD, NS_NEW)


def main() -> None:
    missing = {p for r in EXECUTABLE for p in paragraphs(r) if p not in EXTRACT_ROWS}
    assert not missing, f"paragraph ids not in the extract: {sorted(missing)}"
    for name in FILES:
        (HERE / name).write_text(build(name), encoding="utf-8")
        print("written:", name)


if __name__ == "__main__":
    main()
