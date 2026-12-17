"""N7: builds traceability.csv (requirement -> paragraph -> rule -> test cases -> result).

Reads the register, the test cases, the comparison and the .dmn files (to link each requirement to its DMN file).
Exit code 0 = no empty cells.
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
R = yaml.safe_load((ROOT / "register/annex1.yaml").read_text(encoding="utf-8"))["requirements"]
C = yaml.safe_load((ROOT / "tests/cases.yaml").read_text(encoding="utf-8"))["cases"]
comparison = {r["case"]: r["verdict"] for r in csv.DictReader((ROOT / "checks/comparison.csv").open(encoding="utf-8"))}

# DMN file per requirement: search each .dmn file for the requirement id (in a name or description)
dmn_per_req = defaultdict(list)
for f in sorted((ROOT / "rules").glob("*.dmn")):
    text = f.read_text(encoding="utf-8")
    for r in R:
        if r["id"] in text:
            dmn_per_req[r["id"]].append(f"rules/{f.name}")

cases_per_req = defaultdict(list)
for c in C:
    cases_per_req[c["requirement"]].append(c["id"])

rows, empty = [], []
for r in R:
    cs = cases_per_req.get(r["id"], [])
    if r["executable"]:
        rule = "; ".join(dmn_per_req.get(r["id"], [])) + " | reference/annex1.py" if dmn_per_req.get(r["id"]) else ""
        passed = sum(comparison.get(c) == "pass" for c in cs)
        result = f"{passed}/{len(cs)} pass" if cs else ""
        tests = f"{len(cs)} cases ({cs[0]} to {cs[-1]})" if cs else ""
    else:
        rule = "not executable: " + r.get("implementation_note", "")
        tests = "n/a (not executable)"
        result = "n/a"
    row = {
        "requirement": r["id"], "title": r["title"], "type": r["type"],
        "source_paragraph": str(r["source"].get("paragraph", "")),
        "source_table": str(r["source"].get("table", "") or r.get("uses_limit_of", "") or "—"),
        "rule": rule, "test_cases": tests, "result": result,
    }
    for k, v in row.items():
        if not v:
            empty.append(f"{r['id']}.{k}")
    rows.append(row)

out = ROOT / "traceability.csv"
with out.open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print(f"{len(rows)} requirements -> {out.relative_to(ROOT)}")
if empty:
    print("FAIL — empty cells:", ", ".join(empty))
    sys.exit(1)
print("PASS")
