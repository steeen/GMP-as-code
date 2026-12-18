"""Smoke tests for the DMN implementation of register/annex15.yaml (branch 3).

Written from the register text only (own examples; no test-case file or fixture of tests/ is read). Parts:
  1. the DMN files and the engine tables agree with the register and the source data (every number, string,
     severity, parameter range, input list, field specification, vocabulary, CM-1 constant);
  2. provenance: every decision and every rule row carries its paragraph ids, their extract text and the gate
     decisions of its requirements (project principle: the prose stays next to the code);
  3. behaviour per requirement: one compliant baseline export plus small changes per rule step.
"""
from __future__ import annotations

import copy
import datetime as dt
import re
import xml.etree.ElementTree as et
from fractions import Fraction
from pathlib import Path

import pytest
import yaml

import annex15_dmn as eng
from annex15_dmn import evaluate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REG = yaml.safe_load((ROOT / "register" / "annex15.yaml").read_text(encoding="utf-8"))
SRC = yaml.safe_load((ROOT / "source" / "annex15_tables.yaml").read_text(encoding="utf-8"))
CONV = REG["conventions"]
VOC = CONV["vocabularies"]
REQ = {r["id"]: r for r in REG["requirements"]}
EXECUTABLE = [r["id"] for r in REG["requirements"] if r.get("executable")]
NS = {"d": "https://www.omg.org/spec/DMN/20191111/MODEL/"}
DMN_FILES = sorted(p.name for p in HERE.glob("a15_*.dmn"))
OUTCOMES = CONV["outcomes"]["check"]


# ====================================================================== part 1: files and tables vs register
def _decisions(file):
    root = et.parse(HERE / file).getroot()
    for d in root.findall("d:decision", NS):
        table = d.find("d:decisionTable", NS)
        rules = []
        for r in table.findall("d:rule", NS):
            ins = [e.find("d:text", NS).text for e in r.findall("d:inputEntry", NS)]
            outs = [e.find("d:text", NS).text for e in r.findall("d:outputEntry", NS)]
            note = r.find("d:description", NS)
            rules.append((ins, outs, note.text if note is not None else ""))
        outputs = [o.get("name") for o in table.findall("d:output", NS)]
        yield d.get("id"), d.get("name"), d.find("d:description", NS).text, outputs, rules


def _table(file, name):
    for _, n, _, outputs, rules in _decisions(file):
        if n == name:
            return outputs, rules
    raise KeyError(name)


def test_expected_files_exist():
    assert DMN_FILES == sorted(["a15_common.dmn", "a15_derived.dmn", "a15_qs_qualification.dmn",
                                "a15_rq_requalification.dmn", "a15_pv_ov_process_validation.dmn",
                                "a15_cl_cleaning.dmn", "a15_cm_cleaning_limits.dmn", "a15_cc_change_control.dmn"])


def test_all_dmn_files_load():
    import pyDMNrules
    for file in DMN_FILES:
        assert pyDMNrules.DMN().useXML((HERE / file).read_text(encoding="utf-8")) == {}, file


def test_dmn_files_equal_generator_output():
    """The committed .dmn files are byte-identical to what the generator makes from the register."""
    import generate_annex15_dmn as gen
    for name in gen.FILES:
        assert (HERE / name).read_bytes() == gen.build(name).encode("utf-8"), name


def test_every_executable_requirement_has_tables_and_a_handler():
    assert len(EXECUTABLE) == 27
    assert set(eng.REQS) == set(eng.HANDLERS) == set(EXECUTABLE)
    names = {n for f in DMN_FILES for _, n, _, _, _ in _decisions(f)}
    for rid in EXECUTABLE:
        assert eng.REQS[rid].decision == REQ[rid]["decision"], rid
        assert any(n.startswith(rid + " ") for n in names), rid
        root = et.parse(HERE / eng.REQS[rid].file).getroot()
        assert rid in root.find("d:description", NS).text, rid


def test_engine_inputs_parameters_extras_equal_register():
    for rid in EXECUTABLE:
        r, e = REQ[rid], eng.REQS[rid]
        assert e.inputs == r["inputs"], rid
        assert e.params == list(r.get("parameters") or {}), rid
        assert [e.extra] if e.extra else [] == list(r.get("extra_outputs") or {}), rid
    assert sorted(CONV["forms"]["interval"]["requirements"]) == sorted(
        r for r in EXECUTABLE if eng.REQS[r].extra == "due_dates")
    assert sorted(CONV["forms"]["company_method"]["requirements"]) == sorted(
        r for r in EXECUTABLE if REQ[r].get("form") == "company_method")


def test_engine_vocabularies_equal_register():
    for name, values in eng.VOCAB.items():
        assert values == VOC[name], name


def _expected_spec(text: str) -> dict:
    t = text
    out = {"nullable": bool(re.search(r"\bor null\b", t)), "event": "(event)" in t}
    if t.startswith("boolean"):
        out["kind"] = "bool"
    elif t.startswith("ISO date"):
        out["kind"] = "date"
    elif t.startswith("id string"):
        out["kind"] = "id"
    elif t.startswith("non-empty string"):
        out["kind"] = "str"
    elif t.startswith(("decimal > 0", "decimal >= 0")):
        out["kind"] = "dec"
        out["positive"] = t.startswith("decimal > 0")
    elif t.startswith("integer >= "):
        out["kind"] = "int"
        out["minimum"] = int(re.match(r"integer >= (\d+)", t).group(1))
    elif t.startswith(("list of id strings", "list of product ids")):
        out["kind"] = "idlist"
    elif t.startswith("list of values from vocabularies.qualification_levels"):
        out["kind"] = "vlist"
    elif t.startswith("product id"):
        out["kind"] = "id"
    else:
        values = [x.strip() for x in re.split(r"[,:;(]", t)[0].split("|")]
        out["kind"] = "enum"
        out["values"] = values
    return out


def test_engine_field_specs_equal_export_model():
    model = CONV["export_model"]
    seen = set()
    for section, body in model.items():
        element = body[0]
        for field, spec in element.items():
            path = section
            if isinstance(spec, list):
                assert eng.EXPORT[section][field].kind == "olist"
                for sub, sspec in spec[0].items():
                    _compare(f"{section}.{field}", sub, sspec)
                    seen.add((f"{section}.{field}", sub))
                continue
            _compare(path, field, spec)
            seen.add((path, field))
    engine = {(p, f) for p, fields in eng.EXPORT.items() for f, s in fields.items() if s.kind != "olist"}
    assert engine == seen


def _compare(path, field, text):
    e, x = eng.EXPORT[path][field], _expected_spec(text)
    assert e.kind == x["kind"], (path, field, e, text)
    assert e.nullable == x["nullable"], (path, field)
    assert e.event == x["event"], (path, field)
    if x["kind"] == "enum":
        assert e.values == x["values"], (path, field)
    if x["kind"] == "int":
        assert e.minimum == x["minimum"], (path, field)
    if x["kind"] == "dec":
        assert e.positive == x["positive"], (path, field)
    if x["kind"] == "vlist":
        assert e.values == VOC["qualification_levels"] and e.min_items == 1


def test_keys_and_references_equal_register():
    v6 = CONV["validation"].split("V6.")[1].split("V7.")[0]
    for section, key in eng.KEYS.items():
        written = f"{section.split('.')[-1]}[].{key}"
        assert written in v6, written
    for (path, field), target in eng.REFS.items():
        spec = CONV["export_model"][path.split(".")[0]][0]
        if "." in path:
            spec = spec[path.split(".")[1]][0]
        text = spec[field]
        assert f"{target}[]." in text or "product id" in text, (path, field, text)


def test_parameter_ranges_equal_register():
    _, rules = _table("a15_common.dmn", "Company parameter ranges")
    got = {ins[0].strip('"'): (outs[0].strip('"'), int(outs[1]), int(outs[2])) for ins, outs, _ in rules}
    assert set(got) == set(CONV["company_parameters"])
    for name, spec in CONV["company_parameters"].items():
        lo, hi = map(int, re.search(r"(\d+)\.\.(\d+)", spec["type"]).groups())
        kind = "mapping" if spec["type"].startswith("mapping") else "integer"
        assert got[name] == (kind, lo, hi), name
        for rid in EXECUTABLE:
            if name in (REQ[rid].get("parameters") or {}):
                assert spec["type"] in REQ[rid]["parameters"][name], (rid, name)


def test_severity_table_equals_register():
    _, rules = _table("a15_common.dmn", "Severity per requirement")
    got = {ins[0].strip('"'): outs[0].strip('"') for ins, outs, _ in rules}
    assert got == {r: REQ[r]["severity"] for r in EXECUTABLE}


def test_level_order_equals_register():
    _, rules = _table("a15_derived.dmn", "Qualification level order")
    got = {ins[0].strip('"'): int(outs[0]) for ins, outs, _ in rules}
    assert got == {k: int(n) for k, n in re.findall(r"([a-z]+) = (\d+)", CONV["derived"]["level"])}


def test_cm1_constants_equal_source_tables():
    _, rules = _table("a15_cm_cleaning_limits.dmn", "CM-1 unit conversions")
    assert {i[0].strip('"'): int(o[0]) for i, o, _ in rules} == SRC["unit_conversions"]
    _, rules = _table("a15_cm_cleaning_limits.dmn", "CM-1 rounding")
    got = {i[0].strip('"'): (o[0].strip('"'), int(o[1])) for i, o, _ in rules}
    rnd = SRC["rounding"]
    assert got == {k: (rnd[k]["method"], rnd[k]["significant_figures"])
                   for k in ("reported_limits", "corrected_results_display")}
    assert rnd["corrected_results"] == "exact"


NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w-])")


def test_every_number_in_the_dmn_comes_from_the_register_or_source():
    """Numbers in cells: parameter ranges, the level order, the CM-1 constants (each checked above against the
    register / source/annex15_tables.yaml) and the structural count test 0 ('none') only."""
    sourced = {"Company parameter ranges", "Qualification level order", "CM-1 unit conversions", "CM-1 rounding"}
    for file in DMN_FILES:
        for _, name, _, _, rules in _decisions(file):
            numbers = {n for ins, outs, _ in rules for cell in ins + outs if cell
                       for n in NUMBER.findall(re.sub(r'"[^"]*"', "", cell))}
            if name in sourced:
                continue
            assert numbers <= {"0"}, (file, name, numbers)


def test_every_string_value_in_the_dmn_is_a_register_value():
    universe = set(OUTCOMES) | set(EXECUTABLE) | set(CONV["company_parameters"])
    for values in VOC.values():
        universe |= set(values)
    universe |= {"mandatory", "recommendation", "mixed", "integer", "mapping"}
    universe |= set(SRC["unit_conversions"]) | {"reported_limits", "corrected_results_display", "round_down",
                                                 "round_up"}
    universe |= {"F4", "F5", "loq", "measured", "no_limit", "exceeds"}       # CM-1 formula names, field names
    universe |= {"less", "equal", "greater"}                                  # exact comparison results
    technical = {"findings", "valid", "invalid", "missing", "findings_mandatory", "findings_recommendation"}
    for f in ("F4", "F5"):
        assert f in CONV["company_methods"]["CM-1"]["formulas"]
    for file in DMN_FILES:
        for _, name, _, outputs, rules in _decisions(file):
            for ins, outs, _ in rules:
                for cell in ins + outs:
                    for s in re.findall(r'"([^"]*)"', cell or ""):
                        assert s in universe | technical, (file, name, s)
            if "status" in outputs:
                k = outputs.index("status")
                for _, outs, _ in rules:
                    assert outs[k].strip('"') in set(OUTCOMES) | {"findings"}, (file, name)


def test_xml_ids_unique_and_dmndi_complete():
    for file in DMN_FILES:
        root = et.parse(HERE / file).getroot()
        ids = [e.get("id") for e in root.iter() if e.get("id")]
        assert len(ids) == len(set(ids)), file
        shapes = {e.get("dmnElementRef") for e in root.iter("{https://www.omg.org/spec/DMN/20191111/DMNDI/}DMNShape")}
        elements = {e.get("id") for e in root.findall("d:decision", NS)} | \
            {e.get("id") for e in root.findall("d:inputData", NS)}
        assert shapes == elements, file


# ====================================================================== part 2: provenance (prose next to code)
def _extract():
    out = {}
    for line in (ROOT / "source" / "annex15_extract.md").read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("| ") and len(cells) == 6 and cells[0] != "Paragraph":
            out[cells[0]] = (cells[1], cells[5], cells[3])
    return out


EXTRACT = _extract()


def _check_provenance(text: str, where) -> None:
    if "Register convention (" in text:
        assert "Basis: register convention" in text, where
        return
    m = re.search(r"Requirements: (.*?)\. Source:", text)
    assert m, ("no provenance", where)
    rids = re.findall(r"A15-[A-Z]{2}-\d{2}", m.group(1))
    assert rids and set(rids) <= set(EXECUTABLE), where
    for rid in rids:
        for p in (x.strip() for x in REQ[rid]["source"]["paragraph"].split(";")):
            content, verification, strength = EXTRACT[p]
            assert strength, (rid, p)
            assert f'{p} [{strength}] [{verification}]: "{content}"' in text, (where, rid, p)
        for d in REQ[rid].get("gate_decisions") or []:
            assert re.search(rf"\b{d}\b", text.split("Gate decisions:")[1]), (where, rid, d)
        if "D32" in (REQ[rid].get("gate_decisions") or []):
            assert "D32 (OPEN, not decided; current behaviour C" in text, where
        if REQ[rid].get("form") == "company_method":
            assert "company method CM-1" in text, where
        if REQ[rid]["severity"] in ("recommendation", "mixed") or REQ[rid].get("gate_decisions"):
            assert "interpretation" in text.split("Basis:")[1], where
        for ic in set(re.findall(r"IC-\d{2}", str(REQ[rid].get("rule")) + str(REQ[rid].get("interpretation")))):
            assert ic in text.split("Interpretations:")[1], (where, ic)


def test_every_paragraph_of_the_register_is_in_the_extract():
    for rid in EXECUTABLE:
        for p in REQ[rid]["source"]["paragraph"].split(";"):
            assert p.strip() in EXTRACT, (rid, p)


def test_every_decision_and_rule_carries_its_prose():
    covered = set()
    for file in DMN_FILES:
        root = et.parse(HERE / file).getroot()
        _check_provenance(root.find("d:description", NS).text, file)
        for _, name, desc, _, rules in _decisions(file):
            _check_provenance(desc, (file, name))
            covered |= set(re.findall(r"A15-[A-Z]{2}-\d{2}", desc.split("Source:")[0]))
            assert rules, (file, name)
            for k, (_, _, note) in enumerate(rules):
                assert note and " || " in note, (file, name, k)
                _check_provenance(note.split(" || ", 1)[1], (file, name, k))
    assert set(EXECUTABLE) <= covered


def test_table_of_a_requirement_carries_that_requirements_provenance():
    for file in DMN_FILES:
        for _, name, desc, _, rules in _decisions(file):
            m = re.match(r"(A15-[A-Z]{2}-\d{2}) ", name)
            if m:
                assert m.group(1) in desc.split("Source:")[0], name
                for _, _, note in rules:
                    assert m.group(1) in note.split("Source:")[0], name


def test_provenance_check_catches_a_missing_paragraph():
    """Mutation of the provenance test: dropping one paragraph's extract text must be detected."""
    _, name, desc, _, _ = next(_decisions("a15_qs_qualification.dmn"))
    p = REQ["A15-QS-01"]["source"]["paragraph"].split(";")[0].strip()
    content = EXTRACT[p][0]
    with pytest.raises(AssertionError):
        _check_provenance(desc.replace(content, "x"), name)
    with pytest.raises(AssertionError):
        _check_provenance(desc.replace("D20", "Dxx"), name)
    strength = EXTRACT[p][2]
    with pytest.raises(AssertionError):
        _check_provenance(desc.replace(f"{p} [{strength}]", f"{p} [x]"), name)


# ====================================================================== part 3: behaviour
EVAL = "2026-12-17"
PARAMS = {"requalification_interval_days_by_class": {"bioreactor": 365, "chromatography": 730, "utility": 365},
          "cpv_review_interval_days": 365, "min_cleaning_validation_runs": 3, "min_recovery_percent": 70}
NA, INV, PM, NC, RNM, C = ("not_applicable", "invalid_input", "parameter_missing", "non_compliant",
                           "recommendation_not_met", "compliant")


def _stage(sid, covers, protocol, start, end, report, cycle="C1", ctype="initial", superseded=False,
           cond=None, instruments=()):
    return {"stage_id": sid, "cycle_id": cycle, "cycle_type": ctype, "superseded": superseded, "covers": list(covers),
            "protocol_approved_date": protocol, "execution_start_date": start, "execution_end_date": end,
            "report_approved_date": report, "conditional_release_date": cond, "instrument_ids": list(instruments)}


def _limit(lid, prev, nxt, area, rec):
    return {"limit_id": lid, "train_id": "T1", "previous_product": prev, "next_product": nxt,
            "shared_surface_area_cm2": area, "recorded_limit_ug_per_cm2": rec}


BASE = {
    "items": [
        {"item_id": "EQ1", "item_class": "bioreactor", "gmp_use_since": "2025-01-10", "pq_required": True,
         "pq_with_process_validation": False, "last_requalification_date": "2026-06-01", "stages": [
             _stage("IQ1", ["iq"], "2024-10-01", "2024-10-05", "2024-10-10", "2024-10-20", instruments=["TI1"]),
             _stage("OQ1", ["oq"], "2024-10-15", "2024-11-01", "2024-11-10", "2024-11-20", instruments=["TI1"]),
             _stage("PQ1", ["pq"], "2024-11-25", "2024-12-01", "2024-12-15", "2025-01-05")]},
        {"item_id": "EQ2", "item_class": "chromatography", "gmp_use_since": "2025-03-01", "pq_required": True,
         "pq_with_process_validation": True, "last_requalification_date": None, "stages": [
             _stage("IOQ", ["iq", "oq"], "2025-01-01", "2025-01-05", "2025-01-20", "2025-02-01"),
             _stage("PQ", ["pq"], "2025-02-10", "2025-03-01", "2025-04-01", "2025-05-01")]},
        {"item_id": "EQ3", "item_class": "utility", "gmp_use_since": None, "pq_required": False,
         "pq_with_process_validation": False, "last_requalification_date": None, "stages": []},
    ],
    "instruments": [{"instrument_id": "TI1", "calibrations": [
        {"calibrated_on": "2024-09-01", "valid_until": "2025-09-01", "as_found_result": "pass",
         "as_left_result": "pass", "impact_assessed": False},
        {"calibrated_on": "2025-09-01", "valid_until": "2026-09-01", "as_found_result": "pass",
         "as_left_result": "pass", "impact_assessed": False}]}],
    "deviations": [
        {"deviation_id": "DEV1", "object_type": "item", "object_id": "EQ1", "stage_id": "OQ1",
         "classification": "major", "status": "closed", "closed_date": "2024-11-15", "justified_in_report": False},
        {"deviation_id": "DEV2", "object_type": "process", "object_id": "P1", "stage_id": None,
         "classification": "minor", "status": "open", "closed_date": None, "justified_in_report": False}],
    "processes": [
        {"process_id": "P1", "validation_approach": "traditional", "item_ids": ["EQ1", "EQ2"],
         "validation_protocol_approved_date": "2025-03-05", "validation_start_date": "2025-03-10",
         "validation_report_approved_date": "2025-06-01", "concurrent_validation_approved_date": "2025-03-08",
         "commercial_since": "2025-06-15", "cpv_plan_approved_date": "2025-06-01",
         "last_cpv_review_date": "2026-06-01"}],
    "batches": [
        {"batch_id": "B1", "process_id": "P1", "manufactured_on": "2025-03-15", "released_on": "2025-05-15",
         "ppq_batch": True},
        {"batch_id": "B2", "process_id": "P1", "manufactured_on": "2025-04-01", "released_on": "2025-06-05",
         "ppq_batch": True},
        {"batch_id": "B3", "process_id": "P1", "manufactured_on": "2026-07-01", "released_on": "2026-07-20",
         "ppq_batch": False}],
    "changes": [
        {"change_id": "CH1", "procedure_change": True, "assessment_date": "2026-05-01",
         "change_approval_date": "2026-05-05", "quality_unit_approval_date": "2026-05-06",
         "implementation_date": "2026-06-01", "impacts": [
             {"object_type": "item", "object_id": "EQ1", "revalidation_required": True,
              "revalidation_approved_date": "2026-06-15", "concurrent_validation_approved_date": None},
             {"object_type": "process", "object_id": "P1", "revalidation_required": True,
              "revalidation_approved_date": "2026-07-10", "concurrent_validation_approved_date": None},
             {"object_type": "cleaning_procedure", "object_id": "CP1", "revalidation_required": True,
              "revalidation_approved_date": "2026-06-20", "concurrent_validation_approved_date": None}]},
        {"change_id": "CH2", "procedure_change": False, "assessment_date": None, "change_approval_date": None,
         "quality_unit_approval_date": None, "implementation_date": None, "impacts": []}],
    "products": [
        {"product_id": "PA", "hbel_basis": "pde", "pde_mg_per_day": "0.5", "min_batch_size_kg": "100",
         "max_daily_dose_mg": "500"},
        {"product_id": "PB", "hbel_basis": "pde", "pde_mg_per_day": "1.2", "min_batch_size_kg": "50",
         "max_daily_dose_mg": "1000"},
        {"product_id": "PC", "hbel_basis": "inactivation_justified", "pde_mg_per_day": None,
         "min_batch_size_kg": "20", "max_daily_dose_mg": "200"}],
    "cleaning_procedures": [
        {"procedure_id": "CP1", "validated_products": ["PA", "PB", "PC"], "validated_item_ids": ["EQ1", "EQ2"],
         "validation_report_approved_date": "2025-01-15", "validation_runs_passed": 3,
         "validated_max_dirty_hold_minutes": 2880, "validated_max_clean_hold_minutes": 4320,
         "validated_max_campaign_batches": 10}],
    "cleaning_events": [
        {"event_id": "E1", "procedure_id": "CP1", "item_id": "EQ1", "previous_product": "PA",
         "cleaned_on": "2025-02-01", "validation_run": False, "cleaning_verified": False, "dirty_hold_minutes": 1000,
         "clean_hold_minutes": 2000, "clean_hold_ended_by": "use", "campaign_batches": 5},
        {"event_id": "E2", "procedure_id": "CP1", "item_id": "EQ2", "previous_product": "PB",
         "cleaned_on": "2026-07-02", "validation_run": False, "cleaning_verified": False, "dirty_hold_minutes": 2880,
         "clean_hold_minutes": None, "clean_hold_ended_by": None, "campaign_batches": 10},
        {"event_id": "EV", "procedure_id": "CP1", "item_id": "EQ1", "previous_product": "PA",
         "cleaned_on": "2025-01-05", "validation_run": True, "cleaning_verified": False, "dirty_hold_minutes": 9999,
         "clean_hold_minutes": 9999, "clean_hold_ended_by": "use", "campaign_batches": 99}],
    "equipment_trains": [{"train_id": "T1", "products": ["PA", "PB", "PC"]}],
    "cleaning_limits": [
        _limit("L1", "PA", "PB", "100000", "100"), _limit("L2", "PB", "PA", "100000", "2000"),
        _limit("L3", "PC", "PA", "100000", "10"), _limit("L4", "PA", "PC", "50000", "500"),
        _limit("L5", "PB", "PC", "50000", "1000"), _limit("L6", "PC", "PB", "50000", "10")],
    "residue_results": [
        {"result_id": "R1", "limit_id": "L1", "sample_type": "swab", "sampled_area_cm2": "25",
         "rinse_volume_ml": None, "below_loq": False, "measured": "1.5", "loq": "0.5", "recovery_percent": "80"},
        {"result_id": "R2", "limit_id": "L3", "sample_type": "rinse", "sampled_area_cm2": "1000",
         "rinse_volume_ml": "100", "below_loq": True, "measured": None, "loq": "0.05", "recovery_percent": "120"}],
}


def ex(*edits):
    """Copy of BASE with edits: (path, value) where path is 'section.index.field' (nested allowed)."""
    e = copy.deepcopy(BASE)
    for path, value in edits:
        parts = path.split(".")
        cur = e
        for p in parts[:-1]:
            cur = cur[int(p)] if p.isdigit() else cur[p]
        last = parts[-1]
        if value is _DEL:
            del cur[int(last) if last.isdigit() else last]
        elif last.isdigit():
            cur[int(last)] = value
        else:
            cur[last] = value
    return e


_DEL = object()


def run(rid, export=None, params=None, date=EVAL):
    return evaluate(rid, BASE if export is None else export, date, PARAMS if params is None else params)


def out(rid, export=None, params=None, date=EVAL):
    r = run(rid, export, params, date)
    return r["outcome"], r["findings_mandatory"] + r["findings_recommendation"]


@pytest.mark.parametrize("rid", EXECUTABLE)
def test_baseline_is_compliant(rid):
    r = run(rid)
    assert r["outcome"] == C, (rid, r)
    assert r["findings_mandatory"] == [] and r["findings_recommendation"] == []
    extra = eng.REQS[rid].extra
    assert set(r) == {"outcome", "findings_mandatory", "findings_recommendation"} | ({extra} if extra else set())


# ---------------------------------------------------------------- QS
def test_qs01_sequence():
    r = "A15-QS-01"
    # OQ1 starts before IQ1 is released
    assert out(r, ex(("items.0.stages.0.report_approved_date", "2024-11-05"))) == (NC, ["EQ1/OQ1"])
    # conditional release on or before the start is accepted (D1), after it is not
    e = ex(("items.0.stages.0.report_approved_date", "2024-11-05"),
           ("items.0.stages.0.conditional_release_date", "2024-11-01"))
    assert out(r, e) == (C, [])
    e = ex(("items.0.stages.0.report_approved_date", "2024-11-05"),
           ("items.0.stages.0.conditional_release_date", "2024-11-02"))
    assert out(r, e) == (NC, ["EQ1/OQ1"])
    # D32 open, current C: a conditional release before the stage's own start is not checked
    e = ex(("items.0.stages.0.report_approved_date", "2024-11-05"),
           ("items.0.stages.0.conditional_release_date", "2024-09-01"))
    assert out(r, e) == (C, [])
    # missing lower level in the initial cycle (no IQ at all)
    e = ex(("items.0.stages.0", _DEL))
    assert out(r, e) == (NC, ["EQ1/OQ1", "EQ1/PQ1"])
    # partial requalification cycle: OQ only, no IQ in the cycle -> satisfied (D20)
    e = ex(("items.0.stages", BASE["items"][0]["stages"] + [
        _stage("RQ-OQ", ["oq"], "2026-05-01", "2026-05-02", None, None, cycle="R1", ctype="requalification")]))
    assert out(r, e) == (C, [])
    # same in an initial cycle id would be a finding, and superseded stages are ignored
    e = ex(("items.0.stages.0.superseded", True))
    assert out(r, e) == (NC, ["EQ1/OQ1", "EQ1/PQ1"])
    # combined document needs no release between its levels; PQ before IOQ released -> finding
    assert out(r, ex(("items.1.stages.0.report_approved_date", "2025-03-02"))) == (NC, ["EQ2/PQ"])
    # not applicable: no started active stage
    e = ex(("items", [BASE["items"][2]]))
    assert out(r, e) == (NA, [])
    # each stage at most one finding (two lower levels missing)
    e = ex(("items.0.stages", [BASE["items"][0]["stages"][2]]))
    assert out(r, e) == (NC, ["EQ1/PQ1"])


def test_qs01_validation():
    r = "A15-QS-01"
    assert out(r, ex(("items.0.stages.0.covers", ["iq", "pq"])))[0] == INV            # V15
    assert out(r, ex(("items.0.stages.0.covers", [])))[0] == INV                      # V4
    assert out(r, ex(("items.0.stages.0.cycle_type", "requalification")))[0] == INV   # V13 same cycle_type
    assert out(r, ex(("items.0.stages.2.cycle_id", "C2")))[0] == INV                  # V16
    assert out(r, ex(("items.0.stages.2.cycle_id", "C2"), ("items.0.stages.2.superseded", True)))[0] == C
    assert out(r, ex(("items.0.stages.0.execution_end_date", "2024-10-01")))[0] == INV  # order start <= end
    assert out(r, ex(("items.0.stages.0.report_approved_date", "2027-01-01")))[0] == INV  # V12
    assert out(r, ex(("items.0.stages.1.stage_id", "IQ1")))[0] == INV                 # V6 stage_id within item
    assert out(r, ex(("items.0.stages.0.stage_id", "a/b")))[0] == INV                 # V14
    # V17 is not checked by QS-01 (pq_required not named)
    assert out(r, ex(("items.1.stages.0.covers", ["iq", "oq", "pq"]), ("items.1.stages.1.superseded", True)))[0] == C


def test_qs02_protocol():
    r = "A15-QS-02"
    assert out(r, ex(("items.0.stages.1.protocol_approved_date", "2024-11-02"))) == (NC, ["EQ1/OQ1"])
    assert out(r, ex(("items.0.stages.1.protocol_approved_date", None))) == (NC, ["EQ1/OQ1"])
    assert out(r, ex(("items.0.stages.1.protocol_approved_date", "2024-11-01"))) == (C, [])
    # superseded stages included
    assert out(r, ex(("items.0.stages.1.superseded", True), ("items.0.stages.1.protocol_approved_date", None)))[0] == NC
    assert out(r, ex(("items", [BASE["items"][2]]))) == (NA, [])
    # unnamed malformed fields are ignored (V1)
    assert out(r, ex(("items.0.stages.0.covers", "garbage")))[0] == C


def test_qs03_deviations():
    r = "A15-QS-03"
    assert out(r, ex(("deviations.0.closed_date", "2024-11-21")))[0] == NC
    assert out(r, ex(("deviations.0.closed_date", "2024-11-21"), ("deviations.0.justified_in_report", True)))[0] == C
    e = ex(("deviations.0.status", "open"), ("deviations.0.closed_date", None), ("deviations.0.classification",
                                                                                  "critical"),
           ("deviations.0.justified_in_report", True))
    assert out(r, e) == (NC, ["EQ1/OQ1/DEV1"])
    assert out(r, ex(("deviations.0.closed_date", "2024-11-20"), ("deviations.0.classification", "critical")))[0] == C
    assert out(r, ex(("deviations.0.stage_id", None))) == (NA, [])
    assert out(r, ex(("deviations.0.stage_id", "XX")))[0] == INV            # V10 stage of the referenced item
    assert out(r, ex(("deviations.0.object_id", "EQ9")))[0] == INV          # V10
    assert out(r, ex(("deviations.1.stage_id", "OQ1")))[0] == INV           # V13 only if object_type == item
    assert out(r, ex(("deviations.1.closed_date", "2026-01-01")))[0] == INV  # V13 exactly when closed


def test_qs04_qualified_before_use():
    r = "A15-QS-04"
    assert out(r, ex(("items.0.stages.2.report_approved_date", "2025-01-11"))) == (NC, ["EQ1"])
    # conditional release does not count (IC-07)
    e = ex(("items.0.stages.2.report_approved_date", None), ("items.0.stages.2.conditional_release_date",
                                                             "2025-01-01"))
    assert out(r, e) == (NC, ["EQ1"])
    # PQ with process validation: IQ/OQ at gmp_use_since, PQ by first commercial release (B2, 2025-06-05)
    assert out(r, ex(("items.1.stages.1.report_approved_date", "2025-06-05")))[0] == C
    assert out(r, ex(("items.1.stages.1.report_approved_date", "2025-06-06"))) == (NC, ["EQ2"])
    # B1 (concurrent, before PV report) is excluded (D30); B2 released after the report counts
    e = ex(("items.1.stages.1.report_approved_date", "2025-06-06"), ("batches.1.released_on", None))
    assert out(r, e)[0] == C        # first commercial release is then B3 (2026-07-20)
    # without a concurrent decision B1 counts as the first commercial release
    assert out(r, ex(("items.1.stages.1.report_approved_date", "2025-05-20")))[0] == C
    # D30 boundary: a PPQ batch released on the day of the PV report approval counts
    assert out(r, ex(("batches.1.released_on", "2025-06-01"),
                     ("items.1.stages.1.report_approved_date", "2025-06-02"))) == (NC, ["EQ2"])
    assert out(r, ex(("items.1.stages.1.report_approved_date", "2025-05-20"),
                     ("processes.0.concurrent_validation_approved_date", None))) == (NC, ["EQ2"])
    assert out(r, ex(("items.0.gmp_use_since", None), ("items.1.gmp_use_since", "2027-01-01"))) == (NA, [])
    assert out(r, ex(("items.1.stages.0.covers", ["iq", "oq", "pq"]), ("items.1.stages.1.superseded", True)))[0] == INV
    # V17 only for the initial cycle (D29)
    e = ex(("items.1.stages", BASE["items"][1]["stages"] + [
        _stage("ROP", ["oq", "pq"], "2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04", cycle="R1",
               ctype="requalification")]))
    assert out(r, e)[0] == C
    assert out(r, ex(("batches.0.released_on", "2025-03-14")))[0] == INV   # V13 manufactured <= released


def test_qs05_and_qs06():
    r = "A15-QS-05"
    e = ex(("deviations.0.status", "open"), ("deviations.0.closed_date", None), ("deviations.0.classification",
                                                                                  "critical"))
    assert run(r, e) == {"outcome": RNM, "findings_mandatory": [], "findings_recommendation": ["EQ1/DEV1"]}
    assert out(r, ex(("items.0.gmp_use_since", None), ("items.1.gmp_use_since", None))) == (NA, [])
    r = "A15-QS-06"
    assert out(r, ex(("instruments.0.calibrations.0.valid_until", "2024-11-09"))) == (RNM, ["EQ1/OQ1/TI1"])
    assert out(r, ex(("instruments.0.calibrations.0.as_left_result", "fail")))[1] == ["EQ1/IQ1/TI1", "EQ1/OQ1/TI1"]
    # as-found fail at the first calibration after the end puts both pairs in doubt unless assessed (D10)
    assert out(r, ex(("instruments.0.calibrations.1.as_found_result", "fail")))[1] == ["EQ1/IQ1/TI1", "EQ1/OQ1/TI1"]
    assert out(r, ex(("instruments.0.calibrations.1.as_found_result", "fail"),
                     ("instruments.0.calibrations.1.impact_assessed", True)))[0] == C
    assert out(r, ex(("items.0.stages.0.instrument_ids", ["TI9"])))[0] == INV
    assert out(r, ex(("items.0.stages.0.instrument_ids", []), ("items.0.stages.1.instrument_ids", []))) == (NA, [])


# ---------------------------------------------------------------- intervals
def test_rq01_interval():
    r = "A15-RQ-01"
    res = run(r)
    assert res["due_dates"] == [{"id": "EQ1", "due_date": "2027-06-01"}, {"id": "EQ2", "due_date": "2027-03-01"}]
    p = copy.deepcopy(PARAMS)
    p["requalification_interval_days_by_class"]["chromatography"] = 30
    res = run(r, params=p)
    assert res["outcome"] == NC and res["findings_mandatory"] == ["EQ2"]
    assert res["due_dates"][1] == {"id": "EQ2", "due_date": "2025-03-31"}
    # met on the due date
    p["requalification_interval_days_by_class"]["chromatography"] = (dt.date(2026, 12, 17) -
                                                                     dt.date(2025, 3, 1)).days
    assert run(r, params=p)["outcome"] == C
    # needed key missing -> parameter_missing; unneeded key missing -> fine; null value counts as lacking
    p = copy.deepcopy(PARAMS)
    del p["requalification_interval_days_by_class"]["utility"]
    assert run(r, params=p)["outcome"] == C
    p["requalification_interval_days_by_class"]["chromatography"] = None
    assert run(r, params=p) == {"outcome": PM, "findings_mandatory": [], "findings_recommendation": [],
                                "due_dates": []}
    p["requalification_interval_days_by_class"]["chromatography"] = 0
    assert run(r, params=p)["outcome"] == INV
    # D33 (V8): "A key the rule does not need is ignored when its value is null (D33: not invalid_input)"
    assert "D33: not" in CONV["validation"] and CONV["decisions"]["D33"]["date"]
    p = copy.deepcopy(PARAMS)
    p["requalification_interval_days_by_class"]["utility"] = None        # utility item EQ3 is not in GMP use
    p["requalification_interval_days_by_class"]["isolator"] = None       # no item of this class
    assert run(r, params=p)["outcome"] == C
    p["requalification_interval_days_by_class"]["isolator"] = "x"        # non-null unneeded key: validated by type
    assert run(r, params=p)["outcome"] == INV
    p = copy.deepcopy(PARAMS)
    p["requalification_interval_days_by_class"]["x"] = 5.0          # unneeded key still validated (V8)
    assert run(r, params=p)["outcome"] == INV
    assert run(r, params={})["outcome"] == PM
    # E3 after the scope step: nothing in use -> not_applicable even without parameters
    assert run(r, ex(("items", [BASE["items"][2]])), params={})["outcome"] == NA
    # due date beyond 9999-12-31
    p = copy.deepcopy(PARAMS)
    p["requalification_interval_days_by_class"]["bioreactor"] = 36500
    assert run(r, ex(("items.0.last_requalification_date", "9950-01-01")), params=p,
               date="9999-01-01")["outcome"] == INV


def test_ov02_interval():
    r = "A15-OV-02"
    assert run(r)["due_dates"] == [{"id": "P1", "due_date": "2027-06-01"}]
    res = run(r, ex(("processes.0.last_cpv_review_date", None)))
    assert res["outcome"] == NC and res["due_dates"] == [{"id": "P1", "due_date": "2026-06-15"}]
    assert out(r, ex(("processes.0.commercial_since", "2027-01-01")), params={}) == (NA, [])
    assert run(r, params={"cpv_review_interval_days": True})["outcome"] == INV


# ---------------------------------------------------------------- PV, OV
def test_pv_ov():
    assert out("A15-PV-01", ex(("batches.0.ppq_batch", False))) == (NC, ["B1"])
    assert out("A15-PV-01", ex(("processes.0.concurrent_validation_approved_date", "2025-03-16"))) == (NC, ["B1"])
    assert out("A15-PV-01", ex(("batches.1.released_on", None), ("batches.0.released_on", None),
                               ("batches.2.released_on", None))) == (NA, [])
    assert out("A15-PV-01", ex(("batches.0.process_id", "P9")))[0] == INV
    assert out("A15-PV-02", ex(("processes.0.validation_start_date", "2025-01-01"))) == (NC, ["P1/EQ1", "P1/EQ2"])
    assert out("A15-PV-02", ex(("processes.0.validation_start_date", None))) == (NA, [])
    assert out("A15-PV-02", ex(("processes.0.item_ids", ["EQ1", "EQ9"])))[0] == INV
    assert out("A15-PV-03", ex(("processes.0.validation_protocol_approved_date", "2025-03-11"))) == (NC, ["P1"])
    res = run("A15-OV-01", ex(("processes.0.cpv_plan_approved_date", "2025-07-01")))
    assert res == {"outcome": RNM, "findings_mandatory": [], "findings_recommendation": ["P1"]}
    res = run("A15-OV-01", ex(("processes.0.cpv_plan_approved_date", None)))
    assert res == {"outcome": NC, "findings_mandatory": ["P1"], "findings_recommendation": []}
    assert out("A15-OV-01", ex(("processes.0.commercial_since", "2026-12-18"))) == (NA, [])


# ---------------------------------------------------------------- CL
def test_cleaning():
    assert out("A15-CL-01", ex(("cleaning_events.0.previous_product", "PX")))[0] == INV
    e = ex(("cleaning_procedures.0.validated_item_ids", ["EQ2"]))
    assert out("A15-CL-01", e) == (NC, ["E1"])
    assert out("A15-CL-01", ex(("cleaning_procedures.0.validated_item_ids", ["EQ2"]),
                               ("cleaning_events.0.cleaning_verified", True)))[0] == C
    assert out("A15-CL-01", ex(("cleaning_procedures.0.validation_report_approved_date", "2025-02-02"))) == \
        (NC, ["E1"])
    assert out("A15-CL-02", ex(("cleaning_events.1.dirty_hold_minutes", 2881))) == (NC, ["E2"])
    assert out("A15-CL-02", ex(("cleaning_procedures.0.validated_max_dirty_hold_minutes", None))) == \
        (NC, ["E1", "E2"])
    big = 2 ** 60
    assert out("A15-CL-02", ex(("cleaning_procedures.0.validated_max_dirty_hold_minutes", big),
                               ("cleaning_events.1.dirty_hold_minutes", big + 1))) == (NC, ["E2"])
    assert out("A15-CL-02", ex(("cleaning_procedures.0.validated_max_dirty_hold_minutes", big + 1),
                               ("cleaning_events.1.dirty_hold_minutes", big + 1)))[0] == C
    assert out("A15-CL-03", ex(("cleaning_events.0.clean_hold_minutes", 4321))) == (NC, ["E1"])
    assert out("A15-CL-03", ex(("cleaning_events.0.clean_hold_minutes", 4321),
                               ("cleaning_events.0.clean_hold_ended_by", "reclean")))[0] == NA   # D24
    assert out("A15-CL-03", ex(("cleaning_events.0.clean_hold_ended_by", None)))[0] == INV     # V13
    assert out("A15-CL-03", ex(("cleaning_events", [BASE["cleaning_events"][1]]))) == (NA, [])  # hold not ended
    assert out("A15-CL-04", ex(("cleaning_events.1.campaign_batches", 11))) == (NC, ["E2"])
    assert out("A15-CL-04", ex(("cleaning_events", [BASE["cleaning_events"][2]]))) == (NA, [])
    assert out("A15-CL-05", params={**PARAMS, "min_cleaning_validation_runs": 4}) == (NC, ["CP1"])
    assert out("A15-CL-05", ex(("cleaning_procedures.0.validation_report_approved_date", None)), params={})[0] == NA
    assert out("A15-CL-05", params={"min_cleaning_validation_runs": 101})[0] == INV
    assert out("A15-CL-06", params={**PARAMS, "min_recovery_percent": 81}) == (RNM, ["R1"])
    assert out("A15-CL-06", ex(("residue_results.0.recovery_percent", "79.999999")),
               params={**PARAMS, "min_recovery_percent": 80}) == (RNM, ["R1"])
    assert out("A15-CL-06", params={**PARAMS, "min_recovery_percent": 80})[0] == C
    assert out("A15-CL-06", ex(("residue_results", [])), params={}) == (NA, [])
    assert out("A15-CL-06", ex(("residue_results.0.recovery_percent", 80)))[0] == INV            # V11 JSON number
    assert out("A15-CL-06", ex(("residue_results.0.recovery_percent", "0.000")))[0] == INV       # > 0


# ---------------------------------------------------------------- CM (exact arithmetic)
def test_rounding_examples_from_register():
    text = CONV["arithmetic"].split("R2.")[1].split("R3.")[0]
    examples = re.findall(r"([0-9.]*[0-9]) -> ([0-9.]*[0-9])", text)
    assert len(examples) == 5
    for v, expected in examples:
        assert eng.decimal_string(eng.round_sf(Fraction(v), "round_down", 3)) == expected, v
    for v, s in [("0.0123", "0.0123"), ("1230", "1230"), ("99.9", "99.9"), ("100", "100"), ("0", "0")]:
        assert eng.decimal_string(Fraction(v)) == s
    assert eng.decimal_string(eng.round_sf(Fraction("1.871"), "round_up", 3)) == "1.88"
    assert eng.decimal_string(eng.round_sf(Fraction(1, 3) * 10 ** -20, "round_down", 3)) == "0." + "0" * 20 + "333"


def test_cm01_calculated_limits():
    r = "A15-CM-01"
    res = run(r)
    assert res["calculated_limits"] == [
        {"limit_id": "L1", "maco_mg": "25000", "limit_ug_per_cm2": "250"},
        {"limit_id": "L2", "maco_mg": "240000", "limit_ug_per_cm2": "2400"},
        {"limit_id": "L4", "maco_mg": "50000", "limit_ug_per_cm2": "1000"},
        {"limit_id": "L5", "maco_mg": "120000", "limit_ug_per_cm2": "2400"}]
    assert out(r, ex(("cleaning_limits.0.recorded_limit_ug_per_cm2", "250")))[0] == C          # equality
    assert out(r, ex(("cleaning_limits.0.recorded_limit_ug_per_cm2", "250.000001"))) == (RNM, ["L1"])
    assert out(r, ex(("cleaning_limits.0.recorded_limit_ug_per_cm2", None))) == (RNM, ["L1"])   # D26
    assert out(r, ex(("cleaning_limits.2.recorded_limit_ug_per_cm2", None))) == (RNM, ["L3"])   # D17
    assert run(r, ex(("cleaning_limits.2.recorded_limit_ug_per_cm2", None)))["calculated_limits"][0]["limit_id"] == "L1"
    assert run(r, ex(("cleaning_limits", []))) == {"outcome": NA, "findings_mandatory": [],
                                                   "findings_recommendation": [], "calculated_limits": []}
    assert out(r, ex(("cleaning_limits.0.next_product", "PA")))[0] == INV                       # differs from
    assert out(r, ex(("products.2.pde_mg_per_day", "1")))[0] == INV                              # exactly when pde
    # rounding: maco 0.3*7e6/3 = 700000; F2 = 7e8/11 = 63636363.6... -> 63600000
    e = ex(("products.0.pde_mg_per_day", "0.3"), ("products.1.min_batch_size_kg", "7"),
           ("products.1.max_daily_dose_mg", "3"), ("cleaning_limits.0.shared_surface_area_cm2", "11"))
    assert run(r, e)["calculated_limits"][0] == {"limit_id": "L1", "maco_mg": "700000", "limit_ug_per_cm2": "63600000"}


def test_cm02_results():
    r = "A15-CM-02"
    res = run(r)
    assert res["evaluated_results"] == [
        {"result_id": "R1", "sample_limit": "2500", "corrected": "1.88", "limit_source": "recorded"},
        {"result_id": "R2", "sample_limit": "100", "corrected": "0.05", "limit_source": "recorded"}]
    # no recorded limit on a PDE pair: calculated F2 = 250 applies (D26); 250 * 25 = 6250
    res = run(r, ex(("cleaning_limits.0.recorded_limit_ug_per_cm2", None)))
    assert res["outcome"] == C and res["evaluated_results"][0]["limit_source"] == "calculated"
    assert res["evaluated_results"][0]["sample_limit"] == "6250"
    # exceeds: 2000 * 100 / 80 = 2500 -> equal, compliant; 2000.000001 -> exceeds
    assert out(r, ex(("residue_results.0.measured", "2000")))[0] == C
    assert out(r, ex(("residue_results.0.measured", "2000.000001"))) == (RNM, ["R1/exceeds"])
    # LOQ above the sample limit: both suffixes for a measured result; only /loq below LOQ (D28)
    assert out(r, ex(("residue_results.0.measured", "2100"), ("residue_results.0.loq", "2050")))[1] == \
        ["R1/exceeds", "R1/loq"]
    assert out(r, ex(("residue_results.1.loq", "100.1"))) == (RNM, ["R2/loq"])
    # recovery capped at 100 (D13): 120 % -> 100 %
    assert out(r, ex(("residue_results.1.loq", "100")))[0] == C
    # no applied limit (inactivation justified, nothing recorded)
    res = run(r, ex(("cleaning_limits.2.recorded_limit_ug_per_cm2", None)))
    assert (res["outcome"], res["findings_recommendation"]) == (RNM, ["R2/no_limit"])
    assert [x["result_id"] for x in res["evaluated_results"]] == ["R1"]
    # step 1: sampled area larger than the shared surface -> invalid_input
    assert out(r, ex(("residue_results.0.sampled_area_cm2", "100000.000001")))[0] == INV
    assert out(r, ex(("residue_results.0.sampled_area_cm2", "100000")))[0] in (C, RNM)
    # V13: rinse volume, measured / below_loq, loq <= measured
    assert out(r, ex(("residue_results.0.rinse_volume_ml", "1")))[0] == INV
    assert out(r, ex(("residue_results.1.measured", "1")))[0] == INV
    assert out(r, ex(("residue_results.0.measured", "0.4")))[0] == INV
    assert out(r, ex(("residue_results.0.limit_id", "L9")))[0] == INV
    assert out(r, ex(("residue_results", []))) == (NA, [])
    # double rounding (D14): limit 63600000 per cm2 * 7 cm2 = 445200000 -> 445000000
    e = ex(("products.0.pde_mg_per_day", "0.3"), ("products.1.min_batch_size_kg", "7"),
           ("products.1.max_daily_dose_mg", "3"), ("cleaning_limits.0.shared_surface_area_cm2", "11"),
           ("cleaning_limits.0.recorded_limit_ug_per_cm2", None), ("residue_results.0.sampled_area_cm2", "7"))
    assert run(r, e)["evaluated_results"][0]["sample_limit"] == "445000000"


def test_cm03_matrix():
    r = "A15-CM-03"
    assert out(r, ex(("cleaning_limits.5", _DEL))) == (RNM, ["T1/PC/PB"])
    assert out(r, ex(("equipment_trains.0.products", ["PA"]))) == (NA, [])
    assert out(r, ex(("equipment_trains.0.products", ["PA", "PX"])))[0] == INV
    assert out(r, ex(("cleaning_limits.5.train_id", "T9")))[0] == INV
    assert out(r, ex(("cleaning_limits.5.previous_product", "PB"), ("cleaning_limits.5.next_product", "PA")))[0] == INV


# ---------------------------------------------------------------- CC
def test_change_control():
    assert out("A15-CC-01", ex(("changes.0.assessment_date", "2026-06-02"))) == (NC, ["CH1"])
    assert out("A15-CC-01", ex(("changes.0.assessment_date", "2026-12-18")))[0] == INV       # V12
    assert out("A15-CC-01", ex(("changes.0.implementation_date", "2026-04-30"))) == (NC, ["CH1"])
    assert out("A15-CC-01", ex(("changes.0.impacts.0.revalidation_required", None))) == (NC, ["CH1"])
    assert out("A15-CC-01", ex(("changes.0.implementation_date", "2027-01-01"))) == (NA, [])
    e = ex(("changes.0.impacts", BASE["changes"][0]["impacts"] + [BASE["changes"][0]["impacts"][0]]))
    assert out("A15-CC-01", e)[0] == INV                                                     # V6 within a change
    assert out("A15-CC-02", ex(("changes.0.change_approval_date", None))) == (NC, ["CH1"])
    assert out("A15-CC-09", ex(("changes.0.quality_unit_approval_date", "2026-06-02"))) == (NC, ["CH1"])
    assert out("A15-CC-09", ex(("changes.0.procedure_change", False))) == (NA, [])
    # CC-03
    assert out("A15-CC-03", ex(("changes.0.impacts.1.revalidation_approved_date", "2026-07-21"))) == \
        (NC, ["CH1/B3"])
    e = ex(("changes.0.impacts.1.revalidation_approved_date", "2026-07-21"), ("batches.2.ppq_batch", True),
           ("changes.0.impacts.1.concurrent_validation_approved_date", "2026-07-01"))
    assert out("A15-CC-03", e)[0] == C                                                         # D23
    assert out("A15-CC-03", ex(("changes.0.impacts.1.revalidation_required", False))) == (NA, [])
    assert out("A15-CC-03", ex(("changes.0.impacts.0.concurrent_validation_approved_date", "2026-01-01")))[0] == INV
    # CC-04
    assert out("A15-CC-04", ex(("changes.0.impacts.2.revalidation_approved_date", "2026-07-03"))) == \
        (NC, ["CH1/E2"])
    assert out("A15-CC-04", ex(("changes.0.impacts.2.revalidation_approved_date", "2026-07-03"),
                               ("cleaning_events.1.cleaning_verified", True)))[0] == C           # D25
    assert out("A15-CC-04", ex(("changes.0.impacts.2.object_id", "CP9")))[0] == INV
    # CC-08
    assert out("A15-CC-08", ex(("changes.0.impacts.0.revalidation_approved_date", "2026-07-02"))) == \
        (NC, ["CH1/EQ1/B3"])
    assert out("A15-CC-08", ex(("changes.0.impacts.0.revalidation_approved_date", "2026-07-01")))[0] == C
    # PQ with PV item, PPQ batch: anchor released_on (D21)
    e = ex(("changes.0.impacts.0.object_id", "EQ2"), ("batches.2.ppq_batch", True),
           ("changes.0.impacts.0.revalidation_approved_date", "2026-07-15"))
    assert out("A15-CC-08", e)[0] == C
    e2 = ex(("changes.0.impacts.0.object_id", "EQ2"), ("batches.2.ppq_batch", True),
            ("changes.0.impacts.0.revalidation_approved_date", "2026-07-21"))
    assert out("A15-CC-08", e2) == (NC, ["CH1/EQ2/B3"])
    # ... skipped under a concurrent decision on a process impact of the same change (D31)
    e3 = ex(("changes.0.impacts.0.object_id", "EQ2"), ("batches.2.ppq_batch", True),
            ("changes.0.impacts.0.revalidation_approved_date", "2026-07-21"),
            ("changes.0.impacts.1.concurrent_validation_approved_date", "2026-07-01"))
    assert out("A15-CC-08", e3)[0] == C
    # the process-level concurrent date does not count (D31)
    e4 = ex(("changes.0.impacts.0.object_id", "EQ2"), ("batches.2.ppq_batch", True),
            ("changes.0.impacts.0.revalidation_approved_date", "2026-07-21"),
            ("processes.0.concurrent_validation_approved_date", "2025-03-08"))
    assert out("A15-CC-08", e4)[0] == NC
    # not yet released: skipped, still in X -> compliant (not not_applicable)
    e5 = ex(("changes.0.impacts.0.object_id", "EQ2"), ("batches.2.ppq_batch", True), ("batches.2.released_on", None),
            ("changes.0.impacts.0.revalidation_approved_date", None))
    assert out("A15-CC-08", e5)[0] == C
    assert out("A15-CC-08", ex(("changes.0.implementation_date", "2026-07-02"))) == (NA, [])


# ---------------------------------------------------------------- generic
def test_run_inputs_are_not_read_from_the_export():
    e = ex()
    e["evaluation_date"] = EVAL
    e["company_parameters"] = PARAMS
    assert evaluate("A15-QS-01", e, None, None)["outcome"] == INV
    assert evaluate("A15-RQ-01", e, EVAL, None)["outcome"] == PM


def test_dates_strict():
    for bad in ["2026-1-01", "20261201", "2026-12-17T00:00", 20261217, "0000-01-01", "2025-02-29"]:
        assert out("A15-QS-02", ex(("items.0.stages.0.execution_start_date", bad)))[0] == INV, bad
    assert evaluate("A15-QS-02", BASE, dt.date(2026, 12, 17), None)["outcome"] == C
    assert evaluate("A15-QS-02", BASE, dt.datetime(2026, 12, 17), None)["outcome"] == INV
    assert out("A15-CL-02", date="garbage")[0] == C           # evaluation_date not listed: not validated (V1)


def test_types_strict():
    assert out("A15-CL-02", ex(("cleaning_events.0.dirty_hold_minutes", 8.0)))[0] == INV
    assert out("A15-CL-02", ex(("cleaning_events.0.dirty_hold_minutes", True)))[0] == INV
    assert out("A15-CL-02", ex(("cleaning_events.0", "x")))[0] == INV
    assert out("A15-CL-02", ex(("cleaning_events", None)))[0] == INV
    assert out("A15-CL-02", ex(("cleaning_events", _DEL)))[0] == INV
    assert out("A15-CL-02", ex(("cleaning_events.1.event_id", "E1")))[0] == INV
    assert out("A15-CM-01", ex(("products.0.pde_mg_per_day", "1e3")))[0] == INV
    assert out("A15-CM-01", ex(("products.0.pde_mg_per_day", "1234567890")))[0] == INV
    assert out("A15-CM-01", ex(("products.0.pde_mg_per_day", "0.1234567")))[0] == INV


@pytest.mark.parametrize("rid", EXECUTABLE)
def test_invalid_input_never_raises(rid):
    for export in (None, {}, "x", [], {"items": {}, "processes": "x", "changes": [1], "residue_results": [None]}):
        for date in (EVAL, None, "garbage", 5):
            for params in (PARAMS, None, "x", {k: "x" for k in PARAMS}):
                res = evaluate(rid, export, date, params)
                assert res["outcome"] in OUTCOMES, rid
                assert res["findings_mandatory"] == [] and res["findings_recommendation"] == [], rid


def test_decision_name_alias_and_unknown_id():
    assert evaluate("qualification_sequence", BASE, EVAL, PARAMS) == evaluate("A15-QS-01", BASE, EVAL, PARAMS)
    for bad in ("A15-SC-01", "CS-AT-01", None):
        with pytest.raises(ValueError):
            evaluate(bad, BASE, EVAL, PARAMS)


def test_findings_sorted_by_code_point_and_unique():
    e = ex(("cleaning_events.0.event_id", "a"), ("cleaning_events.1.event_id", "Z"),
           ("cleaning_procedures.0.validated_max_dirty_hold_minutes", None))
    assert out("A15-CL-02", e)[1] == ["Z", "a"]
