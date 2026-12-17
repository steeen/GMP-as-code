"""N3: generates tests/cases.yaml.

Two kinds of cases:
1. Systematic boundary cases per table cell (below / at / above the limit), derived from source/tables.yaml
   using the comparison convention of the register (equal to the limit = compliant).
2. Hand-written edge cases per requirement (empty cells, parameters, invalid input, dates, series).

Usage: python tests/generate_cases.py   (from the project folder)
"""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
T = yaml.safe_load((ROOT / "source/tables.yaml").read_text(encoding="utf-8"))

cases = []


def case(req, decision, inputs, expected, description):
    cases.append({
        "id": f"{req}-{sum(1 for c in cases if c['requirement'] == req) + 1:03d}",
        "requirement": req, "decision": decision, "description": description,
        "inputs": inputs, "expected": expected,
    })


def boundaries(limit):
    """Below, at and above the limit. With limit 0 there is no 'below'."""
    out = []
    if limit > 0:
        out.append((limit - 1, "below"))
    out += [(limit, "at"), (limit + 1, "above")]
    return out


PARTICLES = [("at_rest", "0.5", "at_rest_0_5"), ("in_operation", "0.5", "in_operation_0_5"),
             ("at_rest", "5.0", "at_rest_5_0"), ("in_operation", "5.0", "in_operation_5_0")]

# --- A1-CLS-01: Table 1 ------------------------------------------------------------
for g, row in T["table_1"]["values"].items():
    for state, size, col in PARTICLES:
        lim = row[col]
        base = {"grade": g, "state": state, "size": size}
        if lim is None:
            continue
        for v, where in boundaries(lim):
            case("A1-CLS-01", "classification", {**base, "concentration": v},
                 {"outcome": "compliant" if v <= lim else "non_compliant"},
                 f"Table 1 {g} {state} {size} um: {where} limit {lim}")

for g, state in [("A", "at_rest"), ("A", "in_operation"), ("B", "at_rest")]:
    case("A1-CLS-01", "classification",
         {"grade": g, "state": state, "size": "5.0", "concentration": 10},
         {"outcome": "no_limit_ccs"}, f"{g} {state} 5 um: not specified (a)")
case("A1-CLS-01", "classification",
     {"grade": "A", "state": "in_operation", "size": "5.0", "concentration": 0, "company_limit": 20},
     {"outcome": "no_limit_ccs"}, "Company limit does not apply to cells with footnote (a)")
for size in ["0.5", "5.0"]:
    case("A1-CLS-01", "classification",
         {"grade": "D", "state": "in_operation", "size": size, "concentration": 1000},
         {"outcome": "limit_not_set"}, f"D in operation {size} um without company limit")
case("A1-CLS-01", "classification",
     {"grade": "D", "state": "in_operation", "size": "0.5", "concentration": 5000000, "company_limit": 5000000},
     {"outcome": "compliant"}, "D in operation: at the company limit")
case("A1-CLS-01", "classification",
     {"grade": "D", "state": "in_operation", "size": "0.5", "concentration": 5000001, "company_limit": 5000000},
     {"outcome": "non_compliant"}, "D in operation: above the company limit")
case("A1-CLS-01", "classification",
     {"grade": "C", "state": "at_rest", "size": "0.5", "concentration": 352001, "company_limit": 9999999},
     {"outcome": "non_compliant"}, "Company limit is ignored for a cell with a number")
for description, inputs in [
    ("Unknown grade", {"grade": "E", "state": "at_rest", "size": "0.5", "concentration": 1}),
    ("Unknown state", {"grade": "A", "state": "idle", "size": "0.5", "concentration": 1}),
    ("Unknown size", {"grade": "A", "state": "at_rest", "size": "1.0", "concentration": 1}),
    ("Negative concentration", {"grade": "A", "state": "at_rest", "size": "0.5", "concentration": -1}),
    ("Company limit 0", {"grade": "D", "state": "in_operation", "size": "0.5", "concentration": 1, "company_limit": 0}),
]:
    case("A1-CLS-01", "classification", inputs, {"outcome": "invalid_input"}, description)

# --- A1-QUAL-01: Table 2 -----------------------------------------------------------
QUAL_METHODS = [("air", "air_cfu_m3"), ("settle_plate", "settle_plate_cfu_4h"), ("contact_plate", "contact_plate_cfu_plate")]
for g, row in T["table_2"]["values"].items():
    for m, col in QUAL_METHODS:
        lim = row[col]
        for v, where in boundaries(lim):
            case("A1-QUAL-01", "qualification", {"grade": g, "method": m, "cfu": v},
                 {"outcome": "compliant" if v <= lim else "non_compliant"},
                 f"Table 2 {g} {m}: {where} limit {lim}")
case("A1-QUAL-01", "qualification", {"grade": "B", "method": "glove_print", "cfu": 0},
     {"outcome": "invalid_input"}, "Glove print does not appear in Table 2")
case("A1-QUAL-01", "qualification", {"grade": "B", "method": "air", "cfu": -3},
     {"outcome": "invalid_input"}, "Negative count")

# --- A1-REQ-01: requalification ----------------------------------------------------
for g, last, evaluation, due, outcome, description in [
    ("A", "2026-01-15", "2026-07-15", "2026-07-15", "valid", "A: exactly on the due date"),
    ("A", "2026-01-15", "2026-07-16", "2026-07-15", "expired", "A: one day after the due date"),
    ("B", "2026-01-15", "2026-03-01", "2026-07-15", "valid", "B: well within 6 months"),
    ("C", "2026-01-15", "2027-01-15", "2027-01-15", "valid", "C: exactly 12 months"),
    ("D", "2026-01-15", "2027-01-16", "2027-01-15", "expired", "D: 12 months and one day"),
    ("C", "2026-01-15", "2026-07-16", "2027-01-15", "valid", "C: 6 months is not a problem"),
    ("A", "2026-08-31", "2027-02-28", "2027-02-28", "valid", "End of month: 31 Aug + 6 months = 28 Feb"),
    ("A", "2026-08-31", "2027-03-01", "2027-02-28", "expired", "End of month: 1 March is too late"),
    ("B", "2027-08-31", "2028-02-29", "2028-02-29", "valid", "Leap year: 31 Aug + 6 months = 29 Feb"),
    ("C", "2028-02-29", "2029-02-28", "2029-02-28", "valid", "29 Feb + 12 months = 28 Feb"),
    ("A", "2026-03-31", "2026-09-30", "2026-09-30", "valid", "31 March + 6 months = 30 Sept"),
    ("A", "2026-05-10", "2026-05-10", "2026-11-10", "valid", "Evaluation on the day of qualification"),
]:
    case("A1-REQ-01", "requalification", {"grade": g, "last_date": last, "evaluation_date": evaluation},
         {"outcome": outcome, "due_date": due}, description)
for description, inputs in [
    ("Evaluation before qualification", {"grade": "A", "last_date": "2026-05-10", "evaluation_date": "2026-05-09"}),
    ("Invalid date", {"grade": "A", "last_date": "2026-02-30", "evaluation_date": "2026-05-09"}),
    ("Unknown grade", {"grade": "X", "last_date": "2026-01-01", "evaluation_date": "2026-02-01"}),
]:
    case("A1-REQ-01", "requalification", inputs, {"outcome": "invalid_input", "due_date": None}, description)

# --- A1-CU-01: clean-up ------------------------------------------------------------
for m, outcome, description in [(0, "within_guidance", "0 minutes"), (19, "within_guidance", "below 20"),
                                 (19.5, "within_guidance", "19.5 minutes"),
                                 (20, "above_guidance", "exactly 20 is not 'less than 20'"),
                                 (21, "above_guidance", "above 20"), (-1, "invalid_input", "negative")]:
    case("A1-CU-01", "clean_up", {"minutes": m}, {"outcome": outcome}, description)

# --- A1-EM-01: monitoring total particles, Table 5 ----------------------------------
for g, row in T["table_5"]["values"].items():
    for state, size, col in PARTICLES:
        lim = row[col]
        if lim is None:
            continue
        base = {"grade": g, "state": state, "size": size}
        for v, where in boundaries(lim):
            case("A1-EM-01", "monitoring_particles", {**base, "concentration": v},
                 {"outcome": "within_limits" if v <= lim else "action_excursion"},
                 f"Table 5 {g} {state} {size} um: {where} action limit {lim}")

b = {"grade": "B", "state": "in_operation", "size": "0.5"}  # table limit 352000
for inputs, outcome, description in [
    ({**b, "concentration": 100000, "alert_level": 100000}, "within_limits", "At the alert level"),
    ({**b, "concentration": 100001, "alert_level": 100000}, "alert_excursion", "Just above the alert level"),
    ({**b, "concentration": 352000, "alert_level": 100000}, "alert_excursion", "At the action limit, above alert"),
    ({**b, "concentration": 352001, "alert_level": 100000}, "action_excursion", "Above the action limit"),
    ({**b, "concentration": 200000, "stricter_action_limit": 150000}, "action_excursion", "Above the stricter company limit"),
    ({**b, "concentration": 150000, "stricter_action_limit": 150000}, "within_limits", "At the stricter company limit"),
    ({**b, "concentration": 120000, "stricter_action_limit": 150000, "alert_level": 100000}, "alert_excursion", "Alert below stricter limit"),
    ({**b, "concentration": 1, "stricter_action_limit": 400000}, "invalid_input", "Company limit less strict than the table"),
    ({**b, "concentration": 1, "alert_level": 400000}, "invalid_input", "Alert level above the action limit"),
    ({**b, "concentration": 1, "stricter_action_limit": 100000, "alert_level": 120000}, "invalid_input", "Alert above the stricter limit"),
    ({**b, "concentration": 352000, "alert_level": 352000}, "within_limits", "Alert equal to the action limit is allowed"),
    ({"grade": "A", "state": "in_operation", "size": "5.0", "concentration": 29}, "within_limits", "A 5 um at 29"),
    ({"grade": "A", "state": "in_operation", "size": "5.0", "concentration": 30}, "action_excursion", "A 5 um at 30"),
    ({"grade": "D", "state": "in_operation", "size": "0.5", "concentration": 1000}, "limit_not_set", "D in operation without company limit"),
    ({"grade": "D", "state": "in_operation", "size": "0.5", "concentration": 1000, "alert_level": 10}, "limit_not_set", "D in operation: alert only, no action limit"),
    ({"grade": "D", "state": "in_operation", "size": "5.0", "concentration": 40000, "stricter_action_limit": 40000}, "within_limits", "D in operation: at company limit"),
    ({"grade": "D", "state": "in_operation", "size": "5.0", "concentration": 40001, "stricter_action_limit": 40000}, "action_excursion", "D in operation: above company limit"),
    ({"grade": "D", "state": "in_operation", "size": "5.0", "concentration": 35000, "stricter_action_limit": 40000, "alert_level": 30000}, "alert_excursion", "D in operation: alert excursion"),
    ({"grade": "C", "state": "at_rest", "size": "0.5", "concentration": -5}, "invalid_input", "Negative concentration"),
    ({"grade": "C", "state": "at_rest", "size": "0.3", "concentration": 5}, "invalid_input", "Unknown size"),
]:
    case("A1-EM-01", "monitoring_particles", inputs, {"outcome": outcome}, description)

# --- A1-EM-02: monitoring viable, Table 6 -------------------------------------------
VIABLE_METHODS = [("air", "air_cfu_m3"), ("settle_plate", "settle_plate_cfu_4h"),
                  ("contact_plate", "contact_plate_cfu_plate"), ("glove_print", "glove_print_cfu_glove")]
for g, row in T["table_6"]["values"].items():
    for m, col in VIABLE_METHODS:
        lim = row[col]
        if lim is None:
            case("A1-EM-02", "monitoring_viable", {"grade": g, "method": m, "cfu": 3},
                 {"outcome": "no_limit"}, f"Table 6 {g} {m}: no limit")
            continue
        for v, where in boundaries(lim):
            case("A1-EM-02", "monitoring_viable", {"grade": g, "method": m, "cfu": v},
                 {"outcome": "within_limits" if v <= lim else "action_excursion"},
                 f"Table 6 {g} {m}: {where} action limit {lim}")
for inputs, outcome, description in [
    ({"grade": "C", "method": "air", "cfu": 50, "alert_level": 50}, "within_limits", "At the alert level"),
    ({"grade": "C", "method": "air", "cfu": 51, "alert_level": 50}, "alert_excursion", "Above alert, below action"),
    ({"grade": "C", "method": "air", "cfu": 101, "alert_level": 50}, "action_excursion", "Above action"),
    ({"grade": "B", "method": "glove_print", "cfu": 3, "stricter_action_limit": 2}, "action_excursion", "Above stricter limit"),
    ({"grade": "B", "method": "glove_print", "cfu": 2, "stricter_action_limit": 2}, "within_limits", "At stricter limit"),
    ({"grade": "B", "method": "air", "cfu": 1, "stricter_action_limit": 11}, "invalid_input", "Stricter limit less strict than the table"),
    ({"grade": "D", "method": "contact_plate", "cfu": 1, "alert_level": 51}, "invalid_input", "Alert above the action limit"),
    ({"grade": "A", "method": "air", "cfu": 0, "alert_level": 0}, "invalid_input", "Grade A: no alert level for viable"),
    ({"grade": "A", "method": "air", "cfu": 0, "stricter_action_limit": 0}, "invalid_input", "Grade A: no stricter limit for viable"),
    ({"grade": "C", "method": "glove_print", "cfu": 3, "alert_level": 1}, "no_limit", "No limit takes precedence over parameters"),
    ({"grade": "B", "method": "nose_swab", "cfu": 0}, "invalid_input", "Unknown method"),
    ({"grade": "B", "method": "air", "cfu": -1}, "invalid_input", "Negative count"),
]:
    case("A1-EM-02", "monitoring_viable", inputs, {"outcome": outcome}, description)

# --- A1-EM-03: follow-up -----------------------------------------------------------
for outcome, actions in [
    ("action_excursion", ["root_cause_investigation", "batch_impact_assessment", "capa"]),
    ("investigate", ["root_cause_investigation"]),
    ("alert_excursion", ["review_and_follow_up"]),
    ("limit_not_set", ["set_limit_by_risk_assessment"]),
    ("within_limits", []), ("no_signal", []), ("no_limit", []),
]:
    case("A1-EM-03", "follow_up", {"outcome": outcome}, {"actions": actions}, f"Follow-up after {outcome}")
for u in ["compliant", "unknown", ""]:
    case("A1-EM-03", "follow_up", {"outcome": u}, {"outcome": "invalid_input"}, f"Unknown outcome '{u}'")

# --- A1-EM-04: series of low >= 5 um counts in grade A ------------------------------
for counts, threshold, outcome, description in [
    ([0, 0, 0, 0], 3, "no_signal", "No counts"),
    ([0, 1, 0, 2, 0, 1], 3, "no_signal", "Scattered isolated counts"),
    ([0, 1, 2, 0], 3, "no_signal", "Two consecutive, threshold 3"),
    ([0, 1, 2, 3, 0], 3, "investigate", "Exactly three consecutive"),
    ([5, 5, 5, 5, 5], 3, "investigate", "Five consecutive"),
    ([1, 1], 2, "investigate", "Threshold 2"),
    ([29, 0, 0], 3, "no_signal", "Count at the action limit"),
    ([30], 3, "action_excursion", "Count above the action limit"),
    ([1, 1, 1, 30], 3, "action_excursion", "Action excursion takes precedence over investigate"),
    ([30, 0], None, "action_excursion", "Action excursion takes precedence over missing parameter"),
    ([1, 1, 1], None, "parameter_missing", "No threshold given"),
    ([], 3, "invalid_input", "Empty list"),
    ([1, -1], 3, "invalid_input", "Negative count"),
    ([1, 1], 1, "invalid_input", "Threshold below 2"),
]:
    inputs = {"counts": counts}
    if threshold is not None:
        inputs["consecutive_threshold"] = threshold
    case("A1-EM-04", "grade_a_series", inputs, {"outcome": outcome}, description)

out_path = ROOT / "tests/cases.yaml"
out_path.write_text(
    "# Generated by tests/generate_cases.py — do not edit by hand.\n"
    + yaml.safe_dump({"cases": cases}, allow_unicode=True, sort_keys=False, width=120),
    encoding="utf-8",
)
print(f"{len(cases)} cases written to {out_path.relative_to(ROOT)}")
