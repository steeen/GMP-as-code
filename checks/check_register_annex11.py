"""Check N1 + N2 of branch 2: the Annex 11 / Part 11 source extract and requirements register.

Usage: python checks/check_register_annex11.py   (from the project folder)
Exit code 0 = all checks passed.

Checks:
  N1  the extract has exactly the paragraphs in scope (graphs/branch-2-annex11-part11.md), each with a type,
      a strength (must, should, may, statement), source key S1 (Annex 11) or S2 (Part 11) and a verification mark
      naming its official file (six columns, as branch 3)
  N2  register schema, unique ids and decisions, allowed types, complete executable requirements,
      every cited paragraph exists in the extract, every extract paragraph is cited,
      company parameters declared once with a bounded range and origin, used, and without a default,
      gate 2 decisions D1-D9 (D6 split into D6a-c) recorded; affects == gate_decisions markers == CS ids named in effect,
      severity consistent with outcomes (D2), applies_if conditions '==' and 'contains',
      every requirement naming users[].roles or approved_access[].roles lists roles (V7),
      inputs refer to the configuration model, interpretation ids exist, decisions are in the glossary.
"""
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
errors = []


def error(msg):
    errors.append(msg)


register = yaml.safe_load((ROOT / "register/annex11_part11.yaml").read_text(encoding="utf-8"))
extract = (ROOT / "source/annex11_part11_extract.md").read_text(encoding="utf-8")
glossary = (ROOT / "docs/glossary.md").read_text(encoding="utf-8")
branch1 = yaml.safe_load((ROOT / "register/annex1.yaml").read_text(encoding="utf-8"))

# --- N1: extract covers exactly the paragraphs in scope -------------------------------
A11_IN_SCOPE = (
    ["P1", "P2", "P3", "1", "2", "3.1", "3.2", "3.3", "3.4"]
    + [f"4.{i}" for i in range(1, 9)]
    + ["5", "6", "7.1", "7.2", "8.1", "8.2", "9", "10", "11", "12.1", "12.2", "12.3", "12.4", "13",
       "14", "14(a)", "14(b)", "14(c)", "15", "16", "17"]
)
P11_IN_SCOPE = (
    ["11.10"] + [f"11.10({c})" for c in "abcdefghij"] + ["11.10(k)(1)", "11.10(k)(2)", "11.30",
     "11.50(a)(1)", "11.50(a)(2)", "11.50(a)(3)", "11.50(b)", "11.70",
     "11.100(a)", "11.100(b)", "11.100(c)(1)", "11.100(c)(2)",
     "11.200(a)(1)", "11.200(a)(1)(i)", "11.200(a)(1)(ii)", "11.200(a)(2)", "11.200(a)(3)", "11.200(b)",
     "11.300(a)", "11.300(b)", "11.300(c)", "11.300(d)", "11.300(e)"]
)
IN_SCOPE = [f"A11 {p}" for p in A11_IN_SCOPE] + [f"P11 {p}" for p in P11_IN_SCOPE]
EXTRACT_TYPES = {"scope", "configuration", "interval", "process", "open norm"}

# Six columns since the B1/B2 prose retrofit (gate 1 Q1, 2026-12-23): Paragraph | Content | Type | Strength | Src |
# Verification. The strength itself is checked against the official text by checks/check_extracts_official.py.
EXTRACT_STRENGTHS = {"must", "should", "may", "statement"}
EXTRACT_SRC = {"A11": ("S1", "annex11_2011.txt"), "P11": ("S2", "cfr21_11.txt")}
row_lines = [l for l in extract.splitlines() if re.match(r"^\| (?:A11|P11) ", l)]
rows = []
for line in row_lines:
    cols = [c.strip() for c in line.strip()[1:-1].split("|")]
    if len(cols) != 6:
        error(f"extract row '{cols[0]}': {len(cols)} columns, expected 6 (Paragraph | Content | Type | Strength | Src | "
              "Verification)")
        continue
    pid, content, typ, strength, src, ver = cols
    want_src, want_file = EXTRACT_SRC[pid[:3]]
    if strength not in EXTRACT_STRENGTHS:
        error(f"extract {pid}: strength '{strength}' must be one of {sorted(EXTRACT_STRENGTHS)}")
    if src != want_src:
        error(f"extract {pid}: Src '{src}', expected {want_src}")
    if not re.fullmatch(rf"verified against source/official/{re.escape(want_file)} \(\d{{4}}-\d{{2}}-\d{{2}}\)", ver):
        error(f"extract {pid}: verification must read 'verified against source/official/{want_file} (YYYY-MM-DD)'")
    rows.append((pid, content, typ))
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
for pid, content, typ in rows:
    parts = {t.strip() for t in typ.split("+")}
    if not parts <= EXTRACT_TYPES:
        error(f"extract {pid}: unknown type(s) {parts - EXTRACT_TYPES}")
    if len(content.strip()) < 20:
        error(f"extract {pid}: content too short")
extract_set = set(extract_ids)

# --- N2: register -------------------------------------------------------------------
for key in ["catalog", "conventions", "requirements"]:
    if key not in register:
        error(f"register: top-level key '{key}' missing")
conv = register.get("conventions", {})
for key in ["outcomes", "outputs", "run_inputs", "config_model", "vocabularies", "validation",
            "evaluation_order", "comparison", "company_parameters", "interpretations", "value_ranges",
            "forms", "decisions", "register_keys", "severity"]:
    if key not in conv:
        error(f"conventions.{key} missing")

REQUIRED = {"id", "title", "source", "type", "executable"}
TYPES = {"scope", "configuration_check", "open_norm_parameterised", "process_requirement", "open_norm"}
FORMS = set((conv.get("forms") or {}).keys())
PARAM_ORIGINS = {"acceptance_criterion_3", "candidate_table", "added_by_analyst", "gate_2_decision"}
SEVERITIES = {"mandatory", "recommendation", "mixed"}
AC3_PARAMETERS = {"min_password_length", "max_failed_login_attempts", "max_inactivity_timeout_minutes",
                  "periodic_review_interval_days", "audit_trail_review_interval_days"}
PENDING_IDS = ["D1", "D2", "D3", "D4", "D5", "D6a", "D6b", "D6c", "D7", "D8", "D9"]
D_REF = re.compile(r"\bD\d[a-z]?\b")
CS_REF = re.compile(r"\bCS-[A-Z]{2}-\d{2}\b")
pending = conv.get("decisions") or {}
if "pending_decisions" in conv:
    error("conventions.pending_decisions must be replaced by conventions.decisions after gate 2")
NON_EXECUTABLE_TYPES = {"scope", "process_requirement", "open_norm"}
ID_PATTERN = re.compile(r"^CS-[A-Z]{2}-\d{2}$")
OUTCOMES = set(conv.get("outcomes", {}).get("check", []))
company_params = conv.get("company_parameters", {}) or {}
interpretation_ids = set((conv.get("interpretations") or {}).keys())
config_sections = set((conv.get("config_model") or {}).keys())
run_inputs = set((conv.get("run_inputs") or {}).keys())
vocab = conv.get("vocabularies", {}) or {}

# Company parameters required by the graph (acceptance criterion 3)
GRAPH_PARAMETERS = {"max_password_age_days", "min_password_length", "max_failed_login_attempts",
                    "max_inactivity_timeout_minutes", "periodic_review_interval_days",
                    "restore_test_interval_days", "audit_trail_review_interval_days"}
for p in sorted(GRAPH_PARAMETERS - set(company_params)):
    error(f"company parameter {p} (graph) not declared in conventions.company_parameters")


def no_default(name, value, where):
    if not isinstance(value, str):
        error(f"{where}: parameter {name} must be a plain description string (got {type(value).__name__})")
        return
    if re.search(r"default\s*[:=]", value, flags=re.I):
        error(f"{where}: parameter {name} declares a default value")


for name, value in company_params.items():
    if not isinstance(value, dict) or set(value) != {"type", "origin", "ref"}:
        error(f"conventions.company_parameters.{name}: must be a mapping with exactly type, origin, ref")
        continue
    no_default(name, value["type"], "conventions.company_parameters")
    if not re.fullmatch(r"integer \d+\.\.\d+", value["type"]):
        error(f"conventions.company_parameters.{name}: type must be 'integer lo..hi' (bounded range)")
    if value["origin"] not in PARAM_ORIGINS:
        error(f"conventions.company_parameters.{name}: unknown origin {value['origin']}")
    if (name in AC3_PARAMETERS) != (value["origin"] == "acceptance_criterion_3"):
        error(f"conventions.company_parameters.{name}: origin {value['origin']} does not match acceptance criterion 3")
    if name in str(conv.get("config_model")):
        error(f"company parameter {name} also appears in config_model (must not come from the export)")

# Evaluation order: applies_if inputs validated exactly like E2 (review round 4, finding 1)
eo = str(conv.get("evaluation_order", ""))
if "same rules as E2" not in eo or "vocabulary membership" not in eo or "validated exactly once" not in eo:
    error("conventions.evaluation_order: E1 must validate condition inputs with the same rules as E2 "
          "(including vocabulary membership), and each input exactly once")
# Outputs: separate mandatory and recommendation findings (finding 8)
outs = conv.get("outputs") or {}
for k in ["findings_mandatory", "findings_recommendation"]:
    if k not in outs:
        error(f"conventions.outputs.{k} missing")
if "findings" in outs:
    error("conventions.outputs.findings must be split into findings_mandatory and findings_recommendation")

# Vocabulary consistency
for group in ["gmp_permissions", "admin_permissions", "read_only_permissions"]:
    extra = set(vocab.get(group, [])) - set(vocab.get("permissions", []))
    if extra:
        error(f"vocabularies.{group}: values not in permissions {extra}")
if set(vocab.get("gmp_permissions", [])) & set(vocab.get("admin_permissions", [])):
    error("vocabularies: gmp_permissions and admin_permissions overlap")
extra = set(vocab.get("owner_only_components", [])) - set(vocab.get("signature_components", []))
if extra or not vocab.get("owner_only_components"):
    error(f"vocabularies.owner_only_components: missing or values not in signature_components {extra}")

DEC_KEYS = {"question", "chosen", "date", "decided_by", "effect", "affects"}
for d, body in pending.items():
    if d not in PENDING_IDS:
        error(f"decisions: unknown id {d} (expected {PENDING_IDS})")
    if not isinstance(body, dict) or set(body) != DEC_KEYS:
        error(f"decisions.{d}: needs exactly {sorted(DEC_KEYS)}")
        continue
    if not str(body["chosen"]).strip():
        error(f"decisions.{d}: chosen is empty")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(body["date"])):
        error(f"decisions.{d}: date is not YYYY-MM-DD")
    if body["decided_by"] != "Steven":
        error(f"decisions.{d}: decided_by must be Steven (gate 2 is Steven's decision)")
    affects = body["affects"] if isinstance(body["affects"], list) else []
    named = set(CS_REF.findall(str(body["effect"])))
    for rid in sorted(set(affects) - named):
        error(f"decisions.{d}: {rid} is in affects but not named in effect")
    for rid in sorted(named - set(affects)):
        error(f"decisions.{d}: effect names {rid} but affects does not list it")
for d in PENDING_IDS:
    if d not in pending:
        error(f"decisions: {d} (gate 2) missing")

ids, decisions, cited, params_used = set(), {}, set(), set()
pending_used = set()
reqs = register.get("requirements", []) or []
for r in reqs:
    rid = r.get("id", "?")
    missing = REQUIRED - set(r)
    if missing:
        error(f"{rid}: fields missing {missing}")
    if not ID_PATTERN.match(str(rid)):
        error(f"{rid}: id does not match CS-XX-nn")
    if rid in ids:
        error(f"{rid}: duplicate id")
    ids.add(rid)
    typ = r.get("type")
    if typ not in TYPES:
        error(f"{rid}: unknown type {typ}")
    executable = r.get("executable")
    if not isinstance(executable, bool):
        error(f"{rid}: executable must be true or false")

    # source paragraphs
    para = str((r.get("source") or {}).get("paragraph", ""))
    items = [p.strip() for p in para.split(";") if p.strip()]
    if not items:
        error(f"{rid}: no source paragraph")
    for p in items:
        if p not in extract_set:
            error(f"{rid}: paragraph '{p}' is not in source/annex11_part11_extract.md")
        cited.add(p)

    # gate 2 decisions
    if "decision_pending" in r:
        error(f"{rid}: decision_pending must be replaced by gate_decisions after gate 2")
    dp = r.get("gate_decisions")
    if dp is not None:
        dps = dp if isinstance(dp, list) else [dp]
        for d in dps:
            if d not in pending:
                error(f"{rid}: gate_decisions {d} is not in conventions.decisions")
            pending_used.add(d)
    dp_list = (dp if isinstance(dp, list) else [dp]) if dp is not None else []
    for d in D_REF.findall(str(r.get("interpretation", "")) + str(r.get("implementation_note", "")) + str(r.get("rule", ""))):
        if d not in pending:
            error(f"{rid}: text refers to unknown decision {d}")
        elif d not in dp_list:
            error(f"{rid}: text refers to {d} but gate_decisions does not list it")

    # interpretation references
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
        if dec in decisions:
            error(f"{rid}: decision {dec} also used by {decisions[dec]}")
        decisions[dec] = rid
        if dec and f"`{dec}`" not in glossary:
            error(f"{rid}: decision {dec} is not in docs/glossary.md")
        rule = str(r.get("rule", ""))
        steps = [int(n) for n in re.findall(r"^\s*(\d+)\.", rule, flags=re.M)]
        if not steps or steps != list(range(1, len(steps) + 1)):
            error(f"{rid}: rule steps are not numbered 1..n ({steps})")
        if "E1-E" not in rule:
            error(f"{rid}: rule does not apply the common evaluation order (E1-E3)")
        for path in (r.get("inputs") or {}):
            top = path.split(".")[0]
            if top not in config_sections and top not in run_inputs:
                error(f"{rid}: input {path} is not in config_model or run_inputs")
        inputs = r.get("inputs") or {}
        for obj in ["users", "approved_access"]:
            m = re.search(r"\{([^}]*)\}", str(inputs.get(obj, "")))
            if m and "roles" in [f.strip() for f in m.group(1).split(",")] and "roles" not in inputs:
                error(f"{rid}: names {obj}[].roles but does not list the input roles (V7)")
        applies = r.get("applies_if")
        if applies:
            for cond in applies.split(" and "):
                m = re.match(r"^([a-z_.]+) (==|contains) ([a-z_]+)$", cond)
                if not m:
                    error(f"{rid}: applies_if condition '{cond}' is not 'path == value' or 'path contains value'")
                elif m.group(1) not in (r.get("inputs") or {}):
                    error(f"{rid}: applies_if input {m.group(1)} is not listed in inputs")
                else:
                    desc = str((r.get("inputs") or {}).get(m.group(1), ""))
                    value = m.group(3)
                    if m.group(2) == "contains":
                        vm = re.match(r"^list of values from vocabularies\.([a-z_]+)", desc)
                        if not vm or vm.group(1) not in vocab:
                            error(f"{rid}: applies_if 'contains' on {m.group(1)}, which is not a vocabulary list input")
                        elif value not in vocab[vm.group(1)]:
                            error(f"{rid}: applies_if value {value} is not in vocabularies.{vm.group(1)}")
                    elif desc.startswith("boolean"):
                        if value not in {"true", "false"}:
                            error(f"{rid}: applies_if compares boolean {m.group(1)} with {value}")
                    else:
                        allowed = [x.strip() for x in desc.split("(")[0].split("|")]
                        if value not in allowed:
                            error(f"{rid}: applies_if value {value} is not one of {allowed} for {m.group(1)}")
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
            params_used.add(name)
        form = r.get("form")
        if form is not None and form not in FORMS:
            error(f"{rid}: unknown form {form}")
        if typ == "open_norm_parameterised" and not params:
            error(f"{rid}: type {typ} needs at least one company parameter")
        if typ == "configuration_check" and params:
            error(f"{rid}: configuration_check with parameters should be open_norm_parameterised or interval")
        if "due_date" in (r.get("extra_outputs") or {}) and form != "interval":
            error(f"{rid}: has a due_date output but no form: interval")
        if form == "interval" and typ != "open_norm_parameterised":
            error(f"{rid}: form interval requires type open_norm_parameterised")
        if form == "interval":
            if "due_date" not in (r.get("extra_outputs") or {}):
                error(f"{rid}: interval requirement without extra_outputs.due_date")
            if "evaluation_date" not in (r.get("inputs") or {}):
                error(f"{rid}: interval requirement without evaluation_date input")
        sev = r.get("severity")
        if sev not in SEVERITIES:
            error(f"{rid}: executable requirement needs severity in {sorted(SEVERITIES)} (got {sev})")
        has_nc, has_rec = "non_compliant" in rule, "recommendation_not_met" in rule
        if sev == "mandatory" and has_rec:
            error(f"{rid}: severity mandatory but the rule gives recommendation_not_met")
        if sev == "recommendation" and (has_nc or not has_rec):
            error(f"{rid}: severity recommendation needs recommendation_not_met and no non_compliant in the rule")
        if sev == "mixed" and not (has_nc and has_rec):
            error(f"{rid}: severity mixed needs both non_compliant and recommendation_not_met in the rule")
        if sev == "mixed" and not ("findings_mandatory" in rule and "findings_recommendation" in rule):
            error(f"{rid}: severity mixed must assign findings_mandatory and findings_recommendation in the rule")
        for o in re.findall(r"->\s*([a-z_]+)", rule):
            if o not in OUTCOMES and o not in {"non_compliant", "compliant"}:
                # arrows also introduce short explanations; only flag outcome-like words
                if o.endswith("_input") or o.startswith("not_") or o.endswith("_missing"):
                    error(f"{rid}: rule uses unknown outcome {o}")
    else:
        if not r.get("implementation_note"):
            error(f"{rid}: non-executable requirement without implementation_note")
        for f in ["decision", "rule", "parameters", "severity"]:
            if f in r:
                error(f"{rid}: non-executable requirement has '{f}'")

for d, body in pending.items():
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
# CS-PW-02 (Steven, 2026-12-17, review round 4 finding 2): the periodic-check route covers every expiry setting that is not
# within the maximum. Guard against a regression to the literal reading (route only for "never expires").
pw02 = next((r for r in reqs if r.get("id") == "CS-PW-02"), None)
if pw02:
    rule = str(pw02.get("rule", ""))
    if "password_max_age_days > max_password_age_days" not in rule or not re.search(
            r"Otherwise \(password_max_age_days == null, or password_max_age_days > max_password_age_days\)", rule):
        error("CS-PW-02: the periodic-check route must cover both 'never expires' and an expiry longer than the maximum")
    if re.search(r"password_max_age_days > max_password_age_days[^\n]*-> *non_compliant", rule) or \
            re.search(r"otherwise non_compliant with findings = \[\"security\.password_max_age_days\"\]", rule):
        error("CS-PW-02: an expiry longer than the maximum must not be non_compliant without checking the credential review")
    if "whatever the expiry setting" not in str((pending.get("D6a") or {}).get("effect", "")):
        error("decisions.D6a.effect must record that the periodic check satisfies 11.300(b) whatever the expiry setting")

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
    m = re.search(r"\b(one|two|three|four|five|six|seven|eight|nine|ten)\b such requirements", str(fbody.get("description", "")))
    if m:
        error(f"conventions.forms.{fname}: description must not hard-code a count ('{m.group(0)}')")
v8 = re.search(r"V8\.(.*?)(?=\n    V\d+\.|\Z)", str(conv.get("validation", "")), flags=re.S)
if not v8 or not re.search(r"present with value null is treated as absent\s*->\s*parameter_missing", v8.group(1)):
    error("conventions.validation V8 must state that a parameter present with value null is treated as absent -> parameter_missing "
          "(Steven, 2026-12-17)")
if "evaluation_call" not in conv:
    error("conventions.evaluation_call missing (where evaluation_date and company parameters come from)")

not_mandatory = {r["id"] for r in reqs if r.get("severity") in {"recommendation", "mixed"}}
if isinstance(pending.get("D2"), dict) and set(pending["D2"].get("affects") or []) != not_mandatory:
    error(f"D2 (recommendation) affects {sorted(pending['D2'].get('affects') or [])} but severity recommendation/mixed is on {sorted(not_mandatory)}")
for d in sorted(set(pending) - pending_used):
    error(f"decision {d} is not referenced by any requirement (gate_decisions)")
for p in sorted(set(company_params) - params_used):
    error(f"company parameter {p} is declared but not used by any requirement")
uncited = [p for p in IN_SCOPE if p in extract_set and p not in cited]
if uncited:
    error(f"extract paragraphs not cited by any requirement: {uncited}")
collision = ids & {r["id"] for r in branch1.get("requirements", [])}
if collision:
    error(f"ids collide with branch 1: {collision}")

n_exec = sum(1 for r in reqs if r.get("executable"))
print(f"Extract: {len(extract_ids)} paragraphs (scope {len(IN_SCOPE)}). Requirements: {len(ids)}, "
      f"of which executable: {n_exec}, not executable: {len(ids) - n_exec}. "
      f"Company parameters: {len(company_params)}. Interpretations (cross-cutting): {len(interpretation_ids)}. "
      f"Gate 2 decisions: {len(pending)}, referenced by {sum(1 for r in reqs if r.get('gate_decisions'))} requirements. "
      f"Severity: {sum(1 for r in reqs if r.get('severity') == 'mandatory')} mandatory, "
      f"{sum(1 for r in reqs if r.get('severity') == 'recommendation')} recommendation, "
      f"{sum(1 for r in reqs if r.get('severity') == 'mixed')} mixed.")
if errors:
    print(f"FAIL — {len(errors)} error(s):")
    for e in errors:
        print("  -", e)
    sys.exit(1)
print("PASS")
