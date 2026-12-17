"""Branch 2, node N7: compare the DMN rules, the Python reference and the expected outcomes.

Runs every case in tests/annex11_cases.yaml through both implementations and writes
checks/comparison_annex11.csv with one row per case. Exits 1 on any difference.
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "rules"), str(ROOT / "reference")]

import yaml  # noqa: E402
from annex11_case_inputs import MISSING, materialise  # noqa: E402
import annex11 as reference  # noqa: E402
import annex11_dmn as dmn  # noqa: E402


def canon(value):
    return json.dumps(value, default=str, sort_keys=True)


def run(impl, case):
    export, evaluation_date, parameters = materialise(case)
    date = None if evaluation_date is MISSING else evaluation_date
    try:
        result = impl.evaluate(case["requirement"], export, date, parameters)
    except Exception as exc:  # an exception is a difference, never a pass
        return {"error": f"{type(exc).__name__}: {exc}"}
    return {key: result.get(key) for key in case["expected"]}


def main(cases_path=ROOT / "tests" / "annex11_cases.yaml", out_path=ROOT / "checks" / "comparison_annex11.csv"):
    data = yaml.safe_load(Path(cases_path).read_text())
    cases = data["cases"] if isinstance(data, dict) else data
    rows, failures = [], 0
    for case in cases:
        expected = case["expected"]
        got_dmn, got_ref = run(dmn, case), run(reference, case)
        ok_dmn = canon(got_dmn) == canon(expected)
        ok_ref = canon(got_ref) == canon(expected)
        verdict = "pass" if ok_dmn and ok_ref else "fail"
        failures += verdict == "fail"
        rows.append({
            "id": case["id"], "requirement": case["requirement"],
            "expected": canon(expected), "dmn": canon(got_dmn), "reference": canon(got_ref),
            "dmn_ok": ok_dmn, "reference_ok": ok_ref, "verdict": verdict,
        })
    with open(out_path, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} cases: {len(rows) - failures} pass, {failures} fail")
    for row in [r for r in rows if r["verdict"] == "fail"][:20]:
        print(f"  {row['id']}: expected {row['expected']} | dmn {row['dmn']} | reference {row['reference']}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
