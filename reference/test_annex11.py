"""Own tests for the Annex 11 / Part 11 reference implementation, written from register/annex11_part11.yaml."""

import copy
import re

import pytest

import annex11
from annex11 import evaluate

REG = annex11.REGISTER
EXECUTABLE = [r for r in REG["requirements"] if r.get("executable")]
INTERVAL_IDS = set(REG["conventions"]["forms"]["interval"]["requirements"])

EVAL = "2026-12-17"

PARAMS = {
    "max_password_age_days": 90,
    "min_password_length": 8,
    "min_password_character_classes": 3,
    "max_failed_login_attempts": 5,
    "max_inactivity_timeout_minutes": 15,
    "max_backup_interval_hours": 24,
    "restore_test_interval_days": 365,
    "audit_trail_review_interval_days": 30,
    "periodic_review_interval_days": 730,
    "credential_review_interval_days": 180,
}


def base_export():
    """A compliant export built from the register's config_model (written for these tests)."""
    return {
        "system": {
            "validation_status": "validated",
            "infrastructure_qualified": True,
            "operational_since": "2024-01-01",
            "electronic_signatures_used": True,
            "used_for_batch_certification": True,
            "holds_batch_release_records": True,
        },
        "record_types": [
            {"name": "batch_record", "gmp_relevant": True, "audit_trail_enabled": True,
             "reason_for_change_required": True, "retention_days": 3650, "critical_manual_entry": True,
             "manual_entry_accuracy_check": "second_person"},
            {"name": "canteen_menu", "gmp_relevant": False, "audit_trail_enabled": False,
             "reason_for_change_required": False, "retention_days": None, "critical_manual_entry": True,
             "manual_entry_accuracy_check": "none"},
        ],
        "roles": [
            {"role_id": "operator", "permissions": ["read_record", "create_record", "modify_record", "sign"]},
            {"role_id": "qp", "permissions": ["read_record", "approve_record", "sign", "release_batch"]},
            {"role_id": "admin", "permissions": ["manage_users", "manage_roles", "configure_system"]},
            {"role_id": "viewer", "permissions": ["read_record", "view_audit_trail"]},
        ],
        "users": [
            {"user_id": "alice", "person_ids": ["P1"], "shared": False, "status": "active",
             "roles": ["operator"], "qualified_person": False},
            {"user_id": "bob", "person_ids": ["P2"], "shared": False, "status": "active",
             "roles": ["qp"], "qualified_person": True},
            {"user_id": "carol", "person_ids": ["P3"], "shared": False, "status": "active",
             "roles": ["admin"], "qualified_person": False},
            {"user_id": "kiosk", "person_ids": ["P4", "P5"], "shared": True, "status": "active",
             "roles": ["viewer"], "qualified_person": False},
            {"user_id": "dave", "person_ids": ["P6"], "shared": False, "status": "disabled",
             "roles": ["operator", "admin"], "qualified_person": False},
        ],
        "approved_access": [
            {"user_id": "alice", "roles": ["operator"]},
            {"user_id": "bob", "roles": ["qp", "viewer"]},
            {"user_id": "carol", "roles": ["admin"]},
            {"user_id": "kiosk", "roles": ["viewer"]},
        ],
        "audit_trail": {
            "events": ["create", "modify", "delete", "confirm", "sign"],
            "fields": ["user_id", "date_time", "record_id", "action", "old_value", "new_value", "reason"],
            "retention_days": None,
            "export_human_readable": True,
            "export_electronic": True,
            "last_review_date": "2026-12-01",
        },
        "time": {"timestamp_source": "system_clock", "timestamps_include_utc_offset": True,
                 "clock_synchronised": True},
        "security": {
            "authentication_required": True,
            "anonymous_access_enabled": False,
            "access_change_events_logged": ["account_created", "authorisation_changed", "account_disabled"],
            "account_deletion_possible": False,
            "session_inactivity_timeout_minutes": 15,
            "timeout_user_can_disable": False,
            "password_authentication": "local",
            "password_min_length": 8,
            "password_character_classes_required": 3,
            "password_max_age_days": 90,
            "lockout_threshold": 5,
            "failed_logins_logged": True,
            "alert_on_lockout": True,
            "passwords_retrievable": False,
        },
        "signatures": {
            "method": "non_biometric",
            "components": ["user_id", "password"],
            "first_signing_components": ["user_id", "password"],
            "subsequent_signing_components": ["password"],
            "non_continuous_signing_components": ["user_id", "password"],
            "display_fields": ["printed_name", "date", "time", "meaning"],
            "shown_on_screen": True,
            "shown_on_printout": True,
            "can_be_removed": False,
            "can_be_copied_or_transferred": False,
            "batch_release_requires_signature": True,
        },
        "records_export": {"human_readable": True, "electronic": True, "printout_shows_changes": True},
        "backup": {"scheduled": True, "interval_hours": 24, "last_successful_restore_test_date": "2026-06-01"},
        "periodic_review": {"last_date": "2025-06-01"},
        "credential_review": {"last_date": "2026-10-01"},
        "change_log": [{"change_id": "CHG-1", "change_control_ref": "CC-2026-001"}],
    }


def set_path(export, path, value):
    parts = path.split(".")
    cur = export
    for p in parts[:-1]:
        cur = cur[p]
    if value is DELETE:
        del cur[parts[-1]]
    else:
        cur[parts[-1]] = value


DELETE = object()


def run(rid, changes=None, evaluation_date=EVAL, params=None, export=None):
    ex = copy.deepcopy(export if export is not None else base_export())
    for path, value in (changes or {}).items():
        set_path(ex, path, value)
    return evaluate(rid, ex, evaluation_date, PARAMS if params is None else params)


def out(*args, **kwargs):
    return run(*args, **kwargs)["outcome"]


# ==========================================================================
# Structure: transcription matches the register
# ==========================================================================

class TestStructure:
    def test_all_executable_requirements_implemented(self):
        assert len(EXECUTABLE) == 48
        assert set(annex11.SPECS) == {r["id"] for r in EXECUTABLE}

    @pytest.mark.parametrize("req", EXECUTABLE, ids=lambda r: r["id"])
    def test_decision_severity_interval(self, req):
        spec = annex11.SPECS[req["id"]]
        assert spec.decision == req["decision"]
        assert spec.severity == req["severity"]
        assert spec.interval == (req.get("form") == "interval")
        assert spec.interval == (req["id"] in INTERVAL_IDS)
        assert spec.interval == ("due_date" in (req.get("extra_outputs") or {}))

    @pytest.mark.parametrize("req", EXECUTABLE, ids=lambda r: r["id"])
    def test_inputs_match_register(self, req):
        spec = annex11.SPECS[req["id"]]
        mine = {}
        for i in spec.inputs:
            if isinstance(i, str):
                mine[i] = None
            else:
                mine[i[0]] = set(i[1])
        theirs = {}
        for name, text in req["inputs"].items():
            m = re.match(r"^list of \{([^}]*)\}", text)
            theirs[name] = {f.strip() for f in m.group(1).split(",")} if m else None
        assert mine == theirs

    @pytest.mark.parametrize("req", EXECUTABLE, ids=lambda r: r["id"])
    def test_parameters_match_register(self, req):
        assert set(annex11.SPECS[req["id"]].parameters) == set((req.get("parameters") or {}))

    @pytest.mark.parametrize("req", EXECUTABLE, ids=lambda r: r["id"])
    def test_applies_if_matches_register(self, req):
        conds = []
        if req.get("applies_if"):
            for part in req["applies_if"].split(" and "):
                m = re.match(r"^(\S+) (==|contains) (\S+)$", part.strip())
                path, op, value = m.groups()
                value = {"true": True, "false": False}.get(value, value)
                conds.append((path, op, value))
        assert list(annex11.SPECS[req["id"]].applies_if) == conds

    def test_docstrings_name_requirement(self):
        for rid, fn in annex11.RULES.items():
            assert fn.__doc__.startswith(rid + ":")

    def test_enums_and_ranges_read_from_register(self):
        assert annex11.ENUMS["signatures.method"] == {"non_biometric", "biometric"}
        assert annex11.ENUMS["security.password_authentication"] == {"local", "external"}
        assert annex11.ENUMS["system.validation_status"] == {"validated", "validation_in_progress", "not_validated"}
        assert annex11.PARAM_RANGES["min_password_character_classes"] == (1, 4)
        assert set(annex11.PARAM_RANGES) == set(PARAMS)

    def test_every_field_type_exists_in_config_model(self):
        model = REG["conventions"]["config_model"]
        for path in annex11.FIELD_TYPES:
            if path == "evaluation_date":
                continue
            if "[]." in path:
                lst, field = path.split("[].")
                assert field in model[lst][0]
            else:
                section, field = path.split(".")
                assert field in model[section]


# ==========================================================================
# Baseline and output contract
# ==========================================================================

class TestContract:
    @pytest.mark.parametrize("rid", sorted(annex11.SPECS))
    def test_baseline_compliant(self, rid):
        r = run(rid)
        assert r["outcome"] == "compliant", (rid, r)
        assert r["findings_mandatory"] == [] and r["findings_recommendation"] == []
        assert ("due_date" in r) == (rid in INTERVAL_IDS)

    @pytest.mark.parametrize("rid", sorted(annex11.SPECS))
    def test_never_raises_on_garbage(self, rid):
        for export in (None, [], "x", 1, {"system": "x"}, {"system": [], "signatures": 3}):
            r = evaluate(rid, export, EVAL, PARAMS)
            assert r["outcome"] in ("invalid_input", "not_applicable", "parameter_missing")
        for ed in (None, "2026-02-30", 20261217, "17-12-2026"):
            evaluate(rid, base_export(), ed, PARAMS)
        for cp in (None, [], "x", {"max_password_age_days": "90"}):
            evaluate(rid, base_export(), EVAL, cp)

    def test_unknown_requirement(self):
        r = evaluate("CS-XX-99", base_export(), EVAL, PARAMS)
        assert r == {"outcome": "invalid_input", "findings_mandatory": [], "findings_recommendation": []}
        assert evaluate("CS-VA-03", base_export(), EVAL, PARAMS)["outcome"] == "invalid_input"  # not executable

    def test_decision_name_accepted(self):
        assert evaluate("application_validated", base_export(), EVAL, PARAMS)["outcome"] == "compliant"

    def test_findings_sorted_by_code_point(self):
        ex = base_export()
        ex["record_types"] = [
            {"name": n, "gmp_relevant": True, "audit_trail_enabled": False}
            for n in ["b", "a", "B", "Z", "é"]
        ]
        r = evaluate("CS-AT-01", ex, EVAL, PARAMS)
        assert r["findings_mandatory"] == ["B", "Z", "a", "b", "é"]

    def test_export_keys_named_like_run_inputs_are_ignored(self):
        ex = base_export()
        ex["evaluation_date"] = "1900-01-01"
        ex["company_parameters"] = {"min_password_length": 1}
        assert evaluate("CS-VA-01", ex, EVAL, PARAMS)["outcome"] == "compliant"
        assert evaluate("CS-PW-03", ex, EVAL, {})["outcome"] == "parameter_missing"


# ==========================================================================
# Validation V1-V8
# ==========================================================================

class TestValidation:
    def test_v1_unlisted_inputs_ignored(self):
        assert out("CS-RC-01", {"system": "garbage", "users": None}) == "compliant"
        assert out("CS-AT-01", {"record_types": [{"name": "x", "gmp_relevant": True, "audit_trail_enabled": True,
                                                   "retention_days": "bad"}]}) == "compliant"

    def test_v1_evaluation_date_only_when_listed(self):
        assert out("CS-RC-01", evaluation_date="nonsense") == "compliant"
        assert out("CS-VA-01", evaluation_date="nonsense") == "invalid_input"

    @pytest.mark.parametrize("value", [1, 0, "true", None, 1.0])
    def test_v2_boolean(self, value):
        assert out("CS-RC-01", {"records_export.human_readable": value}) == "invalid_input"

    @pytest.mark.parametrize("value", [8.0, True, "8", -1])
    def test_v2_integer(self, value):
        assert out("CS-PW-03", {"security.password_min_length": value}) == "invalid_input"

    def test_v2_integer_bounds(self):
        assert out("CS-PW-04", {"security.password_character_classes_required": 5}) == "invalid_input"
        assert out("CS-PW-04", {"security.password_character_classes_required": 4}) == "compliant"
        assert out("CS-PW-03", {"security.password_min_length": 0}) == "non_compliant"
        assert out("CS-PW-05", {"security.lockout_threshold": 0}) == "invalid_input"
        assert out("CS-BK-01", {"backup.interval_hours": 10**30}) == "non_compliant"  # no upper bound

    @pytest.mark.parametrize("value", ["2026-02-29", "2026-13-01", "0000-01-01", "2026-1-01", "20260101",
                                       "2026-01-01T00:00", " 2026-01-01", "２０２６-01-01", None, 20260101])
    def test_v2_date(self, value):
        assert out("CS-VA-01", {"system.operational_since": value}) == "invalid_input"

    def test_v2_date_extremes(self):
        assert out("CS-VA-01", {"system.operational_since": "0001-01-01"}) == "compliant"
        assert out("CS-VA-01", evaluation_date="9999-12-31") == "compliant"

    @pytest.mark.parametrize("value", ["Validated", "validated ", "", None, 1])
    def test_v2_enum(self, value):
        assert out("CS-VA-01", {"system.validation_status": value}) == "invalid_input"

    def test_v2_non_object_element(self):
        for bad in ["x", 1, None, [], True]:
            assert out("CS-AT-02", {"roles": [bad]}) == "invalid_input"

    def test_v2_non_string_list_element(self):
        assert out("CS-AT-04", {"audit_trail.events": ["create", 1]}) == "invalid_input"
        assert out("CS-AC-02", {"approved_access": [{"user_id": "alice", "roles": [None]}]}) == "invalid_input"

    def test_v2_non_empty_string(self):
        assert out("CS-AT-02", {"roles": [{"role_id": "", "permissions": []}]}) == "invalid_input"
        assert out("CS-AT-02", {"roles": [{"role_id": " ", "permissions": []}]}) == "compliant"

    def test_v3_missing_key_is_null(self):
        assert out("CS-RC-01", {"records_export.human_readable": DELETE}) == "invalid_input"
        assert out("CS-RC-01", {"records_export": DELETE}) == "invalid_input"
        # null last_date is allowed -> base = operational_since 2024-01-01 + 730 days = 2025-12-31 (leap year) < EVAL
        assert run("CS-PR-01", {"periodic_review": DELETE})["due_date"] == "2025-12-31"
        assert out("CS-PR-01", {"periodic_review.last_date": DELETE}) == "non_compliant"
        assert out("CS-PR-01", {"periodic_review": None}) == "non_compliant"
        assert out("CS-PR-01", {"periodic_review": "2025-06-01"}) == "invalid_input"

    def test_v3_null_list(self):
        assert out("CS-CC-01", {"change_log": None}) == "invalid_input"
        assert out("CS-CC-01", {"change_log": DELETE}) == "invalid_input"

    def test_v4_empty_lists(self):
        assert out("CS-AT-01", {"record_types": []}) == "invalid_input"
        assert out("CS-CC-01", {"change_log": []}) == "compliant"
        assert out("CS-AT-02", {"roles": []}) == "compliant"
        users = base_export()["users"]
        users[0]["person_ids"] = []
        assert out("CS-ES-06", {"users": users}) == "invalid_input"
        assert out("CS-AC-04", {"users": users}) == "compliant"  # person_ids not named

    def test_v5_sets_and_vocabulary(self):
        assert out("CS-AT-04", {"audit_trail.events": ["create", "create", "modify", "delete", "confirm"]}) == "compliant"
        assert out("CS-AT-04", {"audit_trail.events": ["Create", "modify", "delete", "confirm"]}) == "invalid_input"
        assert out("CS-ES-01", {"signatures.display_fields": ["printed_name", "seal"]}) == "invalid_input"
        assert out("CS-AT-02", {"roles": [{"role_id": "r", "permissions": ["superuser"]}]}) == "invalid_input"

    def test_v6_unique_keys(self):
        rt = base_export()["record_types"]
        rt[1]["name"] = "batch_record"
        assert out("CS-AT-01", {"record_types": rt}) == "invalid_input"
        assert out("CS-CC-01", {"change_log": [{"change_id": "A", "change_control_ref": "x"},
                                               {"change_id": "A", "change_control_ref": "y"}]}) == "invalid_input"
        aa = base_export()["approved_access"] + [{"user_id": "alice", "roles": []}]
        assert out("CS-AC-02", {"approved_access": aa}) == "invalid_input"

    def test_v6_exact_comparison(self):
        users = base_export()["users"]
        users[1]["user_id"] = "ALICE"
        users[1]["roles"] = ["operator"]
        assert out("CS-AC-04", {"users": users}) == "compliant"  # "alice" and "ALICE" differ outside CS-PW-01

    def test_v6_only_when_key_named(self):
        # CS-AT-02 lists roles {role_id, permissions}: duplicates invalid
        roles = base_export()["roles"] + [{"role_id": "viewer", "permissions": []}]
        assert out("CS-AT-02", {"roles": roles}) == "invalid_input"

    def test_v7_role_references(self):
        users = base_export()["users"]
        users[0]["roles"] = ["ghost"]
        for rid in ["CS-AT-03", "CS-AC-02", "CS-AC-03", "CS-AC-04", "CS-ES-06", "CS-BR-01"]:
            assert out(rid, {"users": users}) == "invalid_input", rid
        # disabled users are validated too
        users = base_export()["users"]
        users[4]["roles"] = ["ghost"]
        assert out("CS-AC-04", {"users": users}) == "invalid_input"
        aa = base_export()["approved_access"]
        aa[0]["roles"] = ["ghost"]
        assert out("CS-AC-02", {"approved_access": aa}) == "invalid_input"
        # CS-PW-01 does not name users[].roles: no V7
        users = base_export()["users"]
        users[0]["roles"] = ["ghost"]
        assert out("CS-PW-01", {"users": users}) == "compliant"

    def test_v7_role_ids_case_sensitive(self):
        users = base_export()["users"]
        users[0]["roles"] = ["Operator"]
        assert out("CS-AC-04", {"users": users}) == "invalid_input"

    def test_v8_parameters(self):
        p = dict(PARAMS)
        del p["min_password_length"]
        assert out("CS-PW-03", params=p) == "parameter_missing"
        assert out("CS-RC-01", params={}) == "compliant"  # requirement without parameters
        for bad in [0, 1025, "8", 8.0, True]:
            assert out("CS-PW-03", params=dict(PARAMS, min_password_length=bad)) == "invalid_input", bad
        assert out("CS-PW-03", params=dict(PARAMS, min_password_length=1024)) == "non_compliant"
        assert evaluate("CS-PW-03", base_export(), EVAL, None)["outcome"] == "parameter_missing"
        assert evaluate("CS-PW-03", base_export(), EVAL, [8])["outcome"] == "invalid_input"

    def test_v8_null_parameter_is_absent(self):
        # V8 (v0.2.3): a parameter key present with value null is treated as absent -> parameter_missing
        assert out("CS-PW-05", params=dict(PARAMS, max_failed_login_attempts=None)) == "parameter_missing"
        assert out("CS-PW-03", params=dict(PARAMS, min_password_length=None)) == "parameter_missing"
        r = run("CS-PR-01", params=dict(PARAMS, periodic_review_interval_days=None))
        assert r == {"outcome": "parameter_missing", "findings_mandatory": [], "findings_recommendation": [],
                     "due_date": None}
        # present and invalid still wins over a null (absent) one
        assert out("CS-PW-02", params=dict(PARAMS, max_password_age_days=None,
                                           credential_review_interval_days=0)) == "invalid_input"
        assert out("CS-PW-02", params=dict(PARAMS, credential_review_interval_days=None)) == "parameter_missing"
        # parameters of other requirements are not read
        assert out("CS-PW-03", params=dict(PARAMS, max_failed_login_attempts=None)) == "compliant"

    def test_v8_invalid_before_missing(self):
        p = {"max_password_age_days": 0}  # invalid; credential_review_interval_days absent
        assert out("CS-PW-02", params=p) == "invalid_input"
        p = {"max_password_age_days": 90}
        assert out("CS-PW-02", params=p) == "parameter_missing"

    def test_e3_after_e2(self):
        assert out("CS-PW-03", {"security.password_min_length": None}, params={}) == "invalid_input"


# ==========================================================================
# E1 applies_if
# ==========================================================================

class TestAppliesIf:
    PW = ["CS-PW-01", "CS-PW-02", "CS-PW-03", "CS-PW-04", "CS-PW-05", "CS-PW-06", "CS-PW-07", "CS-PW-10"]
    LOCAL = PW[1:]

    @pytest.mark.parametrize("rid", PW)
    def test_11300_scope(self, rid):
        assert out(rid, {"system.electronic_signatures_used": False}) == "not_applicable"
        assert out(rid, {"signatures.method": "biometric"}) == "not_applicable"
        assert out(rid, {"signatures.components": ["password", "token"]}) == "not_applicable"
        assert out(rid, {"signatures.components": ["user_id", "pin"]}) == "not_applicable"

    @pytest.mark.parametrize("rid", LOCAL)
    def test_external_idp(self, rid):
        assert out(rid, {"security.password_authentication": "external"}) == "not_applicable"
        assert out(rid, {"security.password_authentication": "LOCAL"}) == "invalid_input"

    def test_pw01_ignores_password_authentication(self):
        assert out("CS-PW-01", {"security.password_authentication": "external"}) == "compliant"

    def test_left_to_right_later_inputs_not_validated(self):
        # first condition false -> later inputs (and other inputs) are not validated
        ch = {"system.electronic_signatures_used": False, "signatures.method": "x",
              "signatures.components": "x", "security.password_min_length": None}
        assert out("CS-PW-03", ch, params={}) == "not_applicable"
        # earlier condition invalid -> invalid_input even if a later one is false
        assert out("CS-PW-03", {"system.electronic_signatures_used": None, "signatures.method": "biometric"}) \
            == "invalid_input"
        # second condition false, third input invalid -> not_applicable
        assert out("CS-PW-03", {"signatures.method": "biometric", "signatures.components": ["bogus"]}) \
            == "not_applicable"

    def test_contains_validates_whole_list(self):
        # components contains user_id and password but has a non-vocabulary element
        assert out("CS-PW-03", {"signatures.components": ["user_id", "password", "retina"]}) == "invalid_input"
        # list not valid at all
        assert out("CS-PW-03", {"signatures.components": None}) == "invalid_input"

    def test_contains_validated_once_then_false(self):
        assert out("CS-PW-03", {"signatures.components": ["user_id"]}) == "not_applicable"

    def test_not_applicable_beats_missing_parameters(self):
        assert out("CS-PW-02", {"security.password_authentication": "external"}, params={}) == "not_applicable"

    @pytest.mark.parametrize("rid", ["CS-ES-01", "CS-ES-02", "CS-ES-03", "CS-ES-04", "CS-ES-05", "CS-ES-06",
                                     "CS-ES-07", "CS-ES-08", "CS-ES-09", "CS-ES-10"])
    def test_es_scope(self, rid):
        assert out(rid, {"system.electronic_signatures_used": False, "signatures": None, "users": None,
                         "roles": None}) == "not_applicable"
        assert out(rid, {"system.electronic_signatures_used": "yes"}) == "invalid_input"

    @pytest.mark.parametrize("rid", ["CS-ES-07", "CS-ES-08", "CS-ES-09"])
    def test_es_biometric(self, rid):
        assert out(rid, {"signatures.method": "biometric", "signatures.components": None}) == "not_applicable"

    def test_rc03(self):
        assert out("CS-RC-03", {"system.holds_batch_release_records": False,
                                "records_export.printout_shows_changes": None}) == "not_applicable"
        assert out("CS-RC-03", {"system.holds_batch_release_records": None}) == "invalid_input"

    @pytest.mark.parametrize("rid", ["CS-BR-01", "CS-BR-02"])
    def test_batch(self, rid):
        assert out(rid, {"system.used_for_batch_certification": False, "users": None}) == "not_applicable"
        assert out(rid, {"system.used_for_batch_certification": 0}) == "invalid_input"


# ==========================================================================
# Per requirement
# ==========================================================================

class TestValidationRequirements:
    @pytest.mark.parametrize("rid,path,good", [("CS-VA-01", "system.validation_status", "validated"),
                                               ("CS-VA-02", "system.infrastructure_qualified", True)])
    def test_va(self, rid, path, good):
        bad = "validation_in_progress" if rid == "CS-VA-01" else False
        r = run(rid, {path: bad})
        assert r == {"outcome": "non_compliant", "findings_mandatory": [path], "findings_recommendation": []}
        assert out(rid, {path: bad, "system.operational_since": "2026-12-18"}) == "not_applicable"
        assert out(rid, {path: bad, "system.operational_since": EVAL}) == "non_compliant"
        assert out("CS-VA-01", {"system.validation_status": "not_validated"}) == "non_compliant"


class TestData:
    def test_da02(self):
        ex = base_export()
        ex["record_types"][0]["manual_entry_accuracy_check"] = "none"
        assert evaluate("CS-DA-02", ex, EVAL, PARAMS)["findings_mandatory"] == ["batch_record"]
        ex["record_types"][0]["manual_entry_accuracy_check"] = "electronic"
        assert evaluate("CS-DA-02", ex, EVAL, PARAMS)["outcome"] == "compliant"
        ex["record_types"][0]["critical_manual_entry"] = False
        assert evaluate("CS-DA-02", ex, EVAL, PARAMS)["outcome"] == "not_applicable"  # only non-GMP one critical

    def test_da02_invalid_enum_in_non_gmp(self):
        ex = base_export()
        ex["record_types"][1]["manual_entry_accuracy_check"] = "visual"
        assert evaluate("CS-DA-02", ex, EVAL, PARAMS)["outcome"] == "invalid_input"


class TestBackup:
    def test_bk01(self):
        assert run("CS-BK-01", {"backup.scheduled": False, "backup.interval_hours": None})["findings_mandatory"] \
            == ["backup.scheduled"]
        assert run("CS-BK-01", {"backup.scheduled": False, "backup.interval_hours": 1})["findings_mandatory"] \
            == ["backup.scheduled"]
        assert out("CS-BK-01", {"backup.interval_hours": 24}) == "compliant"
        assert run("CS-BK-01", {"backup.interval_hours": 25})["findings_mandatory"] == ["backup.interval_hours"]

    def test_bk01_inserted_step_before_e3(self):
        assert out("CS-BK-01", {"backup.interval_hours": None}, params={}) == "invalid_input"
        assert out("CS-BK-01", {"backup.scheduled": False, "backup.interval_hours": None},
                   params={}) == "parameter_missing"


class TestIntervals:
    CASES = [
        ("CS-BK-02", "backup.last_successful_restore_test_date", "restore_test_interval_days"),
        ("CS-AT-09", "audit_trail.last_review_date", "audit_trail_review_interval_days"),
        ("CS-PR-01", "periodic_review.last_date", "periodic_review_interval_days"),
        ("CS-PW-10", "credential_review.last_date", "credential_review_interval_days"),
    ]

    @pytest.mark.parametrize("rid,path,param", CASES)
    def test_due_date_boundary(self, rid, path, param):
        p = dict(PARAMS, **{param: 10})
        r = run(rid, {path: "2026-12-07"}, params=p)
        assert r == {"outcome": "compliant", "findings_mandatory": [], "findings_recommendation": [],
                     "due_date": "2026-12-17"}
        r = run(rid, {path: "2026-12-06"}, params=p)
        assert r == {"outcome": "non_compliant", "findings_mandatory": [path], "findings_recommendation": [],
                     "due_date": "2026-12-16"}

    @pytest.mark.parametrize("rid,path,param", CASES)
    def test_base_operational_since_and_leap_year(self, rid, path, param):
        p = dict(PARAMS, **{param: 366})
        r = run(rid, {path: None, "system.operational_since": "2024-02-29"}, evaluation_date="2025-03-01", params=p)
        assert r["outcome"] == "compliant" and r["due_date"] == "2025-03-01"

    @pytest.mark.parametrize("rid,path,param", CASES)
    def test_last_before_operational_since_counts(self, rid, path, param):
        p = dict(PARAMS, **{param: 365})
        r = run(rid, {path: "2023-06-01", "system.operational_since": "2024-01-01"},
                evaluation_date="2024-05-31", params=p)
        assert r["outcome"] == "compliant" and r["due_date"] == "2024-05-31"
        r = run(rid, {path: "2023-06-01", "system.operational_since": "2024-01-01"},
                evaluation_date="2024-06-01", params=p)
        assert r["outcome"] == "non_compliant"

    @pytest.mark.parametrize("rid,path,param", CASES)
    def test_not_applicable_before_operational_since(self, rid, path, param):
        r = run(rid, {"system.operational_since": "2026-12-18", path: "2027-01-01"}, params={})
        assert r == {"outcome": "not_applicable", "findings_mandatory": [], "findings_recommendation": [],
                     "due_date": None}

    @pytest.mark.parametrize("rid,path,param", CASES)
    def test_future_last_date_invalid_before_e3(self, rid, path, param):
        r = run(rid, {path: "2026-12-18"}, params={})
        assert r["outcome"] == "invalid_input" and r["due_date"] is None
        assert out(rid, {path: EVAL}) == "compliant"

    @pytest.mark.parametrize("rid,path,param", CASES)
    def test_parameter_missing_due_null(self, rid, path, param):
        p = dict(PARAMS)
        del p[param]
        assert run(rid, params=p) == {"outcome": "parameter_missing", "findings_mandatory": [],
                                      "findings_recommendation": [], "due_date": None}

    @pytest.mark.parametrize("rid,path,param", CASES)
    def test_overflow(self, rid, path, param):
        p = dict(PARAMS, **{param: 36500})
        r = run(rid, {path: "9950-01-01", "system.operational_since": "9900-01-01"},
                evaluation_date="9960-01-01", params=p)
        assert r["outcome"] == "invalid_input" and r["due_date"] is None
        r = run(rid, {path: "9899-12-31", "system.operational_since": "9899-12-31"},
                evaluation_date="9900-01-01", params=dict(PARAMS, **{param: 36500}))
        assert r["outcome"] == "compliant" and r["due_date"] == "9999-12-07"

    @pytest.mark.parametrize("rid,path,param", CASES)
    def test_invalid_dates(self, rid, path, param):
        assert run(rid, {path: "2026-02-30"})["outcome"] == "invalid_input"
        assert run(rid, evaluation_date=None)["outcome"] == "invalid_input"


class TestCopies:
    @pytest.mark.parametrize("rid,path", [("CS-RC-01", "records_export.human_readable"),
                                          ("CS-RC-02", "records_export.electronic"),
                                          ("CS-RC-03", "records_export.printout_shows_changes")])
    def test_copies(self, rid, path):
        assert run(rid, {path: False})["findings_mandatory"] == [path]
        assert out(rid, {path: False}) == "non_compliant"


class TestAuditTrail:
    def test_at01(self):
        ex = base_export()
        ex["record_types"][0]["audit_trail_enabled"] = False
        assert evaluate("CS-AT-01", ex, EVAL, PARAMS)["findings_mandatory"] == ["batch_record"]
        ex["record_types"][0]["gmp_relevant"] = False
        assert evaluate("CS-AT-01", ex, EVAL, PARAMS)["outcome"] == "not_applicable"

    def test_at02(self):
        roles = base_export()["roles"] + [{"role_id": "unused_editor", "permissions": ["edit_audit_trail"]},
                                          {"role_id": "deleter", "permissions": ["delete_audit_trail"]}]
        r = run("CS-AT-02", {"roles": roles})
        assert r["outcome"] == "non_compliant" and r["findings_mandatory"] == ["deleter", "unused_editor"]

    def test_at03(self):
        ex = base_export()
        ex["roles"].append({"role_id": "timekeeper", "permissions": ["change_system_time"]})
        ex["users"][0]["roles"] = ["operator", "timekeeper"]          # GMP + change time -> finding
        ex["users"][2]["roles"] = ["admin", "timekeeper"]             # admin without GMP -> fine
        ex["users"][4]["roles"] = ["operator", "timekeeper"]          # disabled -> ignored
        ex["approved_access"][0]["roles"] = ["operator", "timekeeper"]
        r = evaluate("CS-AT-03", ex, EVAL, PARAMS)
        assert r == {"outcome": "recommendation_not_met", "findings_mandatory": [],
                     "findings_recommendation": ["alice"]}

    def test_at03_disable_audit_trail(self):
        ex = base_export()
        ex["roles"][1]["permissions"].append("disable_audit_trail")
        assert evaluate("CS-AT-03", ex, EVAL, PARAMS)["findings_recommendation"] == ["bob"]

    def test_at04(self):
        r = run("CS-AT-04", {"audit_trail.events": ["create", "sign", "login"]})
        assert r["outcome"] == "non_compliant" and r["findings_mandatory"] == ["confirm", "delete", "modify"]
        assert run("CS-AT-04", {"audit_trail.events": []})["findings_mandatory"] == \
            ["confirm", "create", "delete", "modify"]

    def test_at05(self):
        r = run("CS-AT-05", {"audit_trail.fields": ["user_id", "full_name", "date_time", "record_id", "action",
                                                    "new_value"]})
        assert r["findings_mandatory"] == ["old_value"]
        assert out("CS-AT-05", {"audit_trail.fields": ["user_id", "date_time", "record_id", "action",
                                                       "old_value", "new_value"]}) == "compliant"

    def test_at06(self):
        ex = base_export()
        ex["record_types"][0]["reason_for_change_required"] = False
        r = evaluate("CS-AT-06", ex, EVAL, PARAMS)
        assert r == {"outcome": "recommendation_not_met", "findings_mandatory": [],
                     "findings_recommendation": ["batch_record"]}
        ex["record_types"][0]["gmp_relevant"] = False
        assert evaluate("CS-AT-06", ex, EVAL, PARAMS)["outcome"] == "not_applicable"

    def test_at07(self):
        ex = base_export()
        ex["record_types"].append({"name": "log", "gmp_relevant": True, "retention_days": None})
        ex["record_types"].append({"name": "short", "gmp_relevant": True, "retention_days": 100})
        assert evaluate("CS-AT-07", ex, EVAL, PARAMS)["outcome"] == "compliant"  # indefinite audit trail
        ex["audit_trail"]["retention_days"] = 3650
        r = evaluate("CS-AT-07", ex, EVAL, PARAMS)
        assert r["outcome"] == "non_compliant" and r["findings_mandatory"] == ["log"]  # 3650 == 3650 ok
        ex["audit_trail"]["retention_days"] = 3649
        assert evaluate("CS-AT-07", ex, EVAL, PARAMS)["findings_mandatory"] == ["batch_record", "log"]

    def test_at07_not_applicable_before_compliant(self):
        ex = base_export()
        for r in ex["record_types"]:
            r["gmp_relevant"] = False
        assert evaluate("CS-AT-07", ex, EVAL, PARAMS)["outcome"] == "not_applicable"
        ex["audit_trail"]["retention_days"] = 0
        assert evaluate("CS-AT-07", ex, EVAL, PARAMS)["outcome"] == "invalid_input"

    def test_at08_mixed(self):
        hr, el = "audit_trail.export_human_readable", "audit_trail.export_electronic"
        assert run("CS-AT-08", {hr: False, el: False}) == {
            "outcome": "non_compliant", "findings_mandatory": [hr], "findings_recommendation": [el]}
        assert run("CS-AT-08", {hr: False}) == {
            "outcome": "non_compliant", "findings_mandatory": [hr], "findings_recommendation": []}
        assert run("CS-AT-08", {el: False}) == {
            "outcome": "recommendation_not_met", "findings_mandatory": [], "findings_recommendation": [el]}


class TestTime:
    def test_tm01(self):
        for v in ["client_clock", "user_entered"]:
            assert run("CS-TM-01", {"time.timestamp_source": v})["findings_mandatory"] == ["time.timestamp_source"]

    @pytest.mark.parametrize("rid,path", [("CS-TM-02", "time.timestamps_include_utc_offset"),
                                          ("CS-TM-03", "time.clock_synchronised")])
    def test_recommendations(self, rid, path):
        assert run(rid, {path: False}) == {"outcome": "recommendation_not_met", "findings_mandatory": [],
                                           "findings_recommendation": [path]}


class TestChangeControl:
    def test_cc01(self):
        log = [{"change_id": c, "change_control_ref": ref} for c, ref in [
            ("A", None), ("B", ""), ("C", " \t\r\n"), ("D", "CC-1"), ("E", "\u00a0"), ("F", "\x0b"), ("G", " x ")]]
        r = run("CS-CC-01", {"change_log": log})
        assert r["outcome"] == "non_compliant" and r["findings_mandatory"] == ["A", "B", "C"]

    def test_cc01_ref_type(self):
        assert out("CS-CC-01", {"change_log": [{"change_id": "A", "change_control_ref": 5}]}) == "invalid_input"
        assert out("CS-CC-01", {"change_log": [{"change_id": "A"}]}) == "non_compliant"  # missing = null


class TestAccess:
    def test_ac01(self):
        r = run("CS-AC-01", {"security.authentication_required": False, "security.anonymous_access_enabled": True})
        assert r["findings_mandatory"] == ["security.anonymous_access_enabled", "security.authentication_required"]

    def test_ac02(self):
        ex = base_export()
        ex["users"].append({"user_id": "erin", "status": "active", "roles": []})      # no approval, no roles
        ex["users"][0]["roles"] = ["operator", "viewer"]                               # extra role
        ex["approved_access"].append({"user_id": "ghost_user", "roles": ["admin"]})   # ignored
        ex["approved_access"].append({"user_id": "dave", "roles": []})                # disabled: ignored
        r = evaluate("CS-AC-02", ex, EVAL, PARAMS)
        assert r["outcome"] == "non_compliant" and r["findings_mandatory"] == ["alice", "erin"]

    def test_ac02_exact_user_id(self):
        ex = base_export()
        ex["approved_access"][0]["user_id"] = "Alice"
        assert evaluate("CS-AC-02", ex, EVAL, PARAMS)["findings_mandatory"] == ["alice"]

    def test_ac02_roles_permissions_not_validated(self):
        ex = base_export()
        ex["roles"][0]["permissions"] = ["not_a_permission"]
        assert evaluate("CS-AC-02", ex, EVAL, PARAMS)["outcome"] == "compliant"

    def test_ac03(self):
        ex = base_export()
        ex["users"][3]["roles"] = ["viewer", "operator"]
        ex["approved_access"][3]["roles"] = ["viewer", "operator"]
        assert evaluate("CS-AC-03", ex, EVAL, PARAMS)["findings_mandatory"] == ["kiosk"]
        ex["users"][3]["status"] = "disabled"
        assert evaluate("CS-AC-03", ex, EVAL, PARAMS)["outcome"] == "compliant"

    def test_ac04(self):
        ex = base_export()
        ex["users"][2]["roles"] = ["admin", "viewer"]
        assert evaluate("CS-AC-04", ex, EVAL, PARAMS)["outcome"] == "compliant"
        ex["users"][2]["roles"] = ["admin", "qp"]
        assert evaluate("CS-AC-04", ex, EVAL, PARAMS) == {
            "outcome": "recommendation_not_met", "findings_mandatory": [], "findings_recommendation": ["carol"]}

    def test_ac05(self):
        r = run("CS-AC-05", {"security.account_deletion_possible": True})
        assert r["findings_mandatory"] == ["account_deleted"]
        r = run("CS-AC-05", {"security.access_change_events_logged": ["password_reset"]})
        assert r["findings_mandatory"] == ["account_created", "account_disabled", "authorisation_changed"]

    def test_ac06(self):
        t, d = "security.session_inactivity_timeout_minutes", "security.timeout_user_can_disable"
        assert out("CS-AC-06", {t: 15}) == "compliant"
        assert run("CS-AC-06", {t: 16})["findings_recommendation"] == [t]
        assert run("CS-AC-06", {t: None, d: True}) == {
            "outcome": "recommendation_not_met", "findings_mandatory": [], "findings_recommendation": [t, d]}
        assert out("CS-AC-06", params={}) == "parameter_missing"


class TestPasswords:
    def test_pw01_case_insensitive_ascii(self):
        users = [{"user_id": u} for u in ["alice", "ALICE", "Alice", "bob", "ÉVE", "éve", "bob "]]
        r = run("CS-PW-01", {"users": users})
        assert r["outcome"] == "non_compliant"
        assert r["findings_mandatory"] == ["ALICE", "Alice", "alice"]

    def test_pw01_exact_duplicates_and_disabled(self):
        users = [{"user_id": "x", "status": "disabled"}, {"user_id": "x", "status": "active"}]
        assert run("CS-PW-01", {"users": users})["findings_mandatory"] == ["x"]

    def test_pw01_only_user_id_validated(self):
        assert out("CS-PW-01", {"users": [{"user_id": "a", "status": "bogus", "roles": None}]}) == "compliant"
        assert out("CS-PW-01", {"users": [{"user_id": ""}]}) == "invalid_input"
        assert out("CS-PW-01", {"users": []}) == "compliant"

    def test_pw02_expiry_within_max(self):
        assert out("CS-PW-02", {"security.password_max_age_days": 90, "credential_review.last_date": None,
                                "system.operational_since": "2000-01-01"}) == "compliant"

    def test_pw02_expiry_within_max_before_operational_since(self):
        assert out("CS-PW-02", {"system.operational_since": "2027-01-01", "credential_review.last_date": None}) \
            == "compliant"

    def test_pw02_never_expires_with_current_check(self):
        assert out("CS-PW-02", {"security.password_max_age_days": None}) == "compliant"

    def test_pw02_too_long_with_current_check(self):
        # D6a: a configured expiry longer than the maximum (10 years) with a timely credential check
        assert out("CS-PW-02", {"security.password_max_age_days": 3650}) == "compliant"

    def test_pw02_non_compliant(self):
        r = run("CS-PW-02", {"security.password_max_age_days": 91, "credential_review.last_date": "2026-06-19"})
        assert r == {"outcome": "non_compliant",
                     "findings_mandatory": ["credential_review.last_date", "security.password_max_age_days"],
                     "findings_recommendation": []}
        assert "due_date" not in r
        assert out("CS-PW-02", {"security.password_max_age_days": 91,
                                "credential_review.last_date": "2026-06-20"}) == "compliant"  # due == evaluation

    def test_pw02_base_operational_since(self):
        ch = {"security.password_max_age_days": None, "credential_review.last_date": None}
        assert out("CS-PW-02", dict(ch, **{"system.operational_since": "2026-06-20"})) == "compliant"
        assert out("CS-PW-02", dict(ch, **{"system.operational_since": "2026-06-19"})) == "non_compliant"
        assert out("CS-PW-02", dict(ch, **{"system.operational_since": "2026-12-18"})) == "not_applicable"
        assert out("CS-PW-02", dict(ch, **{"system.operational_since": EVAL})) == "compliant"  # equal: applicable

    def test_pw02_both_parameters_required(self):
        p = dict(PARAMS)
        del p["credential_review_interval_days"]
        assert out("CS-PW-02", params=p) == "parameter_missing"
        p = dict(PARAMS)
        del p["max_password_age_days"]
        assert out("CS-PW-02", {"security.password_max_age_days": None}, params=p) == "parameter_missing"

    def test_pw02_future_check_invalid_before_e3(self):
        assert out("CS-PW-02", {"credential_review.last_date": "2026-12-18"}, params={}) == "invalid_input"
        # even when the expiry alone would be compliant
        assert out("CS-PW-02", {"credential_review.last_date": "2026-12-18"}) == "invalid_input"

    def test_pw02_overflow(self):
        ch = {"security.password_max_age_days": None, "credential_review.last_date": "9990-01-01",
              "system.operational_since": "9980-01-01"}
        p = dict(PARAMS, credential_review_interval_days=36500)
        assert out("CS-PW-02", ch, evaluation_date="9990-01-02", params=p) == "invalid_input"
        ch["security.password_max_age_days"] = 30
        assert out("CS-PW-02", ch, evaluation_date="9990-01-02", params=p) == "compliant"  # step 3 before 5

    def test_pw03_pw04(self):
        assert out("CS-PW-03", {"security.password_min_length": 7}) == "non_compliant"
        assert run("CS-PW-04", {"security.password_character_classes_required": 2})["findings_mandatory"] == \
            ["security.password_character_classes_required"]

    def test_pw05(self):
        assert run("CS-PW-05", {"security.lockout_threshold": None})["findings_mandatory"] == \
            ["security.lockout_threshold"]
        assert out("CS-PW-05", {"security.lockout_threshold": 6}) == "non_compliant"
        assert out("CS-PW-05", {"security.lockout_threshold": 1}) == "compliant"

    @pytest.mark.parametrize("rid,path", [("CS-PW-06", "security.failed_logins_logged"),
                                          ("CS-PW-07", "security.alert_on_lockout")])
    def test_pw06_pw07(self, rid, path):
        assert run(rid, {path: False})["findings_mandatory"] == [path]


class TestSignatures:
    def test_es01_es03(self):
        assert run("CS-ES-01", {"signatures.display_fields": ["user_id", "date", "time", "meaning"]}) == {
            "outcome": "non_compliant", "findings_mandatory": ["printed_name"], "findings_recommendation": []}
        assert run("CS-ES-03", {"signatures.display_fields": []})["findings_mandatory"] == ["meaning"]

    def test_es02(self):
        assert run("CS-ES-02", {"signatures.display_fields": ["printed_name", "time_zone"]})["findings_mandatory"] \
            == ["date", "time"]
        assert run("CS-ES-02", {"signatures.display_fields": ["date"]})["findings_mandatory"] == ["time"]

    def test_es04_es05(self):
        r = run("CS-ES-04", {"signatures.shown_on_screen": False, "signatures.shown_on_printout": False})
        assert r["findings_mandatory"] == ["signatures.shown_on_printout", "signatures.shown_on_screen"]
        r = run("CS-ES-05", {"signatures.can_be_copied_or_transferred": True})
        assert r["findings_mandatory"] == ["signatures.can_be_copied_or_transferred"]

    def test_es06(self):
        ex = base_export()
        ex["users"][4]["person_ids"] = ["P6", "P7"]            # disabled, reassigned -> A
        ex["users"][0]["person_ids"] = ["P1", "P1"]            # duplicates ignored -> fine
        ex["roles"].append({"role_id": "signer", "permissions": ["sign"]})
        ex["users"].append({"user_id": "line", "person_ids": ["P8", "P9"], "shared": True, "status": "active",
                            "roles": ["signer"]})              # B
        ex["users"].append({"user_id": "old_line", "person_ids": ["P8"], "shared": True, "status": "disabled",
                            "roles": ["signer"]})              # disabled shared: not B
        r = evaluate("CS-ES-06", ex, EVAL, PARAMS)
        assert r["outcome"] == "non_compliant" and r["findings_mandatory"] == ["dave", "line"]

    def test_es07(self):
        assert run("CS-ES-07", {"signatures.components": ["password", "password"]})["findings_mandatory"] == \
            ["signatures.components"]
        assert out("CS-ES-07", {"signatures.components": ["user_id", "biometric"]}) == "compliant"

    def test_es08(self):
        ch = {"signatures.first_signing_components": ["password"]}
        assert run("CS-ES-08", ch)["findings_mandatory"] == ["signatures.first_signing_components"]
        ch = {"signatures.first_signing_components": [], "signatures.non_continuous_signing_components": []}
        assert run("CS-ES-08", ch)["findings_mandatory"] == ["signatures.first_signing_components",
                                                            "signatures.non_continuous_signing_components"]
        assert out("CS-ES-08", {"signatures.components": [], "signatures.first_signing_components": [],
                                "signatures.non_continuous_signing_components": []}) == "compliant"

    def test_es08_subset_invalid(self):
        assert out("CS-ES-08", {"signatures.first_signing_components": ["user_id", "password", "token"]}) \
            == "invalid_input"
        assert out("CS-ES-08", {"signatures.non_continuous_signing_components": ["pin"]}) == "invalid_input"

    def test_es09(self):
        assert out("CS-ES-09", {"signatures.components": ["user_id", "token"],
                                "signatures.subsequent_signing_components": ["token"]}) == "non_compliant"
        assert run("CS-ES-09", {"signatures.subsequent_signing_components": []})["findings_mandatory"] == \
            ["signatures.subsequent_signing_components"]
        assert out("CS-ES-09", {"signatures.components": ["user_id", "biometric"],
                                "signatures.subsequent_signing_components": ["biometric"]}) == "compliant"
        assert out("CS-ES-09", {"signatures.subsequent_signing_components": ["pin"]}) == "invalid_input"

    def test_es10(self):
        roles = base_export()["roles"] + [{"role_id": "proxy", "permissions": ["sign_on_behalf"]}]
        r = run("CS-ES-10", {"roles": roles, "security.passwords_retrievable": True})
        assert r["findings_mandatory"] == ["proxy", "security.passwords_retrievable"]


class TestBatchRelease:
    def test_br01(self):
        ex = base_export()
        ex["users"][1]["qualified_person"] = False
        assert evaluate("CS-BR-01", ex, EVAL, PARAMS)["findings_mandatory"] == ["bob"]
        ex["users"][1]["status"] = "disabled"
        assert evaluate("CS-BR-01", ex, EVAL, PARAMS)["outcome"] == "compliant"

    def test_br02(self):
        assert run("CS-BR-02", {"signatures.batch_release_requires_signature": False})["findings_mandatory"] == \
            ["signatures.batch_release_requires_signature"]
        assert out("CS-BR-02", {"system.electronic_signatures_used": False}) == "invalid_input"
        assert out("CS-BR-02", {"system.electronic_signatures_used": False,
                                "signatures.batch_release_requires_signature": False}) == "non_compliant"
        assert out("CS-BR-02", {"system.electronic_signatures_used": None}) == "invalid_input"


# --------------------------------------------------------------------------
# Prose next to the code: generated docstrings
# --------------------------------------------------------------------------
import ast  # noqa: E402

import gen_annex11_docs  # noqa: E402

A11_EXTRACT = gen_annex11_docs.load_extract()
A11_SOURCE = gen_annex11_docs.MODULE_PATH.read_text(encoding="utf-8")
A11_RULE_FUNCTIONS = gen_annex11_docs.rule_function_ids(A11_SOURCE)
A11_EXECUTABLE = {r["id"]: r for r in EXECUTABLE}

# Functions that implement no requirement of their own: they carry no requirement docstring.
A11_HELPERS = {
    "_load_register", "_enum_values", "_param_range", "_t_bool", "_t_enum", "_t_int", "_t_date", "_is_int",
    "_parse_date", "_check_value", "_lookup",
    "Spec.__init__", "Spec.input_names", "Spec.list_fields",
    "_Ctx.__init__", "_Ctx._validate", "_Ctx._validate_object_list", "_Ctx._check_role_references",
    "_Ctx.e1", "_Ctx.e2", "_Ctx.e3", "_Ctx.e1_e2", "_Ctx.e1_e3", "_Ctx.__getitem__",
    "_result", "_from_findings", "_add_days", "_effective_permissions", "_active",
    "_register", "_register.<locals>.deco", "_single_value", "_interval", "evaluate",
}


def _function_docstrings(source: str) -> dict:
    """Qualified name -> docstring of every function in the source (module level, methods, nested)."""
    out = {}

    def visit(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out[prefix + child.name] = ast.get_docstring(child, clean=False)
                visit(child, prefix + child.name + ".<locals>.")
            elif isinstance(child, ast.ClassDef):
                visit(child, prefix + child.name + ".")
            else:
                visit(child, prefix)

    visit(ast.parse(source), "")
    return out


def _norm(text):
    return " ".join(str(text).split())


class TestGeneratedDocstrings:
    def test_docstrings_are_generated_and_current(self):
        """Fails when a rule docstring is missing or differs from the output of gen_annex11_docs.py."""
        assert gen_annex11_docs.render(A11_SOURCE, REG, A11_EXTRACT) == A11_SOURCE, \
            "run: python reference/gen_annex11_docs.py"

    def test_generator_reads_the_same_register(self):
        assert gen_annex11_docs.load_register() == REG

    def test_every_function_is_a_rule_function_or_a_listed_helper(self):
        names = set(_function_docstrings(A11_SOURCE))
        assert not (set(A11_RULE_FUNCTIONS) & A11_HELPERS)
        assert names == set(A11_RULE_FUNCTIONS) | A11_HELPERS

    def test_static_parse_matches_runtime_registration(self):
        static = sorted((rid, fn) for fn, ids in A11_RULE_FUNCTIONS.items() for rid in ids)
        runtime = sorted((rid, fn.__name__) for rid, fn in annex11.RULES.items())
        assert static == runtime
        assert sorted(rid for rid, _ in static) == sorted(A11_EXECUTABLE)

    def test_rule_functions_have_a_requirement_docstring(self):
        docs = _function_docstrings(A11_SOURCE)
        for fn, ids in A11_RULE_FUNCTIONS.items():
            doc = docs[fn]
            assert doc, (fn, "no docstring")
            assert doc.startswith(ids[0] + ":"), fn
            for rid in ids:
                assert f"{rid}: {A11_EXECUTABLE[rid]['title']}" in doc, (fn, rid)

    def test_helpers_have_no_requirement_docstring(self):
        docs = _function_docstrings(A11_SOURCE)
        for fn in A11_HELPERS:
            assert not gen_annex11_docs.REQ_ID_RE.match(docs[fn] or ""), fn

    @pytest.mark.parametrize("rid", sorted(A11_EXECUTABLE))
    def test_docstring_carries_prose_and_decisions(self, rid):
        req = A11_EXECUTABLE[rid]
        doc = _norm(annex11.RULES[rid].__doc__)
        conv = REG["conventions"]
        assert f"{rid}: {_norm(req['title'])}" in doc
        assert f"Severity: {req['severity']}" in doc
        for pid in gen_annex11_docs.paragraph_ids(req):
            assert pid in A11_EXTRACT, (rid, pid, "paragraph not in extract")
            content, strength, verification = A11_EXTRACT[pid]
            assert _norm(content) in doc, (rid, pid, "extract text")
            assert f"{pid} [strength: {strength}; {verification}]" in doc, (rid, pid, "strength and verification")
        for line in str(req["rule"]).splitlines():
            assert _norm(line) in doc, (rid, "rule line", line)
        for did in req.get("gate_decisions") or []:
            assert f"{did} [gate decision" in doc, (rid, did)
            if conv["decisions"][did].get("status") != "open":
                assert _norm(conv["decisions"][did]["chosen"]) in doc, (rid, did, "chosen option")
        for ic in gen_annex11_docs.interpretation_ids(req):
            assert f"{ic} [interpretation]: {_norm(conv['interpretations'][ic])}" in doc, (rid, ic)
        if req.get("interpretation"):
            assert f"{rid} [interpretation]: {_norm(req['interpretation'])}" in doc
        for name in req.get("parameters") or {}:
            assert f"{name} [company parameter]" in doc, (rid, name)
        if req.get("applies_if"):
            assert f"Applies if: {_norm(req['applies_if'])}" in doc

    def test_generator_detects_missing_paragraph_text_and_missing_docstring(self):
        """In-memory mutations: the generator output must differ from a mutated module."""
        content = A11_EXTRACT["A11 P2"][0]
        first_line = gen_annex11_docs._wrap(content, "")[0]
        mutated = A11_SOURCE.replace(first_line, "", 1)
        assert mutated != A11_SOURCE
        assert gen_annex11_docs.render(mutated, REG, A11_EXTRACT) != mutated
        doc = '    """' + _function_docstrings(A11_SOURCE)["application_validated"] + '"""\n'
        assert doc in A11_SOURCE
        stripped = A11_SOURCE.replace(doc, "", 1)
        assert gen_annex11_docs.render(stripped, REG, A11_EXTRACT) == A11_SOURCE
