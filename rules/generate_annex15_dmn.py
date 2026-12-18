"""Authoring tool: writes the DMN 1.3 files rules/a15_*.dmn for branch 3 (EU GMP Annex 15 (2015),
21 CFR 211.63-211.68 / 211.100(a), FDA process validation (2011), EMA HBEL (2014)) from
register/annex15.yaml, source/annex15_extract.md and source/annex15_tables.yaml.

Read from the sources, never typed here:
  - company parameter ranges and kinds (conventions.company_parameters, "integer a..b" / "mapping ... a..b");
  - severity per requirement; the qualification level order (conventions.derived.level);
  - the CM-1 unit conversions and rounding rules (source/annex15_tables.yaml);
  - the CM-02 finding suffixes (conventions.outputs.findings_mandatory), the CM-1 formula names (F3-F6);
  - provenance of every decision table and every rule row: the source paragraph ids of the requirement(s)
    the table implements, the extract text of each paragraph (source/annex15_extract.md, with its
    verification status), the gate decisions (gate_decisions, with the chosen option or the open status),
    the interpretations (IC-xx) the requirement text cites, and the basis flags "interpretation" and
    "company method".
Vocabulary values and field names written in the tables below are asserted to be register values (and,
where a rule names them, words of that rule's text), so a typo stops the script. rules/test_annex15_smoke.py
checks the generated files against the register and the extract again, independently of this script.

The .dmn files are the executable source of truth; this script does not run during evaluation.

Usage:  python3 rules/generate_annex15_dmn.py
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from generate_dmn import ANY, Model, q

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REGISTER = ROOT / "register" / "annex15.yaml"
EXTRACT = ROOT / "source" / "annex15_extract.md"
TABLES = ROOT / "source" / "annex15_tables.yaml"

REG = yaml.safe_load(REGISTER.read_text(encoding="utf-8"))
CONV = REG["conventions"]
VOC = CONV["vocabularies"]
DECISIONS = CONV["decisions"]
REQ = {r["id"]: r for r in REG["requirements"]}
EXECUTABLE = [r["id"] for r in REG["requirements"] if r.get("executable")]
SRC_TABLES = yaml.safe_load(TABLES.read_text(encoding="utf-8"))
VERSION = REG["catalog"]["register_version"]

NS_OLD = "https://gmp-as-code/annex1/"
NS_NEW = "https://gmp-as-code/annex15/"

FINDINGS = q("findings")
T, F_ = "true", "false"


# ============================================================ extract and provenance
def parse_extract() -> dict[str, tuple[str, str, str]]:
    """paragraph id -> (content, verification, strength) from the tables of source/annex15_extract.md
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
    if r.get("form") == "company_method":
        flags.append("company method CM-1 (D12): formula not stated in any source in scope")
    if r.get("severity") == "recommendation":
        flags.append("interpretation: reported as recommendation (D19, conventions.severity S2)")
    elif r.get("severity") == "mixed":
        flags.append("interpretation: mixed severity (D19, conventions.severity S3)")
    if r.get("type") == "open_norm_parameterised":
        flags.append("interpretation: open norm made concrete by a company parameter")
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
    flags = list(dict.fromkeys(f for rid in rids for f in basis_flags(rid)))
    parts = ["Requirements: " + ", ".join(f"{r} ({REQ[r]['severity']})" for r in rids) + "."]
    src = []
    for p in paras:
        content, verification, strength = EXTRACT_ROWS[p]
        src.append(f'{p} [{strength}] [{verification}]: "{content}"')
    parts.append("Source: " + " | ".join(src) + ".")
    parts.append("Gate decisions: " + (", ".join(decision_label(d, long) for d in decs) if decs else "none") + ".")
    parts.append("Interpretations: " + (", ".join(ics) if ics else "none") + ".")
    parts.append("Basis: " + "; ".join(flags) + ".")
    return " ".join(parts)


def convention_provenance(ids: str) -> str:
    return (f"Register convention ({ids}) of register/annex15.yaml v{VERSION}; evaluation mechanics, "
            "no source paragraph of its own. Basis: register convention.")


# ============================================================ model helper
TYPES: dict[str, str] = {}


def typed(**kw: str) -> None:
    TYPES.update(kw)


typed(evaluation_date="date", parameter_status="string", parameter_name="string", requirement_id="string",
      finding_label="string", severity="string", mandatory_finding_count="number",
      recommendation_finding_count="number", element_count="number")


class M(Model):
    def __init__(self, ident: str, name: str, rids: list[str], extra: str = ""):
        self.rids = rids
        doc = (f"Implements {', '.join(rids)} of register/annex15.yaml v{VERSION} (decisions: "
               + ", ".join(REQ[r]["decision"] for r in rids) + "). Python glue (rules/annex15_dmn.py) validates the "
               "inputs (V1-V17), iterates lists, joins ids, adds days to dates and does the exact cleaning-limit "
               "arithmetic (R1-R5); every mapping from conditions to an outcome or a finding is in the tables "
               "below. Output 'status' = 'findings' means: continue; any other value is the outcome itself. "
               + extra + " " + provenance(rids, long=True))
        super().__init__(ident, name, doc)

    def var(self, name: str) -> None:
        if name not in {i[1] for i in self.inputs}:
            self.input_data(name, TYPES[name])

    def table(self, rids, ident, name, desc, hp, cols, outs, rules, refs=(), conv=None):
        """cols: input variable names; outs: [(name, typeRef)]; rules: [(entries, outputs, note)].
        rids: requirements whose provenance every rule carries; conv: convention ids instead of rids."""
        for c in list(cols) + list(refs):
            self.var(c)
        prov_long = convention_provenance(conv) if conv else provenance(rids, long=True)
        prov_short = convention_provenance(conv) if conv else provenance(rids, long=False)
        rows = [(e, o, f"{note} || {prov_short}") for e, o, note in rules]
        self.decision(ident, name, f"{desc} Hit policy {hp}. {prov_long}", hp, [(c, TYPES[c]) for c in cols],
                      outs, rows, required_inputs=list(dict.fromkeys(list(cols) + list(refs))))


def ident(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def scope_gate(m: M, rid: str, what: str, step: str) -> None:
    name = f"{rid} scope"
    m.table([rid], ident(name), name, f"{step} of {rid}: {what} empty -> not_applicable. element_count is the number "
            "of elements the per-element table put in scope (counted by the glue).", "FIRST", ["element_count"],
            [("status", "string")],
            [(["0"], [q("not_applicable")], f"{step}: {what} empty -> not_applicable"),
             ([ANY], [FINDINGS], "Continue with the rule steps")])


def per_element(m: M, rids, name, desc, cols, outs, rules, refs=()):
    m.table(rids, ident(name), name, desc + " The glue calls this table once per element and reports the element's "
            "finding text (ids joined by '/') when is_finding is true.", "FIRST", cols, outs, rules, refs)


def assert_words(rid: str, *words: str) -> None:
    text = REQ[rid]["rule"]
    for w in words:
        assert re.search(rf"\b{re.escape(w)}\b", text), (rid, w)


def vocab(name: str, *values: str) -> list[str]:
    for value in values:
        assert value in VOC[name], (name, value)
    return list(values)


IN_SCOPE, IS_FINDING = ("in_scope", "boolean"), ("is_finding", "boolean")


def no(): return [F_, F_]
def ok(): return [T, F_]
def bad(): return [T, T]


# ============================================================ common
PARAM_RE = re.compile(r"(integer|mapping of non-empty string to integer) (\d+)\.\.(\d+)")


def param_users(name: str) -> list[str]:
    return [r for r in EXECUTABLE if name in (REQ[r].get("parameters") or {})]


def model_common() -> M:
    m = M("a15_common", "Annex 15 common tables: parameter ranges, E3, severity", EXECUTABLE)
    rows = []
    for name, spec in CONV["company_parameters"].items():
        mm = PARAM_RE.fullmatch(spec["type"])
        assert mm, (name, spec)
        kind = "integer" if mm.group(1) == "integer" else "mapping"
        rows.append((name, kind, mm.group(2), mm.group(3)))
    typed(parameter_kind="string")
    # one table per parameter row would split the provenance; one UNIQUE table, each row with its user's provenance
    m.var("parameter_name")
    m.decision("company_parameter_ranges", "Company parameter ranges",
               "conventions.company_parameters and V8: kind (integer, or mapping of non-empty string to integer) "
               "and allowed integer range per company parameter. Present but not of that kind or out of range -> "
               "invalid_input; absent (or null) -> parameter_missing. No parameter has a default. Hit policy UNIQUE. "
               + convention_provenance("company_parameters, V8"),
               "UNIQUE", [("parameter_name", "string")],
               [("parameter_kind", "string"), ("minimum", "number"), ("maximum", "number")],
               [([q(n)], [q(k), lo, hi], f"{n}: {CONV['company_parameters'][n]['type']} (no default; origin "
                 f"{CONV['company_parameters'][n]['origin']}) || {provenance(param_users(n), long=False)}")
                for n, k, lo, hi in rows],
               required_inputs=["parameter_name"])
    m.table(None, "company_parameter_check_e3", "Company parameter check (E3)",
            "E3. parameter_status comes from the V8 validation in the glue: 'invalid' (a needed parameter present "
            "but not valid), else 'missing' (absent, or a needed mapping key lacking), else 'valid'. Each rule with "
            "parameters calls this table at the step its register text names.",
            "FIRST", ["parameter_status"], [("status", "string")],
            [([q("invalid")], [q("invalid_input")], "E3: a parameter present and invalid -> invalid_input"),
             ([q("missing")], [q("parameter_missing")], "E3: then a parameter absent or a needed key lacking -> "
              "parameter_missing"),
             ([ANY], [FINDINGS], "E3 passed: continue with the rule steps")], conv="E3, V8")
    m.var("requirement_id")
    m.decision("severity_per_requirement", "Severity per requirement",
               "Severity of every executable requirement (conventions.severity S1-S5, decision D19). Hit policy UNIQUE. "
               + convention_provenance("severity S1-S5, D19"),
               "UNIQUE", [("requirement_id", "string")], [("severity", "string")],
               [([q(r)], [q(REQ[r]["severity"])], f"{REQ[r]['title']} || {provenance([r], long=False)}")
                for r in EXECUTABLE], required_inputs=["requirement_id"])
    m.var("finding_label")
    m.decision("finding_routing_s1_s3", "Finding routing (S1-S3)",
               "Which output list a finding goes to. finding_label is null except for severity mixed (A15-OV-01), "
               "whose rule labels each finding. Hit policy FIRST. " + convention_provenance("severity S1-S3"),
               "FIRST", [("severity", "string"), ("finding_label", "string")], [("findings_list", "string")],
               [([q("mandatory"), ANY], [q("findings_mandatory")],
                 "S1: findings of a mandatory requirement || " + convention_provenance("S1")),
                ([q("recommendation"), ANY], [q("findings_recommendation")],
                 "S2: findings of a recommendation requirement || " + convention_provenance("S2")),
                ([q("mixed"), q("mandatory")], [q("findings_mandatory")],
                 "S3: finding labelled mandatory || " + convention_provenance("S3")),
                ([q("mixed"), q("recommendation")], [q("findings_recommendation")],
                 "S3: finding labelled recommendation || " + convention_provenance("S3"))],
               required_decisions=["severity_per_requirement"], required_inputs=["finding_label"])
    m.table(None, "outcome_from_findings_s1_s3", "Outcome from findings (S1-S3)",
            "Outcome once the rule steps have produced their findings (routed by 'Finding routing').", "FIRST",
            ["mandatory_finding_count", "recommendation_finding_count"], [("outcome", "string")],
            [(["> 0", ANY], [q("non_compliant")], "S1/S3: any mandatory finding -> non_compliant"),
             ([ANY, "> 0"], [q("recommendation_not_met")],
              "S2/S3: otherwise any recommendation finding -> recommendation_not_met"),
             ([ANY, ANY], [q("compliant")], "No finding -> compliant")], conv="severity S1-S3")
    return m


# ============================================================ derived terms
QS_LEVEL_USERS = ["A15-QS-01", "A15-QS-04", "A15-PV-02"]
QUALIFIED_USERS = ["A15-QS-04", "A15-PV-02"]
LEVEL_USERS = ["A15-QS-04", "A15-PV-02", "A15-CC-08"]
IMPLEMENTED_USERS = ["A15-CC-01", "A15-CC-02", "A15-CC-03", "A15-CC-04", "A15-CC-08", "A15-CC-09"]

typed(level="string", level_order="number", item_pq_required="boolean", item_pq_with_process_validation="boolean",
      final_level="string", pv_level="string", pq_with_process_validation_applies="boolean",
      item_gmp_use_since="date", in_gmp_use="boolean", change_implementation_date="date", implemented="boolean",
      stage_report_approved_date="date", stage_conditional_release_date="date", release_date="date",
      stage_superseded="boolean", stage_cycle_type="string", in_initial_cycle="boolean",
      stage_lowest_level_order="number", target_level_order="number", check_date="date",
      covering_stage_count="number", missing_level_count="number", blocking_stage_count="number",
      batch_uses_item="boolean", batch_released_on="date", batch_manufactured_on="date", batch_ppq_batch="boolean",
      process_concurrent_validation_approved_date="date", process_validation_report_approved_date="date",
      counts_as_first_commercial_release="boolean")


def model_derived() -> M:
    der = CONV["derived"]
    m = M("a15_derived", "Annex 15 derived terms (conventions.derived)",
          sorted(set(QS_LEVEL_USERS + QUALIFIED_USERS + LEVEL_USERS + IMPLEMENTED_USERS
                     + ["A15-QS-05", "A15-RQ-01"])),
          "Tables for the derived terms used by several requirements; each table names its users.")
    # level order, parsed from "iq = 1, oq = 2, pq = 3"
    order = re.findall(r"([a-z]+) = (\d+)", der["level"])
    assert [o[0] for o in order] == VOC["qualification_levels"]
    m.table(QS_LEVEL_USERS, "qualification_level_order", "Qualification level order",
            f"derived.level: {der['level']}. Used to find the lowest level of a stage and the levels below or up "
            "to a level.", "UNIQUE", ["level"], [("level_order", "number")],
            [([q(lv)], [n], f"derived.level: {lv} = {n}") for lv, n in order])
    # final_level / pv_level
    assert der["final_level"] == "of an item: pq if pq_required == true, otherwise oq"
    assert der["pv_level"].startswith("of an item: oq if pq_required == true and pq_with_process_validation == true, "
                                      "otherwise final_level")
    m.table(LEVEL_USERS, "qualification_levels_of_an_item", "Qualification levels of an item",
            f"derived.final_level ({der['final_level']}) and derived.pv_level ({der['pv_level']}). "
            "pq_with_process_validation_applies = pv_level differs from final_level (PQ done with process "
            "validation, A15 3.13, D21).", "FIRST", ["item_pq_required", "item_pq_with_process_validation"],
            [("final_level", "string"), ("pv_level", "string"), ("pq_with_process_validation_applies", "boolean")],
            [([T, T], [q("pq"), q("oq"), T], "pq_required and pq_with_process_validation: final pq, pv_level oq"),
             ([T, ANY], [q("pq"), q("pq"), F_], "pq_required: final and pv_level pq"),
             ([ANY, ANY], [q("oq"), q("oq"), F_], "pq_required == false: OQ is final (D2); "
              "pq_with_process_validation not read")])
    assert der["in_gmp_use"].endswith("gmp_use_since != null and gmp_use_since <= evaluation_date")
    m.table(["A15-QS-04", "A15-QS-05", "A15-RQ-01"], "in_gmp_use", "In GMP use",
            f"derived.in_gmp_use: {der['in_gmp_use']}.", "FIRST", ["item_gmp_use_since"],
            [("in_gmp_use", "boolean")],
            [(["null"], [F_], "gmp_use_since null: not intended for GMP use yet"),
             (["<= evaluation_date"], [T], "gmp_use_since <= evaluation_date: in GMP use"),
             ([ANY], [F_], "gmp_use_since after evaluation_date: planned, not in use yet")],
            refs=["evaluation_date"])
    assert der["implemented"].endswith("implementation_date != null and implementation_date <= evaluation_date")
    m.table(IMPLEMENTED_USERS, "implemented", "Implemented", f"derived.implemented: {der['implemented']}.", "FIRST",
            ["change_implementation_date"], [("implemented", "boolean")],
            [(["null"], [F_], "implementation_date null: not scheduled"),
             (["<= evaluation_date"], [T], "implementation_date <= evaluation_date: implemented"),
             ([ANY], [F_], "implementation_date after evaluation_date: planned")], refs=["evaluation_date"])
    m.table(["A15-QS-01"], "release_date_of_a_stage", "Release date of a stage",
            f"derived.release_date: {der['release_date']}.", "FIRST",
            ["stage_report_approved_date", "stage_conditional_release_date"], [("release_date", "date")],
            [(["null", "null"], ["null"], "Neither released nor conditionally released: null"),
             (["null", ANY], ["stage_conditional_release_date"], "Only a conditional release (A15 2.10)"),
             ([ANY, "null"], ["stage_report_approved_date"], "Only the report approval"),
             (["<= stage_conditional_release_date", ANY], ["stage_report_approved_date"],
              "Report approved on or before the conditional release: the earlier is the report"),
             ([ANY, ANY], ["stage_conditional_release_date"], "Conditional release earlier than the report")])
    assert "initial_cycle" in der and "cycle_type == initial" in der["initial_cycle"]
    m.table(QUALIFIED_USERS, "initial_cycle_stage", "Initial cycle stage",
            f"derived.active_stage ({der['active_stage']}) and derived.initial_cycle ({der['initial_cycle']}).",
            "FIRST", ["stage_superseded", "stage_cycle_type"], [("in_initial_cycle", "boolean")],
            [([T, ANY], [F_], "Superseded stage: ignored (D20)"),
             ([ANY, q("initial")], [T], "Active stage of the initial cycle"),
             ([ANY, ANY], [F_], "Requalification or post_change cycle: ignored for qualification (D20)")])
    qd = der["qualified_on"]
    m.table(QUALIFIED_USERS, "qualified_on_level", "Qualified on: level",
            f"derived.qualified_on (a): {qd.strip()} The glue calls this table for every level of the vocabulary "
            "with the number of initial-cycle stages whose covers contain it.", "FIRST",
            ["level_order", "target_level_order", "covering_stage_count"], [("missing", "boolean")],
            [(["> target_level_order", ANY, ANY], [F_], "Level above L: not required"),
             ([ANY, ANY, "0"], [T], "(a) level <= L not covered by any stage of the initial cycle"),
             ([ANY, ANY, ANY], [F_], "(a) level covered")])
    typed(missing="boolean", blocks="boolean")
    m.table(QUALIFIED_USERS, "qualified_on_stage", "Qualified on: stage",
            "derived.qualified_on (b): every stage of the initial cycle whose covers contain a level <= L needs "
            "report_approved_date != null and <= d. A conditional release does not count (IC-07).", "FIRST",
            ["stage_lowest_level_order", "target_level_order", "stage_report_approved_date", "check_date"],
            [("blocks", "boolean")],
            [(["> target_level_order", ANY, ANY, ANY], [F_], "Stage covers only levels above L: ignored"),
             ([ANY, ANY, "null", ANY], [T], "(b) report not approved: not qualified"),
             ([ANY, ANY, "<= check_date", ANY], [F_], "(b) report approved on or before d"),
             ([ANY, ANY, ANY, ANY], [T], "(b) report approved after d: not qualified on d")])
    typed(qualified="boolean")
    m.table(QUALIFIED_USERS, "qualified_on_result", "Qualified on: result",
            "derived.qualified_on: (a) no level missing and (b) no stage blocking.", "FIRST",
            ["missing_level_count", "blocking_stage_count"], [("qualified", "boolean")],
            [(["0", "0"], [T], "(a) and (b) hold: qualified_on is true"),
             ([ANY, ANY], [F_], "Otherwise qualified_on is false")])
    fcr = der["first_commercial_release"]
    m.table(["A15-QS-04"], "first_commercial_release_batch", "First commercial release: batch",
            f"derived.first_commercial_release: {fcr.strip()} The glue calls this table for every batch of a "
            "process whose item_ids contain the item and takes the earliest released_on of the batches that count.",
            "FIRST", ["batch_released_on", "batch_manufactured_on", "item_gmp_use_since", "batch_ppq_batch",
                      "process_concurrent_validation_approved_date", "process_validation_report_approved_date"],
            [("counts_as_first_commercial_release", "boolean")],
            [(["null", ANY, ANY, ANY, ANY, ANY], [F_], "Not released"),
             ([ANY, "< item_gmp_use_since", ANY, ANY, ANY, ANY], [F_],
              "Made before the item was in use: did not use it"),
             ([ANY, ANY, ANY, F_, ANY, ANY], [T], "Released non-PPQ batch counts"),
             ([ANY, ANY, ANY, ANY, "null", ANY], [T], "PPQ batch without a concurrent decision counts"),
             ([ANY, "< process_concurrent_validation_approved_date", ANY, ANY, ANY, ANY], [T],
              "Concurrent decision approved after manufacture: not released under it, counts"),
             ([ANY, ANY, ANY, ANY, ANY, "null"], [F_],
              "PPQ batch under an approved concurrent decision, no PV report: excluded (D21, D30)"),
             (["< process_validation_report_approved_date", ANY, ANY, ANY, ANY, ANY], [F_],
              "PPQ batch released under the concurrent decision before the PV report: excluded (D30)"),
             ([ANY, ANY, ANY, ANY, ANY, ANY], [T], "PPQ batch released on or after the PV report approval counts (D30)")])
    return m


# ============================================================ QS
typed(stage_execution_start_date="date", stage_execution_end_date="date", stage_protocol_approved_date="date",
      preceding_same_cycle="boolean", preceding_superseded="boolean", preceding_covers_level="boolean",
      preceding_release_date="date", in_p="boolean", not_released="boolean", preceding_stage_count="number",
      unreleased_preceding_count="number", deviation_object_type="string", deviation_has_stage="boolean",
      deviation_status="string", deviation_closed_date="date", deviation_classification="string",
      deviation_justified_in_report="boolean", item_in_gmp_use="boolean", item_qualified_at_gmp_use="boolean",
      item_pq_with_process_validation_applies="boolean", item_first_commercial_release="date",
      item_qualified_at_first_commercial_release="boolean", object_in_gmp_use="boolean",
      calibration_as_left_result="string", calibration_as_found_result="string", calibration_calibrated_on="date",
      calibration_valid_until="date", calibration_impact_assessed="boolean", first_calibration_after_end="date",
      covers="boolean", after_end="boolean", puts_in_doubt="boolean", covering_calibration_count="number",
      doubting_calibration_count="number")


def model_qs() -> M:
    rids = [f"A15-QS-0{i}" for i in range(1, 7)]
    m = M("a15_qs", "A15-QS Qualification stages", rids)
    # QS-01
    r = "A15-QS-01"
    assert_words(r, "superseded", "execution_start_date", "initial", "requalification", "post_change", "release_date")
    per_element(m, [r], f"{r} stage in scope", f"Step 2 of {r}: S = active stages with execution_start_date != null.",
                ["stage_superseded", "stage_execution_start_date"], [IN_SCOPE],
                [([T, ANY], [F_], "Superseded stage: not in S"), ([ANY, "null"], [F_], "Not started: not in S"),
                 ([ANY, ANY], [T], "Active and started: in S")])
    scope_gate(m, r, "S", "Step 2")
    per_element(m, [r], f"{r} preceding stage",
                f"Step 3 of {r}, per stage s in S, level k below its lowest level, and other stage t of the same "
                "item: in_p = t is in P (active, same cycle_id as s, covers contain k); not_released = "
                "release_date(t) == null or release_date(t) > s.execution_start_date. A conditional release on or "
                "before the start counts (D1). No order of the conditional release relative to t's own dates is "
                "checked (D32 open, current behaviour C).",
                ["preceding_same_cycle", "preceding_superseded", "preceding_covers_level", "preceding_release_date",
                 "stage_execution_start_date"], [("in_p", "boolean"), ("not_released", "boolean")],
                [([F_, ANY, ANY, ANY, ANY], no(), "Other cycle: not in P (D20)"),
                 ([ANY, T, ANY, ANY, ANY], no(), "Superseded: not in P (D20)"),
                 ([ANY, ANY, F_, ANY, ANY], no(), "Does not cover level k: not in P"),
                 ([ANY, ANY, ANY, "null", ANY], bad(), "In P, not released"),
                 ([ANY, ANY, ANY, "<= stage_execution_start_date", ANY], ok(),
                  "In P, released on or before the start of s (report or conditional release, D1)"),
                 ([ANY, ANY, ANY, ANY, ANY], bad(), "In P, released after the start of s")])
    per_element(m, [r], f"{r} lower level",
                f"Step 3 of {r}, per stage s in S and level k: is k below the lowest level of s, and is it a "
                "finding. preceding_stage_count = |P|; unreleased_preceding_count = stages of P not released in time.",
                ["level_order", "stage_lowest_level_order", "stage_cycle_type", "preceding_stage_count",
                 "unreleased_preceding_count"], [IS_FINDING],
                [([">= stage_lowest_level_order", ANY, ANY, ANY, ANY], [F_], "Level k not below the lowest level of s"),
                 ([ANY, ANY, q("initial"), "0", ANY], [T], "P empty in the initial cycle: finding"),
                 ([ANY, ANY, ANY, "0", ANY], [F_],
                  "P empty in a requalification or post_change cycle: level k satisfied (partial cycle, D20)"),
                 ([ANY, ANY, ANY, ANY, "> 0"], [T], "A stage of P not released on or before the start: finding"),
                 ([ANY, ANY, ANY, ANY, ANY], [F_], "Every stage of P released in time")],
                refs=[])
    vocab("cycle_types", "initial")
    # QS-02
    r = "A15-QS-02"
    assert_words(r, "protocol_approved_date", "execution_start_date")
    per_element(m, [r], f"{r} per stage", f"Steps 2-3 of {r} (superseded stages included: they were executed).",
                ["stage_execution_start_date", "stage_protocol_approved_date"], [IN_SCOPE, IS_FINDING],
                [(["null", ANY], no(), "Not started: not in S"),
                 ([ANY, "null"], bad(), "Step 3: no approved protocol"),
                 ([ANY, "> stage_execution_start_date"], bad(), "Step 3: protocol approved after the start"),
                 ([ANY, ANY], ok(), "Protocol approved on or before the start (same day compliant)")])
    scope_gate(m, r, "S", "Step 2")
    # QS-03
    r = "A15-QS-03"
    assert_words(r, "critical", "major", "minor", "closed", "justified_in_report")
    vocab("object_types", "item", "process", "cleaning_procedure")
    per_element(m, [r], f"{r} per deviation",
                f"Steps 2-4 of {r} (D4). stage_report_approved_date is the report approval of the deviation's stage "
                "(looked up by the glue; null when there is no stage).",
                ["deviation_object_type", "deviation_has_stage", "stage_report_approved_date", "deviation_status",
                 "deviation_closed_date", "deviation_classification", "deviation_justified_in_report"],
                [IN_SCOPE, IS_FINDING],
                [([f'{q("process")}, {q("cleaning_procedure")}'] + [ANY] * 6, no(), "Not an item deviation: not in D"),
                 ([ANY, F_] + [ANY] * 5, no(), "No stage: not in D"),
                 ([ANY, ANY, "null"] + [ANY] * 4, no(), "Stage report not approved: not in D"),
                 ([ANY, ANY, ANY, q("closed"), "<= stage_report_approved_date", ANY, ANY], ok(),
                  "Step 3: closed on or before report approval (closed in time)"),
                 ([ANY] * 5 + [q("critical"), ANY], bad(), "Step 4: critical and not closed in time (D4)"),
                 ([ANY] * 6 + [T], ok(), "Step 4: major or minor, justified in the report (D4)"),
                 ([ANY] * 7, bad(), "Step 4: major or minor, neither closed in time nor justified")])
    scope_gate(m, r, "D", "Step 2")
    # QS-04
    r = "A15-QS-04"
    per_element(m, [r], f"{r} per item",
                f"Steps 2-4 of {r} (D2, D20, D21, D30). The glue evaluates qualified_on with the tables 'Qualified on' "
                "of a15_derived.dmn at gmp_use_since with pv_level, and at the first commercial release with "
                "final_level (null when there is no first commercial release).",
                ["item_in_gmp_use", "item_qualified_at_gmp_use", "item_pq_with_process_validation_applies",
                 "item_first_commercial_release", "item_qualified_at_first_commercial_release"],
                [IN_SCOPE, IS_FINDING],
                [([F_] + [ANY] * 4, no(), "Step 2: not in GMP use: not in U"),
                 ([ANY, F_, ANY, ANY, ANY], bad(), "Step 3: not qualified to pv_level at gmp_use_since"),
                 ([ANY, ANY, T, "not(null)", F_], bad(),
                  "Step 4: PQ with process validation, not qualified to final_level at the first commercial release"),
                 ([ANY] * 5, ok(), "Qualified")])
    scope_gate(m, r, "U", "Step 2")
    # QS-05
    r = "A15-QS-05"
    assert_words(r, "critical", "open")
    vocab("deviation_classifications", "critical")
    vocab("deviation_statuses", "open")
    per_element(m, [r], f"{r} per item", f"Step 2 of {r}: U = items in GMP use.", ["item_in_gmp_use"], [IN_SCOPE],
                [([T], [T], "In GMP use: in U"), ([ANY], [F_], "Not in GMP use")])
    scope_gate(m, r, "U", "Step 2")
    per_element(m, [r], f"{r} per deviation",
                f"Step 3 of {r} (D3). object_in_gmp_use = in_gmp_use of the referenced item (null when the "
                "deviation is not on an item).",
                ["deviation_object_type", "object_in_gmp_use", "deviation_classification", "deviation_status"],
                [IS_FINDING],
                [([q("item"), T, q("critical"), q("open")], [T], "Open critical deviation on an item in GMP use"),
                 ([ANY] * 4, [F_], "No finding")])
    # QS-06
    r = "A15-QS-06"
    assert_words(r, "pass", "fail", "impact_assessed")
    vocab("calibration_results", "pass", "fail")
    per_element(m, [r], f"{r} stage in scope", f"Step 2 of {r}: stages with start and end dates.",
                ["stage_execution_start_date", "stage_execution_end_date"], [IN_SCOPE],
                [(["null", ANY], [F_], "Not started"), ([ANY, "null"], [F_], "Still in execution: not evaluated"),
                 ([ANY, ANY], [T], "Executed: every instrument id gives a pair in X")])
    scope_gate(m, r, "X", "Step 2")
    per_element(m, [r], f"{r} calibration covers", f"Step 3 of {r}, per calibration of the instrument (D10).",
                ["calibration_as_left_result", "calibration_calibrated_on", "calibration_valid_until",
                 "stage_execution_start_date", "stage_execution_end_date"], [("covers", "boolean")],
                [([q("pass"), "<= stage_execution_start_date", ">= stage_execution_end_date", ANY, ANY], [T],
                  "As-left pass, calibrated on or before the start, valid until on or after the end"),
                 ([ANY] * 5, [F_], "Does not cover the execution period")])
    per_element(m, [r], f"{r} calibration after end", f"Step 4 of {r}: candidates for T (calibrated_on > end); the "
                "glue takes the earliest.", ["calibration_calibrated_on", "stage_execution_end_date"],
                [("after_end", "boolean")],
                [(["> stage_execution_end_date", ANY], [T], "Calibrated after the end of execution"),
                 ([ANY, ANY], [F_], "Not after the end")])
    per_element(m, [r], f"{r} calibration in doubt",
                f"Step 4 of {r}: W = calibrations with calibrated_on > start and (T == null or calibrated_on <= T); "
                "a pair is put in doubt by an as-found fail without impact assessment in W (D10).",
                ["calibration_calibrated_on", "stage_execution_start_date", "first_calibration_after_end",
                 "calibration_as_found_result", "calibration_impact_assessed"], [("puts_in_doubt", "boolean")],
                [(["<= stage_execution_start_date", ANY, ANY, ANY, ANY], [F_], "Not after the start: not in W"),
                 (["> first_calibration_after_end", ANY, ANY, ANY, ANY], [F_], "After T: not in W"),
                 ([ANY, ANY, ANY, q("fail"), F_], [T], "In W: as-found fail without impact assessment"),
                 ([ANY] * 5, [F_], "In W, no doubt")])
    per_element(m, [r], f"{r} per pair", f"Step 5 of {r}.",
                ["covering_calibration_count", "doubting_calibration_count"], [IS_FINDING],
                [(["0", ANY], [T], "Not covered by an as-left pass calibration"),
                 ([ANY, "> 0"], [T], "Put in doubt"), ([ANY, ANY], [F_], "Covered, no doubt")])
    return m


# ============================================================ RQ, interval
typed(item_last_requalification_date="date", base_date="date", due_date_in_range="boolean",
      computed_due_date="date", process_commercial_since="date", process_last_cpv_review_date="date")


def interval_status(m: M, rid: str, param: str) -> None:
    name = f"{rid} due date"
    m.table([rid], ident(name), name,
            f"Steps 4-6 of {rid}, per object. The glue computes computed_due_date = base_date + {param} calendar days; "
            "due_date_in_range is false when that date would be after 9999-12-31 (value_ranges.date_arithmetic). "
            "The interval is met on its due date (conventions.comparison).", "FIRST",
            ["due_date_in_range", "evaluation_date"], [("status", "string"), IS_FINDING],
            [([F_, ANY], [q("invalid_input"), F_], "Step 4: due date after 9999-12-31 -> invalid_input"),
             ([ANY, "<= computed_due_date"], [FINDINGS, F_], "Step 5: evaluation_date <= due_date: no finding"),
             ([ANY, ANY], [FINDINGS, T], "Step 5: evaluation_date > due_date: finding")], refs=["computed_due_date"])


def model_rq() -> M:
    r = "A15-RQ-01"
    m = M("a15_rq", "A15-RQ Requalification", [r], "E3 runs after the scope gate (step 3), in a15_common.dmn.")
    assert_words(r, "last_requalification_date", "gmp_use_since")
    per_element(m, [r], f"{r} per item", f"Steps 2 and 4 of {r}: U = items in GMP use; base of the interval (IC-06, D5).",
                ["item_in_gmp_use", "item_last_requalification_date"], [IN_SCOPE, ("base_date", "date")],
                [([F_, ANY], [F_, "null"], "Not in GMP use: not in U"),
                 ([ANY, "null"], [T, "item_gmp_use_since"], "No previous requalification: base = gmp_use_since (IC-06)"),
                 ([ANY, ANY], [T, "item_last_requalification_date"],
                  "base = last_requalification_date (requalification or periodic evaluation, D5)")],
                refs=["item_gmp_use_since"])
    scope_gate(m, r, "U", "Step 2")
    interval_status(m, r, "requalification_interval_days_by_class[item_class]")
    return m


# ============================================================ PV, OV
typed(process_validation_start_date="date", process_validation_protocol_approved_date="date",
      process_cpv_plan_approved_date="date", item_qualified_at_validation_start="boolean")


def model_pv_ov() -> M:
    rids = ["A15-PV-01", "A15-PV-02", "A15-PV-03", "A15-OV-01", "A15-OV-02"]
    m = M("a15_pv_ov", "A15-PV / A15-OV Process validation and ongoing process verification", rids)
    r = "A15-PV-01"
    assert_words(r, "ppq_batch", "concurrent_validation_approved_date", "manufactured_on")
    per_element(m, [r], f"{r} per batch", f"Steps 2-4 of {r} (D8).",
                ["batch_released_on", "process_validation_report_approved_date", "batch_ppq_batch",
                 "process_concurrent_validation_approved_date"], [IN_SCOPE, IS_FINDING],
                [(["null", ANY, ANY, ANY], no(), "Not released: not in B"),
                 ([ANY, "<= batch_released_on", ANY, ANY], ok(), "PV report approved on or before release"),
                 ([ANY, ANY, T, "<= batch_manufactured_on"], ok(),
                  "PPQ batch under a concurrent decision approved on or before manufacture (D8)"),
                 ([ANY] * 4, bad(), "Released without approved validation or pre-defined concurrent release")],
                refs=["batch_manufactured_on"])
    scope_gate(m, r, "B", "Step 2")
    r = "A15-PV-02"
    per_element(m, [r], f"{r} per process", f"Step 2 of {r}: P = processes with validation_start_date.",
                ["process_validation_start_date"], [IN_SCOPE],
                [(["null"], [F_], "Validation not started"), ([ANY], [T], "Validation started: in P")])
    scope_gate(m, r, "P", "Step 2")
    per_element(m, [r], f"{r} per item of a process",
                f"Step 3 of {r} (D21). item_qualified_at_validation_start = qualified_on(i, validation_start_date, "
                "pv_level(i)) from the tables 'Qualified on' of a15_derived.dmn.",
                ["item_qualified_at_validation_start"], [IS_FINDING],
                [([F_], [T], "Item not qualified to pv_level at validation start"), ([ANY], [F_], "Qualified")])
    r = "A15-PV-03"
    per_element(m, [r], f"{r} per process", f"Steps 2-3 of {r}.",
                ["process_validation_start_date", "process_validation_protocol_approved_date"],
                [IN_SCOPE, IS_FINDING],
                [(["null", ANY], no(), "Validation not started: not in P"),
                 ([ANY, "null"], bad(), "No approved protocol"),
                 ([ANY, "> process_validation_start_date"], bad(), "Protocol approved after the start"),
                 ([ANY, ANY], ok(), "Protocol approved on or before the start")])
    scope_gate(m, r, "P", "Step 2")
    r = "A15-OV-01"
    assert "findings_mandatory" in REQ[r]["rule"] and "findings_recommendation" in REQ[r]["rule"]
    per_element(m, [r], f"{r} per process", f"Steps 2-4 of {r} (severity mixed, D9). finding_label routes the "
                "finding (S3).", ["process_commercial_since", "process_cpv_plan_approved_date"],
                [IN_SCOPE, IS_FINDING, ("finding_label", "string")],
                [(["null", ANY], [F_, F_, "null"], "Not commercial: not in P"),
                 (["> evaluation_date", ANY], [F_, F_, "null"], "Commercial supply starts after evaluation_date"),
                 ([ANY, "null"], [T, T, q("mandatory")], "Step 3: no approved CPV plan -> mandatory finding"),
                 ([ANY, "> process_commercial_since"], [T, T, q("recommendation")],
                  "Step 4: plan approved after commercial_since -> recommendation finding (D9)"),
                 ([ANY, ANY], [T, F_, "null"], "Plan approved on or before commercial_since")],
                refs=["evaluation_date"])
    scope_gate(m, r, "P", "Step 2")
    r = "A15-OV-02"
    per_element(m, [r], f"{r} per process", f"Steps 2 and 4 of {r}: P and the base of the interval (IC-06, D9).",
                ["process_commercial_since", "process_last_cpv_review_date"], [IN_SCOPE, ("base_date", "date")],
                [(["null", ANY], [F_, "null"], "Not commercial: not in P"),
                 (["> evaluation_date", ANY], [F_, "null"], "Commercial supply starts after evaluation_date"),
                 ([ANY, "null"], [T, "process_commercial_since"], "No review yet: base = commercial_since (IC-06)"),
                 ([ANY, ANY], [T, "process_last_cpv_review_date"], "base = last_cpv_review_date")],
                refs=["evaluation_date"])
    scope_gate(m, r, "P", "Step 2")
    interval_status(m, r, "cpv_review_interval_days")
    return m


# ============================================================ CL
typed(event_validation_run="boolean", procedure_validation_report_approved_date="date", event_cleaned_on="date",
      event_previous_product_validated="boolean", event_item_validated="boolean", event_cleaning_verified="boolean",
      procedure_validated_max_dirty_hold_minutes="number", event_dirty_hold_minutes="number",
      procedure_validated_max_clean_hold_minutes="number", event_clean_hold_minutes="number",
      event_clean_hold_ended_by="string", procedure_validated_max_campaign_batches="number",
      event_campaign_batches="number", procedure_validation_runs_passed="number",
      min_cleaning_validation_runs="number", result_recovery_compared_with_minimum="string")


def hold_table(m: M, rid: str, maxvar: str, valvar: str, extra_cols=(), extra_rules=()) -> None:
    pad = [ANY] * len(extra_cols)
    per_element(m, [rid], f"{rid} per event",
                f"Steps 2-3 of {rid} (D11, D18): routine events only; a maximum not established (null) cannot be met. "
                "Integers above 2^53 are passed as their rank among the two compared values (exact order).",
                ["event_validation_run"] + list(extra_cols) + [maxvar, valvar], [IN_SCOPE, IS_FINDING],
                [([T] + pad + [ANY, ANY], no(), "Validation run: not routine (D18)")] + list(extra_rules)
                + [([ANY] + pad + ["null", ANY], bad(), "Validated maximum not established (null)"),
                   ([ANY] + pad + [ANY, f"> {maxvar}"], bad(), "Above the validated maximum"),
                   ([ANY] + pad + [ANY, ANY], ok(), "Within the validated maximum (equality compliant)")])
    scope_gate(m, rid, "R", "Step 2")


def model_cl() -> M:
    rids = [f"A15-CL-0{i}" for i in range(1, 7)]
    m = M("a15_cl", "A15-CL Cleaning validation", rids)
    r = "A15-CL-01"
    assert_words(r, "validation_run", "validated_products", "validated_item_ids", "cleaning_verified")
    per_element(m, [r], f"{r} per event",
                f"Steps 2-4 of {r} (D18, D25). event_previous_product_validated / event_item_validated: the glue "
                "looks up whether previous_product is in validated_products and item_id in validated_item_ids.",
                ["event_validation_run", "procedure_validation_report_approved_date", "event_previous_product_validated",
                 "event_item_validated", "event_cleaning_verified"], [IN_SCOPE, IS_FINDING],
                [([T] + [ANY] * 4, no(), "Validation run: not routine (D18)"),
                 ([ANY, "<= event_cleaned_on", T, T, ANY], ok(),
                  "Step 3: covered by validation (report approved on or before cleaning, product and item validated)"),
                 ([ANY] * 4 + [T], ok(), "Not covered, but verified analytically (A15 10.3, D25)"),
                 ([ANY] * 5, bad(), "Step 4: neither covered by validation nor verified")],
                refs=["event_cleaned_on"])
    scope_gate(m, r, "R", "Step 2")
    hold_table(m, "A15-CL-02", "procedure_validated_max_dirty_hold_minutes", "event_dirty_hold_minutes")
    vocab("clean_hold_ends", "use", "reclean")
    assert_words("A15-CL-03", "use")
    hold_table(m, "A15-CL-03", "procedure_validated_max_clean_hold_minutes", "event_clean_hold_minutes",
               extra_cols=["event_clean_hold_ended_by"],
               extra_rules=[([ANY, f'not({q("use")})', ANY, ANY], no(),
                             "Hold not ended by use (re-cleaned or not ended): not in R (D24)")])
    hold_table(m, "A15-CL-04", "procedure_validated_max_campaign_batches", "event_campaign_batches")
    r = "A15-CL-05"
    per_element(m, [r], f"{r} per procedure", f"Step 2 of {r}: V = procedures with an approved validation report.",
                ["procedure_validation_report_approved_date"], [IN_SCOPE],
                [(["null"], [F_], "Not validated"), ([ANY], [T], "Validated: in V")])
    scope_gate(m, r, "V", "Step 2")
    per_element(m, [r], f"{r} runs", f"Step 4 of {r} (after E3).",
                ["procedure_validation_runs_passed", "min_cleaning_validation_runs"], [IS_FINDING],
                [(["< min_cleaning_validation_runs", ANY], [T], "Fewer passed runs than the company minimum"),
                 ([ANY, ANY], [F_], "At least the company minimum")])
    r = "A15-CL-06"
    scope_gate(m, r, "residue_results", "Step 2")
    per_element(m, [r], f"{r} per result",
                f"Step 4 of {r}. The glue compares the decimal recovery_percent exactly (rational, R1) with "
                "min_recovery_percent and passes the result as less / equal / greater.",
                ["result_recovery_compared_with_minimum"], [IS_FINDING],
                [([q("less")], [T], "recovery_percent < min_recovery_percent"), ([ANY], [F_], "At least the minimum")])
    return m


# ============================================================ CM
typed(conversion_name="string", conversion_factor="number", rounding_purpose="string", rounding_method="string",
      significant_figures="number", previous_hbel_basis="string", limit_recorded_limit_present="boolean",
      recorded_compared_with_calculated="string", calculated_compared_with_recorded="string", calculated="boolean",
      limit_source="string", has_applied_limit="boolean", result_sample_type="string", formula="string",
      result_below_loq="boolean", value_basis="string", result_has_applied_limit="boolean",
      corrected_loq_compared_with_sample_limit="string", corrected_compared_with_sample_limit="string",
      finding_suffix="string", sampled_area_compared_with_shared_area="string", limit_exists="boolean")


def suffixes() -> dict[str, str]:
    text = CONV["outputs"]["findings_mandatory"]
    found = re.findall(r'"result_id/([a-z_]+)" \(([^)]*)\)', text)
    out = {s: why for s, why in found}
    assert set(out) == {"no_limit", "exceeds", "loq"}, out
    return out


def model_cm() -> M:
    rids = ["A15-CM-01", "A15-CM-02", "A15-CM-03"]
    m = M("a15_cm", "A15-CM Cleaning limits (company method CM-1)", rids,
          "The arithmetic of F1, F2, F4-F7 and the rounding R2/R5 run in the glue with exact rational numbers "
          "(fractions.Fraction, R1): FEEL decimals are not exact enough (open item O3). Only comparison results "
          "(less / equal / greater) and exactly rounded values cross into these tables.")
    cm = CONV["company_methods"]["CM-1"]["formulas"]
    uc = SRC_TABLES["unit_conversions"]
    m.table(rids[:2], "cm_1_unit_conversions", "CM-1 unit conversions",
            "source/annex15_tables.yaml unit_conversions: exact SI factors used by F1 (mg per kg), F2 (µg per mg) and "
            "F6/F7 (percent). The glue reads them from this table.", "UNIQUE", ["conversion_name"],
            [("conversion_factor", "number")],
            [([q(k)], [str(v)], f"{k} = {v} ({SRC_TABLES['source_note']})") for k, v in uc.items()])
    rnd = SRC_TABLES["rounding"]
    rows = []
    for purpose in ("reported_limits", "corrected_results_display"):
        spec = rnd[purpose]
        rows.append(([q(purpose)], [q(spec["method"]), str(spec["significant_figures"])],
                     f"{purpose}: {spec['method']} to {spec['significant_figures']} significant figures "
                     f"({'R2, F2/F4/F5 and reported maco' if purpose == 'reported_limits' else 'R5, display only'})"))
    m.table(rids[:2], "cm_1_rounding", "CM-1 rounding",
            "source/annex15_tables.yaml rounding (conventions.arithmetic R2, R5; D14). Decisions use the exact "
            "corrected results (corrected_results: exact).", "UNIQUE", ["rounding_purpose"],
            [("rounding_method", "string"), ("significant_figures", "number")], rows)
    vocab("hbel_bases", "pde", "inactivation_justified")
    r = "A15-CM-01"
    scope_gate(m, r, "cleaning_limits", "Step 2")
    per_element(m, [r], f"{r} per limit",
                f"Steps 3-5 of {r} (D17, D26). calculated = the limit is in L (F1, F2 computed and reported). "
                "recorded_compared_with_calculated = recorded_limit_ug_per_cm2 compared exactly with the rounded F2.",
                ["previous_hbel_basis", "limit_recorded_limit_present", "recorded_compared_with_calculated"],
                [("calculated", "boolean"), IS_FINDING],
                [([q("pde"), F_, ANY], [T, T], "PDE basis, no recorded limit: finding (D26)"),
                 ([q("pde"), ANY, q("greater")], [T, T], "Recorded limit higher than the calculated limit: finding"),
                 ([q("pde"), ANY, ANY], [T, F_], "Recorded limit at or below the calculated limit (HBEL-QA Q6)"),
                 ([q("inactivation_justified"), F_, ANY], [F_, T],
                  "Inactivation justified, no recorded limit: finding (D17)"),
                 ([ANY, ANY, ANY], [F_, F_], "Inactivation justified with a recorded limit")])
    r = "A15-CM-02"
    assert "F3" in cm and "F4" in cm and "F5" in cm and "F6" in cm
    m.table([r], ident(f"{r} sampled area"), f"{r} sampled area",
            f"Step 1 of {r}: a result with sampled_area_cm2 > shared_surface_area_cm2 of its limit -> invalid_input. "
            "The glue compares the decimals exactly.", "FIRST", ["sampled_area_compared_with_shared_area"],
            [("status", "string")],
            [([q("greater")], [q("invalid_input")], "Step 1: sampled area larger than the shared surface"),
             ([ANY], [FINDINGS], "Continue")])
    scope_gate(m, r, "residue_results", "Step 3")
    per_element(m, [r], f"{r} applied limit (F3)", f"Step 4 of {r}: F3 = {cm['F3']}",
                ["previous_hbel_basis", "limit_recorded_limit_present", "calculated_compared_with_recorded"],
                [("limit_source", "string"), ("has_applied_limit", "boolean")],
                [([q("pde"), F_, ANY], [q("calculated"), T], "PDE basis, no recorded limit: F2 applies (D26)"),
                 ([q("pde"), ANY, f'{q("less")}, {q("equal")}'], [q("calculated"), T], "F2 <= recorded: F2 applies"),
                 ([q("pde"), ANY, ANY], [q("recorded"), T], "Recorded limit stricter than F2: recorded applies"),
                 ([q("inactivation_justified"), T, ANY], [q("recorded"), T],
                  "Inactivation justified: the recorded limit applies (D17)"),
                 ([ANY, ANY, ANY], ["null", F_], "Inactivation justified, no recorded limit: no applied limit")])
    vocab("limit_sources", "calculated", "recorded")
    vocab("sample_types", "swab", "rinse")
    per_element(m, [r], f"{r} sample limit formula", f"Step 5 of {r}: F4 = {cm['F4']}; F5 = {cm['F5']}",
                ["result_sample_type"], [("formula", "string")],
                [([q("swab")], [q("F4")], "Swab: F4"), ([q("rinse")], [q("F5")], "Rinse: F5")])
    per_element(m, [r], f"{r} corrected value basis", f"Step 5 of {r}: F6 = {cm['F6']}",
                ["result_below_loq"], [("value_basis", "string")],
                [([T], [q("loq")], "Below LOQ: compared at the LOQ (D28)"), ([F_], [q("measured")], "Measured value")])
    sfx = suffixes()
    m.table([r], ident(f"{r} per result"), f"{r} per result",
            f"Steps 4-5 of {r}. Hit policy COLLECT: every matching rule adds its finding suffix; the glue writes "
            "'result_id/suffix'. The comparisons are exact (R1, R4: exact value against the rounded sample limit).",
            "COLLECT", ["result_has_applied_limit", "result_below_loq", "corrected_loq_compared_with_sample_limit",
                        "corrected_compared_with_sample_limit"], [("finding_suffix", "string")],
            [([F_, ANY, ANY, ANY], [q("no_limit")], f"Step 4: {sfx['no_limit']} (D17)"),
             ([T, ANY, q("greater"), ANY], [q("loq")], f"Step 5: {sfx['loq']} (D28, A15 9.1)"),
             ([T, F_, ANY, q("greater")], [q("exceeds")], f"Step 5: {sfx['exceeds']}"),
             ([ANY] * 4, ["null"], "Always matches; its null suffix is dropped (no finding)")])
    r = "A15-CM-03"
    per_element(m, [r], f"{r} per pair", f"Steps 2-3 of {r} (D16): per train and ordered pair of distinct products; "
                "the glue looks up whether a cleaning limit with that train_id, previous_product and next_product "
                "exists.", ["limit_exists"], [IS_FINDING],
                [([F_], [T], "No limit for the ordered pair: finding"), ([ANY], [F_], "Limit exists")])
    scope_gate(m, r, "X", "Step 2")
    return m


# ============================================================ CC
typed(change_implemented="boolean", change_assessment_date="date", unconcluded_impact_count="number",
      impact_revalidation_required="boolean", concluded="boolean", change_change_approval_date="date",
      impact_object_type="string", impact_revalidation_approved_date="date",
      impact_concurrent_validation_approved_date="date", change_procedure_change="boolean",
      change_quality_unit_approval_date="date", concurrent_decision_accepted="boolean", accepted="boolean",
      skipped="boolean", anchor_date="date")


def model_cc() -> M:
    rids = ["A15-CC-01", "A15-CC-02", "A15-CC-03", "A15-CC-04", "A15-CC-08", "A15-CC-09"]
    m = M("a15_cc", "A15-CC Change control", rids,
          "change_implemented comes from the table 'Implemented' of a15_derived.dmn.")
    r = "A15-CC-01"
    per_element(m, [r], f"{r} impact concluded", f"Step 3 of {r}: an impact with revalidation_required == null is "
                "not concluded (D7).", ["impact_revalidation_required"], [("concluded", "boolean")],
                [(["null"], [F_], "Not concluded"), ([ANY], [T], "Concluded (true or false)")])
    per_element(m, [r], f"{r} per change", f"Steps 2-3 of {r} (D6, D7). unconcluded_impact_count is counted by the glue "
                "from 'impact concluded'.", ["change_implemented", "change_assessment_date",
                                             "unconcluded_impact_count"], [IN_SCOPE, IS_FINDING],
                [([F_, ANY, ANY], no(), "Not implemented: not in C"),
                 ([ANY, "null", ANY], bad(), "No impact assessment"),
                 ([ANY, "> change_implementation_date", ANY], bad(), "Assessed after implementation"),
                 ([ANY, ANY, "> 0"], bad(), "An impact not concluded"),
                 ([ANY, ANY, ANY], ok(), "Assessed on or before implementation, every impact concluded")],
                refs=["change_implementation_date"])
    scope_gate(m, r, "C", "Step 2")
    r = "A15-CC-02"
    per_element(m, [r], f"{r} per change", f"Steps 2-3 of {r} (D6).",
                ["change_implemented", "change_change_approval_date"], [IN_SCOPE, IS_FINDING],
                [([F_, ANY], no(), "Not implemented: not in C"), ([ANY, "null"], bad(), "Not approved"),
                 ([ANY, "> change_implementation_date"], bad(), "Approved after implementation"),
                 ([ANY, ANY], ok(), "Approved on or before implementation")], refs=["change_implementation_date"])
    scope_gate(m, r, "C", "Step 2")
    not_process = f'{q("item")}, {q("cleaning_procedure")}'
    r = "A15-CC-03"
    per_element(m, [r], f"{r} per batch after change",
                f"Steps 2-4 of {r} (D7, D23). The glue pairs each impact with each batch whose process_id equals the "
                "impact's object_id.",
                ["change_implemented", "impact_object_type", "impact_revalidation_required", "batch_manufactured_on",
                 "batch_released_on", "impact_revalidation_approved_date", "batch_ppq_batch",
                 "impact_concurrent_validation_approved_date"], [IN_SCOPE, IS_FINDING],
                [([F_] + [ANY] * 7, no(), "Change not implemented"),
                 ([ANY, not_process] + [ANY] * 6, no(), "Impact not on a process"),
                 ([ANY, ANY, f"{F_}, null"] + [ANY] * 5, no(), "Revalidation not required (or not concluded)"),
                 ([ANY] * 3 + ["< change_implementation_date"] + [ANY] * 4, no(), "Batch made before implementation"),
                 ([ANY] * 4 + ["null"] + [ANY] * 3, no(), "Batch not released"),
                 ([ANY] * 5 + ["<= batch_released_on", ANY, ANY], ok(), "Revalidation approved on or before release"),
                 ([ANY] * 6 + [T, "<= batch_manufactured_on"], ok(),
                  "PPQ batch under a concurrent decision approved on or before manufacture (D23)"),
                 ([ANY] * 8, bad(), "Released before the revalidation was approved")],
                refs=["change_implementation_date"])
    scope_gate(m, r, "X", "Step 2")
    r = "A15-CC-04"
    not_cp = f'{q("item")}, {q("process")}'
    per_element(m, [r], f"{r} per cleaning after change",
                f"Steps 2-3 of {r} (D7, D18, D25). The glue pairs each impact with each cleaning event whose "
                "procedure_id equals the impact's object_id.",
                ["change_implemented", "impact_object_type", "impact_revalidation_required", "event_validation_run",
                 "event_cleaned_on", "event_cleaning_verified", "impact_revalidation_approved_date"],
                [IN_SCOPE, IS_FINDING],
                [([F_] + [ANY] * 6, no(), "Change not implemented"),
                 ([ANY, not_cp] + [ANY] * 5, no(), "Impact not on a cleaning procedure"),
                 ([ANY, ANY, f"{F_}, null"] + [ANY] * 4, no(), "Revalidation not required (or not concluded)"),
                 ([ANY] * 3 + [T] + [ANY] * 3, no(), "Validation run: not routine (D18)"),
                 ([ANY] * 4 + ["< change_implementation_date", ANY, ANY], no(), "Cleaned before implementation"),
                 ([ANY] * 5 + [T, ANY], ok(), "Verified analytically (D25)"),
                 ([ANY] * 6 + ["<= event_cleaned_on"], ok(), "Revalidation approved on or before the cleaning"),
                 ([ANY] * 7, bad(), "Cleaned before the revalidation was approved, not verified")],
                refs=["change_implementation_date"])
    scope_gate(m, r, "X", "Step 2")
    r = "A15-CC-08"
    per_element(m, [r], f"{r} concurrent decision of the change",
                f"Step 3 of {r} (D21, D31): a process impact of the same change, on the batch's process (joined by "
                "the glue), whose concurrent decision was approved on or before manufacture.",
                ["impact_object_type", "impact_concurrent_validation_approved_date"], [("accepted", "boolean")],
                [([q("process"), "<= batch_manufactured_on"], [T], "Concurrent release accepted (A15-CC-03)"),
                 ([ANY, ANY], [F_], "No accepted concurrent decision")], refs=["batch_manufactured_on"])
    per_element(m, [r], f"{r} element", f"Step 2 of {r} (D22). The glue pairs each impact with each batch whose "
                "process has the impact's object_id in its item_ids.",
                ["change_implemented", "impact_object_type", "impact_revalidation_required", "batch_manufactured_on"],
                [IN_SCOPE],
                [([F_, ANY, ANY, ANY], [F_], "Change not implemented"),
                 ([ANY, f'{q("process")}, {q("cleaning_procedure")}', ANY, ANY], [F_], "Impact not on an item"),
                 ([ANY, ANY, f"{F_}, null", ANY], [F_], "Requalification not required (or not concluded)"),
                 ([ANY, ANY, ANY, "< change_implementation_date"], [F_], "Batch made before implementation"),
                 ([ANY] * 4, [T], "In X")], refs=["change_implementation_date"])
    scope_gate(m, r, "X", "Step 2")
    per_element(m, [r], f"{r} anchor", f"Step 3 of {r} (D21, D31).",
                ["item_pq_with_process_validation_applies", "batch_ppq_batch", "batch_released_on",
                 "concurrent_decision_accepted"], [("skipped", "boolean"), ("anchor_date", "date")],
                [([T, T, "null", ANY], [T, "null"], "PQ with PPQ batches, batch not released yet: skipped"),
                 ([T, T, ANY, T], [T, "null"], "Released under an accepted concurrent decision of this change: skipped"),
                 ([T, T, ANY, ANY], [F_, "batch_released_on"], "PPQ batch of a PQ-with-PV item: anchor released_on"),
                 ([ANY] * 4, [F_, "batch_manufactured_on"], "Otherwise: anchor manufactured_on")],
                refs=["batch_manufactured_on"])
    per_element(m, [r], f"{r} requalification approved", f"Step 4 of {r} (IC-14: impact approval authoritative).",
                ["impact_revalidation_approved_date", "anchor_date"], [IS_FINDING],
                [(["null", ANY], [T], "Requalification not approved"),
                 (["> anchor_date", ANY], [T], "Requalification approved after the anchor"),
                 ([ANY, ANY], [F_], "Approved on or before the anchor")])
    r = "A15-CC-09"
    per_element(m, [r], f"{r} per change", f"Steps 2-3 of {r} (D6, 211.100(a)).",
                ["change_implemented", "change_procedure_change", "change_quality_unit_approval_date"],
                [IN_SCOPE, IS_FINDING],
                [([F_, ANY, ANY], no(), "Not implemented"), ([ANY, F_, ANY], no(), "Not a procedure change"),
                 ([ANY, ANY, "null"], bad(), "No quality unit approval"),
                 ([ANY, ANY, "> change_implementation_date"], bad(), "Quality unit approval after implementation"),
                 ([ANY, ANY, ANY], ok(), "Approved by the quality unit on or before implementation")],
                refs=["change_implementation_date"])
    scope_gate(m, r, "C", "Step 2")
    return m


FILES = {
    "a15_common.dmn": model_common,
    "a15_derived.dmn": model_derived,
    "a15_qs_qualification.dmn": model_qs,
    "a15_rq_requalification.dmn": model_rq,
    "a15_pv_ov_process_validation.dmn": model_pv_ov,
    "a15_cl_cleaning.dmn": model_cl,
    "a15_cm_cleaning_limits.dmn": model_cm,
    "a15_cc_change_control.dmn": model_cc,
}


def build(name: str) -> str:
    return FILES[name]().xml().replace(NS_OLD, NS_NEW)


def main() -> None:
    missing = {p for r in REQ for p in paragraphs(r) if p not in EXTRACT_ROWS}
    assert not missing, f"paragraph ids not in the extract: {sorted(missing)}"
    for name in FILES:
        (HERE / name).write_text(build(name), encoding="utf-8")
        print("written:", name)


if __name__ == "__main__":
    main()
