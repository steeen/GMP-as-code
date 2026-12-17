"""Independent reference implementation of EU GMP Annex 1 (2022), branch 1.

Sole specification: register/annex1.yaml (rules) and source/tables.yaml (limits).
Limit values are read from source/tables.yaml at load time; this code contains
no limit values.

Interface: evaluate(decision, inputs) -> dict. Never raises an exception on
invalid input; returns {"outcome": "invalid_input"} instead.
"""

from __future__ import annotations

import calendar
import math
import re
from datetime import date
from pathlib import Path

import yaml

_HERE = Path(__file__).resolve().parent
_TABLES_PATH = _HERE.parent / "source" / "tables.yaml"

GRADES = ("A", "B", "C", "D")
STATES = ("at_rest", "in_operation")
SIZES = {"0.5": "0_5", "5.0": "5_0"}
# Method -> column name in table_2 / table_6
METHOD_COLUMN = {
    "air": "air_cfu_m3",
    "settle_plate": "settle_plate_cfu_4h",
    "contact_plate": "contact_plate_cfu_plate",
    "glove_print": "glove_print_cfu_glove",
}

INVALID = "invalid_input"


class _Invalid(Exception):
    """Internal marker for invalid input; never leaves the module."""


def _load_tables(path: Path = _TABLES_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


TABLES = _load_tables()


# --------------------------------------------------------------------------
# Helpers for validation and lookup
# --------------------------------------------------------------------------

def _is_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _required(inputs: dict, field: str):
    if field not in inputs or inputs[field] is None:
        raise _Invalid(f"required field missing: {field}")
    return inputs[field]


def _optional(inputs: dict, field: str):
    return inputs.get(field)


def _int_min(value, minimum: int, field: str) -> int:
    if not _is_int(value) or value < minimum:
        raise _Invalid(f"{field} must be an integer >= {minimum}")
    return value


def _choice(value, allowed, field: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise _Invalid(f"unknown value for {field}: {value!r}")
    return value


_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _date(value, field: str) -> date:
    if not isinstance(value, str) or not _ISO_DATE.match(value):
        raise _Invalid(f"{field} is not an ISO date YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as e:
        raise _Invalid(f"{field} is not a valid date") from e


def _cell(table: str, row: str, column: str):
    """Return (value, note) for a cell; value None = empty cell."""
    t = TABLES[table]
    value = t["values"][row][column]
    note = (t.get("notes") or {}).get(f"{row}.{column}", "")
    return value, note


def _empty_cell_kind(note: str) -> str:
    """Determine the kind of empty cell from the text of its note.

    The footnote letter differs per table (table_1: (b), table_5: (a) for
    'not predetermined'), so the text is used, not the letter.
    """
    t = note.lower()
    if "not predetermined" in t:
        return "not_predetermined"
    if "not specified" in t:
        return "not_specified"
    return "empty"


def _compare(measured: int, limit: int) -> bool:
    """True if compliant: equal to the limit is compliant (conventions.comparison)."""
    return measured <= limit


# --------------------------------------------------------------------------
# Decisions
# --------------------------------------------------------------------------

def classification(inputs: dict) -> dict:
    """A1-CLS-01: classification by total particles according to Table 1 (4.27)."""
    grade = _choice(_required(inputs, "grade"), GRADES, "grade")
    state = _choice(_required(inputs, "state"), STATES, "state")
    size = _choice(_required(inputs, "size"), SIZES, "size")
    concentration = _int_min(_required(inputs, "concentration"), 0, "concentration")
    company_limit = _optional(inputs, "company_limit")
    if company_limit is not None:
        _int_min(company_limit, 1, "company_limit")

    limit, note = _cell("table_1", grade, f"{state}_{SIZES[size]}")
    if limit is not None:
        # Step 3: company_limit is ignored.
        return {"outcome": "compliant" if _compare(concentration, limit) else "non_compliant"}
    kind = _empty_cell_kind(note)
    if kind == "not_specified":
        return {"outcome": "no_limit_ccs"}
    if kind == "not_predetermined":
        if company_limit is None:
            return {"outcome": "limit_not_set"}
        return {"outcome": "compliant" if _compare(concentration, company_limit) else "non_compliant"}
    raise _Invalid("unexpected empty cell in table_1")  # pragma: no cover


def qualification(inputs: dict) -> dict:
    """A1-QUAL-01: microbial limits during qualification according to Table 2 (4.31)."""
    grade = _choice(_required(inputs, "grade"), GRADES, "grade")
    method = _choice(_required(inputs, "method"),
                     ("air", "settle_plate", "contact_plate"), "method")
    cfu = _int_min(_required(inputs, "cfu"), 0, "cfu")
    limit, _ = _cell("table_2", grade, METHOD_COLUMN[method])
    if limit is None:
        raise _Invalid("empty cell in table_2")  # pragma: no cover
    return {"outcome": "compliant" if _compare(cfu, limit) else "non_compliant"}


def _add_months(d: date, n: int) -> date:
    """Add calendar months; if the day does not exist, use the last day of the month."""
    m = d.month - 1 + n
    year, month = d.year + m // 12, m % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def requalification(inputs: dict) -> dict:
    """A1-REQ-01: maximum requalification interval (4.32)."""
    grade = _choice(_required(inputs, "grade"), GRADES, "grade")
    last = _date(_required(inputs, "last_date"), "last_date")
    evaluation = _date(_required(inputs, "evaluation_date"), "evaluation_date")
    if evaluation < last:
        raise _Invalid("evaluation_date is before last_date")
    n = TABLES["intervals"]["requalification"]["max_interval_months"][grade]
    try:
        due = _add_months(last, n)
    except (ValueError, OverflowError) as e:  # outside the date range
        raise _Invalid("due_date out of range") from e
    return {
        "outcome": "valid" if evaluation <= due else "expired",
        "due_date": due.isoformat(),
    }


def clean_up(inputs: dict) -> dict:
    """A1-CU-01: clean-up to at-rest limits, guidance value < 20 minutes (4.29)."""
    minutes = _required(inputs, "minutes")
    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)):
        raise _Invalid("minutes must be a number")
    if isinstance(minutes, float) and not math.isfinite(minutes):
        raise _Invalid("minutes must be finite")
    if minutes < 0:
        raise _Invalid("minutes must be >= 0")
    guidance = TABLES["intervals"]["clean_up"]["guidance_minutes"]
    return {"outcome": "within_guidance" if minutes < guidance else "above_guidance"}


def _monitoring_outcome(measured: int, action_limit: int, alert) -> dict:
    """Shared final steps of A1-EM-01 (steps 4-7) and A1-EM-02 (steps 6-7)."""
    if alert is not None and alert > action_limit:
        raise _Invalid("alert_level higher than action limit")
    if measured > action_limit:
        return {"outcome": "action_excursion"}
    if alert is not None and measured > alert:
        return {"outcome": "alert_excursion"}
    return {"outcome": "within_limits"}


def monitoring_particles(inputs: dict) -> dict:
    """A1-EM-01: total particle monitoring, action limit Table 5 and alert level (9.15, 9.9, 9.10)."""
    grade = _choice(_required(inputs, "grade"), GRADES, "grade")
    state = _choice(_required(inputs, "state"), STATES, "state")
    size = _choice(_required(inputs, "size"), SIZES, "size")
    concentration = _int_min(_required(inputs, "concentration"), 0, "concentration")
    s = _optional(inputs, "stricter_action_limit")
    if s is not None:
        _int_min(s, 0, "stricter_action_limit")
    alert = _optional(inputs, "alert_level")
    if alert is not None:
        _int_min(alert, 0, "alert_level")

    t, note = _cell("table_5", grade, f"{state}_{SIZES[size]}")
    if t is not None:
        if s is None:
            limit = t
        elif s > t:
            raise _Invalid("stricter_action_limit is looser than the table")
        else:
            limit = s
    else:
        if _empty_cell_kind(note) != "not_predetermined":
            raise _Invalid("unexpected empty cell in table_5")  # pragma: no cover
        if s is None:
            return {"outcome": "limit_not_set"}
        limit = s
    return _monitoring_outcome(concentration, limit, alert)


def monitoring_viable(inputs: dict) -> dict:
    """A1-EM-02: viable contamination monitoring, action limit Table 6 and alert level (9.30, 9.9, 9.10)."""
    grade = _choice(_required(inputs, "grade"), GRADES, "grade")
    method = _choice(_required(inputs, "method"), METHOD_COLUMN, "method")
    cfu = _int_min(_required(inputs, "cfu"), 0, "cfu")
    s = _optional(inputs, "stricter_action_limit")
    if s is not None:
        _int_min(s, 0, "stricter_action_limit")
    alert = _optional(inputs, "alert_level")
    if alert is not None:
        _int_min(alert, 0, "alert_level")

    t, _ = _cell("table_6", grade, METHOD_COLUMN[method])
    if t is None:
        return {"outcome": "no_limit"}
    if grade == "A" and (s is not None or alert is not None):
        raise _Invalid("alert_level or stricter action limit in grade A")
    if s is not None and s > t:
        raise _Invalid("stricter_action_limit is looser than the table")
    limit = t if s is None else s
    return _monitoring_outcome(cfu, limit, alert)


# Fixed order of actions per outcome, from A1-EM-03.
_FOLLOW_UP = {
    "action_excursion": ["root_cause_investigation", "batch_impact_assessment", "capa"],
    "investigate": ["root_cause_investigation"],
    "alert_excursion": ["review_and_follow_up"],
    "limit_not_set": ["set_limit_by_risk_assessment"],
    "within_limits": [],
    "no_signal": [],
    "no_limit": [],
}


def follow_up(inputs: dict) -> dict:
    """A1-EM-03: required actions after a monitoring result (9.13)."""
    outcome = _required(inputs, "outcome")
    if not isinstance(outcome, str) or outcome not in _FOLLOW_UP:
        raise _Invalid("unknown outcome")
    return {"actions": list(_FOLLOW_UP[outcome])}


def grade_a_series(inputs: dict) -> dict:
    """A1-EM-04: series of low-level >= 5 um counts in grade A (9.15, table 5 note 2)."""
    counts = _required(inputs, "counts")
    if not isinstance(counts, list) or len(counts) == 0:
        raise _Invalid("counts must be a non-empty list")
    for x in counts:
        _int_min(x, 0, "count")
    threshold = _optional(inputs, "consecutive_threshold")
    if threshold is not None:
        _int_min(threshold, 2, "consecutive_threshold")

    # Action limit grade A, 5 um, in operation, via table_5 (uses_limit_of A1-EM-01).
    limit, _ = _cell("table_5", "A", "in_operation_5_0")
    if any(x > limit for x in counts):
        return {"outcome": "action_excursion"}
    if threshold is None:
        return {"outcome": "parameter_missing"}
    run = longest = 0
    for x in counts:
        run = run + 1 if x > 0 else 0
        longest = max(longest, run)
    return {"outcome": "investigate" if longest >= threshold else "no_signal"}


_DECISIONS = {
    "classification": classification,
    "qualification": qualification,
    "requalification": requalification,
    "clean_up": clean_up,
    "monitoring_particles": monitoring_particles,
    "monitoring_viable": monitoring_viable,
    "follow_up": follow_up,
    "grade_a_series": grade_a_series,
}


def evaluate(decision: str, inputs: dict) -> dict:
    """Evaluate a decision from register/annex1.yaml.

    Always returns a dict; invalid input returns {"outcome": "invalid_input"}
    (for requalification extended with "due_date": None).
    """
    if decision == "requalification":
        error = {"outcome": INVALID, "due_date": None}
    else:
        error = {"outcome": INVALID}
    function = _DECISIONS.get(decision) if isinstance(decision, str) else None
    if function is None or not isinstance(inputs, dict):
        return error
    try:
        return function(inputs)
    except _Invalid:
        return error
    except Exception:  # safety net: never let an exception escape
        return error
