"""Branch 3, node N8: generates docs/annex15-verification-report.md from the project files, in code.

Called by tools/verification_report.py (option --branch 3, or the default --branch all).

Sources (read only):
  register/annex15.yaml                 requirements, paragraphs, types, severity, forms, gate decisions, conventions
  tests/annex15_cases.yaml              test cases with expected outcome (node N4)
  checks/comparison_annex15.csv         DMN vs reference vs expected, one row per case (node N7)
  tests/fixtures/annex15/               compliant site and one non-compliant variant per executable requirement (N3)
  rules/annex15_dmn.py, reference/annex15.py
                                        both implementations, run on the fixtures and on the worked example

The cleaning limit worked example is computed here a third time, with exact fractions, from the formulas of
conventions.company_methods CM-1 and conventions.arithmetic R1-R5, and must equal what both implementations return;
any difference makes the report incomplete (exit 1).

The report contains no date of its own and no model judgement: the same inputs always give the same file.
"""
from __future__ import annotations

import csv
import math
import re
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
REGISTER = ROOT / "register/annex15.yaml"
CASES = ROOT / "tests/annex15_cases.yaml"
COMPARISON = ROOT / "checks/comparison_annex15.csv"
FIXTURES = ROOT / "tests/fixtures/annex15"
OUT = ROOT / "docs/annex15-verification-report.md"

OUTCOME_SHORT = [
    ("compliant", "C"), ("non_compliant", "NC"), ("recommendation_not_met", "RNM"),
    ("not_applicable", "NA"), ("parameter_missing", "PM"), ("invalid_input", "II"),
]
TYPE_REASON = {
    "scope": "scope statement",
    "definition": "definition",
    "open_norm": "open norm",
    "process_requirement": "process requirement",
    "status_check": "status check",
    "open_norm_parameterised": "parameterised open norm",
    "calculation_check": "calculation check",
}

# Open items that are not (yet) in the register. Source: checks.md, branch 3, N7 probe (2026-12-17).
# The generator fails once the register records the id, so this text cannot outlive the register's own decision.
OPEN_OUTSIDE_REGISTER: dict = {}  # D33 (N7 probe) was decided by Steven on 2026-12-18 and is in the register (v0.4.3)

# The worked example: one limit and one swab result of the compliant site, then the A15-CM-02 variant.
EXAMPLE_LIMIT = "L-BA"
EXAMPLE_RESULT = "R-01"


# ------------------------------------------------------------------ helpers
def cell(text) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def paragraphs(req) -> list[str]:
    return [p.strip() for p in str(req["source"]["paragraph"]).split(";") if p.strip()]


EXTRACT_ROW = re.compile(r"^\|\s*((?:A15|P211|FDA-PV|HBEL-QA|HBEL) [^|]+?)\s*\|")


def extract_rows(path: Path) -> dict:
    """Paragraph id -> {strength, verification}, columns found by the header row of each table."""
    rows, header = {}, None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cols = [c.strip() for c in line.strip().strip("|").split("|")]
        if cols[0] == "Paragraph":
            header = {name.split(" ")[0].lower(): i for i, name in enumerate(cols)}
            continue
        if header and EXTRACT_ROW.match(line):
            rows[cols[0]] = {"strength": cols[header["strength"]] if "strength" in header else None,
                             "verification": cols[header["verification"]] if "verification" in header else ""}
    return rows


def paragraphs_with_strength(req, rows) -> str:
    """'A15 3.8 [should]; A15 3.10 [may]': each cited paragraph with the strength of its official wording."""
    out = []
    for p in paragraphs(req):
        st = (rows.get(p) or {}).get("strength")
        out.append(f"{p} [{st}]" if st else p)
    return "; ".join(out)


def input_item(path: str, spec) -> str:
    spec = str(spec)
    if spec.startswith("list of {") and spec.endswith("}"):
        inner = spec[len("list of {"):-1]
        inner = re.sub(r"(\w+): list of \{", r"\1[]: ", inner).replace("}", "")
        return f"`{path}[]` ({inner})"
    return f"`{path}`"


def fmt_result(res: dict) -> str:
    if "error" in res:
        return f"error: {res['error']}"
    out = res.get("outcome", "?")
    found = list(res.get("findings_mandatory") or []) + list(res.get("findings_recommendation") or [])
    if found:
        out += " (" + ", ".join(f"`{f}`" for f in found) + ")"
    return out


def key(res: dict) -> tuple:
    """What the fixture table compares between the implementations: outcome and findings."""
    return (res.get("outcome"), tuple(res.get("findings_mandatory") or ()), tuple(res.get("findings_recommendation") or ()),
            res.get("error"))


# ------------------------------------------------------------------ exact arithmetic (conventions.arithmetic R1-R5)
def dec(s) -> Fraction:
    return Fraction(str(s))


def _exp10(v: Fraction) -> int:
    e = len(str(v.numerator // v.denominator)) - 1 if v >= 1 else -1
    while Fraction(10) ** e > v:
        e -= 1
    while Fraction(10) ** (e + 1) <= v:
        e += 1
    return e


def round_down_3sf(v: Fraction) -> Fraction:  # R2
    if v == 0:
        return Fraction(0)
    q = Fraction(10) ** (_exp10(v) - 2)
    return math.floor(v / q) * q


def round_up_3sf(v: Fraction) -> Fraction:  # R5
    if v == 0:
        return Fraction(0)
    q = Fraction(10) ** (_exp10(v) - 2)
    return math.ceil(v / q) * q


def r3(v: Fraction) -> str:
    """Decimal string as conventions.arithmetic R3 (v must have a terminating decimal expansion)."""
    for k in range(0, 80):
        scaled = v * 10 ** k
        if scaled.denominator == 1:
            break
    else:
        raise ValueError(f"{v} has no terminating decimal expansion")
    if k == 0:
        return str(scaled.numerator)
    s = str(scaled.numerator).rjust(k + 1, "0")
    return (s[:-k] + "." + s[-k:]).rstrip("0").rstrip(".")


def approx(v: Fraction, digits: int = 9) -> str:
    """A rounded decimal view of an exact fraction, for the reader only."""
    if v.denominator == 1:
        return str(v.numerator)
    return f"{float(v):.{digits}g}"


def frac(v: Fraction) -> str:
    return str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"


# ------------------------------------------------------------------ data
def load():
    register = yaml.safe_load(REGISTER.read_text(encoding="utf-8"))
    cases = yaml.safe_load(CASES.read_text(encoding="utf-8"))["cases"]
    with COMPARISON.open(encoding="utf-8", newline="") as fh:
        comparison = list(csv.DictReader(fh))
    return register, cases, comparison


def implementations():
    for p in (ROOT / "tests", ROOT / "rules", ROOT / "reference"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import annex15_case_inputs as inputs  # noqa: E402
    import annex15 as reference  # noqa: E402
    import annex15_dmn as dmn  # noqa: E402
    return inputs, dmn, reference


def run(impl, req_id, export, evaluation_date, parameters):
    try:
        return dict(impl.evaluate(req_id, export, evaluation_date, dict(parameters)))
    except Exception as exc:  # an exception is reported, never hidden
        return {"error": f"{type(exc).__name__}: {exc}"}


def run_fixtures(register):
    inputs, dmn, reference = implementations()
    fixture = inputs.load_fixture()
    evaluation_date, parameters = fixture["evaluation_date"], fixture["company_parameters"]
    compliant = inputs.base_export()
    results, exports = {}, {}
    for req in register["requirements"]:
        if not req["executable"]:
            continue
        rid = req["id"]
        variant_file = FIXTURES / "variants" / f"{rid}.yaml"
        variant = yaml.safe_load(variant_file.read_text(encoding="utf-8")) if variant_file.exists() else None
        variant_export = inputs.apply_patch(compliant, variant["patch"]) if variant else None
        exports[rid] = variant_export
        results[rid] = {
            "compliant": (run(dmn, rid, compliant, evaluation_date, parameters),
                          run(reference, rid, compliant, evaluation_date, parameters)),
            "variant": ((run(dmn, rid, variant_export, evaluation_date, parameters),
                         run(reference, rid, variant_export, evaluation_date, parameters)) if variant else None),
        }
    # Side effects: which other requirements a variant also changes (reference implementation only, to keep the run short)
    for rid, v in results.items():
        v["side_effects"] = []
        if exports[rid] is None:
            continue
        for other in results:
            if other == rid:
                continue
            got = run(reference, other, exports[rid], evaluation_date, parameters).get("outcome")
            if got != results[other]["compliant"][1].get("outcome"):
                v["side_effects"].append(f"{other} ({got})")
    return evaluation_date, parameters, results, (inputs, dmn, reference, fixture, compliant)


# ------------------------------------------------------------------ worked example (CM-1, computed here from the register)
def worked_example(register, ctx, problems):
    inputs, dmn, reference, fixture, compliant = ctx
    evaluation_date, parameters = fixture["evaluation_date"], fixture["company_parameters"]
    products = {p["product_id"]: p for p in compliant["products"]}
    limit = next(l for l in compliant["cleaning_limits"] if l["limit_id"] == EXAMPLE_LIMIT)
    result = next(r for r in compliant["residue_results"] if r["result_id"] == EXAMPLE_RESULT)
    prev, nxt = products[limit["previous_product"]], products[limit["next_product"]]
    if prev["hbel_basis"] != "pde" or result["sample_type"] != "swab" or result["below_loq"] or result["limit_id"] != EXAMPLE_LIMIT:
        problems.append("worked example: the fixture no longer has a PDE-based limit with a swab result above the LOQ")
        return None

    pde, batch, dose = dec(prev["pde_mg_per_day"]), dec(nxt["min_batch_size_kg"]), dec(nxt["max_daily_dose_mg"])
    area, recorded = dec(limit["shared_surface_area_cm2"]), dec(limit["recorded_limit_ug_per_cm2"])
    f1 = pde * batch * 1000000 / dose
    f2_exact = f1 * 1000 / area
    f2 = round_down_3sf(f2_exact)
    if f2 <= recorded:
        applied, source = f2, "calculated"
    else:
        applied, source = recorded, "recorded"
    sampled = dec(result["sampled_area_cm2"])
    f4 = round_down_3sf(applied * sampled)
    recovery = dec(result["recovery_percent"])
    measured, loq = dec(result["measured"]), dec(result["loq"])
    f6 = measured * 100 / min(recovery, Fraction(100))
    f7 = loq * 100 / min(recovery, Fraction(100))
    cm01_findings = [] if recorded <= f2 else [EXAMPLE_LIMIT]
    cm02_findings = ([f"{EXAMPLE_RESULT}/exceeds"] if f6 > f4 else []) + ([f"{EXAMPLE_RESULT}/loq"] if f7 > f4 else [])

    # the A15-CM-02 variant changes the measured value of the same result
    variant = yaml.safe_load((FIXTURES / "variants" / "A15-CM-02.yaml").read_text(encoding="utf-8"))
    v_export = inputs.apply_patch(compliant, variant["patch"])
    v_result = next(r for r in v_export["residue_results"] if r["result_id"] == EXAMPLE_RESULT)
    v_measured = dec(v_result["measured"])
    v_f6 = v_measured * 100 / min(dec(v_result["recovery_percent"]), Fraction(100))
    v_findings = ([f"{EXAMPLE_RESULT}/exceeds"] if v_f6 > f4 else []) + ([f"{EXAMPLE_RESULT}/loq"] if f7 > f4 else [])

    expected_cm01 = {"limit_id": EXAMPLE_LIMIT, "maco_mg": r3(round_down_3sf(f1)), "limit_ug_per_cm2": r3(f2)}
    expected_cm02 = {"result_id": EXAMPLE_RESULT, "sample_limit": r3(f4), "corrected": r3(round_up_3sf(f6)),
                     "limit_source": source}
    expected_var = {"result_id": EXAMPLE_RESULT, "sample_limit": r3(f4), "corrected": r3(round_up_3sf(v_f6)),
                    "limit_source": source}
    cross = []
    for name, impl in (("DMN", dmn), ("reference", reference)):
        a = run(impl, "A15-CM-01", compliant, evaluation_date, parameters)
        b = run(impl, "A15-CM-02", compliant, evaluation_date, parameters)
        c = run(impl, "A15-CM-02", v_export, evaluation_date, parameters)
        got_a = next((x for x in a.get("calculated_limits") or [] if x["limit_id"] == EXAMPLE_LIMIT), None)
        got_b = next((x for x in b.get("evaluated_results") or [] if x["result_id"] == EXAMPLE_RESULT), None)
        got_c = next((x for x in c.get("evaluated_results") or [] if x["result_id"] == EXAMPLE_RESULT), None)
        ok_a = got_a == expected_cm01 and (EXAMPLE_LIMIT in (a.get("findings_recommendation") or [])) == bool(cm01_findings)
        ok_b = got_b == expected_cm02 and [f for f in b.get("findings_recommendation") or [] if f.startswith(EXAMPLE_RESULT + "/")] == cm02_findings
        ok_c = got_c == expected_var and [f for f in c.get("findings_recommendation") or [] if f.startswith(EXAMPLE_RESULT + "/")] == v_findings
        for label, ok, got, outcome in (("A15-CM-01 on the compliant site", ok_a, got_a, a.get("outcome")),
                                        ("A15-CM-02 on the compliant site", ok_b, got_b, b.get("outcome")),
                                        ("A15-CM-02 on its variant", ok_c, got_c, c.get("outcome"))):
            cross.append((name, label, outcome, got, ok))
            if not ok:
                problems.append(f"worked example: {name} {label} gives {got}, the register formulas give a different value")
    return {
        "limit": limit, "result": result, "prev": prev, "nxt": nxt, "variant": variant, "v_measured": v_measured,
        "pde": pde, "batch": batch, "dose": dose, "area": area, "recorded": recorded, "sampled": sampled,
        "recovery": recovery, "measured": measured, "loq": loq,
        "f1": f1, "f2_exact": f2_exact, "f2": f2, "applied": applied, "source": source, "f4": f4,
        "f6": f6, "f7": f7, "v_f6": v_f6, "cm01_findings": cm01_findings, "cm02_findings": cm02_findings,
        "v_findings": v_findings, "cross": cross,
    }


# ------------------------------------------------------------------ completeness (checked in code)
def completeness(register, cases, comparison, fixture_results) -> list[str]:
    problems = []
    reqs = register["requirements"]
    ids = [r["id"] for r in reqs]
    executable = {r["id"] for r in reqs if r["executable"]}
    case_ids = [c["id"] for c in cases]
    cmp_ids = [r["id"] for r in comparison]
    if len(set(case_ids)) != len(case_ids):
        problems.append("duplicate case ids in tests/annex15_cases.yaml")
    if sorted(case_ids) != sorted(cmp_ids):
        missing = sorted(set(case_ids) - set(cmp_ids))[:5]
        extra = sorted(set(cmp_ids) - set(case_ids))[:5]
        problems.append(f"comparison rows do not match the cases (missing {missing}, extra {extra})")
    failing = [r["id"] for r in comparison if r["verdict"] != "pass"]
    if failing:
        problems.append(f"{len(failing)} comparison rows do not pass ({failing[:5]})")
    for c in cases:
        if c["requirement"] not in executable:
            problems.append(f"case {c['id']} belongs to {c['requirement']}, which is not an executable requirement")
    per_req = Counter(c["requirement"] for c in cases)
    for rid in sorted(executable):
        if per_req[rid] < 3:
            problems.append(f"{rid}: {per_req[rid]} cases (at least 3 required)")
        if rid not in fixture_results or fixture_results[rid]["variant"] is None:
            problems.append(f"{rid}: no non-compliant variant in tests/fixtures/annex15/variants/")
    for r in reqs:
        if not r["executable"] and not str(r.get("implementation_note", "")).strip():
            problems.append(f"{r['id']}: not executable without an implementation_note")
        if not paragraphs(r):
            problems.append(f"{r['id']}: no source paragraph")
        for d in r.get("gate_decisions") or []:
            if d not in register["conventions"]["decisions"]:
                problems.append(f"{r['id']}: gate decision {d} is not in conventions.decisions")
    if len(set(ids)) != len(ids):
        problems.append("duplicate requirement ids in the register")
    rows = extract_rows(ROOT / register["catalog"]["source"])
    for r in reqs:
        for p in paragraphs(r):
            if p not in rows:
                problems.append(f"{r['id']}: paragraph {p} has no row in the extract")
            elif not rows[p]["strength"]:
                problems.append(f"{r['id']}: paragraph {p} has no strength in the extract")
    for did in OPEN_OUTSIDE_REGISTER:
        if did in register["conventions"]["decisions"]:
            problems.append(f"{did} is now in the register: remove it from OPEN_OUTSIDE_REGISTER in "
                            "tools/verification_report_annex15.py")
    for rid, v in fixture_results.items():
        for label in ("compliant", "variant"):
            pair = v[label]
            if pair and any("error" in x for x in pair):
                problems.append(f"{rid}: an implementation raised an error on the {label} fixture")
    return problems


# ------------------------------------------------------------------ report
def build(register, cases, comparison, fixture_run, example) -> str:
    evaluation_date, parameters, fx, _ = fixture_run
    conv = register["conventions"]
    reqs = register["requirements"]
    decisions = conv["decisions"]
    cat = register["catalog"]
    executable = [r for r in reqs if r["executable"]]
    not_exec = [r for r in reqs if not r["executable"]]
    xrows = extract_rows(ROOT / cat["source"])
    decided = {k: d for k, d in decisions.items() if d.get("status") != "open"}
    open_ = {k: d for k, d in decisions.items() if d.get("status") == "open"}

    cases_by_req = defaultdict(list)
    for c in cases:
        cases_by_req[c["requirement"]].append(c)
    cmp_by_req = defaultdict(list)
    for row in comparison:
        cmp_by_req[row["requirement"]].append(row)
    n_pass = sum(r["verdict"] == "pass" for r in comparison)
    n_dmn = sum(r["dmn_ok"] == "True" for r in comparison)
    n_ref = sum(r["reference_ok"] == "True" for r in comparison)
    expected_outcomes = Counter(c["expected"]["outcome"] for c in cases)
    sev = Counter(r["severity"] for r in executable)
    ex_types = Counter(r["type"] for r in executable)
    types = Counter(r["type"] for r in not_exec)

    agree = sum(1 for v in fx.values() for pair in (v["compliant"], v["variant"]) if pair and key(pair[0]) == key(pair[1]))
    runs = sum(1 for v in fx.values() for pair in (v["compliant"], v["variant"]) if pair)
    compliant_ok = sum(1 for v in fx.values() if v["compliant"][0].get("outcome") == "compliant"
                       and v["compliant"][1].get("outcome") == "compliant")
    variant_caught = sum(1 for v in fx.values() if v["variant"]
                         and v["variant"][0].get("outcome") in ("non_compliant", "recommendation_not_met")
                         and key(v["variant"][0]) == key(v["variant"][1]))

    def plural(n, word):
        return f"{n} {word}" + ("s" if n != 1 else "")

    L = [
        "# Verification report — branch 3: EU GMP Annex 15, 21 CFR 211, FDA process validation and EMA HBEL",
        "",
        "Generated by `tools/verification_report.py --branch 3` (code in `tools/verification_report_annex15.py`). "
        "Do not edit by hand; CI fails if this file differs from the generated one.",
        "",
        f"Sources: `register/annex15.yaml` v{cat['register_version']} ({cat['status']}), `tests/annex15_cases.yaml`, "
        "`checks/comparison_annex15.csv`, `tests/fixtures/annex15/`, `rules/a15_*.dmn` (via `rules/annex15_dmn.py`) "
        "and `reference/annex15.py`.",
        "",
        "> Learning and demonstration project, not a validated GxP system. The checks read a fictitious validation status "
        "export; they do not judge the content of protocols, reports or risk assessments, and do not replace QA.",
        "",
        "## Summary",
        "",
        f"- **Requirements:** {len(reqs)} in the register; **{len(executable)} executable** "
        f"({sev['mandatory']} mandatory, {sev['recommendation']} recommendation, {sev['mixed']} mixed; "
        + ", ".join(plural(n, TYPE_REASON[t]) for t, n in sorted(ex_types.items())) + ") and "
        f"**{len(not_exec)} not executable** ("
        + ", ".join(plural(n, TYPE_REASON[t]) for t, n in sorted(types.items())) + ").",
        f"- **Test cases:** {len(cases)}, all for executable requirements "
        f"(minimum {min(len(cases_by_req[r['id']]) for r in executable)}, "
        f"maximum {max(len(cases_by_req[r['id']]) for r in executable)} per requirement). Expected outcomes: "
        + ", ".join(f"{o} {expected_outcomes[o]}" for o, _ in OUTCOME_SHORT if expected_outcomes[o]) + ".",
        f"- **Comparison:** DMN, Python reference and expected outcome agree on **{n_pass} of {len(comparison)}** cases "
        f"(DMN matches expected on {n_dmn}, reference on {n_ref}).",
        f"- **Fixture run** (evaluation_date {evaluation_date}): the compliant site is compliant on {compliant_ok} of "
        f"{len(fx)} executable requirements in both implementations; the requirement's own variant is caught "
        f"(non_compliant or recommendation_not_met, both implementations equal) on {variant_caught} of {len(fx)}; "
        f"DMN and reference give the same outcome and findings on {agree} of {runs} runs.",
        f"- **Cleaning limit worked example** (company method CM-1): computed from the register formulas with exact "
        f"fractions and equal to both implementations on "
        f"{sum(1 for x in example['cross'] if x[4])} of {len(example['cross'])} checks." if example else
        "- **Cleaning limit worked example:** not available (see the problems printed by the generator).",
        f"- **Decisions:** {len(decided)} decided by Steven ({list(decided)[0]}–{list(decided)[-1]}), shaping "
        f"{sum(1 for r in reqs if r.get('gate_decisions'))} requirements; {len(open_)} open in the register "
        f"({', '.join(open_) or 'none'})"
        + (f"; {len(OPEN_OUTSIDE_REGISTER)} open outside the register ({', '.join(OPEN_OUTSIDE_REGISTER)})"
           if OPEN_OUTSIDE_REGISTER else "") + ".",
        "",
        "Outcome codes in the tables: C compliant, NC non_compliant, RNM recommendation_not_met, NA not_applicable, "
        "PM parameter_missing, II invalid_input. Each cited paragraph carries the strength of its official wording "
        "from the extract in brackets: must, should, may, recommendation (FDA guidance \"should\": recommended, not "
        "required), statement or definition.",
        "",
    ]
    # ---------------- executable requirements
    L += [
        f"## Executable requirements ({len(executable)})",
        "",
        "Per requirement: the source paragraphs, the severity, the form (interval, company method), the export items and "
        "company parameters it reads, the number of test cases with their expected outcomes, the comparison result and the "
        "gate decisions that shaped it. Every requirement also reads the run input `evaluation_date` where the register "
        "lists it.",
        "",
        "| Requirement | Paragraph | Severity | Form | Export items read | Company parameters | Cases | Expected outcomes | "
        "Comparison | Gate decisions |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in executable:
        rid = r["id"]
        cs = cases_by_req[rid]
        rows = cmp_by_req[rid]
        oc = Counter(c["expected"]["outcome"] for c in cs)
        outcomes = " ".join(f"{short} {oc[o]}" for o, short in OUTCOME_SHORT if oc[o])
        passed = sum(x["verdict"] == "pass" for x in rows)
        verdict = f"{passed}/{len(rows)} pass" if rows else "no comparison rows"
        items = ", ".join(input_item(k, v) for k, v in r["inputs"].items() if k != "evaluation_date")
        params = ", ".join(f"`{p}`" for p in (r.get("parameters") or {})) or "—"
        gd = ", ".join(r.get("gate_decisions") or []) or "—"
        form = r.get("form", "—").replace("_", " ")
        L.append(f"| **{rid}** {cell(r['title'])} | {cell(paragraphs_with_strength(r, xrows))} | {r['severity']} | {form} | "
                 f"{cell(items)} | {params} | {len(cs)} | {outcomes} | {verdict} | {gd} |")
    L.append("")

    # ---------------- not executable
    L += [
        f"## Requirements that are not executable ({len(not_exec)})",
        "",
        "These stay with QA. They are in the register for complete traceability; the reason is the register's "
        "implementation note.",
        "",
        "| Requirement | Paragraph | Type | Reason (implementation note) |",
        "|---|---|---|---|",
    ]
    for r in not_exec:
        L.append(f"| **{r['id']}** {cell(r['title'])} | {cell(paragraphs_with_strength(r, xrows))} | "
                 f"{TYPE_REASON[r['type']]} | {cell(r['implementation_note'])} |")
    L.append("")

    # ---------------- fixture run
    L += [
        "## Run on the fixtures",
        "",
        f"Both implementations evaluated on `tests/fixtures/annex15/compliant_site.yaml` (fictitious site SITE-DEMO) and "
        f"on the requirement's own variant in `tests/fixtures/annex15/variants/`, with evaluation_date {evaluation_date} "
        "and the fixture's company parameters (fictitious test values, not recommendations): "
        + ", ".join(f"`{k}` {v}" for k, v in parameters.items()) + ".",
        "",
        "| Requirement | Compliant site: DMN | Compliant site: reference | Variant: DMN | Variant: reference | DMN = reference |",
        "|---|---|---|---|---|---|",
    ]
    for r in executable:
        v = fx[r["id"]]
        c_dmn, c_ref = v["compliant"]
        v_dmn, v_ref = v["variant"] if v["variant"] else ({"outcome": "no variant"}, {"outcome": "no variant"})
        same = "yes" if (key(c_dmn) == key(c_ref) and key(v_dmn) == key(v_ref)) else "**no**"
        L.append(f"| {r['id']} | {cell(fmt_result(c_dmn))} | {cell(fmt_result(c_ref))} | {cell(fmt_result(v_dmn))} | "
                 f"{cell(fmt_result(v_ref))} | {same} |")
    side = [(rid, v["side_effects"]) for rid, v in fx.items() if v["side_effects"]]
    L += [
        "",
        "Side effects: each variant was also run through every other executable requirement (reference implementation). "
        "Variants whose outcome differs from the compliant site on another requirement"
        + (": " + "; ".join(f"{rid} variant also changes {', '.join(e)}" for rid, e in side) if side else ": none")
        + ". The description in each variant file explains the cause.",
        "",
    ]

    # ---------------- worked example
    if example:
        L += worked_example_section(conv, example, evaluation_date)

    # ---------------- decisions
    L += [
        f"## Decisions by Steven ({len(decided)})",
        "",
        "Copied from `conventions.decisions` of the register (gate 2 record: `graphs/branch-3-gate2.md`).",
        "",
        "| Id | Question | Chosen | Date | Effect | Requirements |",
        "|---|---|---|---|---|---|",
    ]
    for did, d in decided.items():
        L.append(f"| {did} | {cell(d['question'])} | {cell(d['chosen'])} | {d['date']} | {cell(d['effect'])} | "
                 f"{len(d['affects'])}: {', '.join(d['affects'])} |")
    L += [
        "",
        "## Open decisions",
        "",
        "Not yet decided by Steven. The current behaviour is what both implementations do today.",
        "",
        "| Id | Where | Question | Options or recommendation | Current behaviour | Requirements |",
        "|---|---|---|---|---|---|",
    ]
    for did, d in open_.items():
        L.append(f"| {did} | register `conventions.decisions.{did}` | {cell(d['question'])} | "
                 f"{cell(d.get('options', ''))}; recommended {cell(d.get('recommendation', '—'))} | "
                 f"{cell(d.get('current', '—'))}: {cell(d['effect'])} | {', '.join(d['affects'])} |")
    for did, d in OPEN_OUTSIDE_REGISTER.items():
        L.append(f"| {did} | not in the register; {cell(d['source'])} | {cell(d['question'])} | "
                 f"recommended: {cell(d['recommendation'])} | {cell(d['current'])} | {', '.join(d['affects'])} |")
    L.append("")

    # ---------------- interpretations
    L += [
        "## Cross-cutting interpretations",
        "",
        "Copied from `conventions.interpretations`. They apply to every requirement that reads the items concerned.",
        "",
        "| Id | Interpretation |",
        "|---|---|",
    ]
    for iid, text in conv["interpretations"].items():
        L.append(f"| {iid} | {cell(text)} |")
    L.append("")

    # ---------------- not checked
    nc = re.findall(r"^(N\d+)\.\s+(.*?)(?=^N\d+\.|\Z)", conv["not_checked"], flags=re.M | re.S)
    L += [
        "## Deliberately not checked",
        "",
        "Copied from `conventions.not_checked` (gate 2 question G3). Each is out of the executable scope until Steven asks "
        "for a check.",
        "",
        "| Id | What is not checked, and why |",
        "|---|---|",
    ]
    for nid, text in nc:
        L.append(f"| {nid} | {cell(text)} |")
    L.append("")

    # ---------------- limits
    n_rows = len(xrows)
    verified = [v["verification"] for v in xrows.values() if v["verification"].startswith("verified against")]
    dates = sorted(set(re.findall(r"\((\d{4}-\d{2}-\d{2})\)", " ".join(verified))))
    official = ", ".join(f"`{f.name}`" for f in sorted((ROOT / "source/official").glob("*.txt")))
    verbatim = ROOT / "docs/verbatim-check-annex15.md"
    pointer = ""
    if verbatim.exists():
        m = re.search(r"\|\s*\*\*Total\*\*\s*\|\s*\*\*(\d+)\*\*\s*\|\s*\*\*(\d+)\*\*\s*\|\s*\*\*(\d+)\*\*\s*\|"
                      r"\s*\*\*(\d+)\*\*\s*\|\s*\*\*(\d+)\*\*\s*\|", verbatim.read_text(encoding="utf-8"))
        counts = (f" (before correction: {m.group(2)} faithful, {m.group(3)} with a material difference, "
                  f"{m.group(4)} of them major, {m.group(5)} wrong paragraph ids)") if m else ""
        pointer = f" The word-for-word comparison is in `docs/verbatim-check-annex15.md`{counts}."
    if verified and len(verified) == n_rows:
        source_text = (f"`{cat['source']}` summarises each of its {n_rows} paragraphs in our own words. All {n_rows} rows "
                       f"are verified against the official texts in `source/official/` ({official}; checksums checked by "
                       f"`checks/check_official_texts.py`) on {', '.join(dates)}, with the corrections Steven approved "
                       f"applied, and each row records the strength of the official wording.{pointer} The rows remain "
                       "summaries: the official text is the authority where they differ.")
    else:
        source_text = (f"`{cat['source']}` summarises each of its {n_rows} paragraphs in our own words; "
                       f"{len(verified)} rows are verified against the official texts in `source/official/` ({official})."
                       f"{pointer} A wrong summary is carried into the register and both implementations, and the "
                       "comparison of the two implementations cannot notice it.")
    open_text = ", ".join(f"{k} (current behaviour {cell(d.get('current', '—'))})" for k, d in open_.items())
    L += [
        "## Limits of this verification",
        "",
        f"- **Source text:** {source_text}",
        "- **DMN in a modeler:** the `rules/a15_*.dmn` files load and run in pyDMNrules, but have not yet been opened in "
        "Camunda Modeler or demo.bpmn.io.",
        "- **Company method:** the cleaning limit formulas (CM-1, F1–F7) are not stated by any source in scope (D12). "
        "The checks prove the arithmetic is applied consistently, not that the method is the right one for a site. "
        "A15-CM-01, A15-CM-02 and A15-CM-03 therefore report recommendation_not_met, never non_compliant (D19).",
        "- **Declared, not judged:** the checks read the dates, statuses and values the export declares (IC-03). Whether a "
        "protocol, report, risk assessment or PDE is adequate in content stays with QA and toxicology.",
        (f"- **Open decisions:** {open_text}; see the table above." if open_ else
         "- **Open decisions:** none."),
        "- **Fictitious data:** the fixtures and company parameters are invented test values. A real QMS or validation tool "
        "needs a mapping from its own export to the export model.",
        "",
    ]
    return "\n".join(L)


def worked_example_section(conv, ex, evaluation_date) -> list[str]:
    F = conv["company_methods"]["CM-1"]["formulas"]
    lim, res, prev, nxt = ex["limit"], ex["result"], ex["prev"], ex["nxt"]

    def ftext(k):
        return cell(F[k])

    L = [
        "## Cleaning limit worked example (company method CM-1)",
        "",
        f"The formulas are **company method CM-1** (decision D12), not regulation: no source in scope states a MACO "
        f"formula. Values come from `tests/fixtures/annex15/compliant_site.yaml`: limit {lim['limit_id']} "
        f"({lim['previous_product']} followed by {lim['next_product']} on {lim['train_id']}) and swab result "
        f"{res['result_id']}. This generator computes every step a third time with exact fractions "
        "(`conventions.arithmetic` R1) and compares the result with both implementations.",
        "",
        "| Step | Register formula | Inputs | Exact value | Reported |",
        "|---|---|---|---|---|",
        f"| F1 maximum allowable carry-over | {ftext('F1')} | PDE of {prev['product_id']} {prev['pde_mg_per_day']} mg/day; "
        f"minimum batch size of {nxt['product_id']} {nxt['min_batch_size_kg']} kg; maximum daily dose of "
        f"{nxt['product_id']} {nxt['max_daily_dose_mg']} mg | {frac(ex['f1'])} mg (≈ {approx(ex['f1'])}) | "
        f"`maco_mg` {r3(round_down_3sf(ex['f1']))} (round_down_3sf, output only) |",
        f"| F2 limit per surface area | {ftext('F2')} | shared surface {lim['shared_surface_area_cm2']} cm² | "
        f"{frac(ex['f2_exact'])} µg/cm² (≈ {approx(ex['f2_exact'])}) | `limit_ug_per_cm2` {r3(ex['f2'])} |",
        f"| A15-CM-01 decision | recorded_limit_ug_per_cm2 <= F2 (rule step 5) | recorded {lim['recorded_limit_ug_per_cm2']} µg/cm² | "
        f"{r3(ex['recorded'])} {'<=' if ex['recorded'] <= ex['f2'] else '>'} {r3(ex['f2'])} | "
        f"{'no finding' if not ex['cm01_findings'] else 'finding ' + ', '.join(ex['cm01_findings'])} |",
        f"| F3 applied limit | {ftext('F3')} | F2 {r3(ex['f2'])}, recorded {r3(ex['recorded'])} | {r3(ex['applied'])} µg/cm² | "
        f"`limit_source` {ex['source']} |",
        f"| F4 swab limit | {ftext('F4')} | sampled area {res['sampled_area_cm2']} cm² | "
        f"{frac(ex['applied'] * ex['sampled'])} µg | `sample_limit` {r3(ex['f4'])} |",
        f"| F6 corrected result | {ftext('F6')} | measured {res['measured']} µg, recovery {res['recovery_percent']} % | "
        f"{frac(ex['f6'])} µg (≈ {approx(ex['f6'])}) | `corrected` {r3(round_up_3sf(ex['f6']))} (round_up_3sf, display only) |",
        f"| F7 corrected LOQ | {ftext('F7')} | LOQ {res['loq']} µg | {frac(ex['f7'])} µg (≈ {approx(ex['f7'])}) | — |",
        f"| A15-CM-02 decision | finding /exceeds if corrected > sample limit; /loq if corrected LOQ > sample limit | — | "
        f"{approx(ex['f6'])} {'>' if ex['f6'] > ex['f4'] else '<='} {r3(ex['f4'])}; "
        f"{approx(ex['f7'])} {'>' if ex['f7'] > ex['f4'] else '<='} {r3(ex['f4'])} | "
        f"{'no finding' if not ex['cm02_findings'] else ', '.join(ex['cm02_findings'])} |",
        f"| Variant A15-CM-02 | as F6 | measured {r3(ex['v_measured'])} µg (`tests/fixtures/annex15/variants/A15-CM-02.yaml`) | "
        f"{frac(ex['v_f6'])} µg (≈ {approx(ex['v_f6'])}) {'>' if ex['v_f6'] > ex['f4'] else '<='} {r3(ex['f4'])} | "
        f"{', '.join(ex['v_findings']) or 'no finding'} |",
        "",
        "Cross-check with both implementations (evaluation_date " + str(evaluation_date) + "):",
        "",
        "| Implementation | Call | Outcome | Entry for the example | Equal to the register formulas |",
        "|---|---|---|---|---|",
    ]
    for name, label, outcome, got, ok in ex["cross"]:
        entry = ", ".join(f"{k} {v}" for k, v in got.items()) if got else "missing"
        L.append(f"| {name} | {label} | {outcome} | {cell(entry)} | {'yes' if ok else '**no**'} |")
    L += [
        "",
        "Rounding (D14): F2 is rounded down to 3 significant figures and F4 rounds down again; decisions compare the exact "
        "corrected value with the rounded sample limit (R4). Recovery above 100 % counts as 100 % (D13).",
        "",
    ]
    return L


def main(check: bool) -> tuple[list[str], str]:
    register, cases, comparison = load()
    fixture_run = run_fixtures(register)
    problems = completeness(register, cases, comparison, fixture_run[2])
    example = worked_example(register, fixture_run[3], problems)
    report = build(register, cases, comparison, fixture_run, example)
    if check:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else None
        if current != report:
            problems.append(f"{OUT.relative_to(ROOT)} is out of date; run `python tools/verification_report.py --branch 3`")
    else:
        OUT.write_text(report, encoding="utf-8")
        print(f"written: {OUT.relative_to(ROOT)}")
    summary = (f"{len(register['requirements'])} requirements, {len(cases)} cases, {len(comparison)} comparison rows, "
               f"worked example {'cross-checked' if example else 'missing'}")
    return problems, summary
