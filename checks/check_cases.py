"""Check N3: coverage of the test cases.

- every executable requirement has >= 3 cases
- every numeric table cell has a case at the limit and just above it (and just below if the limit > 0)
- case ids are unique and every case refers to an existing requirement and decision
"""
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
T = yaml.safe_load((ROOT / "source/tables.yaml").read_text(encoding="utf-8"))
R = {r["id"]: r for r in yaml.safe_load((ROOT / "register/annex1.yaml").read_text(encoding="utf-8"))["requirements"]}
C = yaml.safe_load((ROOT / "tests/cases.yaml").read_text(encoding="utf-8"))["cases"]
errors = []

ids = [c["id"] for c in C]
if len(ids) != len(set(ids)):
    errors.append("duplicate case ids")
for c in C:
    r = R.get(c["requirement"])
    if r is None:
        errors.append(f"{c['id']}: unknown requirement")
    elif r.get("decision") != c["decision"]:
        errors.append(f"{c['id']}: decision {c['decision']} does not belong to {c['requirement']}")

n = Counter(c["requirement"] for c in C)
for rid, r in R.items():
    if r["executable"] and n[rid] < 3:
        errors.append(f"{rid}: only {n[rid]} cases")


def values_seen(decision, key_fn, value_field):
    seen = {}
    for c in C:
        if c["decision"] == decision:
            k = key_fn(c["inputs"])
            if k:
                seen.setdefault(k, set()).add(c["inputs"].get(value_field))
    return seen


PARTICLES = {"at_rest_0_5": ("at_rest", "0.5"), "in_operation_0_5": ("in_operation", "0.5"),
             "at_rest_5_0": ("at_rest", "5.0"), "in_operation_5_0": ("in_operation", "5.0")}
METHODS = {"air_cfu_m3": "air", "settle_plate_cfu_4h": "settle_plate",
           "contact_plate_cfu_plate": "contact_plate", "glove_print_cfu_glove": "glove_print"}
no_params = lambda i: not any(k in i for k in ("alert_level", "stricter_action_limit", "company_limit"))

for table, decision, field, key in [
    ("table_1", "classification", "concentration", lambda i: no_params(i) and (i["grade"], i["state"], i["size"])),
    ("table_5", "monitoring_particles", "concentration", lambda i: no_params(i) and (i["grade"], i["state"], i["size"])),
    ("table_2", "qualification", "cfu", lambda i: (i["grade"], i["method"])),
    ("table_6", "monitoring_viable", "cfu", lambda i: no_params(i) and (i["grade"], i["method"])),
]:
    seen = values_seen(decision, key, field)
    for g, row in T[table]["values"].items():
        for col, lim in row.items():
            if lim is None:
                continue
            k = (g, *PARTICLES[col]) if col in PARTICLES else (g, METHODS[col])
            needed = {lim, lim + 1} | ({lim - 1} if lim > 0 else set())
            missing = needed - seen.get(k, set())
            if missing:
                errors.append(f"{table} {k}: no case for {sorted(missing)}")

print(f"{len(C)} cases, per requirement: {dict(n)}")
if errors:
    print(f"FAIL — {len(errors)} error(s):")
    for e in errors:
        print("  -", e)
    sys.exit(1)
print("PASS")
