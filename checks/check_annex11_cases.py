"""Branch 2, node N4 check: coverage and form of tests/annex11_cases.yaml.

Checks (each failure printed; exit 1 if any):
  A. Reproducible: running tests/generate_annex11_cases.py gives exactly the case file (skippable for mutation tests).
  B. Form: unique ids, existing executable requirement, decision equal to the register's.
  C. Inputs: an evaluation call (conventions.evaluation_call): export = base fixture + RFC 6902 patch that applies,
     optional evaluation_date, company_parameters with only register parameter names.
  D. Expected: exactly the outputs the register defines for the requirement (conventions.outputs; due_date only with
     extra_outputs), every key known to the register, outcome in conventions.outcomes.check and reachable for the
     requirement's severity / applies_if / parameters, findings lists sorted, unique, and non-empty exactly as
     conventions.outputs and conventions.severity say; due_date an ISO date on compliant/non_compliant, else null.
  E. Coverage, derived from the register: every numbered rule step; every listed input (and every named field of a
     listed list of objects) has an invalid_input case; every applies_if condition has a not_applicable case and the E1
     precedence cases; every parameter: missing, invalid (below range, above range, wrong type), valid at both range
     ends, null (= absent, V8 v0.2.3) and null with an invalid listed input (E2 before E3), and the comparison
     below / at / above the limit; E2-before-E3 and E3 invalid-before-missing precedence;
     integer bounds of listed inputs (at and one beyond); null where "or null" is allowed; V4, V6, V7 where they apply;
     one V1 case per requirement; IC-06 cases (not_applicable, base, overflow, date after evaluation_date) for every
     requirement whose rule uses IC-06; extra items named below. Every reachable outcome occurs; >= 3 cases each.
  F. Tag consistency: a case claiming an invalid_input / not_applicable / parameter_missing path must expect that
     outcome; unknown tags are errors.

Usage: python checks/check_annex11_cases.py [--cases FILE] [--skip-reproducibility]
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
from annex11_case_inputs import BASE_REF, apply_patch, base_export  # noqa: E402

KEY_FIELD = {"record_types": "name", "roles": "role_id", "users": "user_id", "approved_access": "user_id",
             "change_log": "change_id"}

# Items the register states in prose for one requirement, beyond what is derived generically.
EXTRA_REQUIRED = {
    "CS-PW-02": ["d6a:longer_expiry_current_review",       # D6a: expiry longer than the maximum + current check
                 "precedence:step3_before_ic06", "precedence:step3_before_overflow", "precedence:e3_before_ic06"],
    "CS-BK-01": ["precedence:step1_before_e3", "precedence:step3_before_step5"],
    "CS-BR-02": ["precedence:step1_inconsistent"],
    "CS-ES-08": ["extra:subset_first", "extra:subset_non_continuous"],
    "CS-ES-09": ["extra:subset_subsequent"],
}
GLOBAL_REQUIRED = ["call:export_evaluation_date_ignored", "call:export_company_parameters_ignored",
                   "call:params_absent_not_needed"]

INV, NA, PM, C, NC, RNM = ("invalid_input", "not_applicable", "parameter_missing", "compliant", "non_compliant",
                           "recommendation_not_met")


def required_tags(r: dict, params_spec: dict) -> set[str]:
    req = set()
    for n in re.findall(r"^\s*(\d+)\.", r["rule"], re.M):
        req.add(f"step:{n}")
    inputs = r.get("inputs", {})
    for path, typ in inputs.items():
        req.add(f"invalid:{path}")
        m = re.match(r"list of \{([^}]*)\}", typ)
        fields = [f.strip() for f in m.group(1).split(",")] if m else []
        for f in fields:
            req.add(f"invalid:{path}[].{f}")
        if path in KEY_FIELD and KEY_FIELD[path] in fields:
            req.add(f"v6:{path}")
        if path in ("users", "approved_access") and "roles" in fields and "roles" in inputs:
            req.add(f"v7:{path}")
        if path == "record_types":
            req.add("v4:record_types")
        if path == "users" and "person_ids" in fields:
            req.add("v4:users[].person_ids")
        if typ.startswith("integer"):
            rng = re.match(r"integer (-?\d+)\.\.(-?\d+)", typ)
            lo = re.match(r"integer >= (-?\d+)", typ)
            if rng:
                req |= {f"bound:{path}:{k}" for k in ("min_ok", "min_bad", "max_ok", "max_bad")}
            elif lo:
                req |= {f"bound:{path}:{k}" for k in ("min_ok", "min_bad")}
            else:
                raise ValueError(f"{r['id']}: cannot parse integer type {typ!r}")
        if "or null" in typ:
            req.add(f"null_allowed:{path}")
    conds = r["applies_if"].split(" and ") if r.get("applies_if") else []
    for i in range(1, len(conds) + 1):
        req.add(f"na:cond{i}")
    if conds:
        req.add("e1:na_skips_e2")
    if len(conds) >= 2:
        req |= {"e1:later_not_validated", "e1:earlier_invalid_first"}
    params = list(r.get("parameters", {}))
    for p in params:
        if p not in params_spec:
            raise ValueError(f"{r['id']}: unknown parameter {p}")
        req |= {f"param:{p}:{k}" for k in ("missing", "below_min", "above_max", "wrong_type", "min", "max",
                                           "null", "null_after_e2")}   # null = absent (V8, register v0.2.3)
        req |= {f"limit:{p}:{k}" for k in ("below", "at", "above")}
    if params:
        req.add("e2:before_e3")
        if conds:
            req.add("e1:na_before_e3")
    if len(params) >= 2:
        req |= {"e3:invalid_before_missing", "e3:invalid_before_null"}
    if "IC-06" in r["rule"]:
        req |= {"ic06:not_applicable", "ic06:base_operational_since", "ic06:base_before_operational_since",
                "ic06:at_operational_since", "future_date:invalid", "future_date:at", "overflow:invalid",
                "overflow:max_ok", "precedence:future_before_e3"}
        if r.get("form") == "interval":
            req |= {"precedence:na_before_e3", "precedence:na_before_future"}
    req.add("v1:unlisted_ignored")
    req |= set(EXTRA_REQUIRED.get(r["id"], []))
    return req


def reachable_outcomes(r: dict) -> set[str]:
    out = {C, INV}
    sev = r["severity"]
    if sev in ("mandatory", "mixed"):
        out.add(NC)
    if sev in ("recommendation", "mixed"):
        out.add(RNM)
    if r.get("applies_if") or "not_applicable" in r["rule"]:
        out.add(NA)
    if r.get("parameters"):
        out.add(PM)
    return out


def tag_outcome_ok(rid: str, tag: str, outcome: str) -> str | None:
    """Return an error text if the tag contradicts the expected outcome."""
    must_inv = (tag.startswith(("invalid:", "v4:", "v7:", "extra:subset_")) or
                re.match(r"bound:.*:(min|max)_bad$", tag) or re.match(r"param:.*:(below_min|above_max|wrong_type)$", tag)
                or re.match(r"param:.*:null_after_e2$", tag)
                or tag in {"e3:invalid_before_null", "overflow:invalid", "future_date:invalid", "e2:before_e3", "e3:invalid_before_missing",
                           "e1:earlier_invalid_first", "precedence:step1_before_e3", "precedence:future_before_e3",
                           "precedence:step1_inconsistent"}
                or (tag.startswith("v6:") and rid != "CS-PW-01"))
    if must_inv:
        return None if outcome == INV else f"tag {tag} needs invalid_input"
    if tag.startswith("v6:") and rid == "CS-PW-01":
        return None if outcome == NC else f"tag {tag} needs non_compliant (V6 exception in CS-PW-01)"
    if tag.startswith("na:") or tag in {"ic06:not_applicable", "e1:later_not_validated", "e1:na_skips_e2",
                                        "e1:na_before_e3", "precedence:na_before_e3", "precedence:na_before_future"}:
        return None if outcome == NA else f"tag {tag} needs not_applicable"
    if re.match(r"param:.*:(missing|null)$", tag) or tag == "precedence:e3_before_ic06":
        return None if outcome == PM else f"tag {tag} needs parameter_missing"
    if tag.startswith("d6a:") or tag in {"precedence:step3_before_ic06", "precedence:step3_before_overflow",
                                         "v1:unlisted_ignored", "overflow:max_ok", "future_date:at",
                                         "ic06:at_operational_since"}:
        return None if outcome == C else f"tag {tag} needs compliant"
    if (tag.startswith(("null_allowed:", "limit:")) or re.match(r"param:.*:(min|max)$", tag)
            or re.match(r"bound:.*:(min|max)_ok$", tag)):
        return None if outcome not in (INV, PM, NA) else f"tag {tag} needs a rule-step outcome"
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
    ap.add_argument("--cases", default=str(ROOT / "tests/annex11_cases.yaml"))
    ap.add_argument("--register", default=str(ROOT / "register/annex11_part11.yaml"))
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
    text = Path(args.cases).read_text(encoding="utf-8")
    cases = yaml.safe_load(text)["cases"]

    # A. reproducibility
    if not args.skip_reproducibility:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "cases.yaml"
            res = subprocess.run([sys.executable, str(ROOT / "tests/generate_annex11_cases.py"), "--out", str(out)],
                                 capture_output=True, text=True)
            if res.returncode != 0:
                errors.append(f"A: generator failed: {res.stderr.strip()[-500:]}")
            elif out.read_text(encoding="utf-8") != text:
                errors.append("A: case file differs from the generator output (regenerate, never edit by hand)")

    base = base_export()
    ids = Counter(c.get("id") for c in cases)
    for i, n in ids.items():
        if n > 1:
            errors.append(f"B: duplicate case id {i}")
    tags_by_req: dict[str, set[str]] = defaultdict(set)
    outcomes_by_req: dict[str, set[str]] = defaultdict(set)
    count = Counter()
    all_tags: set[str] = set()
    allowed_by_req = {rid: required_tags(r, params_spec) for rid, r in executable.items()}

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
        if not re.fullmatch(re.escape(rid) + r"-\d{3}", cid):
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
                    errors.append(f"C: {cid}: patch does not apply: {e}")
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
            elif lst != sorted(set(lst)):
                errors.append(f"D: {cid}: {name} not sorted by code point / not unique")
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
        if "due_date" in defined:
            d = exp.get("due_date")
            if o in (C, NC):
                if not is_date(d):
                    errors.append(f"D: {cid}: due_date must be an ISO date on {o}")
            elif d is not None:
                errors.append(f"D: {cid}: due_date must be null on {o}")
        # F. tags
        cov = c["covers"]
        if not isinstance(cov, list) or cov != sorted(set(cov)):
            errors.append(f"F: {cid}: covers must be a sorted unique list")
            continue
        for t in cov:
            all_tags.add(t)
            if not (t in allowed_by_req[rid] or t.startswith("extra:") or t in GLOBAL_REQUIRED):
                errors.append(f"F: {cid}: unknown tag {t!r} for {rid}")
            msg = tag_outcome_ok(rid, t, o)
            if msg:
                errors.append(f"F: {cid}: {msg}, expected {o}")
        tags_by_req[rid] |= set(cov)

    # E. coverage
    for rid, r in executable.items():
        if count[rid] < 3:
            errors.append(f"E: {rid}: only {count[rid]} cases")
        for t in sorted(allowed_by_req[rid] - tags_by_req[rid]):
            errors.append(f"E: {rid}: not covered: {t}")
        for o in sorted(reachable_outcomes(r) - outcomes_by_req[rid]):
            errors.append(f"E: {rid}: reachable outcome {o} has no case")
    for t in GLOBAL_REQUIRED:
        if t not in all_tags:
            errors.append(f"E: not covered anywhere: {t}")

    print(f"{len(cases)} cases, {len(executable)} executable requirements")
    print("per requirement: " + ", ".join(f"{rid} {count[rid]}" for rid in executable))
    print("required coverage items: " + str(sum(len(v) for v in allowed_by_req.values()) + len(GLOBAL_REQUIRED)))
    if errors:
        print(f"FAIL - {len(errors)} error(s):")
        for e in errors:
            print("  -", e)
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
