"""N6: runs every test case through the DMN implementation and the Python reference and compares them.

Writes checks/comparison.csv with, per case: expected, DMN, reference and verdict.
Exit code 0 = no differences.
"""
import csv
import importlib.util
import json
import sys
import traceback
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str((ROOT / path).parent))
    spec.loader.exec_module(mod)
    return mod.evaluate


def safe(fn, decision, inputs):
    try:
        return fn(decision, dict(inputs))
    except Exception as exc:  # an exception counts as a failure, not as a crash of the comparison
        return {"exception": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc(limit=2)}


def norm(d):
    return json.dumps({k: d[k] for k in sorted(d) if k != "trace"}, ensure_ascii=False)


def main():
    dmn = load("rules/dmn_engine.py", "dmn_engine")
    ref = load("reference/annex1.py", "annex1_reference")
    cases = yaml.safe_load((ROOT / "tests/cases.yaml").read_text(encoding="utf-8"))["cases"]

    rows, failures = [], 0
    for c in cases:
        e = norm(c["expected"])
        d = norm(safe(dmn, c["decision"], c["inputs"]))
        r = norm(safe(ref, c["decision"], c["inputs"]))
        verdict = "pass" if e == d == r else "fail"
        failures += verdict == "fail"
        rows.append({"case": c["id"], "requirement": c["requirement"], "description": c["description"],
                     "inputs": json.dumps(c["inputs"], ensure_ascii=False),
                     "expected": e, "dmn": d, "reference": r, "verdict": verdict})

    out = ROOT / "checks/comparison.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    print(f"{len(rows)} cases compared: {len(rows) - failures} pass, {failures} fail -> {out.relative_to(ROOT)}")
    for r in rows:
        if r["verdict"] == "fail":
            print(f"  FAIL {r['case']} ({r['description']}): expected={r['expected']} dmn={r['dmn']} reference={r['reference']}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
