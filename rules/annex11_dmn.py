"""Execution of the DMN decision rules for EU GMP Annex 11 (2011) and 21 CFR Part 11 (branch 2).

Interface:
    evaluate(requirement_id, export, evaluation_date, company_parameters) -> dict

    requirement_id      an executable requirement id of register/annex11_part11.yaml ("CS-AT-01");
                        its decision name ("audit_trail_enabled") is accepted as well.
    export              the configuration export (conventions.config_model), a dict.
    evaluation_date     run input, ISO date string "YYYY-MM-DD" (a datetime.date is accepted too).
    company_parameters  dict of company parameters (conventions.company_parameters), or None.

    Returns {"outcome", "findings_mandatory", "findings_recommendation"} and, for the interval
    requirements (CS-BK-02, CS-AT-09, CS-PR-01, CS-PW-10), "due_date" (ISO string or None).
    Invalid input never raises: it gives outcome invalid_input. An unknown or non-executable
    requirement id raises ValueError (a caller error, not an input error).

All decisions (the mapping from conditions to an outcome or a finding), all vocabulary values used in
rules, all company parameter ranges and the severity of each requirement are in the a11_*.dmn files.
This module only:
  1. validates the inputs (conventions V1-V8) and orders the evaluation (E1-E3);
  2. prepares per-element facts that a single-value decision table cannot compute: effective permissions
     (union over roles), counts (distinct person_ids, accounts per user_id_key, roles outside the approval,
     list values outside signatures.components, visible characters of change_control_ref);
  3. iterates lists and collects the keys of the elements the DMN marks as findings;
  4. computes base_date + N calendar days for the interval checks;
  5. sorts and de-duplicates the findings.
"""
from __future__ import annotations

import datetime as dt
import re
from functools import lru_cache
from pathlib import Path

import pyDMNrules

HERE = Path(__file__).resolve().parent

# Largest integer that pyDMNrules (floats internally) represents exactly. See _num and _order_pair.
EXACT_INT_LIMIT = 2 ** 53


class _Invalid(Exception):
    """Internal signal: the inputs do not meet the register (-> invalid_input)."""


class DMNError(RuntimeError):
    """The DMN engine gave an error or no result for validated inputs (a programming error)."""


# ================================================================ register data used for validation
# Copied from register/annex11_part11.yaml (conventions.config_model and vocabularies);
# test_annex11_smoke.py checks that every value here equals the register.
VOCAB = {
    "permissions": ["read_record", "create_record", "modify_record", "delete_record", "approve_record", "sign",
                    "release_batch", "view_audit_trail", "manage_users", "manage_roles", "configure_system",
                    "disable_audit_trail", "change_system_time", "edit_audit_trail", "delete_audit_trail",
                    "sign_on_behalf"],
    "audit_trail_events": ["create", "modify", "delete", "confirm", "sign", "login", "logout",
                           "configuration_change"],
    "audit_trail_fields": ["user_id", "full_name", "date_time", "record_id", "action", "old_value", "new_value",
                           "reason"],
    "access_change_events": ["account_created", "authorisation_changed", "account_disabled", "account_deleted",
                             "password_reset"],
    "signature_components": ["user_id", "password", "pin", "token", "smart_card", "one_time_code", "biometric"],
    "signature_display_fields": ["printed_name", "user_id", "date", "time", "time_zone", "meaning", "role"],
}

# Characters that do not count as content of change_control_ref (CS-CC-01 step 2).
CC_WHITESPACE = " \t\r\n"


class F:
    """Field specification (one value of the export)."""

    def __init__(self, kind, *, values=None, minimum=None, maximum=None, nullable=False, vocab=None,
                 min_items=0, fields=None, key=None):
        self.kind, self.values, self.minimum, self.maximum = kind, values, minimum, maximum
        self.nullable, self.vocab, self.min_items, self.fields, self.key = nullable, vocab, min_items, fields, key


BOOL = F("bool")
DATE = F("date")
DATE_OR_NULL = F("date", nullable=True)
NON_EMPTY = F("str")


def ENUM(*values):
    return F("enum", values=list(values))


def INT(minimum, maximum=None, nullable=False):
    return F("int", minimum=minimum, maximum=maximum, nullable=nullable)


def VLIST(vocab):
    return F("vlist", vocab=vocab)


def SLIST(min_items=0):
    return F("slist", min_items=min_items)


FIELDS = {
    "evaluation_date": DATE,
    "system.validation_status": ENUM("validated", "validation_in_progress", "not_validated"),
    "system.infrastructure_qualified": BOOL,
    "system.operational_since": DATE,
    "system.electronic_signatures_used": BOOL,
    "system.used_for_batch_certification": BOOL,
    "system.holds_batch_release_records": BOOL,
    "record_types": F("olist", min_items=1, key="name", fields={
        "name": NON_EMPTY, "gmp_relevant": BOOL, "audit_trail_enabled": BOOL, "reason_for_change_required": BOOL,
        "retention_days": INT(1, nullable=True), "critical_manual_entry": BOOL,
        "manual_entry_accuracy_check": ENUM("none", "second_person", "electronic")}),
    "roles": F("olist", key="role_id", fields={"role_id": NON_EMPTY, "permissions": VLIST("permissions")}),
    "users": F("olist", key="user_id", fields={
        "user_id": NON_EMPTY, "person_ids": SLIST(min_items=1), "shared": BOOL, "status": ENUM("active", "disabled"),
        "roles": SLIST(), "qualified_person": BOOL}),
    "approved_access": F("olist", key="user_id", fields={"user_id": NON_EMPTY, "roles": SLIST()}),
    "audit_trail.events": VLIST("audit_trail_events"),
    "audit_trail.fields": VLIST("audit_trail_fields"),
    "audit_trail.retention_days": INT(1, nullable=True),
    "audit_trail.export_human_readable": BOOL,
    "audit_trail.export_electronic": BOOL,
    "audit_trail.last_review_date": DATE_OR_NULL,
    "time.timestamp_source": ENUM("system_clock", "client_clock", "user_entered"),
    "time.timestamps_include_utc_offset": BOOL,
    "time.clock_synchronised": BOOL,
    "security.authentication_required": BOOL,
    "security.anonymous_access_enabled": BOOL,
    "security.access_change_events_logged": VLIST("access_change_events"),
    "security.account_deletion_possible": BOOL,
    "security.session_inactivity_timeout_minutes": INT(1, nullable=True),
    "security.timeout_user_can_disable": BOOL,
    "security.password_authentication": ENUM("local", "external"),
    "security.password_min_length": INT(0),
    "security.password_character_classes_required": INT(0, 4),
    "security.password_max_age_days": INT(1, nullable=True),
    "security.lockout_threshold": INT(1, nullable=True),
    "security.failed_logins_logged": BOOL,
    "security.alert_on_lockout": BOOL,
    "security.passwords_retrievable": BOOL,
    "signatures.method": ENUM("non_biometric", "biometric"),
    "signatures.components": VLIST("signature_components"),
    "signatures.first_signing_components": VLIST("signature_components"),
    "signatures.subsequent_signing_components": VLIST("signature_components"),
    "signatures.non_continuous_signing_components": VLIST("signature_components"),
    "signatures.display_fields": VLIST("signature_display_fields"),
    "signatures.shown_on_screen": BOOL,
    "signatures.shown_on_printout": BOOL,
    "signatures.can_be_removed": BOOL,
    "signatures.can_be_copied_or_transferred": BOOL,
    "signatures.batch_release_requires_signature": BOOL,
    "records_export.human_readable": BOOL,
    "records_export.electronic": BOOL,
    "records_export.printout_shows_changes": BOOL,
    "backup.scheduled": BOOL,
    "backup.interval_hours": INT(1, nullable=True),
    "backup.last_successful_restore_test_date": DATE_OR_NULL,
    "periodic_review.last_date": DATE_OR_NULL,
    "credential_review.last_date": DATE_OR_NULL,
    "change_log": F("olist", key="change_id", fields={
        "change_id": NON_EMPTY, "change_control_ref": F("str_any", nullable=True)}),
}

# applies_if scopes: name -> condition inputs in order of first use (conditions themselves are in
# a11_applicability.dmn, table "Applicability <name>").
SCOPES = {
    "batch_release_records": ["system.holds_batch_release_records"],
    "batch_certification": ["system.used_for_batch_certification"],
    "electronic_signatures": ["system.electronic_signatures_used"],
    "non_biometric_signatures": ["system.electronic_signatures_used", "signatures.method"],
    "part11_300_scope": ["system.electronic_signatures_used", "signatures.method", "signatures.components"],
    "part11_300_scope_local_passwords": ["system.electronic_signatures_used", "signatures.method",
                                         "signatures.components", "security.password_authentication"],
}

ED, OPS = "evaluation_date", "system.operational_since"
ESU, METHOD, COMP, PWA = ("system.electronic_signatures_used", "signatures.method", "signatures.components",
                          "security.password_authentication")
PW_SCOPE_INPUTS = {ESU: None, METHOD: None, COMP: None, PWA: None}


class Req:
    def __init__(self, decision, file, inputs, params=(), scope=None, interval=False, e3_table=False):
        self.decision, self.file, self.inputs, self.params = decision, file, inputs, list(params)
        self.scope, self.interval, self.e3_table = scope, interval, e3_table


F_VA, F_DATA, F_AT, F_TM = ("a11_va_validation.dmn", "a11_da_bk_rc_data_backup_copies.dmn",
                            "a11_at_audit_trail.dmn", "a11_tm_time.dmn")
F_CC, F_AC, F_PW, F_ES, F_BR = ("a11_cc_pr_change_review.dmn", "a11_ac_access.dmn", "a11_pw_passwords.dmn",
                                "a11_es_signatures.dmn", "a11_br_batch_release.dmn")
F_COMMON, F_SCOPE = "a11_common.dmn", "a11_applicability.dmn"

# inputs: register path -> named fields (tuple) for lists of objects, None otherwise.
# test_annex11_smoke.py checks these against requirements[].inputs/parameters/applies_if of the register.
REQS = {
    "CS-VA-01": Req("application_validated", F_VA, {"system.validation_status": None, OPS: None, ED: None}),
    "CS-VA-02": Req("infrastructure_qualification", F_VA, {"system.infrastructure_qualified": None, OPS: None,
                                                           ED: None}),
    "CS-DA-02": Req("manual_entry_check", F_DATA, {"record_types": ("name", "gmp_relevant", "critical_manual_entry",
                                                                    "manual_entry_accuracy_check")}),
    "CS-BK-01": Req("backup_schedule", F_DATA, {"backup.scheduled": None, "backup.interval_hours": None},
                    params=["max_backup_interval_hours"]),
    "CS-BK-02": Req("restore_test", F_DATA, {"backup.last_successful_restore_test_date": None, OPS: None, ED: None},
                    params=["restore_test_interval_days"], interval=True),
    "CS-RC-01": Req("record_copy_human_readable", F_DATA, {"records_export.human_readable": None}),
    "CS-RC-02": Req("record_copy_electronic", F_DATA, {"records_export.electronic": None}),
    "CS-RC-03": Req("printout_change_indicator", F_DATA, {"system.holds_batch_release_records": None,
                                                          "records_export.printout_shows_changes": None},
                    scope="batch_release_records"),
    "CS-AT-01": Req("audit_trail_enabled", F_AT, {"record_types": ("name", "gmp_relevant", "audit_trail_enabled")}),
    "CS-AT-02": Req("audit_trail_protected", F_AT, {"roles": ("role_id", "permissions")}),
    "CS-AT-03": Req("audit_trail_settings_restricted", F_AT, {"users": ("user_id", "status", "roles"),
                                                              "roles": ("role_id", "permissions")}),
    "CS-AT-04": Req("audit_trail_event_coverage", F_AT, {"audit_trail.events": None}),
    "CS-AT-05": Req("audit_trail_field_coverage", F_AT, {"audit_trail.fields": None}),
    "CS-AT-06": Req("reason_for_change", F_AT, {"record_types": ("name", "gmp_relevant",
                                                                "reason_for_change_required")}),
    "CS-AT-07": Req("audit_trail_retention", F_AT, {"audit_trail.retention_days": None,
                                                    "record_types": ("name", "gmp_relevant", "retention_days")}),
    "CS-AT-08": Req("audit_trail_export", F_AT, {"audit_trail.export_human_readable": None,
                                                 "audit_trail.export_electronic": None}),
    "CS-AT-09": Req("audit_trail_review", F_AT, {"audit_trail.last_review_date": None, OPS: None, ED: None},
                    params=["audit_trail_review_interval_days"], interval=True),
    "CS-TM-01": Req("timestamp_origin", F_TM, {"time.timestamp_source": None}),
    "CS-TM-02": Req("timestamp_time_zone", F_TM, {"time.timestamps_include_utc_offset": None}),
    "CS-TM-03": Req("clock_synchronisation", F_TM, {"time.clock_synchronised": None}),
    "CS-CC-01": Req("change_control_reference", F_CC, {"change_log": ("change_id", "change_control_ref")}),
    "CS-PR-01": Req("periodic_review_due", F_CC, {"periodic_review.last_date": None, OPS: None, ED: None},
                    params=["periodic_review_interval_days"], interval=True),
    "CS-AC-01": Req("authentication_enforced", F_AC, {"security.authentication_required": None,
                                                      "security.anonymous_access_enabled": None}),
    "CS-AC-02": Req("access_matches_approval", F_AC, {"users": ("user_id", "status", "roles"), "roles": ("role_id",),
                                                      "approved_access": ("user_id", "roles")}),
    "CS-AC-03": Req("shared_accounts", F_AC, {"users": ("user_id", "status", "shared", "roles"),
                                              "roles": ("role_id", "permissions")}),
    "CS-AC-04": Req("segregation_of_duties", F_AC, {"users": ("user_id", "status", "roles"),
                                                    "roles": ("role_id", "permissions")}),
    "CS-AC-05": Req("access_changes_logged", F_AC, {"security.access_change_events_logged": None,
                                                    "security.account_deletion_possible": None}),
    "CS-AC-06": Req("inactivity_timeout", F_AC, {"security.session_inactivity_timeout_minutes": None,
                                                 "security.timeout_user_can_disable": None},
                    params=["max_inactivity_timeout_minutes"], e3_table=True),
    "CS-PW-01": Req("unique_user_ids", F_PW, {ESU: None, METHOD: None, COMP: None, "users": ("user_id",)},
                    scope="part11_300_scope"),
    "CS-PW-02": Req("password_age", F_PW, {**PW_SCOPE_INPUTS, "security.password_max_age_days": None,
                                           "credential_review.last_date": None, OPS: None, ED: None},
                    params=["max_password_age_days", "credential_review_interval_days"],
                    scope="part11_300_scope_local_passwords"),
    "CS-PW-03": Req("password_length", F_PW, {**PW_SCOPE_INPUTS, "security.password_min_length": None},
                    params=["min_password_length"], scope="part11_300_scope_local_passwords", e3_table=True),
    "CS-PW-04": Req("password_complexity", F_PW, {**PW_SCOPE_INPUTS,
                                                  "security.password_character_classes_required": None},
                    params=["min_password_character_classes"], scope="part11_300_scope_local_passwords",
                    e3_table=True),
    "CS-PW-05": Req("account_lockout", F_PW, {**PW_SCOPE_INPUTS, "security.lockout_threshold": None},
                    params=["max_failed_login_attempts"], scope="part11_300_scope_local_passwords", e3_table=True),
    "CS-PW-06": Req("failed_login_recording", F_PW, {**PW_SCOPE_INPUTS, "security.failed_logins_logged": None},
                    scope="part11_300_scope_local_passwords"),
    "CS-PW-07": Req("lockout_alert", F_PW, {**PW_SCOPE_INPUTS, "security.alert_on_lockout": None},
                    scope="part11_300_scope_local_passwords"),
    "CS-PW-10": Req("credential_review", F_PW, {**PW_SCOPE_INPUTS, "credential_review.last_date": None, OPS: None,
                                                ED: None},
                    params=["credential_review_interval_days"], scope="part11_300_scope_local_passwords",
                    interval=True),
    "CS-ES-01": Req("signature_name", F_ES, {ESU: None, "signatures.display_fields": None},
                    scope="electronic_signatures"),
    "CS-ES-02": Req("signature_date_time", F_ES, {ESU: None, "signatures.display_fields": None},
                    scope="electronic_signatures"),
    "CS-ES-03": Req("signature_meaning", F_ES, {ESU: None, "signatures.display_fields": None},
                    scope="electronic_signatures"),
    "CS-ES-04": Req("signature_display", F_ES, {ESU: None, "signatures.shown_on_screen": None,
                                                "signatures.shown_on_printout": None}, scope="electronic_signatures"),
    "CS-ES-05": Req("signature_link", F_ES, {ESU: None, "signatures.can_be_removed": None,
                                             "signatures.can_be_copied_or_transferred": None},
                    scope="electronic_signatures"),
    "CS-ES-06": Req("signature_uniqueness", F_ES, {ESU: None, "users": ("user_id", "person_ids", "shared", "status",
                                                                        "roles"),
                                                   "roles": ("role_id", "permissions")},
                    scope="electronic_signatures"),
    "CS-ES-07": Req("signature_component_count", F_ES, {ESU: None, METHOD: None, COMP: None},
                    scope="non_biometric_signatures"),
    "CS-ES-08": Req("signature_full_authentication", F_ES, {ESU: None, METHOD: None, COMP: None,
                                                            "signatures.first_signing_components": None,
                                                            "signatures.non_continuous_signing_components": None},
                    scope="non_biometric_signatures"),
    "CS-ES-09": Req("signature_subsequent_component", F_ES, {ESU: None, METHOD: None, COMP: None,
                                                             "signatures.subsequent_signing_components": None},
                    scope="non_biometric_signatures"),
    "CS-ES-10": Req("signature_owner_only", F_ES, {ESU: None, "roles": ("role_id", "permissions"),
                                                   "security.passwords_retrievable": None},
                    scope="electronic_signatures"),
    "CS-BR-01": Req("batch_release_qp", F_BR, {"system.used_for_batch_certification": None,
                                               "users": ("user_id", "status", "roles", "qualified_person"),
                                               "roles": ("role_id", "permissions")}, scope="batch_certification"),
    "CS-BR-02": Req("batch_release_signature", F_BR, {"system.used_for_batch_certification": None, ESU: None,
                                                      "signatures.batch_release_requires_signature": None},
                    scope="batch_certification"),
}
DECISION_TO_ID = {r.decision: rid for rid, r in REQS.items()}


# ================================================================ DMN engine
@lru_cache(maxsize=None)
def _model(file: str) -> pyDMNrules.DMN:
    dmn = pyDMNrules.DMN()
    status = dmn.useXML((HERE / file).read_text(encoding="utf-8"))
    if status.get("errors"):
        raise DMNError(f"{file}: {status['errors']}")
    return dmn


def _run(file: str, tables: list[str] | str, data: dict) -> dict:
    """Run one table (or a chain) and return the Result of the last table."""
    tables = [tables] if isinstance(tables, str) else tables
    status, result = _model(file).decideTables(dict(data), tables)
    if status.get("errors"):
        raise DMNError(f"{file} {tables}: {status['errors']}")
    last = result[-1] if isinstance(result, list) else result
    if not isinstance(last, dict) or "Result" not in last:
        raise DMNError(f"{file} {tables}: unexpected output {result!r}")
    return last["Result"]


def v(path: str) -> str:
    """DMN variable name of a register path (as in generate_annex11_dmn.py)."""
    return path.replace(".", "_")


def _num(x):
    """Integers above 2**53 are passed as 2**53 where they are compared with a company parameter: every
    parameter maximum is far below, so the comparison result is unchanged, and the float arithmetic of
    pyDMNrules stays exact."""
    if x is None:
        return None
    return min(x, EXACT_INT_LIMIT)


def _order_pair(a, b):
    """CS-AT-07 compares two unbounded export integers. If either exceeds 2**53, both are replaced by their
    rank (1, 2) among the two values: equal stays equal, order stays order, so the DMN comparison gives
    the same answer as on the original numbers."""
    if all(x is None or x <= EXACT_INT_LIMIT for x in (a, b)):
        return a, b
    rank = {x: i + 1 for i, x in enumerate(sorted({x for x in (a, b) if x is not None}))}
    return rank.get(a), rank.get(b)


# ================================================================ validation (V1-V8)
_ISO_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def _is_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _check(spec: F, value, named: tuple | None = None, key_unique: bool = True):
    """Validate one value against its field specification; return the normalised value or raise _Invalid."""
    if value is None:
        if spec.nullable:
            return None
        raise _Invalid
    k = spec.kind
    if k == "bool":
        if not isinstance(value, bool):
            raise _Invalid
        return value
    if k == "enum":
        if not isinstance(value, str) or value not in spec.values:
            raise _Invalid
        return value
    if k == "int":
        if not _is_int(value) or value < spec.minimum or (spec.maximum is not None and value > spec.maximum):
            raise _Invalid
        return value
    if k == "date":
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
    if k == "str":
        if not isinstance(value, str) or len(value) < 1:
            raise _Invalid
        return value
    if k == "str_any":
        if not isinstance(value, str):
            raise _Invalid
        return value
    if k == "vlist":
        if not isinstance(value, list) or not all(isinstance(x, str) and x in VOCAB[spec.vocab] for x in value):
            raise _Invalid
        return sorted(set(value))
    if k == "slist":
        if not isinstance(value, list) or not all(isinstance(x, str) and len(x) >= 1 for x in value):
            raise _Invalid
        if len(value) < spec.min_items:
            raise _Invalid
        return set(value)
    if k == "olist":
        if not isinstance(value, list) or len(value) < spec.min_items:
            raise _Invalid
        out = []
        for element in value:
            if not isinstance(element, dict):
                raise _Invalid
            out.append({f: _check(spec.fields[f], element.get(f)) for f in named})
        if key_unique and spec.key in named:
            keys = [e[spec.key] for e in out]
            if len(keys) != len(set(keys)):
                raise _Invalid
        return out
    raise AssertionError(k)


def _read(export, path: str):
    """Value of a register path in the export; a missing key (or a missing section) is null."""
    if not isinstance(export, dict):
        raise _Invalid
    if "." not in path:
        return export.get(path)
    section, field = path.split(".", 1)
    sec = export.get(section)
    if sec is None:
        return None
    if not isinstance(sec, dict):
        raise _Invalid
    return sec.get(field)


def _validate(rid: str, path: str, export, evaluation_date) -> object:
    named = REQS[rid].inputs[path]
    raw = evaluation_date if path == ED else _read(export, path)
    return _check(FIELDS[path], raw, named, key_unique=not (rid == "CS-PW-01" and path == "users"))


def _check_role_refs(req: Req, val: dict) -> None:
    """V7: role references exist, if the requirement names a roles field and lists roles."""
    if "roles" not in req.inputs:
        return
    known = {r["role_id"] for r in val["roles"]}
    for lst in ("users", "approved_access"):
        if lst in req.inputs and "roles" in req.inputs[lst]:
            for e in val[lst]:
                if not e["roles"] <= known:
                    raise _Invalid


@lru_cache(maxsize=None)
def _parameter_range(name: str) -> tuple[int, int]:
    out = _run(F_COMMON, "Company parameter ranges", {"parameter_name": name})
    return int(out["minimum"]), int(out["maximum"])


def _parameter_status(req: Req, params) -> tuple[str, dict]:
    """V8. 'invalid' if a parameter is present but not an integer in range; else 'missing' if one is absent."""
    if not req.params:
        return "valid", {}
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return "invalid", {}
    values, invalid, missing = {}, False, False
    for name in req.params:
        value = params.get(name)
        if value is None:          # absent (a key with value null is treated as absent)
            missing = True
            continue
        lo, hi = _parameter_range(name)
        if not _is_int(value) or not lo <= value <= hi:
            invalid = True
            continue
        values[name] = value
    return ("invalid" if invalid else "missing" if missing else "valid"), values


# ================================================================ helpers for handlers
FINDINGS = "findings"


def _first(file: str, table: str, data: dict):
    out = _run(file, table, data)
    return out["status"], [(f, None) for f in (out.get("findings") or [])]


def _collect(file: str, table: str, data: dict):
    out = _run(file, table, data)
    findings = out["finding"]
    labels = out.get("finding_label")
    if not isinstance(findings, list):
        findings, labels = [findings], [labels]
    if labels is None or not isinstance(labels, list):
        labels = [None] * len(findings)
    return FINDINGS, [(f, lab) for f, lab in zip(findings, labels) if f is not None]


def _items(file: str, table: str, rows: list[tuple[str, dict]]):
    """Run a per-element table; return (number in scope, keys of findings)."""
    in_scope, keys = 0, []
    for key, data in rows:
        out = _run(file, table, data)
        if out.get("in_scope"):
            in_scope += 1
        if out["is_finding"]:
            keys.append(key)
    return in_scope, keys


def _effective(user: dict, roles: list[dict]) -> list[str]:
    perms = {r["role_id"]: set(r["permissions"]) for r in roles}
    out: set[str] = set()
    for role in user["roles"]:
        out |= perms[role]
    return sorted(out)


def _add_days(base: dt.date, days: int):
    try:
        return base + dt.timedelta(days=days)
    except OverflowError:
        return None


def _interval(rid, file, last_path, param, val, ctx):
    pre = _run(file, f"{rid} pre-checks and base", {
        "system_operational_since": val[OPS], v(last_path): val[last_path], "evaluation_date": val[ED],
        "parameter_status": ctx["parameter_status"]})
    if pre["status"] != FINDINGS:
        return pre["status"], [], None
    due = _add_days(pre["base_date"], ctx["params"][param])
    out = _run(file, f"{rid} status", {"due_date_in_range": due is not None, "computed_due_date": due,
                                       "evaluation_date": val[ED]})
    return out["status"], [(f, None) for f in out["findings"]], out["due_date"]


def _record_rows(val, *fields):
    return [(rt["name"], {f"record_{f}": rt[f] for f in fields}) for rt in val["record_types"]]


def _records_with_gate(rid, val, *fields):
    count, keys = _items(F_AT if rid != "CS-DA-02" else F_DATA, f"{rid} per record type", _record_rows(val, *fields))
    var = "critical_record_type_count" if rid == "CS-DA-02" else "gmp_relevant_record_type_count"
    status = _run(F_AT if rid != "CS-DA-02" else F_DATA, f"{rid} scope", {var: count})["status"]
    return status, [(k, None) for k in keys]


def _users(rid, file, val, facts):
    rows = [(u["user_id"], facts(u)) for u in val["users"]]
    _, keys = _items(file, f"{rid} per user" if rid not in ("CS-PW-01", "CS-ES-06") else f"{rid} per account",
                     rows)
    return FINDINGS, [(k, None) for k in keys]


def _roles(rid, file, val):
    rows = [(r["role_id"], {"role_permissions": r["permissions"]}) for r in val["roles"]]
    _, keys = _items(file, f"{rid} per role", rows)
    return [(k, None) for k in keys]


def _bool_table(rid, file, path):
    def handler(val, ctx):
        return (*_first(file, f"{rid} {REQS[rid].decision}", {v(path): val[path]}), None)
    return handler


def _title(rid):
    return f"{rid} {REQS[rid].decision}"


# ================================================================ handlers: (val, ctx) -> (status, findings, due)
def h_va(rid, path):
    def handler(val, ctx):
        return (*_first(F_VA, _title(rid), {v(path): val[path], "system_operational_since": val[OPS],
                                            "evaluation_date": val[ED]}), None)
    return handler


def h_da02(val, ctx):
    return (*_records_with_gate("CS-DA-02", val, "gmp_relevant", "critical_manual_entry",
                                "manual_entry_accuracy_check"), None)


def h_bk01(val, ctx):
    return (*_first(F_DATA, _title("CS-BK-01"), {
        "backup_scheduled": val["backup.scheduled"], "backup_interval_hours": _num(val["backup.interval_hours"]),
        "parameter_status": ctx["parameter_status"],
        "max_backup_interval_hours": ctx["params"].get("max_backup_interval_hours")}), None)


def h_interval(rid, file, last_path, param):
    return lambda val, ctx: _interval(rid, file, last_path, param, val, ctx)


def h_at01(val, ctx):
    return (*_records_with_gate("CS-AT-01", val, "gmp_relevant", "audit_trail_enabled"), None)


def h_at02(val, ctx):
    return FINDINGS, _roles("CS-AT-02", F_AT, val), None


def h_users(rid, file, *extra):
    def handler(val, ctx):
        def facts(u):
            d = {"user_status": u["status"]}
            if "permissions" in extra:
                d["user_effective_permissions"] = _effective(u, val["roles"])
            if "shared" in extra:
                d["user_shared"] = u["shared"]
            if "qualified_person" in extra:
                d["user_qualified_person"] = u["qualified_person"]
            return d
        return (*_users(rid, file, val, facts), None)
    return handler


def h_collect(rid, file, *paths):
    def handler(val, ctx):
        return (*_collect(file, _title(rid), {v(p): val[p] for p in paths}), None)
    return handler


def h_at06(val, ctx):
    return (*_records_with_gate("CS-AT-06", val, "gmp_relevant", "reason_for_change_required"), None)


def h_at07(val, ctx):
    at = val["audit_trail.retention_days"]
    rows = []
    for rt in val["record_types"]:
        a, r = _order_pair(at, rt["retention_days"])
        rows.append((rt["name"], {"record_gmp_relevant": rt["gmp_relevant"], "audit_trail_retention_days": a,
                                  "record_retention_days": r}))
    count, keys = _items(F_AT, "CS-AT-07 per record type", rows)
    status = _run(F_AT, "CS-AT-07 scope", {"gmp_relevant_record_type_count": count})["status"]
    return status, [(k, None) for k in keys], None


def h_cc01(val, ctx):
    rows = []
    for c in val["change_log"]:
        ref = c["change_control_ref"]
        rows.append((c["change_id"], {
            "change_control_ref_is_null": ref is None,
            "change_control_ref_visible_length": 0 if ref is None else sum(ch not in CC_WHITESPACE for ch in ref)}))
    _, keys = _items(F_CC, "CS-CC-01 per change", rows)
    return FINDINGS, [(k, None) for k in keys], None


def h_ac02(val, ctx):
    approvals = {a["user_id"]: a["roles"] for a in val["approved_access"]}

    def facts(u):
        approved = approvals.get(u["user_id"])
        return {"user_status": u["status"], "user_has_approval_record": approved is not None,
                "user_unapproved_role_count": len(u["roles"] - approved) if approved is not None else 0}
    return (*_users("CS-AC-02", F_AC, val, facts), None)


def h_ac06(val, ctx):
    data = {v("security.session_inactivity_timeout_minutes"): _num(val["security.session_inactivity_timeout_minutes"]),
            v("security.timeout_user_can_disable"): val["security.timeout_user_can_disable"],
            "max_inactivity_timeout_minutes": ctx["params"]["max_inactivity_timeout_minutes"]}
    return (*_collect(F_AC, _title("CS-AC-06"), data), None)


def h_pw01(val, ctx):
    keys: dict[str, int] = {}
    for u in val["users"]:
        k = _user_id_key(u["user_id"])
        keys[k] = keys.get(k, 0) + 1
    rows = [(u["user_id"], {"user_id_key_account_count": keys[_user_id_key(u["user_id"])]}) for u in val["users"]]
    _, found = _items(F_PW, "CS-PW-01 per account", rows)
    return FINDINGS, [(k, None) for k in found], None


_ASCII_UPPER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def _user_id_key(user_id: str) -> str:
    """derived.user_id_key: ASCII A-Z -> a-z, nothing else."""
    return user_id.translate(_ASCII_UPPER)


def h_pw02(val, ctx):
    params = ctx["params"]
    pre = _run(F_PW, "CS-PW-02 pre-checks and base", {
        "credential_review_last_date": val["credential_review.last_date"],
        "parameter_status": ctx["parameter_status"],
        "security_password_max_age_days": _num(val["security.password_max_age_days"]),
        "max_password_age_days": params.get("max_password_age_days"),
        "system_operational_since": val[OPS], "evaluation_date": val[ED]})
    if pre["status"] != FINDINGS:
        return pre["status"], [], None
    due = None
    if pre["periodic_check_needed"]:
        due = _add_days(pre["base_date"], params["credential_review_interval_days"])
    out = _run(F_PW, "CS-PW-02 status", {
        "periodic_check_needed": pre["periodic_check_needed"], "due_date_in_range": due is not None,
        "computed_due_date": due, "evaluation_date": val[ED]})
    return out["status"], [(f, None) for f in out["findings"]], None


def h_param_first(rid, path, param):
    def handler(val, ctx):
        return (*_first(F_PW, _title(rid), {v(path): _num(val[path]), param: ctx["params"][param]}), None)
    return handler


def h_display(rid):
    def handler(val, ctx):
        return (*_first(F_ES, _title(rid), {"signatures_display_fields": val["signatures.display_fields"]}), None)
    return handler


def h_es06(val, ctx):
    def facts(u):
        return {"user_shared": u["shared"], "user_distinct_person_count": len(u["person_ids"]),
                "user_status": u["status"], "user_effective_permissions": _effective(u, val["roles"])}
    return (*_users("CS-ES-06", F_ES, val, facts), None)


def h_es07(val, ctx):
    return (*_first(F_ES, _title("CS-ES-07"), {"signatures_distinct_component_count": len(val[COMP])}), None)


def h_es08(val, ctx):
    comp = set(val[COMP])
    first = set(val["signatures.first_signing_components"])
    nc = set(val["signatures.non_continuous_signing_components"])
    return (*_first(F_ES, _title("CS-ES-08"), {
        "first_signing_extra_count": len(first - comp), "first_signing_missing_count": len(comp - first),
        "non_continuous_signing_extra_count": len(nc - comp),
        "non_continuous_signing_missing_count": len(comp - nc)}), None)


def h_es09(val, ctx):
    sub = val["signatures.subsequent_signing_components"]
    return (*_first(F_ES, _title("CS-ES-09"), {"subsequent_signing_extra_count": len(set(sub) - set(val[COMP])),
                                               "signatures_subsequent_signing_components": sub}), None)


def h_es10(val, ctx):
    role_findings = _roles("CS-ES-10", F_ES, val)
    status, system_findings = _first(F_ES, _title("CS-ES-10"), {
        "security_passwords_retrievable": val["security.passwords_retrievable"]})
    return status, role_findings + system_findings, None


def h_br02(val, ctx):
    return (*_first(F_BR, _title("CS-BR-02"), {
        "signatures_batch_release_requires_signature": val["signatures.batch_release_requires_signature"],
        "system_electronic_signatures_used": val[ESU]}), None)


HANDLERS = {
    "CS-VA-01": h_va("CS-VA-01", "system.validation_status"),
    "CS-VA-02": h_va("CS-VA-02", "system.infrastructure_qualified"),
    "CS-DA-02": h_da02,
    "CS-BK-01": h_bk01,
    "CS-BK-02": h_interval("CS-BK-02", F_DATA, "backup.last_successful_restore_test_date",
                           "restore_test_interval_days"),
    "CS-RC-01": _bool_table("CS-RC-01", F_DATA, "records_export.human_readable"),
    "CS-RC-02": _bool_table("CS-RC-02", F_DATA, "records_export.electronic"),
    "CS-RC-03": _bool_table("CS-RC-03", F_DATA, "records_export.printout_shows_changes"),
    "CS-AT-01": h_at01,
    "CS-AT-02": h_at02,
    "CS-AT-03": h_users("CS-AT-03", F_AT, "permissions"),
    "CS-AT-04": h_collect("CS-AT-04", F_AT, "audit_trail.events"),
    "CS-AT-05": h_collect("CS-AT-05", F_AT, "audit_trail.fields"),
    "CS-AT-06": h_at06,
    "CS-AT-07": h_at07,
    "CS-AT-08": h_collect("CS-AT-08", F_AT, "audit_trail.export_human_readable", "audit_trail.export_electronic"),
    "CS-AT-09": h_interval("CS-AT-09", F_AT, "audit_trail.last_review_date", "audit_trail_review_interval_days"),
    "CS-TM-01": _bool_table("CS-TM-01", F_TM, "time.timestamp_source"),
    "CS-TM-02": _bool_table("CS-TM-02", F_TM, "time.timestamps_include_utc_offset"),
    "CS-TM-03": _bool_table("CS-TM-03", F_TM, "time.clock_synchronised"),
    "CS-CC-01": h_cc01,
    "CS-PR-01": h_interval("CS-PR-01", F_CC, "periodic_review.last_date", "periodic_review_interval_days"),
    "CS-AC-01": h_collect("CS-AC-01", F_AC, "security.authentication_required", "security.anonymous_access_enabled"),
    "CS-AC-02": h_ac02,
    "CS-AC-03": h_users("CS-AC-03", F_AC, "permissions", "shared"),
    "CS-AC-04": h_users("CS-AC-04", F_AC, "permissions"),
    "CS-AC-05": h_collect("CS-AC-05", F_AC, "security.access_change_events_logged",
                          "security.account_deletion_possible"),
    "CS-AC-06": h_ac06,
    "CS-PW-01": h_pw01,
    "CS-PW-02": h_pw02,
    "CS-PW-03": h_param_first("CS-PW-03", "security.password_min_length", "min_password_length"),
    "CS-PW-04": h_param_first("CS-PW-04", "security.password_character_classes_required",
                              "min_password_character_classes"),
    "CS-PW-05": h_param_first("CS-PW-05", "security.lockout_threshold", "max_failed_login_attempts"),
    "CS-PW-06": _bool_table("CS-PW-06", F_PW, "security.failed_logins_logged"),
    "CS-PW-07": _bool_table("CS-PW-07", F_PW, "security.alert_on_lockout"),
    "CS-PW-10": h_interval("CS-PW-10", F_PW, "credential_review.last_date", "credential_review_interval_days"),
    "CS-ES-01": h_display("CS-ES-01"),
    "CS-ES-02": h_collect("CS-ES-02", F_ES, "signatures.display_fields"),
    "CS-ES-03": h_display("CS-ES-03"),
    "CS-ES-04": h_collect("CS-ES-04", F_ES, "signatures.shown_on_screen", "signatures.shown_on_printout"),
    "CS-ES-05": h_collect("CS-ES-05", F_ES, "signatures.can_be_removed", "signatures.can_be_copied_or_transferred"),
    "CS-ES-06": h_es06,
    "CS-ES-07": h_es07,
    "CS-ES-08": h_es08,
    "CS-ES-09": h_es09,
    "CS-ES-10": h_es10,
    "CS-BR-01": h_users("CS-BR-01", F_BR, "permissions", "qualified_person"),
    "CS-BR-02": h_br02,
}


# ================================================================ severity (S1-S3)
@lru_cache(maxsize=None)
def _target(rid: str, label) -> str:
    out = _run(F_COMMON, ["Severity per requirement", "Finding routing (S1-S3)"],
               {"requirement_id": rid, "finding_label": label})
    return out["findings_list"]


def _result(req: Req, outcome: str, mandatory=(), recommendation=(), due=None) -> dict:
    out = {"outcome": outcome, "findings_mandatory": sorted(set(mandatory)),
           "findings_recommendation": sorted(set(recommendation))}
    if req.interval:
        out["due_date"] = due.isoformat() if (due is not None and outcome in ("compliant", "non_compliant")) else None
    return out


def _evaluate(rid: str, req: Req, export, evaluation_date, company_parameters) -> dict:
    val: dict = {}
    # E1: applies_if, condition inputs validated in order, table consulted after each validation.
    if req.scope:
        data = {}
        for path in SCOPES[req.scope]:
            val[path] = _validate(rid, path, export, evaluation_date)
            data[v(path)] = val[path]
            applicability = _run(F_SCOPE, f"Applicability {req.scope}", data)["applicability"]
            if applicability == "not_applicable":
                return _result(req, "not_applicable")
            if applicability == "applicable":
                break
        if applicability != "applicable":
            raise DMNError(f"{rid}: applicability not resolved ({applicability})")
    # E2: every other listed input (V1-V7).
    for path in req.inputs:
        if path not in val:
            val[path] = _validate(rid, path, export, evaluation_date)
    _check_role_refs(req, val)
    # E3 inputs (V8); where E3 sits in the rule steps is decided in the DMN tables.
    parameter_status, params = _parameter_status(req, company_parameters)
    ctx = {"parameter_status": parameter_status, "params": params}
    if req.e3_table:
        status = _run(F_COMMON, "Company parameter check (E3)", {"parameter_status": parameter_status})["status"]
        if status != FINDINGS:
            return _result(req, status)
    status, findings, due = HANDLERS[rid](val, ctx)
    if status != FINDINGS:
        return _result(req, status)
    mandatory, recommendation = [], []
    for text, label in findings:
        (mandatory if _target(rid, label) == "findings_mandatory" else recommendation).append(text)
    outcome = _run(F_COMMON, "Outcome from findings (S1-S3)", {
        "mandatory_finding_count": len(set(mandatory)),
        "recommendation_finding_count": len(set(recommendation))})["outcome"]
    return _result(req, outcome, mandatory, recommendation, due)


def evaluate(requirement_id: str, export, evaluation_date=None, company_parameters=None) -> dict:
    """Evaluate one executable requirement of register/annex11_part11.yaml with the DMN rules."""
    rid = DECISION_TO_ID.get(requirement_id, requirement_id)
    if rid not in REQS:
        raise ValueError(f"unknown or non-executable requirement: {requirement_id!r}")
    req = REQS[rid]
    try:
        return _evaluate(rid, req, export, evaluation_date, company_parameters)
    except _Invalid:
        return _result(req, "invalid_input")
