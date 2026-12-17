"""Execution of the DMN decision rules for EU GMP Annex 1 (branch 1) with pyDMNrules.

Interface:  evaluate(decision: str, inputs: dict) -> dict

All limit values and all decision logic that leads to an outcome are in the
.dmn files in this folder. This module only does the following:
  1. validate the inputs against the input domains of register/annex1.yaml
     (-> {"outcome": "invalid_input"});
  2. for requalification: compute last_date + N calendar months, with N from DMN;
  3. for grade_a_series: compute the highest count and the longest run of
     consecutive counts > 0;
  4. call the right decision tables in the right order and return the DMN output.
"""
from __future__ import annotations

import calendar
import datetime as dt
import math
import re
from functools import lru_cache
from pathlib import Path

import pyDMNrules

HERE = Path(__file__).resolve().parent

# chain -> (DMN file, decision tables in execution order).
# The order follows the informationRequirements (DRD) in each file.
CHAINS = {
    "classification": ("a1_cls_01_classification.dmn",
                       ["Table 1 - classification limit", "Classification (A1-CLS-01)"]),
    "qualification": ("a1_qual_01_qualification.dmn",
                      ["Table 2 - qualification limit", "Qualification (A1-QUAL-01)"]),
    "requalification_interval": ("a1_req_01_requalification.dmn", ["Maximum requalification interval"]),
    "requalification_status": ("a1_req_01_requalification.dmn", ["Requalification status (A1-REQ-01)"]),
    "clean_up": ("a1_cu_01_clean_up.dmn", ["Clean-up guidance value", "Clean-up (A1-CU-01)"]),
    "monitoring_particles": ("a1_em_01_04_particles.dmn", [
        "Table 5 - monitoring limit", "Effective action limit particles (A1-EM-01)",
        "Monitoring of total particles (A1-EM-01)"]),
    "grade_a_series": ("a1_em_01_04_particles.dmn", [
        "Series parameters (A1-EM-04)", "Table 5 - monitoring limit", "Series of low counts grade A (A1-EM-04)"]),
    "monitoring_viable": ("a1_em_02_viable.dmn", [
        "Table 6 - viable action limit", "Effective action limit viable (A1-EM-02)", "Monitoring viable (A1-EM-02)"]),
    "follow_up": ("a1_em_03_follow_up.dmn", ["Follow-up (A1-EM-03)"]),
}

# Input domains from register/annex1.yaml ('conventions' and 'inputs' per requirement).
GRADES = {"A", "B", "C", "D"}
STATES = {"at_rest", "in_operation"}
SIZES = {"0.5", "5.0"}
METHODS_QUALIFICATION = {"air", "settle_plate", "contact_plate"}
METHODS_VIABLE = {"air", "settle_plate", "contact_plate", "glove_print"}

INVALID = {"outcome": "invalid_input"}


class _Invalid(Exception):
    """Internal signal: the inputs do not meet the register."""


class DMNError(RuntimeError):
    """The DMN engine gave an error or no outcome for valid inputs (programming error, not an input error)."""


# ---------------------------------------------------------------- engine
@lru_cache(maxsize=None)
def _model(file: str) -> pyDMNrules.DMN:
    dmn = pyDMNrules.DMN()
    status = dmn.useXML((HERE / file).read_text(encoding="utf-8"))
    if status.get("errors"):
        raise DMNError(f"{file}: {status['errors']}")
    return dmn


def _decide(chain: str, data: dict) -> dict:
    file, tables = CHAINS[chain]
    status, result = _model(file).decideTables(data, tables)
    if status.get("errors"):
        raise DMNError(f"{chain}: {status['errors']}")
    last = result[-1] if isinstance(result, list) else result
    if not isinstance(last, dict) or "Result" not in last:
        raise DMNError(f"{chain}: unexpected output {result!r}")
    return last["Result"]


# ---------------------------------------------------------------- validation
def _required(inputs: dict, field: str):
    if field not in inputs or inputs[field] is None:
        raise _Invalid(field)
    return inputs[field]


def _choice(inputs: dict, field: str, domain: set) -> str:
    value = _required(inputs, field)
    if not isinstance(value, str) or value not in domain:
        raise _Invalid(field)
    return value


def _is_integer(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _integer(inputs: dict, field: str, minimum: int, optional: bool = False):
    value = inputs.get(field)
    if value is None:
        if optional:
            return None
        raise _Invalid(field)
    if not _is_integer(value) or value < minimum:
        raise _Invalid(field)
    return value


def _number(inputs: dict, field: str, minimum: float):
    value = _required(inputs, field)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _Invalid(field)
    if isinstance(value, float) and not math.isfinite(value):
        raise _Invalid(field)
    if value < minimum:
        raise _Invalid(field)
    return value


_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _date(inputs: dict, field: str) -> dt.date:
    value = _required(inputs, field)
    if isinstance(value, dt.datetime):
        raise _Invalid(field)
    if isinstance(value, dt.date):
        return value
    if not isinstance(value, str) or not _ISO_DATE.match(value):
        raise _Invalid(field)
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise _Invalid(field) from None


# ---------------------------------------------------------------- arithmetic helpers
def add_calendar_months(date: dt.date, months: int) -> dt.date:
    """date + N calendar months; if the day does not exist, the last day of the target month."""
    total = date.month - 1 + months
    year, month = date.year + total // 12, total % 12 + 1
    day = min(date.day, calendar.monthrange(year, month)[1])
    return dt.date(year, month, day)


def longest_run_above_zero(counts: list[int]) -> int:
    longest = current = 0
    for c in counts:
        current = current + 1 if c > 0 else 0
        longest = max(longest, current)
    return longest


# ---------------------------------------------------------------- decisions
def _classification(inp: dict) -> dict:
    data = {
        "grade": _choice(inp, "grade", GRADES),
        "state": _choice(inp, "state", STATES),
        "size": _choice(inp, "size", SIZES),
        "concentration": _integer(inp, "concentration", 0),
        "company_limit": _integer(inp, "company_limit", 1, optional=True),  # register: > 0
    }
    return {"outcome": _decide("classification", data)["outcome"]}


def _qualification(inp: dict) -> dict:
    data = {
        "grade": _choice(inp, "grade", GRADES),
        "method": _choice(inp, "method", METHODS_QUALIFICATION),
        "cfu": _integer(inp, "cfu", 0),
    }
    return {"outcome": _decide("qualification", data)["outcome"]}


def _requalification(inp: dict) -> dict:
    grade = _choice(inp, "grade", GRADES)
    last = _date(inp, "last_date")
    evaluation = _date(inp, "evaluation_date")
    months = _decide("requalification_interval", {"grade": grade})["max_interval_months"]
    if months is None or float(months) != int(months):
        raise DMNError(f"requalification: invalid interval {months!r} from DMN")
    try:
        due_date = add_calendar_months(last, int(months))
    except (ValueError, OverflowError):  # outside the date range (year > 9999)
        raise _Invalid("last_date") from None
    out = _decide("requalification_status", {
        "last_date": last, "evaluation_date": evaluation, "computed_due_date": due_date})
    dd = out["due_date"]
    return {"outcome": out["outcome"], "due_date": dd.isoformat() if dd is not None else None}


def _clean_up(inp: dict) -> dict:
    return {"outcome": _decide("clean_up", {"minutes": _number(inp, "minutes", 0)})["outcome"]}


def _monitoring_particles(inp: dict) -> dict:
    data = {
        "grade": _choice(inp, "grade", GRADES),
        "state": _choice(inp, "state", STATES),
        "size": _choice(inp, "size", SIZES),
        "concentration": _integer(inp, "concentration", 0),
        "stricter_action_limit": _integer(inp, "stricter_action_limit", 0, optional=True),
        "alert_level": _integer(inp, "alert_level", 0, optional=True),
    }
    return {"outcome": _decide("monitoring_particles", data)["outcome"]}


def _monitoring_viable(inp: dict) -> dict:
    data = {
        "grade": _choice(inp, "grade", GRADES),
        "method": _choice(inp, "method", METHODS_VIABLE),
        "cfu": _integer(inp, "cfu", 0),
        "stricter_action_limit": _integer(inp, "stricter_action_limit", 0, optional=True),
        "alert_level": _integer(inp, "alert_level", 0, optional=True),
    }
    return {"outcome": _decide("monitoring_viable", data)["outcome"]}


_OUTCOME_NAME = re.compile(r"^[a-z_]+$")


def _follow_up(inp: dict) -> dict:
    value = _required(inp, "outcome")
    # Only names made of lowercase letters and '_' can be a known outcome; other characters
    # (e.g. quotes) would crash the FEEL parser of pyDMNrules.
    if not isinstance(value, str) or not _OUTCOME_NAME.match(value):
        raise _Invalid("outcome")
    out = _decide("follow_up", {"outcome": value})
    if out["result"] != "actions":
        return {"outcome": out["result"]}
    return {"actions": list(out["actions"])}


def _grade_a_series(inp: dict) -> dict:
    counts = _required(inp, "counts")
    if not isinstance(counts, (list, tuple)) or len(counts) == 0:
        raise _Invalid("counts")
    if not all(_is_integer(c) and c >= 0 for c in counts):
        raise _Invalid("counts")
    threshold = _integer(inp, "consecutive_threshold", 2, optional=True)  # register: >= 2
    data = {
        "max_count": max(counts),
        "longest_run_above_zero": longest_run_above_zero(list(counts)),
        "consecutive_threshold": threshold,
    }
    return {"outcome": _decide("grade_a_series", data)["outcome"]}


_DECISIONS = {
    "classification": _classification,
    "qualification": _qualification,
    "requalification": _requalification,
    "clean_up": _clean_up,
    "monitoring_particles": _monitoring_particles,
    "monitoring_viable": _monitoring_viable,
    "follow_up": _follow_up,
    "grade_a_series": _grade_a_series,
}


def evaluate(decision: str, inputs: dict) -> dict:
    """Evaluate a decision from register/annex1.yaml with the DMN rules.

    Invalid inputs give {"outcome": "invalid_input"} (for requalification with
    "due_date": None) and never an exception. An unknown decision gives ValueError.
    """
    if decision not in _DECISIONS:
        raise ValueError(f"unknown decision: {decision!r}")
    try:
        if not isinstance(inputs, dict):
            raise _Invalid("inputs")
        return _DECISIONS[decision](inputs)
    except _Invalid:
        if decision == "requalification":
            return {"outcome": "invalid_input", "due_date": None}
        return dict(INVALID)
