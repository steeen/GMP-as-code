"""Check N1 + N2 of branch 3: the Annex 15 source extract and requirements register.

Usage: python checks/check_register_annex15.py   (from the project folder)
Exit code 0 = all checks passed.

Checks:
  N1  the extract has exactly the paragraphs in scope (graphs/branch-3-annex15.md and the N1 task), each with a type,
      a source key S1-S6 and a verification status
  N2  register schema, unique ids and decision names (also across branches 1 and 2), allowed types,
      every cited paragraph exists in the extract, every extract paragraph is cited,
      executable requirements have decision, inputs, numbered rule steps applying E1-E3, outcomes and a severity,
      company parameters declared once with a bounded range and origin, used, and without a default,
      graph acceptance criterion 3 parameters present, forms lists equal the requirements carrying the form,
      interval and company_method forms complete, pending gate 2 decisions consistent with gate_decisions markers,
      V8 null parameter = parameter_missing, evaluation_call present, inputs refer to the export model,
      names (decisions, parameters, export sections, vocabularies) are in docs/glossary.md.
  QA round 1 (v0.2.0) adds: qualification cycles and qualified_on on the initial cycle, pv_level, no silent acceptance of
      inactivated products, severity aligned with D19, re-cleaning not flagged, pre-defined concurrent decision,
      quality unit approval only for procedure changes, OV-02 not citing A15 5.30, unambiguous null wording, product
      table and typed product references, impacts per object, LOQ fields, R1 exact arithmetic and double rounding stated,
      extra outputs defined, differences from branch 2 and non-checks listed, D11 hold-time location, every decision in
      graphs/branch-3-gate2.md, mixed severity assigns both finding lists.
  v0.4.2 adds: every extract row has six columns, a strength (must, should, may, recommendation, definition, statement,
      heading; recommendation only for the FDA guidance, definition exactly for the glossary) and a verification mark naming
      the official file of its source (source/official/); D33 (V8, null value of a key the rule does not need is ignored).
  v0.4.3 adds: D34 (A15-PV-03 mandatory, cites A15 2.2 and 2.7), D35 (a planned process change is a procedure change),
      A15-PV-01 cites A15 5.17 and the glossary term concurrent validation, non-checks N9-N11.
"""
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
REGISTER = ROOT / "register/annex15.yaml"
EXTRACT = ROOT / "source/annex15_extract.md"
errors = []


def error(msg):
    errors.append(msg)


register = yaml.safe_load(REGISTER.read_text(encoding="utf-8"))
extract = EXTRACT.read_text(encoding="utf-8")
glossary = (ROOT / "docs/glossary.md").read_text(encoding="utf-8")
branch1 = yaml.safe_load((ROOT / "register/annex1.yaml").read_text(encoding="utf-8"))
branch2 = yaml.safe_load((ROOT / "register/annex11_part11.yaml").read_text(encoding="utf-8"))

# --- N1: extract covers exactly the paragraphs in scope -------------------------------
A15_IN_SCOPE = (
    ["P", "G"]
    + [f"1.{i}" for i in range(1, 9)]
    + [f"2.{i}" for i in range(1, 11)]
    + [f"3.{i}" for i in range(1, 15)]
    + ["4.1", "4.2"]
    + ["5.1", "5.2", "5.2.1", "5.2.2"] + [f"5.{i}" for i in range(3, 33)]
    + [f"6.{i}" for i in range(1, 5)]
    + ["7.1", "7.2"]
    + [f"8.{i}" for i in range(1, 4)]
    + [f"9.{i}" for i in range(1, 4)]
    + ["10.1", "10.2", "10.3", "10.4", "10.5", "10.6", "10.6.1", "10.6.2"] + [f"10.{i}" for i in range(7, 16)]
    + [f"11.{i}" for i in range(1, 8)]
    + ["GL-" + t for t in [
        "bracketing-approach", "change-control", "cleaning-validation", "cleaning-verification", "concurrent-validation",
        "continuous-process-verification", "control-strategy", "critical-process-parameter", "critical-quality-attribute",
        "design-qualification", "design-space", "installation-qualification", "knowledge-management", "lifecycle",
        "ongoing-process-verification", "operational-qualification", "performance-qualification", "process-validation",
        "product-realisation", "prospective-validation", "quality-by-design", "quality-risk-management",
        "simulated-agents", "state-of-control", "traditional-approach", "worst-case", "user-requirements-specification"]]
)
P211_IN_SCOPE = ["211.63", "211.65(a)", "211.65(b)", "211.67(a)", "211.67(b)"] + \
    [f"211.67(b)({i})" for i in range(1, 7)] + ["211.67(c)", "211.68(a)", "211.68(b)", "211.68(c)", "211.100(a)"]
FDA_IN_SCOPE = ["II.B", "IV.A", "IV.B", "IV.B.1", "IV.B.2", "IV.C", "IV.C.1", "IV.C.2", "IV.C.3", "IV.C.4", "IV.D", "V", "VI"]
HBEL_IN_SCOPE = ["ES", "1", "2", "4.1", "4.2", "4.3", "5.1", "5.2", "5.3", "5.4", "5.5", "6"]
HBELQA_IN_SCOPE = [f"Q{i}" for i in range(1, 14)]
IN_SCOPE = ([f"A15 {p}" for p in A15_IN_SCOPE] + [f"P211 {p}" for p in P211_IN_SCOPE]
            + [f"FDA-PV {p}" for p in FDA_IN_SCOPE] + [f"HBEL {p}" for p in HBEL_IN_SCOPE]
            + [f"HBEL-QA {p}" for p in HBELQA_IN_SCOPE])
EXTRACT_TYPES = {"scope", "status", "interval", "calculation", "process", "open norm", "definition"}
SOURCES = {"S1", "S2", "S3", "S4", "S5", "S6"}
OFFICIAL_FILE = {"S1": "annex15_2015.txt", "S2": "cfr21_211_selected.txt", "S3": "cfr21_211_selected.txt",
                 "S4": "fda_process_validation_2011.txt", "S5": "ema_hbel_2014.txt", "S6": "ema_hbel_qa_2018.txt"}
VERIFICATION = re.compile(r"verified against source/official/(\S+) \((\d{4}-\d{2}-\d{2})\)")
# Strength of each row, from the official wording (Steven, 2026-12-18); FDA "should" = recommendation (guidance p. 3)
STRENGTHS = {"must", "should", "may", "recommendation", "definition", "statement", "heading"}
SOURCE_OF_PREFIX = {"A15": {"S1"}, "P211": {"S2", "S3"}, "FDA-PV": {"S4"}, "HBEL": {"S5"}, "HBEL-QA": {"S6"}}

rows = re.findall(r"^\| ((?:A15|P211|FDA-PV|HBEL|HBEL-QA) [^|]+?) \| ([^|]+?) \| ([^|]+?) \| ([^|]+?) \| ([^|]+?) \| ([^|]+?) \|\s*$",
                  extract, flags=re.M)
row_lines = [l for l in extract.splitlines() if re.match(r"^\| (?:A15|P211|FDA-PV|HBEL|HBEL-QA) ", l)]
if len(row_lines) != len(rows):
    error(f"extract: {len(row_lines) - len(rows)} paragraph row(s) do not have the six columns "
          "Paragraph | Content | Type | Strength | Src | Verification")
extract_ids = [r[0] for r in rows]
dupes = sorted({p for p in extract_ids if extract_ids.count(p) > 1})
if dupes:
    error(f"extract: duplicate paragraph rows {dupes}")
missing_rows = [p for p in IN_SCOPE if p not in extract_ids]
extra_rows = [p for p in extract_ids if p not in IN_SCOPE]
if missing_rows:
    error(f"extract: paragraphs in scope without a row {missing_rows}")
if extra_rows:
    error(f"extract: rows outside the scope list {extra_rows}")
for pid, content, typ, strength, src, ver in rows:
    parts = {t.strip() for t in typ.split("+")}
    if not parts <= EXTRACT_TYPES:
        error(f"extract {pid}: unknown type(s) {parts - EXTRACT_TYPES}")
    if len(content.strip()) < 20:
        error(f"extract {pid}: content too short")
    if src.strip() not in SOURCE_OF_PREFIX[pid.split(" ")[0]]:
        error(f"extract {pid}: source key {src.strip()} does not match its prefix")
    if strength.strip() not in STRENGTHS:
        error(f"extract {pid}: strength '{strength.strip()}' must be exactly one of {sorted(STRENGTHS)}")
    elif strength.strip() == "recommendation" and src.strip() != "S4":
        error(f"extract {pid}: strength recommendation is for the FDA guidance (S4) only")
    elif pid.startswith("A15 GL-") != (strength.strip() == "definition"):
        error(f"extract {pid}: strength definition is used exactly for the Annex 15 glossary rows")
    vm = VERIFICATION.fullmatch(ver.strip())
    if not vm:
        error(f"extract {pid}: verification must read 'verified against source/official/<file> (YYYY-MM-DD)'")
    elif vm.group(1) != OFFICIAL_FILE.get(src.strip()):
        error(f"extract {pid}: verified against {vm.group(1)}, but source {src.strip()} is {OFFICIAL_FILE.get(src.strip())}")
    elif not (ROOT / "source/official" / vm.group(1)).exists():
        error(f"extract {pid}: source/official/{vm.group(1)} does not exist")
    for q in re.findall(r"[\"“]([^\"”]+)[\"”]", content):
        if len(q.split()) >= 15:
            error(f"extract {pid}: quotation of {len(q.split())} words (must be under 15)")
for s in SOURCES:
    if not re.search(rf"^\| {s} \| .+ \| https://", extract, flags=re.M):
        error(f"extract: source {s} has no row with an official URL in the sources table")
extract_set = set(extract_ids)

# --- N2: register -------------------------------------------------------------------
for key in ["catalog", "conventions", "requirements"]:
    if key not in register:
        error(f"register: top-level key '{key}' missing")
cat = register.get("catalog", {}) or {}
if cat.get("source") != "source/annex15_extract.md":
    error("catalog.source must be source/annex15_extract.md")
if not re.fullmatch(r"\d+\.\d+\.\d+", str(cat.get("register_version", ""))):
    error("catalog.register_version must be x.y.z")
STATUS = cat.get("status")
if STATUS not in {"draft_for_gate_2", "approved_gate_2"}:
    error(f"catalog.status must be draft_for_gate_2 or approved_gate_2 (got {STATUS})")
conv = register.get("conventions", {}) or {}
for key in ["outcomes", "outputs", "run_inputs", "export_model", "vocabularies", "validation", "evaluation_order",
            "comparison", "company_parameters", "interpretations", "value_ranges", "forms", "decisions",
            "register_keys", "severity", "evaluation_call", "arithmetic", "company_methods", "derived"]:
    if key not in conv:
        error(f"conventions.{key} missing")

REQUIRED = {"id", "title", "source", "type", "executable"}
EXEC_TYPES = {"status_check", "open_norm_parameterised", "calculation_check"}
NON_EXECUTABLE_TYPES = {"scope", "definition", "process_requirement", "open_norm"}
TYPES = EXEC_TYPES | NON_EXECUTABLE_TYPES
FORMS = set((conv.get("forms") or {}).keys())
PARAM_ORIGINS = {"acceptance_criterion_3", "candidate_table", "added_by_analyst", "gate_2_decision"}
SEVERITIES = {"mandatory", "recommendation", "mixed"}
AC3_PARAMETERS = {"requalification_interval_days_by_class", "min_cleaning_validation_runs"}
# graph criterion 3 also names dirty and clean hold times: company parameters (D11 = A) or export fields (D11 = B)
HOLD_PARAMETERS = {"max_dirty_hold_minutes_by_procedure", "max_clean_hold_minutes_by_procedure"}
HOLD_FIELDS = {"validated_max_dirty_hold_minutes", "validated_max_clean_hold_minutes"}
DECISION_IDS = [f"D{i}" for i in range(1, 36)]
D_REF = re.compile(r"\bD\d{1,2}\b")
REQ_REF = re.compile(r"\bA15-[A-Z]{2}-\d{2}\b")
ID_PATTERN = re.compile(r"^A15-[A-Z]{2}-\d{2}$")
PARAM_TYPE = re.compile(r"^(integer|mapping of non-empty string to integer) (\d+)\.\.(\d+)$")
OUTCOMES = set((conv.get("outcomes") or {}).get("check", []))
company_params = conv.get("company_parameters", {}) or {}
interpretation_ids = set((conv.get("interpretations") or {}).keys())
export_sections = set((conv.get("export_model") or {}).keys())
run_inputs = set((conv.get("run_inputs") or {}).keys())
vocab = conv.get("vocabularies", {}) or {}
decisions_conv = conv.get("decisions") or {}
cm = (conv.get("company_methods") or {})
def option(d):
    """The option letter the rules implement: provisional before gate 2, chosen after; for an open decision, current."""
    body = decisions_conv.get(d) or {}
    if body.get("status") == "open":
        return str(body.get("current", ""))[:1]
    return str(body.get("chosen") if STATUS == "approved_gate_2" else body.get("provisional") or "")[:1]


def shown_option(d):
    """The option the gate document shows in bold: the decided one, or the recommendation of an open decision."""
    body = decisions_conv.get(d) or {}
    return str(body.get("recommendation", ""))[:1] if body.get("status") == "open" else option(d)


if OUTCOMES != {"compliant", "non_compliant", "recommendation_not_met", "not_applicable", "parameter_missing", "invalid_input"}:
    error(f"conventions.outcomes.check differs from branch 2 ({sorted(OUTCOMES)})")
outs = conv.get("outputs") or {}
for k in ["findings_mandatory", "findings_recommendation", "due_dates", "calculated_limits", "evaluated_results"]:
    if k not in outs:
        error(f"conventions.outputs.{k} missing")
if "findings" in outs:
    error("conventions.outputs.findings must be split into findings_mandatory and findings_recommendation")

# company methods: every formula F1-F6 defined
cm1 = (cm.get("CM-1") or {}).get("formulas") or {}
for f in ["F1", "F2", "F3", "F4", "F5", "F6", "F7"]:
    if f not in cm1:
        error(f"conventions.company_methods.CM-1.formulas.{f} missing")
if "D12" not in str((cm.get("CM-1") or {}).get("status", "")):
    error("conventions.company_methods.CM-1.status must name gate 2 decision D12 (formula is a company method)")
arith = str(conv.get("arithmetic", ""))
for r_ in ["R1.", "R2.", "R3.", "R4.", "R5."]:
    if r_ not in arith:
        error(f"conventions.arithmetic: rule {r_} missing (rounding must be stated)")
r1 = re.search(r"R1\.(.*?)(?=\n\s*R2\.)", arith, flags=re.S)
if not r1 or "rational" not in r1.group(1) or "ROUND_HALF_EVEN" not in r1.group(1):
    error("conventions.arithmetic R1 must make exact rational arithmetic normative and state the rounding mode of a decimal "
          "implementation (QA round 1, finding 21)")
if "Double rounding" not in arith:
    error("conventions.arithmetic must state the double rounding of F2 and F4/F5 (QA round 1, finding 22)")

# Company parameters required by the graph (acceptance criterion 3)
for p in sorted(AC3_PARAMETERS - set(company_params)):
    error(f"company parameter {p} (graph acceptance criterion 3) not declared in conventions.company_parameters")
d11 = option("D11")
cp_fields = set(((conv.get("export_model") or {}).get("cleaning_procedures") or [{}])[0].keys())
if d11 == "A" and not HOLD_PARAMETERS <= set(company_params):
    error("D11 = A: hold times (graph criterion 3) must be company parameters")
if d11 == "B" and not HOLD_FIELDS <= cp_fields:
    error("D11 = B: hold times (graph criterion 3) must be fields of export_model.cleaning_procedures")

# --- checks added after QA review round 1 (each has a mutation test) -----------------
em = conv.get("export_model") or {}
def fields_of(section, nested=None):
    model = em.get(section)
    if not isinstance(model, list) or not model:
        return {}
    obj = model[0]
    if nested:
        sub = obj.get(nested)
        return sub[0] if isinstance(sub, list) and sub else {}
    return obj
# finding 1: qualification cycles
stage_fields = fields_of("items", "stages")
for f in ["cycle_id", "cycle_type", "superseded"]:
    if f not in stage_fields:
        error(f"export_model.items[].stages[] lacks {f} (qualification cycles, QA round 1 finding 1)")
qo = str((conv.get("derived") or {}).get("qualified_on", ""))
qo_a = re.search(r"\(a\)(.*?)\(b\)", qo, flags=re.S)
qo_b = re.search(r"\(b\)(.*)", qo, flags=re.S)
if not (qo_a and "initial_cycle" in qo_a.group(1) and qo_b and "initial_cycle" in qo_b.group(1).split(".")[0]) \
        or "superseded" not in qo:
    error("derived.qualified_on must be restricted to the active stages of the initial cycle in both (a) and (b) (finding 1)")
# finding 2: PQ together with process validation
if "pv_level" not in (conv.get("derived") or {}) or "pq_with_process_validation" not in fields_of("items"):
    error("derived.pv_level and items[].pq_with_process_validation required (A15 3.13, finding 2)")
# finding 15: unambiguous null conditions
if re.search(r"allowed only when", str(em)):
    error("export_model: 'allowed only when' is ambiguous; use 'not null exactly when' or 'not null only if' (V13, finding 15)")
# findings 16 and 27: product references resolve in products[]
PRODUCT_REFS = [("cleaning_procedures", None, "validated_products"), ("cleaning_events", None, "previous_product"),
                ("equipment_trains", None, "products"), ("cleaning_limits", None, "previous_product"),
                ("cleaning_limits", None, "next_product")]
for sec, nested, f in PRODUCT_REFS:
    if "products[].product_id" not in str(fields_of(sec, nested).get(f, "")):
        error(f"export_model.{sec}[].{f} must reference products[].product_id (findings 16, 27)")
for f in ["pde_mg_per_day", "min_batch_size_kg", "max_daily_dose_mg"]:
    if f not in fields_of("products"):
        error(f"export_model.products[] lacks {f} (one value per product, finding 16)")
    if f in fields_of("cleaning_limits"):
        error(f"export_model.cleaning_limits[] must not repeat the product value {f} (finding 16)")
# finding 18: revalidation need per affected object
if "revalidation_required" in fields_of("changes") or "revalidation_required" not in fields_of("changes", "impacts"):
    error("changes: revalidation_required must be per impact (changes[].impacts[]), not per change (finding 18)")
# finding 17: LOQ fields
for f in ["loq", "below_loq"]:
    if f not in fields_of("residue_results"):
        error(f"export_model.residue_results[] lacks {f} (finding 17)")
# findings 25 and 28: deliberate differences and non-checks listed
if not re.search(r"\bB1\.", str(conv.get("differences_from_branch_2", ""))):
    error("conventions.differences_from_branch_2 must list B1.. (finding 25)")
if not re.search(r"\bN1\.", str(conv.get("not_checked", ""))):
    error("conventions.not_checked must list N1.. (finding 28)")
# every decision has a row in the gate 2 document
gate_doc_path = ROOT / "graphs/branch-3-gate2.md"
gate_doc = gate_doc_path.read_text(encoding="utf-8") if gate_doc_path.exists() else ""
for d in decisions_conv:
    if not re.search(rf"^\| {d} \|", gate_doc, flags=re.M):
        error(f"decision {d} has no row in graphs/branch-3-gate2.md")


def no_default(name, value, where):
    if not isinstance(value, str):
        error(f"{where}: parameter {name} must be a plain description string (got {type(value).__name__})")
        return
    if re.search(r"default\s*[:=]", value, flags=re.I) or re.search(r"\bdefaults? to\b", value, flags=re.I):
        error(f"{where}: parameter {name} declares a default value")


for name, value in company_params.items():
    if not isinstance(value, dict) or set(value) != {"type", "origin", "ref"}:
        error(f"conventions.company_parameters.{name}: must be a mapping with exactly type, origin, ref")
        continue
    no_default(name, value["type"], "conventions.company_parameters")
    m = PARAM_TYPE.match(str(value["type"]))
    if not m:
        error(f"conventions.company_parameters.{name}: type must be 'integer lo..hi' or "
              "'mapping of non-empty string to integer lo..hi' (bounded range)")
    elif int(m.group(2)) > int(m.group(3)):
        error(f"conventions.company_parameters.{name}: empty range")
    if value["origin"] not in PARAM_ORIGINS:
        error(f"conventions.company_parameters.{name}: unknown origin {value['origin']}")
    if (name in AC3_PARAMETERS) != (value["origin"] == "acceptance_criterion_3"):
        error(f"conventions.company_parameters.{name}: origin {value['origin']} does not match acceptance criterion 3")
    if name in str(conv.get("export_model")):
        error(f"company parameter {name} also appears in export_model (must not come from the export)")
    if f"`{name}`" not in glossary:
        error(f"company parameter {name} is not in docs/glossary.md")

for sec in sorted(export_sections):
    if f"`{sec}[]`" not in glossary and f"`{sec}`" not in glossary:
        error(f"export section {sec} is not in docs/glossary.md")
for v in sorted(vocab):
    if f"`{v}`" not in glossary:
        error(f"vocabulary {v} is not in docs/glossary.md")

# V8: null parameter = parameter_missing (Steven, 2026-12-17, branch 2 reused)
v8 = re.search(r"V8\.(.*?)(?=\n    V\d+\.|\Z)", str(conv.get("validation", "")), flags=re.S)
if not v8 or not re.search(r"present with value null is treated as absent\s*->\s*parameter_missing", v8.group(1)):
    error("conventions.validation V8 must state that a parameter present with value null is treated as absent -> parameter_missing")
elif "mapping parameter" not in v8.group(1):
    error("conventions.validation V8 must define mapping parameters (invalid, absent, lacking a needed key)")
if "IC-06" not in interpretation_ids or "interval" not in str((conv.get("interpretations") or {}).get("IC-06", "")):
    error("conventions.interpretations.IC-06 (interval start) missing")

# Decisions (pending at gate 2, or chosen after)
_gd = ROOT / "graphs/branch-3-gate2.md"
gate_doc_early = _gd.read_text(encoding="utf-8") if _gd.exists() else ""
DEC_PENDING_KEYS = {"question", "options", "provisional", "effect", "affects"}
DEC_CHOSEN_KEYS = {"question", "options", "chosen", "date", "decided_by", "effect", "affects"}
DEC_OPEN_KEYS = {"question", "options", "recommendation", "current", "status", "effect", "affects"}


for d, body in decisions_conv.items():
    if d not in DECISION_IDS:
        error(f"decisions: unknown id {d} (expected {DECISION_IDS[0]}..{DECISION_IDS[-1]})")
    is_open = isinstance(body, dict) and body.get("status") == "open"
    expected = DEC_OPEN_KEYS if is_open else (DEC_PENDING_KEYS if STATUS == "draft_for_gate_2" else DEC_CHOSEN_KEYS)
    if not isinstance(body, dict) or set(body) != expected:
        error(f"decisions.{d}: needs exactly {sorted(expected)} (status {STATUS})")
        continue
    opts = re.findall(r"(?:^|· )([A-Z]) ", str(body["options"]))
    if len(opts) < 2:
        error(f"decisions.{d}: options must list at least two lettered options separated by ' · '")
    if STATUS == "draft_for_gate_2" and not is_open and str(body["provisional"]) not in opts:
        error(f"decisions.{d}: provisional {body['provisional']} is not one of the options {opts}")
    if is_open:
        # an open decision raised after gate 2: recommendation and current behaviour are listed options, nothing decided
        if STATUS != "approved_gate_2":
            error(f"decisions.{d}: status open is only for decisions raised after gate 2")
        for k in ["recommendation", "current"]:
            if str(body[k])[:1] not in opts or len(str(body[k])) != 1:
                error(f"decisions.{d}: {k} must be one option letter of {opts}")
    elif STATUS == "approved_gate_2":
        # gate 2 passed: every decision has a decided option, the full text of one of the listed options
        chosen = str(body["chosen"])
        listed = [o for o in str(body["options"]).split(" · ")]
        if chosen[:1] not in opts or chosen not in listed:
            error(f"decisions.{d}: chosen must be exactly one of the listed options (got '{chosen[:40]}')")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(body["date"])):
            error(f"decisions.{d}: date is not YYYY-MM-DD")
        if body["decided_by"] != "Steven":
            error(f"decisions.{d}: decided_by must be Steven (gate 2 is Steven's decision)")
    affects = body["affects"] if isinstance(body["affects"], list) else []
    named = set(REQ_REF.findall(str(body["effect"])))
    for rid in sorted(set(affects) - named):
        error(f"decisions.{d}: {rid} is in affects but not named in effect")
    for rid in sorted(named - set(affects)):
        error(f"decisions.{d}: effect names {rid} but affects does not list it")
for d in DECISION_IDS:
    if d not in decisions_conv:
        error(f"decisions: {d} missing")
if STATUS == "approved_gate_2":
    reg_text = REGISTER.read_text(encoding="utf-8")
    for n, line in enumerate(reg_text.splitlines(), 1):
        if re.search(r"provisional|\bpending\b", line, flags=re.I):
            error(f"register line {n}: '{line.strip()[:60]}' — no provisional or pending wording after gate 2")
    if "## Decision (" not in gate_doc_early:
        error("graphs/branch-3-gate2.md: a 'Decision (date)' section is required after gate 2")

ids, decision_names, cited, params_used, used_decisions = set(), {}, set(), set(), set()
reqs = register.get("requirements", []) or []
for r in reqs:
    rid = r.get("id", "?")
    missing = REQUIRED - set(r)
    if missing:
        error(f"{rid}: fields missing {missing}")
    if not ID_PATTERN.match(str(rid)):
        error(f"{rid}: id does not match A15-XX-nn")
    if rid in ids:
        error(f"{rid}: duplicate id")
    ids.add(rid)
    prefix = str(rid)[:6]
    if f"`{prefix}`" not in glossary:
        error(f"{rid}: prefix {prefix} is not in docs/glossary.md")
    typ = r.get("type")
    if typ not in TYPES:
        error(f"{rid}: unknown type {typ}")
    executable = r.get("executable")
    if not isinstance(executable, bool):
        error(f"{rid}: executable must be true or false")
    if not str(r.get("title", "")).strip():
        error(f"{rid}: empty title")

    para = str((r.get("source") or {}).get("paragraph", ""))
    items = [p.strip() for p in para.split(";") if p.strip()]
    if not items:
        error(f"{rid}: no source paragraph")
    for p in items:
        if p not in extract_set:
            error(f"{rid}: paragraph '{p}' is not in source/annex15_extract.md")
        cited.add(p)

    dp = r.get("gate_decisions")
    dp_list = (dp if isinstance(dp, list) else [dp]) if dp is not None else []
    for d in dp_list:
        if d not in decisions_conv:
            error(f"{rid}: gate_decisions {d} is not in conventions.decisions")
        used_decisions.add(d)
    for d in D_REF.findall(str(r.get("interpretation", "")) + str(r.get("implementation_note", "")) + str(r.get("rule", ""))):
        if d not in decisions_conv:
            error(f"{rid}: text refers to unknown decision {d}")
        elif d not in dp_list:
            error(f"{rid}: text refers to {d} but gate_decisions does not list it")
    for ic in re.findall(r"\bIC-\d{2}\b", str(r.get("interpretation", "")) + str(r.get("rule", ""))):
        if ic not in interpretation_ids:
            error(f"{rid}: refers to unknown interpretation {ic}")

    if executable:
        if typ in NON_EXECUTABLE_TYPES:
            error(f"{rid}: type {typ} cannot be executable")
        for f in ["decision", "inputs", "rule"]:
            if not r.get(f):
                error(f"{rid}: executable requirement without {f}")
        dec = r.get("decision")
        if dec in decision_names:
            error(f"{rid}: decision {dec} also used by {decision_names[dec]}")
        decision_names[dec] = rid
        if dec and f"| `{dec}` | {rid} |" not in glossary:
            error(f"{rid}: decision {dec} is not in docs/glossary.md with this requirement")
        rule = str(r.get("rule", ""))
        steps = [int(n) for n in re.findall(r"^\s*(\d+)\.", rule, flags=re.M)]
        if not steps or steps != list(range(1, len(steps) + 1)):
            error(f"{rid}: rule steps are not numbered 1..n ({steps})")
        if not re.search(r"E1-E[23]", rule):
            error(f"{rid}: rule does not apply the common evaluation order (E1-E3)")
        if "E1-E2" in rule and not re.search(r"\bE3\b", rule.replace("E1-E3", "")):
            error(f"{rid}: rule splits E1-E2 from E3 but never applies E3")
        if "compliant" not in rule or not ("non_compliant" in rule or "recommendation_not_met" in rule):
            error(f"{rid}: rule must state compliant and non_compliant or recommendation_not_met")
        if "findings" not in rule:
            error(f"{rid}: rule does not define findings")
        for o in re.findall(r"->\s*([a-z_]+)", rule):
            if o not in OUTCOMES and (o.endswith("_input") or o.startswith("not_") or o.endswith("_missing")):
                error(f"{rid}: rule uses unknown outcome {o}")
        inputs = r.get("inputs") or {}
        for path in inputs:
            top = path.split(".")[0]
            if top not in export_sections and top not in run_inputs:
                error(f"{rid}: input {path} is not in export_model or run_inputs")
            if top in export_sections:
                model = conv["export_model"][top]
                fields = set(model[0].keys()) if isinstance(model, list) and model else set()
                m = re.match(r"list of \{(.*)\}$", str(inputs[path]))
                if not m:
                    error(f"{rid}: input {path} must be written 'list of {{...}}'")
                else:
                    top_fields = [f.split(":")[0].strip() for f in re.sub(r"\{[^{}]*\}", "", m.group(1)).split(",")]
                    for f in top_fields:
                        if f and f not in fields:
                            error(f"{rid}: input {path} names field {f}, not in export_model.{top}")
        if re.search(r"\b(evaluation_date|in_gmp_use|implemented)\b", rule) and "evaluation_date" not in inputs:
            error(f"{rid}: rule depends on evaluation_date but does not list it in inputs")
        params = r.get("parameters") or {}
        for name, value in params.items():
            if name not in company_params:
                error(f"{rid}: parameter {name} not declared in conventions.company_parameters")
            no_default(name, value, rid)
            decl = company_params.get(name)
            if isinstance(decl, dict) and not str(value).startswith(decl.get("type", "") + ","):
                error(f"{rid}: parameter {name} range differs from conventions.company_parameters ({decl.get('type')})")
            if "no default" not in str(value):
                error(f"{rid}: parameter {name} description must say 'no default'")
            if name not in rule:
                error(f"{rid}: parameter {name} is declared but not used in the rule")
            if str((decl or {}).get("type", "")).startswith("mapping") and not re.search(
                    rf"needed keys of {name} are", rule):
                error(f"{rid}: mapping parameter {name} needs a rule step naming its needed keys (V8)")
            params_used.add(name)
        if params and not re.search(r"\bE3\b", rule):
            error(f"{rid}: has parameters but the rule never validates them (E3)")
        form = r.get("form")
        if form is not None and form not in FORMS:
            error(f"{rid}: unknown form {form}")
        if typ == "open_norm_parameterised" and not params:
            error(f"{rid}: type {typ} needs at least one company parameter")
        if typ in {"status_check", "calculation_check"} and params:
            error(f"{rid}: type {typ} with parameters should be open_norm_parameterised")
        eo = r.get("extra_outputs") or {}
        if "due_dates" in eo and form != "interval":
            error(f"{rid}: has a due_dates output but no form: interval")
        if form == "interval":
            if typ != "open_norm_parameterised":
                error(f"{rid}: form interval requires type open_norm_parameterised")
            if "due_dates" not in eo:
                error(f"{rid}: interval requirement without extra_outputs.due_dates")
            if "evaluation_date" not in inputs:
                error(f"{rid}: interval requirement without evaluation_date input")
            if "IC-06" not in rule:
                error(f"{rid}: interval requirement must state its base with IC-06")
            if "9999-12-31" not in rule:
                error(f"{rid}: interval requirement must handle a due date after 9999-12-31")
        if typ == "calculation_check" and form != "company_method":
            error(f"{rid}: calculation_check requires form company_method (no formula is stated in the sources)")
        if form == "company_method":
            if "D12" not in dp_list:
                error(f"{rid}: form company_method requires gate_decisions D12")
            if not re.search(r"\bF[1-6]\b", rule):
                error(f"{rid}: company_method requirement must use the formulas F1-F6 of conventions.company_methods")
            if not re.search(r"R[1-4]", rule) and "round_down_3sf" not in rule and "D14" not in dp_list:
                error(f"{rid}: company_method requirement must state its rounding (R1-R4 or D14)")
        if "calculated_limits" in eo and form != "company_method":
            error(f"{rid}: calculated_limits output only for company_method requirements")
        sev = r.get("severity")
        if sev not in SEVERITIES:
            error(f"{rid}: executable requirement needs severity in {sorted(SEVERITIES)} (got {sev})")
        has_rec, has_nc = "recommendation_not_met" in rule, "non_compliant" in rule
        if sev == "mandatory" and has_rec:
            error(f"{rid}: severity mandatory but the rule gives recommendation_not_met")
        if sev == "recommendation" and (has_nc or not has_rec):
            error(f"{rid}: severity recommendation needs recommendation_not_met and no non_compliant in the rule")
        if sev == "mixed" and not (has_nc and has_rec and re.search(r"findings_mandatory\s*=", rule)
                                   and re.search(r"findings_recommendation\s*=", rule)):
            error(f"{rid}: severity mixed must assign findings_mandatory and findings_recommendation and give both outcomes")
        for k in eo:
            if k not in outs:
                error(f"{rid}: extra output {k} is not defined in conventions.outputs")
        # finding 3: inactivated products never end silently
        for step in re.split(r"(?m)^\s*\d+\.", rule):
            if "inactivation_justified" in step and "finding" not in step:
                error(f"{rid}: a rule step on inactivation_justified must produce a finding, not silent acceptance (finding 3)")
        # finding 9: quality unit approval only for procedure changes (211.100(a))
        if "quality_unit_approval_date" in rule and "procedure_change == true" not in rule:
            error(f"{rid}: quality_unit_approval_date is required only for procedure changes (finding 9)")
        if "P211 211.100(a)" in para and "procedure_change" not in rule:
            error(f"{rid}: an executable requirement citing 211.100(a) must be restricted to procedure changes (finding 9)")
        # no number invented in a rule: numbers in rules are step numbers, 9999-12-31, or R/F/E/V references
        stripped = re.sub(r"^\s*\d+\.", "", rule, flags=re.M)
        stripped = re.sub(r"9999-12-31|A15-[A-Z]{2}-\d{2}|CM-\d|\b[EVRF]\d+\b|E1-E[23]|IC-\d{2}|\bD\d{1,2}\b|A15 \d+(\.\d+)*", "", stripped)
        nums = re.findall(r"(?<![A-Za-z_])\d+(?:\.\d+)?(?![A-Za-z_])", stripped)
        if nums:
            error(f"{rid}: rule contains literal numbers {nums} (limits must be parameters or in company_methods)")
    else:
        if not r.get("implementation_note"):
            error(f"{rid}: non-executable requirement without implementation_note")
        for f in ["decision", "rule", "parameters", "severity", "inputs", "form"]:
            if f in r:
                error(f"{rid}: non-executable requirement has '{f}'")

for d, body in decisions_conv.items():
    if not isinstance(body, dict):
        continue
    marked = {r["id"] for r in reqs if d in (r.get("gate_decisions") or [])}
    affects = set(body.get("affects") or [])
    for rid in sorted(affects - marked):
        error(f"decisions.{d}: affects {rid}, but {rid} has no gate_decisions {d}")
    for rid in sorted(marked - affects):
        error(f"{rid}: gate_decisions {d}, but decisions.{d}.affects does not list it")
    for rid in sorted(affects - ids):
        error(f"decisions.{d}: affects unknown requirement {rid}")
for d in sorted(set(decisions_conv) - used_decisions):
    error(f"decision {d} is not referenced by any requirement (gate_decisions)")

# D19: severity recommendation/mixed exactly on the requirements D19 names (as branch 2 D2)
non_mandatory = {r["id"] for r in reqs if r.get("severity") in {"recommendation", "mixed"}}
if isinstance(decisions_conv.get("D19"), dict) and set(decisions_conv["D19"].get("affects") or []) != non_mandatory:
    error(f"D19 affects {sorted(decisions_conv['D19'].get('affects') or [])} but severity recommendation/mixed is on {sorted(non_mandatory)}")
d19 = option("D19")
if d19 == "B":
    analyst = {n for n, v in company_params.items() if isinstance(v, dict) and v.get("origin") == "added_by_analyst"}
    for r in reqs:
        if r.get("executable") and r.get("severity") == "mandatory" and (
                r.get("form") == "company_method" or set(r.get("parameters") or {}) & analyst):
            error(f"{r['id']}: D19 = B: company methods and analyst-added parameters must not be mandatory (finding 4)")
by_dec = {r.get("decision"): r for r in reqs if r.get("executable")}
# finding 5: re-cleaning after clean hold is not a finding
if "clean_hold_time" in by_dec and "clean_hold_ended_by == use" not in str(by_dec["clean_hold_time"].get("rule", "")):
    error("A15-CL-03: only use after the clean hold may be evaluated (clean_hold_ended_by == use, finding 5)")
# finding 7: concurrent validation decision pre-defined (D8 = A)
if option("D8") == "A" and "validated_before_release" in by_dec and \
        "concurrent_validation_approved_date <= b.manufactured_on" not in str(by_dec["validated_before_release"].get("rule", "")):
    error("A15-PV-01: D8 = A requires the concurrent decision approved on or before manufactured_on (finding 7)")
# finding 13: A15 5.30 (review of the programme) is not the data review interval
if "cpv_review_due" in by_dec and "A15 5.30" in str((by_dec["cpv_review_due"].get("source") or {}).get("paragraph", "")):
    error("A15-OV-02 must not cite A15 5.30 (programme review, not data review; finding 13)")
# finding 1: sequence within a cycle
if "qualification_sequence" in by_dec:
    rule1 = str(by_dec["qualification_sequence"].get("rule", ""))
    if "same cycle_id" not in rule1 or "superseded" not in rule1:
        error("A15-QS-01 must compare only active stages of the same cycle (finding 1)")
# finding 2: PV-02 uses pv_level
if "validation_items_qualified" in by_dec and "pv_level" not in str(by_dec["validation_items_qualified"].get("rule", "")):
    error("A15-PV-02 must use derived.pv_level (A15 3.13, finding 2)")

# --- checks added after QA review round 2 (each has a mutation test) -----------------
# N1: partial requalification / post-change cycles
if "qualification_sequence" in by_dec:
    r1_ = str(by_dec["qualification_sequence"].get("rule", ""))
    if "partial cycle" not in r1_ or "cycle_type == initial" not in r1_:
        error("A15-QS-01 must require complete initial cycles and allow partial requalification/post_change cycles (N1)")
# N2: PQ with process validation in QS-04 and CC-08
if "qualified_before_use" in by_dec:
    r4_ = str(by_dec["qualified_before_use"].get("rule", ""))
    if "qualified_on(i, i.gmp_use_since, pv_level(i))" not in r4_ or "qualified_on(i, first_commercial_release(i))" not in r4_:
        error("A15-QS-04 must check pv_level at gmp_use_since and final_level at first_commercial_release (N2)")
if "requalification_before_use_after_change" in by_dec and \
        "pq_with_process_validation" not in str(by_dec["requalification_before_use_after_change"].get("rule", "")):
    error("A15-CC-08 must treat PPQ batches of items with pq_with_process_validation at release (N2)")
# N3: calibration as found / as left
cal = (fields_of("instruments", "calibrations") or {})
if "result" in cal or not {"as_found_result", "as_left_result"} <= set(cal):
    error("instruments[].calibrations[] must split result into as_found_result and as_left_result (N3)")
if "instruments_in_calibration" in by_dec:
    r6_ = str(by_dec["instruments_in_calibration"].get("rule", ""))
    if "as_left_result == pass" not in r6_ or "as_found_result == fail" not in r6_:
        error("A15-QS-06: coverage by as_left_result == pass, doubt by as_found_result == fail (N3)")
# N4: cycle_id is unique within an item only
if not all(t in str(stage_fields.get("cycle_id", "")) for t in ["scoped to the item", "several stages"]) or \
        not re.search(r"V16\..*?within an item", str(conv.get("validation", "")), flags=re.S):
    error("cycle_id must be scoped to the item, shared by several stages (export field, N4 and N3 clarity 2), and V16 must say 'within an item'")
# N5: severity rationale; cleaning limit module has one severity
sev_text = str(conv.get("severity", ""))
for rid in ["A15-QS-01", "A15-PV-01", "A15-CC-08", "A15-CL-02", "A15-CL-03", "A15-CL-04"]:
    r_ = next((r for r in reqs if r.get("id") == rid), None)
    if r_ and r_.get("severity") == "mandatory" and rid not in sev_text.split("S5.")[-1]:
        error(f"{rid} stays mandatory but conventions.severity S5 gives no reason (N5)")
cm_sev = {r.get("severity") for r in reqs if r.get("id", "").startswith("A15-CM-") and r.get("executable")}
if len(cm_sev) > 1:
    error(f"the cleaning limit module (A15-CM executable requirements) has mixed severities {sorted(cm_sev)} (N5)")
# N7: tables file consistent with D11
tables_path = ROOT / "source/annex15_tables.yaml"
if tables_path.exists() and d11 == "B" and re.search(r"hold times.*company parameters|company parameters.*hold times",
                                                     tables_path.read_text(encoding="utf-8")):
    error("source/annex15_tables.yaml still lists hold times as company parameters although D11 = B (N7)")
# N8: distinct finding suffixes in A15-CM-02, documented
if "residue_within_limit" in by_dec:
    r8_ = str(by_dec["residue_within_limit"].get("rule", ""))
    for suf in ["/no_limit", "/exceeds", "/loq"]:
        if suf not in r8_ or suf not in str(outs.get("findings_mandatory", "")):
            error(f"A15-CM-02 finding suffix {suf} must be used in the rule and documented in conventions.outputs (N8)")
# N9: measured not below the LOQ
if "(order loq <= measured)" not in str(fields_of("residue_results").get("measured", "")):
    error("residue_results[].measured must satisfy (order loq <= measured) when below_loq == false (N9)")
# N10: R1 bound and spot check
if r1 and ("numerator below 10^50" not in r1.group(1) or "denominator below 10^45" not in r1.group(1)
           or "spot check" not in r1.group(1)):
    error("conventions.arithmetic R1 must state the bound (10^50 / 10^45) and call the tests a spot check (N10)")
# N11: combined OQ+PQ forbidden when PQ is done with process validation
if not re.search(r"V17\..*pq_with_process_validation", str(conv.get("validation", "")), flags=re.S):
    error("conventions.validation V17 must forbid a combined oq+pq stage for items with PQ done with process validation (N11)")
# N12: authoritative dates
ic14 = str((conv.get("interpretations") or {}).get("IC-14", ""))
if "last_requalification_date" not in ic14 or "revalidation_approved_date" not in ic14:
    error("IC-14 must state which dates are authoritative for A15-RQ-01 and A15-CC-08 (N12)")
# round 1 item 27: PPQ deviations listed as non-check (or checked)
if "FDA-PV IV.C.4" not in str(conv.get("not_checked", "")):
    error("conventions.not_checked must list deviations at PPQ report approval (FDA-PV IV.C.4) unless checked (item 27)")
# N6: the gate document row of each decision names every requirement it affects
for d, body in decisions_conv.items():
    row = re.search(rf"^\| {d} \|(.*)$", gate_doc, flags=re.M)
    if row and isinstance(body, dict):
        for rid in body.get("affects") or []:
            short = rid.replace("A15-", "")
            if short not in row.group(1) and not re.search(rf"{short[:3]}\d\d[–-]\d\d", row.group(1)):
                if not any(re.search(rf"{short[:3]}(\d\d)[–-](\d\d)", row.group(1)) and
                           int(m.group(1)) <= int(short[3:]) <= int(m.group(2))
                           for m in re.finditer(rf"{short[:3]}(\d\d)[–-](\d\d)", row.group(1))):
                    error(f"graphs/branch-3-gate2.md: row {d} does not name {short} (N6)")
d20_row = re.search(r"^\| D20 \|(.*)$", gate_doc, flags=re.M)
if d20_row and "partial" not in d20_row.group(1):
    error("graphs/branch-3-gate2.md: D20 must describe partial cycles (N6)")

# --- checks added after QA review round 3 (each has a mutation test) -----------------
fcr = str((conv.get("derived") or {}).get("first_commercial_release", ""))
# R3-1: only batches made while the item was in use count
if "manufactured_on >= gmp_use_since" not in fcr:
    error("derived.first_commercial_release must count only batches with manufactured_on >= gmp_use_since (R3-1)")
if "qualified_before_use" in by_dec:
    b_in = str((by_dec["qualified_before_use"].get("inputs") or {}).get("batches", ""))
    if "manufactured_on" not in b_in or "ppq_batch" not in b_in:
        error("A15-QS-04 must read batches[].manufactured_on and ppq_batch for first_commercial_release (R3-1, R3-2)")
# R3-2: concurrent PPQ release does not count as first commercial release (D21 = A)
if option("D21") == "A":
    if "concurrent_validation_approved_date" not in fcr:
        error("D21 = A: first_commercial_release must skip PPQ batches released under an approved concurrent decision (R3-2)")
    if "requalification_before_use_after_change" in by_dec and "concurrent_validation_approved_date" not in \
            str(by_dec["requalification_before_use_after_change"].get("rule", "")):
        error("D21 = A: A15-CC-08 must skip PPQ batches released under an approved concurrent decision (R3-2)")
# R3-4: QS-01 severity reason names 'normally' and D1
s5 = sev_text.split("S5.")[-1]
qs01 = re.search(r"A15-QS-01:(.*?)(?=\n\s*A15-|\Z)", s5, flags=re.S)
if not qs01 or "normally" not in qs01.group(1) or "D1" not in qs01.group(1):
    error("conventions.severity S5: the reason for A15-QS-01 must say the order is the norm ('normally') read as mandatory by D1 (R3-4)")
# R3-5: R1 argument in relative terms
if r1 and "relative" not in r1.group(1):
    error("conventions.arithmetic R1 must state the error argument in relative terms (R3-5)")
# lettering: the bold option in each gate document row equals the register's provisional option
for d, body in decisions_conv.items():
    row = re.search(rf"^\| {d} \|(.*)$", gate_doc, flags=re.M)
    if row and isinstance(body, dict):
        bold = re.search(r"\*\*([A-Z])\*\*", row.group(1))
        prov = shown_option(d)
        if not bold or bold.group(1) != prov:
            error(f"graphs/branch-3-gate2.md: row {d} recommends {bold.group(1) if bold else 'nothing'}, register option is {prov}")

# --- checks added for v0.4.1 (D29-D32 and clarity fixes after N3; each has a mutation test) ---------
val_text = str(conv.get("validation", ""))
v17 = re.search(r"V17\.(.*?)(?=\n\s*V\d+\.|\Z)", val_text, flags=re.S)
if option("D29") == "A" and (not v17 or "cycle_type == initial" not in v17.group(1)):
    error("D29 = A: V17 must apply only to the initial cycle (cycle_type == initial)")
if option("D30") == "A":
    if "b.released_on < p.validation_report_approved_date" not in fcr:
        error("D30 = A: first_commercial_release excludes only PPQ batches released before the validation report approval")
    if "qualified_before_use" in by_dec and "validation_report_approved_date" not in \
            str((by_dec["qualified_before_use"].get("inputs") or {}).get("processes", "")):
        error("D30 = A: A15-QS-04 must read processes[].validation_report_approved_date")
if option("D31") == "A" and "requalification_before_use_after_change" in by_dec:
    r31 = str(by_dec["requalification_before_use_after_change"].get("rule", ""))
    if "p.concurrent_validation_approved_date" in r31 or not re.search(r"impact with\s+object_type == process", r31):
        error("D31 = A: A15-CC-08 skips a PPQ batch only on a concurrent decision of a process impact of the same change")
if "must exist in items[].item_id" not in str(fields_of("cleaning_procedures").get("validated_item_ids", "")):
    error("cleaning_procedures[].validated_item_ids must say 'must exist in items[].item_id' so V10 checks it (N3 clarity 1)")
v16 = re.search(r"V16\.(.*?)(?=\n\s*V\d+\.|\Z)", val_text, flags=re.S)
if not v16 or "Superseded stages are ignored" not in v16.group(1) or "superseded" not in v16.group(1).split(":")[0]:
    error("V16 must name superseded and state that superseded stages are ignored (N3 clarity 3)")
crd = str(stage_fields.get("conditional_release_date", ""))
d32 = decisions_conv.get("D32") or {}
if d32.get("status") == "open" and "D32" not in crd:
    error("conditional_release_date must refer to open decision D32 while its order is undecided (N3 clarity 4)")
if d32 and d32.get("status") != "open" and option("D32") in {"A", "B"} and "(order" not in crd:
    error("D32 decided A or B: conditional_release_date must state its order constraint (V13)")

# --- checks added for v0.4.2 (D33 and the verbatim check; each has a mutation test) ---------
v8_flat = re.sub(r"\s+", " ", v8.group(1)) if v8 else ""
if option("D33") == "A" and ("integers within the stated range or null" not in v8_flat
                             or "does not need is ignored when its value is null" not in v8_flat
                             or "a needed key whose value is null counts as lacking" not in v8_flat):
    error("D33 = A: V8 must allow null values in a mapping parameter, ignore them for keys the rule does not need, "
          "and keep a needed key with null as lacking (parameter_missing)")
if option("D33") == "B" and "ignored when its value is null" in v8_flat:
    error("D33 = B: V8 must treat a null value of a key the rule does not need as invalid_input")

# --- checks added for v0.4.3 (D34, D35, PV-01 sources, non-checks N9-N11; each has a mutation test) ---------
def req_by_id(rid):
    return next((r for r in reqs if r.get("id") == rid), {}) or {}
def paras_of(rid):
    return {p.strip() for p in str((req_by_id(rid).get("source") or {}).get("paragraph", "")).split(";")}
if option("D34") == "A":
    pv03 = req_by_id("A15-PV-03")
    if not {"A15 2.2", "A15 2.7"} <= paras_of("A15-PV-03") or pv03.get("severity") != "mandatory" \
            or not all(t in str(pv03.get("interpretation", "")) for t in ["A15 2.2", "A15 2.7", "D34"]):
        error("D34 = A: A15-PV-03 must stay mandatory, cite A15 2.2 and A15 2.7, and state the mandatory reading (D34) in its interpretation")
if option("D35") == "A":
    pc = str(fields_of("changes").get("procedure_change", ""))
    cc09 = str(req_by_id("A15-CC-09").get("interpretation", ""))
    d6eff = str((decisions_conv.get("D6") or {}).get("effect", ""))
    if not all("change to the process" in t and "D35" in t for t in [pc, cc09, d6eff]):
        error("D35 = A: procedure_change, the interpretation of A15-CC-09 and the effect of D6 must state that a planned change "
              "to the process counts as a procedure change (D35)")
pv01_interp = str(req_by_id("A15-PV-01").get("interpretation", ""))
if "A15 5.17" in pv01_interp and not {"A15 5.17", "A15 GL-concurrent-validation"} <= paras_of("A15-PV-01"):
    error("A15-PV-01: the concurrent release reading rests on A15 5.17 and the glossary term; both must be in its source")
nc_text = str(conv.get("not_checked", ""))
for n, ref in [("N9", "FDA-PV V"), ("N10", "HBEL-QA Q6"), ("N11", "A15 P")]:
    m_ = re.search(rf"\b{n}\.(.*?)(?=\n\s*N\d+\.|\Z)", nc_text, flags=re.S)
    if not m_ or ref not in m_.group(1):
        error(f"conventions.not_checked {n} must exist and cite {ref}")

# conventions.forms: each form lists exactly the requirements that carry it
for fname, fbody in (conv.get("forms") or {}).items():
    if not isinstance(fbody, dict) or set(fbody) != {"description", "requirements"}:
        error(f"conventions.forms.{fname}: needs exactly description and requirements")
        continue
    listed = set(fbody.get("requirements") or [])
    carrying = {r["id"] for r in reqs if r.get("form") == fname}
    for rid in sorted(listed - carrying):
        error(f"conventions.forms.{fname} lists {rid}, which does not have form: {fname}")
    for rid in sorted(carrying - listed):
        error(f"{rid}: form {fname}, but conventions.forms.{fname}.requirements does not list it")

for p in sorted(set(company_params) - params_used):
    error(f"company parameter {p} is declared but not used by any requirement")
uncited = [p for p in IN_SCOPE if p in extract_set and p not in cited]
if uncited:
    error(f"extract paragraphs not cited by any requirement: {uncited}")
other_ids = {r["id"] for r in branch1.get("requirements", [])} | {r["id"] for r in branch2.get("requirements", [])}
if ids & other_ids:
    error(f"ids collide with branch 1 or 2: {sorted(ids & other_ids)}")
other_decisions = {r.get("decision") for r in branch2.get("requirements", []) if r.get("decision")}
if set(decision_names) & other_decisions:
    error(f"decision names collide with branch 2: {sorted(set(decision_names) & other_decisions)}")

n_exec = sum(1 for r in reqs if r.get("executable"))
print(f"Extract: {len(extract_ids)} paragraphs (scope {len(IN_SCOPE)}). Requirements: {len(ids)}, "
      f"of which executable: {n_exec}, not executable: {len(ids) - n_exec}. "
      f"Company parameters: {len(company_params)}. Interpretations (cross-cutting): {len(interpretation_ids)}. "
      f"Gate 2 decisions ({STATUS}): {len(decisions_conv)}, referenced by "
      f"{sum(1 for r in reqs if r.get('gate_decisions'))} requirements. "
      f"Severity: {sum(1 for r in reqs if r.get('severity') == 'mandatory')} mandatory, "
      f"{sum(1 for r in reqs if r.get('severity') == 'recommendation')} recommendation, "
      f"{sum(1 for r in reqs if r.get('severity') == 'mixed')} mixed.")
if errors:
    print(f"FAIL — {len(errors)} error(s):")
    for e in errors:
        print("  -", e)
    sys.exit(1)
print("PASS")
