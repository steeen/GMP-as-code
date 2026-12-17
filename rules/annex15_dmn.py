"""Execution of the DMN decision rules for EU GMP Annex 15 (2015), 21 CFR 211.63-211.68 / 211.100(a), FDA process
validation (2011) and EMA HBEL (2014) (branch 3, register/annex15.yaml).

Interface:
    evaluate(requirement_id, export, evaluation_date, company_parameters) -> dict

    requirement_id      an executable requirement id ("A15-QS-01"); its decision name ("qualification_sequence")
                        is accepted as well.
    export              the validation status export (conventions.export_model), a dict.
    evaluation_date     run input, ISO date string "YYYY-MM-DD" (a datetime.date is accepted too).
    company_parameters  dict of company parameters (conventions.company_parameters), or None.

    Returns {"outcome", "findings_mandatory", "findings_recommendation"} plus, where the register defines them,
    "due_dates" (A15-RQ-01, A15-OV-02), "calculated_limits" (A15-CM-01) and "evaluated_results" (A15-CM-02).
    Invalid input never raises: it gives outcome invalid_input. An unknown or non-executable requirement id
    raises ValueError (a caller error); an engine error on validated input raises DMNError (a bug).

Every decision (conditions -> outcome or finding), every derived term, every scope (not_applicable), the E3
outcome, severity and routing, the company parameter ranges, the qualification level order and the CM-1 unit
conversions and rounding rules are in the a15_*.dmn files. This module only:
  1. validates the inputs (conventions V1-V6, V8, V10-V17) and keeps the register's step order (E1-E4);
  2. iterates lists, joins elements by id (ids never enter FEEL), counts table answers and takes the earliest
     date of a set (first commercial release, first calibration after the end);
  3. computes base_date + N calendar days;
  4. does the cleaning-limit arithmetic F1, F2, F4-F7 and the rounding R2/R5 with exact rational numbers
     (fractions.Fraction, R1), and compares decimals exactly; only the comparison results
     ("less" / "equal" / "greater") and exactly rounded values are passed on (open item O3: FEEL decimals of
     pyDMNrules are floats, not exact);
  5. sorts and de-duplicates the findings and formats decimal strings (R3).
"""
from __future__ import annotations

import datetime as dt
import math
import re
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import pyDMNrules

HERE = Path(__file__).resolve().parent
EXACT_INT_LIMIT = 2 ** 53     # pyDMNrules computes in floats


class _Invalid(Exception):
    """Internal signal: the inputs do not meet the register (-> invalid_input)."""


class DMNError(RuntimeError):
    """The DMN engine gave an error or no result for validated inputs (a programming error)."""


# ================================================================ register data used for validation
# Copied from register/annex15.yaml (conventions.export_model, vocabularies); test_annex15_smoke.py checks them.
VOCAB = {
    "qualification_levels": ["iq", "oq", "pq"],
    "cycle_types": ["initial", "requalification", "post_change"],
    "object_types": ["item", "process", "cleaning_procedure"],
    "deviation_classifications": ["critical", "major", "minor"],
    "deviation_statuses": ["open", "closed"],
    "calibration_results": ["pass", "fail"],
    "validation_approaches": ["traditional", "continuous", "hybrid"],
    "hbel_bases": ["pde", "inactivation_justified"],
    "sample_types": ["swab", "rinse"],
    "clean_hold_ends": ["use", "reclean"],
}


class S:
    """Field specification. kind: id, str, bool, date, enum, int, dec, idlist, vlist, olist."""

    def __init__(self, kind, nullable=False, event=False, values=None, minimum=None, positive=False, min_items=0):
        self.kind, self.nullable, self.event, self.values = kind, nullable, event, values
        self.minimum, self.positive, self.min_items = minimum, positive, min_items

    def __repr__(self):
        return f"S({self.kind}, nullable={self.nullable}, event={self.event}, values={self.values}, " \
               f"minimum={self.minimum}, positive={self.positive}, min_items={self.min_items})"


ID, ID_N, STR, BOOL, BOOL_N = S("id"), S("id", nullable=True), S("str"), S("bool"), S("bool", nullable=True)
DATE, DATE_N, EVENT, EVENT_N = S("date"), S("date", True), S("date", event=True), S("date", True, event=True)
IDLIST = S("idlist")


def ENUM(v, nullable=False):
    return S("enum", nullable=nullable, values=VOCAB[v])


def INT(minimum, nullable=False):
    return S("int", nullable=nullable, minimum=minimum)


def DEC(positive, nullable=False):
    return S("dec", nullable=nullable, positive=positive)


OLIST = S("olist")

EXPORT = {
    "items": {"item_id": ID, "item_class": STR, "gmp_use_since": DATE_N, "pq_required": BOOL,
              "pq_with_process_validation": BOOL, "last_requalification_date": EVENT_N, "stages": OLIST},
    "items.stages": {"stage_id": ID, "cycle_id": ID, "cycle_type": ENUM("cycle_types"), "superseded": BOOL,
                     "covers": S("vlist", values=VOCAB["qualification_levels"], min_items=1),
                     "protocol_approved_date": EVENT_N, "execution_start_date": EVENT_N,
                     "execution_end_date": EVENT_N, "report_approved_date": EVENT_N,
                     "conditional_release_date": EVENT_N, "instrument_ids": IDLIST},
    "instruments": {"instrument_id": ID, "calibrations": OLIST},
    "instruments.calibrations": {"calibrated_on": EVENT, "valid_until": DATE,
                                 "as_found_result": ENUM("calibration_results"),
                                 "as_left_result": ENUM("calibration_results"), "impact_assessed": BOOL},
    "deviations": {"deviation_id": ID, "object_type": ENUM("object_types"), "object_id": ID, "stage_id": ID_N,
                   "classification": ENUM("deviation_classifications"), "status": ENUM("deviation_statuses"),
                   "closed_date": EVENT_N, "justified_in_report": BOOL},
    "processes": {"process_id": ID, "validation_approach": ENUM("validation_approaches"), "item_ids": IDLIST,
                  "validation_protocol_approved_date": EVENT_N, "validation_start_date": EVENT_N,
                  "validation_report_approved_date": EVENT_N, "concurrent_validation_approved_date": EVENT_N,
                  "commercial_since": DATE_N, "cpv_plan_approved_date": EVENT_N, "last_cpv_review_date": EVENT_N},
    "batches": {"batch_id": ID, "process_id": ID, "manufactured_on": EVENT, "released_on": EVENT_N,
                "ppq_batch": BOOL},
    "changes": {"change_id": ID, "procedure_change": BOOL, "assessment_date": EVENT_N,
                "change_approval_date": EVENT_N, "quality_unit_approval_date": EVENT_N,
                "implementation_date": DATE_N, "impacts": OLIST},
    "changes.impacts": {"object_type": ENUM("object_types"), "object_id": ID, "revalidation_required": BOOL_N,
                        "revalidation_approved_date": EVENT_N, "concurrent_validation_approved_date": EVENT_N},
    "products": {"product_id": ID, "hbel_basis": ENUM("hbel_bases"), "pde_mg_per_day": DEC(True, True),
                 "min_batch_size_kg": DEC(True), "max_daily_dose_mg": DEC(True)},
    "cleaning_procedures": {"procedure_id": ID, "validated_products": IDLIST, "validated_item_ids": IDLIST,
                            "validation_report_approved_date": EVENT_N, "validation_runs_passed": INT(0),
                            "validated_max_dirty_hold_minutes": INT(0, True),
                            "validated_max_clean_hold_minutes": INT(0, True),
                            "validated_max_campaign_batches": INT(1, True)},
    "cleaning_events": {"event_id": ID, "procedure_id": ID, "item_id": ID, "previous_product": ID,
                        "cleaned_on": EVENT, "validation_run": BOOL, "cleaning_verified": BOOL,
                        "dirty_hold_minutes": INT(0), "clean_hold_minutes": INT(0, True),
                        "clean_hold_ended_by": ENUM("clean_hold_ends", True), "campaign_batches": INT(1)},
    "equipment_trains": {"train_id": ID, "products": IDLIST},
    "cleaning_limits": {"limit_id": ID, "train_id": ID, "previous_product": ID, "next_product": ID,
                        "shared_surface_area_cm2": DEC(True), "recorded_limit_ug_per_cm2": DEC(True, True)},
    "residue_results": {"result_id": ID, "limit_id": ID, "sample_type": ENUM("sample_types"),
                        "sampled_area_cm2": DEC(True), "rinse_volume_ml": DEC(True, True), "below_loq": BOOL,
                        "measured": DEC(False, True), "loq": DEC(True), "recovery_percent": DEC(True)},
}

# V6 keys of lists of objects
KEYS = {"items": "item_id", "instruments": "instrument_id", "deviations": "deviation_id",
        "processes": "process_id", "batches": "batch_id", "changes": "change_id", "products": "product_id",
        "cleaning_procedures": "procedure_id", "cleaning_events": "event_id", "equipment_trains": "train_id",
        "cleaning_limits": "limit_id", "residue_results": "result_id", "items.stages": "stage_id"}

# V10 simple references: (section, field) -> referenced section (its key field)
REFS = {
    ("items.stages", "instrument_ids"): "instruments",
    ("processes", "item_ids"): "items",
    ("batches", "process_id"): "processes",
    ("cleaning_procedures", "validated_products"): "products",
    ("cleaning_procedures", "validated_item_ids"): "items",
    ("cleaning_events", "procedure_id"): "cleaning_procedures",
    ("cleaning_events", "item_id"): "items",
    ("cleaning_events", "previous_product"): "products",
    ("equipment_trains", "products"): "products",
    ("cleaning_limits", "train_id"): "equipment_trains",
    ("cleaning_limits", "previous_product"): "products",
    ("cleaning_limits", "next_product"): "products",
    ("residue_results", "limit_id"): "cleaning_limits",
}
TYPED_REFS = [("deviations", "object_id"), ("changes.impacts", "object_id")]
OBJECT_LISTS = {"item": "items", "process": "processes", "cleaning_procedure": "cleaning_procedures"}


class Req:
    def __init__(self, decision, file, inputs, params=(), extra=None):
        self.decision, self.file, self.inputs, self.params, self.extra = decision, file, inputs, list(params), extra


F_QS, F_RQ, F_PV, F_CL, F_CM, F_CC = ("a15_qs_qualification.dmn", "a15_rq_requalification.dmn",
                                      "a15_pv_ov_process_validation.dmn", "a15_cl_cleaning.dmn",
                                      "a15_cm_cleaning_limits.dmn", "a15_cc_change_control.dmn")
F_COMMON, F_DER = "a15_common.dmn", "a15_derived.dmn"
ED = "evaluation_date"
ED_SPEC = "ISO date"
STAGES_ALL = ("list of {item_id, stages: list of {stage_id, cycle_id, cycle_type, superseded, covers, "
              "execution_start_date, execution_end_date, report_approved_date, conditional_release_date}}")
QUAL_ITEMS = ("stage_id, cycle_id, cycle_type, superseded, covers, report_approved_date}}")
BATCHES = "list of {batch_id, process_id, manufactured_on, released_on, ppq_batch}"
IMPACTS5 = ("list of {change_id, implementation_date, impacts: list of {object_type, object_id, revalidation_required, "
            "revalidation_approved_date, concurrent_validation_approved_date}}")
LIMITS5 = "list of {limit_id, previous_product, next_product, shared_surface_area_cm2, recorded_limit_ug_per_cm2}"
PRODUCTS5 = "list of {product_id, hbel_basis, pde_mg_per_day, min_batch_size_kg, max_daily_dose_mg}"

# inputs: exactly the strings of requirements[].inputs (test_annex15_smoke.py compares them with the register)
REQS = {
    "A15-QS-01": Req("qualification_sequence", F_QS, {"items": STAGES_ALL, ED: ED_SPEC}),
    "A15-QS-02": Req("protocol_before_execution", F_QS, {
        "items": "list of {item_id, stages: list of {stage_id, protocol_approved_date, execution_start_date}}",
        ED: ED_SPEC}),
    "A15-QS-03": Req("stage_deviations_resolved", F_QS, {
        "items": "list of {item_id, stages: list of {stage_id, report_approved_date}}",
        "deviations": "list of {deviation_id, object_type, object_id, stage_id, classification, status, closed_date, "
                      "justified_in_report}", ED: ED_SPEC}),
    "A15-QS-04": Req("qualified_before_use", F_QS, {
        "items": "list of {item_id, gmp_use_since, pq_required, pq_with_process_validation, stages: list of {"
                 + QUAL_ITEMS,
        "processes": "list of {process_id, item_ids, validation_report_approved_date, "
                     "concurrent_validation_approved_date}",
        "batches": BATCHES, ED: ED_SPEC}),
    "A15-QS-05": Req("no_open_critical_deviation", F_QS, {
        "items": "list of {item_id, gmp_use_since}",
        "deviations": "list of {deviation_id, object_type, object_id, classification, status}", ED: ED_SPEC}),
    "A15-QS-06": Req("instruments_in_calibration", F_QS, {
        "items": "list of {item_id, stages: list of {stage_id, execution_start_date, execution_end_date, "
                 "instrument_ids}}",
        "instruments": "list of {instrument_id, calibrations: list of {calibrated_on, valid_until, as_found_result, "
                       "as_left_result, impact_assessed}}", ED: ED_SPEC}),
    "A15-RQ-01": Req("requalification_due", F_RQ, {
        "items": "list of {item_id, item_class, gmp_use_since, last_requalification_date}", ED: ED_SPEC},
        params=["requalification_interval_days_by_class"], extra="due_dates"),
    "A15-PV-01": Req("validated_before_release", F_PV, {
        "processes": "list of {process_id, validation_report_approved_date, concurrent_validation_approved_date}",
        "batches": BATCHES, ED: ED_SPEC}),
    "A15-PV-02": Req("validation_items_qualified", F_PV, {
        "processes": "list of {process_id, item_ids, validation_start_date}",
        "items": "list of {item_id, pq_required, pq_with_process_validation, stages: list of {" + QUAL_ITEMS,
        ED: ED_SPEC}),
    "A15-PV-03": Req("validation_protocol_before_start", F_PV, {
        "processes": "list of {process_id, validation_protocol_approved_date, validation_start_date}", ED: ED_SPEC}),
    "A15-OV-01": Req("cpv_plan_approved", F_PV, {
        "processes": "list of {process_id, commercial_since, cpv_plan_approved_date}", ED: ED_SPEC}),
    "A15-OV-02": Req("cpv_review_due", F_PV, {
        "processes": "list of {process_id, commercial_since, last_cpv_review_date}", ED: ED_SPEC},
        params=["cpv_review_interval_days"], extra="due_dates"),
    "A15-CL-01": Req("cleaning_procedure_validated", F_CL, {
        "cleaning_procedures": "list of {procedure_id, validated_products, validated_item_ids, "
                               "validation_report_approved_date}",
        "cleaning_events": "list of {event_id, procedure_id, item_id, previous_product, cleaned_on, validation_run, "
                           "cleaning_verified}",
        "items": "list of {item_id}", "products": "list of {product_id}", ED: ED_SPEC}),
    "A15-CL-02": Req("dirty_hold_time", F_CL, {
        "cleaning_procedures": "list of {procedure_id, validated_max_dirty_hold_minutes}",
        "cleaning_events": "list of {event_id, procedure_id, validation_run, dirty_hold_minutes}"}),
    "A15-CL-03": Req("clean_hold_time", F_CL, {
        "cleaning_procedures": "list of {procedure_id, validated_max_clean_hold_minutes}",
        "cleaning_events": "list of {event_id, procedure_id, validation_run, clean_hold_minutes, clean_hold_ended_by}"}),
    "A15-CL-04": Req("campaign_length", F_CL, {
        "cleaning_procedures": "list of {procedure_id, validated_max_campaign_batches}",
        "cleaning_events": "list of {event_id, procedure_id, validation_run, campaign_batches}"}),
    "A15-CL-05": Req("cleaning_validation_runs", F_CL, {
        "cleaning_procedures": "list of {procedure_id, validation_report_approved_date, validation_runs_passed}",
        ED: ED_SPEC}, params=["min_cleaning_validation_runs"]),
    "A15-CL-06": Req("sampling_recovery", F_CL, {"residue_results": "list of {result_id, recovery_percent}"},
                     params=["min_recovery_percent"]),
    "A15-CM-01": Req("cleaning_limit_calculation", F_CM, {"cleaning_limits": LIMITS5, "products": PRODUCTS5},
                     extra="calculated_limits"),
    "A15-CM-02": Req("residue_within_limit", F_CM, {
        "cleaning_limits": LIMITS5, "products": PRODUCTS5,
        "residue_results": "list of {result_id, limit_id, sample_type, sampled_area_cm2, rinse_volume_ml, below_loq, "
                           "measured, loq, recovery_percent}"}, extra="evaluated_results"),
    "A15-CM-03": Req("limit_matrix_complete", F_CM, {
        "equipment_trains": "list of {train_id, products}",
        "cleaning_limits": "list of {limit_id, train_id, previous_product, next_product}",
        "products": "list of {product_id}"}),
    "A15-CC-01": Req("change_assessed_before_implementation", F_CC, {
        "changes": "list of {change_id, assessment_date, implementation_date, impacts: list of {object_type, "
                   "object_id, revalidation_required}}", ED: ED_SPEC}),
    "A15-CC-02": Req("change_approved_before_implementation", F_CC, {
        "changes": "list of {change_id, change_approval_date, implementation_date}", ED: ED_SPEC}),
    "A15-CC-03": Req("revalidation_before_release", F_CC, {
        "changes": IMPACTS5, "processes": "list of {process_id}", "batches": BATCHES, ED: ED_SPEC}),
    "A15-CC-04": Req("cleaning_revalidation_after_change", F_CC, {
        "changes": "list of {change_id, implementation_date, impacts: list of {object_type, object_id, "
                   "revalidation_required, revalidation_approved_date}}",
        "cleaning_procedures": "list of {procedure_id}",
        "cleaning_events": "list of {event_id, procedure_id, cleaned_on, validation_run, cleaning_verified}",
        ED: ED_SPEC}),
    "A15-CC-08": Req("requalification_before_use_after_change", F_CC, {
        "changes": IMPACTS5, "items": "list of {item_id, pq_required, pq_with_process_validation}",
        "processes": "list of {process_id, item_ids}", "batches": BATCHES, ED: ED_SPEC}),
    "A15-CC-09": Req("quality_unit_approval_of_procedure_change", F_CC, {
        "changes": "list of {change_id, procedure_change, quality_unit_approval_date, implementation_date}",
        ED: ED_SPEC}),
}
DECISION_TO_ID = {r.decision: rid for rid, r in REQS.items()}
EXTRA_OUTCOMES = {"due_dates": ("compliant", "non_compliant"),
                  "calculated_limits": ("compliant", "recommendation_not_met", "non_compliant"),
                  "evaluated_results": ("compliant", "recommendation_not_met", "non_compliant")}


def parse_fields(spec: str):
    """'list of {a, b: list of {c}}' -> {'a': None, 'b': {'c': None}}; any other spec -> None."""
    spec = spec.strip()
    if not spec.startswith("list of {"):
        return None
    body = spec[len("list of {"):-1]
    out, depth, cur = {}, 0, ""
    for ch in body + ",":
        if ch == "," and depth == 0:
            part = cur.strip()
            if ":" in part:
                name, sub = part.split(":", 1)
                out[name.strip()] = parse_fields(sub)
            else:
                out[part] = None
            cur = ""
            continue
        depth += ch == "{"
        depth -= ch == "}"
        cur += ch
    return out


# ================================================================ DMN engine
@lru_cache(maxsize=None)
def _model(file: str) -> pyDMNrules.DMN:
    dmn = pyDMNrules.DMN()
    status = dmn.useXML((HERE / file).read_text(encoding="utf-8"))
    if status.get("errors"):
        raise DMNError(f"{file}: {status['errors']}")
    return dmn


def _run(file: str, table: str, data: dict) -> dict:
    status, result = _model(file).decideTables(dict(data), [table])
    if status.get("errors"):
        raise DMNError(f"{file} {table}: {status['errors']}")
    last = result[-1] if isinstance(result, list) else result
    if not isinstance(last, dict) or "Result" not in last:
        raise DMNError(f"{file} {table}: unexpected output {result!r}")
    return last["Result"]


def _hashable(data: dict):
    return tuple(sorted(data.items()))


@lru_cache(maxsize=200000)
def _run_cached(file: str, table: str, frozen) -> dict:
    return _run(file, table, dict(frozen))


def run(file: str, table: str, **data):
    return _run_cached(file, table, _hashable(data))


# ================================================================ validation
_ISO_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_DECIMAL = re.compile(r"^(0|[1-9][0-9]{0,8})(\.[0-9]{1,6})?$")


def _is_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _date(value):
    if isinstance(value, dt.datetime):
        raise _Invalid
    if isinstance(value, dt.date):
        return value
    if not isinstance(value, str) or not _ISO_DATE.match(value):
        raise _Invalid
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise _Invalid from None


def _id(value) -> str:
    if not isinstance(value, str) or len(value) < 1 or "/" in value:
        raise _Invalid
    return value


def _value(spec: S, value):
    if value is None:
        if spec.nullable:
            return None
        raise _Invalid
    k = spec.kind
    if k == "id":
        return _id(value)
    if k == "str":
        if not isinstance(value, str) or len(value) < 1:
            raise _Invalid
        return value
    if k == "bool":
        if not isinstance(value, bool):
            raise _Invalid
        return value
    if k == "date":
        return _date(value)
    if k == "enum":
        if not isinstance(value, str) or value not in spec.values:
            raise _Invalid
        return value
    if k == "int":
        if not _is_int(value) or value < spec.minimum:
            raise _Invalid
        return value
    if k == "dec":
        if not isinstance(value, str) or not _DECIMAL.match(value):
            raise _Invalid
        f = Fraction(value)
        if spec.positive and f <= 0:
            raise _Invalid
        return f
    if k == "idlist":
        if not isinstance(value, list):
            raise _Invalid
        return frozenset(_id(x) for x in value)
    if k == "vlist":
        if not isinstance(value, list) or len(value) < spec.min_items:
            raise _Invalid
        if not all(isinstance(x, str) and x in spec.values for x in value):
            raise _Invalid
        return frozenset(value)
    raise AssertionError(k)


def _list(section: str, raw, named: dict) -> list[dict]:
    if not isinstance(raw, list):
        raise _Invalid
    out = []
    for element in raw:
        if not isinstance(element, dict):
            raise _Invalid
        row = {}
        for field, sub in named.items():
            spec = EXPORT[section][field]
            if spec.kind == "olist":
                row[field] = _list(f"{section}.{field}", element.get(field), sub)
            else:
                row[field] = _value(spec, element.get(field))
        out.append(row)
    key = KEYS.get(section)
    if key in named:
        keys = [r[key] for r in out]
        if len(keys) != len(set(keys)):
            raise _Invalid
    return out


def _fields_named(named: dict, path: str) -> dict | None:
    """Named fields of a (nested) section path, or None if the section is not listed."""
    parts = path.split(".")
    cur = named.get(parts[0])
    for p in parts[1:]:
        if cur is None or p not in cur:
            return None
        cur = cur[p]
    return cur


def _walk(val: dict, path: str):
    """Yield (parent element or None, element) for every element of a (nested) section."""
    parts = path.split(".")
    if parts[0] not in val:
        return
    if len(parts) == 1:
        for e in val[parts[0]]:
            yield None, e
        return
    for parent in val[parts[0]]:
        if parts[1] not in parent:      # nested list not named by the requirement
            return
        for e in parent[parts[1]]:
            yield parent, e


def _order(a, b) -> None:
    if a is not None and b is not None and a > b:
        raise _Invalid


def _only_if(x, cond: bool) -> None:      # "not null only if cond"
    if x is not None and not cond:
        raise _Invalid


def _exactly_when(x, cond: bool) -> None:  # "not null exactly when cond"
    if (x is not None) != cond:
        raise _Invalid


def _cross_checks(named: dict, val: dict, ed) -> None:
    """V6 (compound keys), V10, V12, V13, V15, V16, V17 on the named fields."""
    nf = {path: _fields_named(named, path) for path in EXPORT}

    def has(path, *fields):
        return nf[path] is not None and all(f in nf[path] for f in fields)

    # V12: (event) dates not after evaluation_date
    if ed is not None:
        for path, spec in EXPORT.items():
            if nf[path] is None:
                continue
            for field, s in spec.items():
                if s.event and field in nf[path]:
                    for _, e in _walk(val, path):
                        if e[field] is not None and e[field] > ed:
                            raise _Invalid
    # V13 order and nullity constraints
    st = "items.stages"
    for _, s in _walk(val, st):
        if has(st, "execution_start_date", "execution_end_date"):
            _order(s["execution_start_date"], s["execution_end_date"])
            _only_if(s["execution_end_date"], s["execution_start_date"] is not None)
        if has(st, "execution_end_date", "report_approved_date"):
            _order(s["execution_end_date"], s["report_approved_date"])
            _only_if(s["report_approved_date"], s["execution_end_date"] is not None)
        if has(st, "covers") and s["covers"] not in _CONTIGUOUS:
            raise _Invalid                                                         # V15
    if has(st, "cycle_id", "cycle_type"):
        for item in val["items"]:
            types: dict = {}
            for s in item["stages"]:
                if types.setdefault(s["cycle_id"], s["cycle_type"]) != s["cycle_type"]:
                    raise _Invalid
    if has(st, "cycle_id", "cycle_type", "superseded"):                             # V16
        for item in val["items"]:
            if len({s["cycle_id"] for s in item["stages"]
                    if not s["superseded"] and s["cycle_type"] == "initial"}) > 1:
                raise _Invalid
    if has("items", "pq_required", "pq_with_process_validation") and has(st, "cycle_type", "superseded", "covers"):
        for item in val["items"]:                                                   # V17 (D29)
            if item["pq_required"] and item["pq_with_process_validation"]:
                for s in item["stages"]:
                    if not s["superseded"] and s["cycle_type"] == "initial" and {"oq", "pq"} <= s["covers"]:
                        raise _Invalid
    for _, c in _walk(val, "instruments.calibrations"):
        if has("instruments.calibrations", "calibrated_on", "valid_until"):
            _order(c["calibrated_on"], c["valid_until"])
    for _, d in _walk(val, "deviations"):
        if has("deviations", "stage_id", "object_type"):
            _only_if(d["stage_id"], d["object_type"] == "item")
        if has("deviations", "closed_date", "status"):
            _exactly_when(d["closed_date"], d["status"] == "closed")
    for _, b in _walk(val, "batches"):
        if has("batches", "manufactured_on", "released_on"):
            _order(b["manufactured_on"], b["released_on"])
    for change in val.get("changes", []) if has("changes", "impacts") else []:
        if has("changes.impacts", "object_type", "object_id"):                       # V6 within a change
            pairs = [(i["object_type"], i["object_id"]) for i in change["impacts"]]
            if len(pairs) != len(set(pairs)):
                raise _Invalid
        for i in change["impacts"]:
            if has("changes.impacts", "concurrent_validation_approved_date", "object_type"):
                _only_if(i["concurrent_validation_approved_date"], i["object_type"] == "process")
    for _, p in _walk(val, "products"):
        if has("products", "pde_mg_per_day", "hbel_basis"):
            _exactly_when(p["pde_mg_per_day"], p["hbel_basis"] == "pde")
    for _, e in _walk(val, "cleaning_events"):
        if has("cleaning_events", "clean_hold_ended_by", "clean_hold_minutes"):
            _exactly_when(e["clean_hold_ended_by"], e["clean_hold_minutes"] is not None)
    if has("cleaning_limits", "train_id", "previous_product", "next_product"):      # V6 triple
        triples = [(l["train_id"], l["previous_product"], l["next_product"]) for l in val["cleaning_limits"]]
        if len(triples) != len(set(triples)):
            raise _Invalid
    for _, l in _walk(val, "cleaning_limits"):
        if has("cleaning_limits", "previous_product", "next_product") and l["previous_product"] == l["next_product"]:
            raise _Invalid
    for _, r in _walk(val, "residue_results"):
        if has("residue_results", "rinse_volume_ml", "sample_type"):
            _exactly_when(r["rinse_volume_ml"], r["sample_type"] == "rinse")
        if has("residue_results", "measured", "below_loq"):
            _exactly_when(r["measured"], r["below_loq"] is False)
        if has("residue_results", "loq", "measured", "below_loq") and r["below_loq"] is False:
            _order(r["loq"], r["measured"])
    # V10 references
    for (path, field), target in REFS.items():
        tkey = KEYS[target]
        if has(path, field) and has(target, tkey):
            known = {t[tkey] for t in val[target]}
            for _, e in _walk(val, path):
                v = e[field]
                if not (v <= known if isinstance(v, frozenset) else v in known):
                    raise _Invalid
    for path, field in TYPED_REFS:
        if not has(path, field, "object_type"):
            continue
        for _, e in _walk(val, path):
            target = OBJECT_LISTS[e["object_type"]]
            if has(target, KEYS[target]) and e[field] not in {t[KEYS[target]] for t in val[target]}:
                raise _Invalid
    if has("deviations", "stage_id", "object_type", "object_id") and has(st, "stage_id") and has("items", "item_id"):
        stages = {i["item_id"]: {s["stage_id"] for s in i["stages"]} for i in val["items"]}
        for d in val["deviations"]:
            if d["object_type"] == "item" and d["stage_id"] is not None and \
                    d["stage_id"] not in stages.get(d["object_id"], set()):
                raise _Invalid


_CONTIGUOUS = [frozenset(x) for x in (["iq"], ["oq"], ["pq"], ["iq", "oq"], ["oq", "pq"], ["iq", "oq", "pq"])]


def _validate(req: Req, export, evaluation_date) -> dict:
    if not isinstance(export, dict):
        raise _Invalid
    named = {path: parse_fields(spec) for path, spec in req.inputs.items()}
    val: dict = {}
    for path, fields in named.items():
        if path == ED:
            val[ED] = _date(evaluation_date) if evaluation_date is not None else _raise()
        else:
            val[path] = _list(path, export.get(path), fields)
    _cross_checks(named, val, val.get(ED))
    return val


def _raise():
    raise _Invalid


# ================================================================ company parameters (V8)
@lru_cache(maxsize=None)
def _parameter_spec(name: str) -> tuple[str, int, int]:
    out = run(F_COMMON, "Company parameter ranges", parameter_name=name)
    return out["parameter_kind"], int(out["minimum"]), int(out["maximum"])


def _parameter_status(req: Req, params, needed_keys=()) -> tuple[str, dict]:
    """'invalid' if a parameter is present but invalid; else 'missing' if absent or a needed key lacks."""
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return "invalid", {}
    values, invalid, missing = {}, False, False
    for name in req.params:
        value = params.get(name)
        if value is None:
            missing = True
            continue
        kind, lo, hi = _parameter_spec(name)
        if kind == "integer":
            if not _is_int(value) or not lo <= value <= hi:
                invalid = True
            values[name] = value
            continue
        if not isinstance(value, dict):
            invalid = True
            continue
        mapping = {}
        for key, v in value.items():
            if not isinstance(key, str) or len(key) < 1:
                invalid = True
            elif v is None:
                continue                      # a key with value null counts as lacking (V8)
            elif not _is_int(v) or not lo <= v <= hi:
                invalid = True
            else:
                mapping[key] = v
        if any(k not in mapping for k in needed_keys):
            missing = True
        values[name] = mapping
    return ("invalid" if invalid else "missing" if missing else "valid"), values


def _e3(req: Req, params, needed_keys=()):
    status, values = _parameter_status(req, params, needed_keys)
    return run(F_COMMON, "Company parameter check (E3)", parameter_status=status)["status"], values


# ================================================================ helpers
FINDINGS = "findings"


def _gate(file: str, rid: str, count: int) -> str:
    return run(file, f"{rid} scope", element_count=count)["status"]


def _cmp(a: Fraction, b: Fraction) -> str:
    return "less" if a < b else "equal" if a == b else "greater"


def _rank_pair(a, b):
    """Two unbounded export integers: replaced by their rank when either exceeds 2**53 (order kept exactly)."""
    if all(x is None or x <= EXACT_INT_LIMIT for x in (a, b)):
        return a, b
    rank = {x: i + 1 for i, x in enumerate(sorted({x for x in (a, b) if x is not None}))}
    return rank.get(a), rank.get(b)


def _add_days(base: dt.date, days: int):
    try:
        return base + dt.timedelta(days=days)
    except OverflowError:
        return None


# ---------------------------------------------------------------- derived terms (a15_derived.dmn)
@lru_cache(maxsize=None)
def _level_order(level: str) -> int:
    return int(run(F_DER, "Qualification level order", level=level)["level_order"])


def _lowest(covers) -> int:
    return min(_level_order(x) for x in covers)


def _levels(item: dict) -> tuple[str, str, bool]:
    out = run(F_DER, "Qualification levels of an item", item_pq_required=item["pq_required"],
              item_pq_with_process_validation=item["pq_with_process_validation"])
    return out["final_level"], out["pv_level"], out["pq_with_process_validation_applies"]


def _in_gmp_use(gmp_use_since, ed) -> bool:
    return run(F_DER, "In GMP use", item_gmp_use_since=gmp_use_since, evaluation_date=ed)["in_gmp_use"]


def _implemented(implementation_date, ed) -> bool:
    return run(F_DER, "Implemented", change_implementation_date=implementation_date,
               evaluation_date=ed)["implemented"]


def _release_date(stage: dict):
    return run(F_DER, "Release date of a stage", stage_report_approved_date=stage["report_approved_date"],
               stage_conditional_release_date=stage["conditional_release_date"])["release_date"]


def _qualified_on(item: dict, d, level: str) -> bool:
    target = _level_order(level)
    initial = [s for s in item["stages"] if run(F_DER, "Initial cycle stage", stage_superseded=s["superseded"],
                                                    stage_cycle_type=s["cycle_type"])["in_initial_cycle"]]
    missing = sum(bool(run(F_DER, "Qualified on: level", level_order=_level_order(k), target_level_order=target,
                           covering_stage_count=sum(k in s["covers"] for s in initial))["missing"])
                  for k in VOCAB["qualification_levels"])
    blocking = sum(bool(run(F_DER, "Qualified on: stage", stage_lowest_level_order=_lowest(s["covers"]),
                            target_level_order=target, stage_report_approved_date=s["report_approved_date"],
                            check_date=d)["blocks"]) for s in initial)
    return run(F_DER, "Qualified on: result", missing_level_count=missing,
               blocking_stage_count=blocking)["qualified"]


def _first_commercial_release(item: dict, processes: list, batches: list):
    by_process = {p["process_id"]: p for p in processes}
    dates = []
    for b in batches:
        p = by_process.get(b["process_id"])
        if p is None or item["item_id"] not in p["item_ids"]:
            continue
        if run(F_DER, "First commercial release: batch", batch_released_on=b["released_on"],
               batch_manufactured_on=b["manufactured_on"], item_gmp_use_since=item["gmp_use_since"],
               batch_ppq_batch=b["ppq_batch"],
               process_concurrent_validation_approved_date=p["concurrent_validation_approved_date"],
               process_validation_report_approved_date=p["validation_report_approved_date"]
               )["counts_as_first_commercial_release"]:
            dates.append(b["released_on"])
    return min(dates) if dates else None


# ================================================================ handlers: (val, params) -> (status, findings, extra)
def _scoped(file, rid, rows, table):
    """rows: [(finding text, facts)] -> run per-element table with in_scope/is_finding, then the scope gate."""
    count, found = 0, []
    for text, facts in rows:
        out = run(file, table, **facts)
        count += bool(out["in_scope"])
        if out["is_finding"]:
            found.append((text, out.get("finding_label")))
    status = _gate(file, rid, count)
    return status, (found if status == FINDINGS else [])


def h_qs01(val, params):
    rid, ed = "A15-QS-01", val[ED]
    S_, found = [], []
    for item in val["items"]:
        for s in item["stages"]:
            if run(F_QS, f"{rid} stage in scope", stage_superseded=s["superseded"],
                   stage_execution_start_date=s["execution_start_date"])["in_scope"]:
                S_.append((item, s))
    status = _gate(F_QS, rid, len(S_))
    if status != FINDINGS:
        return status, [], None
    for item, s in S_:
        lowest = _lowest(s["covers"])
        finding = False
        for k in VOCAB["qualification_levels"]:
            in_p = unreleased = 0
            for t in item["stages"]:
                if t is s:
                    continue
                out = run(F_QS, f"{rid} preceding stage", preceding_same_cycle=t["cycle_id"] == s["cycle_id"],
                          preceding_superseded=t["superseded"], preceding_covers_level=k in t["covers"],
                          preceding_release_date=_release_date(t),
                          stage_execution_start_date=s["execution_start_date"])
                in_p += bool(out["in_p"])
                unreleased += bool(out["not_released"])
            if run(F_QS, f"{rid} lower level", level_order=_level_order(k), stage_lowest_level_order=lowest,
                   stage_cycle_type=s["cycle_type"], preceding_stage_count=in_p,
                   unreleased_preceding_count=unreleased)["is_finding"]:
                finding = True
        if finding:
            found.append((f"{item['item_id']}/{s['stage_id']}", None))
    return FINDINGS, found, None


def h_qs02(val, params):
    rows = [(f"{i['item_id']}/{s['stage_id']}", dict(stage_execution_start_date=s["execution_start_date"],
                                                      stage_protocol_approved_date=s["protocol_approved_date"]))
            for i in val["items"] for s in i["stages"]]
    return (*_scoped(F_QS, "A15-QS-02", rows, "A15-QS-02 per stage"), None)


def h_qs03(val, params):
    stages = {i["item_id"]: {s["stage_id"]: s for s in i["stages"]} for i in val["items"]}
    rows = []
    for d in val["deviations"]:
        stage = None
        if d["object_type"] == "item" and d["stage_id"] is not None:
            stage = stages[d["object_id"]][d["stage_id"]]
        rows.append((f"{d['object_id']}/{d['stage_id']}/{d['deviation_id']}", dict(
            deviation_object_type=d["object_type"], deviation_has_stage=d["stage_id"] is not None,
            stage_report_approved_date=stage["report_approved_date"] if stage else None,
            deviation_status=d["status"], deviation_closed_date=d["closed_date"],
            deviation_classification=d["classification"], deviation_justified_in_report=d["justified_in_report"])))
    return (*_scoped(F_QS, "A15-QS-03", rows, "A15-QS-03 per deviation"), None)


def h_qs04(val, params):
    ed, rows = val[ED], []
    for i in val["items"]:
        use = _in_gmp_use(i["gmp_use_since"], ed)
        facts = dict(item_in_gmp_use=use, item_qualified_at_gmp_use=None, item_pq_with_process_validation_applies=None,
                     item_first_commercial_release=None, item_qualified_at_first_commercial_release=None)
        if use:
            final, pv, applies = _levels(i)
            fcr = _first_commercial_release(i, val["processes"], val["batches"])
            facts.update(item_qualified_at_gmp_use=_qualified_on(i, i["gmp_use_since"], pv),
                         item_pq_with_process_validation_applies=applies, item_first_commercial_release=fcr,
                         item_qualified_at_first_commercial_release=_qualified_on(i, fcr, final) if fcr else None)
        rows.append((i["item_id"], facts))
    return (*_scoped(F_QS, "A15-QS-04", rows, "A15-QS-04 per item"), None)


def h_qs05(val, params):
    rid, ed = "A15-QS-05", val[ED]
    use = {i["item_id"]: _in_gmp_use(i["gmp_use_since"], ed) for i in val["items"]}
    count = sum(bool(run(F_QS, f"{rid} per item", item_in_gmp_use=u)["in_scope"]) for u in use.values())
    status = _gate(F_QS, rid, count)
    if status != FINDINGS:
        return status, [], None
    found = []
    for d in val["deviations"]:
        if run(F_QS, f"{rid} per deviation", deviation_object_type=d["object_type"],
               object_in_gmp_use=use.get(d["object_id"]) if d["object_type"] == "item" else None,
               deviation_classification=d["classification"], deviation_status=d["status"])["is_finding"]:
            found.append((f"{d['object_id']}/{d['deviation_id']}", None))
    return FINDINGS, found, None


def h_qs06(val, params):
    rid = "A15-QS-06"
    instruments = {x["instrument_id"]: x["calibrations"] for x in val["instruments"]}
    pairs = []
    for i in val["items"]:
        for s in i["stages"]:
            if run(F_QS, f"{rid} stage in scope", stage_execution_start_date=s["execution_start_date"],
                   stage_execution_end_date=s["execution_end_date"])["in_scope"]:
                pairs += [(i, s, inst) for inst in sorted(s["instrument_ids"])]
    status = _gate(F_QS, rid, len(pairs))
    if status != FINDINGS:
        return status, [], None
    found = []
    for i, s, inst in pairs:
        start, end, cals = s["execution_start_date"], s["execution_end_date"], instruments[inst]
        covering = sum(bool(run(F_QS, f"{rid} calibration covers", calibration_as_left_result=c["as_left_result"],
                                calibration_calibrated_on=c["calibrated_on"], calibration_valid_until=c["valid_until"],
                                stage_execution_start_date=start, stage_execution_end_date=end)["covers"])
                       for c in cals)
        after = [c["calibrated_on"] for c in cals
                 if run(F_QS, f"{rid} calibration after end", calibration_calibrated_on=c["calibrated_on"],
                        stage_execution_end_date=end)["after_end"]]
        first_after = min(after) if after else None
        doubting = sum(bool(run(F_QS, f"{rid} calibration in doubt", calibration_calibrated_on=c["calibrated_on"],
                                stage_execution_start_date=start, first_calibration_after_end=first_after,
                                calibration_as_found_result=c["as_found_result"],
                                calibration_impact_assessed=c["impact_assessed"])["puts_in_doubt"]) for c in cals)
        if run(F_QS, f"{rid} per pair", covering_calibration_count=covering,
               doubting_calibration_count=doubting)["is_finding"]:
            found.append((f"{i['item_id']}/{s['stage_id']}/{inst}", None))
    return FINDINGS, found, None


def h_rq01(val, params):
    rid, ed = "A15-RQ-01", val[ED]
    objects = [(i["item_id"], f"{rid} per item",
                dict(item_in_gmp_use=_in_gmp_use(i["gmp_use_since"], ed),
                     item_last_requalification_date=i["last_requalification_date"],
                     item_gmp_use_since=i["gmp_use_since"]), i) for i in val["items"]]
    return _interval_ed(rid, F_RQ, objects, params, REQS[rid], ed,
                        lambda scope: sorted({o["item_class"] for _, _, o in scope}),
                        lambda values, o: values["requalification_interval_days_by_class"][o["item_class"]])


def h_ov02(val, params):
    rid, ed = "A15-OV-02", val[ED]
    objects = [(p["process_id"], f"{rid} per process",
                dict(process_commercial_since=p["commercial_since"],
                     process_last_cpv_review_date=p["last_cpv_review_date"], evaluation_date=ed), p)
               for p in val["processes"]]
    return _interval_ed(rid, F_PV, objects, params, REQS[rid], ed, lambda scope: (),
                        lambda values, o: values["cpv_review_interval_days"])


def _interval_ed(rid, file, objects, params, req, ed, needed_keys, interval_of):
    in_scope = []
    for oid, table, facts, obj in objects:
        out = run(file, table, **facts)
        if out["in_scope"]:
            in_scope.append((oid, out["base_date"], obj))
    status = _gate(file, rid, len(in_scope))
    if status != FINDINGS:
        return status, [], None
    status, values = _e3(req, params, needed_keys(in_scope))
    if status != FINDINGS:
        return status, [], None
    found, due_dates = [], []
    for oid, base, obj in in_scope:
        due = _add_days(base, interval_of(values, obj))
        out = run(file, f"{rid} due date", due_date_in_range=due is not None, evaluation_date=ed,
                  computed_due_date=due)
        if out["status"] != FINDINGS:
            return out["status"], [], None
        if out["is_finding"]:
            found.append((oid, None))
        due_dates.append({"id": oid, "due_date": due.isoformat()})
    return FINDINGS, found, sorted(due_dates, key=lambda x: x["id"])


def h_pv01(val, params):
    procs = {p["process_id"]: p for p in val["processes"]}
    rows = [(b["batch_id"], dict(
        batch_released_on=b["released_on"],
        process_validation_report_approved_date=procs[b["process_id"]]["validation_report_approved_date"],
        batch_ppq_batch=b["ppq_batch"],
        process_concurrent_validation_approved_date=procs[b["process_id"]]["concurrent_validation_approved_date"],
        batch_manufactured_on=b["manufactured_on"])) for b in val["batches"]]
    return (*_scoped(F_PV, "A15-PV-01", rows, "A15-PV-01 per batch"), None)


def h_pv02(val, params):
    rid = "A15-PV-02"
    items = {i["item_id"]: i for i in val["items"]}
    P = [p for p in val["processes"] if run(F_PV, f"{rid} per process",
                                            process_validation_start_date=p["validation_start_date"])["in_scope"]]
    status = _gate(F_PV, rid, len(P))
    if status != FINDINGS:
        return status, [], None
    found = []
    for p in P:
        for iid in sorted(p["item_ids"]):
            item = items[iid]
            q = _qualified_on(item, p["validation_start_date"], _levels(item)[1])
            if run(F_PV, f"{rid} per item of a process", item_qualified_at_validation_start=q)["is_finding"]:
                found.append((f"{p['process_id']}/{iid}", None))
    return FINDINGS, found, None


def h_pv03(val, params):
    rows = [(p["process_id"], dict(process_validation_start_date=p["validation_start_date"],
                                   process_validation_protocol_approved_date=p["validation_protocol_approved_date"]))
            for p in val["processes"]]
    return (*_scoped(F_PV, "A15-PV-03", rows, "A15-PV-03 per process"), None)


def h_ov01(val, params):
    rows = [(p["process_id"], dict(process_commercial_since=p["commercial_since"],
                                   process_cpv_plan_approved_date=p["cpv_plan_approved_date"],
                                   evaluation_date=val[ED])) for p in val["processes"]]
    return (*_scoped(F_PV, "A15-OV-01", rows, "A15-OV-01 per process"), None)


def h_cl01(val, params):
    procs = {p["procedure_id"]: p for p in val["cleaning_procedures"]}
    rows = []
    for e in val["cleaning_events"]:
        p = procs[e["procedure_id"]]
        rows.append((e["event_id"], dict(
            event_validation_run=e["validation_run"],
            procedure_validation_report_approved_date=p["validation_report_approved_date"],
            event_previous_product_validated=e["previous_product"] in p["validated_products"],
            event_item_validated=e["item_id"] in p["validated_item_ids"],
            event_cleaning_verified=e["cleaning_verified"], event_cleaned_on=e["cleaned_on"])))
    return (*_scoped(F_CL, "A15-CL-01", rows, "A15-CL-01 per event"), None)


def h_hold(rid, maxfield, field, maxvar, var, extra=None):
    def handler(val, params):
        procs = {p["procedure_id"]: p for p in val["cleaning_procedures"]}
        rows = []
        for e in val["cleaning_events"]:
            mx, x = _rank_pair(procs[e["procedure_id"]][maxfield], e[field])
            facts = {"event_validation_run": e["validation_run"], maxvar: mx, var: x}
            if extra:
                facts["event_clean_hold_ended_by"] = e["clean_hold_ended_by"]
            rows.append((e["event_id"], facts))
        return (*_scoped(F_CL, rid, rows, f"{rid} per event"), None)
    return handler


def h_cl05(val, params):
    rid = "A15-CL-05"
    V = [p for p in val["cleaning_procedures"] if run(F_CL, f"{rid} per procedure",
         procedure_validation_report_approved_date=p["validation_report_approved_date"])["in_scope"]]
    status = _gate(F_CL, rid, len(V))
    if status != FINDINGS:
        return status, [], None
    status, values = _e3(REQS[rid], params)
    if status != FINDINGS:
        return status, [], None
    found = [(p["procedure_id"], None) for p in V
             if run(F_CL, f"{rid} runs", procedure_validation_runs_passed=min(p["validation_runs_passed"],
                                                                              EXACT_INT_LIMIT),
                    min_cleaning_validation_runs=values["min_cleaning_validation_runs"])["is_finding"]]
    return FINDINGS, found, None


def h_cl06(val, params):
    rid = "A15-CL-06"
    status = _gate(F_CL, rid, len(val["residue_results"]))
    if status != FINDINGS:
        return status, [], None
    status, values = _e3(REQS[rid], params)
    if status != FINDINGS:
        return status, [], None
    minimum = Fraction(values["min_recovery_percent"])
    found = [(r["result_id"], None) for r in val["residue_results"]
             if run(F_CL, f"{rid} per result", result_recovery_compared_with_minimum=_cmp(r["recovery_percent"],
                                                                                         minimum))["is_finding"]]
    return FINDINGS, found, None


# ---------------------------------------------------------------- cleaning limit module (exact arithmetic)
@lru_cache(maxsize=None)
def _factor(name: str) -> int:
    value = run(F_CM, "CM-1 unit conversions", conversion_name=name)["conversion_factor"]
    assert float(value).is_integer()
    return int(value)


@lru_cache(maxsize=None)
def _rounding(purpose: str) -> tuple[str, int]:
    out = run(F_CM, "CM-1 rounding", rounding_purpose=purpose)
    return out["rounding_method"], int(out["significant_figures"])


def round_sf(v: Fraction, method: str, sf: int) -> Fraction:
    """R2 (round_down) / R5 (round_up) to sf significant figures, exact."""
    if v == 0:
        return Fraction(0)
    assert v > 0
    e = 0
    while Fraction(10) ** (e + 1) <= v:
        e += 1
    while Fraction(10) ** e > v:
        e -= 1
    step = Fraction(10) ** (e - sf + 1)
    n = v / step
    n = math.floor(n) if method == "round_down" else math.ceil(n)
    return n * step


def decimal_string(v: Fraction) -> str:
    """R3: plain notation, no exponent, no trailing zeros, no trailing point."""
    if v.denominator == 1:
        return str(v.numerator)
    k = 0
    while (v * 10 ** k).denominator != 1:
        k += 1
        if k > 400:
            raise AssertionError("not a terminating decimal")
    digits = str((v * 10 ** k).numerator).rjust(k + 1, "0")
    out = digits[:-k] + "." + digits[-k:]
    return out.rstrip("0").rstrip(".")


def _rd(v: Fraction, purpose: str) -> Fraction:
    return round_sf(v, *_rounding(purpose))


def _maco(prev: dict, nxt: dict) -> Fraction:
    """F1 (exact)."""
    return prev["pde_mg_per_day"] * nxt["min_batch_size_kg"] * _factor("mg_per_kg") / nxt["max_daily_dose_mg"]


def _f2(maco: Fraction, area: Fraction) -> Fraction:
    return _rd(maco * _factor("ug_per_mg") / area, "reported_limits")


def h_cm01(val, params):
    rid = "A15-CM-01"
    prods = {p["product_id"]: p for p in val["products"]}
    status = _gate(F_CM, rid, len(val["cleaning_limits"]))
    if status != FINDINGS:
        return status, [], []
    found, calculated = [], []
    for lim in val["cleaning_limits"]:
        prev, nxt, rec = prods[lim["previous_product"]], prods[lim["next_product"]], lim["recorded_limit_ug_per_cm2"]
        maco = limit = None
        if prev["pde_mg_per_day"] is not None:
            maco = _maco(prev, nxt)
            limit = _f2(maco, lim["shared_surface_area_cm2"])
        out = run(F_CM, f"{rid} per limit", previous_hbel_basis=prev["hbel_basis"],
                  limit_recorded_limit_present=rec is not None,
                  recorded_compared_with_calculated=_cmp(rec, limit) if rec is not None and limit is not None else None)
        if out["calculated"]:
            calculated.append({"limit_id": lim["limit_id"], "maco_mg": decimal_string(_rd(maco, "reported_limits")),
                               "limit_ug_per_cm2": decimal_string(limit)})
        if out["is_finding"]:
            found.append((lim["limit_id"], None))
    return FINDINGS, found, sorted(calculated, key=lambda x: x["limit_id"])


def h_cm02(val, params):
    rid = "A15-CM-02"
    prods = {p["product_id"]: p for p in val["products"]}
    limits = {l["limit_id"]: l for l in val["cleaning_limits"]}
    for r in val["residue_results"]:                                   # step 1
        status = run(F_CM, f"{rid} sampled area", sampled_area_compared_with_shared_area=_cmp(
            r["sampled_area_cm2"], limits[r["limit_id"]]["shared_surface_area_cm2"]))["status"]
        if status != FINDINGS:
            return status, [], []
    status = _gate(F_CM, rid, len(val["residue_results"]))           # step 2 (no parameters) and step 3
    if status != FINDINGS:
        return status, [], []
    pct = Fraction(_factor("percent"))
    found, evaluated = [], []
    for r in val["residue_results"]:
        lim = limits[r["limit_id"]]
        prev, nxt, rec = prods[lim["previous_product"]], prods[lim["next_product"]], lim["recorded_limit_ug_per_cm2"]
        calc = _f2(_maco(prev, nxt), lim["shared_surface_area_cm2"]) if prev["pde_mg_per_day"] is not None else None
        f3 = run(F_CM, f"{rid} applied limit (F3)", previous_hbel_basis=prev["hbel_basis"],
                 limit_recorded_limit_present=rec is not None,
                 calculated_compared_with_recorded=_cmp(calc, rec) if calc is not None and rec is not None else None)
        facts = dict(result_has_applied_limit=f3["has_applied_limit"], result_below_loq=r["below_loq"],
                     corrected_loq_compared_with_sample_limit=None, corrected_compared_with_sample_limit=None)
        if f3["has_applied_limit"]:
            applied = calc if f3["limit_source"] == "calculated" else rec
            formula = run(F_CM, f"{rid} sample limit formula", result_sample_type=r["sample_type"])["formula"]
            if formula == "F4":
                sample_limit = _rd(applied * r["sampled_area_cm2"], "reported_limits")
            elif formula == "F5":
                sample_limit = _rd(applied * r["sampled_area_cm2"] / r["rinse_volume_ml"], "reported_limits")
            else:
                raise DMNError(f"unknown formula {formula!r}")
            basis = run(F_CM, f"{rid} corrected value basis", result_below_loq=r["below_loq"])["value_basis"]
            divisor = min(r["recovery_percent"], pct)
            corrected = r[basis] * pct / divisor                                # F6
            corrected_loq = r["loq"] * pct / divisor                            # F7
            facts.update(corrected_loq_compared_with_sample_limit=_cmp(corrected_loq, sample_limit),
                         corrected_compared_with_sample_limit=_cmp(corrected, sample_limit))
            evaluated.append({"result_id": r["result_id"], "sample_limit": decimal_string(sample_limit),
                              "corrected": decimal_string(_rd(corrected, "corrected_results_display")),
                              "limit_source": f3["limit_source"]})
        out = run(F_CM, f"{rid} per result", **facts)
        suffixes = out["finding_suffix"]
        suffixes = suffixes if isinstance(suffixes, list) else [suffixes]
        found += [(f"{r['result_id']}/{s}", None) for s in suffixes if s is not None]
    return FINDINGS, found, sorted(evaluated, key=lambda x: x["result_id"])


def h_cm03(val, params):
    rid = "A15-CM-03"
    existing = {(l["train_id"], l["previous_product"], l["next_product"]) for l in val["cleaning_limits"]}
    X = [(t["train_id"], a, b) for t in val["equipment_trains"] for a in sorted(t["products"])
         for b in sorted(t["products"]) if a != b]
    status = _gate(F_CM, rid, len(X))
    if status != FINDINGS:
        return status, [], None
    found = [("/".join(x), None) for x in X if run(F_CM, f"{rid} per pair", limit_exists=x in existing)["is_finding"]]
    return FINDINGS, found, None


# ---------------------------------------------------------------- change control
def h_cc01(val, params):
    rid, ed, rows = "A15-CC-01", val[ED], []
    for c in val["changes"]:
        unconcluded = sum(not run(F_CC, f"{rid} impact concluded",
                                  impact_revalidation_required=i["revalidation_required"])["concluded"]
                          for i in c["impacts"])
        rows.append((c["change_id"], dict(change_implemented=_implemented(c["implementation_date"], ed),
                                          change_assessment_date=c["assessment_date"],
                                          change_implementation_date=c["implementation_date"],
                                          unconcluded_impact_count=unconcluded)))
    return (*_scoped(F_CC, rid, rows, f"{rid} per change"), None)


def h_cc02(val, params):
    rid, ed = "A15-CC-02", val[ED]
    rows = [(c["change_id"], dict(change_implemented=_implemented(c["implementation_date"], ed),
                                  change_change_approval_date=c["change_approval_date"],
                                  change_implementation_date=c["implementation_date"])) for c in val["changes"]]
    return (*_scoped(F_CC, rid, rows, f"{rid} per change"), None)


def h_cc03(val, params):
    rid, ed, rows = "A15-CC-03", val[ED], []
    for c in val["changes"]:
        impl = _implemented(c["implementation_date"], ed)
        for i in c["impacts"]:
            for b in val["batches"]:
                if b["process_id"] != i["object_id"]:
                    continue
                rows.append((f"{c['change_id']}/{b['batch_id']}", dict(
                    change_implemented=impl, impact_object_type=i["object_type"],
                    impact_revalidation_required=i["revalidation_required"], batch_manufactured_on=b["manufactured_on"],
                    change_implementation_date=c["implementation_date"], batch_released_on=b["released_on"],
                    impact_revalidation_approved_date=i["revalidation_approved_date"], batch_ppq_batch=b["ppq_batch"],
                    impact_concurrent_validation_approved_date=i["concurrent_validation_approved_date"])))
    return (*_scoped(F_CC, rid, rows, f"{rid} per batch after change"), None)


def h_cc04(val, params):
    rid, ed, rows = "A15-CC-04", val[ED], []
    for c in val["changes"]:
        impl = _implemented(c["implementation_date"], ed)
        for i in c["impacts"]:
            for e in val["cleaning_events"]:
                if e["procedure_id"] != i["object_id"]:
                    continue
                rows.append((f"{c['change_id']}/{e['event_id']}", dict(
                    change_implemented=impl, impact_object_type=i["object_type"],
                    impact_revalidation_required=i["revalidation_required"], event_validation_run=e["validation_run"],
                    event_cleaned_on=e["cleaned_on"], change_implementation_date=c["implementation_date"],
                    event_cleaning_verified=e["cleaning_verified"],
                    impact_revalidation_approved_date=i["revalidation_approved_date"])))
    return (*_scoped(F_CC, rid, rows, f"{rid} per cleaning after change"), None)


def h_cc08(val, params):
    rid, ed = "A15-CC-08", val[ED]
    items = {i["item_id"]: i for i in val["items"]}
    procs = {p["process_id"]: p for p in val["processes"]}
    X = []
    for c in val["changes"]:
        impl = _implemented(c["implementation_date"], ed)
        for i in c["impacts"]:
            for b in val["batches"]:
                if i["object_id"] not in procs[b["process_id"]]["item_ids"]:
                    continue
                if run(F_CC, f"{rid} element", change_implemented=impl, impact_object_type=i["object_type"],
                       impact_revalidation_required=i["revalidation_required"], batch_manufactured_on=b["manufactured_on"],
                       change_implementation_date=c["implementation_date"])["in_scope"]:
                    X.append((c, i, b))
    status = _gate(F_CC, rid, len(X))
    if status != FINDINGS:
        return status, [], None
    found = []
    for c, i, b in X:
        accepted = any(run(F_CC, f"{rid} concurrent decision of the change", impact_object_type=j["object_type"],
                           impact_concurrent_validation_approved_date=j["concurrent_validation_approved_date"],
                           batch_manufactured_on=b["manufactured_on"])["accepted"]
                       for j in c["impacts"] if j["object_id"] == b["process_id"])
        anchor = run(F_CC, f"{rid} anchor", item_pq_with_process_validation_applies=_levels(items[i["object_id"]])[2],
                     batch_ppq_batch=b["ppq_batch"], batch_released_on=b["released_on"],
                     concurrent_decision_accepted=accepted, batch_manufactured_on=b["manufactured_on"])
        if anchor["skipped"]:
            continue
        if run(F_CC, f"{rid} requalification approved",
               impact_revalidation_approved_date=i["revalidation_approved_date"],
               anchor_date=anchor["anchor_date"])["is_finding"]:
            found.append((f"{c['change_id']}/{i['object_id']}/{b['batch_id']}", None))
    return FINDINGS, found, None


def h_cc09(val, params):
    rid, ed = "A15-CC-09", val[ED]
    rows = [(c["change_id"], dict(change_implemented=_implemented(c["implementation_date"], ed),
                                  change_procedure_change=c["procedure_change"],
                                  change_quality_unit_approval_date=c["quality_unit_approval_date"],
                                  change_implementation_date=c["implementation_date"])) for c in val["changes"]]
    return (*_scoped(F_CC, rid, rows, f"{rid} per change"), None)


HANDLERS = {
    "A15-QS-01": h_qs01, "A15-QS-02": h_qs02, "A15-QS-03": h_qs03, "A15-QS-04": h_qs04, "A15-QS-05": h_qs05,
    "A15-QS-06": h_qs06, "A15-RQ-01": h_rq01, "A15-PV-01": h_pv01, "A15-PV-02": h_pv02, "A15-PV-03": h_pv03,
    "A15-OV-01": h_ov01, "A15-OV-02": h_ov02, "A15-CL-01": h_cl01,
    "A15-CL-02": h_hold("A15-CL-02", "validated_max_dirty_hold_minutes", "dirty_hold_minutes",
                        "procedure_validated_max_dirty_hold_minutes", "event_dirty_hold_minutes"),
    "A15-CL-03": h_hold("A15-CL-03", "validated_max_clean_hold_minutes", "clean_hold_minutes",
                        "procedure_validated_max_clean_hold_minutes", "event_clean_hold_minutes", extra=True),
    "A15-CL-04": h_hold("A15-CL-04", "validated_max_campaign_batches", "campaign_batches",
                        "procedure_validated_max_campaign_batches", "event_campaign_batches"),
    "A15-CL-05": h_cl05, "A15-CL-06": h_cl06, "A15-CM-01": h_cm01, "A15-CM-02": h_cm02, "A15-CM-03": h_cm03,
    "A15-CC-01": h_cc01, "A15-CC-02": h_cc02, "A15-CC-03": h_cc03, "A15-CC-04": h_cc04, "A15-CC-08": h_cc08,
    "A15-CC-09": h_cc09,
}


# ================================================================ severity and result
@lru_cache(maxsize=None)
def _target(rid: str, label) -> str:
    severity = run(F_COMMON, "Severity per requirement", requirement_id=rid)["severity"]
    return run(F_COMMON, "Finding routing (S1-S3)", severity=severity, finding_label=label)["findings_list"]


def _result(req: Req, outcome: str, mandatory=(), recommendation=(), extra=None) -> dict:
    out = {"outcome": outcome, "findings_mandatory": sorted(set(mandatory)),
           "findings_recommendation": sorted(set(recommendation))}
    if req.extra:
        out[req.extra] = list(extra or []) if outcome in EXTRA_OUTCOMES[req.extra] else []
    return out


def _evaluate(rid: str, req: Req, export, evaluation_date, company_parameters) -> dict:
    val = _validate(req, export, evaluation_date)                     # E2
    status, findings, extra = HANDLERS[rid](val, company_parameters)  # E3 inside the handlers, at the rule's step
    if status != FINDINGS:
        return _result(req, status)
    mandatory, recommendation = [], []
    for text, label in findings:
        (mandatory if _target(rid, label) == "findings_mandatory" else recommendation).append(text)
    outcome = run(F_COMMON, "Outcome from findings (S1-S3)", mandatory_finding_count=len(set(mandatory)),
                  recommendation_finding_count=len(set(recommendation)))["outcome"]
    return _result(req, outcome, mandatory, recommendation, extra)


def evaluate(requirement_id: str, export, evaluation_date=None, company_parameters=None) -> dict:
    """Evaluate one executable requirement of register/annex15.yaml with the DMN rules."""
    rid = DECISION_TO_ID.get(requirement_id, requirement_id) if isinstance(requirement_id, str) else None
    if rid not in REQS:
        raise ValueError(f"unknown or non-executable requirement: {requirement_id!r}")
    req = REQS[rid]
    try:
        return _evaluate(rid, req, export, evaluation_date, company_parameters)
    except _Invalid:
        return _result(req, "invalid_input")
