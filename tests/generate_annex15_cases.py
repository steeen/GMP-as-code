"""Branch 3, node N4: generates tests/annex15_cases.yaml.

Specification: register/annex15.yaml v0.4.3 only (plus docs/glossary.md for names and source/annex15_tables.yaml).
The base of every case is the N3 fixture tests/fixtures/annex15/compliant_site.yaml (compliant for every executable
requirement, re-read by hand against v0.4.1); a case changes it with an RFC 6902 patch. See
tests/annex15_case_inputs.py for the case format.

Every expected outcome, finding list and extra output below is written by hand from the register's rule steps. Nothing
is computed by running an implementation. Two cross-checks run in this generator and only ASSERT literals written by hand:
  - due dates: "base + N calendar days" is re-computed with datetime (calendar arithmetic, not a rule);
  - cleaning-limit numbers (conventions.company_methods CM-1, arithmetic R1-R5): every maco_mg, limit_ug_per_cm2,
    sample_limit and corrected value written in a case is re-computed with fractions.Fraction (exact, R1) and the
    arithmetic is shown in the case description.

Each case carries `covers`: the rule steps, validation paths and decision behaviours it reaches.
checks/check_annex15_cases.py derives the required set from the register and fails if anything is not covered.
Cases of the open decision D32 (current behaviour C: no order constraint on conditional_release_date) are tagged
`d32:current` so they can be found and revised when D32 is decided.

Usage: python tests/generate_annex15_cases.py [--out FILE]
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import re
import sys
from fractions import Fraction as Fr
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from annex15_case_inputs import BASE_REF, base_export, load_fixture  # noqa: E402

REG = yaml.safe_load((ROOT / "register/annex15.yaml").read_text(encoding="utf-8"))
REQS = {r["id"]: r for r in REG["requirements"]}
EXEC = [rid for rid, r in REQS.items() if r["executable"]]
FX = load_fixture()
BASE = base_export()
EVAL = FX["evaluation_date"]                 # 2026-06-30
PARAMS = FX["company_parameters"]            # fictitious values of the fixture
assert EVAL == "2026-06-30"

C, NC, RNM, NA, PM, INV = ("compliant", "non_compliant", "recommendation_not_met", "not_applicable",
                           "parameter_missing", "invalid_input")
OMIT = object()    # evaluation_date not supplied
UNSET = object()

EXTRA_ON = {"due_dates": (C, NC), "calculated_limits": (C, RNM, NC), "evaluated_results": (C, RNM, NC)}

cases: list[dict] = []


# ------------------------------------------------------------------ register input parsing (shared with the check)


def parse_fields(spec: str):
    """'list of {a, b: list of {c, d}}' -> {'a': None, 'b': {'c': None, 'd': None}}; anything else -> None."""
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


# ------------------------------------------------------------------ patch helpers


def rep(path, value):
    return {"op": "replace", "path": path, "value": value}


def rm(path):
    return {"op": "remove", "path": path}


def add(path, value):
    return {"op": "add", "path": path, "value": value}


def test(path, value):
    return {"op": "test", "path": path, "value": value}


KEYS = {"items": "item_id", "instruments": "instrument_id", "deviations": "deviation_id", "processes": "process_id",
        "batches": "batch_id", "changes": "change_id", "products": "product_id",
        "cleaning_procedures": "procedure_id", "cleaning_events": "event_id", "equipment_trains": "train_id",
        "cleaning_limits": "limit_id", "residue_results": "result_id"}


def _idx(lst, field, key):
    hits = [i for i, e in enumerate(lst) if e.get(field) == key]
    assert len(hits) == 1, (field, key)
    return hits[0]


def L(section, key):
    """Locator of a top-level element: (pointer, guarding tests)."""
    i = _idx(BASE[section], KEYS[section], key)
    p = f"/{section}/{i}"
    return p, [test(f"{p}/{KEYS[section]}", key)]


def ST(item, stage):
    p, t = L("items", item)
    j = _idx(BASE["items"][int(p.split("/")[2])]["stages"], "stage_id", stage)
    q = f"{p}/stages/{j}"
    return q, t + [test(f"{q}/stage_id", stage)]


def IM(change, otype, oid):
    p, t = L("changes", change)
    imps = BASE["changes"][int(p.split("/")[2])]["impacts"]
    j = [k for k, e in enumerate(imps) if e["object_type"] == otype and e["object_id"] == oid]
    assert len(j) == 1
    q = f"{p}/impacts/{j[0]}"
    return q, t + [test(f"{q}/object_type", otype), test(f"{q}/object_id", oid)]


def CA(instr, calibrated_on):
    p, t = L("instruments", instr)
    j = _idx(BASE["instruments"][int(p.split("/")[2])]["calibrations"], "calibrated_on", calibrated_on)
    q = f"{p}/calibrations/{j}"
    return q, t + [test(f"{q}/calibrated_on", calibrated_on)]


def S(lp, **kw):
    p, t = lp
    return [*t, *[rep(f"{p}/{k}", v) for k, v in kw.items()]]


def RMF(lp, *fields):
    p, t = lp
    return [*t, *[rm(f"{p}/{f}") for f in fields]]


def DEL(lp):
    p, t = lp
    return [*t, rm(p)]


def APP(ptr, obj):
    return [add(ptr + "/-", copy.deepcopy(obj))]


def get(section, key):
    return copy.deepcopy(BASE[section][_idx(BASE[section], KEYS[section], key)])


def stage_obj(stage_id, *, cycle_id="INIT", cycle_type="initial", superseded=False, covers=("iq",), protocol=None,
              start=None, end=None, report=None, cond=None, instruments=()):
    return {"stage_id": stage_id, "cycle_id": cycle_id, "cycle_type": cycle_type, "superseded": superseded,
            "covers": list(covers), "protocol_approved_date": protocol, "execution_start_date": start,
            "execution_end_date": end, "report_approved_date": report, "conditional_release_date": cond,
            "instrument_ids": list(instruments)}


def items_ptr(item):
    return L("items", item)[0]


# ------------------------------------------------------------------ calendar and CM-1 cross-checks (assert literals)


def due(base: str, n: int, literal: str) -> str:
    assert dt.date.fromisoformat(base) + dt.timedelta(days=n) == dt.date.fromisoformat(literal), (base, n, literal)
    return literal


def _e(v: Fr) -> int:
    e = 0
    while Fr(10) ** (e + 1) <= v:
        e += 1
    while Fr(10) ** e > v:
        e -= 1
    return e


def rd3(v: Fr) -> Fr:      # R2
    if v == 0:
        return Fr(0)
    q = Fr(10) ** (_e(v) - 2)
    return (v // q) * q


def ru3(v: Fr) -> Fr:      # R5
    if v == 0:
        return Fr(0)
    q = Fr(10) ** (_e(v) - 2)
    return -((-v) // q) * q


def fmt(v: Fr) -> str:     # R3
    k = 0
    while (v * 10 ** k).denominator != 1:
        k += 1
        assert k < 80
    n = int(v * 10 ** k)
    s = str(n).rjust(k + 1, "0")
    if k:
        s = (s[:-k] + "." + s[-k:]).rstrip("0").rstrip(".")
    return s


def xc(literal: str, value: Fr) -> str:
    """Assert that the hand-written literal equals the exact (Fraction) value written as R3."""
    assert fmt(value) == literal, f"cross-check failed: literal {literal} != exact {fmt(value)}"
    return literal


PPM = Fr(1, 10 ** 6)


def sens(value: Fr, side: str) -> Fr:
    """Assert that the exact value lies within 1 ppm of a 3-significant-figure step (R2) and that an error of 1 ppm
    in the flipping direction changes round_down_3sf: side 'below' = just below a step (+1 ppm flips up),
    side 'above' = at or just above a step (-1 ppm flips down)."""
    if side == "below":
        assert rd3(value * (1 + PPM)) != rd3(value) and rd3(value * (1 + PPM)) - value <= value * PPM, value
    else:
        assert rd3(value * (1 - PPM)) != rd3(value) and value - rd3(value) <= value * PPM, value
    return value


def f1(pde, batch, dose):
    return Fr(pde) * Fr(batch) * 1000000 / Fr(dose)


def f2(maco, area):
    return rd3(maco * 1000 / Fr(area))


def corr(value, rec):
    return Fr(value) * 100 / min(Fr(rec), Fr(100))


# ------------------------------------------------------------------ baseline extra outputs (written by hand)

RQ01_BASE = [{"id": "BR-2000", "due_date": due("2025-09-15", 1095, "2028-09-14")},
             {"id": "CHR-01", "due_date": due("2024-02-01", 1095, "2027-01-31")},
             {"id": "TANK-05", "due_date": due("2025-04-01", 1460, "2029-03-31")},
             {"id": "WFI-01", "due_date": due("2025-06-30", 365, "2026-06-30")}]
OV02_BASE = [{"id": "P-BUF", "due_date": due("2026-03-15", 180, "2026-09-11")},
             {"id": "P-MAB1", "due_date": due("2026-03-31", 180, "2026-09-27")}]
# CM-01 baseline (F1, F2, reported maco = round_down_3sf(F1)); each literal cross-checked with Fraction:
#  L-BA  F1 = 1.2*25*1e6/700 = 300000/7 = 42857.14..   -> 42800;  F2 = rd3(F1*1000/1185000 = 36.166..) = 36.1
#  L-BC  F1 = 1.2*4.2*1e6/2.5 = 2016000                -> 2010000; F2 = rd3(2016000000/952300.5 = 2116.97..) = 2110
#  L-CA  F1 = 0.035*25*1e6/700 = 1250                  -> 1250;   F2 = rd3(1250000/1185000 = 1.0548..) = 1.05
#  L-CB  F1 = 0.035*18.5*1e6/1200 = 539.583..          -> 539;    F2 = rd3(539583.3../1185000 = 0.45534..) = 0.455
#  L-OLD F1 = 300000/7                                 -> 42800;  F2 = rd3(42857142.8../45250 = 947.11..) = 947


def cl(limit_id, maco, limit, pde, batch, dose, area):
    m = f1(pde, batch, dose)
    return {"limit_id": limit_id, "maco_mg": xc(maco, rd3(m)), "limit_ug_per_cm2": xc(limit, f2(m, area))}


CM01_BASE = [cl("L-BA", "42800", "36.1", "1.2", "25", "700", "1185000"),
             cl("L-BC", "2010000", "2110", "1.2", "4.2", "2.5", "952300.5"),
             cl("L-CA", "1250", "1.05", "0.035", "25", "700", "1185000"),
             cl("L-CB", "539", "0.455", "0.035", "18.5", "1200", "1185000"),
             cl("L-OLD", "42800", "947", "1.2", "25", "700", "45250")]


def er(result_id, sample_limit, corrected, source, *, limit_exact=None, value=None, rec=None):
    if limit_exact is not None:
        xc(sample_limit, limit_exact)
    if value is not None:
        xc(corrected, ru3(corr(value, rec)))
    return {"result_id": result_id, "sample_limit": sample_limit, "corrected": corrected, "limit_source": source}


# CM-02 baseline:
#  R-01 L-BA applied 36.1 (F2 36.1 <= recorded 36.1: calculated); F4 = rd3(36.1*100) = 3610; F6 = 125.5*100/85 = 147.64.. -> 148
#  R-02 L-CB applied 0.45 (F2 0.455 > recorded: recorded); F5 = rd3(0.45*250000/40000 = 2.8125) = 2.81; below LOQ:
#       F6 = 0.05*100/92.5 = 0.054054.. -> 0.0541
#  R-03 L-AB applied 10 (inactivation_justified: recorded); F4 = 250; recovery 104.2 capped: F6 = 3.1 -> 3.1
#  R-04 L-AC applied 4 (recorded); F4 = 400; F6 = 180.4*100/70 = 257.71.. -> 258
#  R-05 L-BC applied 10 (F2 2110 > 10: recorded); F5 = rd3(10*952300.5/500000 = 19.04601) = 19; F6 = 4.75*100/88.8 -> 5.35
CM02_BASE = [er("R-01", "3610", "148", "calculated", limit_exact=rd3(Fr("36.1") * 100), value="125.5", rec="85"),
             er("R-02", "2.81", "0.0541", "recorded", limit_exact=rd3(Fr("0.45") * 250000 / 40000), value="0.05",
                rec="92.5"),
             er("R-03", "250", "3.1", "recorded", limit_exact=rd3(Fr(10) * 25), value="3.1", rec="104.2"),
             er("R-04", "400", "258", "recorded", limit_exact=rd3(Fr(4) * 100), value="180.4", rec="70"),
             er("R-05", "19", "5.35", "recorded", limit_exact=rd3(Fr(10) * Fr("952300.5") / 500000), value="4.75",
                rec="88.8")]
BX = {"A15-RQ-01": {"due_dates": RQ01_BASE}, "A15-OV-02": {"due_dates": OV02_BASE},
      "A15-CM-01": {"calculated_limits": CM01_BASE}, "A15-CM-02": {"evaluated_results": CM02_BASE}}


def with_results(*repl, drop=()):
    out = {e["result_id"]: e for e in copy.deepcopy(CM02_BASE)}
    for d in drop:
        out.pop(d)
    for e in repl:
        out[e["result_id"]] = e
    return [out[k] for k in sorted(out)]


def with_limits(*repl, drop=()):
    out = {e["limit_id"]: e for e in copy.deepcopy(CM01_BASE)}
    for d in drop:
        out.pop(d)
    for e in repl:
        out[e["limit_id"]] = e
    return [out[k] for k in sorted(out)]


def with_due(base, **kw):
    out = {e["id"]: e["due_date"] for e in base}
    for k, v in kw.items():
        out[k.replace("_", "-")] = v
    return [{"id": k, "due_date": out[k]} for k in sorted(out) if out[k] is not None]


# ------------------------------------------------------------------ case builder


def case(req, desc, *, outcome, patch=(), f=(), fm=None, fr=None, x=UNSET, covers=(), eval_date=EVAL,
         params=None, pset=None, pdrop=()):
    r = REQS[req]
    assert r["executable"], req
    sev = r["severity"]
    f = list(f)
    if sev == "mixed":
        assert not f
        fm, fr = list(fm or []), list(fr or [])
    else:
        assert fm is None and fr is None
        fm, fr = (f, []) if sev == "mandatory" else ([], f)
    for lst in (fm, fr):
        assert lst == sorted(set(lst)), f"{req} {desc}: findings not sorted/unique: {lst}"
    assert bool(fm) == (outcome == NC), f"{req} {desc}: findings_mandatory vs outcome"
    assert bool(fr) == (outcome == RNM or (outcome == NC and bool(fr))), f"{req} {desc}"
    cp = copy.deepcopy(PARAMS if params is None else params)
    if pset:
        cp.update(copy.deepcopy(pset))
    for k in pdrop:
        cp.pop(k, None)
    inputs = {"export": {"base": BASE_REF, "patch": [copy.deepcopy(op) for op in patch]}}
    if eval_date is not OMIT:
        inputs["evaluation_date"] = eval_date
    inputs["company_parameters"] = cp
    expected = {"outcome": outcome, "findings_mandatory": fm, "findings_recommendation": fr}
    for k in r.get("extra_outputs", {}):
        if outcome in EXTRA_ON[k]:
            assert x is not UNSET, f"{req} {desc}: {k} must be written for {outcome}"
            expected[k] = copy.deepcopy(x)
        else:
            assert x is UNSET or x == [], f"{req} {desc}: {k} only on {EXTRA_ON[k]}"
            expected[k] = []
    if not r.get("extra_outputs"):
        assert x is UNSET, f"{req}: no extra outputs"
    n = sum(1 for c in cases if c["requirement"] == req) + 1
    cases.append({"id": f"{req}-{n:03d}", "requirement": req, "decision": r["decision"], "description": desc,
                  "covers": sorted(set(covers)), "inputs": inputs, "expected": expected})
    self_check(cases[-1])


def base_case(req, desc, *, patch=(), covers=(), **kw):
    """Outcome as for the compliant site (compliant, baseline extra outputs)."""
    extra = BX.get(req)
    case(req, desc, outcome=C, patch=patch, covers=covers, **({"x": next(iter(extra.values()))} if extra else {}),
         **kw)


def inv(req, desc, patch, covers, **kw):
    case(req, desc, outcome=INV, patch=patch, covers=["step:1", *covers], **kw)


# ------------------------------------------------------------------ field kinds (from conventions.export_model)

K = {
    "items": {"item_id": "id", "item_class": "nonempty", "gmp_use_since": "date_or_null", "pq_required": "bool",
              "pq_with_process_validation": "bool", "last_requalification_date": "date_or_null", "stages": "objlist"},
    "items[].stages": {"stage_id": "id", "cycle_id": "id", "cycle_type": "enum:cycle_types", "superseded": "bool",
                       "covers": "covers", "protocol_approved_date": "date_or_null",
                       "execution_start_date": "date_or_null", "execution_end_date": "date_or_null",
                       "report_approved_date": "date_or_null", "conditional_release_date": "date_or_null",
                       "instrument_ids": "idlist"},
    "instruments": {"instrument_id": "id", "calibrations": "objlist"},
    "instruments[].calibrations": {"calibrated_on": "date", "valid_until": "date",
                                   "as_found_result": "enum:calibration_results",
                                   "as_left_result": "enum:calibration_results", "impact_assessed": "bool"},
    "deviations": {"deviation_id": "id", "object_type": "enum:object_types", "object_id": "id",
                   "stage_id": "id_or_null", "classification": "enum:deviation_classifications",
                   "status": "enum:deviation_statuses", "closed_date": "date_or_null", "justified_in_report": "bool"},
    "processes": {"process_id": "id", "validation_approach": "enum:validation_approaches", "item_ids": "idlist",
                  "validation_protocol_approved_date": "date_or_null", "validation_start_date": "date_or_null",
                  "validation_report_approved_date": "date_or_null",
                  "concurrent_validation_approved_date": "date_or_null", "commercial_since": "date_or_null",
                  "cpv_plan_approved_date": "date_or_null", "last_cpv_review_date": "date_or_null"},
    "batches": {"batch_id": "id", "process_id": "id", "manufactured_on": "date", "released_on": "date_or_null",
                "ppq_batch": "bool"},
    "changes": {"change_id": "id", "procedure_change": "bool", "assessment_date": "date_or_null",
                "change_approval_date": "date_or_null", "quality_unit_approval_date": "date_or_null",
                "implementation_date": "date_or_null", "impacts": "objlist"},
    "changes[].impacts": {"object_type": "enum:object_types", "object_id": "id", "revalidation_required": "bool_or_null",
                          "revalidation_approved_date": "date_or_null",
                          "concurrent_validation_approved_date": "date_or_null"},
    "products": {"product_id": "id", "hbel_basis": "enum:hbel_bases", "pde_mg_per_day": "dec_gt0_or_null",
                 "min_batch_size_kg": "dec_gt0", "max_daily_dose_mg": "dec_gt0"},
    "cleaning_procedures": {"procedure_id": "id", "validated_products": "idlist", "validated_item_ids": "idlist",
                            "validation_report_approved_date": "date_or_null", "validation_runs_passed": "int0",
                            "validated_max_dirty_hold_minutes": "int0_or_null",
                            "validated_max_clean_hold_minutes": "int0_or_null",
                            "validated_max_campaign_batches": "int1_or_null"},
    "cleaning_events": {"event_id": "id", "procedure_id": "id", "item_id": "id", "previous_product": "id",
                        "cleaned_on": "date", "validation_run": "bool", "cleaning_verified": "bool",
                        "dirty_hold_minutes": "int0", "clean_hold_minutes": "int0_or_null",
                        "clean_hold_ended_by": "enum_or_null:clean_hold_ends", "campaign_batches": "int1"},
    "equipment_trains": {"train_id": "id", "products": "idlist"},
    "cleaning_limits": {"limit_id": "id", "train_id": "id", "previous_product": "id", "next_product": "id",
                        "shared_surface_area_cm2": "dec_gt0", "recorded_limit_ug_per_cm2": "dec_gt0_or_null"},
    "residue_results": {"result_id": "id", "limit_id": "id", "sample_type": "enum:sample_types",
                        "sampled_area_cm2": "dec_gt0", "rinse_volume_ml": "dec_gt0_or_null", "below_loq": "bool",
                        "measured": "dec_ge0_or_null", "loq": "dec_gt0", "recovery_percent": "dec_gt0"},
}
VOC = REG["conventions"]["vocabularies"]

# Element whose fields the generic families corrupt (pointer into the base export).
ELEM = {"items": "/items/0", "items[].stages": "/items/0/stages/0", "instruments": "/instruments/0",
        "instruments[].calibrations": "/instruments/0/calibrations/0", "deviations": "/deviations/0",
        "processes": "/processes/0", "batches": "/batches/0", "changes": "/changes/0",
        "changes[].impacts": "/changes/0/impacts/0", "products": "/products/0",
        "cleaning_procedures": "/cleaning_procedures/0", "cleaning_events": "/cleaning_events/0",
        "equipment_trains": "/equipment_trains/0", "cleaning_limits": "/cleaning_limits/0",
        "residue_results": "/residue_results/0"}


def families(kind):
    """(description, value or RM marker, extra tags) of invalid values for a field kind (V2, V3, V5, V11, V14, V15)."""
    RMV = "__remove__"
    nn = [("missing key (= null, V3)", RMV, ()), ("null where 'or null' is not written (V3)", None, ())]
    if kind == "id":
        return nn + [("empty string (V14)", "", ()), ("contains '/' (V14)", "A/B", ()),
                     ("integer, not a string (V2)", 7, ())]
    if kind == "id_or_null":
        return [("empty string (V14)", "", ()), ("contains '/' (V14)", "A/B", ()), ("integer (V2)", 7, ())]
    if kind == "nonempty":
        return nn + [("empty string (V2)", "", ()), ("integer (V2)", 7, ())]
    if kind == "bool":
        return nn + [("string 'true' (V2)", "true", ()), ("integer 1 (V2)", 1, ())]
    if kind == "bool_or_null":
        return [("string 'true' (V2)", "true", ()), ("integer 0 (V2)", 0, ())]
    if kind.startswith("enum"):
        voc = VOC[kind.split(":")[1]]
        fam = [(f"'{voc[0].capitalize()}' (enum is case-sensitive, V2)", voc[0].capitalize(), ()),
               ("value outside the vocabulary (V2)", "unknown_value", ()), ("integer (V2)", 3, ())]
        return fam if kind.startswith("enum_or_null") else nn + fam
    if kind in ("date", "date_or_null"):
        fam = [("'2026-02-30' not a calendar date (V2)", "2026-02-30", ()), ("'2026-6-1' not YYYY-MM-DD (V2)", "2026-6-1", ()),
               ("integer 20260101 (V2)", 20260101, ()), ("'0000-12-31' outside value_ranges.date", "0000-12-31", ()),
               ("empty string (V2)", "", ()), ("date-time string (V2)", "2026-01-01T00:00:00", ())]
        return fam if kind == "date_or_null" else nn + fam
    if kind.startswith("int"):
        lo = 0 if kind.startswith("int0") else 1
        fam = [(f"{lo - 1}, below the lower bound {lo}", lo - 1, ("bound_bad",)), ("float 1.0 (V2)", 1.0, ()),
               ("string '1' (V2)", "1", ()), ("boolean true (V2)", True, ())]
        return fam if kind.endswith("_or_null") else nn + fam
    if kind.startswith("dec"):
        gt0 = kind.startswith("dec_gt0")
        fam = [("JSON integer 10, not a string (V11, D15)", 10, ("v11", "d15")),
               ("JSON number 10.5, not a string (V11, D15)", 10.5, ("v11", "d15")),
               ("'-1' has a sign (V11)", "-1", ("v11",)), ("'1e3' exponent (V11)", "1e3", ("v11",)),
               ("'1234567890' ten integer digits (V11)", "1234567890", ("v11",)),
               ("'0.1234567' seven fraction digits (V11)", "0.1234567", ("v11",)),
               ("'01' leading zero (V11)", "01", ("v11",)), ("'.5' no units digit (V11)", ".5", ("v11",)),
               ("'1.' trailing point (V11)", "1.", ("v11",)), ("' 1' leading space (V11)", " 1", ("v11",)),
               ("empty string (V11)", "", ("v11",))]
        if gt0:
            fam += [("'0' not > 0 (V11)", "0", ("v11",)), ("'0.000000' not > 0 (V11)", "0.000000", ("v11",))]
        return fam if kind.endswith("_or_null") else nn + fam
    if kind == "idlist":
        return [("null list (V3)", None, ()), ("missing list (V3)", RMV, ()), ("not a list (object) (V2)", {}, ()),
                ("element integer (V2)", ["__base__", 7], ()), ("element null (V2)", ["__base__", None], ()),
                ("element empty string (V14)", ["__base__", ""], ()), ("element contains '/' (V14)", ["__base__", "A/B"], ())]
    if kind == "covers":
        return [("null list (V3)", None, ()), ("missing list (V3)", RMV, ()), ("empty list (V4)", [], ("v4",)),
                ("element outside the vocabulary (V5)", ["iq", "xq"], ()), ("element integer (V2)", ["iq", 1], ()),
                ("element null (V2)", ["iq", None], ()), ("'IQ' (case-sensitive, V5)", ["IQ"], ()),
                ("[iq, pq] not contiguous (V15)", ["iq", "pq"], ("v15",))]
    if kind == "objlist":
        return [("null list (V3)", None, ()), ("missing list (V3)", RMV, ()), ("not a list (string) (V2)", "x", ()),
                ("element is a string, not an object (V2)", ["__app__", "x"], ()),
                ("element null (V2)", ["__app__", None], ())]
    raise ValueError(kind)


def _resolve(ptr):
    node = BASE
    for p in ptr[1:].split("/"):
        node = node[int(p)] if isinstance(node, list) else node[p]
    return node


def generic_field_cases(req, sec, path_tag, field, kind):
    base_ptr = ELEM[sec]
    elem = _resolve(base_ptr)
    label = next(str(elem[k]) for k in (KEYS.get(sec), "stage_id", "calibrated_on", "object_id") if k and k in elem)
    guard = []
    if sec in KEYS:
        guard = [test(f"{base_ptr}/{KEYS[sec]}", elem[KEYS[sec]])]
    elif sec == "items[].stages":
        guard = [test("/items/0/item_id", BASE["items"][0]["item_id"]), test(f"{base_ptr}/stage_id", elem["stage_id"])]
    elif sec == "instruments[].calibrations":
        guard = [test(f"{base_ptr}/calibrated_on", elem["calibrated_on"])]
    elif sec == "changes[].impacts":
        guard = [test(f"{base_ptr}/object_id", elem["object_id"])]
    fp = f"{base_ptr}/{field}"
    for desc, v, extra in families(kind):
        if v == "__remove__":
            ops = [rm(fp)]
        elif isinstance(v, list) and v and v[0] == "__base__":
            ops = [rep(fp, [*elem[field], *v[1:]])]
        elif isinstance(v, list) and v and v[0] == "__app__":
            ops = [add(fp + "/-", v[1])]
        else:
            ops = [rep(fp, v)]
        cov = [f"invalid:{path_tag}"]
        if "v11" in extra:
            cov.append(f"v11:{path_tag}")
        if "d15" in extra:
            cov.append("d15:json_number_invalid")
        if "v4" in extra:
            cov.append(f"v4:{path_tag}")
        if "v15" in extra:
            cov.append("v15:covers_contiguous")
        if "bound_bad" in extra:
            cov.append(f"bound:{path_tag}:min_bad")
        inv(req, f"{path_tag} of {label}: {desc}", [*guard, *ops], cov)


def list_cases(req, section):
    for desc, ops in [("null (V3)", [rep(f"/{section}", None)]), ("missing (V3)", [rm(f"/{section}")]),
                      ("an object, not a list (V2)", [rep(f"/{section}", {})]),
                      ("element is a string, not an object (V2)", [add(f"/{section}/-", "x")]),
                      ("element null (V2)", [add(f"/{section}/-", None)])]:
        inv(req, f"{section} {desc}", ops, [f"invalid:{section}"])


def generic_input_cases(req):
    r = REQS[req]
    for inp, spec in r["inputs"].items():
        if inp == "evaluation_date":
            continue
        list_cases(req, inp)
        fields = parse_fields(spec)
        for fld, sub in fields.items():
            tag = f"{inp}[].{fld}"
            generic_field_cases(req, inp, tag, fld, K[inp][fld])
            if sub:
                sec = f"{inp}[].{fld}"
                for sf in sub:
                    generic_field_cases(req, sec, f"{tag}[].{sf}", sf, K[sec][sf])


def eval_cases(req):
    r = REQS[req]
    if "evaluation_date" not in r["inputs"]:
        for v, d in [("2026-02-30", "not a calendar date"), (None, "null")]:
            base_case(req, f"evaluation_date {v!r} ({d}) is not listed by {req}: not validated (V1), outcome as for "
                           "the compliant site", eval_date=v, covers=["eval:not_listed"])
        base_case(req, f"evaluation_date not supplied; not listed by {req}: outcome as for the compliant site",
                  eval_date=OMIT, covers=["eval:not_listed"])
        return
    for v, d in [("2026-06-31", "not a calendar date"), ("2026/06/30", "not YYYY-MM-DD"), (20260630, "integer"),
                 ("10000-01-01", "beyond 9999-12-31 / not YYYY-MM-DD"), ("0000-12-31", "before 0001-01-01"),
                 (None, "null")]:
        case(req, f"evaluation_date {v!r}: {d} (V2/V3)", outcome=INV, eval_date=v,
             covers=["step:1", "invalid:evaluation_date"])
    case(req, "evaluation_date not supplied with the run (V3)", outcome=INV, eval_date=OMIT,
         covers=["step:1", "invalid:evaluation_date"])
    case(req, "Export contains a key evaluation_date but the run input is absent: the export does not supply it "
              "(conventions.evaluation_call)", outcome=INV, eval_date=OMIT, patch=[add("/evaluation_date", EVAL)],
         covers=["step:1", "invalid:evaluation_date", "call:export_evaluation_date_ignored"])


# ------------------------------------------------------------------ cross-cutting validation patches (V6, V10, V12, V13)

V6_PATCH = {   # each makes a key of the named list non-unique; valid otherwise
    "items": APP("/items", get("items", "BR-50-DEV")),
    "instruments": APP("/instruments", get("instruments", "DL-999")),
    "deviations": APP("/deviations", get("deviations", "DEV-07")),
    "processes": APP("/processes", get("processes", "P-ADC")),
    "batches": APP("/batches", get("batches", "BUF-25-002")),
    "changes": APP("/changes", get("changes", "CHG-03")),
    "products": APP("/products", get("products", "PEP-C")),
    "cleaning_procedures": APP("/cleaning_procedures", get("cleaning_procedures", "CP-02")),
    "cleaning_events": APP("/cleaning_events", get("cleaning_events", "E-06")),
    "equipment_trains": APP("/equipment_trains", get("equipment_trains", "TRAIN-FILL")),
    "cleaning_limits": APP("/cleaning_limits", get("cleaning_limits", "L-OLD")),
    "residue_results": APP("/residue_results", get("residue_results", "R-05")),
    "items[].stages": [*L("items", "BR-500")[1],
                       add(items_ptr("BR-500") + "/stages/-", copy.deepcopy(BASE["items"][4]["stages"][0]))],
    "changes[].impacts": [*L("changes", "CHG-01")[1],
                          add(L("changes", "CHG-01")[0] + "/impacts/-",
                              {"object_type": "item", "object_id": "BR-2000", "revalidation_required": False,
                               "revalidation_approved_date": None, "concurrent_validation_approved_date": None})],
    "cleaning_limits:triple": APP("/cleaning_limits", {**get("cleaning_limits", "L-OLD"), "limit_id": "L-DUP"}),
}

# Reference fields (V10): (tag, field in the requirement's inputs, referenced input, violating patch)
V10_REFS = [
    ("items[].stages[].instrument_ids", "items[].stages[].instrument_ids", "instruments",
     S(ST("BR-2000", "IQ"), instrument_ids=["XX-000"])),
    ("deviations[].object_id:item", "deviations[].object_id", "items", S(L("deviations", "DEV-06"), object_id="NOPE")),
    ("deviations[].stage_id", "deviations[].stage_id", "items[].stages[].stage_id",
     S(L("deviations", "DEV-09"), stage_id="IQOQ")),   # IQOQ exists on CHR-01, not on WFI-01
    ("processes[].item_ids", "processes[].item_ids", "items", S(L("processes", "P-ADC"), item_ids=["BR-500", "NOPE"])),
    ("batches[].process_id", "batches[].process_id", "processes", S(L("batches", "BUF-25-002"), process_id="P-NOPE")),
    ("changes[].impacts[].object_id:item", "changes[].impacts[].object_id", "items",
     S(IM("CHG-05", "item", "BR-500"), object_id="NOPE")),
    ("changes[].impacts[].object_id:process", "changes[].impacts[].object_id", "processes",
     S(IM("CHG-04", "process", "P-MAB1"), object_id="P-NOPE")),
    ("changes[].impacts[].object_id:cleaning_procedure", "changes[].impacts[].object_id", "cleaning_procedures",
     S(IM("CHG-04", "cleaning_procedure", "CP-01"), object_id="CP-NOPE")),
    ("cleaning_procedures[].validated_products", "cleaning_procedures[].validated_products", "products",
     S(L("cleaning_procedures", "CP-02"), validated_products=["MAB-A", "NOPE"])),
    ("cleaning_procedures[].validated_item_ids", "cleaning_procedures[].validated_item_ids", "items",
     S(L("cleaning_procedures", "CP-02"), validated_item_ids=["TANK-05", "NOPE"])),
    ("cleaning_events[].procedure_id", "cleaning_events[].procedure_id", "cleaning_procedures",
     S(L("cleaning_events", "E-05"), procedure_id="CP-NOPE")),
    ("cleaning_events[].item_id", "cleaning_events[].item_id", "items", S(L("cleaning_events", "E-05"), item_id="NOPE")),
    ("cleaning_events[].previous_product", "cleaning_events[].previous_product", "products",
     S(L("cleaning_events", "E-05"), previous_product="NOPE")),
    ("equipment_trains[].products", "equipment_trains[].products", "products",
     S(L("equipment_trains", "TRAIN-FILL"), products=["MAB-A", "NOPE"])),
    ("cleaning_limits[].train_id", "cleaning_limits[].train_id", "equipment_trains",
     S(L("cleaning_limits", "L-OLD"), train_id="TRAIN-NOPE")),
    ("cleaning_limits[].previous_product", "cleaning_limits[].previous_product", "products",
     S(L("cleaning_limits", "L-OLD"), previous_product="NOPE")),
    ("cleaning_limits[].next_product", "cleaning_limits[].next_product", "products",
     S(L("cleaning_limits", "L-OLD"), next_product="NOPE")),
    ("residue_results[].limit_id", "residue_results[].limit_id", "cleaning_limits",
     S(L("residue_results", "R-05"), limit_id="L-NOPE")),
]
# References whose referenced list is NOT listed by some requirements: valid there (V10 last sentence).
V10_UNLISTED = [
    ("deviations[].object_id:process", "deviations[].object_id", "processes",
     S(L("deviations", "DEV-05"), object_id="P-NOPE")),
    ("deviations[].object_id:cleaning_procedure", "deviations[].object_id", "cleaning_procedures",
     S(L("deviations", "DEV-07"), object_id="CP-NOPE")),
    ("changes[].impacts[].object_id:item", "changes[].impacts[].object_id", "items",
     S(IM("CHG-05", "item", "BR-500"), object_id="NOPE")),
    ("changes[].impacts[].object_id:process", "changes[].impacts[].object_id", "processes",
     S(IM("CHG-04", "process", "P-MAB1"), object_id="P-NOPE")),
    ("changes[].impacts[].object_id:cleaning_procedure", "changes[].impacts[].object_id", "cleaning_procedures",
     S(IM("CHG-04", "cleaning_procedure", "CP-01"), object_id="CP-NOPE")),
]

# (event) dates (V12): a patch that sets the field after evaluation_date and violates nothing else
FUT = "2026-07-01"
V12_PATCH = {
    "items[].last_requalification_date": S(L("items", "WFI-01"), last_requalification_date=FUT),
    "items[].stages[].protocol_approved_date": S(ST("BR-500", "IQ"), protocol_approved_date=FUT),
    "items[].stages[].execution_start_date": S(ST("BR-500", "IQ"), execution_start_date=FUT),
    "items[].stages[].execution_end_date": S(ST("BR-500", "IQ"), execution_end_date=FUT),
    "items[].stages[].report_approved_date": S(ST("BR-500", "IQ"), execution_end_date="2026-06-20",
                                               report_approved_date=FUT),
    "items[].stages[].conditional_release_date": S(ST("BR-500", "IQ"), conditional_release_date=FUT),
    "instruments[].calibrations[].calibrated_on": S(CA("TT-101", "2025-08-15"), calibrated_on=FUT),
    "deviations[].closed_date": S(L("deviations", "DEV-06"), closed_date=FUT),
    "processes[].validation_protocol_approved_date": S(L("processes", "P-ADC"), validation_protocol_approved_date=FUT),
    "processes[].validation_start_date": S(L("processes", "P-ADC"), validation_start_date=FUT),
    "processes[].validation_report_approved_date": S(L("processes", "P-ADC"), validation_report_approved_date=FUT),
    "processes[].concurrent_validation_approved_date": S(L("processes", "P-ADC"),
                                                         concurrent_validation_approved_date=FUT),
    "processes[].cpv_plan_approved_date": S(L("processes", "P-ADC"), cpv_plan_approved_date=FUT),
    "processes[].last_cpv_review_date": S(L("processes", "P-ADC"), last_cpv_review_date=FUT),
    "batches[].manufactured_on": S(L("batches", "MAB1-26-009"), manufactured_on=FUT),
    "batches[].released_on": S(L("batches", "MAB1-26-009"), released_on=FUT),
    "changes[].assessment_date": S(L("changes", "CHG-05"), assessment_date=FUT),
    "changes[].change_approval_date": S(L("changes", "CHG-05"), change_approval_date=FUT),
    "changes[].quality_unit_approval_date": S(L("changes", "CHG-05"), quality_unit_approval_date=FUT),
    "changes[].impacts[].revalidation_approved_date": S(IM("CHG-05", "item", "BR-500"), revalidation_approved_date=FUT),
    "changes[].impacts[].concurrent_validation_approved_date": S(IM("CHG-04", "process", "P-MAB1"),
                                                                 concurrent_validation_approved_date=FUT),
    "cleaning_procedures[].validation_report_approved_date": S(L("cleaning_procedures", "CP-02"),
                                                               validation_report_approved_date=FUT),
    "cleaning_events[].cleaned_on": S(L("cleaning_events", "E-05"), cleaned_on=FUT),
}

# V13 constraints: id -> (fields that must all be named, violating patch)
V13 = {
    "stages.start_le_end": (["items[].stages[].execution_start_date", "items[].stages[].execution_end_date"],
                            S(ST("BR-2000", "IQ"), execution_end_date="2022-10-09")),
    "stages.end_only_if_start": (["items[].stages[].execution_start_date", "items[].stages[].execution_end_date"],
                                 S(ST("BR-500", "IQ"), execution_start_date=None, execution_end_date="2026-06-20")),
    "stages.end_le_report": (["items[].stages[].execution_end_date", "items[].stages[].report_approved_date"],
                             S(ST("BR-2000", "IQ"), report_approved_date="2022-10-19")),
    "stages.report_only_if_end": (["items[].stages[].execution_end_date", "items[].stages[].report_approved_date"],
                                  S(ST("BR-500", "IQ"), report_approved_date="2026-06-20")),
    "stages.cycle_type_consistent": (["items[].stages[].cycle_id", "items[].stages[].cycle_type"],
                                     S(ST("BR-2000", "PC1-OQPQ"), cycle_id="RQ-2025")),
    "calibrations.on_le_until": (["instruments[].calibrations[].calibrated_on", "instruments[].calibrations[].valid_until"],
                                 S(CA("TT-101", "2022-09-01"), valid_until="2022-08-31")),
    "deviations.stage_only_if_item": (["deviations[].stage_id", "deviations[].object_type"],
                                      S(L("deviations", "DEV-07"), stage_id="IQ")),
    "deviations.closed_date_iff_closed": (["deviations[].closed_date", "deviations[].status"],
                                          S(L("deviations", "DEV-02"), closed_date="2023-03-01")),
    "batches.manufactured_le_released": (["batches[].manufactured_on", "batches[].released_on"],
                                         S(L("batches", "BUF-25-002"), released_on="2025-05-31")),
    "impacts.concurrent_only_if_process": (["changes[].impacts[].concurrent_validation_approved_date",
                                            "changes[].impacts[].object_type"],
                                           S(IM("CHG-05", "item", "BR-500"),
                                             concurrent_validation_approved_date="2026-06-01")),
    "products.pde_iff_pde": (["products[].pde_mg_per_day", "products[].hbel_basis"],
                             S(L("products", "MAB-A"), pde_mg_per_day="1")),
    "events.ended_by_iff_minutes": (["cleaning_events[].clean_hold_ended_by", "cleaning_events[].clean_hold_minutes"],
                                    S(L("cleaning_events", "E-03"), clean_hold_ended_by="use")),
    "limits.next_differs": (["cleaning_limits[].next_product", "cleaning_limits[].previous_product"],
                            S(L("cleaning_limits", "L-AB"), next_product="MAB-A")),
    "results.rinse_iff_rinse": (["residue_results[].rinse_volume_ml", "residue_results[].sample_type"],
                                S(L("residue_results", "R-01"), rinse_volume_ml="10")),
    "results.measured_iff_not_below": (["residue_results[].measured", "residue_results[].below_loq"],
                                       S(L("residue_results", "R-01"), measured=None)),
    "results.loq_le_measured": (["residue_results[].loq", "residue_results[].measured", "residue_results[].below_loq"],
                                S(L("residue_results", "R-01"), measured="0.5")),
}
V13_SECOND = {   # the other direction of "exactly when" constraints
    "deviations.closed_date_iff_closed": S(L("deviations", "DEV-01"), closed_date=None),
    "products.pde_iff_pde": S(L("products", "MAB-B"), pde_mg_per_day=None),
    "events.ended_by_iff_minutes": S(L("cleaning_events", "E-01"), clean_hold_ended_by=None),
    "results.rinse_iff_rinse": S(L("residue_results", "R-02"), rinse_volume_ml=None),
    "results.measured_iff_not_below": S(L("residue_results", "R-02"), measured="0.05"),
}


def named_paths(req):
    out = set()
    for inp, spec in REQS[req]["inputs"].items():
        out.add(inp)
        fl = parse_fields(spec) or {}
        for f, sub in fl.items():
            out.add(f"{inp}[].{f}")
            for sf in sub or {}:
                out.add(f"{inp}[].{f}[].{sf}")
    return out


def listed_ref(req, target):
    np = named_paths(req)
    if target == "items[].stages[].stage_id":
        return target in np
    return target in REQS[req]["inputs"] and f"{target}[].{KEYS[target]}" in np


def crosscut_cases(req):
    np = named_paths(req)
    for lst, ops in V6_PATCH.items():
        if lst == "items[].stages":
            ok = "items[].stages[].stage_id" in np
        elif lst == "changes[].impacts":
            ok = {"changes[].impacts[].object_type", "changes[].impacts[].object_id"} <= np
        elif lst == "cleaning_limits:triple":
            ok = {"cleaning_limits[].train_id", "cleaning_limits[].previous_product",
                  "cleaning_limits[].next_product"} <= np
        else:
            ok = f"{lst}[].{KEYS[lst]}" in np
        if ok:
            inv(req, f"Key of {lst} not unique (V6)", ops, [f"v6:{lst}"])
    for tag, fld, target, ops in V10_REFS:
        if fld in np and listed_ref(req, target):
            inv(req, f"Reference {fld} does not resolve in {target} (V10)", ops, [f"v10:{tag}"])
    for tag, fld, target, ops in V10_UNLISTED:
        if fld in np and target not in REQS[req]["inputs"]:
            base_case(req, f"Reference {fld} ({tag.split(':')[1]}) does not resolve, but {target} is not listed by "
                           f"{req}: not checked (V10), outcome as for the compliant site", patch=ops,
                      covers=[f"v10u:{tag}"])
    if "evaluation_date" in REQS[req]["inputs"]:
        for fld, ops in V12_PATCH.items():
            if fld in np:
                inv(req, f"(event) date {fld} = {FUT}, after evaluation_date (V12)", ops, [f"v12:{fld}"])
    for cid, (fields, ops) in V13.items():
        if set(fields) <= np:
            inv(req, f"V13 constraint {cid} violated", ops, [f"v13:{cid}"])
            if cid in V13_SECOND:
                inv(req, f"V13 constraint {cid} violated (other direction)", V13_SECOND[cid], [f"v13:{cid}"])


def null_allowed_cases(req):
    """For every named 'or null' field: remove the key in a base element where it is null (missing = null, V3)."""
    for inp, spec in REQS[req]["inputs"].items():
        fl = parse_fields(spec) or {}
        for f, sub in fl.items():
            pairs = [(inp, f, f"{inp}[].{f}", None)]
            for sf in sub or {}:
                pairs.append((f"{inp}[].{f}", sf, f"{inp}[].{f}[].{sf}", f))
            for sec, fld, tag, parent in pairs:
                if "_or_null" not in K[sec][fld] and K[sec][fld] not in ("date_or_null", "id_or_null", "bool_or_null"):
                    continue
                ptr = None
                if parent is None:
                    for i, e in enumerate(BASE[inp]):
                        if e.get(fld) is None:
                            ptr, guard = f"/{inp}/{i}", [test(f"/{inp}/{i}/{KEYS[inp]}", e[KEYS[inp]])]
                            break
                else:
                    for i, e in enumerate(BASE[inp]):
                        for j, s in enumerate(e[parent]):
                            if s.get(fld) is None and ptr is None:
                                ptr = f"/{inp}/{i}/{parent}/{j}"
                                guard = [test(f"/{inp}/{i}/{KEYS[inp]}", e[KEYS[inp]])]
                if ptr is None:
                    continue    # covered by a hand-written case
                base_case(req, f"{tag} key missing where the base has null ('or null', missing key = null, V3): "
                               "outcome as for the compliant site", patch=[*guard, test(f"{ptr}/{fld}", None),
                                                                           rm(f"{ptr}/{fld}")],
                          covers=[f"null_allowed:{tag}"])


V1_UNLISTED = [("processes", None), ("cleaning_limits", "x"), ("items", None), ("products", 5)]


def v1_cases(req):
    listed = set(REQS[req]["inputs"])
    for sec, bad in V1_UNLISTED:
        if sec not in listed:
            base_case(req, f"Unlisted input {sec} is malformed ({bad!r}); ignored (V1)", patch=[rep(f"/{sec}", bad)],
                      covers=["v1:unlisted_ignored"])
            break
    # an unnamed field of a listed list
    for inp, spec in REQS[req]["inputs"].items():
        if inp == "evaluation_date":
            continue
        fl = parse_fields(spec)
        unnamed = [f for f in K[inp] if f not in fl]
        if unnamed:
            f = unnamed[0]
            base_case(req, f"Unnamed field {inp}[].{f} malformed in every element; ignored (V1)",
                      patch=[rep(f"/{inp}/{i}/{f}", {"bad": True}) for i in range(len(BASE[inp]))],
                      covers=["v1:unnamed_field_ignored"])
            return
    raise AssertionError(f"{req}: no unnamed field")


def no_param_cases(req):
    if not REQS[req].get("parameters"):
        base_case(req, "No company parameters supplied: none are needed (V8 applies only to listed parameters)",
                  params={}, covers=["call:params_absent_not_needed"])
        base_case(req, "Unlisted parameters malformed (min_recovery_percent 'x', mapping a list): not read",
                  pset={"min_recovery_percent": "x", "requalification_interval_days_by_class": []},
                  covers=["v1:unlisted_ignored"])


def int_param_cases(req, p, lo, hi, *, at_min, at_max, e2_bad, e3_step):
    case(req, f"{p} absent: parameter_missing (V8, E3)", outcome=PM, pdrop=[p], covers=[e3_step, f"param:{p}:missing"])
    case(req, f"{p} present with value null: treated as absent -> parameter_missing (V8)", outcome=PM, pset={p: None},
         covers=[e3_step, f"param:{p}:null"])
    case(req, "No company parameters at all: parameter_missing", outcome=PM, params={},
         covers=[e3_step, f"param:{p}:missing"])
    for v, tag, d in [(lo - 1, "below_min", f"{lo - 1}, below the range {lo}..{hi}"),
                      (hi + 1, "above_max", f"{hi + 1}, above the range {lo}..{hi}"),
                      (float(PARAMS[p]), "wrong_type", f"{float(PARAMS[p])} (float, not an integer)"),
                      (str(PARAMS[p]), "wrong_type", f"'{PARAMS[p]}' (string)"),
                      (True, "wrong_type", "true (boolean)"), ({"x": 1}, "wrong_type", "a mapping")]:
        case(req, f"{p} = {d}: invalid_input (V8)", outcome=INV, pset={p: v}, covers=[e3_step, f"param:{p}:{tag}"])
    patch, outcome, extra = at_min
    case(req, f"{p} = {lo}: lowest value of the range is valid", outcome=outcome, patch=patch, pset={p: lo},
         covers=[f"param:{p}:min"], **extra)
    patch, outcome, extra = at_max
    case(req, f"{p} = {hi}: highest value of the range is valid", outcome=outcome, patch=patch, pset={p: hi},
         covers=[f"param:{p}:max"], **extra)
    e2p, e2d = e2_bad
    case(req, f"{p} absent and {e2d}: invalid_input (E2 before E3)", outcome=INV, patch=e2p, pdrop=[p],
         covers=["step:1", "e2:before_e3"])
    case(req, f"{p} null and {e2d}: invalid_input (E2 before E3)", outcome=INV, patch=e2p, pset={p: None},
         covers=["step:1", f"param:{p}:null_after_e2"])
    case(req, "Export contains a key company_parameters but the parameters are not supplied with the run: "
              "parameter_missing (conventions.evaluation_call)", outcome=PM, params={},
         patch=[add("/company_parameters", copy.deepcopy(PARAMS))],
         covers=[f"param:{p}:missing", "call:export_company_parameters_ignored"])


def impl_null_case(req):
    if "changes[].implementation_date" in named_paths(req):
        base_case(req, "CHG-05 implementation_date null (not scheduled): not implemented, outcome as for the compliant "
                       "site", patch=S(L("changes", "CHG-05"), implementation_date=None),
                  covers=["null_allowed:changes[].implementation_date"])


def finish(req):
    impl_null_case(req)
    generic_input_cases(req)
    crosscut_cases(req)
    null_allowed_cases(req)
    eval_cases(req)
    v1_cases(req)
    no_param_cases(req)


# ====================================================================== input self-check (V1-V17)
# Validates a case's export against the register's validation rules for ONE requirement (only the inputs it lists and
# the fields it names, V1). It decides nothing but "well-formed or not"; it is used to assert that every case expecting
# a rule-step outcome has a well-formed input, and that every invalid_input case is ill-formed (unless its cause is a
# parameter, the run input or a rule-step condition, named by its tags).

DEC_RE = re.compile(r"^(0|[1-9][0-9]{0,8})(\.[0-9]{1,6})?$")
COVERS_OK = [{"iq"}, {"oq"}, {"pq"}, {"iq", "oq"}, {"oq", "pq"}, {"iq", "oq", "pq"}]


def _model_desc():
    out = {}

    def walk(prefix, tmpl):
        for k, v in tmpl.items():
            if isinstance(v, list):
                walk(f"{prefix}[].{k}", v[0])
            else:
                out[f"{prefix}[].{k}"] = str(v)
    for sec, lst in REG["conventions"]["export_model"].items():
        walk(sec, lst[0])
    return out


MODEL = _model_desc()


def _is_date(v):
    if not isinstance(v, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return False
    try:
        dt.date.fromisoformat(v)
    except ValueError:
        return False
    return v >= "0001-01-01"


def _is_id(v):
    return isinstance(v, str) and v != "" and "/" not in v


def _kind_ok(kind, v):
    nullable = "_or_null" in kind
    if v is None:
        return nullable
    base = kind.replace("_or_null", "")
    if base == "id":
        return _is_id(v)
    if base == "nonempty":
        return isinstance(v, str) and v != ""
    if base == "bool":
        return isinstance(v, bool)
    if base.startswith("enum"):
        return isinstance(v, str) and v in VOC[base.split(":")[1]]
    if base == "date":
        return _is_date(v)
    if base in ("int0", "int1"):
        return isinstance(v, int) and not isinstance(v, bool) and v >= (0 if base == "int0" else 1)
    if base.startswith("dec"):
        return isinstance(v, str) and bool(DEC_RE.match(v)) and (not base.startswith("dec_gt0") or Fr(v) > 0)
    if base == "idlist":
        return isinstance(v, list) and all(_is_id(e) for e in v)
    if base == "covers":
        return (isinstance(v, list) and len(v) >= 1 and all(isinstance(e, str) for e in v)
                and set(v) in COVERS_OK)
    raise ValueError(kind)


REFS = [("items[].stages[].instrument_ids", "instruments"), ("processes[].item_ids", "items"),
        ("batches[].process_id", "processes"), ("cleaning_procedures[].validated_products", "products"),
        ("cleaning_procedures[].validated_item_ids", "items"), ("cleaning_events[].procedure_id", "cleaning_procedures"),
        ("cleaning_events[].item_id", "items"), ("cleaning_events[].previous_product", "products"),
        ("equipment_trains[].products", "products"), ("cleaning_limits[].train_id", "equipment_trains"),
        ("cleaning_limits[].previous_product", "products"), ("cleaning_limits[].next_product", "products"),
        ("residue_results[].limit_id", "cleaning_limits")]
TYPE_LIST = {"item": "items", "process": "processes", "cleaning_procedure": "cleaning_procedures"}


def _elements(export, path):
    """'items[].stages' -> [(parent_item, stage), ...]; 'items' -> [(None, item), ...]"""
    parts = path.split("[].")
    out = [(None, e) for e in export[parts[0]]]
    if len(parts) == 2:
        out = [(p, s) for _, p in out for s in p[parts[1]]]
    return out


def validation_errors(req, export, eval_date):  # noqa: C901
    r = REQS[req]
    np = named_paths(req)
    errs = []
    inputs = r["inputs"]
    if "evaluation_date" in inputs and not _is_date(eval_date if eval_date is not OMIT else None):
        return ["evaluation_date"]
    # V2-V5, V11, V14, V15: types of every named field of every element
    for inp, spec in inputs.items():
        if inp == "evaluation_date":
            continue
        lst = export.get(inp)
        if not isinstance(lst, list) or not all(isinstance(e, dict) for e in lst):
            return [f"{inp}: not a list of objects"]
        for f, sub in parse_fields(spec).items():
            kind = K[inp][f]
            for e in lst:
                v = e.get(f)
                if kind == "objlist":
                    if not isinstance(v, list) or not all(isinstance(s, dict) for s in v):
                        return [f"{inp}[].{f}: not a list of objects"]
                    for s in v:
                        for sf in sub:
                            if not _kind_ok(K[f"{inp}[].{f}"][sf], s.get(sf)):
                                errs.append(f"{inp}[].{f}[].{sf} = {s.get(sf)!r}")
                elif not _kind_ok(kind, v):
                    errs.append(f"{inp}[].{f} = {v!r}")
    if errs:
        return errs
    export = copy.deepcopy(export)    # missing key = null (V3) for every named field
    for inp, spec in inputs.items():
        if inp == "evaluation_date":
            continue
        for f, sub in parse_fields(spec).items():
            for e in export[inp]:
                e.setdefault(f, None)
                for s in (e[f] if sub else []):
                    for sf in sub:
                        s.setdefault(sf, None)
    # V6 keys
    for lst, key in KEYS.items():
        if f"{lst}[].{key}" in np:
            ids = [e[key] for e in export[lst]]
            if len(ids) != len(set(ids)):
                errs.append(f"V6 {lst}")
    if "items[].stages[].stage_id" in np:
        for it in export["items"]:
            ids = [s["stage_id"] for s in it["stages"]]
            if len(ids) != len(set(ids)):
                errs.append("V6 stages")
    if {"changes[].impacts[].object_type", "changes[].impacts[].object_id"} <= np:
        for ch in export["changes"]:
            ids = [(i["object_type"], i["object_id"]) for i in ch["impacts"]]
            if len(ids) != len(set(ids)):
                errs.append("V6 impacts")
    if {"cleaning_limits[].train_id", "cleaning_limits[].previous_product", "cleaning_limits[].next_product"} <= np:
        t = [(e["train_id"], e["previous_product"], e["next_product"]) for e in export["cleaning_limits"]]
        if len(t) != len(set(t)):
            errs.append("V6 limit triple")

    # V10 references
    def keys_of(lst):
        return {e[KEYS[lst]] for e in export[lst]} if lst in inputs and f"{lst}[].{KEYS[lst]}" in np else None
    for fld, target in REFS:
        known = keys_of(target)
        if fld in np and known is not None:
            sec, name = fld.rsplit("[].", 1)
            for _, e in _elements(export, sec):
                vals = e[name] if isinstance(e[name], list) else [e[name]]
                errs += [f"V10 {fld} {v}" for v in vals if v not in known]
    for sec in ("deviations", "changes[].impacts"):
        fld = f"{sec}[].object_id"
        if fld in np and f"{sec}[].object_type" in np:
            for _, e in _elements(export, sec):
                known = keys_of(TYPE_LIST[e["object_type"]])
                if known is not None and e["object_id"] not in known:
                    errs.append(f"V10 {fld} {e['object_id']}")
    if "deviations[].stage_id" in np and "items[].stages[].stage_id" in np:
        stages = {it["item_id"]: {s["stage_id"] for s in it["stages"]} for it in export["items"]}
        for d in export["deviations"]:
            if d["stage_id"] is not None and d["object_type"] == "item" and \
                    d["stage_id"] not in stages.get(d["object_id"], set()):
                errs.append(f"V10 stage_id {d['stage_id']}")
    # V12 (event) dates
    if "evaluation_date" in inputs:
        for path in np:
            if "(event)" in MODEL.get(path, ""):
                sec, name = path.rsplit("[].", 1)
                for _, e in _elements(export, sec):
                    if e[name] is not None and e[name] > eval_date:
                        errs.append(f"V12 {path} {e[name]}")

    # V13
    def has(*fs):
        return set(fs) <= np
    S_ = "items[].stages[]."
    if "items" in inputs and "items[].stages" in np:
        for it in export["items"]:
            ctype = {}
            for s in it["stages"]:
                if has(S_ + "execution_start_date", S_ + "execution_end_date"):
                    if s["execution_end_date"] is not None and (s["execution_start_date"] is None or
                                                               s["execution_start_date"] > s["execution_end_date"]):
                        errs.append("V13 start/end")
                if has(S_ + "execution_end_date", S_ + "report_approved_date"):
                    if s["report_approved_date"] is not None and (s["execution_end_date"] is None or
                                                                 s["execution_end_date"] > s["report_approved_date"]):
                        errs.append("V13 end/report")
                if has(S_ + "cycle_id", S_ + "cycle_type"):
                    if ctype.setdefault(s["cycle_id"], s["cycle_type"]) != s["cycle_type"]:
                        errs.append("V13 cycle_type")
            if has(S_ + "cycle_id", S_ + "cycle_type", S_ + "superseded"):
                if len({s["cycle_id"] for s in it["stages"] if not s["superseded"] and s["cycle_type"] == "initial"}) > 1:
                    errs.append("V16")
            if has("items[].pq_required", "items[].pq_with_process_validation", S_ + "cycle_type", S_ + "superseded",
                   S_ + "covers") and it["pq_required"] and it["pq_with_process_validation"]:
                if any(not s["superseded"] and s["cycle_type"] == "initial" and {"oq", "pq"} <= set(s["covers"])
                       for s in it["stages"]):
                    errs.append("V17")
    if has("instruments[].calibrations[].calibrated_on", "instruments[].calibrations[].valid_until"):
        for _, c in _elements(export, "instruments[].calibrations"):
            if c["calibrated_on"] > c["valid_until"]:
                errs.append("V13 calibration")
    if "deviations" in inputs:
        for d in export["deviations"]:
            if has("deviations[].stage_id", "deviations[].object_type") and d["stage_id"] is not None \
                    and d["object_type"] != "item":
                errs.append("V13 deviation stage")
            if has("deviations[].closed_date", "deviations[].status") and \
                    (d["closed_date"] is not None) != (d["status"] == "closed"):
                errs.append("V13 closed_date")
    if has("batches[].manufactured_on", "batches[].released_on"):
        for b in export["batches"]:
            if b["released_on"] is not None and b["manufactured_on"] > b["released_on"]:
                errs.append("V13 batch dates")
    if has("changes[].impacts[].concurrent_validation_approved_date", "changes[].impacts[].object_type"):
        for _, i in _elements(export, "changes[].impacts"):
            if i["concurrent_validation_approved_date"] is not None and i["object_type"] != "process":
                errs.append("V13 impact concurrent")
    if has("products[].pde_mg_per_day", "products[].hbel_basis"):
        for p in export["products"]:
            if (p["pde_mg_per_day"] is not None) != (p["hbel_basis"] == "pde"):
                errs.append("V13 pde")
    if has("cleaning_events[].clean_hold_ended_by", "cleaning_events[].clean_hold_minutes"):
        for e in export["cleaning_events"]:
            if (e["clean_hold_ended_by"] is not None) != (e["clean_hold_minutes"] is not None):
                errs.append("V13 ended_by")
    if has("cleaning_limits[].next_product", "cleaning_limits[].previous_product"):
        for lim in export["cleaning_limits"]:
            if lim["next_product"] == lim["previous_product"]:
                errs.append("V13 next differs")
    if "residue_results" in inputs:
        for x in export["residue_results"]:
            if has("residue_results[].rinse_volume_ml", "residue_results[].sample_type") and \
                    (x["rinse_volume_ml"] is not None) != (x["sample_type"] == "rinse"):
                errs.append("V13 rinse volume")
            if has("residue_results[].measured", "residue_results[].below_loq") and \
                    (x["measured"] is not None) != (x["below_loq"] is False):
                errs.append("V13 measured")
            if has("residue_results[].loq", "residue_results[].measured", "residue_results[].below_loq") and \
                    x["below_loq"] is False and x["measured"] is not None and Fr(x["loq"]) > Fr(x["measured"]):
                errs.append("V13 loq <= measured")
    return errs


# invalid_input causes that are not ill-formed export input (parameters, run input, rule-step conditions)
NON_EXPORT_INV = ("param:", "invalid:evaluation_date", "overflow:invalid", "extra:area_exceeds_shared",
                  "e3:invalid_before_missing")


SELF_ERRORS: list[str] = []


def self_check(c):
    from annex15_case_inputs import materialise, MISSING
    export, ev, _ = materialise(c)
    errs = validation_errors(c["requirement"], export, OMIT if ev is MISSING else ev)
    o = c["expected"]["outcome"]
    if o != INV:
        if errs:
            SELF_ERRORS.append(f"{c['id']} ({c['description'][:70]}): expects {o} but the input is ill-formed: {errs[:3]}")
    elif not any(t.startswith(NON_EXPORT_INV) for t in c["covers"]):
        if not errs:
            SELF_ERRORS.append(f"{c['id']} ({c['description'][:70]}): expects invalid_input but the export is well-formed")


# ====================================================================== requirements
# Baseline (compliant_site.yaml, evaluation_date 2026-06-30, fixture parameters) is compliant for every requirement;
# each requirement's baseline was traced by hand through its rule steps (see the first case's description).

ALL_STAGES = [(i, j) for i, it in enumerate(BASE["items"]) for j, _ in enumerate(it["stages"])]

# ---------------------------------------------------------------- A15-QS-01
R = "A15-QS-01"
case(R, "Compliant site. Active started stages ordered within their cycles: BR-2000 IQ->OQ->PQ (OQ-A superseded, "
        "ignored), CHR-01 combined IQOQ then PQ, WFI-01 PQ started 2022-04-10 after the conditional release of OQ "
        "(2022-04-08); partial requalification RQ-2025 (OQ only) and post-change cycles (OQ+PQ; PQ only)",
     outcome=C, covers=["step:2", "step:3", "step:4", "d1:combined", "d1:conditional_release", "d20:partial_cycle"])
case(R, "No stages at all: S empty -> not_applicable", outcome=NA,
     patch=[rep(f"/items/{i}/stages", []) for i in range(len(BASE["items"]))], covers=["step:2"])
case(R, "items is an empty list (V4 allows it): not_applicable", outcome=NA, patch=[rep("/items", [])],
     covers=["step:2", "v4:empty_list_ok"])
case(R, "Every stage superseded: no active started stage -> not_applicable (D20)", outcome=NA,
     patch=[rep(f"/items/{i}/stages/{j}/superseded", True) for i, j in ALL_STAGES], covers=["step:2", "d20:superseded_ignored"])
case(R, "No stage started (all execution dates and reports null): not_applicable. WFI-01 OQ keeps its conditional "
        "release 2022-04-08 on a stage that has not started: valid only under D32's current behaviour C", outcome=NA,
     patch=[op for i, j in ALL_STAGES for op in (rep(f"/items/{i}/stages/{j}/execution_start_date", None),
                                                 rep(f"/items/{i}/stages/{j}/execution_end_date", None),
                                                 rep(f"/items/{i}/stages/{j}/report_approved_date", None))],
     covers=["step:2", "null_allowed:items[].stages[].execution_start_date", "d32:current",
             "null_allowed:items[].stages[].execution_end_date", "null_allowed:items[].stages[].report_approved_date"])
case(R, "BR-2000 IQ report approved 2022-11-07, the day OQ starts: released on the start day (<=) -> compliant",
     outcome=C, patch=S(ST("BR-2000", "IQ"), report_approved_date="2022-11-07"), covers=["step:3", "step:4", "boundary:at"])
case(R, "BR-2000 IQ report approved 2022-11-08, one day after OQ started 2022-11-07 -> BR-2000/OQ",
     outcome=NC, f=["BR-2000/OQ"], patch=S(ST("BR-2000", "IQ"), report_approved_date="2022-11-08"),
     covers=["step:3", "step:4", "boundary:above"])
case(R, "BR-2000 IQ report approved 2022-11-06, one day before OQ started -> compliant", outcome=C,
     patch=S(ST("BR-2000", "IQ"), report_approved_date="2022-11-06"), covers=["step:3", "boundary:below"])
case(R, "BR-2000 IQ report null (no release): OQ and PQ both started without IQ released", outcome=NC,
     f=["BR-2000/OQ", "BR-2000/PQ"], patch=S(ST("BR-2000", "IQ"), report_approved_date=None), covers=["step:3", "step:4"])
case(R, "BR-2000 IQ and OQ reports null: PQ fails for iq and oq but gives one finding (each stage at most one)",
     outcome=NC, f=["BR-2000/OQ", "BR-2000/PQ"],
     patch=[*S(ST("BR-2000", "IQ"), report_approved_date=None), *S(ST("BR-2000", "OQ"), report_approved_date=None)],
     covers=["step:3", "extra:one_finding_per_stage"])
case(R, "WFI-01 OQ conditional release 2022-04-10 = PQ start: release_date = earlier of report and conditional "
        "release (D1) -> compliant", outcome=C, patch=S(ST("WFI-01", "OQ"), conditional_release_date="2022-04-10"),
     covers=["step:3", "d1:conditional_release", "boundary:at"])
case(R, "WFI-01 OQ conditional release 2022-04-11, one day after PQ start 2022-04-10, report 2022-04-20 -> WFI-01/PQ",
     outcome=NC, f=["WFI-01/PQ"], patch=S(ST("WFI-01", "OQ"), conditional_release_date="2022-04-11"),
     covers=["step:3", "step:4", "d1:conditional_release", "boundary:above"])
case(R, "WFI-01 OQ without conditional release: report 2022-04-20 after PQ start 2022-04-10 -> WFI-01/PQ", outcome=NC,
     f=["WFI-01/PQ"], patch=S(ST("WFI-01", "OQ"), conditional_release_date=None), covers=["step:3", "d1:conditional_release"])
case(R, "D32 open, current behaviour C: WFI-01 OQ conditional release 2022-03-01 before its own execution start "
        "2022-03-15 is not checked -> compliant", outcome=C,
     patch=S(ST("WFI-01", "OQ"), conditional_release_date="2022-03-01"), covers=["step:3", "d32:current"])
case(R, "D32 open, current behaviour C: WFI-01 OQ conditional release 2022-03-20, after start and before end "
        "2022-04-05 -> compliant", outcome=C, patch=S(ST("WFI-01", "OQ"), conditional_release_date="2022-03-20"),
     covers=["step:3", "d32:current"])
case(R, "D32 open, current behaviour C: WFI-01 OQ conditional release 2022-04-25 after its own report 2022-04-20 is "
        "valid; release_date = report 2022-04-20 > PQ start -> WFI-01/PQ", outcome=NC, f=["WFI-01/PQ"],
     patch=S(ST("WFI-01", "OQ"), conditional_release_date="2022-04-25"), covers=["step:3", "d32:current"])
case(R, "D32 open, current behaviour C: WFI-01 OQ never started (dates and report null) but conditionally released "
        "2022-04-08: valid; OQ not in S; PQ k=oq uses release 2022-04-08 <= 2022-04-10 -> compliant", outcome=C,
     patch=S(ST("WFI-01", "OQ"), execution_start_date=None, execution_end_date=None, report_approved_date=None,
             conditional_release_date="2022-04-08"), covers=["step:3", "d32:current"])
case(R, "D32 open, current behaviour C: BR-500 IQ (not finished) conditionally released 2026-06-20 -> compliant",
     outcome=C, patch=S(ST("BR-500", "IQ"), conditional_release_date="2026-06-20"), covers=["step:3", "d32:current"])
case(R, "BR-2000 qualified in one combined IQ/OQ/PQ stage (IC-07): no release between combined levels -> compliant",
     outcome=C, patch=[*L("items", "BR-2000")[1], rep(items_ptr("BR-2000") + "/stages", [
         stage_obj("IQOQPQ", covers=["iq", "oq", "pq"], protocol="2022-10-01", start="2022-10-10", end="2023-01-31",
                   report="2023-02-15")])], covers=["step:3", "d1:combined"])
WFI_OQPQ = [*L("items", "WFI-01")[1], rep(items_ptr("WFI-01") + "/stages/1/covers", ["oq", "pq"]),
            test(items_ptr("WFI-01") + "/stages/2/stage_id", "PQ"), rm(items_ptr("WFI-01") + "/stages/2")]
case(R, "WFI-01 combined OQ+PQ stage (covers [oq, pq], start 2022-03-15) after IQ report 2022-03-10 -> compliant "
        "(lowest level oq needs iq released)", outcome=C, patch=WFI_OQPQ, covers=["step:3", "d1:combined"])
case(R, "WFI-01 combined OQ+PQ stage starts 2022-03-09, before IQ report 2022-03-10 -> WFI-01/OQ", outcome=NC,
     f=["WFI-01/OQ"], patch=[*WFI_OQPQ, rep(items_ptr("WFI-01") + "/stages/0/execution_end_date", "2022-02-25"),
                             rep(items_ptr("WFI-01") + "/stages/1/execution_start_date", "2022-03-09")],
     covers=["step:3", "d1:combined"])
RQ_PQ = lambda start: APP(items_ptr("BR-2000") + "/stages", stage_obj(  # noqa: E731
    "RQ25-PQ", cycle_id="RQ-2025", cycle_type="requalification", covers=["pq"], protocol="2025-08-20", start=start,
    end="2025-09-20", report="2025-09-25"))
case(R, "Requalification RQ-2025 adds PQ starting 2025-09-12, before RQ25-OQ report 2025-09-15: order is checked "
        "within the cycle (D20) -> BR-2000/RQ25-PQ", outcome=NC, f=["BR-2000/RQ25-PQ"], patch=RQ_PQ("2025-09-12"),
     covers=["step:3", "d20:order_within_cycle"])
case(R, "Requalification RQ-2025 PQ starting 2025-09-15, the day RQ25-OQ is released; iq not in the cycle counts as "
        "satisfied (partial cycle, D20) -> compliant", outcome=C, patch=RQ_PQ("2025-09-15"),
     covers=["step:3", "d20:partial_cycle", "d20:order_within_cycle"])
case(R, "BR-2000 RQ25-OQ re-typed post_change: a partial post-change cycle (OQ only) -> compliant", outcome=C,
     patch=S(ST("BR-2000", "RQ25-OQ"), cycle_type="post_change"), covers=["step:3", "d20:partial_cycle"])
case(R, "BR-2000 IQ stage removed: the initial cycle has no iq stage; OQ and PQ (initial) are findings (D20: the "
        "initial cycle must be complete)", outcome=NC, f=["BR-2000/OQ", "BR-2000/PQ"], patch=DEL(ST("BR-2000", "IQ")),
     covers=["step:3", "d20:initial_complete"])
case(R, "BR-2000 OQ moved to cycle RQ-2025 (requalification): the initial PQ has no active oq stage in its own cycle "
        "(OQ-A superseded) -> BR-2000/PQ (D20)", outcome=NC, f=["BR-2000/PQ"],
     patch=S(ST("BR-2000", "OQ"), cycle_id="RQ-2025", cycle_type="requalification"),
     covers=["step:3", "d20:initial_complete", "d20:cycle_scope"])
case(R, "BR-2000 OQ superseded: the only remaining oq stage of INIT (OQ-A) is superseded too -> BR-2000/PQ",
     outcome=NC, f=["BR-2000/PQ"], patch=S(ST("BR-2000", "OQ"), superseded=True),
     covers=["step:3", "d20:superseded_ignored"])
case(R, "Superseded OQ-A started 2022-10-25, before IQ release 2022-11-01: superseded stages are not checked -> "
        "compliant", outcome=C, patch=S(ST("BR-2000", "OQ-A"), execution_start_date="2022-10-25"),
     covers=["step:3", "d20:superseded_ignored"])
case(R, "BR-2000 gets a second active initial IQ (IQ2, started, no report): P for iq contains an unreleased stage -> "
        "OQ and PQ are findings", outcome=NC, f=["BR-2000/OQ", "BR-2000/PQ"],
     patch=APP(items_ptr("BR-2000") + "/stages", stage_obj("IQ2", covers=["iq"], protocol="2022-10-01",
                                                          start="2022-10-21")),
     covers=["step:3", "extra:any_provider_unreleased"])
case(R, "WFI-01 IQ removed: the INIT IQ stages of other items do not count (cycle_id scoped to the item) -> WFI-01/OQ "
        "and WFI-01/PQ", outcome=NC, f=["WFI-01/OQ", "WFI-01/PQ"], patch=DEL(ST("WFI-01", "IQ")),
     covers=["step:3", "d20:cycle_scope"])
case(R, "Two items fail: findings sorted by code point", outcome=NC, f=["BR-2000/OQ", "WFI-01/PQ"],
     patch=[*S(ST("WFI-01", "OQ"), conditional_release_date=None), *S(ST("BR-2000", "IQ"), report_approved_date="2022-11-08")],
     covers=["step:4"])
case(R, "CHR-01 initial IQOQ covers [iq, oq, pq] although CHR-01 has PQ with process validation: V17 needs "
        "pq_required and pq_with_process_validation, which A15-QS-01 does not name -> not checked; compliant",
     outcome=C, patch=S(ST("CHR-01", "IQOQ"), covers=["iq", "oq", "pq"]), covers=["step:3", "v17:not_checked"])
case(R, "BR-2000 PQ in a second initial cycle INIT-2: two active initial cycle_ids in one item (V16)", outcome=INV,
     patch=S(ST("BR-2000", "PQ"), cycle_id="INIT-2"), covers=["step:1", "v16:one_initial_cycle"])
case(R, "BR-500 initial qualification redone under INIT-2 with the old INIT stage superseded: valid (V16) -> "
        "compliant", outcome=C,
     patch=[*S(ST("BR-500", "IQ"), superseded=True),
            *APP(items_ptr("BR-500") + "/stages", stage_obj("IQ-R", cycle_id="INIT-2", protocol="2026-06-12",
                                                          start="2026-06-15"))],
     covers=["step:3", "v16:superseded_old_cycle_ok"])
case(R, "CHR-01 post-change cycle renamed RQ-2025 (type post_change) while BR-2000 has RQ-2025 of type "
        "requalification: cycle_ids are scoped to the item (V13) -> compliant", outcome=C,
     patch=S(ST("CHR-01", "PC2-PQ"), cycle_id="RQ-2025"), covers=["step:3", "v13:cycle_type_scoped_ok"])
case(R, "BR-2000 OQ covers [oq, oq]: duplicates ignored (V5 sets) -> compliant", outcome=C,
     patch=S(ST("BR-2000", "OQ"), covers=["oq", "oq"]), covers=["step:3", "v5:duplicates_ok"])
case(R, "BR-500 IQ started on evaluation_date (event date == evaluation_date is valid, V12) -> compliant", outcome=C,
     patch=S(ST("BR-500", "IQ"), execution_start_date=EVAL, protocol_approved_date="2026-06-01"),
     covers=["step:3", "v12:at"])
case(R, "BR-2000 IQ execution end == start and report == end (V13 equality allowed) -> compliant", outcome=C,
     patch=S(ST("BR-2000", "IQ"), execution_end_date="2022-10-10", report_approved_date="2022-10-10"),
     covers=["step:3", "v13:equal_ok"])
case(R, "Unnamed field protocol_approved_date 'x' in a stage: ignored (V1) -> compliant", outcome=C,
     patch=S(ST("BR-2000", "IQ"), protocol_approved_date="x"), covers=["v1:unnamed_field_ignored"])
inv(R, "Invalid covers in a superseded stage (every element is validated)", S(ST("BR-2000", "OQ-A"), covers=["iq", "pq"]),
    ["invalid:items[].stages[].covers", "v15:covers_contiguous", "extra:out_of_scope_element_validated"])
inv(R, "Invalid stage field in BR-50-DEV-like item not in use: BR-500 IQ cycle_type 'Initial'",
    S(ST("BR-500", "IQ"), cycle_type="Initial"), ["invalid:items[].stages[].cycle_type",
                                                   "extra:out_of_scope_element_validated"])
finish(R)

# ---------------------------------------------------------------- A15-QS-02
R = "A15-QS-02"
case(R, "Compliant site: every started stage (superseded OQ-A included) has its protocol approved on or before its "
        "start", outcome=C, covers=["step:2", "step:3", "step:4"])
case(R, "No stages: not_applicable", outcome=NA, patch=[rep(f"/items/{i}/stages", []) for i in range(len(BASE["items"]))],
     covers=["step:2"])
case(R, "One item with one stage, not started, protocol null: not_applicable", outcome=NA,
     patch=[rep("/items", [{"item_id": "X-1", "stages": [{"stage_id": "S1", "protocol_approved_date": None,
                                                         "execution_start_date": None}]}])],
     covers=["step:2", "null_allowed:items[].stages[].protocol_approved_date",
             "null_allowed:items[].stages[].execution_start_date"])
case(R, "BR-2000 IQ protocol approved 2022-10-11, one day after start 2022-10-10 -> BR-2000/IQ", outcome=NC,
     f=["BR-2000/IQ"], patch=S(ST("BR-2000", "IQ"), protocol_approved_date="2022-10-11"), covers=["step:3", "boundary:above"])
case(R, "BR-2000 IQ protocol approved on the start day 2022-10-10 -> compliant", outcome=C,
     patch=S(ST("BR-2000", "IQ"), protocol_approved_date="2022-10-10"), covers=["step:3", "boundary:at"])
case(R, "BR-2000 IQ protocol null, stage started -> BR-2000/IQ", outcome=NC, f=["BR-2000/IQ"],
     patch=S(ST("BR-2000", "IQ"), protocol_approved_date=None), covers=["step:3", "step:4"])
case(R, "Superseded OQ-A protocol 2022-11-03 after its start 2022-11-02: superseded stages are included -> "
        "BR-2000/OQ-A", outcome=NC, f=["BR-2000/OQ-A"],
     patch=S(ST("BR-2000", "OQ-A"), protocol_approved_date="2022-11-03"), covers=["step:3", "extra:superseded_included"])
case(R, "BR-500 IQ not started and protocol null: not in S -> compliant", outcome=C,
     patch=S(ST("BR-500", "IQ"), execution_start_date=None, protocol_approved_date=None), covers=["step:3"])
case(R, "Two findings sorted by code point", outcome=NC, f=["BR-2000/PQ", "CHR-01/IQOQ"],
     patch=[*S(ST("CHR-01", "IQOQ"), protocol_approved_date="2023-11-07"), *S(ST("BR-2000", "PQ"), protocol_approved_date=None)],
     covers=["step:3", "step:4"])
case(R, "Execution end before start in BR-2000 IQ: execution_end_date is not named by A15-QS-02, V13 not checked -> "
        "compliant", outcome=C, patch=S(ST("BR-2000", "IQ"), execution_end_date="2022-10-01"),
     covers=["step:3", "v13:not_all_named"])
case(R, "BR-500 IQ protocol approved on evaluation_date 2026-06-30, after its start 2026-06-10 -> BR-500/IQ",
     outcome=NC, f=["BR-500/IQ"], patch=S(ST("BR-500", "IQ"), protocol_approved_date=EVAL), covers=["step:3", "v12:at"])
case(R, "Same stage_id in different items is allowed (V6 within an item only); baseline has IQ in three items",
     outcome=C, covers=["step:3", "v6:stage_id_scoped_ok"])
finish(R)

# ---------------------------------------------------------------- A15-QS-03
R = "A15-QS-03"
case(R, "Compliant site: DEV-01 critical closed before report; DEV-02 minor open justified; DEV-03 major closed after "
        "the report but justified; DEV-09 minor closed on the report day; DEV-04 on a stage without report ignored",
     outcome=C, covers=["step:2", "step:3", "step:4", "step:5", "d4:major_minor_justified"])
case(R, "No deviations: not_applicable", outcome=NA, patch=[rep("/deviations", [])], covers=["step:2"])
case(R, "Only DEV-04 (stage without report) and DEV-05 (process): D empty -> not_applicable", outcome=NA,
     patch=[rep("/deviations", [get("deviations", "DEV-04"), get("deviations", "DEV-05")])], covers=["step:2"])
case(R, "DEV-01 (critical) closed 2022-12-02, one day after OQ report 2022-12-01 -> BR-2000/OQ/DEV-01", outcome=NC,
     f=["BR-2000/OQ/DEV-01"], patch=S(L("deviations", "DEV-01"), closed_date="2022-12-02"),
     covers=["step:3", "step:4", "step:5", "boundary:above"])
case(R, "DEV-01 (critical) closed on the report day 2022-12-01 -> compliant", outcome=C,
     patch=S(L("deviations", "DEV-01"), closed_date="2022-12-01"), covers=["step:3", "boundary:at"])
case(R, "DEV-01 critical closed late but justified_in_report: critical must be closed (D4) -> finding", outcome=NC,
     f=["BR-2000/OQ/DEV-01"], patch=S(L("deviations", "DEV-01"), closed_date="2022-12-02", justified_in_report=True),
     covers=["step:4", "d4:critical_closed_required"])
case(R, "DEV-01 critical still open -> finding", outcome=NC, f=["BR-2000/OQ/DEV-01"],
     patch=S(L("deviations", "DEV-01"), status="open", closed_date=None), covers=["step:4", "d4:critical_closed_required"])
case(R, "DEV-03 major closed after the report and not justified -> CHR-01/IQOQ/DEV-03", outcome=NC,
     f=["CHR-01/IQOQ/DEV-03"], patch=S(L("deviations", "DEV-03"), justified_in_report=False), covers=["step:4"])
case(R, "DEV-03 major closed on the report day, not justified -> compliant", outcome=C,
     patch=S(L("deviations", "DEV-03"), justified_in_report=False, closed_date="2023-12-15"), covers=["step:3", "step:4"])
case(R, "DEV-02 minor open and not justified -> BR-2000/PQ/DEV-02", outcome=NC, f=["BR-2000/PQ/DEV-02"],
     patch=S(L("deviations", "DEV-02"), justified_in_report=False), covers=["step:4"])
case(R, "DEV-03 major open and justified (D4) -> compliant", outcome=C,
     patch=S(L("deviations", "DEV-03"), status="open", closed_date=None), covers=["step:4", "d4:major_minor_justified"])
case(R, "DEV-08 (CHR-01, stage_id null) open critical: not raised in a stage -> compliant", outcome=C,
     patch=S(L("deviations", "DEV-08"), classification="critical"), covers=["step:2"])
case(R, "BR-500 IQ finished and reported 2026-06-25: DEV-04 (critical, open) now in D -> BR-500/IQ/DEV-04",
     outcome=NC, f=["BR-500/IQ/DEV-04"],
     patch=S(ST("BR-500", "IQ"), execution_end_date="2026-06-20", report_approved_date="2026-06-25"), covers=["step:4"])
case(R, "Two findings sorted by code point", outcome=NC, f=["BR-2000/OQ/DEV-01", "CHR-01/IQOQ/DEV-03"],
     patch=[*S(L("deviations", "DEV-01"), status="open", closed_date=None),
            *S(L("deviations", "DEV-03"), justified_in_report=False)], covers=["step:5"])
case(R, "DEV-06 (WFI-01, no stage) closed on evaluation_date (V12 equality) -> compliant", outcome=C,
     patch=S(L("deviations", "DEV-06"), closed_date=EVAL), covers=["step:3", "v12:at"])
case(R, "Deviation on superseded stage OQ-A (no report): not in D -> compliant", outcome=C,
     patch=APP("/deviations", {"deviation_id": "DEV-10", "object_type": "item", "object_id": "BR-2000",
                                "stage_id": "OQ-A", "classification": "critical", "status": "open",
                                "closed_date": None, "justified_in_report": False}), covers=["step:2"])
finish(R)

# ---------------------------------------------------------------- A15-QS-04
R = "A15-QS-04"
IN_USE = ["BR-2000", "CHR-01", "WFI-01", "TANK-05"]
case(R, "Compliant site: BR-2000, WFI-01 qualified to PQ and TANK-05 to OQ (pq_required false, D2) before GMP use; "
        "CHR-01 (PQ with process validation) IQ/OQ before use and PQ (2024-05-10) before first commercial release "
        "2024-05-25 (MAB1-24-003: PPQ released after the report counts; -001/-002 concurrent releases excluded, D30)",
     outcome=C, covers=["step:2", "step:3", "step:4", "step:5", "d2:pq_not_required", "d21:pv_level",
                        "d30:ppq_after_report_counts"])
case(R, "No item in GMP use (gmp_use_since null) -> not_applicable", outcome=NA,
     patch=[op for it in IN_USE for op in S(L("items", it), gmp_use_since=None)], covers=["step:2"])
case(R, "All gmp_use_since 2026-07-01 (planned, after evaluation_date) -> not_applicable", outcome=NA,
     patch=[op for it in IN_USE for op in S(L("items", it), gmp_use_since=FUT)], covers=["step:2"])
case(R, "TANK-05 in GMP use from 2025-03-01, before its IQ/OQ report 2025-03-10 -> TANK-05", outcome=NC,
     f=["TANK-05"], patch=S(L("items", "TANK-05"), gmp_use_since="2025-03-01"), covers=["step:3", "step:5"])
case(R, "TANK-05 in GMP use from 2025-03-10, the report day -> compliant", outcome=C,
     patch=S(L("items", "TANK-05"), gmp_use_since="2025-03-10"), covers=["step:3", "boundary:at"])
case(R, "TANK-05 in GMP use from 2025-03-09 -> TANK-05", outcome=NC, f=["TANK-05"],
     patch=S(L("items", "TANK-05"), gmp_use_since="2025-03-09"), covers=["step:3", "boundary:above"])
case(R, "TANK-05 gmp_use_since == evaluation_date: in GMP use, qualified -> compliant", outcome=C,
     patch=S(L("items", "TANK-05"), gmp_use_since=EVAL), covers=["step:2", "step:3"])
case(R, "WFI-01 OQ report 2022-06-05, after GMP use 2022-06-01; its conditional release 2022-04-08 does not qualify "
        "(IC-07) -> WFI-01", outcome=NC, f=["WFI-01"], patch=S(ST("WFI-01", "OQ"), report_approved_date="2022-06-05"),
     covers=["step:3", "ic07:conditional_release_not_qualifying"])
case(R, "TANK-05 IQOQ covers only [oq]: iq not in the initial cycle -> TANK-05", outcome=NC, f=["TANK-05"],
     patch=S(ST("TANK-05", "IQOQ"), covers=["oq"]), covers=["step:3"])
case(R, "BR-2000 PQ moved to the requalification cycle RQ-2025: the initial cycle lacks pq (D20) -> BR-2000",
     outcome=NC, f=["BR-2000"], patch=S(ST("BR-2000", "PQ"), cycle_id="RQ-2025", cycle_type="requalification"),
     covers=["step:3", "d20:initial_cycle_only"])
case(R, "BR-2000 PQ superseded: no active pq stage in the initial cycle -> BR-2000", outcome=NC, f=["BR-2000"],
     patch=S(ST("BR-2000", "PQ"), superseded=True), covers=["step:3", "d20:superseded_ignored"])
case(R, "BR-2000 superseded OQ-A has no report: superseded stages are ignored -> compliant (baseline element)",
     outcome=C, patch=S(ST("BR-2000", "OQ-A"), covers=["iq", "oq"]), covers=["step:3", "d20:superseded_ignored"])
case(R, "CHR-01 PQ report null: IQ/OQ fine at gmp_use_since, but PQ not approved by first commercial release "
        "2024-05-25 (D21) -> CHR-01", outcome=NC, f=["CHR-01"], patch=S(ST("CHR-01", "PQ"), report_approved_date=None),
     covers=["step:4", "d21:pq_by_first_commercial_release"])
case(R, "TANK-05 pq_required true: no pq stage -> TANK-05 (D2)", outcome=NC, f=["TANK-05"],
     patch=S(L("items", "TANK-05"), pq_required=True), covers=["step:3", "d2:pq_not_required"])
case(R, "CHR-01 pq_with_process_validation false: PQ needed at gmp_use_since 2024-02-01, report 2024-05-10 -> CHR-01",
     outcome=NC, f=["CHR-01"], patch=S(L("items", "CHR-01"), pq_with_process_validation=False),
     covers=["step:3", "d21:pv_level"])
case(R, "TANK-05 pq_with_process_validation true but pq_required false: pv_level = final_level = oq, step 4 not "
        "reached -> compliant", outcome=C, patch=S(L("items", "TANK-05"), pq_with_process_validation=True),
     covers=["step:3", "d21:pv_level"])
case(R, "CHR-01 PQ report 2024-05-25 = first commercial release (MAB1-24-003 released 2024-05-25) -> compliant",
     outcome=C, patch=S(ST("CHR-01", "PQ"), report_approved_date="2024-05-25"),
     covers=["step:4", "boundary:at", "d30:ppq_after_report_counts"])
case(R, "CHR-01 PQ report 2024-05-26, one day after the first commercial release -> CHR-01", outcome=NC,
     f=["CHR-01"], patch=S(ST("CHR-01", "PQ"), report_approved_date="2024-05-26"),
     covers=["step:4", "boundary:above", "d30:ppq_after_report_counts"])
case(R, "P-MAB1 validation report 2024-05-26: MAB1-24-003 (PPQ, released 2024-05-25 < report) is now a concurrent "
        "release and excluded; first commercial release = MAB1-24-004 on 2024-07-01; CHR-01 PQ 2024-06-01 -> compliant",
     outcome=C, patch=[*S(L("processes", "P-MAB1"), validation_report_approved_date="2024-05-26"),
                       *S(ST("CHR-01", "PQ"), report_approved_date="2024-06-01")],
     covers=["step:4", "d30:concurrent_before_report_excluded"])
case(R, "P-MAB1 validation report 2024-05-25 = release of MAB1-24-003: released on the report day counts (not "
        "< report); first commercial release 2024-05-25 < CHR-01 PQ 2024-06-01 -> CHR-01", outcome=NC, f=["CHR-01"],
     patch=[*S(L("processes", "P-MAB1"), validation_report_approved_date="2024-05-25"),
            *S(ST("CHR-01", "PQ"), report_approved_date="2024-06-01")],
     covers=["step:4", "d30:release_on_report_day_counts"])
case(R, "P-MAB1 validation report null: every PPQ batch with the concurrent decision is excluded; first commercial "
        "release = MAB1-24-004 (2024-07-01); CHR-01 PQ 2024-06-15 -> compliant", outcome=C,
     patch=[*S(L("processes", "P-MAB1"), validation_report_approved_date=None),
            *S(ST("CHR-01", "PQ"), report_approved_date="2024-06-15")],
     covers=["step:4", "d30:report_null"])
case(R, "P-MAB1 concurrent decision 2024-02-02, after MAB1-24-001 was made (2024-02-01): -001 is not a concurrent "
        "release and counts; first commercial release 2024-04-01 < PQ 2024-05-10 -> CHR-01", outcome=NC, f=["CHR-01"],
     patch=S(L("processes", "P-MAB1"), concurrent_validation_approved_date="2024-02-02"),
     covers=["step:4", "d21:concurrent_excluded", "boundary:above"])
case(R, "P-MAB1 concurrent decision 2024-02-01 = manufactured_on of MAB1-24-001: excluded -> compliant", outcome=C,
     patch=S(L("processes", "P-MAB1"), concurrent_validation_approved_date="2024-02-01"),
     covers=["step:4", "d21:concurrent_excluded", "boundary:at"])
case(R, "P-MAB1 without concurrent decision: MAB1-24-001 (released 2024-04-01) is the first commercial release -> "
        "CHR-01", outcome=NC, f=["CHR-01"], patch=S(L("processes", "P-MAB1"), concurrent_validation_approved_date=None),
     covers=["step:4", "d21:concurrent_excluded"])
case(R, "MAB1-24-001 not a PPQ batch: counts (released 2024-04-01 before PQ report) -> CHR-01", outcome=NC,
     f=["CHR-01"], patch=S(L("batches", "MAB1-24-001"), ppq_batch=False), covers=["step:4", "d21:concurrent_excluded"])
case(R, "No concurrent decision, CHR-01 in GMP use from 2024-02-21: -001/-002 made before that do not count; first "
        "commercial release MAB1-24-003 2024-05-25 -> compliant", outcome=C,
     patch=[*S(L("processes", "P-MAB1"), concurrent_validation_approved_date=None),
            *S(L("items", "CHR-01"), gmp_use_since="2024-02-21")], covers=["step:4", "d21:before_gmp_use_excluded"])
case(R, "No concurrent decision, CHR-01 in GMP use from 2024-02-20: MAB1-24-002 made that day counts (released "
        "2024-04-20 < PQ 2024-05-10) -> CHR-01", outcome=NC, f=["CHR-01"],
     patch=[*S(L("processes", "P-MAB1"), concurrent_validation_approved_date=None),
            *S(L("items", "CHR-01"), gmp_use_since="2024-02-20")], covers=["step:4", "d21:before_gmp_use_excluded"])
case(R, "CHR-01 in no process and PQ report null: first_commercial_release null, step 4 skipped -> compliant",
     outcome=C, patch=[*S(L("processes", "P-MAB1"), item_ids=["BR-2000"]), *S(ST("CHR-01", "PQ"), report_approved_date=None)],
     covers=["step:4", "d21:first_commercial_release_null"])
case(R, "CHR-01 IQOQ report 2024-03-01 (after use) and PQ report null: fails steps 3 and 4, one finding", outcome=NC,
     f=["CHR-01"], patch=[*S(ST("CHR-01", "IQOQ"), report_approved_date="2024-03-01"),
                          *S(ST("CHR-01", "PQ"), report_approved_date=None)], covers=["step:4", "extra:one_finding_per_item"])
case(R, "Two items fail: sorted", outcome=NC, f=["TANK-05", "WFI-01"],
     patch=[*S(L("items", "TANK-05"), gmp_use_since="2025-03-01"), *S(ST("WFI-01", "OQ"), report_approved_date="2022-06-05")],
     covers=["step:5"])
case(R, "BR-500 in GMP use from evaluation_date with its IQ unfinished -> BR-500", outcome=NC, f=["BR-500"],
     patch=S(L("items", "BR-500"), gmp_use_since=EVAL), covers=["step:3"])
case(R, "CHR-01 initial IQOQ covers [iq, oq, pq] (PQ with process validation): forbidden in the initial cycle (V17)",
     outcome=INV, patch=S(ST("CHR-01", "IQOQ"), covers=["iq", "oq", "pq"]), covers=["step:1", "v17:initial_cycle"])
case(R, "CHR-01 initial PQ covers [oq, pq]: V17", outcome=INV, patch=S(ST("CHR-01", "PQ"), covers=["oq", "pq"]),
     covers=["step:1", "v17:initial_cycle"])
case(R, "CHR-01 post-change PC2-PQ covers [oq, pq]: allowed outside the initial cycle (D29) -> compliant", outcome=C,
     patch=S(ST("CHR-01", "PC2-PQ"), covers=["oq", "pq"]), covers=["step:3", "d29:post_change_combined_ok"])
case(R, "CHR-01 PC2-PQ re-typed requalification with covers [oq, pq]: allowed (D29) -> compliant", outcome=C,
     patch=S(ST("CHR-01", "PC2-PQ"), covers=["oq", "pq"], cycle_type="requalification"),
     covers=["step:3", "d29:requalification_combined_ok"])
case(R, "CHR-01 superseded initial stage covering [oq, pq]: V17 reads active stages only -> compliant", outcome=C,
     patch=APP(items_ptr("CHR-01") + "/stages", stage_obj("OQPQ-X", covers=["oq", "pq"], superseded=True)),
     covers=["step:3", "d29:superseded_ok"])
case(R, "BR-2000 (pq_with_process_validation false) initial OQ covers [oq, pq]: V17 not violated -> compliant",
     outcome=C, patch=S(ST("BR-2000", "OQ"), covers=["oq", "pq"]), covers=["step:3", "v17:flags_ok"])
case(R, "CHR-01 pq_required false with IQOQ covering [iq, oq, pq]: V17 needs pq_required true -> valid; final level "
        "oq -> compliant", outcome=C, patch=[*S(L("items", "CHR-01"), pq_required=False),
                                             *S(ST("CHR-01", "IQOQ"), covers=["iq", "oq", "pq"])],
     covers=["step:3", "v17:flags_ok", "d2:pq_not_required"])
case(R, "CHR-01 PQ in a second initial cycle INIT-2 (V16)", outcome=INV, patch=S(ST("CHR-01", "PQ"), cycle_id="INIT-2"),
     covers=["step:1", "v16:one_initial_cycle"])
case(R, "CHR-01 PC2-PQ (post_change) joins cycle INIT (initial): cycle_type differs within one cycle (V13)", outcome=INV,
     patch=S(ST("CHR-01", "PC2-PQ"), cycle_id="INIT"), covers=["step:1", "v13:stages.cycle_type_consistent"])
case(R, "MAB1-26-009 released on evaluation_date (V12 equality) -> compliant", outcome=C,
     patch=S(L("batches", "MAB1-26-009"), released_on=EVAL), covers=["step:4", "v12:at"])
case(R, "Execution dates of a stage out of order: not named by A15-QS-04 -> V13 not checked, compliant", outcome=C,
     patch=S(ST("TANK-05", "IQOQ"), execution_end_date="2025-01-01"), covers=["step:3", "v13:not_all_named"])
finish(R)

# ---------------------------------------------------------------- A15-QS-05
R = "A15-QS-05"
case(R, "Compliant site: open critical DEV-04 is on BR-500 (not in GMP use); DEV-08 on CHR-01 is major (D3)",
     outcome=C, covers=["step:2", "step:3", "step:4", "d3:major_open_ok"])
case(R, "No item in GMP use -> not_applicable", outcome=NA,
     patch=[op for it in IN_USE for op in S(L("items", it), gmp_use_since=None)], covers=["step:2"])
case(R, "DEV-08 (CHR-01, open) critical -> CHR-01/DEV-08 (recommendation, D19)", outcome=RNM, f=["CHR-01/DEV-08"],
     patch=S(L("deviations", "DEV-08"), classification="critical"), covers=["step:3", "step:4", "d19:recommendation"])
case(R, "BR-500 in GMP use from evaluation_date: its open critical DEV-04 -> BR-500/DEV-04", outcome=RNM,
     f=["BR-500/DEV-04"], patch=S(L("items", "BR-500"), gmp_use_since=EVAL), covers=["step:3", "step:4"])
case(R, "BR-500 gmp_use_since 2026-07-01 (not in use): DEV-04 ignored -> compliant", outcome=C,
     patch=S(L("items", "BR-500"), gmp_use_since=FUT), covers=["step:3"])
case(R, "DEV-06 (WFI-01 critical) reopened -> WFI-01/DEV-06", outcome=RNM, f=["WFI-01/DEV-06"],
     patch=S(L("deviations", "DEV-06"), status="open"), covers=["step:3"])
case(R, "DEV-08 major open stays compliant; DEV-02 minor open on BR-2000 -> compliant (D3: critical only)", outcome=C,
     covers=["step:3", "d3:major_open_ok"])
case(R, "DEV-05 (process P-MAB1) critical open: not an item deviation -> compliant", outcome=C,
     patch=S(L("deviations", "DEV-05"), classification="critical", status="open"), covers=["step:3"])
case(R, "DEV-07 (cleaning procedure) critical open -> compliant", outcome=C,
     patch=S(L("deviations", "DEV-07"), classification="critical"), covers=["step:3"])
case(R, "Two findings sorted by code point", outcome=RNM, f=["CHR-01/DEV-08", "WFI-01/DEV-06"],
     patch=[*S(L("deviations", "DEV-06"), status="open"), *S(L("deviations", "DEV-08"), classification="critical")],
     covers=["step:4"])
case(R, "DEV-06 status closed with closed_date null: closed_date not named by A15-QS-05 -> V13 not checked, compliant",
     outcome=C, patch=S(L("deviations", "DEV-06"), closed_date=None), covers=["step:3", "v13:not_all_named"])
case(R, "CHR-01 gmp_use_since == evaluation_date -> still in use; DEV-08 critical -> finding", outcome=RNM,
     f=["CHR-01/DEV-08"], patch=[*S(L("items", "CHR-01"), gmp_use_since=EVAL),
                                 *S(L("deviations", "DEV-08"), classification="critical")], covers=["step:3", "v12:at"])
finish(R)

# ---------------------------------------------------------------- A15-QS-06
R = "A15-QS-06"
case(R, "Compliant site: every finished stage's instruments covered by an as-left pass calibration; as-found fails "
        "of TT-101 (2023-08-25) and FM-301 (2024-11-06) impact-assessed (D10); FM-301 calibrated on the stage start "
        "day", outcome=C, covers=["step:2", "step:3", "step:4", "step:5", "step:6", "d10:impact_assessed_ok"])
case(R, "No stage uses instruments -> not_applicable", outcome=NA,
     patch=[rep(f"/items/{i}/stages/{j}/instrument_ids", []) for i, j in ALL_STAGES], covers=["step:2"])
case(R, "Only unfinished stages use instruments (BR-500 IQ) -> not_applicable", outcome=NA,
     patch=[rep(f"/items/{i}/stages/{j}/instrument_ids", []) for i, j in ALL_STAGES if (i, j) != (4, 0)],
     covers=["step:2"])
case(R, "CT-401 calibration valid until 2022-05-20 = end of WFI-01 PQ -> compliant", outcome=C,
     patch=S(CA("CT-401", "2022-01-10"), valid_until="2022-05-20"), covers=["step:3", "boundary:at"])
case(R, "CT-401 calibration valid until 2022-05-19, one day before WFI-01 PQ ends -> WFI-01/PQ/CT-401", outcome=RNM,
     f=["WFI-01/PQ/CT-401"], patch=S(CA("CT-401", "2022-01-10"), valid_until="2022-05-19"),
     covers=["step:3", "step:5", "step:6", "boundary:above", "d19:recommendation"])
case(R, "FM-301 second calibration on 2023-11-07, one day after CHR-01 IQOQ started (2023-11-06); the first one "
        "expired 2023-11-06 -> CHR-01/IQOQ/FM-301 not covered", outcome=RNM, f=["CHR-01/IQOQ/FM-301"],
     patch=S(CA("FM-301", "2023-11-06"), calibrated_on="2023-11-07"), covers=["step:3", "step:5"])
case(R, "CT-401 covering calibration as-left fail: WFI-01 IQ, OQ, PQ not covered", outcome=RNM,
     f=["WFI-01/IQ/CT-401", "WFI-01/OQ/CT-401", "WFI-01/PQ/CT-401"],
     patch=S(CA("CT-401", "2022-01-10"), as_left_result="fail"), covers=["step:3", "step:5"])
case(R, "TT-101 as-found fail of 2023-08-25 not impact-assessed: it is the first calibration after the end of "
        "BR-2000 IQ, OQ and PQ (in W) -> doubt (D10)", outcome=RNM,
     f=["BR-2000/IQ/TT-101", "BR-2000/OQ/TT-101", "BR-2000/PQ/TT-101"],
     patch=S(CA("TT-101", "2023-08-25"), impact_assessed=False), covers=["step:4", "step:5", "d10:first_after_end"])
case(R, "CT-401 as-found fail on 2024-01-01 not assessed, after the first calibration after the end (2023-01-05 = T): "
        "outside W -> compliant", outcome=C,
     patch=[*L("instruments", "CT-401")[1],
            add(L("instruments", "CT-401")[0] + "/calibrations/-",
                {"calibrated_on": "2024-01-01", "valid_until": "2025-01-01", "as_found_result": "fail",
                 "as_left_result": "pass", "impact_assessed": False})], covers=["step:4", "d10:after_first_after_end_ignored"])
TT_ADD = lambda day: [*L("instruments", "TT-101")[1], add(L("instruments", "TT-101")[0] + "/calibrations/-", {  # noqa: E731
    "calibrated_on": day, "valid_until": "2026-09-01", "as_found_result": "fail", "as_left_result": "pass",
    "impact_assessed": False})]
case(R, "TT-101 as-found fail not assessed on 2025-09-01 = start of RQ25-OQ (2025-09-01..10): W needs calibrated_on "
        "> start -> compliant", outcome=C, patch=TT_ADD("2025-09-01"), covers=["step:4", "d10:at_start_excluded"])
case(R, "TT-101 as-found fail not assessed on 2025-09-02, during RQ25-OQ (no calibration after its end, T null) -> "
        "BR-2000/RQ25-OQ/TT-101", outcome=RNM, f=["BR-2000/RQ25-OQ/TT-101"], patch=TT_ADD("2025-09-02"),
     covers=["step:4", "step:5", "d10:during_execution"])
case(R, "DL-999 (no calibrations) used in TANK-05 IQOQ -> TANK-05/IQOQ/DL-999", outcome=RNM, f=["TANK-05/IQOQ/DL-999"],
     patch=S(ST("TANK-05", "IQOQ"), instrument_ids=["DL-999"]), covers=["step:3", "step:5"])
case(R, "TANK-05 IQOQ lists DL-999 twice: one pair (V5) -> one finding", outcome=RNM, f=["TANK-05/IQOQ/DL-999"],
     patch=S(ST("TANK-05", "IQOQ"), instrument_ids=["DL-999", "DL-999"]), covers=["step:5", "v5:duplicates_ok"])
case(R, "Superseded OQ-A finished 2022-11-04 with TT-101: superseded stages are evaluated (no filter) and covered -> "
        "compliant", outcome=C, patch=S(ST("BR-2000", "OQ-A"), execution_end_date="2022-11-04"), covers=["step:2", "step:3"])
case(R, "Superseded OQ-A finished 2022-11-04 using DL-999 (uncalibrated): finding BR-2000/OQ-A/DL-999", outcome=RNM,
     f=["BR-2000/OQ-A/DL-999"], patch=S(ST("BR-2000", "OQ-A"), execution_end_date="2022-11-04", instrument_ids=["DL-999"]),
     covers=["step:2", "step:5"])
case(R, "TT-101 calibrated on evaluation_date (V12 equality): after every stage end; not the covering one -> compliant",
     outcome=C, patch=[*L("instruments", "TT-101")[1], add(L("instruments", "TT-101")[0] + "/calibrations/-", {
         "calibrated_on": EVAL, "valid_until": "2027-06-30", "as_found_result": "pass", "as_left_result": "pass",
         "impact_assessed": False})], covers=["step:3", "v12:at"])
case(R, "BR-500 IQ not started (execution_start_date null, end null): not in X -> compliant", outcome=C,
     patch=S(ST("BR-500", "IQ"), execution_start_date=None),
     covers=["step:2", "null_allowed:items[].stages[].execution_start_date"])
case(R, "TT-101 calibration valid_until after evaluation_date is allowed (not an event) -> compliant (baseline "
        "2026-08-15)", outcome=C, covers=["step:3", "v12:not_event_ok"])
finish(R)

# ---------------------------------------------------------------- A15-RQ-01
R = "A15-RQ-01"
P = "requalification_interval_days_by_class"
case(R, "Compliant site: BR-2000 due 2028-09-14 (2025-09-15 + 1095), CHR-01 2027-01-31 (gmp_use_since 2024-02-01 + "
        "1095, IC-06), TANK-05 2029-03-31 (2025-04-01 + 1460), WFI-01 2026-06-30 (periodic evaluation 2025-06-30 + "
        "365, D5) = evaluation_date (met); BR-500 (planned) and BR-50-DEV (null) not evaluated; class "
        "bioreactor_development not needed", outcome=C, x=RQ01_BASE,
     covers=["step:2", "step:3", "step:4", "step:5", "step:6", "step:7", f"limit:{P}:at", "d5:last_requalification_base",
             "ic06:base_start", "ic06:base_last"])
case(R, "WFI-01 last evaluation 2025-07-01: due 2026-07-01 after evaluation_date -> compliant", outcome=C,
     x=with_due(RQ01_BASE, WFI_01=due("2025-07-01", 365, "2026-07-01")),
     patch=S(L("items", "WFI-01"), last_requalification_date="2025-07-01"), covers=["step:5", f"limit:{P}:below"])
case(R, "WFI-01 last evaluation 2025-06-29: due 2026-06-29 < evaluation_date -> WFI-01", outcome=NC, f=["WFI-01"],
     x=with_due(RQ01_BASE, WFI_01=due("2025-06-29", 365, "2026-06-29")),
     patch=S(L("items", "WFI-01"), last_requalification_date="2025-06-29"), covers=["step:5", "step:6", f"limit:{P}:above"])
case(R, "WFI-01 never requalified: base gmp_use_since 2022-06-01 + 365 = 2023-06-01 -> WFI-01 (IC-06)", outcome=NC,
     f=["WFI-01"], x=with_due(RQ01_BASE, WFI_01=due("2022-06-01", 365, "2023-06-01")),
     patch=S(L("items", "WFI-01"), last_requalification_date=None), covers=["step:4", "ic06:base_start"])
case(R, "TANK-05 last requalification 2025-01-01, before gmp_use_since 2025-04-01: it still counts as base (IC-06) "
        "-> due 2028-12-31", outcome=C, x=with_due(RQ01_BASE, TANK_05=due("2025-01-01", 1460, "2028-12-31")),
     patch=S(L("items", "TANK-05"), last_requalification_date="2025-01-01"),
     covers=["step:4", "ic06:base_before_start"])
case(R, "TANK-05 gmp_use_since == evaluation_date: in use, due 2026-06-30 + 1460 = 2030-06-29", outcome=C,
     x=with_due(RQ01_BASE, TANK_05=due("2026-06-30", 1460, "2030-06-29")),
     patch=S(L("items", "TANK-05"), gmp_use_since=EVAL), covers=["step:4", "ic06:at_start"])
case(R, "WFI-01 last evaluation on evaluation_date (V12 equality): due 2027-06-30", outcome=C,
     x=with_due(RQ01_BASE, WFI_01=due("2026-06-30", 365, "2027-06-30")),
     patch=S(L("items", "WFI-01"), last_requalification_date=EVAL), covers=["step:4", "v12:at"])
case(R, "No item in GMP use -> not_applicable, due_dates empty", outcome=NA,
     patch=[op for it in IN_USE for op in S(L("items", it), gmp_use_since=None)], covers=["step:2", "ic06:not_applicable"])
case(R, "No item in GMP use and no parameters: not_applicable (step 2 before E3)", outcome=NA, params={},
     patch=[op for it in IN_USE for op in S(L("items", it), gmp_use_since=FUT)],
     covers=["step:2", "precedence:na_before_e3"])
case(R, "No item in GMP use and an invalid mapping (value 0): not_applicable (E3 only at step 3)", outcome=NA,
     pset={P: {"bioreactor": 0}}, patch=[op for it in IN_USE for op in S(L("items", it), gmp_use_since=None)],
     covers=["step:2", "precedence:na_before_e3"])
case(R, "Two items overdue: findings sorted", outcome=NC, f=["BR-2000", "WFI-01"],
     x=with_due(RQ01_BASE, BR_2000=due("2023-03-01", 1095, "2026-02-28"), WFI_01=due("2025-06-29", 365, "2026-06-29")),
     patch=[*S(L("items", "BR-2000"), last_requalification_date=None),
            *S(L("items", "WFI-01"), last_requalification_date="2025-06-29")], covers=["step:5", "step:6"])
case(R, "BR-500 in use from evaluation_date: needs bioreactor key, due 2029-06-29", outcome=C,
     x=with_due(RQ01_BASE, BR_500=due("2026-06-30", 1095, "2029-06-29")), patch=S(L("items", "BR-500"), gmp_use_since=EVAL),
     covers=["step:3", "step:4"])
# mapping parameter (V8)
case(R, f"{P} absent -> parameter_missing", outcome=PM, pdrop=[P], covers=["step:3", f"param:{P}:missing"])
case(R, f"{P} null -> parameter_missing (V8)", outcome=PM, pset={P: None}, covers=["step:3", f"param:{P}:null"])
case(R, "No company parameters at all -> parameter_missing", outcome=PM, params={}, covers=["step:3", f"param:{P}:missing"])
case(R, f"{P} is an empty mapping: every needed key lacking -> parameter_missing", outcome=PM, pset={P: {}},
     covers=["step:3", f"param:{P}:key_missing"])
for cls in ["utility_wfi", "chromatography_skid"]:
    case(R, f"{P} lacks needed key {cls} -> parameter_missing (V8)", outcome=PM,
         pset={P: {k: v for k, v in PARAMS[P].items() if k != cls}}, covers=["step:3", f"param:{P}:key_missing"])
case(R, f"{P} needed key utility_wfi null -> parameter_missing (V8)", outcome=PM,
     pset={P: {**PARAMS[P], "utility_wfi": None}}, covers=["step:3", f"param:{P}:key_null"])
case(R, "WFI-01 item_class 'Utility_wfi': key compared exactly, needed key lacking -> parameter_missing", outcome=PM,
     patch=S(L("items", "WFI-01"), item_class="Utility_wfi"), covers=["step:3", f"param:{P}:key_missing", "extra:class_exact"])
case(R, "Item not in use with a class missing from the mapping (BR-50-DEV) is not needed -> compliant (baseline)",
     outcome=C, x=RQ01_BASE, covers=["step:3", f"param:{P}:unneeded_key_absent_ok"])
for v, tag, d in [(0, "below_min", "needed value 0"), (36501, "above_max", "needed value 36501"),
                  (365.0, "wrong_type", "needed value 365.0 (float)"), ("365", "wrong_type", "needed value '365'"),
                  (True, "wrong_type", "needed value true")]:
    case(R, f"{P}: {d} -> invalid_input (V8)", outcome=INV, pset={P: {**PARAMS[P], "utility_wfi": v}},
         covers=["step:3", f"param:{P}:{tag}"])
case(R, f"{P}: unneeded key filling_line = 0 -> invalid_input (validated by type, V8)", outcome=INV,
     pset={P: {**PARAMS[P], "filling_line": 0}}, covers=["step:3", f"param:{P}:unneeded_invalid"])
case(R, f"{P}: unneeded key filling_line = 'x' -> invalid_input (V8)", outcome=INV,
     pset={P: {**PARAMS[P], "filling_line": "x"}}, covers=["step:3", f"param:{P}:unneeded_invalid"])
case(R, f"{P}: key '' (empty string) -> invalid_input (V8)", outcome=INV, pset={P: {**PARAMS[P], "": 365}},
     covers=["step:3", f"param:{P}:key_empty"])
for v, d in [([365], "a list"), (365, "an integer"), ("x", "a string"), (True, "a boolean")]:
    case(R, f"{P} is {d}, not a mapping -> invalid_input (V8)", outcome=INV, pset={P: v},
         covers=["step:3", f"param:{P}:wrong_type"])
case(R, f"{P} lacks utility_wfi and has hold_tank = 0: present-and-invalid before lacking (E3) -> invalid_input",
     outcome=INV, pset={P: {k: (0 if k == "hold_tank" else v) for k, v in PARAMS[P].items() if k != "utility_wfi"}},
     covers=["step:3", "e3:invalid_before_missing"])
case(R, f"{P} with utility_wfi null and hold_tank 0 -> invalid_input (E3)", outcome=INV,
     pset={P: {**PARAMS[P], "utility_wfi": None, "hold_tank": 0}}, covers=["step:3", "e3:invalid_before_missing"])
case(R, f"{P}: unneeded key filling_line null -> ignored (V8, D33), outcome as without it", outcome=C, x=RQ01_BASE,
     pset={P: {**PARAMS[P], "filling_line": None}}, covers=["step:3", f"param:{P}:unneeded_null", "d33:unneeded_null_ignored"])
case(R, f"{P}: extra unneeded key isolator null, filling_line removed -> ignored (D33)", outcome=C, x=RQ01_BASE,
     pset={P: {**{k: v for k, v in PARAMS[P].items() if k != "filling_line"}, "isolator": None}},
     covers=["step:3", f"param:{P}:unneeded_null", "d33:unneeded_null_ignored"])
case(R, f"{P}: needed key utility_wfi null (and unneeded filling_line null) -> parameter_missing (V8, D33)", outcome=PM,
     pset={P: {**PARAMS[P], "utility_wfi": None, "filling_line": None}},
     covers=["step:3", f"param:{P}:key_null", "d33:needed_null_missing"])
case(R, f"{P}: needed key bioreactor null -> parameter_missing (D33)", outcome=PM, pset={P: {**PARAMS[P], "bioreactor": None}},
     covers=["step:3", f"param:{P}:key_null", "d33:needed_null_missing"])
for v, d in [(30.5, "30.5 (float)"), (True, "true (boolean)"), ("730", "'730' (string)"), (36501, "36501 (out of range)")]:
    case(R, f"{P}: unneeded key filling_line = {d}: non-null value validated by type -> invalid_input (V8, D33)",
         outcome=INV, pset={P: {**PARAMS[P], "filling_line": v}},
         covers=["step:3", f"param:{P}:unneeded_invalid", "d33:unneeded_non_integer_invalid"])
case(R, f"{P}: unneeded filling_line null and needed hold_tank 0 -> invalid_input (the null is ignored, the 0 is not)",
     outcome=INV, pset={P: {**PARAMS[P], "filling_line": None, "hold_tank": 0}},
     covers=["step:3", f"param:{P}:below_min", "d33:unneeded_null_ignored_invalid_other"])
case(R, f"{P}: every needed class = 1 (lowest valid): all due one day after base -> four findings", outcome=NC,
     f=["BR-2000", "CHR-01", "TANK-05", "WFI-01"],
     x=[{"id": "BR-2000", "due_date": due("2025-09-15", 1, "2025-09-16")},
        {"id": "CHR-01", "due_date": due("2024-02-01", 1, "2024-02-02")},
        {"id": "TANK-05", "due_date": due("2025-04-01", 1, "2025-04-02")},
        {"id": "WFI-01", "due_date": due("2025-06-30", 1, "2025-07-01")}],
     pset={P: {"bioreactor": 1, "chromatography_skid": 1, "utility_wfi": 1, "hold_tank": 1}},
     covers=["step:5", f"param:{P}:min"])
case(R, f"{P}: utility_wfi = 36500 (highest valid): WFI-01 due 2125-06-06", outcome=C,
     x=with_due(RQ01_BASE, WFI_01=due("2025-06-30", 36500, "2125-06-06")), pset={P: {**PARAMS[P], "utility_wfi": 36500}},
     covers=["step:4", f"param:{P}:max"])
case(R, f"{P} extra valid unneeded keys are ignored", outcome=C, x=RQ01_BASE,
     pset={P: {**PARAMS[P], "isolator": 30, "freezer": 36500}}, covers=["step:3"])
case(R, f"{P} absent and WFI-01 item_class '' (invalid): invalid_input (E2 before E3)", outcome=INV, pdrop=[P],
     patch=S(L("items", "WFI-01"), item_class=""), covers=["step:1", "e2:before_e3"])
case(R, f"{P} null and WFI-01 item_class '' (invalid): invalid_input (E2 before E3)", outcome=INV, pset={P: None},
     patch=S(L("items", "WFI-01"), item_class=""), covers=["step:1", f"param:{P}:null_after_e2"])
case(R, "Export contains company_parameters, run has none -> parameter_missing (conventions.evaluation_call)",
     outcome=PM, params={}, patch=[add("/company_parameters", copy.deepcopy(PARAMS))],
     covers=["step:3", f"param:{P}:missing", "call:export_company_parameters_ignored"])
# date arithmetic overflow (value_ranges.date_arithmetic)
OVF_EVAL = "9999-12-31"
case(R, "evaluation_date 9999-12-31, WFI-01 last evaluation 9999-01-01 + 365 = 10000-01-01: beyond 9999-12-31 -> "
        "invalid_input", outcome=INV, eval_date=OVF_EVAL,
     patch=S(L("items", "WFI-01"), last_requalification_date="9999-01-01"), covers=["step:4", "overflow:invalid"])
case(R, "evaluation_date 9999-12-31, WFI-01 9999-01-01 + 364 = 9999-12-31 (highest date, met); the other four "
        "items in use (BR-500 too) are overdue", outcome=NC, eval_date=OVF_EVAL,
     f=["BR-2000", "BR-500", "CHR-01", "TANK-05"],
     x=[{"id": "BR-2000", "due_date": "2028-09-14"}, {"id": "BR-500", "due_date": due("2026-09-01", 1095, "2029-08-31")},
        {"id": "CHR-01", "due_date": "2027-01-31"}, {"id": "TANK-05", "due_date": "2029-03-31"},
        {"id": "WFI-01", "due_date": due("9999-01-01", 364, "9999-12-31")}],
     pset={P: {**PARAMS[P], "utility_wfi": 364}}, patch=S(L("items", "WFI-01"), last_requalification_date="9999-01-01"),
     covers=["step:4", "step:5", "overflow:max_ok"])
case(R, "Overflow case with the mapping absent: parameter_missing (E3 at step 3, before step 4)", outcome=PM,
     eval_date=OVF_EVAL, pdrop=[P], patch=S(L("items", "WFI-01"), last_requalification_date="9999-01-01"),
     covers=["step:3", "precedence:e3_before_overflow"])
finish(R)

# ---------------------------------------------------------------- A15-PV-01
R = "A15-PV-01"
case(R, "Compliant site: P-MAB1 PPQ batches -001/-002 released before the report under the concurrent decision "
        "2024-01-30 (<= manufactured_on, D8); all other releases after the validation reports", outcome=C,
     covers=["step:2", "step:3", "step:4", "step:5", "d8:concurrent_before_manufacture"])
case(R, "No batches -> not_applicable", outcome=NA, patch=[rep("/batches", [])], covers=["step:2"])
case(R, "No batch released -> not_applicable", outcome=NA,
     patch=[rep(f"/batches/{i}/released_on", None) for i in range(len(BASE["batches"]))],
     covers=["step:2", "null_allowed:batches[].released_on"])
case(R, "MAB1-24-001 not a PPQ batch, released 2024-04-01 before the report 2024-05-20 -> MAB1-24-001", outcome=NC,
     f=["MAB1-24-001"], patch=S(L("batches", "MAB1-24-001"), ppq_batch=False), covers=["step:3", "step:4", "step:5"])
case(R, "P-MAB1 report 2024-07-01 = release of MAB1-24-004 (non-PPQ) -> compliant", outcome=C,
     patch=S(L("processes", "P-MAB1"), validation_report_approved_date="2024-07-01"), covers=["step:3", "boundary:at"])
case(R, "P-MAB1 report 2024-07-02, after release of MAB1-24-004 (non-PPQ) -> MAB1-24-004", outcome=NC,
     f=["MAB1-24-004"], patch=S(L("processes", "P-MAB1"), validation_report_approved_date="2024-07-02"),
     covers=["step:3", "boundary:above"])
case(R, "P-MAB1 concurrent decision 2024-02-01 = manufactured_on of MAB1-24-001 -> compliant (D8)", outcome=C,
     patch=S(L("processes", "P-MAB1"), concurrent_validation_approved_date="2024-02-01"),
     covers=["step:3", "d8:concurrent_before_manufacture", "boundary:at"])
case(R, "P-MAB1 concurrent decision 2024-02-02, after MAB1-24-001 was made -> MAB1-24-001 (D8)", outcome=NC,
     f=["MAB1-24-001"], patch=S(L("processes", "P-MAB1"), concurrent_validation_approved_date="2024-02-02"),
     covers=["step:3", "d8:concurrent_before_manufacture", "boundary:above"])
case(R, "P-MAB1 without concurrent decision: -001 and -002 released before the report", outcome=NC,
     f=["MAB1-24-001", "MAB1-24-002"], patch=S(L("processes", "P-MAB1"), concurrent_validation_approved_date=None),
     covers=["step:3", "step:4"])
case(R, "P-MAB1 report null: PPQ batches valid by the concurrent decision; non-PPQ releases invalid", outcome=NC,
     f=["MAB1-24-004", "MAB1-26-006", "MAB1-26-008"],
     patch=S(L("processes", "P-MAB1"), validation_report_approved_date=None), covers=["step:3"])
case(R, "BUF-25-001 (PPQ, no concurrent decision) released 2025-05-14 before P-BUF report 2025-05-15 -> BUF-25-001",
     outcome=NC, f=["BUF-25-001"], patch=S(L("batches", "BUF-25-001"), released_on="2025-05-14"), covers=["step:3"])
case(R, "BUF-25-001 released 2025-05-15, the report day -> compliant", outcome=C,
     patch=S(L("batches", "BUF-25-001"), released_on="2025-05-15"), covers=["step:3", "boundary:at"])
case(R, "MAB1-26-009 released on evaluation_date (V12 equality) -> compliant", outcome=C,
     patch=S(L("batches", "MAB1-26-009"), released_on=EVAL), covers=["step:3", "v12:at"])
finish(R)

# ---------------------------------------------------------------- A15-PV-02
R = "A15-PV-02"
case(R, "Compliant site: P-MAB1 (start 2024-02-01): BR-2000 qualified to PQ, CHR-01 to OQ (pv_level, D21); P-BUF "
        "(start 2025-04-01): TANK-05 to OQ (pq_required false, D2), WFI-01 to PQ; P-ADC not started", outcome=C,
     covers=["step:2", "step:3", "step:4", "d21:pv_level", "d2:pq_not_required"])
case(R, "No process started -> not_applicable", outcome=NA,
     patch=[*S(L("processes", "P-MAB1"), validation_start_date=None), *S(L("processes", "P-BUF"), validation_start_date=None)],
     covers=["step:2"])
case(R, "P-ADC validation started 2026-06-20 with BR-500 IQ unfinished -> P-ADC/BR-500", outcome=NC,
     f=["P-ADC/BR-500"], patch=S(L("processes", "P-ADC"), validation_start_date="2026-06-20"), covers=["step:3", "step:4"])
case(R, "P-BUF validation start 2025-03-09, before TANK-05 IQOQ report 2025-03-10 -> P-BUF/TANK-05", outcome=NC,
     f=["P-BUF/TANK-05"], patch=S(L("processes", "P-BUF"), validation_start_date="2025-03-09"),
     covers=["step:3", "boundary:above"])
case(R, "P-BUF validation start 2025-03-10 = TANK-05 report day -> compliant", outcome=C,
     patch=S(L("processes", "P-BUF"), validation_start_date="2025-03-10"), covers=["step:3", "boundary:at"])
case(R, "CHR-01 pq_with_process_validation false: PQ needed at P-MAB1 start 2024-02-01 -> P-MAB1/CHR-01 (D21)",
     outcome=NC, f=["P-MAB1/CHR-01"], patch=S(L("items", "CHR-01"), pq_with_process_validation=False),
     covers=["step:3", "d21:pv_level"])
case(R, "TANK-05 pq_required true -> P-BUF/TANK-05 (D2)", outcome=NC, f=["P-BUF/TANK-05"],
     patch=S(L("items", "TANK-05"), pq_required=True), covers=["step:3", "d2:pq_not_required"])
case(R, "TANK-05 added to P-MAB1 (start 2024-02-01, TANK-05 qualified 2025-03-10) -> P-MAB1/TANK-05; P-BUF fine",
     outcome=NC, f=["P-MAB1/TANK-05"], patch=S(L("processes", "P-MAB1"), item_ids=["BR-2000", "CHR-01", "TANK-05"]),
     covers=["step:3", "extra:per_process"])
case(R, "WFI-01 OQ report 2025-04-02 after P-BUF start 2025-04-01 (conditional release 2022-04-08 does not count) "
        "-> P-BUF/WFI-01", outcome=NC, f=["P-BUF/WFI-01"], patch=S(ST("WFI-01", "OQ"), report_approved_date="2025-04-02"),
     covers=["step:3", "ic07:conditional_release_not_qualifying"])
case(R, "BR-2000 PQ moved to requalification cycle: initial cycle lacks pq (D20) -> P-MAB1/BR-2000", outcome=NC,
     f=["P-MAB1/BR-2000"], patch=S(ST("BR-2000", "PQ"), cycle_id="RQ-2025", cycle_type="requalification"),
     covers=["step:3", "d20:initial_cycle_only"])
case(R, "CHR-01 initial IQOQ covers [iq, oq, pq] (V17)", outcome=INV, patch=S(ST("CHR-01", "IQOQ"), covers=["iq", "oq", "pq"]),
     covers=["step:1", "v17:initial_cycle"])
case(R, "CHR-01 post-change PC2-PQ covers [oq, pq]: allowed (D29) -> compliant", outcome=C,
     patch=S(ST("CHR-01", "PC2-PQ"), covers=["oq", "pq"]), covers=["step:3", "d29:post_change_combined_ok"])
case(R, "BR-2000 PQ in second initial cycle (V16)", outcome=INV, patch=S(ST("BR-2000", "PQ"), cycle_id="INIT-2"),
     covers=["step:1", "v16:one_initial_cycle"])
case(R, "Two processes fail: sorted", outcome=NC, f=["P-ADC/BR-500", "P-BUF/TANK-05"],
     patch=[*S(L("processes", "P-ADC"), validation_start_date="2026-06-20"),
            *S(L("processes", "P-BUF"), validation_start_date="2025-03-09")], covers=["step:4"])
case(R, "P-ADC validation started on evaluation_date (V12 equality) -> P-ADC/BR-500", outcome=NC, f=["P-ADC/BR-500"],
     patch=S(L("processes", "P-ADC"), validation_start_date=EVAL), covers=["step:3", "v12:at"])
case(R, "P-BUF item_ids with a duplicate TANK-05 (V5 set) -> compliant", outcome=C,
     patch=S(L("processes", "P-BUF"), item_ids=["TANK-05", "TANK-05", "WFI-01"]), covers=["step:3", "v5:duplicates_ok"])
finish(R)

# ---------------------------------------------------------------- A15-PV-03
R = "A15-PV-03"
case(R, "Compliant site: P-MAB1 protocol 2024-01-25 <= start 2024-02-01; P-BUF 2025-03-15 <= 2025-04-01; P-ADC not "
        "started", outcome=C, covers=["step:2", "step:3", "step:4"])
case(R, "No process started -> not_applicable", outcome=NA,
     patch=[*S(L("processes", "P-MAB1"), validation_start_date=None), *S(L("processes", "P-BUF"), validation_start_date=None)],
     covers=["step:2"])
case(R, "P-MAB1 protocol 2024-02-02, after start -> P-MAB1", outcome=NC, f=["P-MAB1"],
     patch=S(L("processes", "P-MAB1"), validation_protocol_approved_date="2024-02-02"), covers=["step:3", "boundary:above"])
case(R, "P-MAB1 protocol on the start day -> compliant", outcome=C,
     patch=S(L("processes", "P-MAB1"), validation_protocol_approved_date="2024-02-01"), covers=["step:3", "boundary:at"])
case(R, "P-MAB1 protocol null -> P-MAB1, a mandatory finding (non_compliant, not recommendation_not_met: D34)",
     outcome=NC, f=["P-MAB1"], patch=S(L("processes", "P-MAB1"), validation_protocol_approved_date=None),
     covers=["step:3", "step:4", "d34:mandatory"])
case(R, "Both started processes fail: sorted", outcome=NC, f=["P-BUF", "P-MAB1"],
     patch=[*S(L("processes", "P-MAB1"), validation_protocol_approved_date=None),
            *S(L("processes", "P-BUF"), validation_protocol_approved_date="2025-04-02")], covers=["step:4"])
case(R, "P-ADC started on evaluation_date without protocol -> P-ADC", outcome=NC, f=["P-ADC"],
     patch=S(L("processes", "P-ADC"), validation_start_date=EVAL), covers=["step:3", "v12:at"])
case(R, "P-ADC started and protocol approved on evaluation_date -> compliant", outcome=C,
     patch=S(L("processes", "P-ADC"), validation_start_date=EVAL, validation_protocol_approved_date=EVAL),
     covers=["step:3", "v12:at"])
finish(R)

# ---------------------------------------------------------------- A15-OV-01
R = "A15-OV-01"
case(R, "Compliant site: P-MAB1 plan 2024-03-15 <= commercial 2024-04-01; P-BUF 2025-05-20 <= 2025-06-01; P-ADC "
        "not commercial", outcome=C, covers=["step:2", "step:3", "step:4", "step:5"])
case(R, "No commercial process -> not_applicable", outcome=NA,
     patch=[*S(L("processes", "P-MAB1"), commercial_since=None), *S(L("processes", "P-BUF"), commercial_since=None)],
     covers=["step:2"])
case(R, "commercial_since 2026-07-01 for both (planned) -> not_applicable", outcome=NA,
     patch=[*S(L("processes", "P-MAB1"), commercial_since=FUT), *S(L("processes", "P-BUF"), commercial_since=FUT)],
     covers=["step:2"])
case(R, "P-MAB1 without plan -> mandatory finding P-MAB1", outcome=NC, fm=["P-MAB1"],
     patch=S(L("processes", "P-MAB1"), cpv_plan_approved_date=None), covers=["step:3", "step:5", "d9:mixed"])
case(R, "P-BUF plan approved 2025-06-02, after commercial_since 2025-06-01 -> recommendation finding (D9)",
     outcome=RNM, fr=["P-BUF"], patch=S(L("processes", "P-BUF"), cpv_plan_approved_date="2025-06-02"),
     covers=["step:4", "step:5", "d9:mixed", "d19:mixed", "boundary:above"])
case(R, "P-BUF plan approved on commercial_since -> compliant", outcome=C,
     patch=S(L("processes", "P-BUF"), cpv_plan_approved_date="2025-06-01"), covers=["step:4", "boundary:at"])
case(R, "P-MAB1 no plan and P-BUF late plan: non_compliant with both lists reported (mixed, S3)", outcome=NC,
     fm=["P-MAB1"], fr=["P-BUF"], patch=[*S(L("processes", "P-MAB1"), cpv_plan_approved_date=None),
                                          *S(L("processes", "P-BUF"), cpv_plan_approved_date="2025-06-02")],
     covers=["step:5", "d19:mixed"])
case(R, "Both late: recommendation findings sorted", outcome=RNM, fr=["P-BUF", "P-MAB1"],
     patch=[*S(L("processes", "P-MAB1"), cpv_plan_approved_date="2024-04-02"),
            *S(L("processes", "P-BUF"), cpv_plan_approved_date="2025-06-02")], covers=["step:4"])
case(R, "P-ADC commercial since evaluation_date without plan -> P-ADC", outcome=NC, fm=["P-ADC"],
     patch=S(L("processes", "P-ADC"), commercial_since=EVAL), covers=["step:2", "step:3"])
case(R, "P-ADC commercial since evaluation_date, plan approved that day (V12 equality) -> compliant", outcome=C,
     patch=S(L("processes", "P-ADC"), commercial_since=EVAL, cpv_plan_approved_date=EVAL), covers=["step:4", "v12:at"])
case(R, "P-ADC commercial since 2026-07-01 (not yet), no plan -> compliant", outcome=C,
     patch=S(L("processes", "P-ADC"), commercial_since=FUT), covers=["step:2"])
finish(R)

# ---------------------------------------------------------------- A15-OV-02
R = "A15-OV-02"
P = "cpv_review_interval_days"
case(R, "Compliant site: P-BUF due 2026-09-11 (review 2026-03-15 + 180), P-MAB1 due 2026-09-27 (2026-03-31 + 180)",
     outcome=C, x=OV02_BASE, covers=["step:2", "step:3", "step:4", "step:5", "step:6", "step:7", "ic06:base_last",
                                     "d9:review_from_last"])
case(R, "P-MAB1 last review 2026-01-01: due 2026-06-30 = evaluation_date (met)", outcome=C,
     x=with_due(OV02_BASE, P_MAB1=due("2026-01-01", 180, "2026-06-30")),
     patch=S(L("processes", "P-MAB1"), last_cpv_review_date="2026-01-01"), covers=["step:5", f"limit:{P}:at"])
case(R, "P-MAB1 last review 2026-01-02: due 2026-07-01", outcome=C,
     x=with_due(OV02_BASE, P_MAB1=due("2026-01-02", 180, "2026-07-01")),
     patch=S(L("processes", "P-MAB1"), last_cpv_review_date="2026-01-02"), covers=["step:5", f"limit:{P}:below"])
case(R, "P-MAB1 last review 2025-12-31: due 2026-06-29 -> P-MAB1", outcome=NC, f=["P-MAB1"],
     x=with_due(OV02_BASE, P_MAB1=due("2025-12-31", 180, "2026-06-29")),
     patch=S(L("processes", "P-MAB1"), last_cpv_review_date="2025-12-31"), covers=["step:6", f"limit:{P}:above"])
case(R, "P-BUF never reviewed: base commercial_since 2025-06-01 + 180 = 2025-11-28 -> P-BUF (IC-06)", outcome=NC,
     f=["P-BUF"], x=with_due(OV02_BASE, P_BUF=due("2025-06-01", 180, "2025-11-28")),
     patch=S(L("processes", "P-BUF"), last_cpv_review_date=None), covers=["step:4", "ic06:base_start", "d9:review_from_last"])
case(R, "P-BUF last review 2025-05-01 before commercial_since: still the base -> due 2025-10-28 -> P-BUF", outcome=NC,
     f=["P-BUF"], x=with_due(OV02_BASE, P_BUF=due("2025-05-01", 180, "2025-10-28")),
     patch=S(L("processes", "P-BUF"), last_cpv_review_date="2025-05-01"), covers=["step:4", "ic06:base_before_start"])
case(R, "P-ADC commercial since evaluation_date, no review: due 2026-12-27", outcome=C,
     x=with_due(OV02_BASE, P_ADC=due("2026-06-30", 180, "2026-12-27")), patch=S(L("processes", "P-ADC"), commercial_since=EVAL),
     covers=["step:4", "ic06:at_start"])
case(R, "P-MAB1 reviewed on evaluation_date (V12 equality): due 2026-12-27", outcome=C,
     x=with_due(OV02_BASE, P_MAB1=due("2026-06-30", 180, "2026-12-27")),
     patch=S(L("processes", "P-MAB1"), last_cpv_review_date=EVAL), covers=["step:4", "v12:at"])
case(R, "No commercial process -> not_applicable", outcome=NA,
     patch=[*S(L("processes", "P-MAB1"), commercial_since=None), *S(L("processes", "P-BUF"), commercial_since=FUT)],
     covers=["step:2", "ic06:not_applicable"])
case(R, "No commercial process and parameter absent -> not_applicable (step 2 before E3)", outcome=NA, pdrop=[P],
     patch=[*S(L("processes", "P-MAB1"), commercial_since=None), *S(L("processes", "P-BUF"), commercial_since=None)],
     covers=["step:2", "precedence:na_before_e3"])
case(R, "No commercial process and parameter 0 (invalid) -> not_applicable (E3 at step 3)", outcome=NA, pset={P: 0},
     patch=[*S(L("processes", "P-MAB1"), commercial_since=None), *S(L("processes", "P-BUF"), commercial_since=None)],
     covers=["step:2", "precedence:na_before_e3"])
case(R, "Both overdue: sorted", outcome=NC, f=["P-BUF", "P-MAB1"],
     x=[{"id": "P-BUF", "due_date": due("2025-06-01", 180, "2025-11-28")},
        {"id": "P-MAB1", "due_date": due("2025-12-31", 180, "2026-06-29")}],
     patch=[*S(L("processes", "P-BUF"), last_cpv_review_date=None),
            *S(L("processes", "P-MAB1"), last_cpv_review_date="2025-12-31")], covers=["step:6"])
int_param_cases(R, P, 1, 36500,
                at_min=([], NC, {"f": ["P-BUF", "P-MAB1"], "x": [{"id": "P-BUF", "due_date": due("2026-03-15", 1, "2026-03-16")},
                                                                 {"id": "P-MAB1", "due_date": due("2026-03-31", 1, "2026-04-01")}]}),
                at_max=([], C, {"x": [{"id": "P-BUF", "due_date": due("2026-03-15", 36500, "2126-02-19")},
                                      {"id": "P-MAB1", "due_date": due("2026-03-31", 36500, "2126-03-07")}]}),
                e2_bad=(S(L("processes", "P-MAB1"), last_cpv_review_date="x"), "P-MAB1 last review 'x'"),
                e3_step="step:3")
case(R, "evaluation_date 9999-12-31, P-MAB1 last review 9999-07-01 + 184: beyond 9999-12-31 -> invalid_input",
     outcome=INV, eval_date="9999-12-31", pset={P: 184},
     patch=S(L("processes", "P-MAB1"), last_cpv_review_date="9999-07-01"), covers=["step:4", "overflow:invalid"])
case(R, "evaluation_date 9999-12-31, P-MAB1 9999-07-01 + 183 = 9999-12-31 (met); P-BUF overdue", outcome=NC,
     f=["P-BUF"], eval_date="9999-12-31", pset={P: 183},
     x=[{"id": "P-BUF", "due_date": due("2026-03-15", 183, "2026-09-14")},
        {"id": "P-MAB1", "due_date": due("9999-07-01", 183, "9999-12-31")}],
     patch=S(L("processes", "P-MAB1"), last_cpv_review_date="9999-07-01"), covers=["step:4", "overflow:max_ok"])
case(R, "Overflow case with parameter absent: parameter_missing (E3 before step 4)", outcome=PM, eval_date="9999-12-31",
     pdrop=[P], patch=S(L("processes", "P-MAB1"), last_cpv_review_date="9999-07-01"),
     covers=["step:3", "precedence:e3_before_overflow"])
finish(R)

# ---------------------------------------------------------------- A15-CL-01
R = "A15-CL-01"
case(R, "Compliant site: E-01, E-02, E-04 covered by CP-01 (validated 2024-01-15 for MAB-A/MAB-B on BR-2000/CHR-01); "
        "E-03 (PEP-C, not validated) verified analytically (D25); validation runs E-05, E-06 excluded (D18)", outcome=C,
     covers=["step:2", "step:3", "step:4", "step:5", "d25:verified_accepted", "d18:validation_run_excluded"])
case(R, "Every event a validation run -> not_applicable (D18)", outcome=NA,
     patch=[rep(f"/cleaning_events/{i}/validation_run", True) for i in range(len(BASE["cleaning_events"]))],
     covers=["step:2", "d18:validation_run_excluded"])
case(R, "E-04 previous product PEP-C (not in validated_products), not verified -> E-04", outcome=NC, f=["E-04"],
     patch=S(L("cleaning_events", "E-04"), previous_product="PEP-C"), covers=["step:3", "step:4", "step:5"])
case(R, "E-04 previous product PEP-C, verified -> compliant (D25)", outcome=C,
     patch=S(L("cleaning_events", "E-04"), previous_product="PEP-C", cleaning_verified=True),
     covers=["step:4", "d25:verified_accepted"])
case(R, "E-04 on WFI-01 (not in validated_item_ids), not verified -> E-04 (D25: equipment scope)", outcome=NC,
     f=["E-04"], patch=S(L("cleaning_events", "E-04"), item_id="WFI-01"), covers=["step:3", "d25:item_scope"])
case(R, "CP-01 validation report 2026-01-10 = E-01 cleaning day -> compliant", outcome=C,
     patch=S(L("cleaning_procedures", "CP-01"), validation_report_approved_date="2026-01-10"), covers=["step:3", "boundary:at"])
case(R, "CP-01 validation report 2026-01-11, after E-01 (not verified) -> E-01", outcome=NC, f=["E-01"],
     patch=S(L("cleaning_procedures", "CP-01"), validation_report_approved_date="2026-01-11"),
     covers=["step:3", "boundary:above"])
case(R, "CP-01 not validated (report null): unverified E-01, E-04 -> findings; verified E-02, E-03 fine", outcome=NC,
     f=["E-01", "E-04"], patch=S(L("cleaning_procedures", "CP-01"), validation_report_approved_date=None), covers=["step:3"])
case(R, "E-05 (CP-02, never validated) as routine, verified -> compliant", outcome=C,
     patch=S(L("cleaning_events", "E-05"), validation_run=False), covers=["step:4"])
case(R, "E-05 as routine, not verified -> E-05", outcome=NC, f=["E-05"],
     patch=S(L("cleaning_events", "E-05"), validation_run=False, cleaning_verified=False), covers=["step:4"])
case(R, "CP-02 report on evaluation_date; E-05 routine unverified cleaned 2026-05-10 before it -> E-05", outcome=NC,
     f=["E-05"], patch=[*S(L("cleaning_procedures", "CP-02"), validation_report_approved_date=EVAL),
                        *S(L("cleaning_events", "E-05"), validation_run=False, cleaning_verified=False)],
     covers=["step:3", "v12:at"])
case(R, "validated_products with a duplicate (V5 set) -> compliant", outcome=C,
     patch=S(L("cleaning_procedures", "CP-01"), validated_products=["MAB-A", "MAB-B", "MAB-A"]),
     covers=["step:3", "v5:duplicates_ok"])
finish(R)

# ---------------------------------------------------------------- A15-CL-02 / CL-03 / CL-04
R = "A15-CL-02"
case(R, "Compliant site: routine events E-01 (4320 = maximum 4320), E-02, E-03, E-04 within CP-01's 4320 min; "
        "E-05/E-06 validation runs excluded", outcome=C, covers=["step:2", "step:3", "step:4", "boundary:at"])
case(R, "All events validation runs -> not_applicable", outcome=NA,
     patch=[rep(f"/cleaning_events/{i}/validation_run", True) for i in range(len(BASE["cleaning_events"]))], covers=["step:2"])
case(R, "E-01 dirty hold 4321 > 4320 -> E-01", outcome=NC, f=["E-01"], patch=S(L("cleaning_events", "E-01"), dirty_hold_minutes=4321),
     covers=["step:3", "step:4", "boundary:above"])
case(R, "E-01 dirty hold 4319 -> compliant", outcome=C, patch=S(L("cleaning_events", "E-01"), dirty_hold_minutes=4319),
     covers=["step:3", "boundary:below"])
case(R, "CP-01 dirty hold not established (null): every routine CP-01 event is a finding (D11)", outcome=NC,
     f=["E-01", "E-02", "E-03", "E-04"], patch=S(L("cleaning_procedures", "CP-01"), validated_max_dirty_hold_minutes=None),
     covers=["step:3", "d11:not_established_finding"])
case(R, "E-05 (CP-02, hold not established) as routine -> E-05 (D11)", outcome=NC, f=["E-05"],
     patch=S(L("cleaning_events", "E-05"), validation_run=False), covers=["step:3", "d11:not_established_finding"])
case(R, "E-06 validation run with dirty hold 99999: excluded (D18) -> compliant", outcome=C,
     patch=S(L("cleaning_events", "E-06"), dirty_hold_minutes=99999), covers=["step:2", "d18:validation_run_excluded"])
case(R, "E-01 dirty hold 0 (lowest valid) -> compliant", outcome=C, patch=S(L("cleaning_events", "E-01"), dirty_hold_minutes=0),
     covers=["step:3", "bound:cleaning_events[].dirty_hold_minutes:min_ok"])
case(R, "CP-01 validated maximum 0 (lowest valid): every routine CP-01 event with a hold > 0 -> findings", outcome=NC,
     f=["E-01", "E-02", "E-03", "E-04"], patch=S(L("cleaning_procedures", "CP-01"), validated_max_dirty_hold_minutes=0),
     covers=["step:3", "bound:cleaning_procedures[].validated_max_dirty_hold_minutes:min_ok"])
case(R, "E-01 dirty hold 10**15 (no upper bound) -> E-01", outcome=NC, f=["E-01"],
     patch=S(L("cleaning_events", "E-01"), dirty_hold_minutes=10 ** 15), covers=["step:3", "extra:no_upper_bound"])
finish(R)

R = "A15-CL-03"
case(R, "Compliant site: E-01 used after 10080 = maximum; E-04 5000; E-02 exceeded but ended by re-cleaning (D24); "
        "E-03 hold not ended", outcome=C, covers=["step:2", "step:3", "step:4", "boundary:at", "d24:reclean_ok"])
case(R, "No routine hold ended by use -> not_applicable", outcome=NA,
     patch=[*S(L("cleaning_events", "E-01"), clean_hold_ended_by="reclean"),
            *S(L("cleaning_events", "E-04"), clean_hold_ended_by="reclean")], covers=["step:2", "d24:reclean_ok"])
case(R, "E-01 clean hold 10081, used -> E-01", outcome=NC, f=["E-01"], patch=S(L("cleaning_events", "E-01"), clean_hold_minutes=10081),
     covers=["step:3", "step:4", "boundary:above"])
case(R, "E-02 (12000 > 10080) ended by use instead of re-cleaning -> E-02 (D24)", outcome=NC, f=["E-02"],
     patch=S(L("cleaning_events", "E-02"), clean_hold_ended_by="use"), covers=["step:3", "d24:use_after_expiry"])
case(R, "E-01 clean hold 99999 ended by re-cleaning -> compliant (D24)", outcome=C,
     patch=S(L("cleaning_events", "E-01"), clean_hold_minutes=99999, clean_hold_ended_by="reclean"),
     covers=["step:2", "d24:reclean_ok"])
case(R, "CP-01 clean hold not established (null): E-01 and E-04 (used) -> findings (D11)", outcome=NC, f=["E-01", "E-04"],
     patch=S(L("cleaning_procedures", "CP-01"), validated_max_clean_hold_minutes=None),
     covers=["step:3", "d11:not_established_finding"])
case(R, "E-06 validation run used after 99999 min: excluded (D18)", outcome=C,
     patch=S(L("cleaning_events", "E-06"), clean_hold_minutes=99999), covers=["step:2", "d18:validation_run_excluded"])
case(R, "E-01 clean hold 0 (lowest valid) -> compliant", outcome=C, patch=S(L("cleaning_events", "E-01"), clean_hold_minutes=0),
     covers=["step:3", "bound:cleaning_events[].clean_hold_minutes:min_ok"])
case(R, "CP-01 validated clean hold 0: E-01 and E-04 -> findings", outcome=NC, f=["E-01", "E-04"],
     patch=S(L("cleaning_procedures", "CP-01"), validated_max_clean_hold_minutes=0),
     covers=["step:3", "bound:cleaning_procedures[].validated_max_clean_hold_minutes:min_ok"])
case(R, "E-05 routine with hold ended by use (CP-02 not established) -> E-05", outcome=NC, f=["E-05"],
     patch=S(L("cleaning_events", "E-05"), validation_run=False, clean_hold_minutes=60, clean_hold_ended_by="use"),
     covers=["step:3", "d11:not_established_finding"])
finish(R)

R = "A15-CL-04"
case(R, "Compliant site: E-01 campaign 6 = maximum 6; others below", outcome=C,
     covers=["step:2", "step:3", "step:4", "boundary:at", "d18:validation_run_excluded"])
case(R, "All events validation runs -> not_applicable", outcome=NA,
     patch=[rep(f"/cleaning_events/{i}/validation_run", True) for i in range(len(BASE["cleaning_events"]))], covers=["step:2"])
case(R, "E-01 campaign 7 -> E-01", outcome=NC, f=["E-01"], patch=S(L("cleaning_events", "E-01"), campaign_batches=7),
     covers=["step:3", "step:4", "boundary:above"])
case(R, "E-01 campaign 5 -> compliant", outcome=C, patch=S(L("cleaning_events", "E-01"), campaign_batches=5),
     covers=["step:3", "boundary:below"])
case(R, "CP-01 campaign not established -> E-01..E-04 (D11)", outcome=NC, f=["E-01", "E-02", "E-03", "E-04"],
     patch=S(L("cleaning_procedures", "CP-01"), validated_max_campaign_batches=None),
     covers=["step:3", "d11:not_established_finding"])
case(R, "CP-01 validated campaign 1 (lowest valid): E-01 (6), E-02 (3), E-03 (2) -> findings; E-04 (1) fine",
     outcome=NC, f=["E-01", "E-02", "E-03"], patch=S(L("cleaning_procedures", "CP-01"), validated_max_campaign_batches=1),
     covers=["step:3", "bound:cleaning_procedures[].validated_max_campaign_batches:min_ok"])
case(R, "E-06 validation run with campaign 50 excluded (D18) -> compliant", outcome=C,
     patch=S(L("cleaning_events", "E-06"), campaign_batches=50), covers=["step:2", "d18:validation_run_excluded"])
case(R, "E-02 campaign 1 (lowest valid) -> compliant", outcome=C, patch=S(L("cleaning_events", "E-02"), campaign_batches=1),
     covers=["step:3", "bound:cleaning_events[].campaign_batches:min_ok"])
case(R, "E-05 routine (CP-02 campaign not established) -> E-05 (D11)", outcome=NC, f=["E-05"],
     patch=S(L("cleaning_events", "E-05"), validation_run=False), covers=["step:3", "d11:not_established_finding"])
finish(R)

# ---------------------------------------------------------------- A15-CL-05
R = "A15-CL-05"
P = "min_cleaning_validation_runs"
case(R, "Compliant site: CP-01 validated with 3 runs = minimum 3; CP-02 not validated (not in V)", outcome=C,
     covers=["step:2", "step:3", "step:4", "step:5", f"limit:{P}:at"])
case(R, "Minimum 2, CP-01 3 runs -> compliant", outcome=C, pset={P: 2}, covers=["step:4", f"limit:{P}:below"])
case(R, "Minimum 4, CP-01 3 runs -> CP-01", outcome=NC, f=["CP-01"], pset={P: 4}, covers=["step:4", "step:5", f"limit:{P}:above"])
case(R, "CP-01 runs 2 < 3 -> CP-01", outcome=NC, f=["CP-01"], patch=S(L("cleaning_procedures", "CP-01"), validation_runs_passed=2),
     covers=["step:4"])
case(R, "CP-01 runs 0 (lowest valid) -> CP-01", outcome=NC, f=["CP-01"],
     patch=S(L("cleaning_procedures", "CP-01"), validation_runs_passed=0),
     covers=["step:4", "bound:cleaning_procedures[].validation_runs_passed:min_ok"])
case(R, "CP-02 validated on evaluation_date with 1 run -> CP-02", outcome=NC, f=["CP-02"],
     patch=S(L("cleaning_procedures", "CP-02"), validation_report_approved_date=EVAL), covers=["step:4", "v12:at"])
case(R, "Both procedures below the minimum: sorted", outcome=NC, f=["CP-01", "CP-02"],
     patch=S(L("cleaning_procedures", "CP-02"), validation_report_approved_date="2026-06-01"), pset={P: 4},
     covers=["step:5"])
case(R, "No validated procedure -> not_applicable", outcome=NA,
     patch=S(L("cleaning_procedures", "CP-01"), validation_report_approved_date=None), covers=["step:2"])
case(R, "No validated procedure and parameter absent -> not_applicable (step 2 before E3)", outcome=NA, pdrop=[P],
     patch=S(L("cleaning_procedures", "CP-01"), validation_report_approved_date=None), covers=["step:2", "precedence:na_before_e3"])
case(R, "No validated procedure and parameter 0 (invalid) -> not_applicable", outcome=NA, pset={P: 0},
     patch=S(L("cleaning_procedures", "CP-01"), validation_report_approved_date=None), covers=["step:2", "precedence:na_before_e3"])
case(R, "validation_runs_passed 10**9 (no upper bound) -> compliant", outcome=C,
     patch=S(L("cleaning_procedures", "CP-01"), validation_runs_passed=10 ** 9), covers=["step:4", "extra:no_upper_bound"])
int_param_cases(R, P, 1, 100, at_min=([], C, {}), at_max=([], NC, {"f": ["CP-01"]}),
                e2_bad=(S(L("cleaning_procedures", "CP-01"), validation_runs_passed=-1), "CP-01 runs -1"), e3_step="step:3")
finish(R)

# ---------------------------------------------------------------- A15-CL-06
R = "A15-CL-06"
P = "min_recovery_percent"
case(R, "Compliant site: recoveries 85, 92.5, 104.2, 70 (= minimum), 88.8", outcome=C,
     covers=["step:2", "step:3", "step:4", "step:5", f"limit:{P}:at"])
case(R, "R-04 recovery '69.999999' < 70 (exact comparison) -> R-04 (recommendation)", outcome=RNM, f=["R-04"],
     patch=S(L("residue_results", "R-04"), recovery_percent="69.999999"),
     covers=["step:4", "step:5", f"limit:{P}:above", "d19:recommendation", "boundary:above"])
case(R, "R-04 recovery '70.000001' -> compliant", outcome=C, patch=S(L("residue_results", "R-04"), recovery_percent="70.000001"),
     covers=["step:4", f"limit:{P}:below"])
case(R, "R-04 recovery '70.0' equals 70 -> compliant", outcome=C, patch=S(L("residue_results", "R-04"), recovery_percent="70.0"),
     covers=["step:4", "boundary:at"])
case(R, "residue_results empty -> not_applicable", outcome=NA, patch=[rep("/residue_results", [])], covers=["step:2"])
case(R, "residue_results empty and parameter absent -> not_applicable (step 2 before E3)", outcome=NA, pdrop=[P],
     patch=[rep("/residue_results", [])], covers=["step:2", "precedence:na_before_e3"])
case(R, "residue_results empty and parameter 0 (invalid) -> not_applicable", outcome=NA, pset={P: 0},
     patch=[rep("/residue_results", [])], covers=["step:2", "precedence:na_before_e3"])
case(R, "Minimum 86: R-01 (85) and R-04 (70) -> findings sorted", outcome=RNM, f=["R-01", "R-04"], pset={P: 86},
     covers=["step:4"])
case(R, "R-01 recovery '999999999.999999' (largest decimal, V11) -> compliant", outcome=C,
     patch=S(L("residue_results", "R-01"), recovery_percent="999999999.999999"), covers=["step:4", "v11:max_ok"])
case(R, "R-01 recovery '0.000001' (smallest > 0) -> R-01", outcome=RNM, f=["R-01"],
     patch=S(L("residue_results", "R-01"), recovery_percent="0.000001"), covers=["step:4", "v11:min_ok"])
case(R, "Unnamed residue fields malformed (measured 'x', sample_type 'tape'): not validated (V1) -> compliant",
     outcome=C, patch=S(L("residue_results", "R-01"), measured="x", sample_type="tape"), covers=["v1:unnamed_field_ignored"])
int_param_cases(R, P, 1, 100, at_min=([], C, {}), at_max=([], RNM, {"f": ["R-01", "R-02", "R-04", "R-05"]}),
                e2_bad=(S(L("residue_results", "R-01"), recovery_percent=85), "R-01 recovery JSON number 85"),
                e3_step="step:3")
finish(R)

# ---------------------------------------------------------------- A15-CM-01
R = "A15-CM-01"
X_PRODUCTS = lambda pde, batch, dose: [  # noqa: E731
    *APP("/products", {"product_id": "X-PREV", "hbel_basis": "pde", "pde_mg_per_day": pde, "min_batch_size_kg": "1",
                       "max_daily_dose_mg": "1"}),
    *APP("/products", {"product_id": "X-NEXT", "hbel_basis": "pde", "pde_mg_per_day": "1", "min_batch_size_kg": batch,
                       "max_daily_dose_mg": dose})]
X_LIMIT = lambda area, rec: APP("/cleaning_limits", {  # noqa: E731
    "limit_id": "L-X", "train_id": "TRAIN-FILL", "previous_product": "X-PREV", "next_product": "X-NEXT",
    "shared_surface_area_cm2": area, "recorded_limit_ug_per_cm2": rec})


def xlim(maco, limit, pde, batch, dose, area):
    return cl("L-X", maco, limit, pde, batch, dose, area)


case(R, "Compliant site: calculated limits L-BA 36.1 (recorded 36.1, equal), L-BC 2110, L-CA 1.05, L-CB 0.455, "
        "L-OLD 947 (recorded stricter); L-AB, L-AC (MAB-A inactivation_justified, D17) recorded", outcome=C,
     x=CM01_BASE, covers=["step:2", "step:3", "step:4", "step:5", "step:6", "step:7", "d12:company_method",
                          "d17:inactivation_recorded_ok", "d27:products_table", "d14:boundary_at"])
case(R, "No cleaning limits -> not_applicable, calculated_limits empty", outcome=NA, patch=[rep("/cleaning_limits", [])],
     covers=["step:2"])
case(R, "Only inactivation_justified limits: L empty, calculated_limits empty, compliant", outcome=C, x=[],
     patch=[rep("/cleaning_limits", [get("cleaning_limits", "L-AB"), get("cleaning_limits", "L-AC")])],
     covers=["step:3", "extra:no_pde_limits"])
case(R, "L-BA recorded 36.100001 > rounded limit 36.1, although below the exact 36.166.. (R4: compare with the rounded "
        "limit, D14) -> L-BA", outcome=RNM, f=["L-BA"], x=CM01_BASE,
     patch=S(L("cleaning_limits", "L-BA"), recorded_limit_ug_per_cm2="36.100001"),
     covers=["step:5", "step:6", "d14:boundary_above", "d14:rounded_not_exact", "d19:recommendation"])
case(R, "L-BA recorded 36.099999 < 36.1 -> compliant", outcome=C, x=CM01_BASE,
     patch=S(L("cleaning_limits", "L-BA"), recorded_limit_ug_per_cm2="36.099999"), covers=["step:5", "boundary:below"])
case(R, "L-BA PDE-based without recorded limit -> L-BA (D26); still in calculated_limits", outcome=RNM, f=["L-BA"],
     x=CM01_BASE, patch=S(L("cleaning_limits", "L-BA"), recorded_limit_ug_per_cm2=None),
     covers=["step:5", "d26:no_recorded_finding", "null_allowed:cleaning_limits[].recorded_limit_ug_per_cm2"])
case(R, "L-AB (inactivation_justified) without recorded limit -> L-AB (D17); not in calculated_limits", outcome=RNM,
     f=["L-AB"], x=CM01_BASE, patch=S(L("cleaning_limits", "L-AB"), recorded_limit_ug_per_cm2=None),
     covers=["step:5", "d17:inactivation_without_recorded"])
case(R, "L-AB and L-BA without recorded limit: findings sorted", outcome=RNM, f=["L-AB", "L-BA"], x=CM01_BASE,
     patch=[*S(L("cleaning_limits", "L-AB"), recorded_limit_ug_per_cm2=None),
            *S(L("cleaning_limits", "L-BA"), recorded_limit_ug_per_cm2=None)], covers=["step:5", "step:6"])
case(R, "L-BC recorded 3000 > calculated 2110 -> L-BC", outcome=RNM, f=["L-BC"], x=CM01_BASE,
     patch=S(L("cleaning_limits", "L-BC"), recorded_limit_ug_per_cm2="3000"), covers=["step:5"])
case(R, "MAB-A switched to a PDE basis (pde 0.5): L-AB F1 = 0.5*18.5e6/1200 = 7708.33.. -> 7700; F2 = "
        "rd3(7708333.3../1185000 = 6.5049..) = 6.5 < recorded 10 -> L-AB; L-AC F1 = 0.5*4.2e6/2.5 = 840000 -> 840000; "
        "F2 = rd3(840000000/952300.5 = 882.07..) = 882 >= recorded 4", outcome=RNM, f=["L-AB"],
     x=with_limits(cl("L-AB", "7700", "6.5", "0.5", "18.5", "1200", "1185000"),
                   cl("L-AC", "840000", "882", "0.5", "4.2", "2.5", "952300.5")),
     patch=S(L("products", "MAB-A"), hbel_basis="pde", pde_mg_per_day="0.5"), covers=["step:3", "step:4", "step:5"])
for pde, area, maco, lim, d in [
        ("0.123456", "10000", "0.123", "0.0123", "0.0123456 -> 0.0123"),
        ("1234.5", "1000", "1230", "1230", "1234.5 -> 1230"), ("99.99", "1000", "99.9", "99.9", "99.99 -> 99.9"),
        ("100", "1000", "100", "100", "100 -> 100"), ("0.001", "1000", "0.001", "0.001", "0.001 -> 0.001")]:
    case(R, f"R2 example {d}: X-PREV pde {pde}, X-NEXT batch 1 kg, dose 1000000 mg: F1 = pde = {pde} mg (reported "
            f"{maco}); area {area} cm2: F2 = rd3({pde}*1000/{area}) = {lim}; recorded = {lim} -> compliant", outcome=C,
         x=with_limits(xlim(maco, lim, pde, "1", "1000000", area)),
         patch=[*X_PRODUCTS(pde, "1", "1000000"), *X_LIMIT(area, lim)], covers=["step:3", "step:4", "extra:r2_examples"])
case(R, "R2 + D14: pde 0.123456, area 10000: exact F2 = 0.0123456, rounded 0.0123; recorded 0.01234 lies between "
        "rounded and exact -> L-X (R4 compares with the rounded limit)", outcome=RNM,
     f=["L-X"], x=with_limits(xlim("0.123", "0.0123", "0.123456", "1", "1000000", "10000")),
     patch=[*X_PRODUCTS("0.123456", "1", "1000000"), *X_LIMIT("10000", "0.01234")],
     covers=["step:5", "d14:rounded_not_exact", "d14:boundary_above"])
# Rounding sensitivity (F1, F2): exact values within 1 ppm of a rounding step, so that an error of 1 ppm in any unit
# constant (1000000 mg/kg, 1000 ug/mg) or factor flips the rounded value. Each is asserted by sens() with Fraction.
for pde, side, maco in [("12.299995", "below", "1220"), ("12.300005", "above", "1230")]:
    m = sens(f1(pde, "100", "1000000"), side)
    case(R, f"Rounding sensitivity F1 ({side} a step): pde {pde}, batch 100 kg, dose 1000000 mg: F1 = "
            f"{fmt(m)} mg, within 1 ppm {side} the step 1230 -> reported {maco}; a 1 ppm error in the kg->mg constant "
            "or any factor changes it. Area 34198.5: F2 = rd3(35.966..) = 35.9 (not near a step); recorded 35.9 -> "
            "compliant", outcome=C, x=with_limits(xlim(maco, "35.9", pde, "100", "1000000", "34198.5")),
         patch=[*X_PRODUCTS(pde, "100", "1000000"), *X_LIMIT("34198.5", "35.9")],
         covers=["step:4", f"rounding:f1_{side}"])
for area, side, lim in [("34198.554", "above", "36.1"), ("34198.555", "below", "36")]:
    sens(f1("1234.5678", "1", "1000000") * 1000 / Fr(area), side)
    case(R, f"Rounding sensitivity F2 ({side} a step): F1 = 1234.5678 mg (reported 1230, not near a step); area "
            f"{area}: F1*1000/area = {float(f1('1234.5678', '1', '1000000') * 1000 / Fr(area)):.12f}, within 1 ppm "
            f"{side} 36.1 -> F2 = {lim}; a 1 ppm error in the mg->ug constant or the area changes it; recorded {lim} "
            "-> compliant", outcome=C, x=with_limits(xlim("1230", lim, "1234.5678", "1", "1000000", area)),
         patch=[*X_PRODUCTS("1234.5678", "1", "1000000"), *X_LIMIT(area, lim)], covers=["step:4", f"rounding:f2_{side}"])
case(R, "R3 plain notation of a large value: pde 999999999.999999, batch 999999999.999999 kg, dose 0.000001 mg, area "
        "1 cm2: F1 = 999999999999999998000000000000.000001 -> 999000000000000000000000000000; "
        "F2 = rd3(F1*1000) = 999000000000000000000000000000000; recorded 999999999.999999 -> compliant", outcome=C,
     x=with_limits(xlim("999000000000000000000000000000", "999000000000000000000000000000000", "999999999.999999",
                        "999999999.999999", "0.000001", "1")),
     patch=[*X_PRODUCTS("999999999.999999", "999999999.999999", "0.000001"), *X_LIMIT("1", "999999999.999999")],
     covers=["step:4", "extra:r3_large"])
case(R, "R3 plain notation of a small value: pde 0.000001, batch 0.000001 kg, dose and area 999999999.999999: "
        "F1 = 1e-6/999999999.999999 -> 0.000000000000001; F2 = rd3(1e-3/999999999.999999^2) = "
        "0.000000000000000000001; smallest recorded 0.000001 is higher -> L-X", outcome=RNM, f=["L-X"],
     x=with_limits(xlim("0.000000000000001", "0.000000000000000000001", "0.000001", "0.000001", "999999999.999999",
                        "999999999.999999")),
     patch=[*X_PRODUCTS("0.000001", "0.000001", "999999999.999999"), *X_LIMIT("999999999.999999", "0.000001")],
     covers=["step:5", "extra:r3_small"])
case(R, "Duplicate (train, previous, next) with a new limit_id L-DUP: train_id not named by A15-CM-01, triple not "
        "checked (V6); L-DUP = L-OLD values (42800, 947)", outcome=C,
     x=with_limits(cl("L-DUP", "42800", "947", "1.2", "25", "700", "45250")), patch=V6_PATCH["cleaning_limits:triple"],
     covers=["step:4", "v6:triple_not_named_ok"])
case(R, "products[].max_daily_dose_mg of PEP-C '2.500000' (same value, more digits) -> same limits", outcome=C,
     x=CM01_BASE, patch=S(L("products", "PEP-C"), max_daily_dose_mg="2.500000"), covers=["step:3", "v11:trailing_zeros_ok"])
case(R, "Unnamed field train_id 'A/B' in a limit: not validated (V1) -> compliant", outcome=C, x=CM01_BASE,
     patch=S(L("cleaning_limits", "L-AB"), train_id="A/B"), covers=["v1:unnamed_field_ignored"])
finish(R)

# ---------------------------------------------------------------- A15-CM-02
R = "A15-CM-02"
case(R, "Compliant site (see the baseline arithmetic in the generator): R-01 148 <= 3610 (calculated), R-02 below LOQ "
        "0.0541 <= 2.81, R-03 3.1 <= 250 (recovery 104.2 capped), R-04 258 <= 400, R-05 5.35 <= 19 (area = shared "
        "area)", outcome=C, x=CM02_BASE,
     covers=["step:1", "step:2", "step:3", "step:4", "step:5", "step:6", "step:7", "step:8", "d12:company_method",
             "d27:products_table", "d17:inactivation_recorded_ok", "extra:area_equal_ok"])
case(R, "residue_results empty -> not_applicable", outcome=NA, patch=[rep("/residue_results", [])], covers=["step:3"])
case(R, "residue_results empty but a limit area invalid: invalid_input (E2 at step 1 before step 3)", outcome=INV,
     patch=[rep("/residue_results", []), *S(L("cleaning_limits", "L-AB"), shared_surface_area_cm2="0")],
     covers=["step:1", "precedence:e2_before_na", "invalid:cleaning_limits[].shared_surface_area_cm2"])
case(R, "R-05 sampled area 952300.500001 > shared area 952300.5 -> invalid_input (step 1)", outcome=INV,
     patch=S(L("residue_results", "R-05"), sampled_area_cm2="952300.500001"), covers=["step:1", "extra:area_exceeds_shared"])
case(R, "R-01 sampled area 1185000.000001 > shared area 1185000 -> invalid_input (step 1)", outcome=INV,
     patch=S(L("residue_results", "R-01"), sampled_area_cm2="1185000.000001"), covers=["step:1", "extra:area_exceeds_shared"])
case(R, "No company parameters supplied: none needed (E3 at step 2) -> compliant", outcome=C, x=CM02_BASE, params={},
     covers=["step:2", "call:params_absent_not_needed"])
case(R, "R-01 measured 3100: corrected 3100*100/85 = 3647.05.. > 3610 -> R-01/exceeds; display rd up 3650",
     outcome=RNM, f=["R-01/exceeds"], x=with_results(er("R-01", "3610", "3650", "calculated", value="3100", rec="85")),
     patch=S(L("residue_results", "R-01"), measured="3100"), covers=["step:5", "step:7", "d19:recommendation"])
case(R, "R-01 measured 3068.5: corrected 3068.5*100/85 = 3610 exactly = sample limit -> compliant (R4)", outcome=C,
     x=with_results(er("R-01", "3610", "3610", "calculated", value="3068.5", rec="85")),
     patch=S(L("residue_results", "R-01"), measured="3068.5"), covers=["step:5", "boundary:at"])
case(R, "R-01 measured 3068.500001: corrected 3610.0000011.. > 3610 -> R-01/exceeds; display 3620", outcome=RNM,
     f=["R-01/exceeds"], x=with_results(er("R-01", "3610", "3620", "calculated", value="3068.500001", rec="85")),
     patch=S(L("residue_results", "R-01"), measured="3068.500001"), covers=["step:5", "boundary:above"])
case(R, "R-01 measured 3068.499999: corrected 3609.99999.. -> compliant; display 3610", outcome=C,
     x=with_results(er("R-01", "3610", "3610", "calculated", value="3068.499999", rec="85")),
     patch=S(L("residue_results", "R-01"), measured="3068.499999"), covers=["step:5", "boundary:below"])
case(R, "R-01 measured 3100 with LOQ 3100: corrected LOQ 3647.05.. > 3610 too -> both suffixes (D28)", outcome=RNM,
     f=["R-01/exceeds", "R-01/loq"], x=with_results(er("R-01", "3610", "3650", "calculated", value="3100", rec="85")),
     patch=S(L("residue_results", "R-01"), measured="3100", loq="3100"), covers=["step:5", "d28:loq_suffix", "d28:both_suffixes"])
case(R, "R-02 below LOQ, LOQ 2.6: corrected LOQ 2.6*100/92.5 = 2.8108.. > 2.81 -> R-02/loq only, never /exceeds "
        "(D28); display 2.82", outcome=RNM, f=["R-02/loq"],
     x=with_results(er("R-02", "2.81", "2.82", "recorded", value="2.6", rec="92.5")),
     patch=S(L("residue_results", "R-02"), loq="2.6"), covers=["step:5", "d28:loq_suffix", "d28:below_loq_only_loq"])
case(R, "R-02 below LOQ, LOQ 2.59925: corrected LOQ = 2.81 exactly = sample limit -> compliant (D28)", outcome=C,
     x=with_results(er("R-02", "2.81", "2.81", "recorded", value="2.59925", rec="92.5")),
     patch=S(L("residue_results", "R-02"), loq="2.59925"), covers=["step:5", "d28:loq_at", "boundary:at"])
case(R, "R-02 below LOQ, LOQ 2.599251: corrected LOQ 2.8100010.. > 2.81 -> R-02/loq; display 2.82", outcome=RNM,
     f=["R-02/loq"], x=with_results(er("R-02", "2.81", "2.82", "recorded", value="2.599251", rec="92.5")),
     patch=S(L("residue_results", "R-02"), loq="2.599251"), covers=["step:5", "d28:loq_suffix", "boundary:above"])
case(R, "R-03 measured 251, recovery 104.2 counted as 100 (D13): corrected 251 > 250 -> R-03/exceeds (uncapped "
        "251/1.042 = 240.9 would pass)", outcome=RNM, f=["R-03/exceeds"],
     x=with_results(er("R-03", "250", "251", "recorded", value="251", rec="104.2")),
     patch=S(L("residue_results", "R-03"), measured="251"), covers=["step:5", "d13:recovery_cap"])
case(R, "R-03 measured 250, recovery 100: corrected 250 = limit -> compliant", outcome=C,
     x=with_results(er("R-03", "250", "250", "recorded", value="250", rec="100")),
     patch=S(L("residue_results", "R-03"), measured="250", recovery_percent="100"), covers=["step:5", "d13:recovery_cap"])
case(R, "R-03 measured 250.000001, recovery 100.000001 capped at 100: corrected 250.000001 > 250 -> R-03/exceeds; "
        "display 251", outcome=RNM, f=["R-03/exceeds"],
     x=with_results(er("R-03", "250", "251", "recorded", value="250.000001", rec="100.000001")),
     patch=S(L("residue_results", "R-03"), measured="250.000001", recovery_percent="100.000001"),
     covers=["step:5", "d13:recovery_cap"])
case(R, "D14 double rounding: R-01 swab area 7: F4 = rd3(36.1*7 = 252.7) = 252 (single rounding of 36.166..*7 = "
        "253.16 would give 253); measured 214.2 -> corrected 214.2*100/85 = 252 = limit -> compliant", outcome=C,
     x=with_results(er("R-01", "252", "252", "calculated", limit_exact=rd3(Fr("36.1") * 7), value="214.2", rec="85")),
     patch=S(L("residue_results", "R-01"), sampled_area_cm2="7", measured="214.2"),
     covers=["step:5", "d14:double_rounding", "d14:boundary_at"])
case(R, "D14 double rounding: R-01 swab area 7, measured 214.625 -> corrected 252.5 > 252 -> R-01/exceeds (would "
        "pass against 253 with single rounding); display 253", outcome=RNM, f=["R-01/exceeds"],
     x=with_results(er("R-01", "252", "253", "calculated", value="214.625", rec="85")),
     patch=S(L("residue_results", "R-01"), sampled_area_cm2="7", measured="214.625"),
     covers=["step:5", "d14:double_rounding", "d14:boundary_above"])
case(R, "L-AB without recorded limit: R-03 has no applied limit -> R-03/no_limit, not in evaluated_results (D17)",
     outcome=RNM, f=["R-03/no_limit"], x=with_results(drop=["R-03"]),
     patch=S(L("cleaning_limits", "L-AB"), recorded_limit_ug_per_cm2=None), covers=["step:4", "d17:no_limit_finding"])
case(R, "L-CB recorded null (PDE basis): R-02 uses calculated 0.455 (D26): F5 = rd3(0.455*250000/40000 = 2.84375) = "
        "2.84, source calculated", outcome=C,
     x=with_results(er("R-02", "2.84", "0.0541", "calculated", limit_exact=rd3(Fr("0.455") * 250000 / 40000))),
     patch=S(L("cleaning_limits", "L-CB"), recorded_limit_ug_per_cm2=None),
     covers=["step:4", "d26:calculated_applied", "null_allowed:cleaning_limits[].recorded_limit_ug_per_cm2"])
case(R, "L-BC recorded 3000 > calculated 2110: applied 2110 calculated (F3): F5 = rd3(2110*952300.5/500000 = "
        "4018.70..) = 4010", outcome=C,
     x=with_results(er("R-05", "4010", "5.35", "calculated", limit_exact=rd3(Fr(2110) * Fr("952300.5") / 500000))),
     patch=S(L("cleaning_limits", "L-BC"), recorded_limit_ug_per_cm2="3000"), covers=["step:4", "extra:f3_calculated_stricter"])
case(R, "L-BA recorded 36 < calculated 36.1: applied 36 recorded: F4 = 3600", outcome=C,
     x=with_results(er("R-01", "3600", "148", "recorded", limit_exact=rd3(Fr(36) * 100))),
     patch=S(L("cleaning_limits", "L-BA"), recorded_limit_ug_per_cm2="36"), covers=["step:4", "extra:f3_recorded_stricter"])
case(R, "L-BA recorded 36.100001 > calculated 36.1: applied 36.1 calculated (F3, recorded not stricter)", outcome=C,
     x=CM02_BASE, patch=S(L("cleaning_limits", "L-BA"), recorded_limit_ug_per_cm2="36.100001"),
     covers=["step:4", "extra:f3_calculated_stricter"])
case(R, "R-01 as rinse with 10 mL: F5 = rd3(36.1*100/10) = 361; corrected 148 <= 361", outcome=C,
     x=with_results(er("R-01", "361", "148", "calculated", limit_exact=rd3(Fr("36.1") * 100 / 10))),
     patch=S(L("residue_results", "R-01"), sample_type="rinse", rinse_volume_ml="10"), covers=["step:5", "extra:rinse_f5"])
case(R, "Two results fail: findings sorted by code point", outcome=RNM, f=["R-01/exceeds", "R-02/loq", "R-03/no_limit"],
     x=with_results(er("R-01", "3610", "3650", "calculated", value="3100", rec="85"),
                    er("R-02", "2.81", "2.82", "recorded", value="2.6", rec="92.5"), drop=["R-03"]),
     patch=[*S(L("residue_results", "R-01"), measured="3100"), *S(L("residue_results", "R-02"), loq="2.6"),
            *S(L("cleaning_limits", "L-AB"), recorded_limit_ug_per_cm2=None)], covers=["step:7"])
case(R, "R-01 below_loq true with measured null: compared at LOQ 1*100/85 = 1.176.. -> display 1.18", outcome=C,
     x=with_results(er("R-01", "3610", "1.18", "calculated", value="1", rec="85")),
     patch=S(L("residue_results", "R-01"), below_loq=True, measured=None), covers=["step:5", "null_allowed:residue_results[].measured"])
case(R, "R-01 measured == loq (V13 equality) 1 -> corrected 1.176.. display 1.18", outcome=C,
     x=with_results(er("R-01", "3610", "1.18", "calculated", value="1", rec="85")),
     patch=S(L("residue_results", "R-01"), measured="1"), covers=["step:5", "v13:equal_ok"])
case(R, "R-01 measured '0' with below_loq false: loq 1 > measured (V13)", outcome=INV,
     patch=S(L("residue_results", "R-01"), measured="0"), covers=["step:1", "v13:results.loq_le_measured"])
case(R, "R-01 recovery 50 (below the CL-06 minimum): correction still applied: 125.5*100/50 = 251 -> display 251",
     outcome=C, x=with_results(er("R-01", "3610", "251", "calculated", value="125.5", rec="50")),
     patch=S(L("residue_results", "R-01"), recovery_percent="50"), covers=["step:5"])
case(R, "Inactivation-justified previous product: R-04 (L-AC, recorded 4, area 100 -> 400) measured 280.7: corrected "
        "280.7*100/70 = 401 > 400 -> R-04/exceeds", outcome=RNM, f=["R-04/exceeds"],
     x=with_results(er("R-04", "400", "401", "recorded", value="280.7", rec="70")),
     patch=S(L("residue_results", "R-04"), measured="280.7"), covers=["step:5", "d17:recorded_applied"])
for area, side, lim in [("99.999999", "below", "3600"), ("100.000001", "above", "3610")]:
    v = sens(Fr("36.1") * Fr(area), side)
    case(R, f"Rounding sensitivity F4 ({side} a step): R-01 swab area {area}, applied 36.1: 36.1*{area} = {fmt(v)}, "
            f"within 1 ppm {side} 3610 -> sample limit {lim}; corrected 148 -> compliant", outcome=C,
         x=with_results(er("R-01", lim, "148", "calculated", limit_exact=rd3(v))),
         patch=S(L("residue_results", "R-01"), sampled_area_cm2=area), covers=["step:5", f"rounding:f4_{side}"])
for vol, side, lim in [("40035.587", "above", "2.81"), ("40035.588", "below", "2.8")]:
    v = sens(Fr("0.45") * 250000 / Fr(vol), side)
    case(R, f"Rounding sensitivity F5 ({side} a step): R-02 rinse volume {vol} mL, applied 0.45, area 250000: "
            f"0.45*250000/{vol} = {float(v):.12f}, within 1 ppm {side} 2.81 -> sample limit {lim}; corrected 0.0541 "
            "-> compliant", outcome=C, x=with_results(er("R-02", lim, "0.0541", "recorded", limit_exact=rd3(v))),
         patch=S(L("residue_results", "R-02"), rinse_volume_ml=vol), covers=["step:5", f"rounding:f5_{side}"])
case(R, "Unnamed field train_id of a limit malformed: not validated (V1)", outcome=C, x=CM02_BASE,
     patch=S(L("cleaning_limits", "L-AB"), train_id=7), covers=["v1:unnamed_field_ignored"])
finish(R)

# ---------------------------------------------------------------- A15-CM-03
R = "A15-CM-03"
case(R, "Compliant site: TRAIN-DS1 has all six ordered pairs of MAB-A, MAB-B, PEP-C; TRAIN-FILL has one product; "
        "L-OLD (pair not on TRAIN-FILL) ignored", outcome=C, covers=["step:2", "step:3", "step:4", "d16:pairwise",
                                                                        "d27:products_table"])
case(R, "No trains and no cleaning limits (nothing refers to a train) -> not_applicable", outcome=NA,
     patch=[rep("/equipment_trains", []), rep("/cleaning_limits", [])], covers=["step:2"])
case(R, "No trains but the cleaning limits still name TRAIN-DS1 / TRAIN-FILL: unresolved train_id (V10) -> "
        "invalid_input before step 2", outcome=INV, patch=[rep("/equipment_trains", [])],
     covers=["step:1", "v10:cleaning_limits[].train_id", "extra:dangling_train_reference"])
case(R, "Every train has at most one product -> not_applicable", outcome=NA,
     patch=S(L("equipment_trains", "TRAIN-DS1"), products=["MAB-A"]), covers=["step:2"])
case(R, "TRAIN-DS1 products [MAB-A, MAB-A] and TRAIN-FILL [MAB-A]: sets of one product -> not_applicable (V5)",
     outcome=NA, patch=S(L("equipment_trains", "TRAIN-DS1"), products=["MAB-A", "MAB-A"]), covers=["step:2", "v5:duplicates_ok"])
case(R, "MAB-B added to TRAIN-FILL: (MAB-B, MAB-A) has L-OLD; (MAB-A, MAB-B) missing -> TRAIN-FILL/MAB-A/MAB-B",
     outcome=RNM, f=["TRAIN-FILL/MAB-A/MAB-B"], patch=S(L("equipment_trains", "TRAIN-FILL"), products=["MAB-A", "MAB-B"]),
     covers=["step:3", "step:4", "d16:pairwise", "d19:recommendation"])
case(R, "L-CB removed -> TRAIN-DS1/PEP-C/MAB-B", outcome=RNM, f=["TRAIN-DS1/PEP-C/MAB-B"], patch=DEL(L("cleaning_limits", "L-CB")),
     covers=["step:3"])
case(R, "L-CB moved to TRAIN-FILL: a limit on another train does not count -> TRAIN-DS1/PEP-C/MAB-B", outcome=RNM,
     f=["TRAIN-DS1/PEP-C/MAB-B"], patch=S(L("cleaning_limits", "L-CB"), train_id="TRAIN-FILL"), covers=["step:3"])
case(R, "No limits at all: six findings sorted", outcome=RNM,
     f=["TRAIN-DS1/MAB-A/MAB-B", "TRAIN-DS1/MAB-A/PEP-C", "TRAIN-DS1/MAB-B/MAB-A", "TRAIN-DS1/MAB-B/PEP-C",
        "TRAIN-DS1/PEP-C/MAB-A", "TRAIN-DS1/PEP-C/MAB-B"], patch=[rep("/cleaning_limits", [])], covers=["step:3", "step:4"])
case(R, "PEP-C added to TRAIN-FILL: (MAB-A, PEP-C) and (PEP-C, MAB-A) missing on TRAIN-FILL", outcome=RNM,
     f=["TRAIN-FILL/MAB-A/PEP-C", "TRAIN-FILL/PEP-C/MAB-A"],
     patch=S(L("equipment_trains", "TRAIN-FILL"), products=["MAB-A", "PEP-C"]), covers=["step:3"])
case(R, "Unnamed limit fields (area 0, recorded 'x') not validated (V1) -> compliant", outcome=C,
     patch=S(L("cleaning_limits", "L-AB"), shared_surface_area_cm2="0", recorded_limit_ug_per_cm2="x"),
     covers=["v1:unnamed_field_ignored"])
finish(R)

# ---------------------------------------------------------------- A15-CC-01
R = "A15-CC-01"
case(R, "Compliant site: implemented CHG-01..CHG-04 assessed on or before implementation, every impact concluded; "
        "CHG-03 no impacts, all on one day; CHG-05 planned (not implemented)", outcome=C,
     covers=["step:2", "step:3", "step:4", "d6:every_change", "d7:per_impact"])
case(R, "No implemented change (all implementation_date null) -> not_applicable", outcome=NA,
     patch=[rep(f"/changes/{i}/implementation_date", None) for i in range(len(BASE["changes"]))],
     covers=["step:2", "null_allowed:changes[].implementation_date"])
case(R, "All implementations planned after evaluation_date -> not_applicable", outcome=NA,
     patch=[rep(f"/changes/{i}/implementation_date", FUT) for i in range(len(BASE["changes"]))], covers=["step:2"])
case(R, "CHG-01 assessment null -> CHG-01", outcome=NC, f=["CHG-01"], patch=S(L("changes", "CHG-01"), assessment_date=None),
     covers=["step:3", "null_allowed:changes[].assessment_date"])
case(R, "CHG-01 assessed 2025-10-21, after implementation 2025-10-20 -> CHG-01", outcome=NC, f=["CHG-01"],
     patch=S(L("changes", "CHG-01"), assessment_date="2025-10-21"), covers=["step:3", "boundary:above"])
case(R, "CHG-01 assessed on the implementation day -> compliant", outcome=C,
     patch=S(L("changes", "CHG-01"), assessment_date="2025-10-20"), covers=["step:3", "boundary:at"])
case(R, "CHG-05 implemented on evaluation_date with an unconcluded impact -> CHG-05 (D7)", outcome=NC, f=["CHG-05"],
     patch=S(L("changes", "CHG-05"), implementation_date=EVAL), covers=["step:3", "d7:per_impact"])
case(R, "CHG-05 implementation 2026-07-01 (planned) with an unconcluded impact -> compliant", outcome=C,
     patch=S(L("changes", "CHG-05"), implementation_date=FUT), covers=["step:2"])
case(R, "CHG-02 item impact unconcluded (revalidation_required null) -> CHG-02 (D7)", outcome=NC, f=["CHG-02"],
     patch=S(IM("CHG-02", "item", "CHR-01"), revalidation_required=None), covers=["step:3", "d7:per_impact"])
case(R, "CHG-03 with an empty impacts list is assessed (IC-13) -> compliant (baseline element)", outcome=C,
     patch=S(L("changes", "CHG-03"), impacts=[]), covers=["step:3"])
case(R, "Two changes fail: sorted", outcome=NC, f=["CHG-01", "CHG-04"],
     patch=[*S(L("changes", "CHG-04"), assessment_date=None), *S(L("changes", "CHG-01"), assessment_date="2025-10-21")],
     covers=["step:4"])
case(R, "CHG-05 assessed on evaluation_date (V12 equality), not implemented -> compliant", outcome=C,
     patch=S(L("changes", "CHG-05"), assessment_date=EVAL), covers=["step:3", "v12:at"])
case(R, "CHG-01 non-procedure change (procedure_change false): still checked (D6: every change) -> compliant",
     outcome=C, patch=S(L("changes", "CHG-01"), procedure_change=False), covers=["d6:every_change"])
case(R, "Same (item, BR-2000) impact in two changes is allowed (V6 within one change)", outcome=C,
     patch=APP(L("changes", "CHG-03")[0] + "/impacts", {"object_type": "item", "object_id": "BR-2000",
                                                         "revalidation_required": False, "revalidation_approved_date": None,
                                                         "concurrent_validation_approved_date": None}),
     covers=["step:3", "v6:impacts_scoped_ok"])
finish(R)

# ---------------------------------------------------------------- A15-CC-02
R = "A15-CC-02"
case(R, "Compliant site: CHG-01..CHG-04 approved on or before implementation; CHG-05 not implemented (approval null)",
     outcome=C, covers=["step:2", "step:3", "step:4", "d6:every_change"])
case(R, "No implemented change -> not_applicable", outcome=NA,
     patch=[rep(f"/changes/{i}/implementation_date", None) for i in range(len(BASE["changes"]))], covers=["step:2"])
case(R, "CHG-02 approval null -> CHG-02", outcome=NC, f=["CHG-02"], patch=S(L("changes", "CHG-02"), change_approval_date=None),
     covers=["step:3", "step:4"])
case(R, "CHG-02 approved 2026-02-11, after implementation 2026-02-10 -> CHG-02", outcome=NC, f=["CHG-02"],
     patch=S(L("changes", "CHG-02"), change_approval_date="2026-02-11"), covers=["step:3", "boundary:above"])
case(R, "CHG-02 approved on implementation day -> compliant", outcome=C,
     patch=S(L("changes", "CHG-02"), change_approval_date="2026-02-10"), covers=["step:3", "boundary:at"])
case(R, "CHG-05 implemented on evaluation_date without approval -> CHG-05", outcome=NC, f=["CHG-05"],
     patch=S(L("changes", "CHG-05"), implementation_date=EVAL), covers=["step:3"])
case(R, "CHG-05 implemented and approved on evaluation_date (V12 equality) -> compliant", outcome=C,
     patch=S(L("changes", "CHG-05"), implementation_date=EVAL, change_approval_date=EVAL), covers=["step:3", "v12:at"])
case(R, "Two changes fail: sorted", outcome=NC, f=["CHG-02", "CHG-04"],
     patch=[*S(L("changes", "CHG-04"), change_approval_date=None), *S(L("changes", "CHG-02"), change_approval_date=None)],
     covers=["step:4"])
case(R, "CHG-02 without quality unit approval (not a procedure change): A15-CC-02 needs only change_approval_date "
        "(D6) -> compliant (baseline)", outcome=C, covers=["d6:every_change"])
finish(R)

# ---------------------------------------------------------------- A15-CC-03
R = "A15-CC-03"
case(R, "Compliant site: CHG-01/P-MAB1: MAB1-25-005 (PPQ) released 2025-12-01 before revalidation 2025-12-15 under "
        "concurrent decision 2025-11-12 <= manufactured 2025-11-15 (D23); later batches after approval; CHG-02/P-MAB1: "
        "MAB1-26-007B concurrent, -007A and -008 after 2026-04-12; CHG-04/P-MAB1 not required", outcome=C,
     covers=["step:2", "step:3", "step:4", "step:5", "d23:concurrent_revalidation", "d7:per_impact"])
case(R, "No process impact requires revalidation -> not_applicable", outcome=NA,
     patch=[*S(IM("CHG-01", "process", "P-MAB1"), revalidation_required=False),
            *S(IM("CHG-02", "process", "P-MAB1"), revalidation_required=False)], covers=["step:2", "d7:per_impact"])
case(R, "CHG-01/P-MAB1 without concurrent decision: MAB1-25-005 released before the revalidation -> CHG-01/MAB1-25-005",
     outcome=NC, f=["CHG-01/MAB1-25-005"], patch=S(IM("CHG-01", "process", "P-MAB1"), concurrent_validation_approved_date=None),
     covers=["step:3", "step:4"])
case(R, "CHG-01/P-MAB1 concurrent 2025-11-16, after MAB1-25-005 was made -> CHG-01/MAB1-25-005 (D23)", outcome=NC,
     f=["CHG-01/MAB1-25-005"], patch=S(IM("CHG-01", "process", "P-MAB1"), concurrent_validation_approved_date="2025-11-16"),
     covers=["step:3", "boundary:above", "d23:concurrent_revalidation"])
case(R, "CHG-01/P-MAB1 concurrent 2025-11-15 = manufactured_on -> compliant", outcome=C,
     patch=S(IM("CHG-01", "process", "P-MAB1"), concurrent_validation_approved_date="2025-11-15"),
     covers=["step:3", "boundary:at"])
case(R, "CHG-01 revalidation approved 2026-02-02: MAB1-26-006 (not PPQ) released 2026-02-01 before it -> "
        "CHG-01/MAB1-26-006", outcome=NC, f=["CHG-01/MAB1-26-006"],
     patch=S(IM("CHG-01", "process", "P-MAB1"), revalidation_approved_date="2026-02-02"), covers=["step:3"])
case(R, "CHG-01 revalidation approved 2026-02-01 = release of MAB1-26-006 -> compliant", outcome=C,
     patch=S(IM("CHG-01", "process", "P-MAB1"), revalidation_approved_date="2026-02-01"), covers=["step:3", "boundary:at"])
case(R, "CHG-01 revalidation not approved: non-PPQ releases after implementation fail; PPQ ones are concurrent",
     outcome=NC, f=["CHG-01/MAB1-26-006", "CHG-01/MAB1-26-008"],
     patch=S(IM("CHG-01", "process", "P-MAB1"), revalidation_approved_date=None), covers=["step:3", "step:4"])
case(R, "CHG-01 implemented 2025-11-16: MAB1-25-005 (made 2025-11-15) is before the change; without concurrent "
        "decision still compliant", outcome=C,
     patch=[*S(L("changes", "CHG-01"), implementation_date="2025-11-16"),
            *S(IM("CHG-01", "process", "P-MAB1"), concurrent_validation_approved_date=None)], covers=["step:2"])
case(R, "CHG-01 implemented 2025-11-15 = manufactured_on of MAB1-25-005 (included); no concurrent decision -> "
        "CHG-01/MAB1-25-005", outcome=NC, f=["CHG-01/MAB1-25-005"],
     patch=[*S(L("changes", "CHG-01"), implementation_date="2025-11-15"),
            *S(IM("CHG-01", "process", "P-MAB1"), concurrent_validation_approved_date=None)], covers=["step:2", "step:3"])
case(R, "CHG-04/P-MAB1 revalidation_required null (not concluded): not true, excluded -> compliant", outcome=C,
     patch=S(IM("CHG-04", "process", "P-MAB1"), revalidation_required=None), covers=["step:2"])
case(R, "CHG-02 not implemented (implementation 2026-07-01): its pairs vanish; CHG-01 fine -> compliant", outcome=C,
     patch=[*S(L("changes", "CHG-02"), implementation_date=FUT),
            *S(IM("CHG-02", "process", "P-MAB1"), concurrent_validation_approved_date=None)], covers=["step:2"])
case(R, "MAB1-26-009 released on evaluation_date (V12 equality) -> compliant", outcome=C,
     patch=S(L("batches", "MAB1-26-009"), released_on=EVAL), covers=["step:3", "v12:at"])
case(R, "Findings of two changes sorted", outcome=NC, f=["CHG-01/MAB1-25-005", "CHG-02/MAB1-26-007B"],
     patch=[*S(IM("CHG-01", "process", "P-MAB1"), concurrent_validation_approved_date=None),
            *S(IM("CHG-02", "process", "P-MAB1"), concurrent_validation_approved_date=None)], covers=["step:4"])
finish(R)

# ---------------------------------------------------------------- A15-CC-04
R = "A15-CC-04"
case(R, "Compliant site: CHG-04/CP-01 (implemented 2026-02-01, revalidation 2026-03-01): E-02 and E-03 verified "
        "(D25), E-04 cleaned on the approval day; E-01 before the change", outcome=C,
     covers=["step:2", "step:3", "step:4", "d25:verified_accepted", "boundary:at", "d7:per_impact"])
case(R, "CHG-04/CP-01 revalidation not required -> not_applicable", outcome=NA,
     patch=S(IM("CHG-04", "cleaning_procedure", "CP-01"), revalidation_required=False), covers=["step:2", "d7:per_impact"])
case(R, "CHG-04 revalidation approved 2026-03-02, after E-04 (not verified, 2026-03-01) -> CHG-04/E-04", outcome=NC,
     f=["CHG-04/E-04"], patch=S(IM("CHG-04", "cleaning_procedure", "CP-01"), revalidation_approved_date="2026-03-02"),
     covers=["step:3", "step:4", "boundary:above"])
case(R, "CHG-04 revalidation not approved: E-04 (unverified) -> finding; E-02, E-03 verified fine", outcome=NC,
     f=["CHG-04/E-04"], patch=S(IM("CHG-04", "cleaning_procedure", "CP-01"), revalidation_approved_date=None),
     covers=["step:3"])
case(R, "Revalidation not approved and E-02 not verified -> two findings sorted", outcome=NC, f=["CHG-04/E-02", "CHG-04/E-04"],
     patch=[*S(IM("CHG-04", "cleaning_procedure", "CP-01"), revalidation_approved_date=None),
            *S(L("cleaning_events", "E-02"), cleaning_verified=False)], covers=["step:3", "d25:verified_accepted"])
case(R, "Revalidation not approved, E-04 verified, and validation run E-06 re-dated 2026-02-02 (after implementation, "
        "unverified): validation runs are excluded (D18) -> compliant", outcome=C,
     patch=[*S(IM("CHG-04", "cleaning_procedure", "CP-01"), revalidation_approved_date=None),
            *S(L("cleaning_events", "E-04"), cleaning_verified=True),
            *S(L("cleaning_events", "E-06"), cleaned_on="2026-02-02", cleaning_verified=False)],
     covers=["step:2", "d18:validation_run_excluded"])
case(R, "CHG-04 implemented 2026-03-02: E-04 (2026-03-01) before it; revalidation null; E-03 verified -> compliant",
     outcome=C, patch=[*S(L("changes", "CHG-04"), implementation_date="2026-03-02"),
                       *S(IM("CHG-04", "cleaning_procedure", "CP-01"), revalidation_approved_date=None)], covers=["step:2"])
case(R, "CHG-04 implemented 2026-03-01 = E-04 cleaning day: included; revalidation null -> CHG-04/E-04", outcome=NC,
     f=["CHG-04/E-04"], patch=[*S(L("changes", "CHG-04"), implementation_date="2026-03-01"),
                               *S(IM("CHG-04", "cleaning_procedure", "CP-01"), revalidation_approved_date=None)],
     covers=["step:2", "step:3"])
case(R, "CHG-04 not implemented (2026-07-01) -> not_applicable", outcome=NA,
     patch=S(L("changes", "CHG-04"), implementation_date=FUT), covers=["step:2"])
case(R, "E-05 routine (CP-02, no change impact) -> compliant", outcome=C,
     patch=S(L("cleaning_events", "E-05"), validation_run=False, cleaning_verified=False), covers=["step:2"])
case(R, "E-03 cleaned on evaluation_date (V12 equality) -> compliant", outcome=C,
     patch=S(L("cleaning_events", "E-03"), cleaned_on=EVAL), covers=["step:3", "v12:at"])
finish(R)

# ---------------------------------------------------------------- A15-CC-08
R = "A15-CC-08"
case(R, "Compliant site: CHG-01/BR-2000 approved 2025-11-10 before every P-MAB1 batch made from 2025-11-15; "
        "CHG-02/CHR-01 (PQ with process validation): MAB1-26-007A PPQ judged at release 2026-04-15 >= approval "
        "2026-04-10 (D21), MAB1-26-007B skipped (process impact concurrent 2026-02-20 <= made 2026-02-25), -008/-009 "
        "made after approval", outcome=C,
     covers=["step:2", "step:3", "step:4", "step:5", "d21:anchor_released_on", "d22:before_first_batch", "d7:per_impact"])
case(R, "No item impact requires requalification -> not_applicable", outcome=NA,
     patch=[*S(IM("CHG-01", "item", "BR-2000"), revalidation_required=False),
            *S(IM("CHG-02", "item", "CHR-01"), revalidation_required=False)], covers=["step:2", "d7:per_impact"])
case(R, "CHG-01/BR-2000 approved 2025-11-20, after MAB1-25-005 made 2025-11-15 -> CHG-01/BR-2000/MAB1-25-005 (D22)",
     outcome=NC, f=["CHG-01/BR-2000/MAB1-25-005"], patch=S(IM("CHG-01", "item", "BR-2000"), revalidation_approved_date="2025-11-20"),
     covers=["step:3", "step:4", "step:5", "d22:before_first_batch", "boundary:above"])
case(R, "CHG-01/BR-2000 approved 2025-11-15 = manufactured_on -> compliant", outcome=C,
     patch=S(IM("CHG-01", "item", "BR-2000"), revalidation_approved_date="2025-11-15"), covers=["step:4", "boundary:at"])
case(R, "CHG-01/BR-2000 never approved: every P-MAB1 batch made after implementation (unreleased -009 too) -> findings",
     outcome=NC, f=[f"CHG-01/BR-2000/{b}" for b in ["MAB1-25-005", "MAB1-26-006", "MAB1-26-007A", "MAB1-26-007B",
                                                     "MAB1-26-008", "MAB1-26-009"]],
     patch=S(IM("CHG-01", "item", "BR-2000"), revalidation_approved_date=None), covers=["step:4", "d22:before_first_batch"])
case(R, "CHG-02/CHR-01 approved 2026-04-16, after MAB1-26-007A released 2026-04-15 (anchor released_on, D21) -> "
        "CHG-02/CHR-01/MAB1-26-007A", outcome=NC, f=["CHG-02/CHR-01/MAB1-26-007A"],
     patch=S(IM("CHG-02", "item", "CHR-01"), revalidation_approved_date="2026-04-16"),
     covers=["step:3", "d21:anchor_released_on", "boundary:above"])
case(R, "CHG-02/CHR-01 approved 2026-04-15 = release of MAB1-26-007A -> compliant", outcome=C,
     patch=S(IM("CHG-02", "item", "CHR-01"), revalidation_approved_date="2026-04-15"), covers=["step:3", "boundary:at"])
case(R, "CHG-02/CHR-01 never approved, MAB1-26-007A unreleased: -007A skipped (released null), -007B skipped "
        "(concurrent), -008 and -009 (non-PPQ, anchor manufactured_on) -> findings", outcome=NC,
     f=["CHG-02/CHR-01/MAB1-26-008", "CHG-02/CHR-01/MAB1-26-009"],
     patch=[*S(IM("CHG-02", "item", "CHR-01"), revalidation_approved_date=None),
            *S(L("batches", "MAB1-26-007A"), released_on=None)], covers=["step:3", "d21:unreleased_ppq_skipped"])
case(R, "CHG-02 process impact without concurrent decision: MAB1-26-007B not skipped; released 2026-03-20 before "
        "approval 2026-04-10; the process-level date of P-MAB1 and the decision of CHG-01 do not count (D31) -> "
        "CHG-02/CHR-01/MAB1-26-007B", outcome=NC, f=["CHG-02/CHR-01/MAB1-26-007B"],
     patch=S(IM("CHG-02", "process", "P-MAB1"), concurrent_validation_approved_date=None),
     covers=["step:3", "d31:same_change_only"])
case(R, "CHG-02 process impact concurrent 2026-02-25 = manufactured_on of -007B: skipped -> compliant", outcome=C,
     patch=S(IM("CHG-02", "process", "P-MAB1"), concurrent_validation_approved_date="2026-02-25"),
     covers=["step:3", "d31:same_change_only", "boundary:at"])
case(R, "CHG-02 process impact concurrent 2026-02-26, after -007B was made: not skipped -> finding", outcome=NC,
     f=["CHG-02/CHR-01/MAB1-26-007B"],
     patch=S(IM("CHG-02", "process", "P-MAB1"), concurrent_validation_approved_date="2026-02-26"),
     covers=["step:3", "d31:same_change_only"])
case(R, "CHG-02 has no process impact (removed): -007B not skipped even though CHG-01's process impact has a "
        "concurrent decision (D31) -> finding", outcome=NC, f=["CHG-02/CHR-01/MAB1-26-007B"],
     patch=DEL(IM("CHG-02", "process", "P-MAB1")), covers=["step:3", "d31:same_change_only"])
case(R, "CHR-01 pq_with_process_validation false: anchor manufactured_on for every batch; -007A (made 2026-02-15) and "
        "-007B (2026-02-25) before approval 2026-04-10 -> findings (no skip)", outcome=NC,
     f=["CHG-02/CHR-01/MAB1-26-007A", "CHG-02/CHR-01/MAB1-26-007B"],
     patch=S(L("items", "CHR-01"), pq_with_process_validation=False), covers=["step:3", "d21:anchor_released_on"])
case(R, "CHR-01 pq_required false (pq_with_process_validation true): anchor manufactured_on -> same two findings",
     outcome=NC, f=["CHG-02/CHR-01/MAB1-26-007A", "CHG-02/CHR-01/MAB1-26-007B"],
     patch=S(L("items", "CHR-01"), pq_required=False), covers=["step:3", "d21:anchor_released_on"])
case(R, "CHG-01 implemented 2025-11-16 and BR-2000 approved 2025-11-20: MAB1-25-005 (2025-11-15) before the change; "
        "-26-006 onwards after approval -> compliant", outcome=C,
     patch=[*S(L("changes", "CHG-01"), implementation_date="2025-11-16"),
            *S(IM("CHG-01", "item", "BR-2000"), revalidation_approved_date="2025-11-20")], covers=["step:2"])
case(R, "CHG-01 implemented 2025-11-15 = manufactured_on of MAB1-25-005 (included), approval 2025-11-20 -> finding",
     outcome=NC, f=["CHG-01/BR-2000/MAB1-25-005"],
     patch=[*S(L("changes", "CHG-01"), implementation_date="2025-11-15"),
            *S(IM("CHG-01", "item", "BR-2000"), revalidation_approved_date="2025-11-20")], covers=["step:2", "step:4"])
case(R, "BR-2000 removed from P-MAB1: its batches no longer use it; CHG-01/BR-2000 approval null -> compliant (N5)",
     outcome=C, patch=[*S(L("processes", "P-MAB1"), item_ids=["CHR-01"]),
                       *S(IM("CHG-01", "item", "BR-2000"), revalidation_approved_date=None)], covers=["step:2"])
case(R, "CHG-05 (BR-500) implemented on evaluation_date with impact required; P-ADC has no batches -> compliant",
     outcome=C, patch=[*S(L("changes", "CHG-05"), implementation_date=EVAL),
                       *S(IM("CHG-05", "item", "BR-500"), revalidation_required=True)], covers=["step:2"])
case(R, "MAB1-26-009 released on evaluation_date (V12 equality) -> compliant", outcome=C,
     patch=S(L("batches", "MAB1-26-009"), released_on=EVAL), covers=["step:3", "v12:at"])
case(R, "Findings of two changes sorted", outcome=NC, f=["CHG-01/BR-2000/MAB1-25-005", "CHG-02/CHR-01/MAB1-26-007A"],
     patch=[*S(IM("CHG-01", "item", "BR-2000"), revalidation_approved_date="2025-11-20"),
            *S(IM("CHG-02", "item", "CHR-01"), revalidation_approved_date="2026-04-16")], covers=["step:5"])
finish(R)

# ---------------------------------------------------------------- A15-CC-09
R = "A15-CC-09"
case(R, "Compliant site: procedure changes CHG-01 (QU 2025-10-06 <= 2025-10-20) and CHG-03 (same day); CHG-02, "
        "CHG-04 are not procedure changes (no QU approval needed, D6); CHG-05 not implemented", outcome=C,
     covers=["step:2", "step:3", "step:4", "d6:procedure_changes_only"])
case(R, "No implemented procedure change -> not_applicable", outcome=NA,
     patch=[*S(L("changes", "CHG-01"), procedure_change=False), *S(L("changes", "CHG-03"), procedure_change=False)],
     covers=["step:2"])
case(R, "CHG-01 QU approval null -> CHG-01", outcome=NC, f=["CHG-01"], patch=S(L("changes", "CHG-01"), quality_unit_approval_date=None),
     covers=["step:3", "step:4"])
case(R, "CHG-01 QU approval 2025-10-21, after implementation -> CHG-01", outcome=NC, f=["CHG-01"],
     patch=S(L("changes", "CHG-01"), quality_unit_approval_date="2025-10-21"), covers=["step:3", "boundary:above"])
case(R, "CHG-01 QU approval on the implementation day -> compliant", outcome=C,
     patch=S(L("changes", "CHG-01"), quality_unit_approval_date="2025-10-20"), covers=["step:3", "boundary:at"])
case(R, "CHG-02 (resin supplier change, a planned process change) marked procedure_change true as D35 requires, "
        "without QU approval -> CHG-02 (D6, D35)", outcome=NC, f=["CHG-02"],
     patch=S(L("changes", "CHG-02"), procedure_change=True),
     covers=["step:3", "d6:procedure_changes_only", "d35:process_change_marked_procedure"])
case(R, "CHG-05 (procedure change, no QU) implemented on evaluation_date -> CHG-05", outcome=NC, f=["CHG-05"],
     patch=S(L("changes", "CHG-05"), implementation_date=EVAL), covers=["step:2", "step:3"])
case(R, "CHG-05 implemented and QU-approved on evaluation_date (V12 equality) -> compliant", outcome=C,
     patch=S(L("changes", "CHG-05"), implementation_date=EVAL, quality_unit_approval_date=EVAL), covers=["step:3", "v12:at"])
case(R, "Two findings sorted", outcome=NC, f=["CHG-01", "CHG-03"],
     patch=[*S(L("changes", "CHG-03"), quality_unit_approval_date=None),
            *S(L("changes", "CHG-01"), quality_unit_approval_date=None)], covers=["step:4"])
finish(R)


# ====================================================================== output


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "tests/annex15_cases.yaml"))
    args = ap.parse_args()
    if SELF_ERRORS:
        print("Input self-check (V1-V17) failed:\n  " + "\n  ".join(SELF_ERRORS), file=sys.stderr)
        return 1
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))
    assert {c["requirement"] for c in cases} == set(EXEC)
    header = ("# Generated by tests/generate_annex15_cases.py from register/annex15.yaml v"
              f"{REG['catalog']['register_version']} and {BASE_REF} - do not edit by hand.\n"
              "# Case inputs: see tests/annex15_case_inputs.py. Expected outcomes were written by hand from the register;\n"
              "# cleaning-limit numbers are cross-checked in the generator with fractions.Fraction (R1).\n"
              "# Cases tagged d32:current test the current behaviour (C) of the open decision D32.\n")
    body = yaml.safe_dump({"cases": cases}, sort_keys=False, allow_unicode=True, width=120)
    assert yaml.safe_load(body)["cases"] == cases, "YAML round trip changed the cases"
    Path(args.out).write_text(header + body, encoding="utf-8")
    print(f"{len(cases)} cases -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
