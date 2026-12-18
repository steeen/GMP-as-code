"""Independent reference implementation of branch 3: EU GMP Annex 15 (2015), 21 CFR 211.63-211.68 and
211.100(a), FDA process validation (2011) and EMA HBEL (2014), checked against a validation status export.

Sole specification: register/annex15.yaml (v0.4.2), with names from docs/glossary.md; the export
shape follows tests/fixtures/annex15/schema.yaml (node N3). Vocabularies and the ranges of the company
parameters are read from the register at load time; unit conversions, significant figures and the
decimal format (V11) are read from source/annex15_tables.yaml. This code contains no limit values;
company limits are supplied by the caller (company_parameters) and have no default.

Interface:
    evaluate(requirement_id, export, evaluation_date, company_parameters) -> dict

The result always contains "outcome", "findings_mandatory" and "findings_recommendation".
Interval requirements (A15-RQ-01, A15-OV-02) also contain "due_dates", A15-CM-01 "calculated_limits"
and A15-CM-02 "evaluated_results" (the empty list on every outcome where the register says so).
Invalid input never raises; it returns outcome "invalid_input".

Each rule function follows the numbered rule steps of its requirement literally; every step carries a
comment "# <n>." with its register step number. Each rule docstring carries the requirement id, the source
paragraph ids with the text, obligation strength and verification status of source/annex15_extract.md, and the
decisions, interpretations and company methods that shaped the rule (project principle: the regulatory
prose stays next to the code).
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

import yaml

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
_REGISTER_PATH = _ROOT / "register" / "annex15.yaml"
_TABLES_PATH = _ROOT / "source" / "annex15_tables.yaml"

COMPLIANT = "compliant"
NON_COMPLIANT = "non_compliant"
RECOMMENDATION_NOT_MET = "recommendation_not_met"
NOT_APPLICABLE = "not_applicable"
PARAMETER_MISSING = "parameter_missing"
INVALID = "invalid_input"

MANDATORY = "mandatory"
RECOMMENDATION = "recommendation"
MIXED = "mixed"


# --------------------------------------------------------------------------
# Register and table data
# --------------------------------------------------------------------------

def _load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


REGISTER = _load_yaml(_REGISTER_PATH)
TABLES = _load_yaml(_TABLES_PATH)
_CONV = REGISTER["conventions"]

VOCAB = {name: tuple(values) for name, values in _CONV["vocabularies"].items()}
# derived.level: iq = 1, oq = 2, pq = 3 (order of vocabularies.qualification_levels)
LEVEL = {lv: i + 1 for i, lv in enumerate(VOCAB["qualification_levels"])}
_IQ, _OQ, _PQ = VOCAB["qualification_levels"]


def _param_type(text: str) -> tuple:
    """company_parameters type: 'integer a..b' or 'mapping of non-empty string to integer a..b'."""
    m = re.fullmatch(r"(mapping of non-empty string to )?integer (\d+)\.\.(\d+)", text.strip())
    if not m:  # pragma: no cover - register format guard
        raise ValueError(f"unexpected parameter type: {text!r}")
    return ("mapping" if m.group(1) else "integer", int(m.group(2)), int(m.group(3)))


PARAM_TYPES = {name: _param_type(spec["type"]) for name, spec in _CONV["company_parameters"].items()}

_UNITS = TABLES["unit_conversions"]
MG_PER_KG = Fraction(_UNITS["mg_per_kg"])
UG_PER_MG = Fraction(_UNITS["ug_per_mg"])
PERCENT = Fraction(_UNITS["percent"])
_SIG_DOWN = TABLES["rounding"]["reported_limits"]["significant_figures"]
_SIG_UP = TABLES["rounding"]["corrected_results_display"]["significant_figures"]
_DEC = TABLES["input_decimals"]
# V11: ^(0|[1-9][0-9]{0,8})(\.[0-9]{1,6})?$
_DECIMAL_RE = re.compile(r"(0|[1-9][0-9]{0,%d})(\.[0-9]{1,%d})?"
                         % (_DEC["max_integer_digits"] - 1, _DEC["max_fraction_digits"]))
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


# --------------------------------------------------------------------------
# Internal control flow
# --------------------------------------------------------------------------

class _Invalid(Exception):
    """invalid_input; never leaves the module."""


class _NotApplicable(Exception):
    """not_applicable; never leaves the module."""


class _ParameterMissing(Exception):
    """parameter_missing; never leaves the module."""


# --------------------------------------------------------------------------
# Export model: field types (export_model, V2-V5, V11, V14), transcribed from the register
# --------------------------------------------------------------------------
# kinds: ("id",) V14 id string | ("nestr",) | ("bool", nullable) | ("enum", vocabulary, nullable)
#        ("date", nullable, event) | ("int", lower bound, nullable) | ("dec", positive, nullable)
#        ("idlist",) list of id strings | ("levels",) covers | ("objlist", list path)

def _bool(nullable=False):
    return ("bool", nullable)


def _enum(vocab, nullable=False):
    return ("enum", vocab, nullable)


def _date(nullable=False, event=False):
    return ("date", nullable, event)


def _int(lo, nullable=False):
    return ("int", lo, nullable)


def _dec(positive, nullable=False):
    return ("dec", positive, nullable)


_ID = ("id",)
_IDLIST = ("idlist",)

FIELD_TYPES = {
    "items": {
        "item_id": _ID,
        "item_class": ("nestr",),
        "gmp_use_since": _date(nullable=True),
        "pq_required": _bool(),
        "pq_with_process_validation": _bool(),
        "last_requalification_date": _date(nullable=True, event=True),
        "stages": ("objlist", "items.stages"),
    },
    "items.stages": {
        "stage_id": _ID,
        "cycle_id": _ID,
        "cycle_type": _enum("cycle_types"),
        "superseded": _bool(),
        "covers": ("levels",),
        "protocol_approved_date": _date(nullable=True, event=True),
        "execution_start_date": _date(nullable=True, event=True),
        "execution_end_date": _date(nullable=True, event=True),
        "report_approved_date": _date(nullable=True, event=True),
        "conditional_release_date": _date(nullable=True, event=True),
        "instrument_ids": _IDLIST,
    },
    "instruments": {
        "instrument_id": _ID,
        "calibrations": ("objlist", "instruments.calibrations"),
    },
    "instruments.calibrations": {
        "calibrated_on": _date(event=True),
        "valid_until": _date(),
        "as_found_result": _enum("calibration_results"),
        "as_left_result": _enum("calibration_results"),
        "impact_assessed": _bool(),
    },
    "deviations": {
        "deviation_id": _ID,
        "object_type": _enum("object_types"),
        "object_id": _ID,
        "stage_id": ("id_or_null",),
        "classification": _enum("deviation_classifications"),
        "status": _enum("deviation_statuses"),
        "closed_date": _date(nullable=True, event=True),
        "justified_in_report": _bool(),
    },
    "processes": {
        "process_id": _ID,
        "validation_approach": _enum("validation_approaches"),
        "item_ids": _IDLIST,
        "validation_protocol_approved_date": _date(nullable=True, event=True),
        "validation_start_date": _date(nullable=True, event=True),
        "validation_report_approved_date": _date(nullable=True, event=True),
        "concurrent_validation_approved_date": _date(nullable=True, event=True),
        "commercial_since": _date(nullable=True),
        "cpv_plan_approved_date": _date(nullable=True, event=True),
        "last_cpv_review_date": _date(nullable=True, event=True),
    },
    "batches": {
        "batch_id": _ID,
        "process_id": _ID,
        "manufactured_on": _date(event=True),
        "released_on": _date(nullable=True, event=True),
        "ppq_batch": _bool(),
    },
    "changes": {
        "change_id": _ID,
        "procedure_change": _bool(),
        "assessment_date": _date(nullable=True, event=True),
        "change_approval_date": _date(nullable=True, event=True),
        "quality_unit_approval_date": _date(nullable=True, event=True),
        "implementation_date": _date(nullable=True),
        "impacts": ("objlist", "changes.impacts"),
    },
    "changes.impacts": {
        "object_type": _enum("object_types"),
        "object_id": _ID,
        "revalidation_required": _bool(nullable=True),
        "revalidation_approved_date": _date(nullable=True, event=True),
        "concurrent_validation_approved_date": _date(nullable=True, event=True),
    },
    "products": {
        "product_id": _ID,
        "hbel_basis": _enum("hbel_bases"),
        "pde_mg_per_day": _dec(positive=True, nullable=True),
        "min_batch_size_kg": _dec(positive=True),
        "max_daily_dose_mg": _dec(positive=True),
    },
    "cleaning_procedures": {
        "procedure_id": _ID,
        "validated_products": _IDLIST,
        "validated_item_ids": _IDLIST,
        "validation_report_approved_date": _date(nullable=True, event=True),
        "validation_runs_passed": _int(0),
        "validated_max_dirty_hold_minutes": _int(0, nullable=True),
        "validated_max_clean_hold_minutes": _int(0, nullable=True),
        "validated_max_campaign_batches": _int(1, nullable=True),
    },
    "cleaning_events": {
        "event_id": _ID,
        "procedure_id": _ID,
        "item_id": _ID,
        "previous_product": _ID,
        "cleaned_on": _date(event=True),
        "validation_run": _bool(),
        "cleaning_verified": _bool(),
        "dirty_hold_minutes": _int(0),
        "clean_hold_minutes": _int(0, nullable=True),
        "clean_hold_ended_by": _enum("clean_hold_ends", nullable=True),
        "campaign_batches": _int(1),
    },
    "equipment_trains": {
        "train_id": _ID,
        "products": _IDLIST,
    },
    "cleaning_limits": {
        "limit_id": _ID,
        "train_id": _ID,
        "previous_product": _ID,
        "next_product": _ID,
        "shared_surface_area_cm2": _dec(positive=True),
        "recorded_limit_ug_per_cm2": _dec(positive=True, nullable=True),
    },
    "residue_results": {
        "result_id": _ID,
        "limit_id": _ID,
        "sample_type": _enum("sample_types"),
        "sampled_area_cm2": _dec(positive=True),
        "rinse_volume_ml": _dec(positive=True, nullable=True),
        "below_loq": _bool(),
        "measured": _dec(positive=False, nullable=True),
        "loq": _dec(positive=True),
        "recovery_percent": _dec(positive=True),
    },
}

# V6: uniqueness keys per list (checked when every key field is named; nested lists per parent).
LIST_KEYS = {
    "items": [("item_id",)],
    "items.stages": [("stage_id",)],
    "instruments": [("instrument_id",)],
    "deviations": [("deviation_id",)],
    "processes": [("process_id",)],
    "batches": [("batch_id",)],
    "changes": [("change_id",)],
    "changes.impacts": [("object_type", "object_id")],
    "products": [("product_id",)],
    "cleaning_procedures": [("procedure_id",)],
    "cleaning_events": [("event_id",)],
    "equipment_trains": [("train_id",)],
    "cleaning_limits": [("limit_id",), ("train_id", "previous_product", "next_product")],
    "residue_results": [("result_id",)],
}
# Key field of the top-level lists that references resolve in (V10).
_TARGET_KEY = {
    "items": "item_id", "instruments": "instrument_id", "processes": "process_id",
    "cleaning_procedures": "procedure_id", "products": "product_id", "equipment_trains": "train_id",
    "cleaning_limits": "limit_id",
}
# object_type -> list name (V10 for deviations[].object_id and impacts[].object_id).
_BY_OBJECT_TYPE = {"item": "items", "process": "processes", "cleaning_procedure": "cleaning_procedures"}


def _nn(e, f):
    return e[f] is not None


def _order(a, b):
    """(order a <= b): checked when both values are not null."""
    return lambda e: e[a] is None or e[b] is None or e[a] <= e[b]


# V13: (fields involved, predicate that holds for a valid element), per list path.
CONSTRAINTS = {
    "items.stages": [
        (("execution_start_date", "execution_end_date"), _order("execution_start_date", "execution_end_date")),
        (("execution_start_date", "execution_end_date"),
         lambda e: not _nn(e, "execution_end_date") or _nn(e, "execution_start_date")),
        (("execution_end_date", "report_approved_date"), _order("execution_end_date", "report_approved_date")),
        (("execution_end_date", "report_approved_date"),
         lambda e: not _nn(e, "report_approved_date") or _nn(e, "execution_end_date")),
        # conditional_release_date: no constraint (D32 open, current behaviour C)
    ],
    "instruments.calibrations": [
        (("calibrated_on", "valid_until"), _order("calibrated_on", "valid_until")),
    ],
    "deviations": [
        (("stage_id", "object_type"), lambda e: not _nn(e, "stage_id") or e["object_type"] == "item"),
        (("closed_date", "status"), lambda e: _nn(e, "closed_date") == (e["status"] == "closed")),
    ],
    "batches": [
        (("manufactured_on", "released_on"), _order("manufactured_on", "released_on")),
    ],
    "changes.impacts": [
        (("concurrent_validation_approved_date", "object_type"),
         lambda e: not _nn(e, "concurrent_validation_approved_date") or e["object_type"] == "process"),
    ],
    "products": [
        (("pde_mg_per_day", "hbel_basis"), lambda e: _nn(e, "pde_mg_per_day") == (e["hbel_basis"] == "pde")),
    ],
    "cleaning_events": [
        (("clean_hold_ended_by", "clean_hold_minutes"),
         lambda e: _nn(e, "clean_hold_ended_by") == _nn(e, "clean_hold_minutes")),
    ],
    "cleaning_limits": [
        (("previous_product", "next_product"), lambda e: e["previous_product"] != e["next_product"]),
    ],
    "residue_results": [
        (("rinse_volume_ml", "sample_type"), lambda e: _nn(e, "rinse_volume_ml") == (e["sample_type"] == "rinse")),
        (("measured", "below_loq"), lambda e: _nn(e, "measured") == (e["below_loq"] is False)),
        (("loq", "measured", "below_loq"),
         lambda e: e["below_loq"] is True or e["measured"] is None or e["loq"] <= e["measured"]),
    ],
}

# V10: (list path, field, target). target: a top-level list name, "by_object_type" or "stage_of_item".
REFERENCES = [
    ("items.stages", "instrument_ids", "instruments"),
    ("deviations", "object_id", "by_object_type"),
    ("deviations", "stage_id", "stage_of_item"),
    ("processes", "item_ids", "items"),
    ("batches", "process_id", "processes"),
    ("changes.impacts", "object_id", "by_object_type"),
    ("cleaning_procedures", "validated_products", "products"),
    ("cleaning_procedures", "validated_item_ids", "items"),
    ("cleaning_events", "procedure_id", "cleaning_procedures"),
    ("cleaning_events", "item_id", "items"),
    ("cleaning_events", "previous_product", "products"),
    ("equipment_trains", "products", "products"),
    ("cleaning_limits", "train_id", "equipment_trains"),
    ("cleaning_limits", "previous_product", "products"),
    ("cleaning_limits", "next_product", "products"),
    ("residue_results", "limit_id", "cleaning_limits"),
]

# V15: the contiguous covers sets.
_CONTIGUOUS = {frozenset(s) for s in ([_IQ], [_OQ], [_PQ], [_IQ, _OQ], [_OQ, _PQ], [_IQ, _OQ, _PQ])}


def _is_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _is_id(x) -> bool:
    """V14: non-empty string without '/'."""
    return isinstance(x, str) and len(x) >= 1 and "/" not in x


def _parse_date(value) -> date:
    """V2 date: string YYYY-MM-DD that is a real calendar date within value_ranges.date."""
    if not isinstance(value, str) or not _ISO_DATE.fullmatch(value):
        raise _Invalid("not an ISO date")
    try:
        return date.fromisoformat(value)  # year 0000 and impossible days fail here
    except ValueError as e:
        raise _Invalid("not a calendar date") from e


def _parse_decimal(value, positive: bool) -> Fraction:
    """V11: JSON string matching the decimal pattern; a JSON number is invalid."""
    if not isinstance(value, str) or not _DECIMAL_RE.fullmatch(value):
        raise _Invalid("decimal string expected")
    v = Fraction(value)
    if positive and v <= 0:
        raise _Invalid("decimal > 0 expected")
    return v


# --------------------------------------------------------------------------
# Exact arithmetic (conventions.arithmetic R1-R5)
# --------------------------------------------------------------------------

def _exponent(v: Fraction) -> int:
    """The integer e with 10^e <= v < 10^(e+1), v > 0."""
    e = len(str(v.numerator)) - len(str(v.denominator))
    while Fraction(10) ** e > v:
        e -= 1
    while Fraction(10) ** (e + 1) <= v:
        e += 1
    return e


def round_down_3sf(v: Fraction) -> Fraction:
    """R2: 0 -> 0; otherwise floor(v / q) * q with q = 10^(e-2) (3 significant figures, from the tables)."""
    v = Fraction(v)
    if v == 0:
        return Fraction(0)
    q = Fraction(10) ** (_exponent(v) - (_SIG_DOWN - 1))
    n = v / q
    return (n.numerator // n.denominator) * q


def round_up_3sf(v: Fraction) -> Fraction:
    """R5: as R2 with ceiling instead of floor (display of corrected results only)."""
    v = Fraction(v)
    if v == 0:
        return Fraction(0)
    q = Fraction(10) ** (_exponent(v) - (_SIG_UP - 1))
    n = v / q
    return -((-n.numerator) // n.denominator) * q


def decimal_string(v: Fraction) -> str:
    """R3: plain notation, no exponent or sign, no superfluous zeros, no trailing point."""
    v = Fraction(v)
    if v < 0:  # pragma: no cover - outputs are never negative
        raise ValueError("negative")
    k = 0
    while (v * 10 ** k).denominator != 1:
        k += 1
        if k > 400:  # pragma: no cover - rounded values always terminate
            raise ValueError("not a terminating decimal")
    digits = str((v * 10 ** k).numerator)
    if k == 0:
        return digits
    digits = digits.rjust(k + 1, "0")
    return digits[:-k] + "." + digits[-k:].rstrip("0")


def _f1_maco_mg(prev: dict, nxt: dict) -> Fraction:
    """CM-1 F1: pde(previous) * min_batch_size_kg(next) * mg_per_kg / max_daily_dose_mg(next), exact."""
    return prev["pde_mg_per_day"] * nxt["min_batch_size_kg"] * MG_PER_KG / nxt["max_daily_dose_mg"]


def _f2_limit(maco_mg: Fraction, area: Fraction) -> Fraction:
    """CM-1 F2: round_down_3sf(maco_mg * ug_per_mg / shared_surface_area_cm2)."""
    return round_down_3sf(maco_mg * UG_PER_MG / area)


def _f3_applied(limit: dict, products: dict):
    """CM-1 F3: (applied_ug_per_cm2, limit_source), or (None, None) when there is no applied limit."""
    prev = products[limit["previous_product"]]
    recorded = limit["recorded_limit_ug_per_cm2"]
    if prev["hbel_basis"] == "pde":
        f2 = _f2_limit(_f1_maco_mg(prev, products[limit["next_product"]]), limit["shared_surface_area_cm2"])
        if recorded is None or f2 <= recorded:
            return f2, "calculated"
        return recorded, "recorded"
    if recorded is None:  # inactivation_justified without a recorded limit
        return None, None
    return recorded, "recorded"


def _recovery_divisor(recovery_percent: Fraction) -> Fraction:
    return min(recovery_percent, PERCENT)


# --------------------------------------------------------------------------
# Requirement specification and validation (E1-E3, V1-V17)
# --------------------------------------------------------------------------

class Spec:
    """Inputs, parameters, severity and extra outputs of one executable requirement.

    inputs: {"evaluation_date": None, list name: (field, ..., (nested list field, (field, ...)))}
    """

    def __init__(self, req_id, decision, severity, inputs, parameters=(), extra=()):
        self.req_id = req_id
        self.decision = decision
        self.severity = severity
        self.inputs = dict(inputs)
        self.parameters = tuple(parameters)
        self.extra = tuple(extra)

    def named(self, path: str) -> frozenset:
        """Named fields of a list path such as 'items' or 'items.stages' (empty if not listed)."""
        parts = path.split(".")
        tree = self.inputs.get(parts[0])
        if tree is None:
            return frozenset()
        for p in parts[1:]:
            sub = [f for f in tree if isinstance(f, tuple) and f[0] == p]
            if not sub:
                return frozenset()
            tree = sub[0][1]
        return frozenset(f if isinstance(f, str) else f[0] for f in tree)


class _Ctx:
    """One evaluation: validated inputs and the E1/E2/E3 steps."""

    def __init__(self, spec: Spec, export: dict, evaluation_date, company_parameters):
        self.spec = spec
        self.export = export
        self.raw_evaluation_date = evaluation_date
        self.company_parameters = company_parameters
        self.values = {}
        self.params = {}
        self.eval_date = None

    def __getitem__(self, name):
        return self.values[name]

    # -- V1-V6, V11, V12, V14, V15 --
    def _value(self, value, ftype, path):
        kind = ftype[0]
        if kind == "id":
            if not _is_id(value):
                raise _Invalid("id string expected")
            return value
        if kind == "id_or_null":
            if value is None:
                return None
            if not _is_id(value):
                raise _Invalid("id string or null expected")
            return value
        if kind == "nestr":
            if not isinstance(value, str) or len(value) < 1:
                raise _Invalid("non-empty string expected")
            return value
        if kind == "bool":
            if value is None and ftype[1]:
                return None
            if not isinstance(value, bool):
                raise _Invalid("boolean expected")
            return value
        if kind == "enum":
            if value is None and ftype[2]:
                return None
            if not isinstance(value, str) or value not in VOCAB[ftype[1]]:
                raise _Invalid("enum value expected")
            return value
        if kind == "date":
            _, nullable, event = ftype
            if value is None:
                if nullable:
                    return None
                raise _Invalid("date expected, null given")
            d = _parse_date(value)
            if event and self.eval_date is not None and d > self.eval_date:  # V12
                raise _Invalid("event after evaluation_date")
            return d
        if kind == "int":
            _, lo, nullable = ftype
            if value is None:
                if nullable:
                    return None
                raise _Invalid("integer expected, null given")
            if not _is_int(value) or value < lo:
                raise _Invalid("integer out of range")
            return value
        if kind == "dec":
            _, positive, nullable = ftype
            if value is None:
                if nullable:
                    return None
                raise _Invalid("decimal expected, null given")
            return _parse_decimal(value, positive)
        if kind == "idlist":
            if not isinstance(value, list):
                raise _Invalid("list expected")
            for x in value:
                if not _is_id(x):
                    raise _Invalid("id string expected in list")
            return frozenset(value)
        if kind == "levels":
            if not isinstance(value, list) or len(value) < 1:  # V4
                raise _Invalid("covers must be a non-empty list")
            for x in value:
                if not isinstance(x, str) or x not in VOCAB["qualification_levels"]:
                    raise _Invalid("covers value not in vocabulary")
            s = frozenset(value)
            if s not in _CONTIGUOUS:  # V15
                raise _Invalid("covers not contiguous")
            return s
        if kind == "objlist":
            return self._list(value, path + "." + ftype[1].split(".")[-1], ftype[1])
        raise AssertionError(kind)  # pragma: no cover

    def _list(self, raw, where, list_path):
        if not isinstance(raw, list):  # null or wrong type (V3, V2)
            raise _Invalid(f"{where} must be a list")
        named = self.spec.named(list_path)
        types = FIELD_TYPES[list_path]
        out = []
        for element in raw:
            if not isinstance(element, dict):  # V2
                raise _Invalid(f"element of {where} is not an object")
            out.append({f: self._value(element.get(f), types[f], where) for f in sorted(named)})
        for key in LIST_KEYS.get(list_path, ()):  # V6
            if set(key) <= named:
                keys = [tuple(e[k] for k in key) for e in out]
                if len(keys) != len(set(keys)):
                    raise _Invalid(f"duplicate key {key} in {where}")
        for fields, ok in CONSTRAINTS.get(list_path, ()):  # V13
            if set(fields) <= named:
                for e in out:
                    if not ok(e):
                        raise _Invalid(f"constraint on {fields} violated in {where}")
        return out

    def _elements(self, path):
        """All validated elements of a list path, for example 'changes.impacts'."""
        parts = path.split(".")
        current = list(self.values.get(parts[0], []))
        for p in parts[1:]:
            current = [x for e in current for x in e[p]]
        return current

    def _target_keys(self, list_name):
        """Key set of a referenced list, or None when it is not listed with its key field named (V10)."""
        if list_name not in self.values or _TARGET_KEY[list_name] not in self.spec.named(list_name):
            return None
        return {e[_TARGET_KEY[list_name]] for e in self.values[list_name]}

    def _check_references(self):
        """V10."""
        for path, field, target in REFERENCES:
            if field not in self.spec.named(path):
                continue
            for e in self._elements(path):
                value = e[field]
                if target == "by_object_type":
                    keys = self._target_keys(_BY_OBJECT_TYPE[e["object_type"]])
                    if keys is not None and value not in keys:
                        raise _Invalid(f"unresolved {path}.{field}")
                elif target == "stage_of_item":
                    if value is None or e["object_type"] != "item":
                        continue
                    if "stage_id" not in self.spec.named("items.stages") or "item_id" not in self.spec.named("items"):
                        continue
                    stages = [s["stage_id"] for i in self.values["items"] if i["item_id"] == e["object_id"]
                              for s in i["stages"]]
                    if value not in stages:
                        raise _Invalid("deviation stage_id not a stage of its item")
                else:
                    keys = self._target_keys(target)
                    if keys is None:
                        continue
                    values = value if isinstance(value, frozenset) else {value}
                    if not values <= keys:
                        raise _Invalid(f"unresolved {path}.{field}")

    def _check_items(self):
        """V13 (one cycle_type per cycle_id within an item), V16, V17."""
        if "items" not in self.values:
            return
        st = self.spec.named("items.stages")
        it = self.spec.named("items")
        for item in self.values["items"]:
            stages = item.get("stages", [])
            if {"cycle_id", "cycle_type"} <= st:
                types = {}
                for s in stages:
                    if types.setdefault(s["cycle_id"], s["cycle_type"]) != s["cycle_type"]:
                        raise _Invalid("cycle_id with two cycle_types")
            if {"cycle_id", "cycle_type", "superseded"} <= st:
                initial = {s["cycle_id"] for s in stages if not s["superseded"] and s["cycle_type"] == "initial"}
                if len(initial) > 1:
                    raise _Invalid("more than one initial cycle_id (V16)")
            if {"pq_required", "pq_with_process_validation"} <= it and {"cycle_type", "superseded", "covers"} <= st:
                if item["pq_required"] is True and item["pq_with_process_validation"] is True:
                    for s in stages:
                        if (not s["superseded"] and s["cycle_type"] == "initial"
                                and _OQ in s["covers"] and _PQ in s["covers"]):
                            raise _Invalid("combined OQ/PQ in the initial cycle of a PQ-with-PV item (V17)")

    # -- evaluation order --
    def e2(self):
        """E2: validate every listed input exactly once (V1-V6, V10-V17)."""
        if "evaluation_date" in self.spec.inputs:
            # run input, never read from the export (conventions.evaluation_call)
            self.eval_date = _parse_date(self.raw_evaluation_date)
            self.values["evaluation_date"] = self.eval_date
        for name in self.spec.inputs:
            if name == "evaluation_date":
                continue
            self.values[name] = self._list(self.export.get(name), name, name)
        self._check_references()
        self._check_items()

    def e3(self, needed_keys=frozenset()):
        """E3 (V8): present and invalid -> invalid_input; then absent or a needed key lacking -> parameter_missing."""
        if not self.spec.parameters:
            return
        cp = self.company_parameters
        if cp is None:
            cp = {}
        if not isinstance(cp, dict):
            raise _Invalid("company_parameters must be a mapping")
        missing = False
        for name in self.spec.parameters:
            value = cp.get(name)
            if value is None:  # absent, or present with null = absent (V8)
                missing = True
                continue
            kind, lo, hi = PARAM_TYPES[name]
            if kind == "integer":
                if not _is_int(value) or value < lo or value > hi:
                    raise _Invalid(f"company parameter {name} out of range")
                self.params[name] = value
                continue
            if not isinstance(value, dict):
                raise _Invalid(f"company parameter {name} must be a mapping")
            mapping = {}
            for k, v in value.items():
                if not isinstance(k, str) or len(k) < 1:
                    raise _Invalid(f"company parameter {name}: key must be a non-empty string")
                if v is None:  # needed key: counts as lacking; other key: ignored (V8, D33)
                    continue
                if not _is_int(v) or v < lo or v > hi:  # non-null values of every key are validated by type
                    raise _Invalid(f"company parameter {name}: value out of range")
                mapping[k] = v
            if not set(needed_keys) <= set(mapping):
                missing = True
            self.params[name] = mapping
        if missing:
            raise _ParameterMissing()

    def e1_e2(self):
        """E1 (not used in this register) and E2."""
        self.e2()

    def e1_e3(self):
        self.e2()
        self.e3()


# --------------------------------------------------------------------------
# Derived values (conventions.derived)
# --------------------------------------------------------------------------

def final_level(item) -> str:
    """derived.final_level: pq if pq_required, otherwise oq (D2)."""
    return _PQ if item["pq_required"] else _OQ


def pv_level(item) -> str:
    """derived.pv_level: oq if pq_required and pq_with_process_validation, otherwise final_level (D21)."""
    if item["pq_required"] and item["pq_with_process_validation"]:
        return _OQ
    return final_level(item)


def initial_cycle(item) -> list:
    """derived.initial_cycle: active stages with cycle_type initial."""
    return [s for s in item["stages"] if not s["superseded"] and s["cycle_type"] == "initial"]


def release_date(stage):
    """derived.release_date: earlier of report_approved_date and conditional_release_date that is not null."""
    dates = [d for d in (stage["report_approved_date"], stage["conditional_release_date"]) if d is not None]
    return min(dates) if dates else None


def qualified_on(item, d, level=None) -> bool:
    """derived.qualified_on(item, d, L); L defaults to final_level (D20: initial cycle only)."""
    top = LEVEL[level if level is not None else final_level(item)]
    stages = initial_cycle(item)
    for lv, n in LEVEL.items():                                                   # (a)
        if n <= top and not any(lv in s["covers"] for s in stages):
            return False
    for s in stages:                                                              # (b)
        if any(LEVEL[lv] <= top for lv in s["covers"]):
            if s["report_approved_date"] is None or s["report_approved_date"] > d:
                return False
    return True


def in_gmp_use(item, evaluation_date) -> bool:
    """derived.in_gmp_use."""
    return item["gmp_use_since"] is not None and item["gmp_use_since"] <= evaluation_date


def first_commercial_release(item, processes, batches):
    """derived.first_commercial_release (D21, D30)."""
    dates = []
    for p in processes:
        if item["item_id"] not in p["item_ids"]:
            continue
        for b in batches:
            if b["process_id"] != p["process_id"]:
                continue
            if b["released_on"] is None or b["manufactured_on"] < item["gmp_use_since"]:
                continue
            concurrent = (b["ppq_batch"] is True
                          and p["concurrent_validation_approved_date"] is not None
                          and p["concurrent_validation_approved_date"] <= b["manufactured_on"]
                          and (p["validation_report_approved_date"] is None
                               or b["released_on"] < p["validation_report_approved_date"]))
            if not concurrent:
                dates.append(b["released_on"])
    return min(dates) if dates else None


def implemented(change, evaluation_date) -> bool:
    """derived.implemented."""
    return change["implementation_date"] is not None and change["implementation_date"] <= evaluation_date


# --------------------------------------------------------------------------
# Result helpers
# --------------------------------------------------------------------------

def _result(spec, outcome, mandatory=(), recommendation=(), **extra) -> dict:
    out = {
        "outcome": outcome,
        "findings_mandatory": sorted(set(mandatory)),
        "findings_recommendation": sorted(set(recommendation)),
    }
    for name in (spec.extra if spec is not None else ()):
        out[name] = extra.get(name, [])
    return out


def _from_findings(spec: Spec, findings, **extra) -> dict:
    """S1/S2: findings empty -> compliant; otherwise non_compliant (mandatory) or recommendation_not_met."""
    findings = list(findings)
    if not findings:
        return _result(spec, COMPLIANT, **extra)
    if spec.severity == MANDATORY:
        return _result(spec, NON_COMPLIANT, mandatory=findings, **extra)
    if spec.severity == RECOMMENDATION:
        return _result(spec, RECOMMENDATION_NOT_MET, recommendation=findings, **extra)
    raise AssertionError(spec.severity)  # pragma: no cover - mixed handled in its rule


def _add_days(base: date, days: int) -> date:
    """date + N calendar days; after 9999-12-31 -> invalid_input (value_ranges.date_arithmetic)."""
    try:
        return base + timedelta(days=days)
    except OverflowError as e:
        raise _Invalid("due date after 9999-12-31") from e


def _due_dates(pairs) -> list:
    return [{"id": i, "due_date": d.isoformat()} for i, d in sorted(pairs, key=lambda p: p[0])]


# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------

SPECS: dict = {}
RULES: dict = {}


def _register(spec: Spec):
    def deco(fn):
        SPECS[spec.req_id] = spec
        RULES[spec.req_id] = fn
        return fn
    return deco


_STAGE_ORDER_FIELDS = ("stage_id", "cycle_id", "cycle_type", "superseded", "covers", "execution_start_date",
                       "execution_end_date", "report_approved_date", "conditional_release_date")
_QUALIFIED_ON_STAGE_FIELDS = ("stage_id", "cycle_id", "cycle_type", "superseded", "covers", "report_approved_date")


# ===================== Qualification stages =====================

@_register(Spec("A15-QS-01", "qualification_sequence", MANDATORY, {
    "items": ("item_id", ("stages", _STAGE_ORDER_FIELDS)),
    "evaluation_date": None}))
def qualification_sequence(c: _Ctx) -> dict:
    """A15-QS-01: A qualification stage starts only after the lower levels of its cycle are released (or combined in the same document)
    
    Severity: mandatory. Decision name: qualification_sequence. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 3.8 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Installation qualification (IQ) is performed on equipment, facilities, utilities or systems
        A15 3.10 [strength: may; verified against source/official/annex15_2015.txt (2026-12-18)]
            OQ normally follows IQ; depending on equipment complexity it may be performed as a combined
                installation/operational qualification (IOQ)
        A15 3.13 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            PQ normally follows the successful completion of IQ and OQ; in some cases it may be performed together
                with OQ or with process validation
        A15 2.10 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            A formal release to the next stage of qualification and validation is authorised by the responsible
                personnel, as part of the report approval or as a separate summary document; conditional approval to
                proceed is possible when open criteria or deviations have a documented assessment of no significant
                impact on the next activity
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. S = all active stages (superseded == false) of all items with execution_start_date != null. S is empty -> not_applicable.
        3. For each stage s in S, of item i: m = the lowest level in s.covers. For each level k with level(k) < level(m):
           P = the active stages of item i with the same cycle_id as s, other than s, whose covers contain k.
           If P is empty and s.cycle_type == initial, "item_id/stage_id" of s is a finding. If P is empty and s.cycle_type is
           requalification or post_change, level k counts as satisfied (partial cycle, D20).
           If P is not empty and any stage t in P has release_date(t) == null or release_date(t) > s.execution_start_date,
           "item_id/stage_id" of s is a finding. Each stage gives at most one finding.
        4. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D1 [gate decision, decided by Steven on 2026-12-17]: A only with a combined document or an approved
            conditional release (A15 2.5, 2.10, 3.10, 3.13)
        D20 [gate decision, decided by Steven on 2026-12-17]: A stages carry cycle_id, cycle_type and superseded;
            order checked within a cycle; the initial cycle must be complete, requalification and post_change cycles
            may be partial (a level no active stage of the cycle covers counts as satisfied); qualification for
            first use judged on the initial cycle
        D32 [gate decision, OPEN: current behaviour C, recommendation A]: Order of conditional_release_date relative
            to the execution and report dates of the same stage (V13) Options: A not null only if
            execution_start_date is not null; (order execution_start_date <= conditional_release_date); (order
            conditional_release_date <= report_approved_date) · B (order execution_end_date <=
            conditional_release_date) and (order conditional_release_date <= report_approved_date) · C no order
            constraint
    
    Interpretations:
        IC-07 [interpretation]: Qualification levels iq < oq < pq. A combined document (A15 2.5, 3.10, 3.13) is one
            stage whose covers lists several levels; it needs no release between the levels it combines. A
            conditional release (A15 2.10) allows the next stage to start but never counts as qualification for use
            (derived.qualified_on).
        IC-12 [interpretation]: Qualification cycles (D20). Each stage belongs to a cycle: the initial
            qualification, a periodic requalification or a requalification after a change. The order of stages
            (A15-QS-01) is checked within a cycle; qualification for first use (A15-QS-04, A15-PV-02) is judged on
            the initial cycle; requalification is followed by A15-RQ-01 and A15-CC-08.
        A15-QS-01 [interpretation]: "Normally follows" (A15 3.10, 3.13) is read as a required order with two
            exceptions the text names: a combined document (IC-07) and a formal conditional release (A15 2.10). The
            order is checked within one qualification cycle (IC-12, D20); superseded or cancelled stages neither
            need a release nor block a later cycle. Requalification and post-change cycles often repeat only OQ or
            PQ; a level they do not repeat is not required in that cycle (partial cycle, D20). The order of a
            conditional release relative to the stage's own dates is open (D32).
    """
    c.e1_e3()                                                                     # 1.
    s_set = [(i, s) for i in c["items"] for s in i["stages"]                      # 2.
             if not s["superseded"] and s["execution_start_date"] is not None]
    if not s_set:
        raise _NotApplicable()
    findings = []
    for i, s in s_set:                                                            # 3.
        m = min(LEVEL[lv] for lv in s["covers"])
        finding = False
        for k, n in LEVEL.items():
            if n >= m:
                continue
            p = [t for t in i["stages"] if t is not s and not t["superseded"]
                 and t["cycle_id"] == s["cycle_id"] and k in t["covers"]]
            if not p:
                if s["cycle_type"] == "initial":
                    finding = True
                # requalification / post_change: level k counts as satisfied (partial cycle, D20)
            elif any(release_date(t) is None or release_date(t) > s["execution_start_date"] for t in p):
                finding = True
        if finding:                                                               # at most one finding per stage
            findings.append(f"{i['item_id']}/{s['stage_id']}")
    return _from_findings(c.spec, findings)                                       # 4.


@_register(Spec("A15-QS-02", "protocol_before_execution", MANDATORY, {
    "items": ("item_id", ("stages", ("stage_id", "protocol_approved_date", "execution_start_date"))),
    "evaluation_date": None}))
def protocol_before_execution(c: _Ctx) -> dict:
    """A15-QS-02: A qualification stage is executed only under a protocol approved on or before its start
    
    Severity: mandatory. Decision name: protocol_before_execution. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 2.2 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            All documents generated during qualification and validation are approved and authorised by appropriate
                personnel as defined in the quality system
        A15 2.4 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Validation protocols define the critical systems, attributes and parameters and the associated
                acceptance criteria
        FDA-PV IV.C.1 [strength: must; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            Facility design and qualification of utilities and equipment precede PPQ and commercial-scale
                manufacture; a qualification plan covers studies, acceptance criteria, timing, responsibilities and
                approval procedures; the quality unit reviews and approves the qualification plan and report
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. S = all stages with execution_start_date != null (superseded stages included: they were executed). S is empty -> not_applicable.
        3. findings = "item_id/stage_id" of every stage in S with protocol_approved_date == null or
           protocol_approved_date > execution_start_date.
        4. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule: none.
    
    Interpretations:
        A15-QS-02 [interpretation]: Annex 15 requires approved protocols with pre-defined acceptance criteria (2.2,
            2.4; 2.8 'pre-defined'); the FDA guidance (IV.C.1) requires quality unit approval of the qualification
            plan. Approval on the day of the start is compliant.
    """
    c.e1_e3()                                                                     # 1.
    s_set = [(i, s) for i in c["items"] for s in i["stages"]                      # 2. superseded included
             if s["execution_start_date"] is not None]
    if not s_set:
        raise _NotApplicable()
    findings = [f"{i['item_id']}/{s['stage_id']}" for i, s in s_set               # 3.
                if s["protocol_approved_date"] is None or s["protocol_approved_date"] > s["execution_start_date"]]
    return _from_findings(c.spec, findings)                                       # 4.


@_register(Spec("A15-QS-03", "stage_deviations_resolved", MANDATORY, {
    "items": ("item_id", ("stages", ("stage_id", "report_approved_date"))),
    "deviations": ("deviation_id", "object_type", "object_id", "stage_id", "classification", "status",
                   "closed_date", "justified_in_report"),
    "evaluation_date": None}))
def stage_deviations_resolved(c: _Ctx) -> dict:
    """A15-QS-03: Deviations raised in a qualification stage are resolved when its report is approved (critical ones closed)
    
    Severity: mandatory. Decision name: stage_deviations_resolved. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 2.8 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Results that fail the pre-defined acceptance criteria are recorded as a deviation and fully investigated
                according to local procedures; implications for the validation are discussed in the report
        A15 2.10 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            A formal release to the next stage of qualification and validation is authorised by the responsible
                personnel, as part of the report approval or as a separate summary document; conditional approval to
                proceed is possible when open criteria or deviations have a documented assessment of no significant
                impact on the next activity
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. D = deviations with object_type == item and stage_id != null whose stage has report_approved_date != null.
           D is empty -> not_applicable.
        3. A deviation d in D is closed in time when d.status == closed and d.closed_date <= report_approved_date of its stage.
        4. findings = "item_id/stage_id/deviation_id" of every d in D with classification == critical that is not closed in time,
           and of every d in D with classification major or minor that is neither closed in time nor justified_in_report == true.
        5. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D4 [gate decision, decided by Steven on 2026-12-17]: C critical deviations closed by report approval; major
            and minor closed or justified in the report
    
    Interpretations: none.
    """
    c.e1_e3()                                                                     # 1.
    stage_of = {(i["item_id"], s["stage_id"]): s for i in c["items"] for s in i["stages"]}
    d_set = []                                                                    # 2.
    for d in c["deviations"]:
        if d["object_type"] == "item" and d["stage_id"] is not None:
            stage = stage_of[(d["object_id"], d["stage_id"])]
            if stage["report_approved_date"] is not None:
                d_set.append((d, stage))
    if not d_set:
        raise _NotApplicable()
    findings = []
    for d, stage in d_set:
        closed_in_time = (d["status"] == "closed"                                 # 3.
                          and d["closed_date"] <= stage["report_approved_date"])
        if d["classification"] == "critical":                                     # 4.
            bad = not closed_in_time
        else:  # major or minor
            bad = not closed_in_time and d["justified_in_report"] is not True
        if bad:
            findings.append(f"{d['object_id']}/{d['stage_id']}/{d['deviation_id']}")
    return _from_findings(c.spec, findings)                                       # 5.


@_register(Spec("A15-QS-04", "qualified_before_use", MANDATORY, {
    "items": ("item_id", "gmp_use_since", "pq_required", "pq_with_process_validation",
              ("stages", _QUALIFIED_ON_STAGE_FIELDS)),
    "processes": ("process_id", "item_ids", "validation_report_approved_date", "concurrent_validation_approved_date"),
    "batches": ("batch_id", "process_id", "manufactured_on", "released_on", "ppq_batch"),
    "evaluation_date": None}))
def qualified_before_use(c: _Ctx) -> dict:
    """A15-QS-04: An item is qualified to its final level (initial cycle) before GMP use, or before first commercial release when PQ is done with process validation
    
    Severity: mandatory. Decision name: qualified_before_use. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 3.8 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Installation qualification (IQ) is performed on equipment, facilities, utilities or systems
        A15 3.13 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            PQ normally follows the successful completion of IQ and OQ; in some cases it may be performed together
                with OQ or with process validation
        A15 7.1 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Variation in equipment processing parameters, especially in primary packaging, can affect pack
                integrity; primary and secondary packaging equipment for finished and bulk products is qualified
        A15 8.1 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            The quality of steam, water, air, other gases and similar utilities is confirmed after installation,
                following the qualification steps of section 3
        FDA-PV IV.C.1 [strength: must; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            Facility design and qualification of utilities and equipment precede PPQ and commercial-scale
                manufacture; a qualification plan covers studies, acceptance criteria, timing, responsibilities and
                approval procedures; the quality unit reviews and approves the qualification plan and report
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. U = items with in_gmp_use. U is empty -> not_applicable.
        3. For each item i in U: "item_id" is a finding when qualified_on(i, i.gmp_use_since, pv_level(i)) == false.
        4. For each item i in U with pv_level(i) != final_level(i) and first_commercial_release(i) != null: "item_id" is a finding
           when qualified_on(i, first_commercial_release(i)) == false. Each item gives at most one finding.
        5. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D2 [gate decision, decided by Steven on 2026-12-17]: A PQ unless the company marks the item pq_required ==
            false (OQ is then final)
        D20 [gate decision, decided by Steven on 2026-12-17]: A stages carry cycle_id, cycle_type and superseded;
            order checked within a cycle; the initial cycle must be complete, requalification and post_change cycles
            may be partial (a level no active stage of the cycle covers counts as satisfied); qualification for
            first use judged on the initial cycle
        D21 [gate decision, decided by Steven on 2026-12-17]: A item flag pq_with_process_validation: such items
            need IQ and OQ at validation start and at gmp_use_since, and PQ by the first commercial release, where a
            PPQ batch released under an approved concurrent decision does not count as that release; after a change,
            their PPQ batches are compared with the requalification approval at release, except PPQ batches released
            under an approved concurrent decision
        D29 [gate decision, decided by Steven on 2026-12-17]: A only to the initial cycle; requalification and
            post_change cycles may combine OQ and PQ in one stage
        D30 [gate decision, decided by Steven on 2026-12-17]: A only PPQ batches released under an approved
            concurrent decision, that is released before the process validation report approval; PPQ batches
            released after the report count
    
    Interpretations:
        IC-07 [interpretation]: Qualification levels iq < oq < pq. A combined document (A15 2.5, 3.10, 3.13) is one
            stage whose covers lists several levels; it needs no release between the levels it combines. A
            conditional release (A15 2.10) allows the next stage to start but never counts as qualification for use
            (derived.qualified_on).
        IC-12 [interpretation]: Qualification cycles (D20). Each stage belongs to a cycle: the initial
            qualification, a periodic requalification or a requalification after a change. The order of stages
            (A15-QS-01) is checked within a cycle; qualification for first use (A15-QS-04, A15-PV-02) is judged on
            the initial cycle; requalification is followed by A15-RQ-01 and A15-CC-08.
        A15-QS-04 [interpretation]: Packaging equipment (A15 7.1) and utilities (A15 8.1) are items like any other.
            A conditional release does not make an item qualified (IC-07). Only the initial cycle counts for first
            use (IC-12, D20). When PQ is performed together with process validation (A15 3.13, D21), the PPQ batches
            are the first GMP use: IQ and OQ are required at gmp_use_since and the PQ report by the first commercial
            release. Batches made before gmp_use_since, and PPQ batches released under an approved concurrent
            decision before the process validation report approval (accepted by A15-PV-01), do not count as that
            first commercial release (D21, D30).
    """
    c.e1_e3()                                                                     # 1.
    u = [i for i in c["items"] if in_gmp_use(i, c["evaluation_date"])]           # 2.
    if not u:
        raise _NotApplicable()
    findings = set()
    for i in u:                                                                   # 3.
        if not qualified_on(i, i["gmp_use_since"], pv_level(i)):
            findings.add(i["item_id"])
    for i in u:                                                                   # 4.
        if pv_level(i) != final_level(i):
            fcr = first_commercial_release(i, c["processes"], c["batches"])
            if fcr is not None and not qualified_on(i, fcr):
                findings.add(i["item_id"])                                        # at most one finding per item
    return _from_findings(c.spec, findings)                                       # 5.


@_register(Spec("A15-QS-05", "no_open_critical_deviation", RECOMMENDATION, {
    "items": ("item_id", "gmp_use_since"),
    "deviations": ("deviation_id", "object_type", "object_id", "classification", "status"),
    "evaluation_date": None}))
def no_open_critical_deviation(c: _Ctx) -> dict:
    """A15-QS-05: No item in GMP use has an open critical deviation
    
    Severity: recommendation [interpretation: severity recommendation, conventions.severity S2]. Decision name: no_open_critical_deviation. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 2.8 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Results that fail the pre-defined acceptance criteria are recorded as a deviation and fully investigated
                according to local procedures; implications for the validation are discussed in the report
        A15 2.10 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            A formal release to the next stage of qualification and validation is authorised by the responsible
                personnel, as part of the report approval or as a separate summary document; conditional approval to
                proceed is possible when open criteria or deviations have a documented assessment of no significant
                impact on the next activity
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. U = items with in_gmp_use. U is empty -> not_applicable.
        3. findings = "item_id/deviation_id" for every deviation with object_type == item, object_id == the item_id of an item in U,
           classification == critical and status == open.
        4. findings empty -> compliant; otherwise recommendation_not_met.
    
    Gate decisions that shaped this rule:
        D3 [gate decision, decided by Steven on 2026-12-17]: A open critical only (graph)
        D19 [gate decision, decided by Steven on 2026-12-17]: B interpretations, the cleaning limit module and
            analyst-added parameters as recommendation (A15-QS-05, A15-QS-06, A15-CL-06, A15-CM-01, A15-CM-02,
            A15-CM-03), A15-OV-01 mixed, all others mandatory with the reasons in conventions.severity S5
    
    Interpretations:
        IC-04 [interpretation]: Company determinations are inputs, never decided by the rules: item_class,
            pq_required, pq_with_process_validation, cycle_type, superseded, deviation classification,
            validated_products and validated_item_ids (including grouping, A15 10.1, 10.10), revalidation_required
            per impact, hbel_basis, the PDE and every dose, batch size and area of the cleaning limit module.
        A15-QS-05 [interpretation]: Interpretation, not stated in these words by the sources: an open critical
            deviation means the item is not shown to be in a state of control, and A15 2.10 allows proceeding only
            with no significant impact. Classification is the company's (IC-04). Reported as recommendation (D19).
    """
    c.e1_e3()                                                                     # 1.
    u = {i["item_id"] for i in c["items"] if in_gmp_use(i, c["evaluation_date"])}  # 2.
    if not u:
        raise _NotApplicable()
    findings = [f"{d['object_id']}/{d['deviation_id']}" for d in c["deviations"]  # 3.
                if d["object_type"] == "item" and d["object_id"] in u
                and d["classification"] == "critical" and d["status"] == "open"]
    return _from_findings(c.spec, findings)                                       # 4.


@_register(Spec("A15-QS-06", "instruments_in_calibration", RECOMMENDATION, {
    "items": ("item_id", ("stages", ("stage_id", "execution_start_date", "execution_end_date", "instrument_ids"))),
    "instruments": ("instrument_id", ("calibrations", ("calibrated_on", "valid_until", "as_found_result",
                                                       "as_left_result", "impact_assessed"))),
    "evaluation_date": None}))
def instruments_in_calibration(c: _Ctx) -> dict:
    """A15-QS-06: Instruments used in a qualification stage were in calibration during its execution
    
    Severity: recommendation [interpretation: severity recommendation, conventions.severity S2]. Decision name: instruments_in_calibration. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 3.9 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            IQ includes, but is not limited to: (i) verification of correct installation of components,
                instrumentation, equipment, pipe work and services against the engineering drawings and
                specifications, (ii) verification of correct installation against pre-defined criteria, (iii)
                collection and collation of supplier operating and working instructions and maintenance
                requirements, (iv) calibration of instrumentation, (v) verification of the materials of construction
        P211 211.68(a) [strength: must; verified against source/official/cfr21_211_selected.txt (2026-12-18)]
            Automatic, mechanical or electronic equipment may be used if it performs satisfactorily; it is routinely
                calibrated, inspected or checked according to a written program designed to assure proper
                performance, and written records of those checks are kept
    
    Register rule (register/annex15.yaml):
        1. E1-E3. (An instrument id that is not in instruments is invalid_input by V10.)
        2. X = pairs (stage, instrument id) for every stage with execution_start_date != null and execution_end_date != null and
           every instrument id in its instrument_ids. X is empty -> not_applicable.
        3. A pair is covered when the instrument has a calibration c with c.as_left_result == pass,
           c.calibrated_on <= execution_start_date and execution_end_date <= c.valid_until.
        4. T = the earliest calibrated_on of the instrument's calibrations with calibrated_on > execution_end_date, or null if none.
           W = the instrument's calibrations with calibrated_on > execution_start_date and (T == null or calibrated_on <= T).
           A pair is put in doubt when W contains a calibration with as_found_result == fail and impact_assessed == false.
        5. findings = "item_id/stage_id/instrument_id" of every pair in X that is not covered or is put in doubt.
        6. findings empty -> compliant; otherwise recommendation_not_met.
    
    Gate decisions that shaped this rule:
        D10 [gate decision, decided by Steven on 2026-12-17]: B one calibration with as-left pass covering the whole
            execution period, and no as-found fail without impact assessment among the calibrations after the start
            up to and including the first one after the end
        D19 [gate decision, decided by Steven on 2026-12-17]: B interpretations, the cleaning limit module and
            analyst-added parameters as recommendation (A15-QS-05, A15-QS-06, A15-CL-06, A15-CM-01, A15-CM-02,
            A15-CM-03), A15-OV-01 mixed, all others mandatory with the reasons in conventions.severity S5
    
    Interpretations:
        A15-QS-06 [interpretation]: Interpretation: A15 3.9 (iv) names the calibration of the item's own
            instrumentation, and 211.68(a) requires a calibration program; that test instruments used in a stage
            must be in calibration is read from them, not stated (D19: recommendation). An as-found failure at any
            calibration during the execution, or at the first one after it, means the instrument may have been out
            of tolerance while used, unless its impact was assessed (D10). Stages still in execution are not
            evaluated.
    """
    c.e1_e3()                                                                     # 1. (V10 for instrument ids)
    cals = {inst["instrument_id"]: inst["calibrations"] for inst in c["instruments"]}
    x = [(i, s, inst) for i in c["items"] for s in i["stages"]                    # 2.
         if s["execution_start_date"] is not None and s["execution_end_date"] is not None
         for inst in sorted(s["instrument_ids"])]
    if not x:
        raise _NotApplicable()
    findings = []
    for i, s, inst in x:
        start, end = s["execution_start_date"], s["execution_end_date"]
        covered = any(cal["as_left_result"] == "pass" and cal["calibrated_on"] <= start   # 3.
                      and end <= cal["valid_until"] for cal in cals[inst])
        after = [cal["calibrated_on"] for cal in cals[inst] if cal["calibrated_on"] > end]  # 4.
        t = min(after) if after else None
        w = [cal for cal in cals[inst] if cal["calibrated_on"] > start and (t is None or cal["calibrated_on"] <= t)]
        doubt = any(cal["as_found_result"] == "fail" and cal["impact_assessed"] is False for cal in w)
        if not covered or doubt:                                                  # 5.
            findings.append(f"{i['item_id']}/{s['stage_id']}/{inst}")
    return _from_findings(c.spec, findings)                                       # 6.


# ===================== Requalification =====================

@_register(Spec("A15-RQ-01", "requalification_due", MANDATORY, {
    "items": ("item_id", "item_class", "gmp_use_since", "last_requalification_date"),
    "evaluation_date": None}, parameters=["requalification_interval_days_by_class"], extra=["due_dates"]))
def requalification_due(c: _Ctx) -> dict:
    """A15-RQ-01: Each item in GMP use is requalified or periodically evaluated within the interval for its class
    
    Severity: mandatory. Decision name: requalification_due. Type: open_norm_parameterised, form interval.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 4.1 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Equipment, facilities, utilities and systems are evaluated at an appropriate frequency to confirm they
                remain in a state of control
        A15 4.2 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Where requalification is performed at a specific time period, the period is justified and the criteria
                for evaluation defined; small changes over time are assessed
        FDA-PV IV.D [strength: must; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            Stage 3 continued process verification: continual assurance that the process remains in a state of
                control during commercial manufacture; an ongoing program to collect and analyse product and process
                data relating to product quality must be established; data should be statistically trended and
                reviewed by trained personnel, and the quality unit should review the information; a statistician or
                person trained in statistical process control is recommended to develop the data collection plan;
                monitoring and sampling at the level established during process qualification are recommended until
                sufficient data give significant variability estimates, then adjusted; a description of a planned
                change, a justified rationale, an implementation plan and quality unit approval before
                implementation must be documented; qualification status of facility, utilities and equipment must be
                maintained through routine monitoring, maintenance and calibration, and qualification data should be
                assessed periodically to determine whether, and to what extent, requalification should be performed
    
    Register rule (register/annex15.yaml):
        1. E1-E2.
        2. U = items with in_gmp_use. U is empty -> not_applicable.
        3. E3. The needed keys of requalification_interval_days_by_class are the item_class values of the items in U.
        4. For each item i in U: base = last_requalification_date if not null, otherwise gmp_use_since (IC-06);
           due_date = base + requalification_interval_days_by_class[item_class] calendar days. If any due_date would be after
           9999-12-31 -> invalid_input (value_ranges.date_arithmetic).
        5. due_dates = {id: item_id, due_date} for every item in U. findings = item_id of every item with evaluation_date > due_date.
        6. findings empty -> compliant; otherwise non_compliant.
        7. due_dates is the empty list on every outcome other than compliant and non_compliant.
    
    Gate decisions that shaped this rule:
        D5 [gate decision, decided by Steven on 2026-12-17]: A a requalification or a documented periodic evaluation
            (A15 4.1 'evaluated'); base gmp_use_since; last_requalification_date is authoritative (IC-14)
        D33 [gate decision, decided by Steven on 2026-12-18]: A ignore it (a needed key with null still counts as
            lacking -> parameter_missing)
    
    Interpretations:
        IC-06 [interpretation]: Without a previous requalification or review, an interval counts from the start of
            use: items[].gmp_use_since (A15-RQ-01) or processes[].commercial_since (A15-OV-02). A previous event
            dated before that start still counts as the base. Objects not yet in use are not evaluated.
        A15-RQ-01 [interpretation]: "Appropriate frequency" (A15 4.1) and "justified period" (A15 4.2) are made
            concrete by a company interval per equipment class. A documented periodic evaluation counts like a
            requalification (D5). A class that no item in U has may be given with the value null; it is ignored (V8,
            D33).
    """
    c.e1_e2()                                                                     # 1.
    evaluation = c["evaluation_date"]
    u = [i for i in c["items"] if in_gmp_use(i, evaluation)]                      # 2.
    if not u:
        raise _NotApplicable()
    c.e3(needed_keys=frozenset(i["item_class"] for i in u))                       # 3.
    intervals = c.params["requalification_interval_days_by_class"]
    due = {}
    for i in u:                                                                   # 4. (IC-06)
        base = i["last_requalification_date"] if i["last_requalification_date"] is not None else i["gmp_use_since"]
        due[i["item_id"]] = _add_days(base, intervals[i["item_class"]])
    due_dates = _due_dates(due.items())                                           # 5.
    findings = [iid for iid, d in due.items() if evaluation > d]
    return _from_findings(c.spec, findings, due_dates=due_dates)                  # 6. 7. (extra output empty on other outcomes)


# ===================== Process validation =====================

@_register(Spec("A15-PV-01", "validated_before_release", MANDATORY, {
    "processes": ("process_id", "validation_report_approved_date", "concurrent_validation_approved_date"),
    "batches": ("batch_id", "process_id", "manufactured_on", "released_on", "ppq_batch"),
    "evaluation_date": None}))
def validated_before_release(c: _Ctx) -> dict:
    """A15-PV-01: A commercial batch is released only when its process validation is approved, or under pre-defined concurrent validation
    
    Severity: mandatory. Decision name: validated_before_release. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 5.3 [strength: must; verified against source/official/annex15_2015.txt (2026-12-18)]
            Processes may be developed by a traditional or a continuous verification approach; irrespective of the
                approach, processes must be shown to be robust and to ensure consistent product quality before any
                product is released to the market; processes using the traditional approach should undergo a
                prospective validation programme, wherever possible, before certification of the product;
                retrospective validation is no longer an acceptable approach
        A15 5.14 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Where validation batches are released to the market, this is pre-defined; the conditions under which
                they are produced comply fully with GMP, the validation acceptance criteria, any continuous process
                verification criteria (if used) and the marketing authorisation or clinical trial authorisation
        A15 5.16 [strength: must; verified against source/official/annex15_2015.txt (2026-12-18)]
            Concurrent validation: in exceptional circumstances, where there is a strong benefit–risk ratio for the
                patient, it may be acceptable not to complete a validation programme before routine production
                starts, and concurrent validation could be used; the decision to carry out concurrent validation
                must be justified, documented in the VMP for visibility and approved by authorised personnel
        A15 5.17 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Where concurrent validation is used, there are sufficient data to conclude that each batch is uniform
                and meets the acceptance criteria; results and conclusion are documented and available to the QP
                before certification of the batch
        A15 GL-concurrent-validation [strength: definition; verified against source/official/annex15_2015.txt (2026-12-18)]
            Validation carried out in exceptional circumstances, justified on significant patient benefit, where the
                validation protocol is executed concurrently with commercialisation of the validation batches
        FDA-PV IV.C [strength: must; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            Stage 2 process qualification: the process design is evaluated to determine whether it is capable of
                reproducible commercial manufacture; two elements: facility design with qualification of equipment
                and utilities, and process performance qualification (PPQ); CGMP-compliant procedures must be
                followed during stage 2; successful completion of stage 2 is necessary before commercial
                distribution; products manufactured during this stage, if acceptable, can be released for
                distribution
        FDA-PV IV.C.2 [strength: must; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            Process performance qualification (PPQ) combines the qualified facility, utilities and equipment with
                trained personnel, the commercial process, control procedures and components to produce commercial
                batches; a manufacturer must successfully complete PPQ before commercial distribution; commercial
                distribution is supported by data from commercial-scale batches
        FDA-PV IV.C.4 [strength: must; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            Execution of the PPQ protocol should not begin until it has been reviewed and approved by all
                appropriate departments, including the quality unit (recommendation); departures from the protocol
                must be made according to established procedure or protocol provisions, and must be justified and
                approved by all appropriate departments and the quality unit before implementation; the commercial
                process and routine procedures must be followed, PPQ lots being made under normal conditions by the
                personnel routinely expected to do so; a report prepared in a timely manner after completion
                discusses and cross-references the protocol, summarises and analyses the data, evaluates unexpected
                observations, discusses all nonconformances (deviations, aberrant test results), describes
                corrective actions, states a clear conclusion on whether the process met the protocol conditions and
                is in a state of control, and includes department and quality unit review and approval
        FDA-PV V [strength: must; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            Concurrent release of PPQ batches (release before complete execution of the protocol) is expected to be
                used rarely, for example for infrequently used processes (limited demand, short half-life products)
                or medically necessary drugs made in coordination with FDA to alleviate short supply; circumstances
                and rationale should be fully described in the PPQ protocol; any lot released concurrently must
                comply with all CGMPs, regulatory approval requirements and PPQ protocol lot release criteria;
                concurrent release should be accompanied by oversight of the distributed batch for rapid customer
                feedback; concurrently released lots must be assessed in light of any negative PPQ finding and
                appropriate corrective action must be taken; evaluation of each batch for the stability program is
                recommended
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. B = batches with released_on != null. B is empty -> not_applicable.
        3. For each batch b in B, with process p: b is valid when (p.validation_report_approved_date != null and
           p.validation_report_approved_date <= b.released_on), or (b.ppq_batch == true and p.concurrent_validation_approved_date != null
           and p.concurrent_validation_approved_date <= b.manufactured_on).
        4. findings = batch_id of every batch in B that is not valid.
        5. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D8 [gate decision, decided by Steven on 2026-12-17]: A on or before manufactured_on of the batch
            (pre-defined, A15 5.14, FDA-PV V)
    
    Interpretations:
        A15-PV-01 [interpretation]: Concurrent release is accepted only for validation (PPQ) batches and only when
            the concurrent-validation decision was approved before the batch was made, so the release was
            pre-defined (A15 5.14, 5.16, FDA-PV V; D8). A15 5.16 itself allows not completing the validation
            programme before routine production; that the batches are commercialised before completion is read from
            the glossary term concurrent validation and A15 5.17 (certification by the QP). Whether that decision is
            justified, and whether the data were available to the QP (A15 5.17), is QA's judgement. Not checked:
            conventions.not_checked N1, N2.
    """
    c.e1_e3()                                                                     # 1.
    b_set = [b for b in c["batches"] if b["released_on"] is not None]             # 2.
    if not b_set:
        raise _NotApplicable()
    proc = {p["process_id"]: p for p in c["processes"]}
    findings = []
    for b in b_set:                                                               # 3.
        p = proc[b["process_id"]]
        valid = ((p["validation_report_approved_date"] is not None
                  and p["validation_report_approved_date"] <= b["released_on"])
                 or (b["ppq_batch"] is True and p["concurrent_validation_approved_date"] is not None
                     and p["concurrent_validation_approved_date"] <= b["manufactured_on"]))
        if not valid:                                                             # 4.
            findings.append(b["batch_id"])
    return _from_findings(c.spec, findings)                                       # 5.


@_register(Spec("A15-PV-02", "validation_items_qualified", MANDATORY, {
    "processes": ("process_id", "item_ids", "validation_start_date"),
    "items": ("item_id", "pq_required", "pq_with_process_validation", ("stages", _QUALIFIED_ON_STAGE_FIELDS)),
    "evaluation_date": None}))
def validation_items_qualified(c: _Ctx) -> dict:
    """A15-PV-02: Equipment, facilities and utilities used for process validation are qualified before validation starts
    
    Severity: mandatory. Decision name: validation_items_qualified. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 5.9 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Equipment, facilities, utilities and systems used for process validation are qualified; test methods are
                validated for their intended use
        A15 3.13 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            PQ normally follows the successful completion of IQ and OQ; in some cases it may be performed together
                with OQ or with process validation
        FDA-PV IV.C.1 [strength: must; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            Facility design and qualification of utilities and equipment precede PPQ and commercial-scale
                manufacture; a qualification plan covers studies, acceptance criteria, timing, responsibilities and
                approval procedures; the quality unit reviews and approves the qualification plan and report
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. P = processes with validation_start_date != null. P is empty -> not_applicable.
        3. findings = "process_id/item_id" for every process p in P and every item i in p.item_ids with
           qualified_on(i, p.validation_start_date, pv_level(i)) == false.
        4. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D2 [gate decision, decided by Steven on 2026-12-17]: A PQ unless the company marks the item pq_required ==
            false (OQ is then final)
        D20 [gate decision, decided by Steven on 2026-12-17]: A stages carry cycle_id, cycle_type and superseded;
            order checked within a cycle; the initial cycle must be complete, requalification and post_change cycles
            may be partial (a level no active stage of the cycle covers counts as satisfied); qualification for
            first use judged on the initial cycle
        D21 [gate decision, decided by Steven on 2026-12-17]: A item flag pq_with_process_validation: such items
            need IQ and OQ at validation start and at gmp_use_since, and PQ by the first commercial release, where a
            PPQ batch released under an approved concurrent decision does not count as that release; after a change,
            their PPQ batches are compared with the requalification approval at release, except PPQ batches released
            under an approved concurrent decision
        D29 [gate decision, decided by Steven on 2026-12-17]: A only to the initial cycle; requalification and
            post_change cycles may combine OQ and PQ in one stage
    
    Interpretations:
        A15-PV-02 [interpretation]: An item whose PQ is performed together with process validation (A15 3.13, D21)
            needs IQ and OQ at validation start. Validation of test methods (A15 5.9, second half) is not in the
            export (A15-TM-01).
    """
    c.e1_e3()                                                                     # 1.
    p_set = [p for p in c["processes"] if p["validation_start_date"] is not None]  # 2.
    if not p_set:
        raise _NotApplicable()
    items = {i["item_id"]: i for i in c["items"]}
    findings = [f"{p['process_id']}/{iid}" for p in p_set for iid in sorted(p["item_ids"])  # 3.
                if not qualified_on(items[iid], p["validation_start_date"], pv_level(items[iid]))]
    return _from_findings(c.spec, findings)                                       # 4.


@_register(Spec("A15-PV-03", "validation_protocol_before_start", MANDATORY, {
    "processes": ("process_id", "validation_protocol_approved_date", "validation_start_date"),
    "evaluation_date": None}))
def validation_protocol_before_start(c: _Ctx) -> dict:
    """A15-PV-03: Process validation starts only under a protocol approved on or before its start
    
    Severity: mandatory. Decision name: validation_protocol_before_start. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 5.21 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            A process validation protocol defines the critical process parameters (CPPs), critical quality
                attributes (CQAs) and associated acceptance criteria, based on development data or documented
                process knowledge
        A15 2.2 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            All documents generated during qualification and validation are approved and authorised by appropriate
                personnel as defined in the quality system
        A15 2.7 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Significant changes to an approved protocol during execution (acceptance criteria, operating parameters)
                are documented as a deviation and scientifically justified
        FDA-PV IV.C.3 [strength: recommendation; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            A written PPQ protocol specifying the manufacturing conditions, controls, testing and expected outcomes
                is essential; recommended elements: manufacturing conditions (operating parameters, processing
                limits, component inputs), data to be collected and how and when it is evaluated, tests and
                acceptance criteria for each significant processing step, sampling plan giving statistical
                confidence within and between batches, criteria and performance indicators including statistical
                methods and provision for deviations and nonconforming data (data not excluded without a documented,
                science-based justification), facility, utility, equipment, training and material source
                qualification if not previously done, status of analytical method validation, and review and
                approval of the protocol by appropriate departments and the quality unit
        FDA-PV IV.C.4 [strength: must; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            Execution of the PPQ protocol should not begin until it has been reviewed and approved by all
                appropriate departments, including the quality unit (recommendation); departures from the protocol
                must be made according to established procedure or protocol provisions, and must be justified and
                approved by all appropriate departments and the quality unit before implementation; the commercial
                process and routine procedures must be followed, PPQ lots being made under normal conditions by the
                personnel routinely expected to do so; a report prepared in a timely manner after completion
                discusses and cross-references the protocol, summarises and analyses the data, evaluates unexpected
                observations, discusses all nonconformances (deviations, aberrant test results), describes
                corrective actions, states a clear conclusion on whether the process met the protocol conditions and
                is in a state of control, and includes department and quality unit review and approval
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. P = processes with validation_start_date != null. P is empty -> not_applicable.
        3. findings = process_id of every process in P with validation_protocol_approved_date == null or
           validation_protocol_approved_date > validation_start_date.
        4. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D34 [gate decision, decided by Steven on 2026-12-18]: A mandatory, with A15 2.2 and A15 2.7 added to the
            source and the reading stated in the interpretation
    
    Interpretations:
        A15-PV-03 [interpretation]: Mandatory reading (D34). A15 5.21 requires a process validation protocol to be
            prepared, A15 2.2 requires every qualification and validation document to be approved, and A15 2.7
            speaks of changes to "the approved protocol during execution": together they require the protocol to be
            approved before execution starts. FDA-PV IV.C.4 says the same as a recommendation ("should not begin");
            on its own it would give recommendation_not_met.
    """
    c.e1_e3()                                                                     # 1.
    p_set = [p for p in c["processes"] if p["validation_start_date"] is not None]  # 2.
    if not p_set:
        raise _NotApplicable()
    findings = [p["process_id"] for p in p_set                                    # 3.
                if p["validation_protocol_approved_date"] is None
                or p["validation_protocol_approved_date"] > p["validation_start_date"]]
    return _from_findings(c.spec, findings)                                       # 4.


# ===================== Ongoing / continued process verification =====================

@_register(Spec("A15-OV-01", "cpv_plan_approved", MIXED, {
    "processes": ("process_id", "commercial_since", "cpv_plan_approved_date"),
    "evaluation_date": None}))
def cpv_plan_approved(c: _Ctx) -> dict:
    """A15-OV-01: Each commercial process has an approved ongoing process verification plan (timely from the start of commercial supply)
    
    Severity: mixed. Decision name: cpv_plan_approved. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 5.31 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Ongoing process verification is conducted under an approved protocol or equivalent documents, with a
                corresponding report documenting the results; statistical tools are used, where appropriate, to
                support conclusions on variability and capability
        FDA-PV IV.D [strength: must; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            Stage 3 continued process verification: continual assurance that the process remains in a state of
                control during commercial manufacture; an ongoing program to collect and analyse product and process
                data relating to product quality must be established; data should be statistically trended and
                reviewed by trained personnel, and the quality unit should review the information; a statistician or
                person trained in statistical process control is recommended to develop the data collection plan;
                monitoring and sampling at the level established during process qualification are recommended until
                sufficient data give significant variability estimates, then adjusted; a description of a planned
                change, a justified rationale, an implementation plan and quality unit approval before
                implementation must be documented; qualification status of facility, utilities and equipment must be
                maintained through routine monitoring, maintenance and calibration, and qualification data should be
                assessed periodically to determine whether, and to what extent, requalification should be performed
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. P = processes with commercial_since != null and commercial_since <= evaluation_date. P is empty -> not_applicable.
        3. findings_mandatory = process_id of every process in P with cpv_plan_approved_date == null.
        4. findings_recommendation = process_id of every process in P with cpv_plan_approved_date != null and
           cpv_plan_approved_date > commercial_since.
        5. findings_mandatory not empty -> non_compliant; otherwise findings_recommendation not empty -> recommendation_not_met;
           otherwise compliant.
    
    Gate decisions that shaped this rule:
        D9 [gate decision, decided by Steven on 2026-12-17]: A plan approved on or before evaluation_date is
            mandatory; approval after commercial_since is a recommendation finding (mixed)
        D19 [gate decision, decided by Steven on 2026-12-17]: B interpretations, the cleaning limit module and
            analyst-added parameters as recommendation (A15-QS-05, A15-QS-06, A15-CL-06, A15-CM-01, A15-CM-02,
            A15-CM-03), A15-OV-01 mixed, all others mandatory with the reasons in conventions.severity S5
    
    Interpretations:
        A15-OV-01 [interpretation]: A15 5.31 requires an approved protocol for ongoing verification but no date; a
            plan approved after the start of commercial supply is reported as a recommendation (D9), so legacy
            processes can become compliant on the mandatory part.
    """
    c.e1_e3()                                                                     # 1.
    p_set = [p for p in c["processes"]                                            # 2.
             if p["commercial_since"] is not None and p["commercial_since"] <= c["evaluation_date"]]
    if not p_set:
        raise _NotApplicable()
    mandatory = [p["process_id"] for p in p_set if p["cpv_plan_approved_date"] is None]  # 3.
    recommendation = [p["process_id"] for p in p_set                              # 4.
                      if p["cpv_plan_approved_date"] is not None
                      and p["cpv_plan_approved_date"] > p["commercial_since"]]
    if mandatory:                                                                 # 5.
        return _result(c.spec, NON_COMPLIANT, mandatory, recommendation)
    if recommendation:
        return _result(c.spec, RECOMMENDATION_NOT_MET, (), recommendation)
    return _result(c.spec, COMPLIANT)


@_register(Spec("A15-OV-02", "cpv_review_due", MANDATORY, {
    "processes": ("process_id", "commercial_since", "last_cpv_review_date"),
    "evaluation_date": None}, parameters=["cpv_review_interval_days"], extra=["due_dates"]))
def cpv_review_due(c: _Ctx) -> dict:
    """A15-OV-02: Ongoing process verification data are reviewed at least every cpv_review_interval_days
    
    Severity: mandatory. Decision name: cpv_review_due. Type: open_norm_parameterised, form interval.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 5.29 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Manufacturers monitor product quality to ensure a state of control is maintained throughout the life
                cycle, with relevant process trends evaluated
        FDA-PV IV.D [strength: must; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            Stage 3 continued process verification: continual assurance that the process remains in a state of
                control during commercial manufacture; an ongoing program to collect and analyse product and process
                data relating to product quality must be established; data should be statistically trended and
                reviewed by trained personnel, and the quality unit should review the information; a statistician or
                person trained in statistical process control is recommended to develop the data collection plan;
                monitoring and sampling at the level established during process qualification are recommended until
                sufficient data give significant variability estimates, then adjusted; a description of a planned
                change, a justified rationale, an implementation plan and quality unit approval before
                implementation must be documented; qualification status of facility, utilities and equipment must be
                maintained through routine monitoring, maintenance and calibration, and qualification data should be
                assessed periodically to determine whether, and to what extent, requalification should be performed
    
    Register rule (register/annex15.yaml):
        1. E1-E2.
        2. P = processes with commercial_since != null and commercial_since <= evaluation_date. P is empty -> not_applicable.
        3. E3.
        4. For each process p in P: base = last_cpv_review_date if not null, otherwise commercial_since (IC-06);
           due_date = base + cpv_review_interval_days calendar days. If any due_date would be after 9999-12-31 -> invalid_input.
        5. due_dates = {id: process_id, due_date} for every process in P. findings = process_id of every process with evaluation_date > due_date.
        6. findings empty -> compliant; otherwise non_compliant.
        7. due_dates is the empty list on every outcome other than compliant and non_compliant.
    
    Gate decisions that shaped this rule:
        D9 [gate decision, decided by Steven on 2026-12-17]: A plan approved on or before evaluation_date is
            mandatory; approval after commercial_since is a recommendation finding (mixed)
    
    Interpretations:
        IC-06 [interpretation]: Without a previous requalification or review, an interval counts from the start of
            use: items[].gmp_use_since (A15-RQ-01) or processes[].commercial_since (A15-OV-02). A previous event
            dated before that start still counts as the base. Objects not yet in use are not evaluated.
        A15-OV-02 [interpretation]: Review of the collected data: FDA-PV IV.D (data statistically trended and
            reviewed) and A15 5.29 (trends evaluated) give no interval; the company sets it. The periodic review of
            the extent and frequency of the programme itself (A15 5.30) is A15-OV-04. The Product Quality Review
            (A15 5.32, EudraLex Part I 1.10) is out of scope.
    """
    c.e1_e2()                                                                     # 1.
    evaluation = c["evaluation_date"]
    p_set = [p for p in c["processes"]                                            # 2.
             if p["commercial_since"] is not None and p["commercial_since"] <= evaluation]
    if not p_set:
        raise _NotApplicable()
    c.e3()                                                                        # 3.
    due = {}
    for p in p_set:                                                               # 4. (IC-06)
        base = p["last_cpv_review_date"] if p["last_cpv_review_date"] is not None else p["commercial_since"]
        due[p["process_id"]] = _add_days(base, c.params["cpv_review_interval_days"])
    due_dates = _due_dates(due.items())                                           # 5.
    findings = [pid for pid, d in due.items() if evaluation > d]
    return _from_findings(c.spec, findings, due_dates=due_dates)                  # 6. 7. (extra output empty on other outcomes)


# ===================== Cleaning validation =====================

@_register(Spec("A15-CL-01", "cleaning_procedure_validated", MANDATORY, {
    "cleaning_procedures": ("procedure_id", "validated_products", "validated_item_ids",
                            "validation_report_approved_date"),
    "cleaning_events": ("event_id", "procedure_id", "item_id", "previous_product", "cleaned_on", "validation_run",
                        "cleaning_verified"),
    "items": ("item_id",),
    "products": ("product_id",),
    "evaluation_date": None}))
def cleaning_procedure_validated(c: _Ctx) -> dict:
    """A15-CL-01: Routine cleaning uses a procedure validated for the previous product and the item, or is verified analytically
    
    Severity: mandatory. Decision name: cleaning_procedure_validated. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 10.1 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Cleaning validation is performed to confirm the effectiveness of any cleaning procedure for all product
                contact equipment; simulating agents may be used with appropriate scientific justification; where
                similar types of equipment are grouped together, a justification of the specific equipment selected
                for cleaning validation is expected
        A15 10.3 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Completing a cleaning validation programme may take time; verification with analytical testing after
                each batch may be needed for some products (for example investigational products), with enough data
                to conclude the equipment is clean and available for further use
        A15 10.10 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Where a worst-case product approach is used as a cleaning validation model, a scientific rationale is
                provided for the selection of the worst-case product and the impact of new products to the site is
                assessed; criteria for determining the worst case may include solubility, cleanability, toxicity and
                potency
        P211 211.67(b) [strength: must; verified against source/official/cfr21_211_selected.txt (2026-12-18)]
            Written procedures are established and followed for cleaning and maintenance of equipment, including
                utensils, used in manufacture, processing, packing or holding of a drug product
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. R = cleaning events with validation_run == false. R is empty -> not_applicable.
        3. An event e in R, with procedure p, is covered by validation when p.validation_report_approved_date != null,
           p.validation_report_approved_date <= e.cleaned_on, e.previous_product is in p.validated_products and e.item_id is in
           p.validated_item_ids.
        4. findings = event_id of every event in R that is not covered by validation and has cleaning_verified == false.
        5. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D18 [gate decision, decided by Steven on 2026-12-17]: A excluded from the routine cleaning checks
            (validation_run == true)
        D25 [gate decision, decided by Steven on 2026-12-17]: A an event is acceptable when the procedure is
            validated for the product and the item, or the cleaning was verified analytically
    
    Interpretations:
        IC-04 [interpretation]: Company determinations are inputs, never decided by the rules: item_class,
            pq_required, pq_with_process_validation, cycle_type, superseded, deviation classification,
            validated_products and validated_item_ids (including grouping, A15 10.1, 10.10), revalidation_required
            per impact, hbel_basis, the PDE and every dose, batch size and area of the cleaning limit module.
        A15-CL-01 [interpretation]: Worst-case grouping (A15 10.10) and equipment grouping (A15 10.1) are
            represented by validated_products and validated_item_ids; whether the worst-case product selection has a
            scientific rationale, and whether the specific equipment selected to represent a group is justified, is
            QA's judgement (IC-04). While a cleaning is not covered by validation, analytical verification of that
            cleaning is accepted (A15 10.3, D25); the text gives no time limit for this (conventions.not_checked
            N6). A new product on shared equipment is a finding until validated or verified.
    """
    c.e1_e3()                                                                     # 1.
    r = [e for e in c["cleaning_events"] if e["validation_run"] is False]         # 2.
    if not r:
        raise _NotApplicable()
    procs = {p["procedure_id"]: p for p in c["cleaning_procedures"]}
    findings = []
    for e in r:
        p = procs[e["procedure_id"]]
        covered = (p["validation_report_approved_date"] is not None               # 3.
                   and p["validation_report_approved_date"] <= e["cleaned_on"]
                   and e["previous_product"] in p["validated_products"]
                   and e["item_id"] in p["validated_item_ids"])
        if not covered and e["cleaning_verified"] is False:                       # 4.
            findings.append(e["event_id"])
    return _from_findings(c.spec, findings)                                       # 5.


def _validated_maximum(c: _Ctx, max_field: str, event_field: str, events) -> dict:
    """Shared step 3 of A15-CL-02, A15-CL-03 and A15-CL-04."""
    procs = {p["procedure_id"]: p for p in c["cleaning_procedures"]}
    findings = []
    for e in events:
        limit = procs[e["procedure_id"]][max_field]
        if limit is None or e[event_field] > limit:
            findings.append(e["event_id"])
    return _from_findings(c.spec, findings)


@_register(Spec("A15-CL-02", "dirty_hold_time", MANDATORY, {
    "cleaning_procedures": ("procedure_id", "validated_max_dirty_hold_minutes"),
    "cleaning_events": ("event_id", "procedure_id", "validation_run", "dirty_hold_minutes")}))
def dirty_hold_time(c: _Ctx) -> dict:
    """A15-CL-02: Dirty hold time of routine cleaning is within the validated maximum
    
    Severity: mandatory. Decision name: dirty_hold_time. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 10.8 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            The influence of the time between manufacture and cleaning and between cleaning and use is taken into
                account to define dirty and clean hold times for the cleaning process
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. R = cleaning events with validation_run == false. R is empty -> not_applicable.
        3. findings = event_id of every event in R whose procedure has validated_max_dirty_hold_minutes == null, or with
           dirty_hold_minutes > validated_max_dirty_hold_minutes of its procedure.
        4. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D11 [gate decision, decided by Steven on 2026-12-17]: B fields of cleaning_procedures in the export, taken
            from the cleaning validation report
        D18 [gate decision, decided by Steven on 2026-12-17]: A excluded from the routine cleaning checks
            (validation_run == true)
    
    Interpretations:
        A15-CL-02 [interpretation]: A hold time that is not established (null) cannot be met (A15 10.8 requires it
            to be defined).
    """
    c.e1_e3()                                                                     # 1.
    r = [e for e in c["cleaning_events"] if e["validation_run"] is False]         # 2.
    if not r:
        raise _NotApplicable()
    return _validated_maximum(c, "validated_max_dirty_hold_minutes", "dirty_hold_minutes", r)  # 3. 4.


@_register(Spec("A15-CL-03", "clean_hold_time", MANDATORY, {
    "cleaning_procedures": ("procedure_id", "validated_max_clean_hold_minutes"),
    "cleaning_events": ("event_id", "procedure_id", "validation_run", "clean_hold_minutes", "clean_hold_ended_by")}))
def clean_hold_time(c: _Ctx) -> dict:
    """A15-CL-03: Equipment is not used after its validated clean hold time
    
    Severity: mandatory. Decision name: clean_hold_time. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 10.8 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            The influence of the time between manufacture and cleaning and between cleaning and use is taken into
                account to define dirty and clean hold times for the cleaning process
        P211 211.67(b)(5) [strength: must; verified against source/official/cfr21_211_selected.txt (2026-12-18)]
            The procedures include protection of clean equipment from contamination prior to use
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. R = cleaning events with validation_run == false and clean_hold_ended_by == use. R is empty -> not_applicable.
        3. findings = event_id of every event in R whose procedure has validated_max_clean_hold_minutes == null, or with
           clean_hold_minutes > validated_max_clean_hold_minutes of its procedure.
        4. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D11 [gate decision, decided by Steven on 2026-12-17]: B fields of cleaning_procedures in the export, taken
            from the cleaning validation report
        D18 [gate decision, decided by Steven on 2026-12-17]: A excluded from the routine cleaning checks
            (validation_run == true)
        D24 [gate decision, decided by Steven on 2026-12-17]: A only use after an exceeded clean hold is a finding;
            re-cleaning is the control
    
    Interpretations:
        A15-CL-03 [interpretation]: A clean hold that ended by re-cleaning is the intended control after expiry and
            is not a finding (D24). Holds not yet ended (clean_hold_minutes == null) are not evaluated.
    """
    c.e1_e3()                                                                     # 1.
    r = [e for e in c["cleaning_events"]                                          # 2.
         if e["validation_run"] is False and e["clean_hold_ended_by"] == "use"]
    if not r:
        raise _NotApplicable()
    return _validated_maximum(c, "validated_max_clean_hold_minutes", "clean_hold_minutes", r)  # 3. 4.


@_register(Spec("A15-CL-04", "campaign_length", MANDATORY, {
    "cleaning_procedures": ("procedure_id", "validated_max_campaign_batches"),
    "cleaning_events": ("event_id", "procedure_id", "validation_run", "campaign_batches")}))
def campaign_length(c: _Ctx) -> dict:
    """A15-CL-04: Campaign length before cleaning is within the validated maximum
    
    Severity: mandatory. Decision name: campaign_length. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 10.9 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Where campaign manufacture is carried out, the impact on ease of cleaning at the end of the campaign is
                considered, and the maximum length of a campaign (in time and/or number of batches) is the basis for
                cleaning validation
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. R = cleaning events with validation_run == false. R is empty -> not_applicable.
        3. findings = event_id of every event in R whose procedure has validated_max_campaign_batches == null, or with
           campaign_batches > validated_max_campaign_batches of its procedure.
        4. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D11 [gate decision, decided by Steven on 2026-12-17]: B fields of cleaning_procedures in the export, taken
            from the cleaning validation report
        D18 [gate decision, decided by Steven on 2026-12-17]: A excluded from the routine cleaning checks
            (validation_run == true)
    
    Interpretations:
        A15-CL-04 [interpretation]: Campaign length in number of batches only; a maximum duration in time is not
            checked (conventions.not_checked N4).
    """
    c.e1_e3()                                                                     # 1.
    r = [e for e in c["cleaning_events"] if e["validation_run"] is False]         # 2.
    if not r:
        raise _NotApplicable()
    return _validated_maximum(c, "validated_max_campaign_batches", "campaign_batches", r)  # 3. 4.


@_register(Spec("A15-CL-05", "cleaning_validation_runs", MANDATORY, {
    "cleaning_procedures": ("procedure_id", "validation_report_approved_date", "validation_runs_passed"),
    "evaluation_date": None}, parameters=["min_cleaning_validation_runs"]))
def cleaning_validation_runs(c: _Ctx) -> dict:
    """A15-CL-05: A validated cleaning procedure passed at least min_cleaning_validation_runs validation runs
    
    Severity: mandatory. Decision name: cleaning_validation_runs. Type: open_norm_parameterised.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 10.13 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            The cleaning procedure is performed an appropriate number of times, based on a risk assessment, and
                meets the acceptance criteria, to prove that the cleaning method is validated
    
    Register rule (register/annex15.yaml):
        1. E1-E2.
        2. V = procedures with validation_report_approved_date != null. V is empty -> not_applicable.
        3. E3.
        4. findings = procedure_id of every procedure in V with validation_runs_passed < min_cleaning_validation_runs.
        5. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule: none.
    
    Interpretations:
        A15-CL-05 [interpretation]: "An appropriate number of times, based on a risk assessment" (A15 10.13) is an
            open norm; the number is the company's. The 2015 text does not require the runs to be consecutive (the
            2001 version spoke of consecutive runs); runs that met the acceptance criteria are counted. No number
            (for example three) is assumed.
    """
    c.e1_e2()                                                                     # 1.
    v = [p for p in c["cleaning_procedures"] if p["validation_report_approved_date"] is not None]  # 2.
    if not v:
        raise _NotApplicable()
    c.e3()                                                                        # 3.
    findings = [p["procedure_id"] for p in v                                      # 4.
                if p["validation_runs_passed"] < c.params["min_cleaning_validation_runs"]]
    return _from_findings(c.spec, findings)                                       # 5.


@_register(Spec("A15-CL-06", "sampling_recovery", RECOMMENDATION, {
    "residue_results": ("result_id", "recovery_percent")}, parameters=["min_recovery_percent"]))
def sampling_recovery(c: _Ctx) -> dict:
    """A15-CL-06: Recovery of the sampling method is at least min_recovery_percent for every residue result
    
    Severity: recommendation [interpretation: severity recommendation, conventions.severity S2]. Decision name: sampling_recovery. Type: open_norm_parameterised.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 10.12 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Sampling is carried out by swabbing and/or rinsing or other means depending on the equipment; sampling
                materials and method do not influence the result; recovery is shown to be possible from all product
                contact materials sampled in the equipment with all sampling methods used
    
    Register rule (register/annex15.yaml):
        1. E1-E2.
        2. residue_results is empty -> not_applicable.
        3. E3.
        4. findings = result_id of every result with recovery_percent < min_recovery_percent (exact comparison).
        5. findings empty -> compliant; otherwise recommendation_not_met.
    
    Gate decisions that shaped this rule:
        D15 [gate decision, decided by Steven on 2026-12-17]: A JSON strings with at most 9 + 6 digits (V11), JSON
            numbers invalid
        D19 [gate decision, decided by Steven on 2026-12-17]: B interpretations, the cleaning limit module and
            analyst-added parameters as recommendation (A15-QS-05, A15-QS-06, A15-CL-06, A15-CM-01, A15-CM-02,
            A15-CM-03), A15-OV-01 mixed, all others mandatory with the reasons in conventions.severity S5
    
    Interpretations:
        A15-CL-06 [interpretation]: 'Recovery should be shown' (A15 10.12) is made concrete by a company minimum
            (origin added_by_analyst; D19: recommendation).
    """
    c.e1_e2()                                                                     # 1.
    if not c["residue_results"]:                                                  # 2.
        raise _NotApplicable()
    c.e3()                                                                        # 3.
    minimum = Fraction(c.params["min_recovery_percent"])
    findings = [r["result_id"] for r in c["residue_results"] if r["recovery_percent"] < minimum]  # 4. exact
    return _from_findings(c.spec, findings)                                       # 5.


# ===================== Cleaning limits: company method CM-1 =====================

_LIMIT_FIELDS = ("limit_id", "previous_product", "next_product", "shared_surface_area_cm2", "recorded_limit_ug_per_cm2")
_PRODUCT_FIELDS = ("product_id", "hbel_basis", "pde_mg_per_day", "min_batch_size_kg", "max_daily_dose_mg")


@_register(Spec("A15-CM-01", "cleaning_limit_calculation", RECOMMENDATION, {
    "cleaning_limits": _LIMIT_FIELDS,
    "products": _PRODUCT_FIELDS}, extra=["calculated_limits"]))
def cleaning_limit_calculation(c: _Ctx) -> dict:
    """A15-CM-01: Every cleaning limit is documented and, for a PDE basis, not higher than the calculated limit (company method CM-1)
    
    Severity: recommendation [interpretation: severity recommendation, conventions.severity S2]. Decision name: cleaning_limit_calculation. Type: calculation_check, form company_method.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 10.6 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Limits for the carry-over of product residues are based on a toxicological evaluation; the justification
                for the selected limits is documented in a risk assessment with all supporting references; limits
                are established for the removal of cleaning agents used; acceptance criteria consider the potential
                cumulative effect of multiple items of equipment in the equipment train
        A15 10.6.1 [strength: may; verified against source/official/annex15_2015.txt (2026-12-18)]
            Therapeutic macromolecules and peptides are known to degrade and denature when exposed to pH extremes
                and/or heat and may become pharmacologically inactive; a toxicological evaluation may therefore not
                be applicable in these circumstances
        A15 10.11 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Cleaning validation protocols specify or reference the locations to be sampled, the rationale for their
                selection and the acceptance criteria
        HBEL 1 [strength: may; verified against source/official/ema_hbel_2014.txt (2026-12-18)]
            Introduction: risk of cross-contamination in shared facilities; a more scientific, case-by-case approach
                is warranted; the guideline recommends an approach to set threshold levels, which can be used as a
                risk identification tool and also to justify carry-over limits used in cleaning validation; its
                general principles could be applied to active pharmaceutical ingredients where required; deviation
                from the main approach can be accepted if adequately justified
        HBEL 5.3 [strength: should; verified against source/official/ema_hbel_2014.txt (2026-12-18)]
            Therapeutic macromolecules and peptides: PDE limits for the active and intact product may not be
                required because they degrade and denature under cleaning conditions; cross-contamination routes are
                still assessed case by case
        HBEL-QA Q6 [strength: should; verified against source/official/ema_hbel_qa_2018.txt (2026-12-18)]
            The EMA guideline may be used to justify cleaning limits but is not intended to set cleaning limits at
                the level of the calculated HBEL; for existing products, historically used cleaning limits should be
                retained and can be considered alert limits if, given cleaning process capability, they give
                sufficient assurance that excursions above the HBEL are prevented; a similar process applies to
                products introduced into a facility for the first time; results above the alert limit should trigger
                an investigation and, where appropriate, corrective action; repeated excursions indicating that the
                cleaning method is not in control are not acceptable; statistical methods may be used
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. cleaning_limits is empty -> not_applicable.
        3. L = cleaning limits whose previous_product has hbel_basis == pde. For each limit in L: maco_mg = F1 (exact);
           limit_ug_per_cm2 = F2 (conventions.company_methods CM-1, arithmetic R1-R2).
        4. calculated_limits = {limit_id, maco_mg: round_down_3sf(maco_mg), limit_ug_per_cm2} for every limit in L, values written as R3.
        5. findings = limit_id of every limit in L with recorded_limit_ug_per_cm2 == null or recorded_limit_ug_per_cm2 > limit_ug_per_cm2,
           and of every limit whose previous_product has hbel_basis == inactivation_justified and recorded_limit_ug_per_cm2 == null.
        6. findings empty -> compliant; otherwise recommendation_not_met.
        7. calculated_limits is the empty list on every outcome other than compliant and recommendation_not_met.
    
    Gate decisions that shaped this rule:
        D12 [gate decision, decided by Steven on 2026-12-17]: A executable as company method CM-1 (F1-F7), labelled
            as such in every report
        D14 [gate decision, decided by Steven on 2026-12-17]: A F2 rounded down to 3 significant figures, then F4/F5
            rounded down again (double rounding), decisions against the rounded sample limit, results exact (R1-R5)
        D15 [gate decision, decided by Steven on 2026-12-17]: A JSON strings with at most 9 + 6 digits (V11), JSON
            numbers invalid
        D17 [gate decision, decided by Steven on 2026-12-17]: A hbel_basis inactivation_justified: no PDE
            calculation, but a recorded company limit is required; without it the limit and every result against it
            are findings
        D19 [gate decision, decided by Steven on 2026-12-17]: B interpretations, the cleaning limit module and
            analyst-added parameters as recommendation (A15-QS-05, A15-QS-06, A15-CL-06, A15-CM-01, A15-CM-02,
            A15-CM-03), A15-OV-01 mixed, all others mandatory with the reasons in conventions.severity S5
        D26 [gate decision, decided by Steven on 2026-12-17]: A finding in A15-CM-01; A15-CM-02 applies the
            calculated limit F2 and reports limit_source calculated
        D27 [gate decision, decided by Steven on 2026-12-17]: A once per product in a products table (consistency by
            construction)
    
    Interpretations:
        IC-08 [interpretation]: Cleaning limit formulas are a company method (conventions.company_methods CM-1,
            decision D12): no source in scope states them. The register implements them so the arithmetic is
            checked, and labels every such result as company method.
        A15-CM-01 [interpretation]: Company method (IC-08, D12): A15 10.6 requires limits based on a toxicological
            evaluation but gives no formula; the EMA guideline says the PDE can justify carry-over limits (HBEL 1)
            and the Q&A (Q6) says the guideline is not intended to set cleaning limits at the level of the
            calculated HBEL, and that historically used limits that prevent excursions above the HBEL should be
            retained (as alert limits), so a stricter recorded limit is compliant. A missing recorded limit is a
            finding (D26): the protocol must state acceptance criteria (A15 10.11). For an inactivated macromolecule
            or peptide (A15 10.6.1, HBEL 5.3) no PDE is calculated, but a company limit must still be recorded
            (D17). Severity recommendation while CM-1 is a company method (D19).
    
    Company methods (not regulation):
        CM-1 [company method]: approved at gate 2 (D12 = A, Steven, 2026-12-17): company method, not regulation
            F1: maco_mg = pde_mg_per_day(previous_product) * min_batch_size_kg(next_product) * 1000000 /
                max_daily_dose_mg(next_product) [mg; 1 kg = 1000000 mg]
            F2: limit_ug_per_cm2 = round_down_3sf(maco_mg * 1000 / shared_surface_area_cm2) [µg/cm2; 1 mg = 1000 µg;
                maco_mg exact]
            F3: applied_ug_per_cm2 and limit_source: hbel_basis(previous_product) == pde: F2 with source calculated
                if recorded_limit_ug_per_cm2 == null or F2 <= recorded, otherwise recorded with source recorded;
                hbel_basis == inactivation_justified: recorded with source recorded, no applied limit if recorded ==
                null
            F4: swab_limit_ug = round_down_3sf(applied_ug_per_cm2 * sampled_area_cm2) [µg per swab]
            F5: rinse_limit_ug_per_ml = round_down_3sf(applied_ug_per_cm2 * sampled_area_cm2 / rinse_volume_ml)
                [µg/mL]
            F6: corrected = value * 100 / min(recovery_percent, 100), value = loq if below_loq == true, otherwise
                measured [same unit as measured; exact, not rounded]
            F7: corrected_loq = loq * 100 / min(recovery_percent, 100) [exact]
            reported_maco: maco_mg reported as round_down_3sf(F1) (output only; F2 uses the exact F1)
    """
    c.e1_e3()                                                                     # 1.
    if not c["cleaning_limits"]:                                                  # 2.
        raise _NotApplicable()
    products = {p["product_id"]: p for p in c["products"]}
    l_set = [lim for lim in c["cleaning_limits"] if products[lim["previous_product"]]["hbel_basis"] == "pde"]
    calc = {}
    for lim in l_set:                                                             # 3. F1 exact, F2 (R1-R2)
        maco = _f1_maco_mg(products[lim["previous_product"]], products[lim["next_product"]])
        calc[lim["limit_id"]] = (maco, _f2_limit(maco, lim["shared_surface_area_cm2"]))
    calculated_limits = [{"limit_id": lid,                                        # 4. (R3)
                          "maco_mg": decimal_string(round_down_3sf(maco)),
                          "limit_ug_per_cm2": decimal_string(limit)}
                         for lid, (maco, limit) in sorted(calc.items())]
    findings = [lim["limit_id"] for lim in l_set                                  # 5.
                if lim["recorded_limit_ug_per_cm2"] is None
                or lim["recorded_limit_ug_per_cm2"] > calc[lim["limit_id"]][1]]
    findings += [lim["limit_id"] for lim in c["cleaning_limits"]
                 if products[lim["previous_product"]]["hbel_basis"] == "inactivation_justified"
                 and lim["recorded_limit_ug_per_cm2"] is None]
    return _from_findings(c.spec, findings, calculated_limits=calculated_limits)  # 6. 7. (extra output empty on other outcomes)


@_register(Spec("A15-CM-02", "residue_within_limit", RECOMMENDATION, {
    "cleaning_limits": _LIMIT_FIELDS,
    "products": _PRODUCT_FIELDS,
    "residue_results": ("result_id", "limit_id", "sample_type", "sampled_area_cm2", "rinse_volume_ml", "below_loq",
                        "measured", "loq", "recovery_percent")}, extra=["evaluated_results"]))
def residue_within_limit(c: _Ctx) -> dict:
    """A15-CM-02: Each residue result, corrected for recovery, is within its sample limit (company method CM-1)
    
    Severity: recommendation [interpretation: severity recommendation, conventions.severity S2]. Decision name: residue_within_limit. Type: calculation_check, form company_method.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 10.6 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Limits for the carry-over of product residues are based on a toxicological evaluation; the justification
                for the selected limits is documented in a risk assessment with all supporting references; limits
                are established for the removal of cleaning agents used; acceptance criteria consider the potential
                cumulative effect of multiple items of equipment in the equipment train
        A15 10.6.1 [strength: may; verified against source/official/annex15_2015.txt (2026-12-18)]
            Therapeutic macromolecules and peptides are known to degrade and denature when exposed to pH extremes
                and/or heat and may become pharmacologically inactive; a toxicological evaluation may therefore not
                be applicable in these circumstances
        A15 10.2 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            A visual check for cleanliness is an important part of the acceptance criteria but generally not
                acceptable alone; repeated cleaning and retesting until acceptable residue results are obtained is
                not an acceptable approach
        A15 10.12 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Sampling is carried out by swabbing and/or rinsing or other means depending on the equipment; sampling
                materials and method do not influence the result; recovery is shown to be possible from all product
                contact materials sampled in the equipment with all sampling methods used
        A15 9.1 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            All analytical test methods used in qualification, validation or cleaning exercises are validated with
                appropriate detection and quantification limits, where necessary (as in Part I Chapter 6)
        HBEL 1 [strength: may; verified against source/official/ema_hbel_2014.txt (2026-12-18)]
            Introduction: risk of cross-contamination in shared facilities; a more scientific, case-by-case approach
                is warranted; the guideline recommends an approach to set threshold levels, which can be used as a
                risk identification tool and also to justify carry-over limits used in cleaning validation; its
                general principles could be applied to active pharmaceutical ingredients where required; deviation
                from the main approach can be accepted if adequately justified
        HBEL 5.3 [strength: should; verified against source/official/ema_hbel_2014.txt (2026-12-18)]
            Therapeutic macromolecules and peptides: PDE limits for the active and intact product may not be
                required because they degrade and denature under cleaning conditions; cross-contamination routes are
                still assessed case by case
    
    Register rule (register/annex15.yaml):
        1. E1-E2. A result with sampled_area_cm2 > shared_surface_area_cm2 of its limit -> invalid_input.
        2. E3.
        3. residue_results is empty -> not_applicable.
        4. For each result r with limit l: applied_ug_per_cm2 and limit_source = F3 (conventions.company_methods CM-1). If F3 gives
           no applied limit (hbel_basis inactivation_justified and no recorded limit), "result_id/no_limit" of r is a finding.
        5. For each result r with an applied limit: sample_limit = F4 if sample_type == swab, F5 if sample_type == rinse;
           corrected = F6 and corrected_loq = F7 (exact, R1). "result_id/loq" of r is a finding when corrected_loq > sample_limit.
           "result_id/exceeds" of r is a finding when below_loq == false and corrected > sample_limit.
        6. evaluated_results = {result_id, sample_limit, corrected: round_up_3sf(corrected), limit_source} for every result with an
           applied limit, written as R3 and R5.
        7. findings empty -> compliant; otherwise recommendation_not_met.
        8. evaluated_results is the empty list on every outcome other than compliant and recommendation_not_met.
    
    Gate decisions that shaped this rule:
        D12 [gate decision, decided by Steven on 2026-12-17]: A executable as company method CM-1 (F1-F7), labelled
            as such in every report
        D13 [gate decision, decided by Steven on 2026-12-17]: A divide by recovery, recovery above 100 % counted as
            100 % (F6)
        D14 [gate decision, decided by Steven on 2026-12-17]: A F2 rounded down to 3 significant figures, then F4/F5
            rounded down again (double rounding), decisions against the rounded sample limit, results exact (R1-R5)
        D15 [gate decision, decided by Steven on 2026-12-17]: A JSON strings with at most 9 + 6 digits (V11), JSON
            numbers invalid
        D17 [gate decision, decided by Steven on 2026-12-17]: A hbel_basis inactivation_justified: no PDE
            calculation, but a recorded company limit is required; without it the limit and every result against it
            are findings
        D19 [gate decision, decided by Steven on 2026-12-17]: B interpretations, the cleaning limit module and
            analyst-added parameters as recommendation (A15-QS-05, A15-QS-06, A15-CL-06, A15-CM-01, A15-CM-02,
            A15-CM-03), A15-OV-01 mixed, all others mandatory with the reasons in conventions.severity S5
        D26 [gate decision, decided by Steven on 2026-12-17]: A finding in A15-CM-01; A15-CM-02 applies the
            calculated limit F2 and reports limit_source calculated
        D27 [gate decision, decided by Steven on 2026-12-17]: A once per product in a products table (consistency by
            construction)
        D28 [gate decision, decided by Steven on 2026-12-17]: A compared at the LOQ (corrected for recovery); a
            corrected LOQ above the sample limit is a finding
    
    Interpretations:
        IC-08 [interpretation]: Cleaning limit formulas are a company method (conventions.company_methods CM-1,
            decision D12): no source in scope states them. The register implements them so the arithmetic is
            checked, and labels every such result as company method.
        A15-CM-02 [interpretation]: Company method (IC-08, D12, D13, D14). The sample limit derives from the
            stricter of the calculated and the recorded limit per cm2 (F3); with no recorded limit the calculated
            one applies and limit_source says so (D26). A result below the LOQ is compared at the LOQ, and an LOQ
            that cannot show compliance is a finding (D28, A15 9.1). A result without any applicable limit is a
            finding, never silently accepted (D17; A15 10.2 requires acceptance criteria beyond a visual check).
            Recovery below the company minimum is reported by A15-CL-06; the correction is applied anyway.
    
    Company methods (not regulation):
        CM-1 [company method]: approved at gate 2 (D12 = A, Steven, 2026-12-17): company method, not regulation
            F1: maco_mg = pde_mg_per_day(previous_product) * min_batch_size_kg(next_product) * 1000000 /
                max_daily_dose_mg(next_product) [mg; 1 kg = 1000000 mg]
            F2: limit_ug_per_cm2 = round_down_3sf(maco_mg * 1000 / shared_surface_area_cm2) [µg/cm2; 1 mg = 1000 µg;
                maco_mg exact]
            F3: applied_ug_per_cm2 and limit_source: hbel_basis(previous_product) == pde: F2 with source calculated
                if recorded_limit_ug_per_cm2 == null or F2 <= recorded, otherwise recorded with source recorded;
                hbel_basis == inactivation_justified: recorded with source recorded, no applied limit if recorded ==
                null
            F4: swab_limit_ug = round_down_3sf(applied_ug_per_cm2 * sampled_area_cm2) [µg per swab]
            F5: rinse_limit_ug_per_ml = round_down_3sf(applied_ug_per_cm2 * sampled_area_cm2 / rinse_volume_ml)
                [µg/mL]
            F6: corrected = value * 100 / min(recovery_percent, 100), value = loq if below_loq == true, otherwise
                measured [same unit as measured; exact, not rounded]
            F7: corrected_loq = loq * 100 / min(recovery_percent, 100) [exact]
            reported_maco: maco_mg reported as round_down_3sf(F1) (output only; F2 uses the exact F1)
    """
    c.e1_e2()                                                                     # 1.
    limits = {lim["limit_id"]: lim for lim in c["cleaning_limits"]}
    for r in c["residue_results"]:
        if r["sampled_area_cm2"] > limits[r["limit_id"]]["shared_surface_area_cm2"]:
            raise _Invalid("sampled area larger than the shared surface area")
    c.e3()                                                                        # 2.
    if not c["residue_results"]:                                                  # 3.
        raise _NotApplicable()
    products = {p["product_id"]: p for p in c["products"]}
    findings = []
    evaluated = []
    for r in c["residue_results"]:
        applied, source = _f3_applied(limits[r["limit_id"]], products)            # 4. F3
        if applied is None:
            findings.append(f"{r['result_id']}/no_limit")
            continue
        if r["sample_type"] == "swab":                                            # 5. F4 / F5
            sample_limit = round_down_3sf(applied * r["sampled_area_cm2"])
        else:
            sample_limit = round_down_3sf(applied * r["sampled_area_cm2"] / r["rinse_volume_ml"])
        divisor = _recovery_divisor(r["recovery_percent"])
        value = r["loq"] if r["below_loq"] else r["measured"]
        corrected = value * PERCENT / divisor                                     # F6 (exact)
        corrected_loq = r["loq"] * PERCENT / divisor                              # F7 (exact)
        if corrected_loq > sample_limit:
            findings.append(f"{r['result_id']}/loq")
        if r["below_loq"] is False and corrected > sample_limit:
            findings.append(f"{r['result_id']}/exceeds")
        evaluated.append({"result_id": r["result_id"],                            # 6. (R3, R5)
                          "sample_limit": decimal_string(sample_limit),
                          "corrected": decimal_string(round_up_3sf(corrected)),
                          "limit_source": source})
    evaluated.sort(key=lambda e: e["result_id"])
    return _from_findings(c.spec, findings, evaluated_results=evaluated)          # 7. 8. (extra output empty on other outcomes)


@_register(Spec("A15-CM-03", "limit_matrix_complete", RECOMMENDATION, {
    "equipment_trains": ("train_id", "products"),
    "cleaning_limits": ("limit_id", "train_id", "previous_product", "next_product"),
    "products": ("product_id",)}))
def limit_matrix_complete(c: _Ctx) -> dict:
    """A15-CM-03: A cleaning limit exists for every ordered pair of distinct products on a shared equipment train
    
    Severity: recommendation [interpretation: severity recommendation, conventions.severity S2]. Decision name: limit_matrix_complete. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 10.6 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Limits for the carry-over of product residues are based on a toxicological evaluation; the justification
                for the selected limits is documented in a risk assessment with all supporting references; limits
                are established for the removal of cleaning agents used; acceptance criteria consider the potential
                cumulative effect of multiple items of equipment in the equipment train
        A15 10.10 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Where a worst-case product approach is used as a cleaning validation model, a scientific rationale is
                provided for the selection of the worst-case product and the impact of new products to the site is
                assessed; criteria for determining the worst case may include solubility, cleanability, toxicity and
                potency
        HBEL-QA Q1 [strength: should; verified against source/official/ema_hbel_qa_2018.txt (2026-12-18)]
            Health-based exposure limits (HBELs) are set for all medicinal products and reassessed over the product
                life cycle
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. X = triples (train_id, a, b) for every train and every ordered pair of distinct products a, b in its products (set).
           X is empty -> not_applicable.
        3. findings = "train_id/a/b" of every triple in X without a cleaning limit with the same train_id, previous_product == a
           and next_product == b.
        4. findings empty -> compliant; otherwise recommendation_not_met.
    
    Gate decisions that shaped this rule:
        D16 [gate decision, decided by Steven on 2026-12-17]: A a limit exists for every ordered pair of distinct
            products on the train (pair-wise method)
        D19 [gate decision, decided by Steven on 2026-12-17]: B interpretations, the cleaning limit module and
            analyst-added parameters as recommendation (A15-QS-05, A15-QS-06, A15-CL-06, A15-CM-01, A15-CM-02,
            A15-CM-03), A15-OV-01 mixed, all others mandatory with the reasons in conventions.severity S5
        D27 [gate decision, decided by Steven on 2026-12-17]: A once per product in a products table (consistency by
            construction)
    
    Interpretations:
        A15-CM-03 [interpretation]: When a product is added to a shared train, the new pairs have no limit until the
            company calculates them: the change becomes a finding (A15 10.10, impact of new products). Limits for
            pairs not on the train are ignored. Product ids resolve in products (D27). Recommendation: the pair-wise
            matrix is a method choice of the cleaning limit module (D16, D19).
    """
    c.e1_e3()                                                                     # 1.
    x = [(t["train_id"], a, b) for t in c["equipment_trains"]                     # 2.
         for a in sorted(t["products"]) for b in sorted(t["products"]) if a != b]
    if not x:
        raise _NotApplicable()
    have = {(lim["train_id"], lim["previous_product"], lim["next_product"]) for lim in c["cleaning_limits"]}
    findings = [f"{t}/{a}/{b}" for t, a, b in x if (t, a, b) not in have]         # 3.
    return _from_findings(c.spec, findings)                                       # 4.


# ===================== Change control =====================

@_register(Spec("A15-CC-01", "change_assessed_before_implementation", MANDATORY, {
    "changes": ("change_id", "assessment_date", "implementation_date",
                ("impacts", ("object_type", "object_id", "revalidation_required"))),
    "evaluation_date": None}))
def change_assessed_before_implementation(c: _Ctx) -> dict:
    """A15-CC-01: An implemented change was assessed for impact on validated status, per affected object, before implementation
    
    Severity: mandatory. Decision name: change_assessed_before_implementation. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 P [strength: must; verified against source/official/annex15_2015.txt (2026-12-18)]
            Principles of qualification and validation for the facilities, equipment, utilities and processes used
                to manufacture medicinal products; may also be used as optional supplementary guidance for active
                substances, without additional requirements to Part II; it is a GMP requirement that manufacturers
                control the critical aspects of their operations through qualification and validation over the life
                cycle of product and process; planned changes that may affect product quality should be formally
                documented and their impact on the validated status or control strategy assessed; computerised
                systems should be validated under Annex 11; ICH Q8–Q11 concepts and guidance should be taken into
                account
        A15 11.4 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Quality risk management is used to evaluate planned changes to determine the potential impact on product
                quality, the pharmaceutical quality system, documentation, validation, regulatory status,
                calibration, maintenance and any other system, to avoid unintended consequences and to plan any
                necessary process validation, verification or requalification
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. C = implemented changes. C is empty -> not_applicable.
        3. findings = change_id of every change in C with assessment_date == null, or assessment_date > implementation_date,
           or an impact with revalidation_required == null.
        4. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D6 [gate decision, decided by Steven on 2026-12-17]: A assessment and approval by the responsible persons
            (A15 11.4, 11.5) before implementation for every change; quality unit approval additionally before
            implementation of procedure changes (211.100(a))
        D7 [gate decision, decided by Steven on 2026-12-17]: A per affected object (changes[].impacts, each with its
            own approval date)
    
    Interpretations:
        IC-13 [interpretation]: Change impacts are assessed per affected object (D7): each impact states whether
            that item, process or cleaning procedure needs requalification or revalidation, and records its own
            approval date.
        A15-CC-01 [interpretation]: A change with an empty impacts list was assessed as affecting no validated
            object (IC-13).
    """
    c.e1_e3()                                                                     # 1.
    c_set = [ch for ch in c["changes"] if implemented(ch, c["evaluation_date"])]  # 2.
    if not c_set:
        raise _NotApplicable()
    findings = [ch["change_id"] for ch in c_set                                   # 3.
                if ch["assessment_date"] is None or ch["assessment_date"] > ch["implementation_date"]
                or any(i["revalidation_required"] is None for i in ch["impacts"])]
    return _from_findings(c.spec, findings)                                       # 4.


@_register(Spec("A15-CC-02", "change_approved_before_implementation", MANDATORY, {
    "changes": ("change_id", "change_approval_date", "implementation_date"),
    "evaluation_date": None}))
def change_approved_before_implementation(c: _Ctx) -> dict:
    """A15-CC-02: An implemented change was authorised by the responsible persons before implementation
    
    Severity: mandatory. Decision name: change_approved_before_implementation. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 11.5 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Changes are authorised and approved by the responsible persons or relevant functional personnel in
                accordance with the pharmaceutical quality system
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. C = implemented changes. C is empty -> not_applicable.
        3. findings = change_id of every change in C with change_approval_date == null or change_approval_date > implementation_date.
        4. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D6 [gate decision, decided by Steven on 2026-12-17]: A assessment and approval by the responsible persons
            (A15 11.4, 11.5) before implementation for every change; quality unit approval additionally before
            implementation of procedure changes (211.100(a))
    
    Interpretations:
        A15-CC-02 [interpretation]: A15 11.5 requires authorisation by the responsible persons as defined in the PQS
            (not necessarily the quality unit). Quality unit approval of procedure changes (211.100(a)) is
            A15-CC-09; the review of supporting data before final approval (A15 11.6) is A15-CC-10.
    """
    c.e1_e3()                                                                     # 1.
    c_set = [ch for ch in c["changes"] if implemented(ch, c["evaluation_date"])]  # 2.
    if not c_set:
        raise _NotApplicable()
    findings = [ch["change_id"] for ch in c_set                                   # 3.
                if ch["change_approval_date"] is None or ch["change_approval_date"] > ch["implementation_date"]]
    return _from_findings(c.spec, findings)                                       # 4.


@_register(Spec("A15-CC-03", "revalidation_before_release", MANDATORY, {
    "changes": ("change_id", "implementation_date",
                ("impacts", ("object_type", "object_id", "revalidation_required", "revalidation_approved_date",
                             "concurrent_validation_approved_date"))),
    "processes": ("process_id",),
    "batches": ("batch_id", "process_id", "manufactured_on", "released_on", "ppq_batch"),
    "evaluation_date": None}))
def revalidation_before_release(c: _Ctx) -> dict:
    """A15-CC-03: Batches made after a change requiring process revalidation are released only after the revalidation is approved
    
    Severity: mandatory. Decision name: revalidation_before_release. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 11.4 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Quality risk management is used to evaluate planned changes to determine the potential impact on product
                quality, the pharmaceutical quality system, documentation, validation, regulatory status,
                calibration, maintenance and any other system, to avoid unintended consequences and to plan any
                necessary process validation, verification or requalification
        A15 5.16 [strength: must; verified against source/official/annex15_2015.txt (2026-12-18)]
            Concurrent validation: in exceptional circumstances, where there is a strong benefit–risk ratio for the
                patient, it may be acceptable not to complete a validation programme before routine production
                starts, and concurrent validation could be used; the decision to carry out concurrent validation
                must be justified, documented in the VMP for visibility and approved by authorised personnel
        FDA-PV V [strength: must; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            Concurrent release of PPQ batches (release before complete execution of the protocol) is expected to be
                used rarely, for example for infrequently used processes (limited demand, short half-life products)
                or medically necessary drugs made in coordination with FDA to alleviate short supply; circumstances
                and rationale should be fully described in the PPQ protocol; any lot released concurrently must
                comply with all CGMPs, regulatory approval requirements and PPQ protocol lot release criteria;
                concurrent release should be accompanied by oversight of the distributed batch for rapid customer
                feedback; concurrently released lots must be assessed in light of any negative PPQ finding and
                appropriate corrective action must be taken; evaluation of each batch for the stability program is
                recommended
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. X = pairs (c, i, b): c an implemented change, i an impact of c with object_type == process and revalidation_required == true,
           b a batch with process_id == i.object_id, b.manufactured_on >= c.implementation_date and b.released_on != null.
           X is empty -> not_applicable.
        3. A pair is valid when (i.revalidation_approved_date != null and i.revalidation_approved_date <= b.released_on), or
           (b.ppq_batch == true and i.concurrent_validation_approved_date != null and i.concurrent_validation_approved_date <= b.manufactured_on).
        4. findings = "change_id/batch_id" of every element of X that is not valid.
        5. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D7 [gate decision, decided by Steven on 2026-12-17]: A per affected object (changes[].impacts, each with its
            own approval date)
        D23 [gate decision, decided by Steven on 2026-12-17]: A yes, with the logic of A15-PV-01: a PPQ batch whose
            impact has concurrent_validation_approved_date on or before manufactured_on
    
    Interpretations:
        IC-13 [interpretation]: Change impacts are assessed per affected object (D7): each impact states whether
            that item, process or cleaning procedure needs requalification or revalidation, and records its own
            approval date.
        A15-CC-03 [interpretation]: Same logic as A15-PV-01 for concurrent release (D23). Item requalification after
            a change is A15-CC-08; a process is affected only if the company lists it as an impact (IC-13).
    """
    c.e1_e3()                                                                     # 1.
    x = [(ch, i, b) for ch in c["changes"] if implemented(ch, c["evaluation_date"])  # 2.
         for i in ch["impacts"] if i["object_type"] == "process" and i["revalidation_required"] is True
         for b in c["batches"]
         if b["process_id"] == i["object_id"] and b["manufactured_on"] >= ch["implementation_date"]
         and b["released_on"] is not None]
    if not x:
        raise _NotApplicable()
    findings = []
    for ch, i, b in x:
        valid = ((i["revalidation_approved_date"] is not None                     # 3.
                  and i["revalidation_approved_date"] <= b["released_on"])
                 or (b["ppq_batch"] is True and i["concurrent_validation_approved_date"] is not None
                     and i["concurrent_validation_approved_date"] <= b["manufactured_on"]))
        if not valid:                                                             # 4.
            findings.append(f"{ch['change_id']}/{b['batch_id']}")
    return _from_findings(c.spec, findings)                                       # 5.


@_register(Spec("A15-CC-04", "cleaning_revalidation_after_change", MANDATORY, {
    "changes": ("change_id", "implementation_date",
                ("impacts", ("object_type", "object_id", "revalidation_required", "revalidation_approved_date"))),
    "cleaning_procedures": ("procedure_id",),
    "cleaning_events": ("event_id", "procedure_id", "cleaned_on", "validation_run", "cleaning_verified"),
    "evaluation_date": None}))
def cleaning_revalidation_after_change(c: _Ctx) -> dict:
    """A15-CC-04: Routine cleaning after a change requiring cleaning revalidation happens only after the revalidation is approved (or is verified)
    
    Severity: mandatory. Decision name: cleaning_revalidation_after_change. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 11.4 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Quality risk management is used to evaluate planned changes to determine the potential impact on product
                quality, the pharmaceutical quality system, documentation, validation, regulatory status,
                calibration, maintenance and any other system, to avoid unintended consequences and to plan any
                necessary process validation, verification or requalification
        A15 10.10 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Where a worst-case product approach is used as a cleaning validation model, a scientific rationale is
                provided for the selection of the worst-case product and the impact of new products to the site is
                assessed; criteria for determining the worst case may include solubility, cleanability, toxicity and
                potency
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. X = pairs (c, i, e): c an implemented change, i an impact of c with object_type == cleaning_procedure and
           revalidation_required == true, e a cleaning event with validation_run == false, e.procedure_id == i.object_id and
           e.cleaned_on >= c.implementation_date. X is empty -> not_applicable.
        3. findings = "change_id/event_id" of every element of X with e.cleaning_verified == false and
           (i.revalidation_approved_date == null or i.revalidation_approved_date > e.cleaned_on).
        4. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D7 [gate decision, decided by Steven on 2026-12-17]: A per affected object (changes[].impacts, each with its
            own approval date)
        D18 [gate decision, decided by Steven on 2026-12-17]: A excluded from the routine cleaning checks
            (validation_run == true)
        D25 [gate decision, decided by Steven on 2026-12-17]: A an event is acceptable when the procedure is
            validated for the product and the item, or the cleaning was verified analytically
    
    Interpretations: none.
    """
    c.e1_e3()                                                                     # 1.
    x = [(ch, i, e) for ch in c["changes"] if implemented(ch, c["evaluation_date"])  # 2.
         for i in ch["impacts"] if i["object_type"] == "cleaning_procedure" and i["revalidation_required"] is True
         for e in c["cleaning_events"]
         if e["validation_run"] is False and e["procedure_id"] == i["object_id"]
         and e["cleaned_on"] >= ch["implementation_date"]]
    if not x:
        raise _NotApplicable()
    findings = [f"{ch['change_id']}/{e['event_id']}" for ch, i, e in x            # 3.
                if e["cleaning_verified"] is False
                and (i["revalidation_approved_date"] is None or i["revalidation_approved_date"] > e["cleaned_on"])]
    return _from_findings(c.spec, findings)                                       # 4.


@_register(Spec("A15-CC-08", "requalification_before_use_after_change", MANDATORY, {
    "changes": ("change_id", "implementation_date",
                ("impacts", ("object_type", "object_id", "revalidation_required", "revalidation_approved_date",
                             "concurrent_validation_approved_date"))),
    "items": ("item_id", "pq_required", "pq_with_process_validation"),
    "processes": ("process_id", "item_ids"),
    "batches": ("batch_id", "process_id", "manufactured_on", "released_on", "ppq_batch"),
    "evaluation_date": None}))
def requalification_before_use_after_change(c: _Ctx) -> dict:
    """A15-CC-08: An item requiring requalification after a change is requalified before it is used for a batch
    
    Severity: mandatory. Decision name: requalification_before_use_after_change. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        A15 11.4 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            Quality risk management is used to evaluate planned changes to determine the potential impact on product
                quality, the pharmaceutical quality system, documentation, validation, regulatory status,
                calibration, maintenance and any other system, to avoid unintended consequences and to plan any
                necessary process validation, verification or requalification
        A15 3.13 [strength: should; verified against source/official/annex15_2015.txt (2026-12-18)]
            PQ normally follows the successful completion of IQ and OQ; in some cases it may be performed together
                with OQ or with process validation
        FDA-PV IV.D [strength: must; verified against source/official/fda_process_validation_2011.txt (2026-12-18)]
            Stage 3 continued process verification: continual assurance that the process remains in a state of
                control during commercial manufacture; an ongoing program to collect and analyse product and process
                data relating to product quality must be established; data should be statistically trended and
                reviewed by trained personnel, and the quality unit should review the information; a statistician or
                person trained in statistical process control is recommended to develop the data collection plan;
                monitoring and sampling at the level established during process qualification are recommended until
                sufficient data give significant variability estimates, then adjusted; a description of a planned
                change, a justified rationale, an implementation plan and quality unit approval before
                implementation must be documented; qualification status of facility, utilities and equipment must be
                maintained through routine monitoring, maintenance and calibration, and qualification data should be
                assessed periodically to determine whether, and to what extent, requalification should be performed
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. X = triples (c, i, b): c an implemented change, i an impact of c with object_type == item and revalidation_required == true,
           b a batch whose process has i.object_id in its item_ids and b.manufactured_on >= c.implementation_date.
           X is empty -> not_applicable.
        3. For each element: if the item has pq_required == true and pq_with_process_validation == true and b.ppq_batch == true,
           the anchor is b.released_on; the element is skipped while released_on == null, and also when c has an impact with
           object_type == process and object_id == b.process_id whose concurrent_validation_approved_date != null and
           concurrent_validation_approved_date <= b.manufactured_on (concurrent release accepted by A15-CC-03, D21).
           Otherwise the anchor is b.manufactured_on.
        4. findings = "change_id/item_id/batch_id" (item_id = i.object_id) of every element not skipped with
           i.revalidation_approved_date == null or i.revalidation_approved_date > anchor.
        5. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D7 [gate decision, decided by Steven on 2026-12-17]: A per affected object (changes[].impacts, each with its
            own approval date)
        D21 [gate decision, decided by Steven on 2026-12-17]: A item flag pq_with_process_validation: such items
            need IQ and OQ at validation start and at gmp_use_since, and PQ by the first commercial release, where a
            PPQ batch released under an approved concurrent decision does not count as that release; after a change,
            their PPQ batches are compared with the requalification approval at release, except PPQ batches released
            under an approved concurrent decision
        D22 [gate decision, decided by Steven on 2026-12-17]: A before the first batch manufactured with the item on
            or after implementation (impact approval date authoritative, IC-14)
        D31 [gate decision, decided by Steven on 2026-12-17]: A only a concurrent decision on a process impact of
            the same change
    
    Interpretations:
        IC-14 [interpretation]: Authoritative dates (QA round 2, N12). items[].last_requalification_date is the
            authoritative date of the last requalification or periodic evaluation for A15-RQ-01; the stages of
            requalification cycles are not read by A15-RQ-01. changes[].impacts[].revalidation_approved_date is
            authoritative for A15-CC-08 (and CC-03, CC-04); the stages of the post_change cycle are not read there.
            The export is responsible for consistency (decision D5, D22).
        A15-CC-08 [interpretation]: Use of an item is seen through batches of the processes that use it (D22); use
            outside any process is not visible (conventions.not_checked N5). When the requalification PQ is done
            with the PPQ batches (A15 3.13, D21), those batches are the requalification itself and are judged at
            release. Only a concurrent decision on a process impact of the same change lets such a batch be skipped;
            the process-level concurrent_validation_approved_date does not count (D31). The impact approval date is
            authoritative (IC-14). Mandatory: see conventions.severity S5.
    """
    c.e1_e3()                                                                     # 1.
    items = {i["item_id"]: i for i in c["items"]}
    proc_items = {p["process_id"]: p["item_ids"] for p in c["processes"]}
    x = [(ch, i, b) for ch in c["changes"] if implemented(ch, c["evaluation_date"])  # 2.
         for i in ch["impacts"] if i["object_type"] == "item" and i["revalidation_required"] is True
         for b in c["batches"]
         if i["object_id"] in proc_items[b["process_id"]] and b["manufactured_on"] >= ch["implementation_date"]]
    if not x:
        raise _NotApplicable()
    findings = []
    for ch, i, b in x:
        item = items[i["object_id"]]
        if item["pq_required"] is True and item["pq_with_process_validation"] is True and b["ppq_batch"] is True:  # 3.
            if b["released_on"] is None:
                continue                                                          # skipped while not released
            if any(j["object_type"] == "process" and j["object_id"] == b["process_id"]
                   and j["concurrent_validation_approved_date"] is not None
                   and j["concurrent_validation_approved_date"] <= b["manufactured_on"] for j in ch["impacts"]):
                continue                                                          # concurrent release (D21, D31)
            anchor = b["released_on"]
        else:
            anchor = b["manufactured_on"]
        if i["revalidation_approved_date"] is None or i["revalidation_approved_date"] > anchor:  # 4.
            findings.append(f"{ch['change_id']}/{i['object_id']}/{b['batch_id']}")
    return _from_findings(c.spec, findings)                                       # 5.


@_register(Spec("A15-CC-09", "quality_unit_approval_of_procedure_change", MANDATORY, {
    "changes": ("change_id", "procedure_change", "quality_unit_approval_date", "implementation_date"),
    "evaluation_date": None}))
def quality_unit_approval_of_procedure_change(c: _Ctx) -> dict:
    """A15-CC-09: A change to a production or process control procedure is approved by the quality unit before implementation
    
    Severity: mandatory. Decision name: quality_unit_approval_of_procedure_change. Type: status_check.
    
    Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):
        P211 211.100(a) [strength: must; verified against source/official/cfr21_211_selected.txt (2026-12-18)]
            There are written procedures for production and process control designed to assure identity, strength,
                quality and purity; they include all requirements of subpart F; they and any changes are drafted,
                reviewed and approved by the appropriate organisational units and reviewed and approved by the
                quality control unit
    
    Register rule (register/annex15.yaml):
        1. E1-E3.
        2. C = implemented changes with procedure_change == true. C is empty -> not_applicable.
        3. findings = change_id of every change in C with quality_unit_approval_date == null or
           quality_unit_approval_date > implementation_date.
        4. findings empty -> compliant; otherwise non_compliant.
    
    Gate decisions that shaped this rule:
        D6 [gate decision, decided by Steven on 2026-12-17]: A assessment and approval by the responsible persons
            (A15 11.4, 11.5) before implementation for every change; quality unit approval additionally before
            implementation of procedure changes (211.100(a))
        D35 [gate decision, decided by Steven on 2026-12-18]: A keep D6; a planned change to the process counts as a
            change to production and process control procedures (211.100(a)) and is marked procedure_change = true
    
    Interpretations:
        A15-CC-09 [interpretation]: A planned change to the process counts as a change to the production and process
            control procedures of 211.100(a), so the export marks it procedure_change = true and the quality unit
            approves it before implementation (D35). This is also what FDA-PV IV.D requires for changes arising from
            continued process verification (description, rationale, implementation plan and quality unit approval
            before implementation, citing 211.100).
    """
    c.e1_e3()                                                                     # 1.
    c_set = [ch for ch in c["changes"]                                            # 2.
             if implemented(ch, c["evaluation_date"]) and ch["procedure_change"] is True]
    if not c_set:
        raise _NotApplicable()
    findings = [ch["change_id"] for ch in c_set                                   # 3.
                if ch["quality_unit_approval_date"] is None
                or ch["quality_unit_approval_date"] > ch["implementation_date"]]
    return _from_findings(c.spec, findings)                                       # 4.


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

DECISION_TO_ID = {s.decision: rid for rid, s in SPECS.items()}


def evaluate(requirement_id, export, evaluation_date=None, company_parameters=None) -> dict:
    """Evaluate one executable requirement of register/annex15.yaml.

    requirement_id: an A15-* id (the decision name is accepted as well).
    export: the validation status export (export_model); evaluation_date: ISO date string (run input);
    company_parameters: mapping of company parameter names to values (no defaults).

    Always returns a dict and never raises.
    """
    rid = requirement_id
    if isinstance(rid, str) and rid not in SPECS:
        rid = DECISION_TO_ID.get(rid, rid)
    spec = SPECS.get(rid) if isinstance(rid, str) else None
    if spec is None:
        return _result(None, INVALID)
    if not isinstance(export, dict):
        return _result(spec, INVALID)
    ctx = _Ctx(spec, export, evaluation_date, company_parameters)
    try:
        return RULES[rid](ctx)
    except _Invalid:
        return _result(spec, INVALID)
    except _NotApplicable:
        return _result(spec, NOT_APPLICABLE)
    except _ParameterMissing:
        return _result(spec, PARAMETER_MISSING)
    except Exception:  # safety net: never let an exception escape
        return _result(spec, INVALID)
