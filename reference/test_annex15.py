"""Own tests for the branch 3 reference implementation (reference/annex15.py), written from
register/annex15.yaml v0.4.2 (and the export shape of tests/fixtures/annex15/schema.yaml).

The base export below is written for these tests from the register's export_model; it is compliant for
every executable requirement. Each test changes it to reach one outcome or finding.
"""

import copy
import inspect
import re
from fractions import Fraction

import pytest

import annex15
import gen_annex15_docs
from annex15 import decimal_string, evaluate, round_down_3sf, round_up_3sf

REG = annex15.REGISTER
CONV = REG["conventions"]
EXECUTABLE = {r["id"]: r for r in REG["requirements"] if r.get("executable")}
EVAL = "2026-12-17"
PARAMS = {
    "requalification_interval_days_by_class": {"bioreactor": 365, "chromatography": 730, "utility": 365},
    "cpv_review_interval_days": 365,
    "min_cleaning_validation_runs": 3,
    "min_recovery_percent": 70,
}


def _stage(sid, cycle, ctype, covers, protocol, start, end, report, cond=None, superseded=False, instruments=()):
    return {"stage_id": sid, "cycle_id": cycle, "cycle_type": ctype, "superseded": superseded, "covers": list(covers),
            "protocol_approved_date": protocol, "execution_start_date": start, "execution_end_date": end,
            "report_approved_date": report, "conditional_release_date": cond, "instrument_ids": list(instruments)}


def _limit(lid, prev, nxt, recorded, area="100000", train="TR-1"):
    return {"limit_id": lid, "train_id": train, "previous_product": prev, "next_product": nxt,
            "shared_surface_area_cm2": area, "recorded_limit_ug_per_cm2": recorded}


def base_export():
    return {
        "items": [
            {"item_id": "EQ-1", "item_class": "bioreactor", "gmp_use_since": "2025-03-01", "pq_required": True,
             "pq_with_process_validation": False, "last_requalification_date": "2026-03-01",
             "stages": [
                 _stage("S1", "C1", "initial", ["iq"], "2025-01-01", "2025-01-05", "2025-01-10", "2025-01-15",
                        instruments=["TT-1"]),
                 _stage("S2", "C1", "initial", ["oq"], "2025-01-16", "2025-01-20", "2025-01-25", "2025-02-01",
                        instruments=["TT-1"]),
                 _stage("S3", "C1", "initial", ["pq"], "2025-02-02", "2025-02-05", "2025-02-15", "2025-02-20"),
             ]},
            {"item_id": "EQ-2", "item_class": "chromatography", "gmp_use_since": "2025-06-01", "pq_required": True,
             "pq_with_process_validation": True, "last_requalification_date": None,
             "stages": [
                 _stage("S1", "C1", "initial", ["iq", "oq"], "2025-04-01", "2025-04-05", "2025-04-20", "2025-05-01"),
                 _stage("S2", "C1", "initial", ["pq"], "2025-05-20", "2025-06-01", "2025-07-01", "2025-08-01"),
                 _stage("S3", "C2", "requalification", ["oq", "pq"], "2026-05-01", "2026-05-05", "2026-05-10",
                        "2026-05-15"),
             ]},
            {"item_id": "UT-1", "item_class": "utility", "gmp_use_since": "2027-01-01", "pq_required": False,
             "pq_with_process_validation": False, "last_requalification_date": None, "stages": []},
        ],
        "instruments": [
            {"instrument_id": "TT-1", "calibrations": [
                {"calibrated_on": "2024-12-01", "valid_until": "2025-12-01", "as_found_result": "pass",
                 "as_left_result": "pass", "impact_assessed": False},
                {"calibrated_on": "2025-12-01", "valid_until": "2026-12-01", "as_found_result": "pass",
                 "as_left_result": "pass", "impact_assessed": False},
            ]},
        ],
        "deviations": [
            {"deviation_id": "DV-1", "object_type": "item", "object_id": "EQ-1", "stage_id": "S2",
             "classification": "major", "status": "closed", "closed_date": "2025-01-30", "justified_in_report": False},
            {"deviation_id": "DV-2", "object_type": "item", "object_id": "EQ-2", "stage_id": "S1",
             "classification": "minor", "status": "open", "closed_date": None, "justified_in_report": True},
            {"deviation_id": "DV-3", "object_type": "process", "object_id": "P-1", "stage_id": None,
             "classification": "critical", "status": "closed", "closed_date": "2025-09-01",
             "justified_in_report": False},
        ],
        "processes": [
            {"process_id": "P-1", "validation_approach": "traditional", "item_ids": ["EQ-1", "EQ-2"],
             "validation_protocol_approved_date": "2025-06-01", "validation_start_date": "2025-06-10",
             "validation_report_approved_date": "2025-09-01", "concurrent_validation_approved_date": None,
             "commercial_since": "2025-09-15", "cpv_plan_approved_date": "2025-09-01",
             "last_cpv_review_date": "2026-09-01"},
        ],
        "batches": [
            {"batch_id": "B-1", "process_id": "P-1", "manufactured_on": "2025-06-15", "released_on": "2025-09-05",
             "ppq_batch": True},
            {"batch_id": "B-2", "process_id": "P-1", "manufactured_on": "2026-02-01", "released_on": "2026-03-01",
             "ppq_batch": False},
            {"batch_id": "B-3", "process_id": "P-1", "manufactured_on": "2026-12-10", "released_on": None,
             "ppq_batch": False},
        ],
        "changes": [
            {"change_id": "CH-1", "procedure_change": True, "assessment_date": "2026-01-05",
             "change_approval_date": "2026-01-10", "quality_unit_approval_date": "2026-01-10",
             "implementation_date": "2026-01-15", "impacts": [
                 {"object_type": "item", "object_id": "EQ-1", "revalidation_required": True,
                  "revalidation_approved_date": "2026-01-20", "concurrent_validation_approved_date": None},
                 {"object_type": "process", "object_id": "P-1", "revalidation_required": True,
                  "revalidation_approved_date": "2026-01-25", "concurrent_validation_approved_date": None},
                 {"object_type": "cleaning_procedure", "object_id": "CP-1", "revalidation_required": False,
                  "revalidation_approved_date": None, "concurrent_validation_approved_date": None},
             ]},
            {"change_id": "CH-2", "procedure_change": False, "assessment_date": "2026-04-01",
             "change_approval_date": "2026-04-02", "quality_unit_approval_date": None,
             "implementation_date": "2026-04-10", "impacts": [
                 {"object_type": "cleaning_procedure", "object_id": "CP-1", "revalidation_required": True,
                  "revalidation_approved_date": "2026-04-05", "concurrent_validation_approved_date": None},
             ]},
            {"change_id": "CH-3", "procedure_change": True, "assessment_date": None, "change_approval_date": None,
             "quality_unit_approval_date": None, "implementation_date": "2027-02-01", "impacts": []},
        ],
        "products": [
            {"product_id": "PR-A", "hbel_basis": "pde", "pde_mg_per_day": "0.5", "min_batch_size_kg": "100",
             "max_daily_dose_mg": "500"},
            {"product_id": "PR-B", "hbel_basis": "pde", "pde_mg_per_day": "2", "min_batch_size_kg": "50",
             "max_daily_dose_mg": "1000"},
            {"product_id": "PR-C", "hbel_basis": "inactivation_justified", "pde_mg_per_day": None,
             "min_batch_size_kg": "200", "max_daily_dose_mg": "40"},
        ],
        "cleaning_procedures": [
            {"procedure_id": "CP-1", "validated_products": ["PR-A", "PR-B", "PR-C"],
             "validated_item_ids": ["EQ-1", "EQ-2"], "validation_report_approved_date": "2025-03-01",
             "validation_runs_passed": 3, "validated_max_dirty_hold_minutes": 4320,
             "validated_max_clean_hold_minutes": 10080, "validated_max_campaign_batches": 10},
        ],
        "cleaning_events": [
            {"event_id": "E-1", "procedure_id": "CP-1", "item_id": "EQ-1", "previous_product": "PR-A",
             "cleaned_on": "2025-10-01", "validation_run": False, "cleaning_verified": False,
             "dirty_hold_minutes": 1440, "clean_hold_minutes": 2000, "clean_hold_ended_by": "use",
             "campaign_batches": 5},
            {"event_id": "E-2", "procedure_id": "CP-1", "item_id": "EQ-2", "previous_product": "PR-B",
             "cleaned_on": "2026-06-01", "validation_run": False, "cleaning_verified": False,
             "dirty_hold_minutes": 100, "clean_hold_minutes": None, "clean_hold_ended_by": None,
             "campaign_batches": 3},
            {"event_id": "E-3", "procedure_id": "CP-1", "item_id": "EQ-1", "previous_product": "PR-C",
             "cleaned_on": "2025-02-01", "validation_run": True, "cleaning_verified": False,
             "dirty_hold_minutes": 99999, "clean_hold_minutes": 99999, "clean_hold_ended_by": "use",
             "campaign_batches": 50},
        ],
        "equipment_trains": [{"train_id": "TR-1", "products": ["PR-A", "PR-B", "PR-C"]}],
        "cleaning_limits": [
            _limit("L-AB", "PR-A", "PR-B", "100"),
            _limit("L-AC", "PR-A", "PR-C", "200"),
            _limit("L-BA", "PR-B", "PR-A", "300"),
            _limit("L-BC", "PR-B", "PR-C", "100"),
            _limit("L-CA", "PR-C", "PR-A", "50"),
            _limit("L-CB", "PR-C", "PR-B", "50"),
        ],
        "residue_results": [
            {"result_id": "R-1", "limit_id": "L-AB", "sample_type": "swab", "sampled_area_cm2": "100",
             "rinse_volume_ml": None, "below_loq": False, "measured": "5", "loq": "1", "recovery_percent": "80"},
            {"result_id": "R-2", "limit_id": "L-CA", "sample_type": "rinse", "sampled_area_cm2": "1000",
             "rinse_volume_ml": "500", "below_loq": True, "measured": None, "loq": "0.5",
             "recovery_percent": "120"},
        ],
    }


def run(rid, export=None, evaluation_date=EVAL, params=None):
    return evaluate(rid, base_export() if export is None else export, evaluation_date,
                    PARAMS if params is None else params)


def findings(res):
    return res["findings_mandatory"] + res["findings_recommendation"]


def item(ex, iid):
    return next(i for i in ex["items"] if i["item_id"] == iid)


def stage(ex, iid, sid):
    return next(s for s in item(ex, iid)["stages"] if s["stage_id"] == sid)


def by(ex, section, key, value):
    return next(e for e in ex[section] if e[key] == value)


# --------------------------------------------------------------------------
# Transcription against the register
# --------------------------------------------------------------------------

def _parse_fields(text):
    """'list of {a, b, c: list of {d}}' -> {'a', 'b', ('c', frozenset({'d'}))} as a nested frozenset."""
    text = text.strip()
    m = re.fullmatch(r"list of \{(.*)\}", text, re.DOTALL)
    assert m, text
    body, out, depth, cur = m.group(1), [], 0, ""
    for ch in body:
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
            continue
        depth += ch == "{"
        depth -= ch == "}"
        cur += ch
    out.append(cur.strip())
    fields = set()
    for f in out:
        if ":" in f:
            name, rest = f.split(":", 1)
            fields.add((name.strip(), _parse_fields(rest)))
        else:
            fields.add(f)
    return frozenset(fields)


def _spec_fields(tree):
    return frozenset(f if isinstance(f, str) else (f[0], _spec_fields(f[1])) for f in tree)


def test_executable_set_and_decisions():
    assert set(annex15.SPECS) == set(EXECUTABLE)
    assert len(EXECUTABLE) == 27
    for rid, req in EXECUTABLE.items():
        spec = annex15.SPECS[rid]
        assert spec.decision == req["decision"], rid
        assert spec.severity == req["severity"], rid


@pytest.mark.parametrize("rid", sorted(EXECUTABLE))
def test_inputs_and_parameters_transcribed(rid):
    req, spec = EXECUTABLE[rid], annex15.SPECS[rid]
    assert set(spec.inputs) == set(req["inputs"]), rid
    for name, text in req["inputs"].items():
        if name == "evaluation_date":
            assert spec.inputs[name] is None
        else:
            assert _spec_fields(spec.inputs[name]) == _parse_fields(text), (rid, name)
    assert set(spec.parameters) == set(req.get("parameters") or {}), rid
    assert set(spec.extra) == set(req.get("extra_outputs") or {}) | (
        {"evaluated_results"} if rid == "A15-CM-02" else set()) | (
        {"calculated_limits"} if rid == "A15-CM-01" else set()), rid


def test_interval_and_company_method_forms():
    forms = CONV["forms"]
    assert {r for r, s in annex15.SPECS.items() if "due_dates" in s.extra} == set(forms["interval"]["requirements"])
    assert {r for r in EXECUTABLE if EXECUTABLE[r].get("form") == "company_method"} == \
        set(forms["company_method"]["requirements"])


def test_field_types_cover_export_model():
    model = CONV["export_model"]
    for section, spec in model.items():
        fields = spec[0]
        assert set(annex15.FIELD_TYPES[section]) == set(fields), section
        for f, v in fields.items():
            if isinstance(v, list):
                assert set(annex15.FIELD_TYPES[f"{section}.{f}"]) == set(v[0]), (section, f)


def test_no_limit_values_in_code():
    """Unit conversions and significant figures come from source/annex15_tables.yaml."""
    src = re.sub(r'"""[\s\S]*?"""', "", inspect.getsource(annex15))  # code only (docstrings quote CM-1)
    assert "1000000" not in src and "36500" not in src
    assert annex15.MG_PER_KG == 1000000 and annex15.UG_PER_MG == 1000 and annex15.PERCENT == 100


# --------------------------------------------------------------------------
# Prose next to the code (project principle): generated docstrings
# --------------------------------------------------------------------------

def test_docstrings_are_generated_and_current():
    """Fails when a rule docstring differs from the output of gen_annex15_docs.py."""
    register, extract = gen_annex15_docs.load_register(), gen_annex15_docs.load_extract()
    source = gen_annex15_docs.MODULE_PATH.read_text(encoding="utf-8")
    assert gen_annex15_docs.render(source, register, extract) == source, \
        "run: python reference/gen_annex15_docs.py"


@pytest.mark.parametrize("rid", sorted(EXECUTABLE))
def test_docstring_carries_prose_and_decisions(rid):
    req = EXECUTABLE[rid]
    doc = " ".join(annex15.RULES[rid].__doc__.split())
    extract = gen_annex15_docs.load_extract()
    assert doc.startswith(rid + ":")
    for pid in gen_annex15_docs.paragraph_ids(req):
        assert pid in doc, (rid, pid)
        content, strength, verification = extract[pid]
        assert " ".join(content.split()) in doc, (rid, pid, "extract text")
        assert f"{pid} [strength: {strength}; {verification}]" in doc, (rid, pid, "strength and verification")
    for did in req.get("gate_decisions") or []:
        assert f"{did} [gate decision" in doc, (rid, did)
    for ic in gen_annex15_docs.interpretation_ids(req):
        assert f"{ic} [interpretation]" in doc, (rid, ic)
    if req.get("interpretation"):
        assert f"{rid} [interpretation]" in doc
    if req.get("form") == "company_method":
        assert "CM-1 [company method]" in doc
    if req["severity"] == "recommendation":
        assert "[interpretation: severity recommendation" in doc


@pytest.mark.parametrize("rid", sorted(EXECUTABLE))
def test_every_rule_step_has_a_comment(rid):
    src = inspect.getsource(annex15.RULES[rid]).split('"""')[-1]  # code after the docstring
    steps = re.findall(r"^\s*(\d+)\.", str(EXECUTABLE[rid]["rule"]), re.MULTILINE)
    for n in steps:
        assert re.search(rf"#[^\n]*(?<![\d.]){n}\.", src), (rid, n)


def test_d32_is_open_and_current_behaviour_c():
    d32 = CONV["decisions"]["D32"]
    assert d32["status"] == "open" and d32["current"] == "C"
    ex = base_export()
    s = stage(ex, "EQ-1", "S1")
    s["conditional_release_date"] = "2025-01-01"  # before its own start: no constraint under C
    assert run("A15-QS-01", ex)["outcome"] == "compliant"


# --------------------------------------------------------------------------
# Base export and general conventions
# --------------------------------------------------------------------------

EXPECTED_BASE = {rid: "compliant" for rid in EXECUTABLE}


@pytest.mark.parametrize("rid", sorted(EXECUTABLE))
def test_base_export_compliant(rid):
    res = run(rid)
    assert res["outcome"] == EXPECTED_BASE[rid], (rid, res)
    assert res["findings_mandatory"] == [] and res["findings_recommendation"] == []


@pytest.mark.parametrize("rid", sorted(EXECUTABLE))
def test_output_keys(rid):
    res = run(rid)
    keys = {"outcome", "findings_mandatory", "findings_recommendation"} | set(annex15.SPECS[rid].extra)
    assert set(res) == keys


def test_unknown_requirement_and_non_object_export():
    assert evaluate("A15-XX-99", {}, EVAL, {}) == {"outcome": "invalid_input", "findings_mandatory": [],
                                                    "findings_recommendation": []}
    assert evaluate("A15-SC-01", base_export(), EVAL, PARAMS)["outcome"] == "invalid_input"
    assert evaluate("A15-QS-01", [], EVAL, {})["outcome"] == "invalid_input"
    assert evaluate(None, {}, EVAL, {})["outcome"] == "invalid_input"


def test_decision_name_accepted():
    assert run("qualification_sequence")["outcome"] == "compliant"


@pytest.mark.parametrize("rid", sorted(r for r, req in EXECUTABLE.items() if "evaluation_date" in req["inputs"]))
@pytest.mark.parametrize("bad", [None, "2026-02-30", "2026-1-01", 20261217, "2026-12-17\n", "0000-01-01"])
def test_invalid_evaluation_date(rid, bad):
    assert run(rid, evaluation_date=bad)["outcome"] == "invalid_input"


def test_evaluation_date_ignored_when_not_listed():
    for rid in ("A15-CL-02", "A15-CL-03", "A15-CL-04", "A15-CL-06", "A15-CM-01", "A15-CM-02", "A15-CM-03"):
        assert run(rid, evaluation_date="garbage")["outcome"] == "compliant", rid


def test_evaluation_date_and_parameters_never_read_from_export():
    ex = base_export()
    ex["evaluation_date"] = "1999-01-01"
    ex["company_parameters"] = PARAMS
    assert evaluate("A15-RQ-01", ex, EVAL, {})["outcome"] == "parameter_missing"
    assert evaluate("A15-QS-01", ex, None, {})["outcome"] == "invalid_input"


def test_missing_section_is_null_and_invalid():
    ex = base_export()
    del ex["items"]
    assert run("A15-QS-01", ex)["outcome"] == "invalid_input"
    # but an unlisted section may be missing or malformed (V1)
    ex = base_export()
    ex["residue_results"] = "junk"
    assert run("A15-QS-01", ex)["outcome"] == "compliant"


def test_unnamed_fields_are_ignored():
    ex = base_export()
    item(ex, "EQ-1")["item_class"] = 42  # not named by A15-QS-01
    stage(ex, "EQ-1", "S1")["instrument_ids"] = ["UNKNOWN"]  # not named by A15-QS-01
    assert run("A15-QS-01", ex)["outcome"] == "compliant"
    assert run("A15-RQ-01", ex)["outcome"] == "invalid_input"
    assert run("A15-QS-06", ex)["outcome"] == "invalid_input"


@pytest.mark.parametrize("mutate", [
    lambda ex: stage(ex, "EQ-1", "S1").update(superseded="true"),
    lambda ex: stage(ex, "EQ-1", "S1").update(superseded=None),
    lambda ex: stage(ex, "EQ-1", "S1").pop("superseded"),
    lambda ex: item(ex, "EQ-1").update(item_id="EQ/1"),
    lambda ex: item(ex, "EQ-1").update(item_id=""),
    lambda ex: ex["items"].append("not an object"),
    lambda ex: ex["items"].append(copy.deepcopy(item(ex, "EQ-1"))),           # V6
    lambda ex: item(ex, "EQ-1")["stages"].append(copy.deepcopy(stage(ex, "EQ-1", "S1"))),  # V6 stage_id
    lambda ex: stage(ex, "EQ-1", "S1").update(covers=[]),                      # V4
    lambda ex: stage(ex, "EQ-1", "S1").update(covers=["iq", "pq"]),           # V15
    lambda ex: stage(ex, "EQ-1", "S1").update(covers=["IQ"]),                 # V5 vocabulary
    lambda ex: stage(ex, "EQ-1", "S1").update(cycle_type="periodic"),
    lambda ex: stage(ex, "EQ-1", "S1").update(superseded=0),
    lambda ex: stage(ex, "EQ-1", "S1").update(execution_end_date="2025-01-04"),  # V13 order
    lambda ex: stage(ex, "EQ-1", "S1").update(execution_start_date=None),        # V13 not null only if
    lambda ex: stage(ex, "EQ-1", "S1").update(report_approved_date="2025-01-09"),
    lambda ex: stage(ex, "EQ-1", "S1").update(cycle_type="requalification"),    # V13 one type per cycle_id
    lambda ex: stage(ex, "EQ-1", "S3").update(cycle_id="C9"),                   # V16 two initial cycle_ids
    lambda ex: stage(ex, "EQ-1", "S3").update(report_approved_date="2026-12-18"),  # V12
    lambda ex: stage(ex, "EQ-1", "S3").update(conditional_release_date="2027-01-01"),  # V12
    lambda ex: stage(ex, "EQ-1", "S3").update(report_approved_date="2025-02-31"),
])
def test_invalid_input_qs01(mutate):
    ex = base_export()
    mutate(ex)
    assert run("A15-QS-01", ex)["outcome"] == "invalid_input"


def test_v16_superseded_old_initial_cycle_is_valid():
    ex = base_export()
    for s in item(ex, "EQ-1")["stages"]:
        s["superseded"] = True
    item(ex, "EQ-1")["stages"].append(_stage("S9", "C9", "initial", ["iq", "oq", "pq"], "2025-02-01", "2025-02-02",
                                             "2025-02-10", "2025-02-12"))
    assert run("A15-QS-01", ex)["outcome"] == "compliant"
    assert run("A15-QS-04", ex)["outcome"] == "compliant"


def test_v17_initial_cycle_only():
    ex = base_export()
    stage(ex, "EQ-2", "S1")["covers"] = ["iq"]
    stage(ex, "EQ-2", "S2")["covers"] = ["oq", "pq"]  # combined OQ/PQ in the initial cycle of a PQ-with-PV item
    assert run("A15-QS-04", ex)["outcome"] == "invalid_input"
    assert run("A15-PV-02", ex)["outcome"] == "invalid_input"
    assert run("A15-QS-01", ex)["outcome"] == "compliant"  # V17 fields not all named
    stage(ex, "EQ-2", "S2")["superseded"] = True
    assert run("A15-QS-04", ex)["outcome"] != "invalid_input"
    # requalification cycle S3 with [oq, pq] is allowed in the base export (D29)
    assert run("A15-QS-04")["outcome"] == "compliant"


def test_v17_not_applied_when_pq_with_pv_false():
    ex = base_export()
    stage(ex, "EQ-2", "S1")["covers"] = ["iq"]
    stage(ex, "EQ-2", "S2")["covers"] = ["oq", "pq"]
    item(ex, "EQ-2")["pq_with_process_validation"] = False
    assert run("A15-QS-04", ex)["outcome"] != "invalid_input"


# --------------------------------------------------------------------------
# A15-QS-01 qualification sequence
# --------------------------------------------------------------------------

def test_qs01_not_applicable():
    ex = base_export()
    for i in ex["items"]:
        for s in i["stages"]:
            s.update(execution_start_date=None, execution_end_date=None, report_approved_date=None)
    assert run("A15-QS-01", ex)["outcome"] == "not_applicable"


def test_qs01_start_before_release():
    ex = base_export()
    stage(ex, "EQ-1", "S2")["execution_start_date"] = "2025-01-14"  # S1 report 2025-01-15
    stage(ex, "EQ-1", "S2")["protocol_approved_date"] = "2025-01-14"
    res = run("A15-QS-01", ex)
    assert res["outcome"] == "non_compliant" and res["findings_mandatory"] == ["EQ-1/S2"]


def test_qs01_release_on_start_day_and_conditional_release():
    ex = base_export()
    stage(ex, "EQ-1", "S2")["execution_start_date"] = "2025-01-15"  # same day as S1 report
    assert run("A15-QS-01", ex)["outcome"] == "compliant"
    stage(ex, "EQ-1", "S2")["execution_start_date"] = "2025-01-12"
    stage(ex, "EQ-1", "S1")["conditional_release_date"] = "2025-01-12"
    assert run("A15-QS-01", ex)["outcome"] == "compliant"
    stage(ex, "EQ-1", "S1")["conditional_release_date"] = "2025-01-13"
    assert run("A15-QS-01", ex)["findings_mandatory"] == ["EQ-1/S2"]


def test_qs01_missing_lower_level_initial_vs_partial_cycle():
    ex = base_export()
    stage(ex, "EQ-1", "S1")["superseded"] = True  # IQ no longer in the active initial cycle
    res = run("A15-QS-01", ex)
    assert res["findings_mandatory"] == ["EQ-1/S2", "EQ-1/S3"]  # one finding per stage
    # requalification cycle covering only oq+pq: iq counts as satisfied (D20)
    assert run("A15-QS-01")["outcome"] == "compliant"


def test_qs01_unreleased_lower_stage_in_requalification_cycle():
    ex = base_export()
    item(ex, "EQ-2")["stages"].append(_stage("S4", "C2", "requalification", ["iq"], "2026-04-01", "2026-04-02",
                                             "2026-04-03", None))
    res = run("A15-QS-01", ex)
    assert res["findings_mandatory"] == ["EQ-2/S3"]


def test_qs01_other_cycle_not_used():
    ex = base_export()
    stage(ex, "EQ-2", "S3")["covers"] = ["pq"]  # requal PQ only; OQ of C1 is not read
    assert run("A15-QS-01", ex)["outcome"] == "compliant"


# --------------------------------------------------------------------------
# A15-QS-02, QS-03
# --------------------------------------------------------------------------

def test_qs02_protocol_after_start_and_superseded_included():
    ex = base_export()
    stage(ex, "EQ-1", "S1")["superseded"] = True
    stage(ex, "EQ-1", "S1")["protocol_approved_date"] = "2025-01-06"
    stage(ex, "EQ-2", "S1")["protocol_approved_date"] = None
    res = run("A15-QS-02", ex)
    assert res["findings_mandatory"] == ["EQ-1/S1", "EQ-2/S1"]
    stage(ex, "EQ-1", "S1")["protocol_approved_date"] = "2025-01-05"  # same day compliant
    assert run("A15-QS-02", ex)["findings_mandatory"] == ["EQ-2/S1"]


def test_qs03_rules():
    ex = base_export()
    dv1 = by(ex, "deviations", "deviation_id", "DV-1")
    dv1["closed_date"] = "2025-02-02"  # major closed after report, not justified
    res = run("A15-QS-03", ex)
    assert res["findings_mandatory"] == ["EQ-1/S2/DV-1"]
    dv1["justified_in_report"] = True
    assert run("A15-QS-03", ex)["outcome"] == "compliant"
    dv1["classification"] = "critical"  # critical: justification not enough
    assert run("A15-QS-03", ex)["findings_mandatory"] == ["EQ-1/S2/DV-1"]
    dv1["closed_date"] = "2025-02-01"
    assert run("A15-QS-03", ex)["outcome"] == "compliant"


def test_qs03_not_applicable_and_references():
    ex = base_export()
    for d in ex["deviations"]:
        d["stage_id"] = None
    assert run("A15-QS-03", ex)["outcome"] == "not_applicable"
    ex = base_export()
    by(ex, "deviations", "deviation_id", "DV-1")["stage_id"] = "S9"
    assert run("A15-QS-03", ex)["outcome"] == "invalid_input"
    ex = base_export()
    by(ex, "deviations", "deviation_id", "DV-3")["stage_id"] = "S1"  # not null only if object_type == item
    assert run("A15-QS-03", ex)["outcome"] == "invalid_input"
    ex = base_export()
    by(ex, "deviations", "deviation_id", "DV-3")["object_id"] = "P-UNKNOWN"  # processes not listed: not checked
    assert run("A15-QS-03", ex)["outcome"] == "compliant"
    ex = base_export()
    by(ex, "deviations", "deviation_id", "DV-2")["closed_date"] = "2026-01-01"  # open with closed_date
    assert run("A15-QS-03", ex)["outcome"] == "invalid_input"


# --------------------------------------------------------------------------
# A15-QS-04 qualified before use, A15-PV-02
# --------------------------------------------------------------------------

def test_qs04_not_applicable():
    ex = base_export()
    for i in ex["items"]:
        i["gmp_use_since"] = None
    assert run("A15-QS-04", ex)["outcome"] == "not_applicable"


def test_qs04_not_qualified_at_gmp_use():
    ex = base_export()
    item(ex, "EQ-1")["gmp_use_since"] = "2025-02-19"  # PQ report 2025-02-20
    assert run("A15-QS-04", ex)["findings_mandatory"] == ["EQ-1"]
    item(ex, "EQ-1")["gmp_use_since"] = "2025-02-20"
    assert run("A15-QS-04", ex)["outcome"] == "compliant"


def test_qs04_conditional_release_does_not_qualify():
    ex = base_export()
    s = stage(ex, "EQ-1", "S3")
    s["report_approved_date"] = "2025-03-02"
    s["conditional_release_date"] = "2025-02-16"
    assert run("A15-QS-04", ex)["findings_mandatory"] == ["EQ-1"]


def test_qs04_pq_with_pv_first_commercial_release():
    ex = base_export()
    stage(ex, "EQ-2", "S2")["report_approved_date"] = "2025-09-06"  # after first commercial release 2025-09-05
    assert run("A15-QS-04", ex)["findings_mandatory"] == ["EQ-2"]
    # PV-02 only needs IQ+OQ at validation start
    assert run("A15-PV-02", ex)["outcome"] == "compliant"


def test_qs04_concurrent_ppq_release_does_not_count():
    ex = base_export()
    stage(ex, "EQ-2", "S2")["report_approved_date"] = "2025-09-06"
    p = ex["processes"][0]
    p["concurrent_validation_approved_date"] = "2025-06-01"
    p["validation_report_approved_date"] = "2025-09-10"  # B-1 released 2025-09-05 before the report: excluded
    ex["batches"][1]["released_on"] = "2026-03-01"
    assert run("A15-QS-04", ex)["outcome"] == "compliant"  # first release now B-2 2026-03-01
    p["validation_report_approved_date"] = "2025-09-05"  # released on the report day: counts (D30)
    assert run("A15-QS-04", ex)["findings_mandatory"] == ["EQ-2"]


def test_qs04_batches_before_gmp_use_ignored():
    ex = base_export()
    item(ex, "EQ-2")["gmp_use_since"] = "2025-07-01"   # B-1 manufactured 2025-06-15 does not count
    stage(ex, "EQ-2", "S2")["report_approved_date"] = "2025-09-06"
    assert run("A15-QS-04", ex)["outcome"] == "compliant"


def test_qs04_missing_level_and_requal_cycle_ignored():
    ex = base_export()
    item(ex, "EQ-1")["stages"] = [s for s in item(ex, "EQ-1")["stages"] if s["stage_id"] != "S3"]
    item(ex, "EQ-1")["stages"].append(_stage("S4", "C2", "requalification", ["pq"], "2025-02-01", "2025-02-02",
                                             "2025-02-03", "2025-02-04"))
    assert run("A15-QS-04", ex)["findings_mandatory"] == ["EQ-1"]


def test_qs04_oq_final_level():
    ex = base_export()
    item(ex, "EQ-1")["pq_required"] = False
    stage(ex, "EQ-1", "S3")["report_approved_date"] = None
    stage(ex, "EQ-1", "S3")["execution_end_date"] = None
    assert run("A15-QS-04", ex)["outcome"] == "compliant"  # stage covering only pq is ignored


def test_pv02_findings_and_not_applicable():
    ex = base_export()
    ex["processes"][0]["validation_start_date"] = "2025-04-30"
    ex["processes"][0]["validation_protocol_approved_date"] = "2025-04-01"
    assert run("A15-PV-02", ex)["findings_mandatory"] == ["P-1/EQ-2"]
    ex["processes"][0]["validation_start_date"] = None
    assert run("A15-PV-02", ex)["outcome"] == "not_applicable"
    ex = base_export()
    ex["processes"][0]["item_ids"].append("EQ-X")
    assert run("A15-PV-02", ex)["outcome"] == "invalid_input"


# --------------------------------------------------------------------------
# A15-QS-05, QS-06
# --------------------------------------------------------------------------

def test_qs05():
    ex = base_export()
    ex["deviations"].append({"deviation_id": "DV-9", "object_type": "item", "object_id": "EQ-2", "stage_id": None,
                             "classification": "critical", "status": "open", "closed_date": None,
                             "justified_in_report": False})
    ex["deviations"].append({"deviation_id": "DV-8", "object_type": "item", "object_id": "UT-1", "stage_id": None,
                             "classification": "critical", "status": "open", "closed_date": None,
                             "justified_in_report": False})
    res = run("A15-QS-05", ex)
    assert res["outcome"] == "recommendation_not_met"
    assert res["findings_recommendation"] == ["EQ-2/DV-9"] and res["findings_mandatory"] == []


def test_qs06_not_covered_and_doubt():
    ex = base_export()
    cals = ex["instruments"][0]["calibrations"]
    cals[0]["as_left_result"] = "fail"
    res = run("A15-QS-06", ex)
    assert res["outcome"] == "recommendation_not_met"
    assert res["findings_recommendation"] == ["EQ-1/S1/TT-1", "EQ-1/S2/TT-1"]
    ex = base_export()
    cals = ex["instruments"][0]["calibrations"]
    cals[1]["as_found_result"] = "fail"  # first calibration after the end: doubt
    assert findings(run("A15-QS-06", ex)) == ["EQ-1/S1/TT-1", "EQ-1/S2/TT-1"]
    cals[1]["impact_assessed"] = True
    assert run("A15-QS-06", ex)["outcome"] == "compliant"


def test_qs06_window_stops_at_first_after_end():
    ex = base_export()
    cals = ex["instruments"][0]["calibrations"]
    cals.append({"calibrated_on": "2026-06-01", "valid_until": "2027-06-01", "as_found_result": "fail",
                 "as_left_result": "pass", "impact_assessed": False})
    assert run("A15-QS-06", ex)["outcome"] == "compliant"  # after T = 2025-12-01


def test_qs06_calibration_on_end_day_is_not_after_end():
    ex = base_export()
    cals = ex["instruments"][0]["calibrations"]
    cals.append({"calibrated_on": "2025-01-10", "valid_until": "2025-11-30", "as_found_result": "pass",
                 "as_left_result": "pass", "impact_assessed": False})
    cals[1]["as_found_result"] = "fail"  # 2025-12-01 is the first calibration strictly after the end of S1
    assert "EQ-1/S1/TT-1" in findings(run("A15-QS-06", ex))


def test_qs06_unknown_instrument_and_not_applicable():
    ex = base_export()
    stage(ex, "EQ-1", "S1")["instrument_ids"] = ["TT-9"]
    assert run("A15-QS-06", ex)["outcome"] == "invalid_input"
    ex = base_export()
    for i in ex["items"]:
        for s in i["stages"]:
            s["instrument_ids"] = []
    assert run("A15-QS-06", ex)["outcome"] == "not_applicable"
    ex = base_export()
    ex["instruments"][0]["calibrations"][0]["valid_until"] = "2024-11-30"
    assert run("A15-QS-06", ex)["outcome"] == "invalid_input"


# --------------------------------------------------------------------------
# A15-RQ-01, A15-OV-02 (interval form)
# --------------------------------------------------------------------------

def test_rq01_due_dates_and_finding():
    res = run("A15-RQ-01")
    assert res["due_dates"] == [{"id": "EQ-1", "due_date": "2027-03-01"}, {"id": "EQ-2", "due_date": "2027-06-01"}]
    res = run("A15-RQ-01", evaluation_date="2027-03-02")
    assert res["outcome"] == "non_compliant" and res["findings_mandatory"] == ["EQ-1"]
    assert res["due_dates"][0]["due_date"] == "2027-03-01"
    assert run("A15-RQ-01", evaluation_date="2027-03-01")["outcome"] == "compliant"


def test_rq01_parameters():
    p = copy.deepcopy(PARAMS)
    del p["requalification_interval_days_by_class"]["chromatography"]
    res = run("A15-RQ-01", params=p)
    assert res["outcome"] == "parameter_missing" and res["due_dates"] == []
    p["requalification_interval_days_by_class"]["chromatography"] = None  # needed key null = lacking
    assert run("A15-RQ-01", params=p)["outcome"] == "parameter_missing"
    p = copy.deepcopy(PARAMS)
    p["requalification_interval_days_by_class"]["utility"] = 0  # non-null value of an unneeded key: type-checked
    assert run("A15-RQ-01", params=p)["outcome"] == "invalid_input"
    p["requalification_interval_days_by_class"]["utility"] = "365"
    assert run("A15-RQ-01", params=p)["outcome"] == "invalid_input"
    p = copy.deepcopy(PARAMS)
    p["requalification_interval_days_by_class"] = 365
    assert run("A15-RQ-01", params=p)["outcome"] == "invalid_input"
    p["requalification_interval_days_by_class"] = None
    assert run("A15-RQ-01", params=p)["outcome"] == "parameter_missing"
    p["requalification_interval_days_by_class"] = {"": 1, "bioreactor": 1, "chromatography": 1}
    assert run("A15-RQ-01", params=p)["outcome"] == "invalid_input"
    p["requalification_interval_days_by_class"] = {"bioreactor": 36501, "chromatography": 1}
    assert run("A15-RQ-01", params=p)["outcome"] == "invalid_input"
    p["requalification_interval_days_by_class"] = {"bioreactor": True, "chromatography": 1}
    assert run("A15-RQ-01", params=p)["outcome"] == "invalid_input"
    assert run("A15-RQ-01", params={})["outcome"] == "parameter_missing"
    assert run("A15-RQ-01", params="x")["outcome"] == "invalid_input"


def test_rq01_d33_null_value_of_unneeded_key_is_ignored():
    """V8 / D33 (2026-12-18): a key the rule does not need whose value is null is ignored, not invalid_input."""
    p = copy.deepcopy(PARAMS)
    p["requalification_interval_days_by_class"]["utility"] = None  # UT-1 not in GMP use: key not needed
    res = run("A15-RQ-01", params=p)
    assert res["outcome"] == "compliant"
    assert res["due_dates"] == [{"id": "EQ-1", "due_date": "2027-03-01"}, {"id": "EQ-2", "due_date": "2027-06-01"}]
    p["requalification_interval_days_by_class"]["isolator"] = None  # class of no item at all
    assert run("A15-RQ-01", params=p)["outcome"] == "compliant"
    # the same key becomes needed once its item is in GMP use: null counts as lacking -> parameter_missing
    ex = base_export()
    item(ex, "UT-1")["gmp_use_since"] = "2026-01-01"
    assert run("A15-RQ-01", ex, params=p)["outcome"] == "parameter_missing"
    # a present invalid value elsewhere still wins over the missing key (E3: invalid before missing)
    p["requalification_interval_days_by_class"]["isolator"] = -1
    assert run("A15-RQ-01", ex, params=p)["outcome"] == "invalid_input"


def test_d33_in_register():
    d33 = CONV["decisions"]["D33"]
    assert d33["decided_by"] == "Steven" and d33["chosen"].startswith("A ignore it")
    assert "D33" in EXECUTABLE["A15-RQ-01"]["gate_decisions"]


def test_rq01_not_applicable_before_e3():
    ex = base_export()
    for i in ex["items"]:
        i["gmp_use_since"] = "2027-01-01"
    res = run("A15-RQ-01", ex, params={})
    assert res["outcome"] == "not_applicable" and res["due_dates"] == []
    # invalid input wins over parameter_missing (E2 before E3)
    ex = base_export()
    item(ex, "EQ-1")["last_requalification_date"] = "2027-01-01"
    assert run("A15-RQ-01", ex, params={})["outcome"] == "invalid_input"


def test_rq01_overflow():
    ex = base_export()
    item(ex, "EQ-1")["last_requalification_date"] = "9999-06-01"
    p = copy.deepcopy(PARAMS)
    res = run("A15-RQ-01", ex, evaluation_date="9999-06-02", params=p)
    assert res["outcome"] == "invalid_input" and res["due_dates"] == []


def test_ov02():
    res = run("A15-OV-02")
    assert res["due_dates"] == [{"id": "P-1", "due_date": "2027-09-01"}]
    ex = base_export()
    ex["processes"][0]["last_cpv_review_date"] = None  # base commercial_since 2025-09-15
    res = run("A15-OV-02", ex)
    assert res["outcome"] == "non_compliant" and res["findings_mandatory"] == ["P-1"]
    assert res["due_dates"] == [{"id": "P-1", "due_date": "2026-09-15"}]
    ex["processes"][0]["commercial_since"] = "2026-12-18"
    assert run("A15-OV-02", ex, params={})["outcome"] == "not_applicable"
    assert run("A15-OV-02", params={"cpv_review_interval_days": None})["outcome"] == "parameter_missing"
    assert run("A15-OV-02", params={"cpv_review_interval_days": 1.0})["outcome"] == "invalid_input"


# --------------------------------------------------------------------------
# Process validation and CPV plan
# --------------------------------------------------------------------------

def test_pv01():
    ex = base_export()
    ex["processes"][0]["validation_report_approved_date"] = "2025-09-06"
    ex["processes"][0]["cpv_plan_approved_date"] = "2025-09-06"
    assert run("A15-PV-01", ex)["findings_mandatory"] == ["B-1"]
    ex["processes"][0]["concurrent_validation_approved_date"] = "2025-06-15"  # on manufactured_on
    assert run("A15-PV-01", ex)["outcome"] == "compliant"
    ex["processes"][0]["concurrent_validation_approved_date"] = "2025-06-16"
    assert run("A15-PV-01", ex)["findings_mandatory"] == ["B-1"]
    ex = base_export()
    ex["batches"][1]["released_on"] = "2026-01-31"  # before manufactured_on
    assert run("A15-PV-01", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["batches"][0]["process_id"] = "P-9"
    assert run("A15-PV-01", ex)["outcome"] == "invalid_input"
    ex = base_export()
    for b in ex["batches"]:
        b["released_on"] = None
    assert run("A15-PV-01", ex)["outcome"] == "not_applicable"


def test_pv01_concurrent_only_for_ppq():
    ex = base_export()
    p = ex["processes"][0]
    p["validation_report_approved_date"] = None
    p["concurrent_validation_approved_date"] = "2025-06-01"
    assert run("A15-PV-01", ex)["findings_mandatory"] == ["B-2"]


def test_pv03():
    ex = base_export()
    ex["processes"][0]["validation_protocol_approved_date"] = "2025-06-11"
    assert run("A15-PV-03", ex)["findings_mandatory"] == ["P-1"]
    ex["processes"][0]["validation_protocol_approved_date"] = None
    assert run("A15-PV-03", ex)["findings_mandatory"] == ["P-1"]


def test_ov01_mixed():
    ex = base_export()
    ex["processes"][0]["cpv_plan_approved_date"] = "2025-10-01"
    res = run("A15-OV-01", ex)
    assert res == {"outcome": "recommendation_not_met", "findings_mandatory": [], "findings_recommendation": ["P-1"]}
    ex["processes"].append(dict(ex["processes"][0], process_id="P-2", cpv_plan_approved_date=None))
    res = run("A15-OV-01", ex)
    assert res == {"outcome": "non_compliant", "findings_mandatory": ["P-2"], "findings_recommendation": ["P-1"]}
    ex = base_export()
    ex["processes"][0]["commercial_since"] = None
    assert run("A15-OV-01", ex)["outcome"] == "not_applicable"


# --------------------------------------------------------------------------
# Cleaning validation
# --------------------------------------------------------------------------

def test_cl01():
    ex = base_export()
    ex["cleaning_procedures"][0]["validated_item_ids"] = ["EQ-1"]
    assert run("A15-CL-01", ex)["findings_mandatory"] == ["E-2"]
    by(ex, "cleaning_events", "event_id", "E-2")["cleaning_verified"] = True
    assert run("A15-CL-01", ex)["outcome"] == "compliant"
    ex = base_export()
    ex["cleaning_procedures"][0]["validation_report_approved_date"] = "2025-10-02"
    assert run("A15-CL-01", ex)["findings_mandatory"] == ["E-1"]
    ex = base_export()
    ex["cleaning_procedures"][0]["validated_products"] = ["PR-A", "PR-C"]
    assert run("A15-CL-01", ex)["findings_mandatory"] == ["E-2"]
    ex["cleaning_procedures"][0]["validated_products"] = ["PR-A", "PR-X"]
    assert run("A15-CL-01", ex)["outcome"] == "invalid_input"


def test_cl01_not_applicable_and_refs():
    ex = base_export()
    for e in ex["cleaning_events"]:
        e["validation_run"] = True
    assert run("A15-CL-01", ex)["outcome"] == "not_applicable"
    ex = base_export()
    ex["cleaning_events"][0]["item_id"] = "EQ-9"
    assert run("A15-CL-01", ex)["outcome"] == "invalid_input"
    assert run("A15-CL-02", ex)["outcome"] == "compliant"  # items not listed by CL-02


def test_cl02_cl03_cl04():
    ex = base_export()
    by(ex, "cleaning_events", "event_id", "E-1")["dirty_hold_minutes"] = 4321
    assert run("A15-CL-02", ex)["findings_mandatory"] == ["E-1"]
    ex["cleaning_procedures"][0]["validated_max_dirty_hold_minutes"] = None
    assert run("A15-CL-02", ex)["findings_mandatory"] == ["E-1", "E-2"]
    ex = base_export()
    by(ex, "cleaning_events", "event_id", "E-1")["clean_hold_minutes"] = 10081
    assert run("A15-CL-03", ex)["findings_mandatory"] == ["E-1"]
    by(ex, "cleaning_events", "event_id", "E-1")["clean_hold_ended_by"] = "reclean"
    assert run("A15-CL-03", ex)["outcome"] == "not_applicable"
    by(ex, "cleaning_events", "event_id", "E-1")["clean_hold_ended_by"] = None
    assert run("A15-CL-03", ex)["outcome"] == "invalid_input"
    ex = base_export()
    by(ex, "cleaning_events", "event_id", "E-1")["campaign_batches"] = 11
    assert run("A15-CL-04", ex)["findings_mandatory"] == ["E-1"]
    by(ex, "cleaning_events", "event_id", "E-1")["campaign_batches"] = 0
    assert run("A15-CL-04", ex)["outcome"] == "invalid_input"


def test_cl05():
    assert run("A15-CL-05", params=dict(PARAMS, min_cleaning_validation_runs=4))["findings_mandatory"] == ["CP-1"]
    assert run("A15-CL-05", params=dict(PARAMS, min_cleaning_validation_runs=101))["outcome"] == "invalid_input"
    assert run("A15-CL-05", params={})["outcome"] == "parameter_missing"
    ex = base_export()
    ex["cleaning_procedures"][0]["validation_report_approved_date"] = None
    assert run("A15-CL-05", ex, params={})["outcome"] == "not_applicable"


def test_cl06():
    res = run("A15-CL-06", params=dict(PARAMS, min_recovery_percent=81))
    assert res["outcome"] == "recommendation_not_met" and res["findings_recommendation"] == ["R-1"]
    ex = base_export()
    ex["residue_results"][0]["recovery_percent"] = "69.999999"
    assert run("A15-CL-06", ex)["findings_recommendation"] == ["R-1"]
    ex["residue_results"][0]["recovery_percent"] = 80
    assert run("A15-CL-06", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["residue_results"] = []
    assert run("A15-CL-06", ex, params={})["outcome"] == "not_applicable"


# --------------------------------------------------------------------------
# Arithmetic R1-R5
# --------------------------------------------------------------------------

@pytest.mark.parametrize("value, expected", [
    ("0.0123456", "0.0123"), ("1234.5", "1230"), ("99.99", "99.9"), ("100", "100"), ("0.001", "0.001"),
    ("0", "0"), ("999.99", "999"), ("1", "1"), ("10", "10"),
])
def test_r2_round_down_examples(value, expected):
    assert decimal_string(round_down_3sf(Fraction(value))) == expected


@pytest.mark.parametrize("value, expected", [
    ("0.0123456", "0.0124"), ("1234.5", "1240"), ("100", "100"), ("100.01", "101"), ("6.25", "6.25"), ("0", "0"),
])
def test_r5_round_up(value, expected):
    assert decimal_string(round_up_3sf(Fraction(value))) == expected


def test_r2_exact_thirds():
    assert decimal_string(round_down_3sf(Fraction(10, 3))) == "3.33"
    assert decimal_string(round_up_3sf(Fraction(10, 3))) == "3.34"
    assert decimal_string(round_down_3sf(Fraction(1, 10 ** 21) * 7)) == "0.000000000000000000007"


def test_r3_format():
    assert decimal_string(Fraction(123, 1000)) == "0.123"
    assert decimal_string(Fraction(1230)) == "1230"
    assert decimal_string(Fraction(5, 10)) == "0.5"


@pytest.mark.parametrize("bad", ["01", "1.", ".5", "-1", "1e3", "1234567890", "1.1234567", " 1", "1 ", 1, 1.5, True,
                                 "1,5", "1.5\n"])
def test_v11_decimal_rejected(bad):
    ex = base_export()
    ex["products"][0]["min_batch_size_kg"] = bad
    assert run("A15-CM-01", ex)["outcome"] == "invalid_input"


@pytest.mark.parametrize("ok", ["0.000001", "999999999.999999", "1.0"])
def test_v11_decimal_accepted(ok):
    ex = base_export()
    ex["products"][0]["min_batch_size_kg"] = ok
    assert run("A15-CM-01", ex)["outcome"] in ("compliant", "recommendation_not_met")


@pytest.mark.parametrize("zero", ["0", "0.0", "0.000000"])
def test_v11_positive(zero):
    ex = base_export()
    ex["cleaning_limits"][0]["shared_surface_area_cm2"] = zero
    assert run("A15-CM-01", ex)["outcome"] == "invalid_input"


# --------------------------------------------------------------------------
# A15-CM-01
# --------------------------------------------------------------------------

def test_cm01_calculated_limits():
    res = run("A15-CM-01")
    assert res["calculated_limits"] == [
        {"limit_id": "L-AB", "maco_mg": "25000", "limit_ug_per_cm2": "250"},
        {"limit_id": "L-AC", "maco_mg": "2500000", "limit_ug_per_cm2": "25000"},
        {"limit_id": "L-BA", "maco_mg": "400000", "limit_ug_per_cm2": "4000"},
        {"limit_id": "L-BC", "maco_mg": "10000000", "limit_ug_per_cm2": "100000"},
    ]


def test_cm01_rounding_and_findings():
    ex = base_export()
    lim = by(ex, "cleaning_limits", "limit_id", "L-AB")
    lim["shared_surface_area_cm2"] = "30000"  # 25000 * 1000 / 30000 = 833.33 -> 833
    lim["recorded_limit_ug_per_cm2"] = "833"
    res = run("A15-CM-01", ex)
    assert res["outcome"] == "compliant"
    assert res["calculated_limits"][0] == {"limit_id": "L-AB", "maco_mg": "25000", "limit_ug_per_cm2": "833"}
    lim["recorded_limit_ug_per_cm2"] = "833.000001"
    res = run("A15-CM-01", ex)
    assert res["outcome"] == "recommendation_not_met" and res["findings_recommendation"] == ["L-AB"]
    assert res["calculated_limits"]  # present on recommendation_not_met


def test_cm01_reported_maco_rounded_but_f2_exact():
    ex = base_export()
    p = by(ex, "products", "product_id", "PR-A")
    p["pde_mg_per_day"] = "0.123456"  # maco = 0.123456 * 50 * 1e6 / 1000 = 6172.8
    lim = by(ex, "cleaning_limits", "limit_id", "L-AB")
    lim["shared_surface_area_cm2"] = "6172.8"  # F2 = 6172.8 * 1000 / 6172.8 = 1000 exactly (exact F1 used)
    lim["recorded_limit_ug_per_cm2"] = "1000"
    res = run("A15-CM-01", ex)
    assert res["calculated_limits"][0] == {"limit_id": "L-AB", "maco_mg": "6170", "limit_ug_per_cm2": "1000"}
    assert "L-AB" not in findings(res)


def test_cm01_missing_recorded_limits():
    ex = base_export()
    by(ex, "cleaning_limits", "limit_id", "L-AB")["recorded_limit_ug_per_cm2"] = None
    by(ex, "cleaning_limits", "limit_id", "L-CA")["recorded_limit_ug_per_cm2"] = None
    res = run("A15-CM-01", ex)
    assert res["findings_recommendation"] == ["L-AB", "L-CA"]
    assert [c["limit_id"] for c in res["calculated_limits"]] == ["L-AB", "L-AC", "L-BA", "L-BC"]


def test_cm01_validation():
    ex = base_export()
    ex["cleaning_limits"] = []
    assert run("A15-CM-01", ex) == {"outcome": "not_applicable", "findings_mandatory": [],
                                    "findings_recommendation": [], "calculated_limits": []}
    ex = base_export()
    by(ex, "products", "product_id", "PR-C")["pde_mg_per_day"] = "1"  # not null exactly when hbel_basis == pde
    assert run("A15-CM-01", ex)["outcome"] == "invalid_input"
    ex = base_export()
    by(ex, "cleaning_limits", "limit_id", "L-AB")["next_product"] = "PR-A"  # differs from previous_product
    assert run("A15-CM-01", ex)["outcome"] == "invalid_input"
    ex = base_export()
    by(ex, "cleaning_limits", "limit_id", "L-AB")["next_product"] = "PR-Z"
    assert run("A15-CM-01", ex)["outcome"] == "invalid_input"
    ex = base_export()
    by(ex, "cleaning_limits", "limit_id", "L-AB")["train_id"] = "TR-UNKNOWN"  # not named by CM-01
    assert run("A15-CM-01", ex)["outcome"] == "compliant"


# --------------------------------------------------------------------------
# A15-CM-02
# --------------------------------------------------------------------------

def test_cm02_evaluated_results():
    res = run("A15-CM-02")
    assert res["outcome"] == "compliant"
    assert res["evaluated_results"] == [
        {"result_id": "R-1", "sample_limit": "10000", "corrected": "6.25", "limit_source": "recorded"},
        {"result_id": "R-2", "sample_limit": "100", "corrected": "0.5", "limit_source": "recorded"},
    ]


def test_cm02_calculated_source_when_stricter_or_no_record():
    ex = base_export()
    by(ex, "cleaning_limits", "limit_id", "L-AB")["recorded_limit_ug_per_cm2"] = None
    res = run("A15-CM-02", ex)
    assert res["evaluated_results"][0] == {"result_id": "R-1", "sample_limit": "25000", "corrected": "6.25",
                                           "limit_source": "calculated"}
    by(ex, "cleaning_limits", "limit_id", "L-AB")["recorded_limit_ug_per_cm2"] = "250"  # F2 <= recorded
    assert run("A15-CM-02", ex)["evaluated_results"][0]["limit_source"] == "calculated"


def test_cm02_double_rounding_rinse():
    ex = base_export()
    lim = by(ex, "cleaning_limits", "limit_id", "L-AB")
    lim["shared_surface_area_cm2"] = "30000"   # F2 = 833
    lim["recorded_limit_ug_per_cm2"] = None
    r = ex["residue_results"][0]
    r.update(sample_type="rinse", sampled_area_cm2="7", rinse_volume_ml="3", measured="1943", loq="1",
             recovery_percent="100")
    # F5 = round_down_3sf(833 * 7 / 3 = 1943.666...) = 1940; measured 1943 > 1940
    res = run("A15-CM-02", ex)
    assert res["evaluated_results"][0]["sample_limit"] == "1940"
    assert res["findings_recommendation"] == ["R-1/exceeds"]
    r["measured"] = "1940"
    assert run("A15-CM-02", ex)["outcome"] == "compliant"  # equality compliant (R4)


def test_cm02_recovery_cap_and_exact_decision():
    ex = base_export()
    r = ex["residue_results"][0]
    r.update(measured="8000", recovery_percent="80")  # corrected = 10000 exactly = sample limit
    res = run("A15-CM-02", ex)
    assert res["outcome"] == "compliant" and res["evaluated_results"][0]["corrected"] == "10000"
    r["measured"] = "8000.000001"  # corrected 10000.00000125 > 10000, displayed rounded up
    res = run("A15-CM-02", ex)
    assert res["findings_recommendation"] == ["R-1/exceeds"]
    assert res["evaluated_results"][0]["corrected"] == "10100"
    r.update(measured="10000", recovery_percent="150")  # capped at 100
    assert run("A15-CM-02", ex)["outcome"] == "compliant"


def test_cm02_loq_findings():
    ex = base_export()
    r = ex["residue_results"][0]
    r.update(measured="20000", loq="20000", recovery_percent="100")  # loq 20000 > 10000 and measured too
    assert run("A15-CM-02", ex)["findings_recommendation"] == ["R-1/exceeds", "R-1/loq"]
    r.update(below_loq=True, measured=None)
    assert run("A15-CM-02", ex)["findings_recommendation"] == ["R-1/loq"]


def test_cm02_loq_equal_to_limit_is_compliant():
    ex = base_export()
    r = ex["residue_results"][0]
    r.update(below_loq=True, measured=None, loq="8000", recovery_percent="80")  # corrected LOQ = 10000 = limit
    assert run("A15-CM-02", ex)["outcome"] == "compliant"
    r["loq"] = "8000.000001"
    assert run("A15-CM-02", ex)["findings_recommendation"] == ["R-1/loq"]


def test_v1_unnamed_item_fields_ignored_by_qs01():
    ex = base_export()
    item(ex, "EQ-1")["pq_required"] = "yes"
    item(ex, "EQ-1").pop("pq_with_process_validation")
    assert run("A15-QS-01", ex)["outcome"] == "compliant"
    assert run("A15-QS-04", ex)["outcome"] == "invalid_input"


def test_pq_with_pv_validated_even_when_pq_not_required():
    """Literal V1/V3 reading (flagged ambiguity): the field is named, so null is invalid even if not read."""
    ex = base_export()
    item(ex, "UT-1")["pq_with_process_validation"] = None
    assert run("A15-QS-04", ex)["outcome"] == "invalid_input"


def test_cm02_no_limit():
    ex = base_export()
    by(ex, "cleaning_limits", "limit_id", "L-CA")["recorded_limit_ug_per_cm2"] = None
    res = run("A15-CM-02", ex)
    assert res["findings_recommendation"] == ["R-2/no_limit"]
    assert [e["result_id"] for e in res["evaluated_results"]] == ["R-1"]


def test_cm02_validation_and_order():
    ex = base_export()
    ex["residue_results"][0]["sampled_area_cm2"] = "100001"  # > shared surface area
    assert run("A15-CM-02", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["residue_results"][0]["measured"] = "0.5"  # below loq while below_loq false
    assert run("A15-CM-02", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["residue_results"][0]["rinse_volume_ml"] = "5"  # swab with rinse volume
    assert run("A15-CM-02", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["residue_results"][1]["measured"] = "1"  # below_loq true with measured
    assert run("A15-CM-02", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["residue_results"][0]["limit_id"] = "L-XX"
    assert run("A15-CM-02", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["residue_results"] = []
    assert run("A15-CM-02", ex) == {"outcome": "not_applicable", "findings_mandatory": [],
                                    "findings_recommendation": [], "evaluated_results": []}


# --------------------------------------------------------------------------
# A15-CM-03
# --------------------------------------------------------------------------

def test_cm03():
    ex = base_export()
    ex["cleaning_limits"] = [lim for lim in ex["cleaning_limits"] if lim["limit_id"] != "L-CB"]
    ex["equipment_trains"].append({"train_id": "TR-2", "products": ["PR-A", "PR-A"]})  # one product: no pair
    res = run("A15-CM-03", ex)
    assert res["findings_recommendation"] == ["TR-1/PR-C/PR-B"]
    ex["cleaning_limits"].append(_limit("L-CB2", "PR-C", "PR-B", None, train="TR-2"))  # other train
    assert run("A15-CM-03", ex)["findings_recommendation"] == ["TR-1/PR-C/PR-B"]


def test_cm03_validation():
    ex = base_export()
    ex["cleaning_limits"].append(_limit("L-AB2", "PR-A", "PR-B", None))  # duplicate triple (V6)
    assert run("A15-CM-03", ex)["outcome"] == "invalid_input"
    assert run("A15-CM-01", ex)["outcome"] != "invalid_input"  # train_id not named there
    ex = base_export()
    ex["cleaning_limits"][0]["train_id"] = "TR-X"
    assert run("A15-CM-03", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["equipment_trains"][0]["products"].append("PR-X")
    assert run("A15-CM-03", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["equipment_trains"] = [{"train_id": "TR-1", "products": ["PR-A"]}]
    assert run("A15-CM-03", ex)["outcome"] == "not_applicable"


# --------------------------------------------------------------------------
# Change control
# --------------------------------------------------------------------------

def test_cc01():
    ex = base_export()
    ex["changes"][0]["assessment_date"] = "2026-01-16"
    assert run("A15-CC-01", ex)["findings_mandatory"] == ["CH-1"]
    ex = base_export()
    ex["changes"][1]["impacts"][0]["revalidation_required"] = None
    assert run("A15-CC-01", ex)["findings_mandatory"] == ["CH-2"]
    ex = base_export()
    ex["changes"][1]["impacts"].append(copy.deepcopy(ex["changes"][1]["impacts"][0]))  # V6 impacts
    assert run("A15-CC-01", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["changes"][0]["impacts"][0]["object_id"] = "UNKNOWN"  # no referenced list listed
    assert run("A15-CC-01", ex)["outcome"] == "compliant"
    ex = base_export()
    for ch in ex["changes"]:
        ch["implementation_date"] = None
    assert run("A15-CC-01", ex)["outcome"] == "not_applicable"
    ex = base_export()
    ex["changes"][0]["implementation_date"] = "2026-12-17"  # implemented on evaluation_date
    ex["changes"][0]["assessment_date"] = "2026-12-17"
    assert run("A15-CC-01", ex)["outcome"] == "compliant"


def test_cc02_cc09():
    ex = base_export()
    ex["changes"][0]["change_approval_date"] = None
    ex["changes"][0]["quality_unit_approval_date"] = "2026-01-16"
    assert run("A15-CC-02", ex)["findings_mandatory"] == ["CH-1"]
    assert run("A15-CC-09", ex)["findings_mandatory"] == ["CH-1"]
    ex = base_export()
    ex["changes"][0]["procedure_change"] = False
    assert run("A15-CC-09", ex)["outcome"] == "not_applicable"
    ex = base_export()
    ex["changes"][2]["change_approval_date"] = "2026-12-18"  # V12: event after evaluation_date
    assert run("A15-CC-02", ex)["outcome"] == "invalid_input"


def test_cc03():
    ex = base_export()
    ex["changes"][0]["impacts"][1]["revalidation_approved_date"] = "2026-03-02"
    assert run("A15-CC-03", ex)["findings_mandatory"] == ["CH-1/B-2"]
    ex["batches"][1]["ppq_batch"] = True
    ex["changes"][0]["impacts"][1]["concurrent_validation_approved_date"] = "2026-02-01"
    assert run("A15-CC-03", ex)["outcome"] == "compliant"
    ex = base_export()
    ex["changes"][0]["impacts"][0]["concurrent_validation_approved_date"] = "2026-01-01"  # item impact
    assert run("A15-CC-03", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["changes"][0]["impacts"][1]["object_id"] = "P-9"
    assert run("A15-CC-03", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["changes"][0]["impacts"][1]["revalidation_required"] = False
    assert run("A15-CC-03", ex)["outcome"] == "not_applicable"


def test_cc04():
    ex = base_export()
    ex["changes"][1]["impacts"][0]["revalidation_approved_date"] = "2026-06-02"
    assert run("A15-CC-04", ex)["findings_mandatory"] == ["CH-2/E-2"]
    by(ex, "cleaning_events", "event_id", "E-2")["cleaning_verified"] = True
    assert run("A15-CC-04", ex)["outcome"] == "compliant"
    ex = base_export()
    ex["changes"][1]["impacts"][0]["object_id"] = "CP-9"
    assert run("A15-CC-04", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["changes"][1]["implementation_date"] = "2026-06-02"
    assert run("A15-CC-04", ex)["outcome"] == "not_applicable"


def test_cc08_basic():
    ex = base_export()
    ex["changes"][0]["impacts"][0]["revalidation_approved_date"] = "2026-02-02"
    assert run("A15-CC-08", ex)["findings_mandatory"] == ["CH-1/EQ-1/B-2"]
    ex["changes"][0]["impacts"][0]["revalidation_approved_date"] = None
    assert run("A15-CC-08", ex)["findings_mandatory"] == ["CH-1/EQ-1/B-2", "CH-1/EQ-1/B-3"]


def _cc08_pq_with_pv_export():
    ex = base_export()
    ex["changes"][0]["impacts"][0]["object_id"] = "EQ-2"
    ex["changes"][0]["impacts"][0]["revalidation_approved_date"] = "2026-02-15"
    ex["batches"][1]["ppq_batch"] = True  # B-2 manufactured 2026-02-01, released 2026-03-01
    return ex


def test_cc08_pq_with_pv_anchor_release():
    ex = _cc08_pq_with_pv_export()
    # B-2 is a PPQ batch of a PQ-with-PV item: anchor released_on 2026-03-01 >= 2026-02-15; B-3 is not PPQ
    res = run("A15-CC-08", ex)
    assert "CH-1/EQ-2/B-2" not in res["findings_mandatory"]
    ex["changes"][0]["impacts"][0]["revalidation_approved_date"] = "2026-03-02"
    assert "CH-1/EQ-2/B-2" in run("A15-CC-08", ex)["findings_mandatory"]


def test_cc08_skips():
    ex = _cc08_pq_with_pv_export()
    ex["changes"][0]["impacts"][0]["revalidation_approved_date"] = None
    ex["batches"][2]["ppq_batch"] = True  # B-3 not released: skipped
    assert run("A15-CC-08", ex)["findings_mandatory"] == ["CH-1/EQ-2/B-2"]
    ex["changes"][0]["impacts"][1]["concurrent_validation_approved_date"] = "2026-02-01"  # same change, P-1
    assert run("A15-CC-08", ex)["outcome"] == "compliant"
    ex["changes"][0]["impacts"][1]["concurrent_validation_approved_date"] = "2026-02-02"  # after manufacture
    assert run("A15-CC-08", ex)["findings_mandatory"] == ["CH-1/EQ-2/B-2"]


def test_cc08_process_level_concurrent_does_not_skip():
    ex = _cc08_pq_with_pv_export()
    ex["changes"][0]["impacts"][0]["revalidation_approved_date"] = None
    ex["processes"][0]["concurrent_validation_approved_date"] = "2025-01-01"  # not read (D31)
    assert run("A15-CC-08", ex)["findings_mandatory"] == ["CH-1/EQ-2/B-2", "CH-1/EQ-2/B-3"]


def test_cc08_not_applicable_and_refs():
    ex = base_export()
    ex["changes"][0]["impacts"][0]["revalidation_required"] = False
    assert run("A15-CC-08", ex)["outcome"] == "not_applicable"
    ex = base_export()
    ex["changes"][0]["impacts"][0]["object_id"] = "EQ-9"
    assert run("A15-CC-08", ex)["outcome"] == "invalid_input"
    ex = base_export()
    ex["changes"][0]["impacts"][2]["object_id"] = "CP-9"  # cleaning_procedures not listed: not checked
    assert run("A15-CC-08", ex)["outcome"] == "compliant"


# --------------------------------------------------------------------------
# Never raises
# --------------------------------------------------------------------------

@pytest.mark.parametrize("rid", sorted(EXECUTABLE))
@pytest.mark.parametrize("junk", [{}, {"items": None}, {"items": [None]}, {"changes": [{"impacts": "x"}]},
                                  {"residue_results": [{"measured": 1}]}])
def test_never_raises(rid, junk):
    res = evaluate(rid, junk, EVAL, PARAMS)
    assert res["outcome"] in CONV["outcomes"]["check"]
