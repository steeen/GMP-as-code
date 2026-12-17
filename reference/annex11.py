"""Independent reference implementation of EU GMP Annex 11 (2011) and 21 CFR Part 11, branch 2.

Sole specification: register/annex11_part11.yaml (v0.2.3), with names from docs/glossary.md.
Vocabularies, enum values of the configuration model and the ranges of the company parameters are
read from the register at load time; this code contains no limit values. Company limits are
supplied by the caller (company_parameters) and have no default.

Interface:
    evaluate(requirement_id, export, evaluation_date, company_parameters) -> dict

The result always contains "outcome", "findings_mandatory" and "findings_recommendation";
interval requirements (forms.interval: CS-AT-09, CS-BK-02, CS-PR-01, CS-PW-10) also contain
"due_date". Invalid input never raises; it returns outcome "invalid_input".

Each rule function follows the numbered rule steps of its requirement literally, including the
position of E1, E2 and E3 and any step inserted between them.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

import yaml

_HERE = Path(__file__).resolve().parent
_REGISTER_PATH = _HERE.parent / "register" / "annex11_part11.yaml"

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
# Register data (vocabularies, enums, parameter ranges)
# --------------------------------------------------------------------------

def _load_register(path: Path = _REGISTER_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


REGISTER = _load_register()
_CONV = REGISTER["conventions"]
_MODEL = _CONV["config_model"]

VOCAB = {name: frozenset(values) for name, values in _CONV["vocabularies"].items()}


def _enum_values(text: str) -> frozenset:
    """Enum values from a config_model type string such as 'local | external (external = ...)'."""
    head = text.split(" (", 1)[0]
    return frozenset(v.strip() for v in head.split(" | "))


ENUMS = {
    "system.validation_status": _enum_values(_MODEL["system"]["validation_status"]),
    "record_types[].manual_entry_accuracy_check": _enum_values(_MODEL["record_types"][0]["manual_entry_accuracy_check"]),
    "users[].status": _enum_values(_MODEL["users"][0]["status"]),
    "time.timestamp_source": _enum_values(_MODEL["time"]["timestamp_source"]),
    "security.password_authentication": _enum_values(_MODEL["security"]["password_authentication"]),
    "signatures.method": _enum_values(_MODEL["signatures"]["method"]),
}


def _param_range(text: str) -> tuple:
    m = re.match(r"^integer (\d+)\.\.(\d+)$", text.strip())
    if not m:  # pragma: no cover - register format guard
        raise ValueError(f"unexpected parameter type: {text!r}")
    return int(m.group(1)), int(m.group(2))


PARAM_RANGES = {name: _param_range(spec["type"]) for name, spec in _CONV["company_parameters"].items()}

_DATE_MIN = date(1, 1, 1)
_DATE_MAX = date(9999, 12, 31)
_ISO_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
# CS-CC-01: only these four characters count as whitespace.
_CC_WHITESPACE = frozenset(" \t\r\n")
# derived.user_id_key: ASCII A-Z -> a-z only.
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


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
# Field types (config_model), V2-V5
# --------------------------------------------------------------------------
# Kinds: bool, enum, int (lo, hi or None, nullable), date (nullable), nestr, str_or_null,
#        vocab_list (vocabulary name), str_list (min items)

def _t_bool():
    return ("bool",)


def _t_enum(path):
    return ("enum", ENUMS[path])


def _t_int(lo, hi=None, nullable=False):
    return ("int", lo, hi, nullable)


def _t_date(nullable=False):
    return ("date", nullable)


FIELD_TYPES = {
    "system.validation_status": _t_enum("system.validation_status"),
    "system.infrastructure_qualified": _t_bool(),
    "system.operational_since": _t_date(),
    "system.electronic_signatures_used": _t_bool(),
    "system.used_for_batch_certification": _t_bool(),
    "system.holds_batch_release_records": _t_bool(),
    "record_types[].name": ("nestr",),
    "record_types[].gmp_relevant": _t_bool(),
    "record_types[].audit_trail_enabled": _t_bool(),
    "record_types[].reason_for_change_required": _t_bool(),
    "record_types[].retention_days": _t_int(1, None, nullable=True),
    "record_types[].critical_manual_entry": _t_bool(),
    "record_types[].manual_entry_accuracy_check": _t_enum("record_types[].manual_entry_accuracy_check"),
    "roles[].role_id": ("nestr",),
    "roles[].permissions": ("vocab_list", "permissions"),
    "users[].user_id": ("nestr",),
    "users[].person_ids": ("str_list", 1),
    "users[].shared": _t_bool(),
    "users[].status": _t_enum("users[].status"),
    "users[].roles": ("str_list", 0),
    "users[].qualified_person": _t_bool(),
    "approved_access[].user_id": ("nestr",),
    "approved_access[].roles": ("str_list", 0),
    "audit_trail.events": ("vocab_list", "audit_trail_events"),
    "audit_trail.fields": ("vocab_list", "audit_trail_fields"),
    "audit_trail.retention_days": _t_int(1, None, nullable=True),
    "audit_trail.export_human_readable": _t_bool(),
    "audit_trail.export_electronic": _t_bool(),
    "audit_trail.last_review_date": _t_date(nullable=True),
    "time.timestamp_source": _t_enum("time.timestamp_source"),
    "time.timestamps_include_utc_offset": _t_bool(),
    "time.clock_synchronised": _t_bool(),
    "security.authentication_required": _t_bool(),
    "security.anonymous_access_enabled": _t_bool(),
    "security.access_change_events_logged": ("vocab_list", "access_change_events"),
    "security.account_deletion_possible": _t_bool(),
    "security.session_inactivity_timeout_minutes": _t_int(1, None, nullable=True),
    "security.timeout_user_can_disable": _t_bool(),
    "security.password_authentication": _t_enum("security.password_authentication"),
    "security.password_min_length": _t_int(0),
    "security.password_character_classes_required": _t_int(0, 4),
    "security.password_max_age_days": _t_int(1, None, nullable=True),
    "security.lockout_threshold": _t_int(1, None, nullable=True),
    "security.failed_logins_logged": _t_bool(),
    "security.alert_on_lockout": _t_bool(),
    "security.passwords_retrievable": _t_bool(),
    "signatures.method": _t_enum("signatures.method"),
    "signatures.components": ("vocab_list", "signature_components"),
    "signatures.first_signing_components": ("vocab_list", "signature_components"),
    "signatures.subsequent_signing_components": ("vocab_list", "signature_components"),
    "signatures.non_continuous_signing_components": ("vocab_list", "signature_components"),
    "signatures.display_fields": ("vocab_list", "signature_display_fields"),
    "signatures.shown_on_screen": _t_bool(),
    "signatures.shown_on_printout": _t_bool(),
    "signatures.can_be_removed": _t_bool(),
    "signatures.can_be_copied_or_transferred": _t_bool(),
    "signatures.batch_release_requires_signature": _t_bool(),
    "records_export.human_readable": _t_bool(),
    "records_export.electronic": _t_bool(),
    "records_export.printout_shows_changes": _t_bool(),
    "backup.scheduled": _t_bool(),
    "backup.interval_hours": _t_int(1, None, nullable=True),
    "backup.last_successful_restore_test_date": _t_date(nullable=True),
    "periodic_review.last_date": _t_date(nullable=True),
    "credential_review.last_date": _t_date(nullable=True),
    "change_log[].change_id": ("nestr",),
    "change_log[].change_control_ref": ("str_or_null",),
    "evaluation_date": _t_date(),
}

# V6: key field of each list of objects.
LIST_KEYS = {
    "record_types": "name",
    "roles": "role_id",
    "users": "user_id",
    "approved_access": "user_id",
    "change_log": "change_id",
}
# V4: lists that must not be empty when listed.
NON_EMPTY_LISTS = {"record_types"}


def _is_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _parse_date(value) -> date:
    """V2 date: string YYYY-MM-DD, a real calendar date within value_ranges.date."""
    if not isinstance(value, str) or not _ISO_DATE.match(value):
        raise _Invalid("not an ISO date")
    try:
        d = date.fromisoformat(value)
    except ValueError as e:
        raise _Invalid("not a calendar date") from e
    if d < _DATE_MIN or d > _DATE_MAX:  # pragma: no cover - guaranteed by Python date
        raise _Invalid("date out of range")
    return d


def _check_value(value, ftype):
    """Validate one value against its field type (V2, V3, V5). Returns the value to use in rules."""
    kind = ftype[0]
    if kind == "bool":
        if not isinstance(value, bool):
            raise _Invalid("boolean expected")
        return value
    if kind == "enum":
        if not isinstance(value, str) or value not in ftype[1]:
            raise _Invalid("enum value expected")
        return value
    if kind == "int":
        _, lo, hi, nullable = ftype
        if value is None:
            if nullable:
                return None
            raise _Invalid("integer expected, null given")
        if not _is_int(value) or value < lo or (hi is not None and value > hi):
            raise _Invalid("integer out of range")
        return value
    if kind == "date":
        if value is None:
            if ftype[1]:
                return None
            raise _Invalid("date expected, null given")
        return _parse_date(value)
    if kind == "nestr":
        if not isinstance(value, str) or len(value) < 1:
            raise _Invalid("non-empty string expected")
        return value
    if kind == "str_or_null":
        if value is None or isinstance(value, str):
            return value
        raise _Invalid("string or null expected")
    if kind == "vocab_list":
        if not isinstance(value, list):
            raise _Invalid("list expected")
        vocab = VOCAB[ftype[1]]
        for x in value:
            if not isinstance(x, str) or x not in vocab:
                raise _Invalid("value not in vocabulary")
        return frozenset(value)
    if kind == "str_list":
        if not isinstance(value, list):
            raise _Invalid("list expected")
        for x in value:
            if not isinstance(x, str) or len(x) < 1:
                raise _Invalid("non-empty string expected in list")
        if len(value) < ftype[1]:
            raise _Invalid("list must not be empty")
        return frozenset(value)
    raise AssertionError(kind)  # pragma: no cover


def _lookup(export: dict, path: str):
    """Value at a dotted path of the export. A missing key or a null section is null (V3).

    A section that is present but not an object cannot hold the field -> invalid_input.
    """
    cur = export
    for part in path.split("."):
        if cur is None:
            return None
        if not isinstance(cur, dict):
            raise _Invalid(f"section is not an object on the way to {path}")
        cur = cur.get(part)
    return cur


# --------------------------------------------------------------------------
# Requirement specification (transcribed from the register)
# --------------------------------------------------------------------------

class Spec:
    """Inputs, parameters, applies_if and severity of one executable requirement."""

    def __init__(self, req_id, decision, severity, inputs, parameters=(), applies_if=(),
                 interval=False, duplicate_user_ids_allowed=False):
        self.req_id = req_id
        self.decision = decision
        self.severity = severity
        # inputs: scalar paths as str; lists of objects as (list_name, (field, ...))
        self.inputs = tuple(inputs)
        self.parameters = tuple(parameters)
        # applies_if: tuple of (path, "==" | "contains", value)
        self.applies_if = tuple(applies_if)
        self.interval = interval
        self.duplicate_user_ids_allowed = duplicate_user_ids_allowed

    def input_names(self):
        return [i if isinstance(i, str) else i[0] for i in self.inputs]

    def list_fields(self, name):
        for i in self.inputs:
            if not isinstance(i, str) and i[0] == name:
                return i[1]
        return None


class _Ctx:
    """One evaluation: validated inputs and the E1/E2/E3 steps."""

    def __init__(self, spec: Spec, export, evaluation_date, company_parameters):
        self.spec = spec
        self.export = export
        self.evaluation_date = evaluation_date
        self.company_parameters = company_parameters
        self.values = {}
        self.params = {}

    # -- validation of one listed input (V1-V6) --
    def _validate(self, name: str):
        if name in self.values:
            return self.values[name]
        if name == "evaluation_date":
            # run input, never read from the export (conventions.evaluation_call)
            value = _check_value(self.evaluation_date, FIELD_TYPES["evaluation_date"])
        else:
            fields = self.spec.list_fields(name)
            if fields is None:
                value = _check_value(_lookup(self.export, name), FIELD_TYPES[name])
            else:
                value = self._validate_object_list(name, fields)
        self.values[name] = value
        return value

    def _validate_object_list(self, name, fields):
        raw = _lookup(self.export, name)
        if not isinstance(raw, list):  # null or wrong type (V3, V2)
            raise _Invalid(f"{name} must be a list")
        if name in NON_EMPTY_LISTS and len(raw) == 0:  # V4
            raise _Invalid(f"{name} must not be empty")
        out = []
        for element in raw:
            if not isinstance(element, dict):  # V2
                raise _Invalid(f"element of {name} is not an object")
            out.append({f: _check_value(element.get(f), FIELD_TYPES[f"{name}[].{f}"]) for f in fields})
        key = LIST_KEYS[name]
        if key in fields and not (name == "users" and self.spec.duplicate_user_ids_allowed):  # V6
            keys = [e[key] for e in out]
            if len(keys) != len(set(keys)):
                raise _Invalid(f"duplicate {key} in {name}")
        return out

    def _check_role_references(self):
        """V7: only if the roles field is named AND roles is listed."""
        if self.spec.list_fields("roles") is None:
            return
        role_ids = {r["role_id"] for r in self.values["roles"]}
        for list_name in ("users", "approved_access"):
            fields = self.spec.list_fields(list_name)
            if fields is not None and "roles" in fields:
                for e in self.values[list_name]:
                    if not e["roles"] <= role_ids:
                        raise _Invalid(f"unknown role in {list_name}[].roles")

    # -- evaluation order --
    def e1(self):
        """E1: applies_if conditions left to right; validate each input at its first use."""
        for path, op, expected in self.spec.applies_if:
            value = self._validate(path)
            if op == "==":
                holds = value == expected
            elif op == "contains":
                holds = expected in value
            else:  # pragma: no cover
                raise AssertionError(op)
            if not holds:
                raise _NotApplicable()

    def e2(self):
        """E2: validate every listed input not validated in E1 (V1-V7)."""
        for name in self.spec.input_names():
            self._validate(name)
        self._check_role_references()

    def e3(self):
        """E3 (V8): present and invalid -> invalid_input; then absent -> parameter_missing."""
        if not self.spec.parameters:
            return
        cp = self.company_parameters
        if cp is None:
            cp = {}
        if not isinstance(cp, dict):
            raise _Invalid("company_parameters must be a mapping")
        missing = False
        for name in self.spec.parameters:
            if cp.get(name) is None:  # absent, or present with null = absent (V8, register v0.2.3)
                missing = True
                continue
            value = cp[name]
            lo, hi = PARAM_RANGES[name]
            if not _is_int(value) or value < lo or value > hi:
                raise _Invalid(f"company parameter {name} out of range")
            self.params[name] = value
        if missing:
            raise _ParameterMissing()

    def e1_e2(self):
        self.e1()
        self.e2()

    def e1_e3(self):
        self.e1()
        self.e2()
        self.e3()

    def __getitem__(self, name):
        return self.values[name]


# --------------------------------------------------------------------------
# Result helpers
# --------------------------------------------------------------------------

def _result(outcome, mandatory=(), recommendation=(), due_date=None, interval=False):
    out = {
        "outcome": outcome,
        "findings_mandatory": sorted(set(mandatory)),
        "findings_recommendation": sorted(set(recommendation)),
    }
    if interval:
        out["due_date"] = due_date.isoformat() if due_date is not None else None
    return out


def _from_findings(spec: Spec, findings):
    """S1/S2: findings empty -> compliant; otherwise non_compliant (mandatory) or recommendation_not_met."""
    findings = list(findings)
    if not findings:
        return _result(COMPLIANT)
    if spec.severity == MANDATORY:
        return _result(NON_COMPLIANT, mandatory=findings)
    if spec.severity == RECOMMENDATION:
        return _result(RECOMMENDATION_NOT_MET, recommendation=findings)
    raise AssertionError(spec.severity)  # pragma: no cover - mixed handled in its rule


def _add_days(base: date, days: int) -> date:
    """date + N calendar days; after 9999-12-31 -> invalid_input (value_ranges.date_arithmetic)."""
    try:
        return base + timedelta(days=days)
    except OverflowError as e:
        raise _Invalid("due date after 9999-12-31") from e


def _effective_permissions(user: dict, roles: list) -> frozenset:
    """derived.effective_permissions: union of the permissions of all roles in users[].roles."""
    by_id = {r["role_id"]: r["permissions"] for r in roles}
    perms = set()
    for role_id in user["roles"]:
        perms |= by_id[role_id]
    return frozenset(perms)


def _active(user: dict) -> bool:
    """derived.active_user."""
    return user["status"] == "active"


# --------------------------------------------------------------------------
# Common applies_if conditions
# --------------------------------------------------------------------------

_ES_USED = ("system.electronic_signatures_used", "==", True)
_NON_BIO = ("signatures.method", "==", "non_biometric")
_HAS_UID = ("signatures.components", "contains", "user_id")
_HAS_PW = ("signatures.components", "contains", "password")
_LOCAL = ("security.password_authentication", "==", "local")
_SCOPE_11300 = (_ES_USED, _NON_BIO, _HAS_UID, _HAS_PW)
_SCOPE_11300_LOCAL = _SCOPE_11300 + (_LOCAL,)
_SCOPE_11300_INPUTS = ("system.electronic_signatures_used", "signatures.method", "signatures.components")
_SCOPE_11300_LOCAL_INPUTS = _SCOPE_11300_INPUTS + ("security.password_authentication",)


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


def _single_value(c: _Ctx, path: str, good) -> dict:
    """'path == good -> compliant; otherwise <severity outcome> with findings = [path]'."""
    return _from_findings(c.spec, [] if c[path] == good else [path])


def _interval(c: _Ctx, last_path: str, parameter: str) -> dict:
    """Shared steps 1-8 of the interval requirements (CS-BK-02, CS-AT-09, CS-PR-01, CS-PW-10)."""
    c.e1_e2()                                                       # 1
    evaluation = c["evaluation_date"]
    since = c["system.operational_since"]
    if since > evaluation:                                          # 2
        raise _NotApplicable()
    last = c[last_path]
    if last is not None and last > evaluation:                      # 3
        raise _Invalid("last date after evaluation_date")
    c.e3()                                                          # 4
    base = last if last is not None else since                      # 5 (IC-06)
    due = _add_days(base, c.params[parameter])                      # 6
    if evaluation <= due:                                           # 7
        return _result(COMPLIANT, due_date=due, interval=True)
    return _result(NON_COMPLIANT, mandatory=[last_path], due_date=due, interval=True)


# ===================== Validation =====================

@_register(Spec("CS-VA-01", "application_validated", MANDATORY,
                ["system.validation_status", "system.operational_since", "evaluation_date"]))
def application_validated(c: _Ctx) -> dict:
    """CS-VA-01: the application is validated before and during GMP use."""
    c.e1_e3()
    if c["system.operational_since"] > c["evaluation_date"]:
        raise _NotApplicable()
    return _single_value(c, "system.validation_status", "validated")


@_register(Spec("CS-VA-02", "infrastructure_qualification", MANDATORY,
                ["system.infrastructure_qualified", "system.operational_since", "evaluation_date"]))
def infrastructure_qualification(c: _Ctx) -> dict:
    """CS-VA-02: the IT infrastructure is qualified."""
    c.e1_e3()
    if c["system.operational_since"] > c["evaluation_date"]:
        raise _NotApplicable()
    return _single_value(c, "system.infrastructure_qualified", True)


# ===================== Data =====================

@_register(Spec("CS-DA-02", "manual_entry_check", MANDATORY,
                [("record_types", ("name", "gmp_relevant", "critical_manual_entry", "manual_entry_accuracy_check"))]))
def manual_entry_check(c: _Ctx) -> dict:
    """CS-DA-02: critical manually entered data get an accuracy check."""
    c.e1_e3()
    crit = [r for r in c["record_types"] if r["gmp_relevant"] and r["critical_manual_entry"]]
    if not crit:
        raise _NotApplicable()
    return _from_findings(c.spec, [r["name"] for r in crit if r["manual_entry_accuracy_check"] == "none"])


# ===================== Backup =====================

@_register(Spec("CS-BK-01", "backup_schedule", MANDATORY,
                ["backup.scheduled", "backup.interval_hours"], ["max_backup_interval_hours"]))
def backup_schedule(c: _Ctx) -> dict:
    """CS-BK-01: regular backups are scheduled, at most every max_backup_interval_hours."""
    c.e1_e2()
    if c["backup.scheduled"] is True and c["backup.interval_hours"] is None:
        raise _Invalid("scheduled backup without interval")
    c.e3()
    if c["backup.scheduled"] is False:
        return _result(NON_COMPLIANT, mandatory=["backup.scheduled"])
    if c["backup.interval_hours"] <= c.params["max_backup_interval_hours"]:
        return _result(COMPLIANT)
    return _result(NON_COMPLIANT, mandatory=["backup.interval_hours"])


@_register(Spec("CS-BK-02", "restore_test", MANDATORY,
                ["backup.last_successful_restore_test_date", "system.operational_since", "evaluation_date"],
                ["restore_test_interval_days"], interval=True))
def restore_test(c: _Ctx) -> dict:
    """CS-BK-02: restore is tested at least every restore_test_interval_days."""
    return _interval(c, "backup.last_successful_restore_test_date", "restore_test_interval_days")


# ===================== Printouts and copies =====================

@_register(Spec("CS-RC-01", "record_copy_human_readable", MANDATORY, ["records_export.human_readable"]))
def record_copy_human_readable(c: _Ctx) -> dict:
    """CS-RC-01: human-readable copies (printouts) of records can be produced."""
    c.e1_e3()
    return _single_value(c, "records_export.human_readable", True)


@_register(Spec("CS-RC-02", "record_copy_electronic", MANDATORY, ["records_export.electronic"]))
def record_copy_electronic(c: _Ctx) -> dict:
    """CS-RC-02: electronic copies of records can be produced."""
    c.e1_e3()
    return _single_value(c, "records_export.electronic", True)


@_register(Spec("CS-RC-03", "printout_change_indicator", MANDATORY,
                ["system.holds_batch_release_records", "records_export.printout_shows_changes"],
                applies_if=[("system.holds_batch_release_records", "==", True)]))
def printout_change_indicator(c: _Ctx) -> dict:
    """CS-RC-03: printouts of batch release records show whether data were changed."""
    c.e1_e3()
    return _single_value(c, "records_export.printout_shows_changes", True)


# ===================== Audit trail =====================

@_register(Spec("CS-AT-01", "audit_trail_enabled", MANDATORY,
                [("record_types", ("name", "gmp_relevant", "audit_trail_enabled"))]))
def audit_trail_enabled(c: _Ctx) -> dict:
    """CS-AT-01: audit trail is enabled for every GMP-relevant record type."""
    c.e1_e3()
    gmp = [r for r in c["record_types"] if r["gmp_relevant"]]
    if not gmp:
        raise _NotApplicable()
    return _from_findings(c.spec, [r["name"] for r in gmp if r["audit_trail_enabled"] is False])


@_register(Spec("CS-AT-02", "audit_trail_protected", MANDATORY, [("roles", ("role_id", "permissions"))]))
def audit_trail_protected(c: _Ctx) -> dict:
    """CS-AT-02: audit trail entries cannot be edited or deleted."""
    c.e1_e3()
    return _from_findings(c.spec, [r["role_id"] for r in c["roles"]
                                   if r["permissions"] & {"edit_audit_trail", "delete_audit_trail"}])


@_register(Spec("CS-AT-03", "audit_trail_settings_restricted", RECOMMENDATION,
                [("users", ("user_id", "status", "roles")), ("roles", ("role_id", "permissions"))]))
def audit_trail_settings_restricted(c: _Ctx) -> dict:
    """CS-AT-03: GMP users cannot disable the audit trail or change the system time."""
    c.e1_e3()
    findings = []
    for u in c["users"]:
        if not _active(u):
            continue
        perms = _effective_permissions(u, c["roles"])
        if perms & {"disable_audit_trail", "change_system_time"} and perms & VOCAB["gmp_permissions"]:
            findings.append(u["user_id"])
    return _from_findings(c.spec, findings)


@_register(Spec("CS-AT-04", "audit_trail_event_coverage", MANDATORY, ["audit_trail.events"]))
def audit_trail_event_coverage(c: _Ctx) -> dict:
    """CS-AT-04: the audit trail records create, modify, delete and confirm actions."""
    c.e1_e3()
    required = {"create", "modify", "delete", "confirm"}
    return _from_findings(c.spec, required - c["audit_trail.events"])


@_register(Spec("CS-AT-05", "audit_trail_field_coverage", MANDATORY, ["audit_trail.fields"]))
def audit_trail_field_coverage(c: _Ctx) -> dict:
    """CS-AT-05: each audit trail entry records who, when, which record, action, old and new value."""
    c.e1_e3()
    required = {"user_id", "date_time", "record_id", "action", "old_value", "new_value"}
    return _from_findings(c.spec, required - c["audit_trail.fields"])


@_register(Spec("CS-AT-06", "reason_for_change", RECOMMENDATION,
                [("record_types", ("name", "gmp_relevant", "reason_for_change_required"))]))
def reason_for_change(c: _Ctx) -> dict:
    """CS-AT-06: a reason is required when a GMP-relevant record is modified or deleted."""
    c.e1_e3()
    gmp = [r for r in c["record_types"] if r["gmp_relevant"]]
    if not gmp:
        raise _NotApplicable()
    return _from_findings(c.spec, [r["name"] for r in gmp if r["reason_for_change_required"] is False])


@_register(Spec("CS-AT-07", "audit_trail_retention", MANDATORY,
                ["audit_trail.retention_days", ("record_types", ("name", "gmp_relevant", "retention_days"))]))
def audit_trail_retention(c: _Ctx) -> dict:
    """CS-AT-07: the audit trail is retained at least as long as the records it covers."""
    c.e1_e3()
    gmp = [r for r in c["record_types"] if r["gmp_relevant"]]
    if not gmp:
        raise _NotApplicable()
    at = c["audit_trail.retention_days"]
    if at is None:
        return _result(COMPLIANT)
    return _from_findings(c.spec, [r["name"] for r in gmp
                                   if r["retention_days"] is None or r["retention_days"] > at])


@_register(Spec("CS-AT-08", "audit_trail_export", MIXED,
                ["audit_trail.export_human_readable", "audit_trail.export_electronic"]))
def audit_trail_export(c: _Ctx) -> dict:
    """CS-AT-08: audit trail human-readable (mandatory) and as electronic copy (recommendation)."""
    c.e1_e3()
    mandatory = ["audit_trail.export_human_readable"] if c["audit_trail.export_human_readable"] is False else []
    recommendation = ["audit_trail.export_electronic"] if c["audit_trail.export_electronic"] is False else []
    if mandatory:
        return _result(NON_COMPLIANT, mandatory, recommendation)
    if recommendation:
        return _result(RECOMMENDATION_NOT_MET, (), recommendation)
    return _result(COMPLIANT)


@_register(Spec("CS-AT-09", "audit_trail_review", MANDATORY,
                ["audit_trail.last_review_date", "system.operational_since", "evaluation_date"],
                ["audit_trail_review_interval_days"], interval=True))
def audit_trail_review(c: _Ctx) -> dict:
    """CS-AT-09: the audit trail is reviewed at least every audit_trail_review_interval_days."""
    return _interval(c, "audit_trail.last_review_date", "audit_trail_review_interval_days")


# ===================== Time =====================

@_register(Spec("CS-TM-01", "timestamp_origin", MANDATORY, ["time.timestamp_source"]))
def timestamp_origin(c: _Ctx) -> dict:
    """CS-TM-01: time stamps are generated by the system clock."""
    c.e1_e3()
    return _single_value(c, "time.timestamp_source", "system_clock")


@_register(Spec("CS-TM-02", "timestamp_time_zone", RECOMMENDATION, ["time.timestamps_include_utc_offset"]))
def timestamp_time_zone(c: _Ctx) -> dict:
    """CS-TM-02: time stamps include the time zone or UTC offset."""
    c.e1_e3()
    return _single_value(c, "time.timestamps_include_utc_offset", True)


@_register(Spec("CS-TM-03", "clock_synchronisation", RECOMMENDATION, ["time.clock_synchronised"]))
def clock_synchronisation(c: _Ctx) -> dict:
    """CS-TM-03: the system clock is synchronised with a reference time source."""
    c.e1_e3()
    return _single_value(c, "time.clock_synchronised", True)


# ===================== Change control, periodic evaluation =====================

@_register(Spec("CS-CC-01", "change_control_reference", MANDATORY,
                [("change_log", ("change_id", "change_control_ref"))]))
def change_control_reference(c: _Ctx) -> dict:
    """CS-CC-01: every configuration change in the change log refers to a change control."""
    c.e1_e3()
    findings = []
    for e in c["change_log"]:
        ref = e["change_control_ref"]
        if ref is None or all(ch in _CC_WHITESPACE for ch in ref):  # also true for ""
            findings.append(e["change_id"])
    return _from_findings(c.spec, findings)


@_register(Spec("CS-PR-01", "periodic_review_due", MANDATORY,
                ["periodic_review.last_date", "system.operational_since", "evaluation_date"],
                ["periodic_review_interval_days"], interval=True))
def periodic_review_due(c: _Ctx) -> dict:
    """CS-PR-01: the system is periodically evaluated at least every periodic_review_interval_days."""
    return _interval(c, "periodic_review.last_date", "periodic_review_interval_days")


# ===================== Access control =====================

@_register(Spec("CS-AC-01", "authentication_enforced", MANDATORY,
                ["security.authentication_required", "security.anonymous_access_enabled"]))
def authentication_enforced(c: _Ctx) -> dict:
    """CS-AC-01: access requires authentication; no anonymous access."""
    c.e1_e3()
    findings = []
    if c["security.authentication_required"] is False:
        findings.append("security.authentication_required")
    if c["security.anonymous_access_enabled"] is True:
        findings.append("security.anonymous_access_enabled")
    return _from_findings(c.spec, findings)


@_register(Spec("CS-AC-02", "access_matches_approval", MANDATORY,
                [("users", ("user_id", "status", "roles")), ("roles", ("role_id",)),
                 ("approved_access", ("user_id", "roles"))]))
def access_matches_approval(c: _Ctx) -> dict:
    """CS-AC-02: active users hold only the roles approved for them."""
    c.e1_e3()
    approved = {a["user_id"]: a["roles"] for a in c["approved_access"]}
    findings = []
    for u in c["users"]:
        if not _active(u):
            continue
        if u["user_id"] not in approved:
            findings.append(u["user_id"])
        elif not u["roles"] <= approved[u["user_id"]]:
            findings.append(u["user_id"])
    return _from_findings(c.spec, findings)


@_register(Spec("CS-AC-03", "shared_accounts", MANDATORY,
                [("users", ("user_id", "status", "shared", "roles")), ("roles", ("role_id", "permissions"))]))
def shared_accounts(c: _Ctx) -> dict:
    """CS-AC-03: shared accounts hold read-only permissions at most."""
    c.e1_e3()
    findings = [u["user_id"] for u in c["users"]
                if _active(u) and u["shared"] is True
                and _effective_permissions(u, c["roles"]) - VOCAB["read_only_permissions"]]
    return _from_findings(c.spec, findings)


@_register(Spec("CS-AC-04", "segregation_of_duties", RECOMMENDATION,
                [("users", ("user_id", "status", "roles")), ("roles", ("role_id", "permissions"))]))
def segregation_of_duties(c: _Ctx) -> dict:
    """CS-AC-04: no active user is both administrator and GMP user."""
    c.e1_e3()
    findings = []
    for u in c["users"]:
        if not _active(u):
            continue
        perms = _effective_permissions(u, c["roles"])
        if perms & VOCAB["admin_permissions"] and perms & VOCAB["gmp_permissions"]:
            findings.append(u["user_id"])
    return _from_findings(c.spec, findings)


@_register(Spec("CS-AC-05", "access_changes_logged", MANDATORY,
                ["security.access_change_events_logged", "security.account_deletion_possible"]))
def access_changes_logged(c: _Ctx) -> dict:
    """CS-AC-05: creation, change and cancellation of access authorisations are recorded."""
    c.e1_e3()
    required = {"account_created", "authorisation_changed", "account_disabled"}
    if c["security.account_deletion_possible"] is True:
        required.add("account_deleted")
    return _from_findings(c.spec, required - c["security.access_change_events_logged"])


@_register(Spec("CS-AC-06", "inactivity_timeout", RECOMMENDATION,
                ["security.session_inactivity_timeout_minutes", "security.timeout_user_can_disable"],
                ["max_inactivity_timeout_minutes"]))
def inactivity_timeout(c: _Ctx) -> dict:
    """CS-AC-06: sessions time out after at most max_inactivity_timeout_minutes; users cannot disable this."""
    c.e1_e3()
    findings = []
    t = c["security.session_inactivity_timeout_minutes"]
    if t is None or t > c.params["max_inactivity_timeout_minutes"]:
        findings.append("security.session_inactivity_timeout_minutes")
    if c["security.timeout_user_can_disable"] is True:
        findings.append("security.timeout_user_can_disable")
    return _from_findings(c.spec, findings)


# ===================== Identification codes and passwords =====================

@_register(Spec("CS-PW-01", "unique_user_ids", MANDATORY,
                list(_SCOPE_11300_INPUTS) + [("users", ("user_id",))],
                applies_if=_SCOPE_11300, duplicate_user_ids_allowed=True))
def unique_user_ids(c: _Ctx) -> dict:
    """CS-PW-01: no two accounts have the same user id (case-insensitive, ASCII only)."""
    c.e1_e3()  # duplicates exempt from V6 via the spec
    groups: dict = {}
    for u in c["users"]:
        groups.setdefault(u["user_id"].translate(_ASCII_LOWER), []).append(u["user_id"])
    findings = set()
    for ids in groups.values():
        if len(ids) > 1:
            findings.update(ids)
    return _from_findings(c.spec, findings)


@_register(Spec("CS-PW-02", "password_age", MANDATORY,
                list(_SCOPE_11300_LOCAL_INPUTS) + ["security.password_max_age_days", "credential_review.last_date",
                                                   "system.operational_since", "evaluation_date"],
                ["max_password_age_days", "credential_review_interval_days"], applies_if=_SCOPE_11300_LOCAL))
def password_age(c: _Ctx) -> dict:
    """CS-PW-02: passwords expire within max_password_age_days, or a current periodic credential check exists."""
    c.e1_e2()                                                                   # 1
    evaluation = c["evaluation_date"]
    last = c["credential_review.last_date"]
    if last is not None and last > evaluation:
        raise _Invalid("credential review after evaluation_date")
    c.e3()                                                                      # 2 (both parameters)
    age = c["security.password_max_age_days"]
    if age is not None and age <= c.params["max_password_age_days"]:            # 3
        return _result(COMPLIANT)
    since = c["system.operational_since"]
    if since > evaluation:                                                      # 4
        raise _NotApplicable()
    base = last if last is not None else since                                  # 5
    due = _add_days(base, c.params["credential_review_interval_days"])
    if evaluation <= due:                                                       # 6
        return _result(COMPLIANT)
    return _result(NON_COMPLIANT, mandatory=["credential_review.last_date",      # 7
                                             "security.password_max_age_days"])


@_register(Spec("CS-PW-03", "password_length", MANDATORY,
                list(_SCOPE_11300_LOCAL_INPUTS) + ["security.password_min_length"],
                ["min_password_length"], applies_if=_SCOPE_11300_LOCAL))
def password_length(c: _Ctx) -> dict:
    """CS-PW-03: passwords have at least min_password_length characters."""
    c.e1_e3()
    ok = c["security.password_min_length"] >= c.params["min_password_length"]
    return _from_findings(c.spec, [] if ok else ["security.password_min_length"])


@_register(Spec("CS-PW-04", "password_complexity", MANDATORY,
                list(_SCOPE_11300_LOCAL_INPUTS) + ["security.password_character_classes_required"],
                ["min_password_character_classes"], applies_if=_SCOPE_11300_LOCAL))
def password_complexity(c: _Ctx) -> dict:
    """CS-PW-04: passwords require at least min_password_character_classes character classes."""
    c.e1_e3()
    ok = c["security.password_character_classes_required"] >= c.params["min_password_character_classes"]
    return _from_findings(c.spec, [] if ok else ["security.password_character_classes_required"])


@_register(Spec("CS-PW-05", "account_lockout", MANDATORY,
                list(_SCOPE_11300_LOCAL_INPUTS) + ["security.lockout_threshold"],
                ["max_failed_login_attempts"], applies_if=_SCOPE_11300_LOCAL))
def account_lockout(c: _Ctx) -> dict:
    """CS-PW-05: accounts lock after at most max_failed_login_attempts consecutive failed log-ins."""
    c.e1_e3()
    t = c["security.lockout_threshold"]
    if t is None or t > c.params["max_failed_login_attempts"]:
        return _result(NON_COMPLIANT, mandatory=["security.lockout_threshold"])
    return _result(COMPLIANT)


@_register(Spec("CS-PW-06", "failed_login_recording", MANDATORY,
                list(_SCOPE_11300_LOCAL_INPUTS) + ["security.failed_logins_logged"],
                applies_if=_SCOPE_11300_LOCAL))
def failed_login_recording(c: _Ctx) -> dict:
    """CS-PW-06: failed log-in attempts are recorded."""
    c.e1_e3()
    return _single_value(c, "security.failed_logins_logged", True)


@_register(Spec("CS-PW-07", "lockout_alert", MANDATORY,
                list(_SCOPE_11300_LOCAL_INPUTS) + ["security.alert_on_lockout"],
                applies_if=_SCOPE_11300_LOCAL))
def lockout_alert(c: _Ctx) -> dict:
    """CS-PW-07: attempted unauthorised use is reported automatically to the security function."""
    c.e1_e3()
    return _single_value(c, "security.alert_on_lockout", True)


@_register(Spec("CS-PW-10", "credential_review", MANDATORY,
                list(_SCOPE_11300_LOCAL_INPUTS) + ["credential_review.last_date", "system.operational_since",
                                                   "evaluation_date"],
                ["credential_review_interval_days"], applies_if=_SCOPE_11300_LOCAL, interval=True))
def credential_review(c: _Ctx) -> dict:
    """CS-PW-10: issued identification codes and passwords are checked at least every credential_review_interval_days."""
    return _interval(c, "credential_review.last_date", "credential_review_interval_days")


# ===================== Electronic signatures =====================

@_register(Spec("CS-ES-01", "signature_name", MANDATORY,
                ["system.electronic_signatures_used", "signatures.display_fields"], applies_if=[_ES_USED]))
def signature_name(c: _Ctx) -> dict:
    """CS-ES-01: signed records show the printed name of the signer."""
    c.e1_e3()
    return _from_findings(c.spec, [] if "printed_name" in c["signatures.display_fields"] else ["printed_name"])


@_register(Spec("CS-ES-02", "signature_date_time", MANDATORY,
                ["system.electronic_signatures_used", "signatures.display_fields"], applies_if=[_ES_USED]))
def signature_date_time(c: _Ctx) -> dict:
    """CS-ES-02: signed records show the date and time of signing."""
    c.e1_e3()
    return _from_findings(c.spec, {"date", "time"} - c["signatures.display_fields"])


@_register(Spec("CS-ES-03", "signature_meaning", MANDATORY,
                ["system.electronic_signatures_used", "signatures.display_fields"], applies_if=[_ES_USED]))
def signature_meaning(c: _Ctx) -> dict:
    """CS-ES-03: signed records show the meaning of the signature."""
    c.e1_e3()
    return _from_findings(c.spec, [] if "meaning" in c["signatures.display_fields"] else ["meaning"])


@_register(Spec("CS-ES-04", "signature_display", MANDATORY,
                ["system.electronic_signatures_used", "signatures.shown_on_screen", "signatures.shown_on_printout"],
                applies_if=[_ES_USED]))
def signature_display(c: _Ctx) -> dict:
    """CS-ES-04: the signature manifestation appears on screen and on printouts."""
    c.e1_e3()
    paths = ["signatures.shown_on_screen", "signatures.shown_on_printout"]
    return _from_findings(c.spec, [p for p in paths if c[p] is False])


@_register(Spec("CS-ES-05", "signature_link", MANDATORY,
                ["system.electronic_signatures_used", "signatures.can_be_removed",
                 "signatures.can_be_copied_or_transferred"], applies_if=[_ES_USED]))
def signature_link(c: _Ctx) -> dict:
    """CS-ES-05: signatures cannot be removed, copied or transferred."""
    c.e1_e3()
    paths = ["signatures.can_be_removed", "signatures.can_be_copied_or_transferred"]
    return _from_findings(c.spec, [p for p in paths if c[p] is True])


@_register(Spec("CS-ES-06", "signature_uniqueness", MANDATORY,
                ["system.electronic_signatures_used",
                 ("users", ("user_id", "person_ids", "shared", "status", "roles")),
                 ("roles", ("role_id", "permissions"))], applies_if=[_ES_USED]))
def signature_uniqueness(c: _Ctx) -> dict:
    """CS-ES-06: each electronic signature belongs to one person and is never reused or reassigned."""
    c.e1_e3()
    a = {u["user_id"] for u in c["users"] if u["shared"] is False and len(u["person_ids"]) > 1}
    b = {u["user_id"] for u in c["users"]
         if _active(u) and u["shared"] is True and "sign" in _effective_permissions(u, c["roles"])}
    return _from_findings(c.spec, a | b)


@_register(Spec("CS-ES-07", "signature_component_count", MANDATORY,
                ["system.electronic_signatures_used", "signatures.method", "signatures.components"],
                applies_if=[_ES_USED, _NON_BIO]))
def signature_component_count(c: _Ctx) -> dict:
    """CS-ES-07: non-biometric signatures use at least two distinct components."""
    c.e1_e3()
    ok = len(c["signatures.components"]) >= 2
    return _from_findings(c.spec, [] if ok else ["signatures.components"])


@_register(Spec("CS-ES-08", "signature_full_authentication", MANDATORY,
                ["system.electronic_signatures_used", "signatures.method", "signatures.components",
                 "signatures.first_signing_components", "signatures.non_continuous_signing_components"],
                applies_if=[_ES_USED, _NON_BIO]))
def signature_full_authentication(c: _Ctx) -> dict:
    """CS-ES-08: the first signing, and every non-continuous signing, uses all components."""
    c.e1_e2()
    comps = c["signatures.components"]
    if not (c["signatures.first_signing_components"] <= comps
            and c["signatures.non_continuous_signing_components"] <= comps):
        raise _Invalid("signing components outside components")
    c.e3()
    findings = [p for p in ("signatures.first_signing_components", "signatures.non_continuous_signing_components")
                if not comps <= c[p]]
    return _from_findings(c.spec, findings)


@_register(Spec("CS-ES-09", "signature_subsequent_component", MANDATORY,
                ["system.electronic_signatures_used", "signatures.method", "signatures.components",
                 "signatures.subsequent_signing_components"], applies_if=[_ES_USED, _NON_BIO]))
def signature_subsequent_component(c: _Ctx) -> dict:
    """CS-ES-09: subsequent signings use at least one component only the owner can execute."""
    c.e1_e2()
    if not c["signatures.subsequent_signing_components"] <= c["signatures.components"]:
        raise _Invalid("subsequent signing components outside components")
    c.e3()
    ok = bool(c["signatures.subsequent_signing_components"] & VOCAB["owner_only_components"])
    return _from_findings(c.spec, [] if ok else ["signatures.subsequent_signing_components"])


@_register(Spec("CS-ES-10", "signature_owner_only", MANDATORY,
                ["system.electronic_signatures_used", ("roles", ("role_id", "permissions")),
                 "security.passwords_retrievable"], applies_if=[_ES_USED]))
def signature_owner_only(c: _Ctx) -> dict:
    """CS-ES-10: no signing on behalf, no readable passwords."""
    c.e1_e3()
    findings = [r["role_id"] for r in c["roles"] if "sign_on_behalf" in r["permissions"]]
    if c["security.passwords_retrievable"] is True:
        findings.append("security.passwords_retrievable")
    return _from_findings(c.spec, findings)


# ===================== Batch release =====================

_BATCH = ("system.used_for_batch_certification", "==", True)


@_register(Spec("CS-BR-01", "batch_release_qp", MANDATORY,
                ["system.used_for_batch_certification",
                 ("users", ("user_id", "status", "roles", "qualified_person")),
                 ("roles", ("role_id", "permissions"))], applies_if=[_BATCH]))
def batch_release_qp(c: _Ctx) -> dict:
    """CS-BR-01: only Qualified Persons can certify batch release."""
    c.e1_e3()
    findings = [u["user_id"] for u in c["users"]
                if _active(u) and "release_batch" in _effective_permissions(u, c["roles"])
                and u["qualified_person"] is False]
    return _from_findings(c.spec, findings)


@_register(Spec("CS-BR-02", "batch_release_signature", MANDATORY,
                ["system.used_for_batch_certification", "system.electronic_signatures_used",
                 "signatures.batch_release_requires_signature"], applies_if=[_BATCH]))
def batch_release_signature(c: _Ctx) -> dict:
    """CS-BR-02: batch release is recorded with an electronic signature."""
    c.e1_e2()
    if c["signatures.batch_release_requires_signature"] is True and c["system.electronic_signatures_used"] is False:
        raise _Invalid("inconsistent export")
    c.e3()
    return _single_value(c, "signatures.batch_release_requires_signature", True)


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

DECISION_TO_ID = {s.decision: rid for rid, s in SPECS.items()}


def evaluate(requirement_id, export, evaluation_date=None, company_parameters=None) -> dict:
    """Evaluate one executable requirement of register/annex11_part11.yaml.

    requirement_id: a CS-* id (the decision name is accepted as well).
    export: the configuration export (config_model); evaluation_date: ISO date string (run input);
    company_parameters: mapping of company parameter names to integers (no defaults).

    Always returns a dict and never raises.
    """
    rid = requirement_id
    if isinstance(rid, str) and rid not in SPECS:
        rid = DECISION_TO_ID.get(rid, rid)
    spec = SPECS.get(rid) if isinstance(rid, str) else None
    interval = bool(spec and spec.interval)
    if spec is None or not isinstance(export, dict):
        return _result(INVALID, interval=interval)
    ctx = _Ctx(spec, export, evaluation_date, company_parameters)
    try:
        return RULES[rid](ctx)
    except _Invalid:
        return _result(INVALID, interval=interval)
    except _NotApplicable:
        return _result(NOT_APPLICABLE, interval=interval)
    except _ParameterMissing:
        return _result(PARAMETER_MISSING, interval=interval)
    except Exception:  # safety net: never let an exception escape
        return _result(INVALID, interval=interval)
