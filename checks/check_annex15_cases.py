"""Branch 3, node N4 check: coverage and form of tests/annex15_cases.yaml (register/annex15.yaml).

Checks (each failure printed; exit 1 if any):
  A. Reproducible: running tests/generate_annex15_cases.py gives exactly the case file (skippable for mutation tests).
  B. Form: unique ids, existing executable requirement, decision equal to the register's, at least 3 cases each.
  C. Inputs: an evaluation call (conventions.evaluation_call): export = base fixture + RFC 6902 patch that applies,
     optional evaluation_date, company_parameters with only register parameter names.
  D. Expected: exactly outcome, findings_mandatory, findings_recommendation and the requirement's extra_outputs
     (due_dates, calculated_limits, evaluated_results), every key known to conventions.outputs; outcome in
     conventions.outcomes.check and reachable for the requirement (severity, not_applicable in the rule, parameters);
     findings sorted, unique, non-empty exactly as conventions.outputs / severity say, each with the number of
     "/"-separated parts the rule's finding format names (A15-CM-02: suffix /no_limit, /exceeds or /loq);
     extra outputs in their stated form (objects with exactly the named keys, sorted by id, ISO dates, R3 decimal
     strings, limit_source in the vocabulary), present on the stated outcomes and the empty list otherwise; for
     interval requirements: due_dates ids are unique and the findings are exactly the ids with evaluation_date > due_date.
  E. Coverage, derived from the register: every numbered rule step; every listed input and every named field (nested
     lists included) has an invalid_input case; V4 (covers), V6 (every key the requirement names; stages, impacts,
     the limit triple), V10 (every reference field whose referenced list is listed; for references by object_type
     also the types whose list is NOT listed: valid), V11 (every named decimal), V12 (every named (event) date, plus
     equality with evaluation_date), V13 (every constraint whose fields are all named, parsed against the
     export_model text), V15, V16, V17 (initial cycle only, D29; not checked when the flags are not named), integer
     lower bounds (at and one below), "or null" fields valid when null; parameters (missing, null, null after an
     invalid input, below/above range, wrong type, both range ends, below/at/above the limit; mapping parameters also
     needed key missing / null, empty key, invalid unneeded key, E3 invalid-before-missing); E1-E2-then-not_applicable
     before E3; interval form (IC-06 bases, not_applicable, overflow and its maximum, E3 before overflow);
     evaluation_date not listed -> ignored; V1 cases; every gate decision on every requirement it affects
     (tag d<n>:...), D32 current behaviour tagged d32:current; extra items named below; boundary cases (at and above);
     every reachable outcome occurs.
  F. Tag consistency: a tag that claims an invalid_input / not_applicable / parameter_missing / compliant path must
     match the expected outcome; unknown tags are errors.

Usage: python checks/check_annex15_cases.py [--cases FILE] [--skip-reproducibility]
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from annex15_case_inputs import BASE_REF, apply_patch, base_export  # noqa: E402

INV, NA, PM, C, NC, RNM = ("invalid_input", "not_applicable", "parameter_missing", "compliant", "non_compliant",
                           "recommendation_not_met")
EXTRA_ON = {"due_dates": (C, NC), "calculated_limits": (C, RNM, NC), "evaluated_results": (C, RNM, NC)}
EXTRA_KEYS = {"due_dates": ("id", ["id", "due_date"]), "calculated_limits": ("limit_id", ["limit_id", "maco_mg", "limit_ug_per_cm2"]),
              "evaluated_results": ("result_id", ["result_id", "sample_limit", "corrected", "limit_source"])}
R3 = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]*[1-9])?$")

# V13 constraints: id -> (field paths). Cross-checked against the export_model text in v13_constraints().
V13 = {
    "stages.start_le_end": ["items[].stages[].execution_start_date", "items[].stages[].execution_end_date"],
    "stages.end_only_if_start": ["items[].stages[].execution_start_date", "items[].stages[].execution_end_date"],
    "stages.end_le_report": ["items[].stages[].execution_end_date", "items[].stages[].report_approved_date"],
    "stages.report_only_if_end": ["items[].stages[].execution_end_date", "items[].stages[].report_approved_date"],
    "stages.cycle_type_consistent": ["items[].stages[].cycle_id", "items[].stages[].cycle_type"],
    "calibrations.on_le_until": ["instruments[].calibrations[].calibrated_on", "instruments[].calibrations[].valid_until"],
    "deviations.stage_only_if_item": ["deviations[].stage_id", "deviations[].object_type"],
    "deviations.closed_date_iff_closed": ["deviations[].closed_date", "deviations[].status"],
    "batches.manufactured_le_released": ["batches[].manufactured_on", "batches[].released_on"],
    "impacts.concurrent_only_if_process": ["changes[].impacts[].concurrent_validation_approved_date",
                                           "changes[].impacts[].object_type"],
    "products.pde_iff_pde": ["products[].pde_mg_per_day", "products[].hbel_basis"],
    "events.ended_by_iff_minutes": ["cleaning_events[].clean_hold_ended_by", "cleaning_events[].clean_hold_minutes"],
    "limits.next_differs": ["cleaning_limits[].next_product", "cleaning_limits[].previous_product"],
    "results.rinse_iff_rinse": ["residue_results[].rinse_volume_ml", "residue_results[].sample_type"],
    "results.measured_iff_not_below": ["residue_results[].measured", "residue_results[].below_loq"],
    "results.loq_le_measured": ["residue_results[].loq", "residue_results[].measured", "residue_results[].below_loq"],
}
# Field whose description in export_model carries the constraint phrase (the second field of the pair, or the field
# the phrase is written on).
V13_OWNER = {
    "stages.start_le_end": "items[].stages[].execution_end_date", "stages.end_only_if_start": "items[].stages[].execution_end_date",
    "stages.end_le_report": "items[].stages[].report_approved_date",
    "stages.report_only_if_end": "items[].stages[].report_approved_date",
    "stages.cycle_type_consistent": "items[].stages[].cycle_id",
    "calibrations.on_le_until": "instruments[].calibrations[].valid_until",
    "deviations.stage_only_if_item": "deviations[].stage_id", "deviations.closed_date_iff_closed": "deviations[].closed_date",
    "batches.manufactured_le_released": "batches[].released_on",
    "impacts.concurrent_only_if_process": "changes[].impacts[].concurrent_validation_approved_date",
    "products.pde_iff_pde": "products[].pde_mg_per_day", "events.ended_by_iff_minutes": "cleaning_events[].clean_hold_ended_by",
    "limits.next_differs": "cleaning_limits[].next_product", "results.rinse_iff_rinse": "residue_results[].rinse_volume_ml",
    "results.measured_iff_not_below": "residue_results[].measured", "results.loq_le_measured": "residue_results[].measured",
}
V13_PHRASES = ["(order", "not null exactly when", "not null only if", "differs from", "same cycle_type"]

# Behaviours the register states for one requirement (gate decisions and prose), beyond what is derived generically.
EXTRA_REQUIRED = {
    "A15-QS-01": ["d1:combined", "d1:conditional_release", "d20:partial_cycle", "d20:order_within_cycle",
                  "d20:initial_complete", "d20:cycle_scope", "d20:superseded_ignored", "d32:current",
                  "v16:superseded_old_cycle_ok", "v13:cycle_type_scoped_ok", "extra:one_finding_per_stage",
                  "v4:empty_list_ok"],
    "A15-QS-02": ["extra:superseded_included", "v13:not_all_named"],
    "A15-QS-03": ["d4:critical_closed_required", "d4:major_minor_justified"],
    "A15-QS-04": ["d2:pq_not_required", "d20:initial_cycle_only", "d20:superseded_ignored", "d21:pv_level",
                  "d21:pq_by_first_commercial_release", "d21:concurrent_excluded", "d21:before_gmp_use_excluded",
                  "d21:first_commercial_release_null", "d29:requalification_combined_ok", "d29:superseded_ok",
                  "v17:flags_ok", "d30:ppq_after_report_counts", "d30:concurrent_before_report_excluded",
                  "d30:release_on_report_day_counts", "d30:report_null", "ic07:conditional_release_not_qualifying",
                  "extra:one_finding_per_item"],
    "A15-QS-05": ["d3:major_open_ok", "d19:recommendation"],
    "A15-QS-06": ["d10:impact_assessed_ok", "d10:first_after_end", "d10:after_first_after_end_ignored",
                  "d10:at_start_excluded", "d10:during_execution", "d19:recommendation"],
    "A15-RQ-01": ["d5:last_requalification_base", "extra:class_exact", "d33:unneeded_null_ignored",
                  "d33:needed_null_missing", "d33:unneeded_non_integer_invalid"],
    "A15-PV-01": ["d8:concurrent_before_manufacture"],
    "A15-PV-03": ["d34:mandatory"],
    "A15-PV-02": ["d2:pq_not_required", "d21:pv_level", "d20:initial_cycle_only", "ic07:conditional_release_not_qualifying",
                  "extra:per_process"],
    "A15-OV-01": ["d9:mixed", "d19:mixed"],
    "A15-OV-02": ["d9:review_from_last"],
    "A15-CL-01": ["d25:verified_accepted", "d25:item_scope", "d18:validation_run_excluded"],
    "A15-CL-02": ["d11:not_established_finding", "d18:validation_run_excluded"],
    "A15-CL-03": ["d11:not_established_finding", "d18:validation_run_excluded", "d24:reclean_ok", "d24:use_after_expiry"],
    "A15-CL-04": ["d11:not_established_finding", "d18:validation_run_excluded"],
    "A15-CL-06": ["d19:recommendation"],
    "A15-CM-01": ["d12:company_method", "d14:boundary_at", "d14:boundary_above", "d14:rounded_not_exact",
                  "d17:inactivation_recorded_ok", "d17:inactivation_without_recorded", "d26:no_recorded_finding",
                  "d27:products_table", "extra:r2_examples", "extra:r3_large", "extra:r3_small", "extra:no_pde_limits",
                  "v6:triple_not_named_ok", "rounding:f1_below", "rounding:f1_above", "rounding:f2_below",
                  "rounding:f2_above"],
    "A15-CM-02": ["d12:company_method", "d13:recovery_cap", "d14:double_rounding", "d14:boundary_at",
                  "d14:boundary_above", "d17:no_limit_finding", "d17:recorded_applied", "d26:calculated_applied",
                  "d27:products_table", "d28:loq_suffix", "d28:both_suffixes", "d28:below_loq_only_loq", "d28:loq_at",
                  "extra:area_exceeds_shared", "extra:area_equal_ok", "extra:rinse_f5", "extra:f3_calculated_stricter",
                  "extra:f3_recorded_stricter", "precedence:e2_before_na", "rounding:f4_below", "rounding:f4_above",
                  "rounding:f5_below", "rounding:f5_above"],
    "A15-CM-03": ["d16:pairwise", "d27:products_table"],
    "A15-CC-01": ["d6:every_change", "d7:per_impact"],
    "A15-CC-02": ["d6:every_change"],
    "A15-CC-03": ["d23:concurrent_revalidation", "d7:per_impact"],
    "A15-CC-04": ["d25:verified_accepted", "d18:validation_run_excluded", "d7:per_impact"],
    "A15-CC-08": ["d21:anchor_released_on", "d21:unreleased_ppq_skipped", "d22:before_first_batch",
                  "d31:same_change_only", "d7:per_impact"],
    "A15-CC-09": ["d6:procedure_changes_only", "d35:process_change_marked_procedure"],
}
BOUNDARY_EXEMPT = {"A15-QS-05", "A15-CM-03", "A15-RQ-01", "A15-OV-02", "A15-CL-05", "A15-CM-01"}  # no date/number
# comparison of their own (QS-05, CM-03), or covered by limit:* / d14:* tags
GLOBAL_REQUIRED = ["call:export_evaluation_date_ignored", "call:export_company_parameters_ignored",
                   "call:params_absent_not_needed"]

OK_SUFFIX = ("_ok",)
C_TAGS = {"d33:unneeded_null_ignored", "boundary:at", "boundary:below", "d14:boundary_at", "d28:loq_at", "v17:not_checked", "v17:flags_ok",
          "v16:superseded_old_cycle_ok", "v13:cycle_type_scoped_ok", "v13:equal_ok", "v13:not_all_named"}


def parse_fields(spec: str):
    spec = spec.strip()
    if not spec.startswith("list of {"):
        return None
    body = spec[len("list of {"):-1]
    out, depth, cur = {}, 0, ""
    for ch in body + ",":
        if ch == "," and depth == 0:
            part = cur.strip()
            if ":" in part:
                name, rest = part.split(":", 1)
                out[name.strip()] = parse_fields(rest.strip())
            elif part:
                out[part] = None
            cur = ""
            continue
        depth += ch == "{"
        depth -= ch == "}"
        cur += ch
    return out


def model_fields(conv) -> dict[str, str]:
    """export_model -> {'items[].stages[].covers': description, ...}"""
    out = {}

    def walk(prefix, tmpl):
        for k, v in tmpl.items():
            if isinstance(v, list):
                walk(f"{prefix}[].{k}" if prefix else k, v[0])
            else:
                out[f"{prefix}[].{k}"] = str(v)
    for sec, lst in conv["export_model"].items():
        walk(sec, lst[0])
    return out


def named(r) -> set[str]:
    out = set()
    for inp, spec in r["inputs"].items():
        out.add(inp)
        for f, sub in (parse_fields(spec) or {}).items():
            out.add(f"{inp}[].{f}")
            for sf in sub or {}:
                out.add(f"{inp}[].{f}[].{sf}")
    return out


def v13_constraints(conv, errors) -> None:
    mf = model_fields(conv)
    owners = Counter(V13_OWNER.values())
    for path, desc in mf.items():
        n = sum(desc.count(p) for p in V13_PHRASES)
        if n != owners.get(path, 0):
            errors.append(f"E: V13 table out of date: {path} carries {n} constraint phrase(s), table has {owners.get(path, 0)}")
    for cid, fields in V13.items():
        for f in fields:
            if f not in mf:
                errors.append(f"E: V13 {cid}: unknown field {f}")


def v6_keys(conv) -> dict[str, str]:
    txt = conv["validation"].split("V6.")[1].split("V7.")[0]
    return {m.group(1): m.group(2) for m in re.finditer(r"(\w+)\[\]\.(\w+)", txt)
            if m.group(1) not in ("stages", "cleaning_limits") or m.group(2) == "limit_id"}


def required_tags(rid, r, conv, params_spec) -> set[str]:
    req = set()
    for n in re.findall(r"^\s*(\d+)\.", r["rule"], re.M):
        req.add(f"step:{n}")
    np = named(r)
    mf = model_fields(conv)
    inputs = r["inputs"]
    for inp, spec in inputs.items():
        req.add(f"invalid:{inp}")
        for f, sub in (parse_fields(spec) or {}).items():
            req.add(f"invalid:{inp}[].{f}")
            for sf in sub or {}:
                req.add(f"invalid:{inp}[].{f}[].{sf}")
    # V6
    for lst, key in v6_keys(conv).items():
        if f"{lst}[].{key}" in np:
            req.add(f"v6:{lst}")
    if "items[].stages[].stage_id" in np:
        req.add("v6:items[].stages")
    if {"changes[].impacts[].object_type", "changes[].impacts[].object_id"} <= np:
        req.add("v6:changes[].impacts")
    if {"cleaning_limits[].train_id", "cleaning_limits[].previous_product", "cleaning_limits[].next_product"} <= np:
        req.add("v6:cleaning_limits:triple")
    # V10, V11, V12, bounds, null
    types = conv["vocabularies"]["object_types"]
    type_list = {"item": "items", "process": "processes", "cleaning_procedure": "cleaning_procedures"}
    keyf = v6_keys(conv)
    for path in sorted(np):
        desc = mf.get(path)
        if desc is None:
            continue
        m = re.search(r"must exist in (\w+)\[\]\.(\w+)", desc)
        if m and m.group(1) in inputs and f"{m.group(1)}[].{m.group(2)}" in np:
            req.add(f"v10:{path}")
        if "must exist in the list named by object_type" in desc:
            for t in types:
                lst = type_list[t]
                if lst in inputs and f"{lst}[].{keyf[lst]}" in np:
                    req.add(f"v10:{path}:{t}")
                else:
                    req.add(f"v10u:{path}:{t}")
        if "stage of that item" in desc and "items[].stages[].stage_id" in np:
            req.add(f"v10:{path}")
        if re.search(r"product ids?\b", desc) and "products" in inputs and "products[].product_id" in np \
                and not path.startswith("products[]"):
            req.add(f"v10:{path}")
        if desc.startswith("decimal"):
            req.add(f"v11:{path}")
        if "(event)" in desc and "evaluation_date" in inputs:
            req.add(f"v12:{path}")
            req.add("v12:at")
        bm = re.match(r"integer >= (\d+)", desc)
        if bm:
            req |= {f"bound:{path}:min_ok", f"bound:{path}:min_bad"}
        if "or null" in desc:
            req.add(f"null_allowed:{path}")
    for cid, fields in V13.items():
        if set(fields) <= np:
            req.add(f"v13:{cid}")
    if "items[].stages[].covers" in np:
        req |= {"v4:items[].stages[].covers", "v15:covers_contiguous"}
    if {"items[].stages[].cycle_id", "items[].stages[].cycle_type", "items[].stages[].superseded"} <= np:
        req.add("v16:one_initial_cycle")
    v17 = {"items[].pq_required", "items[].pq_with_process_validation", "items[].stages[].cycle_type",
           "items[].stages[].superseded", "items[].stages[].covers"}
    if v17 <= np:
        req |= {"v17:initial_cycle", "d29:post_change_combined_ok"}
    elif "items[].stages[].covers" in np:
        req.add("v17:not_checked")
    # parameters
    params = list(r.get("parameters", {}))
    for p in params:
        if p not in params_spec:
            raise ValueError(f"{rid}: unknown parameter {p}")
        req |= {f"param:{p}:{k}" for k in ("missing", "null", "null_after_e2", "below_min", "above_max",
                                           "wrong_type", "min", "max")}
        req |= {f"limit:{p}:{k}" for k in ("below", "at", "above")}
        if params_spec[p]["type"].startswith("mapping"):
            req |= {f"param:{p}:{k}" for k in ("key_missing", "key_null", "key_empty", "unneeded_invalid",
                                               "unneeded_null")}
            req.add("e3:invalid_before_missing")
    if params:
        req.add("e2:before_e3")
        if re.search(r"^\s*1\. E1-E2\.", r["rule"], re.M) and re.search(r"^\s*2\..*not_applicable", r["rule"], re.M):
            req.add("precedence:na_before_e3")
    if r.get("form") == "interval":
        req |= {"ic06:not_applicable", "ic06:base_start", "ic06:base_last", "ic06:base_before_start", "ic06:at_start",
                "overflow:invalid", "overflow:max_ok", "precedence:e3_before_overflow"}
    if "evaluation_date" in inputs:
        req.add("invalid:evaluation_date")
    else:
        req.add("eval:not_listed")
    req |= {"v1:unlisted_ignored", "v1:unnamed_field_ignored"}
    # gate decisions: every decision on every executable requirement it affects
    for did, d in conv["decisions"].items():
        if rid in d.get("affects", []):
            req.add(f"decision:{did}")
    if rid not in BOUNDARY_EXEMPT:
        req |= {"boundary:at", "boundary:above"}
    req |= set(EXTRA_REQUIRED.get(rid, []))
    return req


def decision_satisfied(tag_set: set[str], did: str) -> bool:
    n = did[1:]
    if did == "D32":
        return "d32:current" in tag_set
    if did == "D15":
        return any(t.startswith("d15:") for t in tag_set)
    return any(t.startswith(f"d{n}:") for t in tag_set)


def reachable_outcomes(r: dict) -> set[str]:
    out = {C, INV}
    if r["severity"] in ("mandatory", "mixed"):
        out.add(NC)
    if r["severity"] in ("recommendation", "mixed"):
        out.add(RNM)
    if "not_applicable" in r["rule"]:
        out.add(NA)
    if r.get("parameters"):
        out.add(PM)
    return out


def finding_parts(r: dict) -> int:
    m = re.search(r'"([a-z_]+(?:/[a-z_]+)*)"', r["rule"])
    return m.group(1).count("/") + 1 if m else 1


def tag_outcome_ok(tag: str, outcome: str) -> str | None:
    is_ok = tag.endswith(OK_SUFFIX)
    must_inv = (tag.startswith(("invalid:", "v10:", "v15:", "d15:")) or
                (tag.startswith(("v6:", "v4:", "v11:", "v13:", "v16:", "v17:")) and not is_ok and tag not in C_TAGS)
                or (tag.startswith("v12:") and tag not in ("v12:at", "v12:not_event_ok"))
                or re.match(r"bound:.*:min_bad$", tag)
                or re.match(r"param:.*:(below_min|above_max|wrong_type|key_empty|unneeded_invalid|null_after_e2)$", tag)
                or tag in {"overflow:invalid", "e2:before_e3", "e3:invalid_before_missing", "precedence:e2_before_na",
                           "extra:area_exceeds_shared", "extra:out_of_scope_element_validated"})
    if must_inv:
        return None if outcome == INV else f"tag {tag} needs invalid_input"
    if re.match(r"param:.*:unneeded_null$", tag) or tag.startswith("rounding:"):
        return None if outcome == C else f"tag {tag} needs compliant"
    if tag == "d33:unneeded_non_integer_invalid":
        return None if outcome == INV else f"tag {tag} needs invalid_input"
    if tag in {"precedence:na_before_e3", "ic06:not_applicable"}:
        return None if outcome == NA else f"tag {tag} needs not_applicable"
    if re.match(r"param:.*:(missing|null|key_missing|key_null)$", tag) or tag in {"precedence:e3_before_overflow",
                                                                                 "d33:needed_null_missing"}:
        return None if outcome == PM else f"tag {tag} needs parameter_missing"
    if tag in C_TAGS or tag.startswith(("v1:", "v10u:", "eval:")) or tag == "call:params_absent_not_needed":
        return None if outcome == C else f"tag {tag} needs compliant"
    if is_ok:   # a valid input: any rule-step outcome
        return None if outcome not in (INV, PM) else f"tag {tag} needs a valid input"
    if tag in {"d34:mandatory", "d35:process_change_marked_procedure"}:
        return None if outcome == NC else f"tag {tag} needs non_compliant"
    if tag in {"boundary:above", "d14:boundary_above"}:
        return None if outcome in (NC, RNM) else f"tag {tag} needs a finding"
    if (tag.startswith(("null_allowed:", "limit:", "d32:", "step:", "v5:", "v4:")) or tag in {"v12:at", "overflow:max_ok"}
            or re.match(r"param:.*:(min|max)$", tag) or re.match(r"bound:.*:min_ok$", tag)):
        if tag.startswith("step:") or tag.startswith("v4:"):
            return None
        return None if outcome not in (INV, PM) else f"tag {tag} needs a rule-step outcome"
    return None


def is_date(v) -> bool:
    if not isinstance(v, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return False
    try:
        dt.date.fromisoformat(v)
    except ValueError:
        return False
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=str(ROOT / "tests/annex15_cases.yaml"))
    ap.add_argument("--register", default=str(ROOT / "register/annex15.yaml"))
    ap.add_argument("--skip-reproducibility", action="store_true")
    args = ap.parse_args()
    errors: list[str] = []
    reg = yaml.safe_load(Path(args.register).read_text(encoding="utf-8"))
    conv = reg["conventions"]
    reqs = {r["id"]: r for r in reg["requirements"]}
    executable = {k: r for k, r in reqs.items() if r["executable"]}
    params_spec = conv["company_parameters"]
    outcomes_all = set(conv["outcomes"]["check"])
    output_keys = set(conv["outputs"])
    sources = set(conv["vocabularies"]["limit_sources"])
    text = Path(args.cases).read_text(encoding="utf-8")
    cases = yaml.safe_load(text)["cases"]
    v13_constraints(conv, errors)

    # A. reproducibility
    if not args.skip_reproducibility:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "cases.yaml"
            res = subprocess.run([sys.executable, str(ROOT / "tests/generate_annex15_cases.py"), "--out", str(out)],
                                 capture_output=True, text=True)
            if res.returncode != 0:
                errors.append(f"A: generator failed: {res.stderr.strip()[-500:]}")
            elif out.read_text(encoding="utf-8") != text:
                errors.append("A: case file differs from the generator output (regenerate, never edit by hand)")

    base = base_export()
    for i, n in Counter(c.get("id") for c in cases).items():
        if n > 1:
            errors.append(f"B: duplicate case id {i}")
    tags_by_req: dict[str, set[str]] = defaultdict(set)
    outcomes_by_req: dict[str, set[str]] = defaultdict(set)
    count = Counter()
    all_tags: set[str] = set()
    allowed = {rid: required_tags(rid, r, conv, params_spec) for rid, r in executable.items()}
    d32 = []

    for c in cases:
        cid = c.get("id", "?")
        if set(c) != {"id", "requirement", "decision", "description", "covers", "inputs", "expected"}:
            errors.append(f"B: {cid}: keys {sorted(c)}")
            continue
        rid = c["requirement"]
        r = executable.get(rid)
        if r is None:
            errors.append(f"B: {cid}: {rid} is not an executable requirement of the register")
            continue
        count[rid] += 1
        if not re.fullmatch(re.escape(rid) + r"-\d{3,4}", cid):
            errors.append(f"B: {cid}: id does not match requirement")
        if c["decision"] != r["decision"]:
            errors.append(f"B: {cid}: decision {c['decision']} is not {r['decision']}")
        # C. inputs
        inp = c["inputs"]
        if not set(inp) <= {"export", "evaluation_date", "company_parameters"} or "export" not in inp \
                or "company_parameters" not in inp:
            errors.append(f"C: {cid}: inputs keys {sorted(inp)}")
        else:
            if inp["export"].get("base") != BASE_REF or set(inp["export"]) != {"base", "patch"}:
                errors.append(f"C: {cid}: export must be {{base: {BASE_REF}, patch: [...]}}")
            else:
                try:
                    apply_patch(base, inp["export"]["patch"])
                except Exception as e:  # noqa: BLE001
                    errors.append(f"C: {cid}: patch does not apply: {e!r}")
            cp = inp["company_parameters"]
            if not isinstance(cp, dict) or not set(cp) <= set(params_spec):
                errors.append(f"C: {cid}: company_parameters must be a mapping of register parameters")
        # D. expected
        exp = c["expected"]
        defined = {"outcome", "findings_mandatory", "findings_recommendation"} | set(r.get("extra_outputs", {}))
        for k in exp:
            if k not in output_keys:
                errors.append(f"D: {cid}: expected key {k!r} is not in conventions.outputs")
            elif k not in defined:
                errors.append(f"D: {cid}: expected key {k!r} is not an output of {rid}")
        for k in defined - set(exp):
            errors.append(f"D: {cid}: expected output {k!r} missing")
        o = exp.get("outcome")
        if o not in outcomes_all:
            errors.append(f"D: {cid}: outcome {o!r} not in conventions.outcomes.check")
            continue
        if o not in reachable_outcomes(r):
            errors.append(f"D: {cid}: outcome {o} not reachable for {rid}")
        outcomes_by_req[rid].add(o)
        fm, fr = exp.get("findings_mandatory"), exp.get("findings_recommendation")
        for name, lst in (("findings_mandatory", fm), ("findings_recommendation", fr)):
            if not isinstance(lst, list) or not all(isinstance(x, str) for x in lst):
                errors.append(f"D: {cid}: {name} must be a list of strings")
                continue
            if lst != sorted(set(lst)):
                errors.append(f"D: {cid}: {name} not sorted by code point / not unique")
            for x in lst:
                if x.count("/") + 1 != finding_parts(r):
                    errors.append(f"D: {cid}: finding {x!r} does not have {finding_parts(r)} part(s)")
                if rid == "A15-CM-02" and not x.endswith(("/no_limit", "/exceeds", "/loq")):
                    errors.append(f"D: {cid}: finding {x!r} without a register suffix")
        if isinstance(fm, list) and isinstance(fr, list):
            if bool(fm) != (o == NC):
                errors.append(f"D: {cid}: findings_mandatory must be non-empty exactly when non_compliant")
            if o == RNM and not fr:
                errors.append(f"D: {cid}: recommendation_not_met without recommendation finding")
            if fr and not (o == RNM or (o == NC and r["severity"] == "mixed")):
                errors.append(f"D: {cid}: findings_recommendation non-empty on {o}")
            if r["severity"] == "mandatory" and fr:
                errors.append(f"D: {cid}: mandatory requirement with recommendation findings")
            if r["severity"] == "recommendation" and fm:
                errors.append(f"D: {cid}: recommendation requirement with mandatory findings")
        for k in r.get("extra_outputs", {}):
            v = exp.get(k)
            if not isinstance(v, list):
                errors.append(f"D: {cid}: {k} must be a list")
                continue
            if o not in EXTRA_ON[k] and v:
                errors.append(f"D: {cid}: {k} must be the empty list on {o}")
            idk, keys = EXTRA_KEYS[k]
            ids = []
            for e in v:
                if not isinstance(e, dict) or list(e) != keys:
                    errors.append(f"D: {cid}: {k} element {e!r} must have exactly the keys {keys}")
                    continue
                ids.append(e[idk])
                if k == "due_dates" and not is_date(e["due_date"]):
                    errors.append(f"D: {cid}: due_date {e['due_date']!r} is not an ISO date")
                for dk in keys[1:]:
                    if k != "due_dates" and dk != "limit_source" and not (isinstance(e[dk], str) and R3.match(e[dk])):
                        errors.append(f"D: {cid}: {k}.{dk} {e[dk]!r} is not an R3 decimal string")
                if k == "evaluated_results" and e["limit_source"] not in sources:
                    errors.append(f"D: {cid}: limit_source {e['limit_source']!r} not in vocabulary")
            if ids != sorted(set(ids)):
                errors.append(f"D: {cid}: {k} not sorted by id / ids not unique")
            if k == "due_dates" and o in (C, NC) and isinstance(fm, list):
                ev = inp.get("evaluation_date")
                late = sorted(e["id"] for e in v if isinstance(e, dict) and is_date(e.get("due_date"))
                              and isinstance(ev, str) and ev > e["due_date"])
                if late != fm:
                    errors.append(f"D: {cid}: findings {fm} are not the ids with evaluation_date > due_date {late}")
            if k == "evaluated_results" and isinstance(fr, list):
                for x in fr:
                    if x.endswith("/no_limit") and x.rsplit("/", 1)[0] in ids:
                        errors.append(f"D: {cid}: {x} but the result has an evaluated limit")
        # F. tags
        cov = c["covers"]
        if not isinstance(cov, list) or cov != sorted(set(cov)):
            errors.append(f"F: {cid}: covers must be a sorted unique list")
            continue
        for t in cov:
            all_tags.add(t)
            known = (t in allowed[rid] or t in GLOBAL_REQUIRED or t.startswith(("extra:", "boundary:", "rounding:"))
                     or re.match(r"d\d+:", t) or t.endswith("_ok") or t.startswith("v12:")
                     or t in {"v13:not_all_named", "v17:not_checked", "v6:stage_id_scoped_ok"})
            if not known:
                errors.append(f"F: {cid}: unknown tag {t!r} for {rid}")
            msg = tag_outcome_ok(t, o)
            if msg:
                errors.append(f"F: {cid}: {msg}, expected {o}")
        if "d32:current" in cov:
            d32.append(cid)
        tags_by_req[rid] |= set(cov)

    # E. coverage
    for rid, r in executable.items():
        if count[rid] < 3:
            errors.append(f"E: {rid}: only {count[rid]} cases")
        have = tags_by_req[rid]
        for t in sorted(allowed[rid]):
            if t.startswith("decision:"):
                if not decision_satisfied(have, t.split(":")[1]):
                    errors.append(f"E: {rid}: no case tagged for gate decision {t.split(':')[1]}")
            elif t not in have:
                errors.append(f"E: {rid}: not covered: {t}")
        for o in sorted(reachable_outcomes(r) - outcomes_by_req[rid]):
            errors.append(f"E: {rid}: reachable outcome {o} has no case")
    for t in GLOBAL_REQUIRED:
        if t not in all_tags:
            errors.append(f"E: not covered anywhere: {t}")

    print(f"{len(cases)} cases, {len(executable)} executable requirements")
    print("per requirement: " + ", ".join(f"{rid} {count[rid]}" for rid in executable))
    print("required coverage items: " + str(sum(len(v) for v in allowed.values()) + len(GLOBAL_REQUIRED)))
    print(f"cases tagged d32:current (open decision D32, current behaviour C): {len(d32)}")
    if errors:
        print(f"FAIL - {len(errors)} error(s):")
        for e in errors:
            print("  -", e)
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
