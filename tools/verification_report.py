"""Node N8 of branches 2 and 3: generates the verification reports from the project files, in code.

  --branch 2    docs/annex11-verification-report.md (code in this file)
  --branch 3    docs/annex15-verification-report.md (code in tools/verification_report_annex15.py)
  --branch all  both (default)

Branch 2:

Sources (read only):
  register/annex11_part11.yaml          requirements, paragraphs, types, severity, gate decisions, conventions
  tests/annex11_cases.yaml              test cases with expected outcome (node N4)
  checks/comparison_annex11.csv         DMN vs reference vs expected, one row per case (node N7)
  tests/fixtures/annex11/               compliant system and one non-compliant variant per executable requirement (N3)
  rules/annex11_dmn.py, reference/annex11.py
                                        both implementations, run on the fixtures (acceptance criterion 6)

The report contains no date of its own and no model judgement: the same inputs always give the same file.

Usage:  python tools/verification_report.py [--branch 2|3|all]          write the report(s); exit 1 if incomplete
        python tools/verification_report.py [--branch 2|3|all] --check  exit 1 if a committed report differs or is
                                                                        incomplete (CI)
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
REGISTER = ROOT / "register/annex11_part11.yaml"
CASES = ROOT / "tests/annex11_cases.yaml"
COMPARISON = ROOT / "checks/comparison_annex11.csv"
FIXTURES = ROOT / "tests/fixtures/annex11"
OUT = ROOT / "docs/annex11-verification-report.md"

OUTCOME_SHORT = [  # order of the outcome columns
    ("compliant", "C"), ("non_compliant", "NC"), ("recommendation_not_met", "RNM"),
    ("not_applicable", "NA"), ("parameter_missing", "PM"), ("invalid_input", "II"),
]
TYPE_REASON = {
    "scope": "scope statement",
    "open_norm": "open norm",
    "process_requirement": "process requirement",
    "configuration_check": "configuration item",
    "open_norm_parameterised": "parameterised open norm",
}


# ------------------------------------------------------------------ helpers
def cell(text) -> str:
    """One Markdown table cell: single line, pipes escaped."""
    return " ".join(str(text).split()).replace("|", "\\|")


def paragraphs(req) -> list[str]:
    return [p.strip() for p in str(req["source"]["paragraph"]).split(";") if p.strip()]


def input_item(path: str, spec) -> str:
    """A configuration item as the register lists it; for a list of objects also the fields it reads."""
    m = re.search(r"list of \{([^}]*)\}", str(spec))
    if m:
        return f"`{path}[]` ({', '.join(f.strip() for f in m.group(1).split(','))})"
    return f"`{path}`"


def fmt_result(res: dict) -> str:
    if "error" in res:
        return f"error: {res['error']}"
    out = res.get("outcome", "?")
    found = list(res.get("findings_mandatory") or []) + list(res.get("findings_recommendation") or [])
    if found:
        out += " (" + ", ".join(f"`{f}`" for f in found) + ")"
    if res.get("due_date"):
        out += f", due {res['due_date']}"
    return out


# ------------------------------------------------------------------ data
def load():
    register = yaml.safe_load(REGISTER.read_text(encoding="utf-8"))
    cases = yaml.safe_load(CASES.read_text(encoding="utf-8"))["cases"]
    with COMPARISON.open(encoding="utf-8", newline="") as fh:
        comparison = list(csv.DictReader(fh))
    return register, cases, comparison


def run_fixtures(register):
    """Run both implementations on the compliant system and on each requirement's variant."""
    sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "rules"), str(ROOT / "reference")]
    from annex11_case_inputs import apply_patch, base_export, load_fixture  # noqa: E402
    import annex11 as reference  # noqa: E402
    import annex11_dmn as dmn  # noqa: E402

    fixture = load_fixture()
    evaluation_date, parameters = fixture["evaluation_date"], fixture["company_parameters"]
    compliant = base_export()

    def run(impl, req_id, export):
        try:
            res = impl.evaluate(req_id, export, evaluation_date, dict(parameters))
        except Exception as exc:  # an exception is reported, never hidden
            return {"error": f"{type(exc).__name__}: {exc}"}
        return {k: res.get(k) for k in ("outcome", "findings_mandatory", "findings_recommendation", "due_date")}

    results = {}
    for req in register["requirements"]:
        if not req["executable"]:
            continue
        rid = req["id"]
        variant_file = FIXTURES / "variants" / f"{rid}.yaml"
        variant = yaml.safe_load(variant_file.read_text(encoding="utf-8")) if variant_file.exists() else None
        variant_export = apply_patch(compliant, variant["patch"]) if variant else None
        results[rid] = {
            "compliant": (run(dmn, rid, compliant), run(reference, rid, compliant)),
            "variant": (run(dmn, rid, variant_export), run(reference, rid, variant_export)) if variant else None,
            "variant_export": variant_export,
        }
    # Side effects: which other requirements a variant also fails (reference implementation only, to keep the run short)
    for rid, v in results.items():
        v["side_effects"] = []
        if v["variant_export"] is None:
            continue
        for other in results:
            if other == rid:
                continue
            outcome = run(reference, other, v["variant_export"]).get("outcome")
            if outcome != run(reference, other, compliant).get("outcome"):
                v["side_effects"].append(f"{other} ({outcome})")
        del v["variant_export"]
    return evaluation_date, parameters, results


# ------------------------------------------------------------------ completeness (checked in code)
def completeness(register, cases, comparison, fixture_results) -> list[str]:
    problems = []
    reqs = register["requirements"]
    ids = [r["id"] for r in reqs]
    executable = {r["id"] for r in reqs if r["executable"]}
    case_ids = [c["id"] for c in cases]
    cmp_ids = [r["id"] for r in comparison]
    if len(set(case_ids)) != len(case_ids):
        problems.append("duplicate case ids in tests/annex11_cases.yaml")
    if sorted(case_ids) != sorted(cmp_ids):
        missing = sorted(set(case_ids) - set(cmp_ids))[:5]
        extra = sorted(set(cmp_ids) - set(case_ids))[:5]
        problems.append(f"comparison rows do not match the cases (missing {missing}, extra {extra})")
    for c in cases:
        if c["requirement"] not in executable:
            problems.append(f"case {c['id']} belongs to {c['requirement']}, which is not an executable requirement")
    per_req = Counter(c["requirement"] for c in cases)
    for rid in sorted(executable):
        if per_req[rid] < 3:
            problems.append(f"{rid}: {per_req[rid]} cases (at least 3 required)")
        if rid not in fixture_results or fixture_results[rid]["variant"] is None:
            problems.append(f"{rid}: no non-compliant variant in tests/fixtures/annex11/variants/")
    for r in reqs:
        if not r["executable"] and not str(r.get("implementation_note", "")).strip():
            problems.append(f"{r['id']}: not executable without an implementation_note")
        if not paragraphs(r):
            problems.append(f"{r['id']}: no source paragraph")
    if len(set(ids)) != len(ids):
        problems.append("duplicate requirement ids in the register")
    return problems


# ------------------------------------------------------------------ report
def build(register, cases, comparison, fixture_run) -> str:
    evaluation_date, parameters, fx = fixture_run
    conv = register["conventions"]
    reqs = register["requirements"]
    decisions = conv["decisions"]
    cat = register["catalog"]
    executable = [r for r in reqs if r["executable"]]
    not_exec = [r for r in reqs if not r["executable"]]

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
    types = Counter(r["type"] for r in not_exec)

    # fixture totals
    agree = sum(1 for rid, v in fx.items()
                for pair in (v["compliant"], v["variant"]) if pair and pair[0] == pair[1])
    runs = sum(1 for v in fx.values() for pair in (v["compliant"], v["variant"]) if pair)
    compliant_ok = sum(1 for v in fx.values() if v["compliant"][0].get("outcome") == "compliant"
                       and v["compliant"][1].get("outcome") == "compliant")
    variant_caught = sum(1 for v in fx.values() if v["variant"]
                         and v["variant"][0].get("outcome") in ("non_compliant", "recommendation_not_met")
                         and v["variant"][0] == v["variant"][1])

    L = []
    L += [
        "# Verification report — branch 2: EU GMP Annex 11 and 21 CFR Part 11",
        "",
        "Generated by `tools/verification_report.py`. Do not edit by hand; CI fails if this file differs from the generated one.",
        "",
        f"Sources: `register/annex11_part11.yaml` v{cat['register_version']} ({cat['status']}), "
        f"`tests/annex11_cases.yaml`, `checks/comparison_annex11.csv`, `tests/fixtures/annex11/`, "
        "`rules/a11_*.dmn` (via `rules/annex11_dmn.py`) and `reference/annex11.py`.",
        "",
        "> Learning and demonstration project, not a validated GxP system. The checks read a fictitious configuration export; "
        "they do not replace the validation of a real system or the judgement of QA.",
        "",
        "## Summary",
        "",
        f"- **Requirements:** {len(reqs)} in the register; **{len(executable)} executable** "
        f"({sev['mandatory']} mandatory, {sev['recommendation']} recommendation, {sev['mixed']} mixed) and "
        f"**{len(not_exec)} not executable** ("
        + ", ".join(f"{n} {TYPE_REASON[t]}" + ("s" if n != 1 else "") for t, n in sorted(types.items())) + ").",
        f"- **Test cases:** {len(cases)}, all for executable requirements "
        f"(minimum {min(len(cases_by_req[r['id']]) for r in executable)}, "
        f"maximum {max(len(cases_by_req[r['id']]) for r in executable)} per requirement). Expected outcomes: "
        + ", ".join(f"{o} {expected_outcomes[o]}" for o, _ in OUTCOME_SHORT if expected_outcomes[o]) + ".",
        f"- **Comparison:** DMN, Python reference and expected outcome agree on **{n_pass} of {len(comparison)}** cases "
        f"(DMN matches expected on {n_dmn}, reference on {n_ref}).",
        f"- **Fixture run** (evaluation_date {evaluation_date}): the compliant system is compliant on "
        f"{compliant_ok} of {len(fx)} executable requirements in both implementations; the requirement's own "
        f"non-compliant variant is caught (non_compliant or recommendation_not_met, both implementations equal) on "
        f"{variant_caught} of {len(fx)}; DMN and reference give identical results on {agree} of {runs} runs.",
        f"- **Gate decisions:** {len(decisions)} decisions at gate 2 shape "
        f"{sum(1 for r in reqs if r.get('gate_decisions'))} requirements; two later decisions by Steven are listed below.",
        "",
        "Outcome codes in the tables: C compliant, NC non_compliant, RNM recommendation_not_met, NA not_applicable, "
        "PM parameter_missing, II invalid_input.",
        "",
    ]

    # ---------------- executable requirements
    L += [
        f"## Executable requirements ({len(executable)})",
        "",
        "Per requirement: the source paragraphs, the severity, the configuration items and company parameters it reads, "
        "the number of test cases with their expected outcomes, the comparison result and the gate decisions that shaped it.",
        "",
        "| Requirement | Paragraph | Severity | Configuration items read | Company parameters | Cases | Expected outcomes | Comparison | Gate decisions |",
        "|---|---|---|---|---|---|---|---|---|",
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
        L.append(f"| **{rid}** {cell(r['title'])} | {cell(r['source']['paragraph'])} | {r['severity']} | {items} | "
                 f"{params} | {len(cs)} | {outcomes} | {verdict} | {gd} |")
    L.append("")

    # ---------------- not executable
    L += [
        f"## Requirements that are not executable ({len(not_exec)})",
        "",
        "These stay with QA. They are in the register for complete traceability; the reason is the register's implementation note.",
        "",
        "| Requirement | Paragraph | Type | Reason (implementation note) | Gate decisions |",
        "|---|---|---|---|---|",
    ]
    for r in not_exec:
        gd = ", ".join(r.get("gate_decisions") or []) or "—"
        L.append(f"| **{r['id']}** {cell(r['title'])} | {cell(r['source']['paragraph'])} | "
                 f"{TYPE_REASON[r['type']]} | {cell(r['implementation_note'])} | {gd} |")
    L.append("")

    # ---------------- fixture run
    L += [
        "## Run on the fixtures",
        "",
        f"Both implementations evaluated on `tests/fixtures/annex11/compliant_system.yaml` (fictitious system LIMS-DEMO) "
        f"and on the requirement's own variant in `tests/fixtures/annex11/variants/`, with evaluation_date {evaluation_date} "
        "and the fixture's company parameters (fictitious test values, not recommendations): "
        + ", ".join(f"`{k}` {v}" for k, v in parameters.items()) + ".",
        "",
        "| Requirement | Compliant system: DMN | Compliant system: reference | Variant: DMN | Variant: reference | DMN = reference |",
        "|---|---|---|---|---|---|",
    ]
    for r in executable:
        v = fx[r["id"]]
        c_dmn, c_ref = v["compliant"]
        v_dmn, v_ref = v["variant"] if v["variant"] else ({"outcome": "no variant"}, {"outcome": "no variant"})
        same = "yes" if (c_dmn == c_ref and v_dmn == v_ref) else "**no**"
        L.append(f"| {r['id']} | {cell(fmt_result(c_dmn))} | {cell(fmt_result(c_ref))} | {cell(fmt_result(v_dmn))} | "
                 f"{cell(fmt_result(v_ref))} | {same} |")
    side = [(rid, v["side_effects"]) for rid, v in fx.items() if v["side_effects"]]
    L += [
        "",
        "Side effects: each variant was also run through every other executable requirement (reference implementation). "
        "Variants whose outcome differs from the compliant system on another requirement"
        + (": " + "; ".join(f"{rid} variant also changes {', '.join(e)}" for rid, e in side) if side else ": none")
        + ". The description in each variant file explains the cause.",
        "",
    ]

    # ---------------- decisions
    L += [
        "## Gate 2 decisions",
        "",
        "Decided by Steven at gate 2 (`graphs/branch-2-gate2.md`, section Decision); copied from `conventions.decisions` of the register.",
        "",
        "| Id | Question | Chosen | Date | Effect | Requirements |",
        "|---|---|---|---|---|---|",
    ]
    for did, d in decisions.items():
        L.append(f"| {did} | {cell(d['question'])} | {cell(d['chosen'])} | {d['date']} | {cell(d['effect'])} | "
                 f"{len(d['affects'])}: {', '.join(d['affects'])} |")
    L.append("")

    # later decisions, quoted from the register so the report never paraphrases them
    d6a = decisions["D6a"]["effect"]
    later_d6a = next((s.strip() for s in re.split(r"(?<=\.)\s+", d6a) if "review round 4" in s), "")
    v8 = conv["validation"]
    v8_block = v8[v8.index("V8."):].strip()
    v8_text = " ".join(v8_block.split())
    L += [
        "## Later decisions by Steven",
        "",
        "Taken after gate 2, when review or verification found a case the register did not decide. Quoted from the register.",
        "",
        "| Decision | Where in the register | Text | Requirements |",
        "|---|---|---|---|",
        f"| CS-PW-02: expiry longer than the maximum, with a current periodic credential check, is compliant "
        f"(review round 4, finding 2) | `conventions.decisions.D6a.effect`; CS-PW-02 interpretation | {cell(later_d6a)} | "
        f"CS-PW-02 |",
        f"| A company parameter given as null counts as absent: parameter_missing, not invalid_input "
        f"(found by the N7 probe outside the test cases) | `conventions.validation` V8 (register v0.2.3) | {cell(v8_text)} | "
        f"every requirement with company parameters: "
        + ", ".join(r["id"] for r in executable if r.get("parameters")) + " |",
        "",
    ]

    # ---------------- limits
    L += [
        "## Limits of this verification",
        "",
        "- **Source text:** `source/annex11_part11_extract.md` summarises each paragraph in our own words. Since 2026-12-17 the "
        "verbatim texts are stored in `source/official/` (`annex11_2011.txt`, `cfr21_11.txt`, SHA-256 checked by "
        "`checks/check_official_texts.py`), and `checks/check_extracts_official.py` checks in CI that every paragraph id "
        "exists there, that every passage quoted in the extract occurs verbatim and that every row's strength matches the "
        "official wording. Whether a summary is faithful is a reading task (`checks/extract_review.md`): the ten corrections "
        "of the first review (branches 1 and 2) were approved by Steven and applied on 2026-12-17. A re-read on 2026-12-23 found nine further summary deviations for branch 2 (`checks/extract_review.md`, "
        "Part 3, rows 1 to 9); they await Steven's decision and are not applied. Where a summary and the official text "
        "differ, the official text is the authority.",
        "- **DMN in a modeler:** the `rules/a11_*.dmn` files load and run in pyDMNrules, but have not yet been opened in "
        "Camunda Modeler or demo.bpmn.io.",
        "- **Declared configuration:** the checks read what the configuration export declares (IC-03). Whether the system "
        "behaves as declared is still shown in the OQ.",
        "- **External identity provider:** a system that delegates passwords gives not_applicable for CS-PW-02 to CS-PW-07 "
        "and CS-PW-10; the identity provider needs a run of its own (IC-10). Linking two such runs is not implemented yet; "
        "the fixtures use local passwords.",
        "- **Fictitious data:** the fixtures and company parameters are invented test values. A real system needs a mapping "
        "from its own export format to the configuration model.",
        "",
    ]
    return "\n".join(L)


def main_branch2(check: bool) -> tuple[list[str], str]:
    register, cases, comparison = load()
    fixture_run = run_fixtures(register)
    problems = completeness(register, cases, comparison, fixture_run[2])
    report = build(register, cases, comparison, fixture_run)
    if check:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else None
        if current != report:
            problems.append(f"{OUT.relative_to(ROOT)} is out of date; run `python tools/verification_report.py --branch 2`")
    else:
        OUT.write_text(report, encoding="utf-8")
        print(f"written: {OUT.relative_to(ROOT)}")
    return problems, f"{len(register['requirements'])} requirements, {len(cases)} cases, {len(comparison)} comparison rows"


def main() -> int:
    args = sys.argv[1:]
    check = "--check" in args
    branch = "all"
    if "--branch" in args:
        i = args.index("--branch")
        branch = args[i + 1] if i + 1 < len(args) else ""
    if branch not in ("2", "3", "all"):
        print("usage: python tools/verification_report.py [--branch 2|3|all] [--check]")
        return 2
    failed = False
    for b in ("2", "3"):
        if branch not in (b, "all"):
            continue
        if b == "2":
            problems, summary = main_branch2(check)
        else:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import verification_report_annex15  # noqa: E402
            problems, summary = verification_report_annex15.main(check)
        if problems:
            failed = True
            print(f"FAIL — branch {b}")
            for p in problems:
                print(f"  - {p}")
        else:
            print(f"PASS — branch {b} report complete: {summary}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
