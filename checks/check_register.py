"""Check N1 + N2: structure of the source tables and the requirements register.

Usage: python checks/check_register.py   (from the project folder)
Exit code 0 = all checks passed.
"""
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
errors = []


def error(msg):
    errors.append(msg)


tables = yaml.safe_load((ROOT / "source/tables.yaml").read_text(encoding="utf-8"))
register = yaml.safe_load((ROOT / "register/annex1.yaml").read_text(encoding="utf-8"))
extract = (ROOT / "source/annex1_extract.md").read_text(encoding="utf-8")

# --- N1: tables complete and consistent ---------------------------------------------
GRADES = ["A", "B", "C", "D"]
COLUMNS = {
    "table_1": ["at_rest_0_5", "in_operation_0_5", "at_rest_5_0", "in_operation_5_0"],
    "table_5": ["at_rest_0_5", "in_operation_0_5", "at_rest_5_0", "in_operation_5_0"],
    "table_2": ["air_cfu_m3", "settle_plate_cfu_4h", "contact_plate_cfu_plate"],
    "table_6": ["air_cfu_m3", "settle_plate_cfu_4h", "contact_plate_cfu_plate", "glove_print_cfu_glove"],
}
for t, cols in COLUMNS.items():
    values = tables[t]["values"]
    if sorted(values) != GRADES:
        error(f"{t}: grades {sorted(values)} != {GRADES}")
    for g in GRADES:
        for c in cols:
            if c not in values[g]:
                error(f"{t}.{g}: column {c} missing")
                continue
            v = values[g][c]
            if v is None:
                if f"{g}.{c}" not in tables[t].get("notes", {}):
                    error(f"{t}.{g}.{c}: empty cell without a note")
            elif not (isinstance(v, int) and v >= 0):
                error(f"{t}.{g}.{c}: not an integer >= 0 ({v!r})")
        extra = set(values[g]) - set(cols)
        if extra:
            error(f"{t}.{g}: unknown columns {extra}")

# Internal consistency that follows from the text of Annex 1:
t1, t5 = tables["table_1"]["values"], tables["table_5"]["values"]
for g in GRADES:
    for c in ["at_rest_0_5", "in_operation_0_5"]:
        if t1[g][c] != t5[g][c]:
            error(f"0.5 um limit of {g}.{c} differs between table 1 and 5")
    for c in ["at_rest_5_0", "in_operation_5_0"]:
        if t1[g][c] is not None and t1[g][c] != t5[g][c]:
            error(f"5 um limit of {g}.{c} differs between table 1 and 5")
for g in ["B", "C", "D"]:
    for c in COLUMNS["table_2"]:
        if tables["table_2"]["values"][g][c] != tables["table_6"]["values"][g][c]:
            error(f"table 2 and 6 differ for {g}.{c}")

# --- N2: register --------------------------------------------------------------------
REQUIRED = {"id", "title", "source", "type", "executable"}
TYPES = {"numeric_limit", "interval", "guidance_value", "decision_logic", "process_requirement",
         "open_norm", "open_norm_parameterised"}
extract_paragraphs = set(re.findall(r"^\| (\d+\.\d+) \|", extract, flags=re.M))
all_ids = {r["id"] for r in register["requirements"]}

ids = set()
table_use = {}
for r in register["requirements"]:
    rid = r.get("id", "?")
    missing = REQUIRED - set(r)
    if missing:
        error(f"{rid}: fields missing {missing}")
    if rid in ids:
        error(f"{rid}: duplicate id")
    ids.add(rid)
    if r.get("type") not in TYPES:
        error(f"{rid}: unknown type {r.get('type')}")
    if r.get("executable") and not {"decision", "rule", "inputs"} <= set(r):
        error(f"{rid}: executable requirement without decision/rule/inputs")
    if not r.get("executable") and "implementation_note" not in r:
        error(f"{rid}: non-executable requirement without implementation_note")
    for p in re.findall(r"\b\d+\.\d+\b", str(r.get("source", {}).get("paragraph", ""))):
        if p not in extract_paragraphs:
            error(f"{rid}: paragraph {p} is not in source/annex1_extract.md")
    table = r.get("source", {}).get("table")
    if table:
        top = table.split(".")[0]
        if top not in tables:
            error(f"{rid}: table {table} does not exist")
        table_use.setdefault(table, []).append(rid)
    ref = r.get("uses_limit_of")
    if ref and ref not in all_ids:
        error(f"{rid}: refers to unknown requirement {ref}")

for t in ["table_1", "table_2", "table_5", "table_6", "intervals.requalification", "intervals.clean_up"]:
    n = len(table_use.get(t, []))
    if n != 1:
        error(f"{t} is used by {n} requirements (expected exactly 1): {table_use.get(t)}")

print(f"Tables: {len(COLUMNS)} checked. Requirements: {len(ids)}, "
      f"of which executable: {sum(1 for r in register['requirements'] if r.get('executable'))}.")
if errors:
    print(f"FAIL — {len(errors)} error(s):")
    for e in errors:
        print("  -", e)
    sys.exit(1)
print("PASS")
