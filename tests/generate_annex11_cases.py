"""Branch 2, node N4: generates tests/annex11_cases.yaml.

Specification: register/annex11_part11.yaml v0.2.3 only (plus docs/glossary.md for names). The base of every case is
the N3 fixture tests/fixtures/annex11/compliant_system.yaml (compliant for every executable requirement, read by hand
from the register); a case changes it with an RFC 6902 patch. See tests/annex11_case_inputs.py for the case format.

Every expected outcome, finding list and due date below is written by hand from the register's rule steps. Nothing is
computed by running an implementation; the generator only asserts the FORM of what is written (findings sorted and
unique, due_date given exactly when the register defines one). Literal due dates were worked out by hand as
"base + N calendar days" and cross-checked with a calendar.

Each case carries `covers`: the rule steps and validation paths it reaches. checks/check_annex11_cases.py derives the
required set from the register and fails if anything is not covered.

Usage: python tests/generate_annex11_cases.py [--out FILE]
"""
from __future__ import annotations

import argparse
import copy
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from annex11_case_inputs import BASE_REF, load_fixture  # noqa: E402

REG = yaml.safe_load((ROOT / "register/annex11_part11.yaml").read_text(encoding="utf-8"))
REQS = {r["id"]: r for r in REG["requirements"]}
INTERVAL = set(REG["conventions"]["forms"]["interval"]["requirements"])
FX = load_fixture()
EVAL = FX["evaluation_date"]                 # 2026-06-30
PARAMS = FX["company_parameters"]            # fictitious values of the fixture

C, NC, RNM, NA, PM, INV = ("compliant", "non_compliant", "recommendation_not_met", "not_applicable",
                           "parameter_missing", "invalid_input")
OMIT = object()    # evaluation_date not supplied
UNSET = object()

cases: list[dict] = []


# ------------------------------------------------------------------ patch helpers


def ptr(path: str) -> str:
    """'security.lockout_threshold' -> '/security/lockout_threshold'; JSON pointers are passed through."""
    return path if path.startswith("/") else "/" + path.replace(".", "/")


def rep(path, value):
    return {"op": "replace", "path": ptr(path), "value": value}


def rm(path):
    return {"op": "remove", "path": ptr(path)}


def add(path, value):
    return {"op": "add", "path": ptr(path), "value": value}


def test(path, value):
    return {"op": "test", "path": ptr(path), "value": value}


RT = {"batch_record": 0, "equipment_log": 1, "training_material": 2}
ROLE = {"operator": 0, "qa_reviewer": 1, "qp": 2, "it_admin": 3, "viewer": 4}
USER = {"op.anna": 0, "qa.reviewer": 1, "qp.marc": 2, "it.admin": 3, "lab.viewer": 4, "op.former": 5}
APPR = {"op.anna": 0, "qa.reviewer": 1, "qp.marc": 2, "it.admin": 3, "lab.viewer": 4}
CHG = {"CHG-001": 0, "CHG-002": 1}


def _el(listname, keyfield, index, key, field, value, remove=False):
    p = f"/{listname}/{index}"
    ops = [test(f"{p}/{keyfield}", key)]
    ops.append(rm(f"{p}/{field}") if remove else rep(f"{p}/{field}", value))
    return ops


def rt(name, field, value=None, remove=False):
    return _el("record_types", "name", RT[name], name, field, value, remove)


def role(name, field, value=None, remove=False):
    return _el("roles", "role_id", ROLE[name], name, field, value, remove)


def role_add_perm(name, perm):
    return [test(f"/roles/{ROLE[name]}/role_id", name), add(f"/roles/{ROLE[name]}/permissions/-", perm)]


def user(name, field, value=None, remove=False):
    return _el("users", "user_id", USER[name], name, field, value, remove)


def appr(name, field, value=None, remove=False):
    return _el("approved_access", "user_id", APPR[name], name, field, value, remove)


def chg(cid, field, value=None, remove=False):
    return _el("change_log", "change_id", CHG[cid], cid, field, value, remove)


def new_user(uid, roles=(), status="active", shared=False, person_ids=("P099",), qp=False):
    return add("/users/-", {"user_id": uid, "person_ids": list(person_ids), "shared": shared, "status": status,
                            "roles": list(roles), "qualified_person": qp})


# ------------------------------------------------------------------ case builder


def case(req, desc, *, outcome, patch=(), fm=(), fr=(), due=UNSET, covers=(), eval_date=EVAL,
         params=None, pset=None, pdrop=()):
    r = REQS[req]
    assert r["executable"], req
    fm, fr = list(fm), list(fr)
    for lst in (fm, fr):
        assert lst == sorted(set(lst)), f"{req} {desc}: findings not sorted/unique: {lst}"
    cp = copy.deepcopy(PARAMS if params is None else params)
    if pset:
        cp.update(pset)
    for k in pdrop:
        cp.pop(k, None)
    inputs = {"export": {"base": BASE_REF, "patch": [copy.deepcopy(op) for op in patch]}}
    if eval_date is not OMIT:
        inputs["evaluation_date"] = eval_date
    inputs["company_parameters"] = cp
    expected = {"outcome": outcome, "findings_mandatory": fm, "findings_recommendation": fr}
    if req in INTERVAL:
        if due is UNSET:
            assert outcome not in (C, NC), f"{req} {desc}: due_date must be written for {outcome}"
            due = None
        expected["due_date"] = due
    else:
        assert due is UNSET, f"{req}: register defines no due_date"
    n = sum(1 for c in cases if c["requirement"] == req) + 1
    cases.append({"id": f"{req}-{n:03d}", "requirement": req, "decision": r["decision"], "description": desc,
                  "covers": sorted(set(covers)), "inputs": inputs, "expected": expected})


def inv(req, desc, patch, covers, **kw):
    case(req, desc, outcome=INV, patch=patch, covers=["step:1", *covers], **kw)


# --- generic invalid-value families (each expected outcome is invalid_input by V2/V3/V5) -------------------------


def bool_invalid(req, path, step="step:1"):
    for p, d in [([rm(path)], "missing (null)"), ([rep(path, None)], "null"), ([rep(path, "true")], "string 'true'"),
                 ([rep(path, 1)], "integer 1")]:
        case(req, f"{path} {d}: not a boolean (V2/V3)", outcome=INV, patch=p, covers=[step, f"invalid:{path}"])


def enum_invalid(req, path, wrong_case, step="step:1"):
    for p, d in [([rep(path, wrong_case)], f"'{wrong_case}' (enum is case-sensitive)"),
                 ([rep(path, "unknown_value")], "value outside the enum"), ([rm(path)], "missing (null)")]:
        case(req, f"{path} {d} (V2/V3)", outcome=INV, patch=p, covers=[step, f"invalid:{path}"])


def vocab_list_invalid(req, path, good, step="step:1"):
    for p, d in [([rep(path, None)], "null list (V3)"), ([rm(path)], "missing list (V3)"),
                 ([rep(path, [*good, "not_in_vocabulary"])], "element outside the vocabulary (V5)"),
                 ([rep(path, [*good, 7])], "element is not a string (V2)"),
                 ([rep(path, [*good, None])], "element is null (V2)")]:
        case(req, f"{path}: {d}", outcome=INV, patch=p, covers=[step, f"invalid:{path}"])


def date_invalid(req, path, nullable, step="step:1"):
    fam = [("2026-02-30", "not a calendar date"), ("2026-13-01", "month 13"), ("2026-6-1", "not YYYY-MM-DD"),
           (20260101, "integer, not a string"), ("0000-12-31", "year 0000 outside value_ranges.date"),
           ("", "empty string")]
    for v, d in fam:
        case(req, f"{path} {v!r}: {d} (V2)", outcome=INV, patch=[rep(path, v)], covers=[step, f"invalid:{path}"])
    if not nullable:
        case(req, f"{path} null: not allowed (V3)", outcome=INV, patch=[rep(path, None)],
             covers=[step, f"invalid:{path}"])
        case(req, f"{path} missing = null: not allowed (V3)", outcome=INV, patch=[rm(path)],
             covers=[step, f"invalid:{path}"])


def eval_invalid(req, step="step:1"):
    for v, d in [("2026-06-31", "not a calendar date"), ("2026/06/30", "not YYYY-MM-DD"), (20260630, "integer"),
                 ("10000-01-01", "beyond 9999-12-31 / not YYYY-MM-DD"), (None, "null")]:
        case(req, f"evaluation_date {v!r}: {d} (V2/V3)", outcome=INV, eval_date=v,
             covers=[step, "invalid:evaluation_date"])
    case(req, "evaluation_date not supplied with the run (V3)", outcome=INV, eval_date=OMIT,
         covers=[step, "invalid:evaluation_date"])
    case(req, "Export contains a key evaluation_date but the run input is absent: the export does not supply it "
              "(conventions.evaluation_call)", outcome=INV, eval_date=OMIT, patch=[add("/evaluation_date", EVAL)],
         covers=[step, "invalid:evaluation_date", "call:export_evaluation_date_ignored"])


def param_cases(req, p, lo, hi, *, at_min, at_max, e3_step="step:1"):
    """Parameter validation (V8, E3). at_min / at_max: (patch, outcome, extra) for a valid value at the range ends.
    e3_step: the rule step that contains E3."""
    case(req, f"{p} absent: parameter_missing (V8, E3)", outcome=PM, pdrop=[p], covers=[e3_step, f"param:{p}:missing"])
    for v, tag, d in [(lo - 1, "below_min", f"{lo - 1}, below the range {lo}..{hi}"),
                      (hi + 1, "above_max", f"{hi + 1}, above the range {lo}..{hi}"),
                      (float(PARAMS[p]), "wrong_type", f"{float(PARAMS[p])} (float, not an integer)"),
                      (str(PARAMS[p]), "wrong_type", f"'{PARAMS[p]}' (string)"),
                      (True, "wrong_type", "true (boolean)")]:
        case(req, f"{p} = {d}: invalid_input (V8)", outcome=INV, pset={p: v}, covers=[e3_step, f"param:{p}:{tag}"])
    patch, outcome, extra = at_min
    case(req, f"{p} = {lo}: lowest value of the range is valid", outcome=outcome, patch=patch, pset={p: lo},
         covers=[f"param:{p}:min"], **extra)
    patch, outcome, extra = at_max
    case(req, f"{p} = {hi}: highest value of the range is valid", outcome=outcome, patch=patch, pset={p: hi},
         covers=[f"param:{p}:max"], **extra)
    case(req, "Export contains a key company_parameters but the parameters are not supplied with the run: "
              "parameter_missing (conventions.evaluation_call)", outcome=PM, params={},
         patch=[add("/company_parameters", copy.deepcopy(PARAMS))],
         covers=[f"param:{p}:missing", "call:export_company_parameters_ignored"])



V1_CANDIDATES = [("security.password_min_length", "x"), ("time.timestamp_source", "bogus"),
                 ("backup.interval_hours", "x")]


def v1_case(req):
    r = REQS[req]
    listed = set(r.get("inputs", {}))
    for path, bad in V1_CANDIDATES:
        if path not in listed:
            case(req, f"Unlisted input {path} is malformed ({bad!r}); ignored (V1): outcome as for the compliant system",
                 outcome=C, patch=[rep(path, bad)],
                 covers=["v1:unlisted_ignored"], **({"due": BASELINE_DUE[req]} if req in INTERVAL else {}))
            return
    raise AssertionError(req)


BASELINE_DUE = {"CS-AT-09": "2026-07-30", "CS-BK-02": "2027-03-01", "CS-PR-01": "2027-11-01",
                "CS-PW-10": "2026-09-28"}


# ------------------------------------------------------------------ applies_if helpers


ESIG = "system.electronic_signatures_used"
METHOD = "signatures.method"
COMP = "signatures.components"
PWAUTH = "security.password_authentication"

COND_FALSE = {
    ESIG: ([rep(ESIG, False)], "electronic signatures not used"),
    METHOD: ([rep(METHOD, "biometric")], "signature method biometric"),
    "comp_user_id": ([rep(COMP, ["password", "token"])], "signature components without user_id"),
    "comp_password": ([rep(COMP, ["user_id", "pin"])], "signature components without password"),
    PWAUTH: ([rep(PWAUTH, "external")], "passwords delegated to an external identity provider (IC-10)"),
    "system.holds_batch_release_records": ([rep("system.holds_batch_release_records", False)],
                                           "system holds no batch release records"),
    "system.used_for_batch_certification": ([rep("system.used_for_batch_certification", False)],
                                            "system not used for batch certification"),
}

COND_INVALID = {
    ESIG: [([rm(ESIG)], "missing (null)"), ([rep(ESIG, None)], "null"), ([rep(ESIG, "true")], "string 'true'"),
           ([rep(ESIG, 1)], "integer 1")],
    METHOD: [([rep(METHOD, "Non_biometric")], "'Non_biometric' (case-sensitive enum)"), ([rep(METHOD, None)], "null"),
             ([rep(METHOD, "fingerprint")], "value outside the enum")],
    COMP: [([rep(COMP, None)], "null list"), ([rm(COMP)], "missing list"),
           ([rep(COMP, ["user_id", "password", "fingerprint"])],
            "contains user_id and password plus an element outside the vocabulary"),
           ([rep(COMP, ["user_id", "password", 1])], "contains an element that is not a string"),
           ([rep(COMP, ["user_id", "password", None])], "contains a null element"),
           ([rep(COMP, ["User_id", "password"])], "'User_id' is not in the vocabulary (exact comparison)")],
    PWAUTH: [([rep(PWAUTH, "LOCAL")], "'LOCAL' (case-sensitive enum)"), ([rep(PWAUTH, None)], "null"),
             ([rep(PWAUTH, "ldap")], "value outside the enum")],
    "system.holds_batch_release_records": [([rm("system.holds_batch_release_records")], "missing (null)"),
                                           ([rep("system.holds_batch_release_records", "true")], "string 'true'")],
    "system.used_for_batch_certification": [([rm("system.used_for_batch_certification")], "missing (null)"),
                                            ([rep("system.used_for_batch_certification", "true")], "string 'true'"),
                                            ([rep("system.used_for_batch_certification", 0)], "integer 0")],
}

PW_SCOPE = [ESIG, METHOD, "comp_user_id", "comp_password", PWAUTH]
ES_METHOD_SCOPE = [ESIG, METHOD]


def cond_path(c):
    return COMP if c.startswith("comp_") else c


def scope_cases(req, conds, e2_bad, *, has_params=False):
    """E1 for every applies_if condition (outcomes not_applicable / invalid_input per E1)."""
    for i, c in enumerate(conds, 1):
        p, d = COND_FALSE[c]
        case(req, f"applies_if condition {i} false: {d} -> not_applicable (E1)", outcome=NA, patch=p,
             covers=["step:1", f"na:cond{i}"], **_nodue(req))
    seen = set()
    for c in conds:
        path = cond_path(c)
        if path in seen:
            continue
        seen.add(path)
        for p, d in COND_INVALID[path]:
            case(req, f"applies_if input {path} {d}: invalid_input (E1 validates with V1-V7)", outcome=INV, patch=p,
                 covers=["step:1", f"invalid:{path}"])
    p1, d1 = COND_FALSE[conds[0]]
    e2p, e2d = e2_bad
    case(req, f"{d1} and {e2d}: not_applicable; no other input is validated when not_applicable (E1)", outcome=NA,
         patch=[*p1, *e2p], covers=["step:1", "na:cond1", "e1:na_skips_e2"], **_nodue(req))
    if has_params:
        case(req, f"{d1} and no company parameters supplied: not_applicable (E1 before E3)", outcome=NA, patch=p1,
             params={}, covers=["step:1", "na:cond1", "e1:na_before_e3"], **_nodue(req))
    if len(conds) >= 2:
        later = cond_path(conds[1])
        bad_later = COND_INVALID[later][0]
        case(req, f"{d1} and later condition input {later} {bad_later[1]}: not_applicable; a later condition's input "
                  "is not validated when an earlier condition is false (E1)", outcome=NA, patch=[*p1, *bad_later[0]],
             covers=["step:1", "na:cond1", "e1:later_not_validated"], **_nodue(req))
        bad_first = COND_INVALID[cond_path(conds[0])][1]
        p2, d2 = COND_FALSE[conds[1]]
        case(req, f"Condition 1 input {cond_path(conds[0])} {bad_first[1]} and {d2}: invalid_input; conditions are "
                  "taken left to right (E1)", outcome=INV, patch=[*bad_first[0], *p2],
             covers=["step:1", f"invalid:{cond_path(conds[0])}", "e1:earlier_invalid_first"])
    if len(conds) == 5:
        for k, d in [(2, "signature components without user_id"), (3, "signature components without password")]:
            pk, _ = COND_FALSE[conds[k]]
            case(req, f"{d} and security.password_authentication 'LOCAL': not_applicable (E1, condition 5 input "
                      "not validated)", outcome=NA, patch=[*pk, rep(PWAUTH, "LOCAL")],
                 covers=["step:1", f"na:cond{k + 1}", "e1:later_not_validated"], **_nodue(req))
        case(req, "Signature method biometric with components [user_id, password]: not_applicable (condition 2)",
             outcome=NA, patch=[rep(METHOD, "biometric")], covers=["step:1", "na:cond2"], **_nodue(req))
        case(req, "Components with duplicates [user_id, user_id, password, biometric] contain user_id and password: "
                  "in scope (V5 sets); outcome as for the compliant system", outcome=C,
             patch=[rep(COMP, ["user_id", "user_id", "password", "biometric"])], covers=["extra:components_set"],
             **({"due": BASELINE_DUE[req]} if req in INTERVAL else {}))


def _nodue(req):
    return {}


# ====================================================================== requirements
# Baseline (compliant_system.yaml, evaluation_date 2026-06-30, fixture parameters) is compliant for every requirement.

# ---------------------------------------------------------------- CS-VA-01
R = "CS-VA-01"
case(R, "Compliant system: validation_status validated", outcome=C, covers=["step:3"])
case(R, "validation_in_progress during GMP use", outcome=NC, fm=["system.validation_status"],
     patch=[rep("system.validation_status", "validation_in_progress")], covers=["step:4"])
case(R, "not_validated during GMP use", outcome=NC, fm=["system.validation_status"],
     patch=[rep("system.validation_status", "not_validated")], covers=["step:4"])
case(R, "operational_since 2026-07-01 after evaluation_date: not yet in GMP use", outcome=NA,
     patch=[rep("system.operational_since", "2026-07-01")], covers=["step:2"])
case(R, "operational_since after evaluation_date with not_validated: not_applicable (step 2 before step 4)", outcome=NA,
     patch=[rep("system.operational_since", "2026-07-01"), rep("system.validation_status", "not_validated")],
     covers=["step:2"])
case(R, "operational_since equal to evaluation_date: in GMP use, validated -> compliant", outcome=C,
     patch=[rep("system.operational_since", EVAL)], covers=["step:3"])
case(R, "operational_since equal to evaluation_date, not_validated -> non_compliant", outcome=NC,
     fm=["system.validation_status"], patch=[rep("system.operational_since", EVAL),
                                             rep("system.validation_status", "not_validated")], covers=["step:4"])
case(R, "operational_since 0001-01-01 (lowest valid date)", outcome=C, patch=[rep("system.operational_since", "0001-01-01")],
     covers=["step:3"])
enum_invalid(R, "system.validation_status", "Validated")
date_invalid(R, "system.operational_since", nullable=False)
eval_invalid(R)
inv(R, "validation_status invalid and operational_since after evaluation_date: invalid_input (E2 before step 2)",
    [rep("system.validation_status", "Validated"), rep("system.operational_since", "2026-07-01")],
    ["invalid:system.validation_status"])
case(R, "No company parameters supplied: none are needed (V8 applies only to listed parameters)", outcome=C, params={},
     covers=["step:3", "call:params_absent_not_needed"])
case(R, "Unlisted parameter periodic_review_interval_days absent and restore_test_interval_days 'x': not read",
     outcome=C, pdrop=["periodic_review_interval_days"], pset={"restore_test_interval_days": "x"},
     covers=["step:3", "v1:unlisted_ignored"])
v1_case(R)

# ---------------------------------------------------------------- CS-VA-02
R = "CS-VA-02"
case(R, "Compliant system: infrastructure qualified", outcome=C, covers=["step:3"])
case(R, "Infrastructure not qualified", outcome=NC, fm=["system.infrastructure_qualified"],
     patch=[rep("system.infrastructure_qualified", False)], covers=["step:4"])
case(R, "Not qualified but operational_since after evaluation_date: not_applicable", outcome=NA,
     patch=[rep("system.infrastructure_qualified", False), rep("system.operational_since", "2026-07-01")],
     covers=["step:2"])
case(R, "operational_since equal to evaluation_date, not qualified -> non_compliant", outcome=NC,
     fm=["system.infrastructure_qualified"],
     patch=[rep("system.infrastructure_qualified", False), rep("system.operational_since", EVAL)], covers=["step:4"])
bool_invalid(R, "system.infrastructure_qualified")
date_invalid(R, "system.operational_since", nullable=False)
eval_invalid(R)
inv(R, "infrastructure_qualified null and operational_since after evaluation_date: invalid_input (E2 before step 2)",
    [rep("system.infrastructure_qualified", None), rep("system.operational_since", "2026-07-01")],
    ["invalid:system.infrastructure_qualified"])
v1_case(R)

# ---------------------------------------------------------------- CS-DA-02
R = "CS-DA-02"
case(R, "Compliant system: batch_record (critical) checked by a second person; equipment_log not critical; "
        "training_material (critical, none) not GMP-relevant and ignored (IC-04)", outcome=C,
     covers=["step:2", "step:4", "step:5"])
case(R, "batch_record critical manual entry without accuracy check", outcome=NC, fm=["batch_record"],
     patch=rt("batch_record", "manual_entry_accuracy_check", "none"), covers=["step:2", "step:4", "step:5"])
case(R, "batch_record checked electronically: compliant", outcome=C,
     patch=rt("batch_record", "manual_entry_accuracy_check", "electronic"), covers=["step:4", "step:5"])
case(R, "Two GMP-relevant critical record types without check: both named, sorted", outcome=NC,
     fm=["batch_record", "equipment_log"],
     patch=[*rt("batch_record", "manual_entry_accuracy_check", "none"), *rt("equipment_log", "critical_manual_entry", True)],
     covers=["step:4", "step:5"])
case(R, "equipment_log becomes critical with second_person check: compliant", outcome=C,
     patch=[*rt("equipment_log", "critical_manual_entry", True),
            *rt("equipment_log", "manual_entry_accuracy_check", "second_person")], covers=["step:4", "step:5"])
case(R, "No GMP-relevant record type has critical manual entry: C empty -> not_applicable", outcome=NA,
     patch=rt("batch_record", "critical_manual_entry", False), covers=["step:2", "step:3"])
case(R, "No record type is GMP-relevant: not_applicable (training_material critical/none still ignored)", outcome=NA,
     patch=[*rt("batch_record", "gmp_relevant", False), *rt("equipment_log", "gmp_relevant", False)],
     covers=["step:3"])
case(R, "Record type names differ only by case are distinct (V6 exact): 'Batch_record' critical without check "
        "is a second finding, sorted by code point", outcome=NC, fm=["Batch_record", "batch_record"],
     patch=[*rt("batch_record", "manual_entry_accuracy_check", "none"),
            add("/record_types/-", {"name": "Batch_record", "gmp_relevant": True, "audit_trail_enabled": True,
                                    "reason_for_change_required": True, "retention_days": 10,
                                    "critical_manual_entry": True, "manual_entry_accuracy_check": "none"})],
     covers=["step:4", "step:5"])
inv(R, "record_types empty: invalid_input (V4)", [rep("record_types", [])], ["invalid:record_types", "v4:record_types"])
inv(R, "record_types null (V3)", [rep("record_types", None)], ["invalid:record_types"])
inv(R, "record_types missing (V3)", [rm("record_types")], ["invalid:record_types"])
inv(R, "record_types element is a string, not an object (V2)", [add("/record_types/-", "batch_record")],
    ["invalid:record_types"])
inv(R, "record_types element null (V2)", [add("/record_types/-", None)], ["invalid:record_types"])
inv(R, "record_types[].name missing", rt("batch_record", "name", remove=True), ["invalid:record_types[].name"])
inv(R, "record_types[].name empty string", rt("batch_record", "name", ""), ["invalid:record_types[].name"])
inv(R, "record_types[].name integer", rt("batch_record", "name", 5), ["invalid:record_types[].name"])
inv(R, "Duplicate record type name batch_record (V6)",
    [add("/record_types/-", copy.deepcopy(FX["record_types"][0]))], ["invalid:record_types[].name", "v6:record_types"])
inv(R, "record_types[].gmp_relevant 'yes'", rt("batch_record", "gmp_relevant", "yes"),
    ["invalid:record_types[].gmp_relevant"])
inv(R, "record_types[].gmp_relevant null in the non-GMP element (every element is validated)",
    rt("training_material", "gmp_relevant", None), ["invalid:record_types[].gmp_relevant"])
inv(R, "record_types[].critical_manual_entry null", rt("batch_record", "critical_manual_entry", None),
    ["invalid:record_types[].critical_manual_entry"])
inv(R, "record_types[].critical_manual_entry missing", rt("equipment_log", "critical_manual_entry", remove=True),
    ["invalid:record_types[].critical_manual_entry"])
inv(R, "record_types[].manual_entry_accuracy_check 'None' (case-sensitive)",
    rt("batch_record", "manual_entry_accuracy_check", "None"), ["invalid:record_types[].manual_entry_accuracy_check"])
inv(R, "record_types[].manual_entry_accuracy_check 'double_check' (outside enum) in non-GMP element",
    rt("training_material", "manual_entry_accuracy_check", "double_check"),
    ["invalid:record_types[].manual_entry_accuracy_check"])
case(R, "Unnamed field record_types[].audit_trail_enabled malformed: ignored (V1)", outcome=C,
     patch=rt("batch_record", "audit_trail_enabled", "x"), covers=["v1:unlisted_ignored"])
v1_case(R)

# ---------------------------------------------------------------- CS-BK-01
R = "CS-BK-01"
P = "max_backup_interval_hours"   # fixture 24
case(R, "Compliant system: backups every 24 h, at the limit 24", outcome=C, covers=["step:4", f"limit:{P}:at"])
case(R, "Backups every 23 h, below the limit 24", outcome=C, patch=[rep("backup.interval_hours", 23)],
     covers=["step:4", f"limit:{P}:below"])
case(R, "Backups every 25 h, one over the limit 24", outcome=NC, fm=["backup.interval_hours"],
     patch=[rep("backup.interval_hours", 25)], covers=["step:5", f"limit:{P}:above"])
case(R, "Backups every 1000000000 h (no upper bound on config integers): non_compliant", outcome=NC,
     fm=["backup.interval_hours"], patch=[rep("backup.interval_hours", 1000000000)], covers=["step:5"])
case(R, "Backups not scheduled, interval null (allowed when not scheduled)", outcome=NC, fm=["backup.scheduled"],
     patch=[rep("backup.scheduled", False), rep("backup.interval_hours", None)],
     covers=["step:3", "null_allowed:backup.interval_hours"])
case(R, "Backups not scheduled with interval 48: only backup.scheduled (step 3 stops)", outcome=NC,
     fm=["backup.scheduled"], patch=[rep("backup.scheduled", False), rep("backup.interval_hours", 48)],
     covers=["step:3", "precedence:step3_before_step5"])
case(R, "Not scheduled, interval_hours key missing (= null, allowed)", outcome=NC, fm=["backup.scheduled"],
     patch=[rep("backup.scheduled", False), rm("backup.interval_hours")],
     covers=["step:3", "null_allowed:backup.interval_hours"])
inv(R, "Scheduled with interval null: invalid_input (step 1)", [rep("backup.interval_hours", None)],
    ["invalid:backup.interval_hours"])
inv(R, "Scheduled with interval missing: invalid_input (step 1)", [rm("backup.interval_hours")],
    ["invalid:backup.interval_hours"])
inv(R, "Scheduled with interval null and parameter absent: invalid_input (step 1 before E3)",
    [rep("backup.interval_hours", None)], ["invalid:backup.interval_hours", "precedence:step1_before_e3"],
    pdrop=[P])
case(R, "interval_hours 1: lowest valid value", outcome=C, patch=[rep("backup.interval_hours", 1)],
     covers=["step:4", "bound:backup.interval_hours:min_ok"])
inv(R, "interval_hours 0: below the lower bound 1", [rep("backup.interval_hours", 0)],
    ["invalid:backup.interval_hours", "bound:backup.interval_hours:min_bad"])
inv(R, "interval_hours 24.0: float, not an integer (V2)", [rep("backup.interval_hours", 24.0)],
    ["invalid:backup.interval_hours"])
inv(R, "interval_hours '24': string", [rep("backup.interval_hours", "24")], ["invalid:backup.interval_hours"])
inv(R, "interval_hours true: boolean", [rep("backup.interval_hours", True)], ["invalid:backup.interval_hours"])
inv(R, "interval_hours 0 while not scheduled: still invalid (bound applies)",
    [rep("backup.scheduled", False), rep("backup.interval_hours", 0)], ["invalid:backup.interval_hours"])
bool_invalid(R, "backup.scheduled")
inv(R, "interval_hours 0 and parameter absent: invalid_input (E2 before E3)", [rep("backup.interval_hours", 0)],
    ["invalid:backup.interval_hours", "e2:before_e3"], pdrop=[P])
case(R, "Not scheduled and parameter absent: parameter_missing (E3 before step 3)", outcome=PM,
     patch=[rep("backup.scheduled", False), rep("backup.interval_hours", None)], pdrop=[P],
     covers=["step:2", f"param:{P}:missing"])
param_cases(R, P, 1, 876000,
            at_min=([rep("backup.interval_hours", 1)], C, {}),
            at_max=([rep("backup.interval_hours", 876000)], C, {}), e3_step="step:2")
case(R, f"{P} = 876000 with interval 876001: non_compliant", outcome=NC, fm=["backup.interval_hours"],
     patch=[rep("backup.interval_hours", 876001)], pset={P: 876000}, covers=["step:5", f"limit:{P}:above"])
case(R, f"{P} = 1 with interval 2: non_compliant", outcome=NC, fm=["backup.interval_hours"],
     patch=[rep("backup.interval_hours", 2)], pset={P: 1}, covers=["step:5"])
v1_case(R)


# ---------------------------------------------------------------- interval requirements (one pattern, literal dates)


def interval_cases(req, last, P, N, D, prefix_patch=()):
    """D holds the literal due dates worked out by hand for this requirement's interval N (days)."""
    f = [last]
    pp = list(prefix_patch)
    OP = "system.operational_since"
    case(req, f"Compliant system: last {FX_LAST[req]} + {N} = {D['baseline']} >= evaluation_date", outcome=C,
         due=D["baseline"], patch=pp, covers=["step:5", "step:6", "step:7"])
    case(req, f"Last {D['L_at']}: due {EVAL} == evaluation_date: compliant (met on its due date)", outcome=C,
         due=EVAL, patch=[*pp, rep(last, D["L_at"])], covers=["step:7", f"limit:{P}:at"])
    case(req, f"Last {D['L_over']}: due {D['eval_minus_1']}, one day before evaluation_date", outcome=NC, fm=f,
         due=D["eval_minus_1"], patch=[*pp, rep(last, D["L_over"])], covers=["step:7", f"limit:{P}:above"])
    case(req, f"Last {D['L_below']}: due {D['eval_plus_1']}, one day after evaluation_date", outcome=C,
         due=D["eval_plus_1"], patch=[*pp, rep(last, D["L_below"])], covers=["step:7", f"limit:{P}:below"])
    case(req, f"evaluation_date moved to the baseline due date {D['baseline']}: compliant", outcome=C,
         due=D["baseline"], patch=pp, eval_date=D["baseline"], covers=["step:7", f"limit:{P}:at"])
    case(req, f"evaluation_date {D['baseline_plus_1']}, one day after the baseline due date: non_compliant",
         outcome=NC, fm=f, due=D["baseline"], patch=pp, eval_date=D["baseline_plus_1"],
         covers=["step:7", f"limit:{P}:above"])
    case(req, f"Never done (null): base operational_since 2024-01-15, due {D['op_default']} (IC-06)", outcome=NC,
         fm=f, due=D["op_default"], patch=[*pp, rep(last, None)],
         covers=["step:5", "step:7", "ic06:base_operational_since", f"null_allowed:{last}"])
    case(req, f"Last-date key missing (= null): base operational_since, due {D['op_default']}", outcome=NC, fm=f,
         due=D["op_default"], patch=[*pp, rm(last)], covers=["step:5", "ic06:base_operational_since",
                                                             f"null_allowed:{last}"])
    case(req, f"Never done, operational_since {D['L_at']}: due {EVAL}: compliant", outcome=C, due=EVAL,
         patch=[*pp, rep(last, None), rep(OP, D["L_at"])], covers=["step:5", "ic06:base_operational_since",
                                                                   f"limit:{P}:at"])
    case(req, f"Never done, operational_since {D['L_over']}: due {D['eval_minus_1']}: non_compliant", outcome=NC,
         fm=f, due=D["eval_minus_1"], patch=[*pp, rep(last, None), rep(OP, D["L_over"])],
         covers=["step:5", "ic06:base_operational_since", f"limit:{P}:above"])
    case(req, f"Last {D['L_over']} before operational_since 2026-06-15 still counts as base (IC-06): due "
              f"{D['eval_minus_1']}", outcome=NC, fm=f, due=D["eval_minus_1"],
         patch=[*pp, rep(last, D["L_over"]), rep(OP, "2026-06-15")],
         covers=["step:5", "ic06:base_before_operational_since"])
    case(req, "Last before operational_since 2026-06-15 and within the interval: compliant", outcome=C,
         due=D["eval_plus_1"], patch=[*pp, rep(last, D["L_below"]), rep(OP, "2026-06-15")],
         covers=["ic06:base_before_operational_since"])
    case(req, "operational_since 2026-07-01 after evaluation_date: not_applicable (IC-06), due_date null (step 8)",
         outcome=NA, patch=[*pp, rep(OP, "2026-07-01")], covers=["step:2", "step:8", "ic06:not_applicable"])
    case(req, "operational_since after evaluation_date and never done: not_applicable", outcome=NA,
         patch=[*pp, rep(OP, "2026-07-01"), rep(last, None)], covers=["step:2", "ic06:not_applicable"])
    case(req, "operational_since after evaluation_date and parameters absent: not_applicable (step 2 before E3)",
         outcome=NA, patch=[*pp, rep(OP, "2026-07-01")], params={},
         covers=["step:2", "ic06:not_applicable", "precedence:na_before_e3"])
    case(req, "operational_since after evaluation_date and last date 2026-07-02 after evaluation_date: "
              "not_applicable (step 2 before step 3)", outcome=NA,
         patch=[*pp, rep(OP, "2026-07-01"), rep(last, "2026-07-02")],
         covers=["step:2", "ic06:not_applicable", "precedence:na_before_future"])
    case(req, f"operational_since equal to evaluation_date, never done: due {D['eval_plus_n']}", outcome=C,
         due=D["eval_plus_n"], patch=[*pp, rep(OP, EVAL), rep(last, None)],
         covers=["step:5", "ic06:at_operational_since"])
    case(req, f"Last date equal to evaluation_date: valid, due {D['eval_plus_n']}", outcome=C, due=D["eval_plus_n"],
         patch=[*pp, rep(last, EVAL)], covers=["step:3", "future_date:at"])
    inv(req, "Last date 2026-07-01 after evaluation_date: invalid_input (step 3), due_date null (step 8)",
        [*pp, rep(last, "2026-07-01")], ["step:3", "step:8", "future_date:invalid", f"invalid:{last}"])
    inv(req, "Last date after evaluation_date and parameters absent: invalid_input (step 3 before E3)",
        [*pp, rep(last, "2026-07-01")], ["step:3", "future_date:invalid", "precedence:future_before_e3"], params={})
    inv(req, "Last date malformed and operational_since after evaluation_date: invalid_input (E2 before step 2)",
        [*pp, rep(last, "2026-02-30"), rep(OP, "2026-07-01")], [f"invalid:{last}"])
    inv(req, "Last date malformed and parameter absent: invalid_input (E2 before E3)", [*pp, rep(last, "x")],
        [f"invalid:{last}", "e2:before_e3"], pdrop=[P])
    case(req, f"Last date 2024-02-29 (leap day, valid): due {D['leap']}", outcome=NC, fm=f, due=D["leap"],
         patch=[*pp, rep(last, "2024-02-29")], covers=["step:7"])
    case(req, f"Never done, operational_since 0001-01-01 (lowest valid date): due {D['op_min']}", outcome=NC, fm=f,
         due=D["op_min"], patch=[*pp, rep(last, None), rep(OP, "0001-01-01")],
         covers=["step:5", "ic06:base_operational_since"])
    inv(req, "Last 9999-12-31, evaluation_date 9999-12-31, interval 1: due after 9999-12-31 -> invalid_input "
             "(value_ranges.date_arithmetic)", [*pp, rep(last, "9999-12-31")], ["step:6", "overflow:invalid"],
        eval_date="9999-12-31", pset={P: 1})
    inv(req, "Never done, operational_since 9999-12-31 = evaluation_date, interval 1: due overflows -> invalid_input",
        [*pp, rep(last, None), rep(OP, "9999-12-31")], ["step:6", "overflow:invalid"], eval_date="9999-12-31",
        pset={P: 1})
    case(req, "Last 9999-12-30, interval 1: due 9999-12-31 (last valid date) == evaluation_date: compliant",
         outcome=C, due="9999-12-31", patch=[*pp, rep(last, "9999-12-30")], eval_date="9999-12-31", pset={P: 1},
         covers=["step:6", "overflow:max_ok"])
    case(req, f"Interval 1 with the baseline last date: due {D['p1_baseline']}: non_compliant", outcome=NC, fm=f,
         due=D["p1_baseline"], patch=pp, pset={P: 1}, covers=["step:7"])
    date_invalid(req, last, nullable=True)
    date_invalid(req, OP, nullable=False)
    eval_invalid(req)
    case(req, f"{P} absent: parameter_missing, due_date null (step 8)", outcome=PM, patch=pp, pdrop=[P],
         covers=["step:4", "step:8", f"param:{P}:missing"])
    for v, tag, d in [(0, "below_min", "0, below 1..36500"), (36501, "above_max", "36501, above 1..36500"),
                      (float(N), "wrong_type", f"{float(N)} (float)"), (str(N), "wrong_type", f"'{N}' (string)"),
                      (False, "wrong_type", "false (boolean)")]:
        case(req, f"{P} = {d}: invalid_input (V8)", outcome=INV, patch=pp, pset={P: v},
             covers=["step:4", f"param:{P}:{tag}"])
    case(req, f"{P} = 1 (range minimum), last 2026-06-29: due {EVAL}: compliant", outcome=C, due=EVAL,
         patch=[*pp, rep(last, "2026-06-29")], pset={P: 1}, covers=[f"param:{P}:min", f"limit:{P}:at"])
    case(req, f"{P} = 36500 (range maximum) with the baseline last date: due {D['p_max']}", outcome=C,
         due=D["p_max"], patch=pp, pset={P: 36500}, covers=[f"param:{P}:max"])
    case(req, "Export contains company_parameters but none supplied with the run: parameter_missing "
              "(conventions.evaluation_call)", outcome=PM, patch=[*pp, add("/company_parameters", copy.deepcopy(PARAMS))],
         params={}, covers=[f"param:{P}:missing", "call:export_company_parameters_ignored"])
    v1_case(req)


FX_LAST = {"CS-AT-09": FX["audit_trail"]["last_review_date"],
           "CS-BK-02": FX["backup"]["last_successful_restore_test_date"],
           "CS-PR-01": FX["periodic_review"]["last_date"], "CS-PW-10": FX["credential_review"]["last_date"]}

# ---------------------------------------------------------------- CS-BK-02 (365 days)
interval_cases("CS-BK-02", "backup.last_successful_restore_test_date", "restore_test_interval_days", 365, {
    "baseline": "2027-03-01", "baseline_plus_1": "2027-03-02",
    "L_at": "2025-06-30", "L_over": "2025-06-29", "L_below": "2025-07-01",
    "eval_minus_1": "2026-06-29", "eval_plus_1": "2026-07-01",
    "op_default": "2025-01-14", "eval_plus_n": "2027-06-30", "leap": "2025-02-28", "op_min": "0002-01-01",
    "p1_baseline": "2026-03-02", "p_max": "2126-02-05"})

# ---------------------------------------------------------------- CS-RC-01 / CS-RC-02
for R, path in [("CS-RC-01", "records_export.human_readable"), ("CS-RC-02", "records_export.electronic")]:
    case(R, f"Compliant system: {path} true", outcome=C, covers=["step:2"])
    case(R, f"{path} false", outcome=NC, fm=[path], patch=[rep(path, False)], covers=["step:2"])
    case(R, f"{path} false and no company parameters supplied (none needed)", outcome=NC, fm=[path],
         patch=[rep(path, False)], params={}, covers=["step:2", "call:params_absent_not_needed"])
    bool_invalid(R, path)
    v1_case(R)

R = "CS-RC-01"
case(R, "evaluation_date 'garbage': not listed by CS-RC-01, so not validated (V1)", outcome=C, eval_date="garbage",
     covers=["step:2", "v1:unlisted_ignored"])
case(R, "evaluation_date not supplied: not listed by CS-RC-01 (V1)", outcome=C, eval_date=OMIT,
     covers=["step:2", "v1:unlisted_ignored"])
case(R, "Unlisted company parameter max_backup_interval_hours = 0 (invalid): not read by CS-RC-01", outcome=C,
     pset={"max_backup_interval_hours": 0}, covers=["step:2", "v1:unlisted_ignored"])

# ---------------------------------------------------------------- CS-RC-03
R = "CS-RC-03"
HB = "system.holds_batch_release_records"
case(R, "Compliant system: printouts show changes", outcome=C, covers=["step:2"])
case(R, "Printouts do not show changes", outcome=NC, fm=["records_export.printout_shows_changes"],
     patch=[rep("records_export.printout_shows_changes", False)], covers=["step:2"])
scope_cases(R, [HB], ([rep("records_export.printout_shows_changes", None)], "printout_shows_changes null"))
case(R, "No batch release records and printouts do not show changes: not_applicable", outcome=NA,
     patch=[rep(HB, False), rep("records_export.printout_shows_changes", False)], covers=["na:cond1"])
bool_invalid(R, "records_export.printout_shows_changes")
v1_case(R)

# ---------------------------------------------------------------- CS-AT-01 / CS-AT-06 (record type flag checks)
for R, fld, sev_out, lst in [("CS-AT-01", "audit_trail_enabled", NC, "fm"),
                             ("CS-AT-06", "reason_for_change_required", RNM, "fr")]:
    def F(names, _l=lst):
        return {"fm": names} if _l == "fm" else {"fr": names}
    case(R, f"Compliant system: {fld} true for every GMP-relevant record type; training_material (false) is not "
            "GMP-relevant and ignored (IC-04)", outcome=C, covers=["step:3", "step:4"])
    case(R, f"batch_record {fld} false", outcome=sev_out, patch=rt("batch_record", fld, False),
         covers=["step:3", "step:4"], **F(["batch_record"]))
    case(R, f"batch_record and equipment_log {fld} false: both, sorted", outcome=sev_out,
         patch=[*rt("batch_record", fld, False), *rt("equipment_log", fld, False)], covers=["step:3", "step:4"],
         **F(["batch_record", "equipment_log"]))
    case(R, "Record type 'Batch_record' (distinct by exact comparison) also failing: sorted by code point",
         outcome=sev_out, covers=["step:3", "step:4"],
         patch=[*rt("batch_record", fld, False),
                add("/record_types/-", {"name": "Batch_record", "gmp_relevant": True, "audit_trail_enabled": False,
                                        "reason_for_change_required": False, "retention_days": 10,
                                        "critical_manual_entry": False, "manual_entry_accuracy_check": "none"})],
         **F(["Batch_record", "batch_record"]))
    case(R, "No GMP-relevant record type: not_applicable", outcome=NA,
         patch=[*rt("batch_record", "gmp_relevant", False), *rt("equipment_log", "gmp_relevant", False)],
         covers=["step:2"])
    case(R, f"No GMP-relevant record type, all with {fld} false: not_applicable", outcome=NA,
         patch=[*rt("batch_record", "gmp_relevant", False), *rt("equipment_log", "gmp_relevant", False),
                *rt("batch_record", fld, False), *rt("equipment_log", fld, False)], covers=["step:2"])
    case(R, f"training_material becomes GMP-relevant with {fld} false: now a finding", outcome=sev_out,
         patch=rt("training_material", "gmp_relevant", True), covers=["step:3", "step:4"],
         **F(["training_material"]))
    inv(R, "record_types empty (V4)", [rep("record_types", [])], ["invalid:record_types", "v4:record_types"])
    inv(R, "record_types null (V3)", [rep("record_types", None)], ["invalid:record_types"])
    inv(R, "record_types element is a list, not an object (V2)", [add("/record_types/-", ["batch_record"])],
        ["invalid:record_types"])
    inv(R, "record_types[].name missing", rt("equipment_log", "name", remove=True), ["invalid:record_types[].name"])
    inv(R, "record_types[].name empty", rt("batch_record", "name", ""), ["invalid:record_types[].name"])
    inv(R, "Duplicate record type name equipment_log (V6)",
        [add("/record_types/-", copy.deepcopy(FX["record_types"][1]))], ["invalid:record_types[].name",
                                                                         "v6:record_types"])
    inv(R, "record_types[].gmp_relevant 'true' (string)", rt("batch_record", "gmp_relevant", "true"),
        ["invalid:record_types[].gmp_relevant"])
    inv(R, "record_types[].gmp_relevant missing", rt("equipment_log", "gmp_relevant", remove=True),
        ["invalid:record_types[].gmp_relevant"])
    inv(R, f"record_types[].{fld} null", rt("batch_record", fld, None), [f"invalid:record_types[].{fld}"])
    inv(R, f"record_types[].{fld} 0 in the non-GMP element (every element is validated)",
        rt("training_material", fld, 0), [f"invalid:record_types[].{fld}"])
    other = "critical_manual_entry" if R == "CS-AT-01" else "audit_trail_enabled"
    case(R, f"Unnamed field record_types[].{other} malformed: ignored (V1)", outcome=C,
         patch=rt("batch_record", other, "x"), covers=["v1:unlisted_ignored"])
    v1_case(R)

# ---------------------------------------------------------------- CS-AT-02
R = "CS-AT-02"
case(R, "Compliant system: no role can edit or delete audit trail entries", outcome=C, covers=["step:2", "step:3"])
case(R, "Unassigned role audit_editor with edit_audit_trail (standing capability)", outcome=NC, fm=["audit_editor"],
     patch=[add("/roles/-", {"role_id": "audit_editor", "permissions": ["view_audit_trail", "edit_audit_trail"]})],
     covers=["step:2", "step:3"])
case(R, "Role it_admin gains delete_audit_trail", outcome=NC, fm=["it_admin"],
     patch=role_add_perm("it_admin", "delete_audit_trail"), covers=["step:2", "step:3"])
case(R, "Two roles with edit/delete: both, sorted", outcome=NC, fm=["audit_editor", "operator"],
     patch=[*role_add_perm("operator", "delete_audit_trail"),
            add("/roles/-", {"role_id": "audit_editor", "permissions": ["edit_audit_trail", "delete_audit_trail"]})],
     covers=["step:2", "step:3"])
case(R, "Role with disable_audit_trail and view_audit_trail only: not edit/delete -> compliant", outcome=C,
     patch=[add("/roles/-", {"role_id": "at_admin", "permissions": ["disable_audit_trail", "view_audit_trail"]})],
     covers=["step:2", "step:3"])
case(R, "roles empty (allowed, V4); users[].roles not named so no V7 check", outcome=C, patch=[rep("roles", [])],
     covers=["step:3", "extra:empty_roles"])
case(R, "Duplicate permission values in a role are a set (V5)", outcome=C,
     patch=role("viewer", "permissions", ["read_record", "read_record", "view_audit_trail"]), covers=["step:3"])
inv(R, "roles null", [rep("roles", None)], ["invalid:roles"])
inv(R, "roles missing", [rm("roles")], ["invalid:roles"])
inv(R, "roles element is a string", [add("/roles/-", "auditor")], ["invalid:roles"])
inv(R, "roles[].role_id missing", role("viewer", "role_id", remove=True), ["invalid:roles[].role_id"])
inv(R, "roles[].role_id empty", role("viewer", "role_id", ""), ["invalid:roles[].role_id"])
inv(R, "Duplicate role_id viewer (V6)", [add("/roles/-", {"role_id": "viewer", "permissions": []})],
    ["invalid:roles[].role_id", "v6:roles"])
inv(R, "roles[].permissions null", role("viewer", "permissions", None), ["invalid:roles[].permissions"])
inv(R, "roles[].permissions with 'Edit_audit_trail' (not in vocabulary)",
    role("viewer", "permissions", ["read_record", "Edit_audit_trail"]), ["invalid:roles[].permissions"])
inv(R, "roles[].permissions with an integer element", role("viewer", "permissions", ["read_record", 5]),
    ["invalid:roles[].permissions"])
case(R, "users[].roles references an unknown role: users not listed, ignored (V1, V7 not run)", outcome=C,
     patch=user("op.anna", "roles", ["ghost"]), covers=["v1:unlisted_ignored"])
v1_case(R)


# ---------------------------------------------------------------- user/role list validation families


def users_roles_invalids(req, user_fields, role_fields, extra_roles_patch_ok=None):
    inv(req, "users null", [rep("users", None)], ["invalid:users"])
    inv(req, "users missing", [rm("users")], ["invalid:users"])
    inv(req, "users element is a number", [add("/users/-", 42)], ["invalid:users"])
    inv(req, "users[].user_id missing", user("qa.reviewer", "user_id", remove=True), ["invalid:users[].user_id"])
    inv(req, "users[].user_id empty", user("qa.reviewer", "user_id", ""), ["invalid:users[].user_id"])
    inv(req, "users[].user_id integer", user("qa.reviewer", "user_id", 7), ["invalid:users[].user_id"])
    inv(req, "Duplicate user_id op.former (V6)", [new_user("op.former", status="disabled")],
        ["invalid:users[].user_id", "v6:users"])
    if "status" in user_fields:
        inv(req, "users[].status 'Active'", user("op.anna", "status", "Active"), ["invalid:users[].status"])
        inv(req, "users[].status 'locked'", user("op.former", "status", "locked"), ["invalid:users[].status"])
        inv(req, "users[].status missing", user("op.anna", "status", remove=True), ["invalid:users[].status"])
    if "roles" in user_fields:
        inv(req, "users[].roles null", user("op.anna", "roles", None), ["invalid:users[].roles"])
        inv(req, "users[].roles element empty string", user("op.anna", "roles", ["operator", ""]),
            ["invalid:users[].roles"])
        inv(req, "users[].roles element integer", user("op.anna", "roles", [1]), ["invalid:users[].roles"])
        inv(req, "users[].roles references unknown role 'ghost' (V7)", user("op.anna", "roles", ["operator", "ghost"]),
            ["invalid:users[].roles", "v7:users"])
        inv(req, "Disabled user references unknown role (V7 checks every element)",
            user("op.former", "roles", ["Operator"]), ["invalid:users[].roles", "v7:users"])
    if "shared" in user_fields:
        inv(req, "users[].shared null", user("lab.viewer", "shared", None), ["invalid:users[].shared"])
        inv(req, "users[].shared 'true'", user("op.anna", "shared", "true"), ["invalid:users[].shared"])
    if "qualified_person" in user_fields:
        inv(req, "users[].qualified_person null", user("qp.marc", "qualified_person", None),
            ["invalid:users[].qualified_person"])
        inv(req, "users[].qualified_person 'false' for a user without release rights (every element validated)",
            user("op.anna", "qualified_person", "false"), ["invalid:users[].qualified_person"])
    if "person_ids" in user_fields:
        inv(req, "users[].person_ids empty (V4)", user("op.anna", "person_ids", []),
            ["invalid:users[].person_ids", "v4:users[].person_ids"])
        inv(req, "users[].person_ids null", user("op.anna", "person_ids", None), ["invalid:users[].person_ids"])
        inv(req, "users[].person_ids element empty string", user("op.anna", "person_ids", ["P001", ""]),
            ["invalid:users[].person_ids"])
        inv(req, "users[].person_ids element integer", user("op.anna", "person_ids", [1]),
            ["invalid:users[].person_ids"])
    inv(req, "roles null", [rep("roles", None)], ["invalid:roles"])
    inv(req, "roles element null", [add("/roles/-", None)], ["invalid:roles"])
    inv(req, "roles[].role_id missing (unassigned role)", [add("/roles/-", {"permissions": []})],
        ["invalid:roles[].role_id"])
    inv(req, "Duplicate role_id operator (V6)", [add("/roles/-", {"role_id": "operator", "permissions": []})],
        ["invalid:roles[].role_id", "v6:roles"])
    if "permissions" in role_fields:
        inv(req, "roles[].permissions null", role("viewer", "permissions", None), ["invalid:roles[].permissions"])
        inv(req, "roles[].permissions with 'superuser' (not in vocabulary)",
            role("viewer", "permissions", ["read_record", "superuser"]), ["invalid:roles[].permissions"])


# ---------------------------------------------------------------- CS-AT-03 (recommendation)
R = "CS-AT-03"
case(R, "Compliant system: it.admin holds disable_audit_trail/change_system_time without GMP permission", outcome=C,
     covers=["step:2", "step:3"])
case(R, "Role operator gains change_system_time: active GMP user op.anna (disabled op.former ignored)", outcome=RNM,
     fr=["op.anna"], patch=role_add_perm("operator", "change_system_time"), covers=["step:2", "step:3"])
case(R, "op.anna also holds role it_admin: disable_audit_trail plus GMP permissions", outcome=RNM, fr=["op.anna"],
     patch=user("op.anna", "roles", ["operator", "it_admin"]), covers=["step:2", "step:3"])
case(R, "Role it_admin gains create_record: it.admin becomes a GMP user", outcome=RNM, fr=["it.admin"],
     patch=role_add_perm("it_admin", "create_record"), covers=["step:2", "step:3"])
case(R, "it.admin and op.anna both: sorted", outcome=RNM, fr=["it.admin", "op.anna"],
     patch=[*role_add_perm("it_admin", "create_record"), *role_add_perm("operator", "disable_audit_trail")],
     covers=["step:2", "step:3"])
case(R, "Disabled op.former holds operator and it_admin: ignored", outcome=C,
     patch=user("op.former", "roles", ["operator", "it_admin"]), covers=["step:2", "step:3"])
case(R, "it.admin also holds viewer (read-only permissions are not GMP permissions)", outcome=C,
     patch=user("it.admin", "roles", ["it_admin", "viewer"]), covers=["step:2", "step:3"])
case(R, "Role with manage_users and sign only (no disable_audit_trail/change_system_time): not this check", outcome=C,
     patch=role_add_perm("operator", "manage_users"), covers=["step:2", "step:3"])
users_roles_invalids(R, ["user_id", "status", "roles"], ["role_id", "permissions"])
case(R, "Unnamed fields users[].shared and users[].qualified_person malformed: ignored (V1)", outcome=C,
     patch=[*user("op.anna", "shared", "x"), *user("qp.marc", "qualified_person", None)], covers=["v1:unlisted_ignored"])
case(R, "approved_access references unknown role: approved_access not listed, ignored (V1)", outcome=C,
     patch=appr("op.anna", "roles", ["ghost"]), covers=["v1:unlisted_ignored"])
v1_case(R)

# ---------------------------------------------------------------- CS-AT-04
R = "CS-AT-04"
EV = "audit_trail.events"
case(R, "Compliant system: all events recorded", outcome=C, covers=["step:2", "step:3", "step:4"])
case(R, "confirm not recorded", outcome=NC, fm=["confirm"],
     patch=[rep(EV, ["create", "modify", "delete", "sign", "login", "logout", "configuration_change"])],
     covers=["step:3", "step:4"])
case(R, "Only the four required events: compliant", outcome=C, patch=[rep(EV, ["confirm", "delete", "modify", "create"])],
     covers=["step:3", "step:4"])
case(R, "Events empty (allowed): all four required missing, sorted", outcome=NC,
     fm=["confirm", "create", "delete", "modify"], patch=[rep(EV, [])], covers=["step:3", "step:4"])
case(R, "Duplicates are a set (V5): [create, create, modify, delete, confirm]", outcome=C,
     patch=[rep(EV, ["create", "create", "modify", "delete", "confirm"])], covers=["step:4"])
case(R, "Only sign, login, logout: four findings", outcome=NC, fm=["confirm", "create", "delete", "modify"],
     patch=[rep(EV, ["sign", "login", "logout"])], covers=["step:3", "step:4"])
vocab_list_invalid(R, EV, ["create", "modify", "delete", "confirm"])
inv(R, "Event 'Create' (case-sensitive vocabulary)", [rep(EV, ["Create", "modify", "delete", "confirm"])],
    [f"invalid:{EV}"])
v1_case(R)

# ---------------------------------------------------------------- CS-AT-05
R = "CS-AT-05"
FL = "audit_trail.fields"
case(R, "Compliant system: all fields recorded", outcome=C, covers=["step:2", "step:3", "step:4"])
case(R, "old_value not recorded", outcome=NC, fm=["old_value"],
     patch=[rep(FL, ["user_id", "full_name", "date_time", "record_id", "action", "new_value", "reason"])],
     covers=["step:3", "step:4"])
case(R, "Exactly the six required fields (no full_name, no reason): compliant", outcome=C,
     patch=[rep(FL, ["user_id", "date_time", "record_id", "action", "old_value", "new_value"])],
     covers=["step:3", "step:4"])
case(R, "Fields empty: all six missing, sorted", outcome=NC,
     fm=["action", "date_time", "new_value", "old_value", "record_id", "user_id"], patch=[rep(FL, [])],
     covers=["step:3", "step:4"])
case(R, "full_name instead of user_id: user_id missing", outcome=NC, fm=["user_id"],
     patch=[rep(FL, ["full_name", "date_time", "record_id", "action", "old_value", "new_value"])],
     covers=["step:3", "step:4"])
vocab_list_invalid(R, FL, ["user_id", "date_time", "record_id", "action", "old_value", "new_value"])
v1_case(R)

# ---------------------------------------------------------------- CS-AT-07
R = "CS-AT-07"
AR = "audit_trail.retention_days"
case(R, "Compliant system: audit trail 3650 = batch_record 3650 (equal is compliant), equipment_log 1825; "
        "training_material (null) not GMP-relevant", outcome=C, covers=["step:2", "step:4", "step:5"])
case(R, "Audit trail 3649: batch_record 3650 exceeds it by one", outcome=NC, fm=["batch_record"],
     patch=[rep(AR, 3649)], covers=["step:4", "step:5"])
case(R, "Audit trail 3651: compliant", outcome=C, patch=[rep(AR, 3651)], covers=["step:4", "step:5"])
case(R, "Audit trail 1825: batch_record over, equipment_log equal", outcome=NC, fm=["batch_record"],
     patch=[rep(AR, 1825)], covers=["step:4", "step:5"])
case(R, "Audit trail 1824: both GMP record types over, sorted", outcome=NC, fm=["batch_record", "equipment_log"],
     patch=[rep(AR, 1824)], covers=["step:4", "step:5"])
case(R, "Audit trail retained indefinitely (null): compliant, also with batch_record retention null", outcome=C,
     patch=[rep(AR, None), *rt("batch_record", "retention_days", None)], covers=["step:3", f"null_allowed:{AR}"])
case(R, "Audit trail retention key missing (= null, indefinite): compliant", outcome=C, patch=[rm(AR)],
     covers=["step:3", f"null_allowed:{AR}"])
case(R, "batch_record retained indefinitely (null) but audit trail 3650: finding", outcome=NC, fm=["batch_record"],
     patch=rt("batch_record", "retention_days", None), covers=["step:4", "step:5"])
case(R, "batch_record retention key missing (= null): finding", outcome=NC, fm=["batch_record"],
     patch=rt("batch_record", "retention_days", remove=True), covers=["step:4", "step:5"])
case(R, "Audit trail 1 (lowest valid): both GMP record types over", outcome=NC, fm=["batch_record", "equipment_log"],
     patch=[rep(AR, 1)], covers=["step:4", f"bound:{AR}:min_ok"])
case(R, "equipment_log retention 1 (lowest valid) and audit trail 3650: compliant", outcome=C,
     patch=rt("equipment_log", "retention_days", 1), covers=["step:5", "extra:record_retention_min_ok"])
case(R, "No GMP-relevant record type: not_applicable", outcome=NA,
     patch=[*rt("batch_record", "gmp_relevant", False), *rt("equipment_log", "gmp_relevant", False)], covers=["step:2"])
case(R, "No GMP-relevant record type and audit trail null: not_applicable (step 2 before step 3)", outcome=NA,
     patch=[*rt("batch_record", "gmp_relevant", False), *rt("equipment_log", "gmp_relevant", False), rep(AR, None)],
     covers=["step:2"])
case(R, "training_material GMP-relevant with indefinite retention: finding", outcome=NC, fm=["training_material"],
     patch=rt("training_material", "gmp_relevant", True), covers=["step:4", "step:5"])
inv(R, "Audit trail retention 0: below the lower bound 1", [rep(AR, 0)], [f"invalid:{AR}", f"bound:{AR}:min_bad"])
inv(R, "Audit trail retention 3650.0 (float)", [rep(AR, 3650.0)], [f"invalid:{AR}"])
inv(R, "Audit trail retention '3650' (string)", [rep(AR, "3650")], [f"invalid:{AR}"])
inv(R, "Audit trail retention -1", [rep(AR, -1)], [f"invalid:{AR}"])
inv(R, "record_types[].retention_days 0", rt("batch_record", "retention_days", 0),
    ["invalid:record_types[].retention_days", "extra:record_retention_min_bad"])
inv(R, "record_types[].retention_days 0 in the non-GMP element (every element validated)",
    rt("training_material", "retention_days", 0), ["invalid:record_types[].retention_days"])
inv(R, "record_types[].retention_days 1825.0 (float)", rt("equipment_log", "retention_days", 1825.0),
    ["invalid:record_types[].retention_days"])
inv(R, "record_types empty (V4)", [rep("record_types", [])], ["invalid:record_types", "v4:record_types"])
inv(R, "record_types null", [rep("record_types", None)], ["invalid:record_types"])
inv(R, "record_types element is a string", [add("/record_types/-", "x")], ["invalid:record_types"])
inv(R, "record_types[].name null", rt("batch_record", "name", None), ["invalid:record_types[].name"])
inv(R, "Duplicate record type name (V6)", [add("/record_types/-", copy.deepcopy(FX["record_types"][2]))],
    ["invalid:record_types[].name", "v6:record_types"])
inv(R, "record_types[].gmp_relevant 1", rt("equipment_log", "gmp_relevant", 1), ["invalid:record_types[].gmp_relevant"])
inv(R, "Audit trail retention null is allowed, but record_types empty: invalid_input (validation first)",
    [rep(AR, None), rep("record_types", [])], ["invalid:record_types", "v4:record_types"])
case(R, "Unnamed field record_types[].manual_entry_accuracy_check malformed: ignored (V1)", outcome=C,
     patch=rt("batch_record", "manual_entry_accuracy_check", "bogus"), covers=["v1:unlisted_ignored"])
v1_case(R)

# ---------------------------------------------------------------- CS-AT-08 (mixed)
R = "CS-AT-08"
HR, EL = "audit_trail.export_human_readable", "audit_trail.export_electronic"
case(R, "Compliant system: both exports available", outcome=C, covers=["step:2", "step:3", "step:4"])
case(R, "Human-readable export missing (mandatory finding)", outcome=NC, fm=[HR], patch=[rep(HR, False)],
     covers=["step:2", "step:4"])
case(R, "Electronic export missing only (recommendation finding)", outcome=RNM, fr=[EL], patch=[rep(EL, False)],
     covers=["step:3", "step:4"])
case(R, "Both missing: non_compliant, both lists reported (S3)", outcome=NC, fm=[HR], fr=[EL],
     patch=[rep(HR, False), rep(EL, False)], covers=["step:2", "step:3", "step:4"])
bool_invalid(R, HR)
bool_invalid(R, EL)
inv(R, "Human-readable false and electronic null: invalid_input (validation before findings)",
    [rep(HR, False), rep(EL, None)], [f"invalid:{EL}"])
v1_case(R)

# ---------------------------------------------------------------- CS-AT-09 (90 days)
interval_cases("CS-AT-09", "audit_trail.last_review_date", "audit_trail_review_interval_days", 90, {
    "baseline": "2026-07-30", "baseline_plus_1": "2026-07-31",
    "L_at": "2026-04-01", "L_over": "2026-03-31", "L_below": "2026-04-02",
    "eval_minus_1": "2026-06-29", "eval_plus_1": "2026-07-01",
    "op_default": "2024-04-14", "eval_plus_n": "2026-09-28", "leap": "2024-05-29", "op_min": "0001-04-01",
    "p1_baseline": "2026-05-02", "p_max": "2126-04-07"})

# ---------------------------------------------------------------- CS-TM-01..03
R = "CS-TM-01"
TS = "time.timestamp_source"
case(R, "Compliant system: system_clock", outcome=C, covers=["step:2"])
case(R, "client_clock", outcome=NC, fm=[TS], patch=[rep(TS, "client_clock")], covers=["step:2"])
case(R, "user_entered", outcome=NC, fm=[TS], patch=[rep(TS, "user_entered")], covers=["step:2"])
enum_invalid(R, TS, "System_clock")
inv(R, "timestamp_source null", [rep(TS, None)], [f"invalid:{TS}"])
v1_case(R)

for R, path in [("CS-TM-02", "time.timestamps_include_utc_offset"), ("CS-TM-03", "time.clock_synchronised")]:
    case(R, f"Compliant system: {path} true", outcome=C, covers=["step:2"])
    case(R, f"{path} false: recommendation_not_met (severity recommendation)", outcome=RNM, fr=[path],
         patch=[rep(path, False)], covers=["step:2"])
    case(R, f"{path} false, no parameters supplied (none needed)", outcome=RNM, fr=[path], patch=[rep(path, False)],
         params={}, covers=["step:2", "call:params_absent_not_needed"])
    bool_invalid(R, path)
    v1_case(R)

# ---------------------------------------------------------------- CS-CC-01
R = "CS-CC-01"
case(R, "Compliant system: every change refers to a change control", outcome=C, covers=["step:2", "step:3"])
case(R, "CHG-002 reference null", outcome=NC, fm=["CHG-002"], patch=chg("CHG-002", "change_control_ref", None),
     covers=["step:2", "step:3", "extra:null_ref"])
case(R, "CHG-002 reference key missing (= null)", outcome=NC, fm=["CHG-002"],
     patch=chg("CHG-002", "change_control_ref", remove=True), covers=["step:2", "step:3"])
case(R, "CHG-001 reference empty string", outcome=NC, fm=["CHG-001"], patch=chg("CHG-001", "change_control_ref", ""),
     covers=["step:2", "step:3"])
case(R, "CHG-001 reference only spaces", outcome=NC, fm=["CHG-001"], patch=chg("CHG-001", "change_control_ref", "   "),
     covers=["step:2", "step:3"])
case(R, "CHG-001 reference only tab, carriage return, line feed and space", outcome=NC, fm=["CHG-001"],
     patch=chg("CHG-001", "change_control_ref", "\t\r\n "), covers=["step:2", "step:3"])
case(R, "Both references blank: both, sorted", outcome=NC, fm=["CHG-001", "CHG-002"],
     patch=[*chg("CHG-001", "change_control_ref", "\n"), *chg("CHG-002", "change_control_ref", None)],
     covers=["step:2", "step:3"])
case(R, "Reference with surrounding spaces ' CC-1 ' is present: compliant", outcome=C,
     patch=chg("CHG-001", "change_control_ref", " CC-1 "), covers=["step:2", "step:3"])
case(R, "Reference of one non-breaking space (U+00A0, not in the listed whitespace set): compliant", outcome=C,
     patch=chg("CHG-001", "change_control_ref", "\u00a0"), covers=["step:2", "step:3"])
case(R, "Reference of one vertical tab (U+000B, not in the listed whitespace set): compliant", outcome=C,
     patch=chg("CHG-001", "change_control_ref", "\u000b"), covers=["step:2", "step:3"])
case(R, "Empty change_log (allowed): compliant", outcome=C, patch=[rep("change_log", [])], covers=["step:3"])
inv(R, "change_log null", [rep("change_log", None)], ["invalid:change_log"])
inv(R, "change_log missing", [rm("change_log")], ["invalid:change_log"])
inv(R, "change_log element is a string", [add("/change_log/-", "CHG-003")], ["invalid:change_log"])
inv(R, "change_log[].change_id missing", [add("/change_log/-", {"change_control_ref": "CC-1"})],
    ["invalid:change_log[].change_id"])
inv(R, "change_log[].change_id empty", chg("CHG-001", "change_id", ""), ["invalid:change_log[].change_id"])
inv(R, "change_log[].change_id integer", chg("CHG-001", "change_id", 1), ["invalid:change_log[].change_id"])
inv(R, "Duplicate change_id CHG-001 (V6)", [add("/change_log/-", {"change_id": "CHG-001", "change_control_ref": "CC-9"})],
    ["invalid:change_log[].change_id", "v6:change_log"])
inv(R, "change_log[].change_control_ref integer (string or null only)", chg("CHG-001", "change_control_ref", 123),
    ["invalid:change_log[].change_control_ref"])
inv(R, "change_log[].change_control_ref list", chg("CHG-002", "change_control_ref", ["CC-2026-003"]),
    ["invalid:change_log[].change_control_ref"])
inv(R, "change_control_ref invalid with another change missing its reference: invalid_input",
    [*chg("CHG-001", "change_control_ref", None), *chg("CHG-002", "change_control_ref", False)],
    ["invalid:change_log[].change_control_ref"])
v1_case(R)

# ---------------------------------------------------------------- CS-PR-01 (730 days)
interval_cases("CS-PR-01", "periodic_review.last_date", "periodic_review_interval_days", 730, {
    "baseline": "2027-11-01", "baseline_plus_1": "2027-11-02",
    "L_at": "2024-06-30", "L_over": "2024-06-29", "L_below": "2024-07-01",
    "eval_minus_1": "2026-06-29", "eval_plus_1": "2026-07-01",
    "op_default": "2026-01-14", "eval_plus_n": "2028-06-29", "leap": "2026-02-28", "op_min": "0003-01-01",
    "p1_baseline": "2025-11-02", "p_max": "2125-10-08"})

# ---------------------------------------------------------------- CS-AC-01
R = "CS-AC-01"
AU, AN = "security.authentication_required", "security.anonymous_access_enabled"
case(R, "Compliant system: authentication required, no anonymous access", outcome=C, covers=["step:2", "step:3"])
case(R, "Authentication not required", outcome=NC, fm=[AU], patch=[rep(AU, False)], covers=["step:2", "step:3"])
case(R, "Anonymous access enabled", outcome=NC, fm=[AN], patch=[rep(AN, True)], covers=["step:2", "step:3"])
case(R, "Both: sorted", outcome=NC, fm=[AN, AU], patch=[rep(AU, False), rep(AN, True)], covers=["step:2", "step:3"])
bool_invalid(R, AU)
bool_invalid(R, AN)
v1_case(R)

# ---------------------------------------------------------------- CS-AC-02
R = "CS-AC-02"
case(R, "Compliant system: active users within approval (qa.reviewer holds fewer roles than approved); disabled "
        "op.former without approval ignored", outcome=C, covers=["step:2", "step:3", "step:4"])
case(R, "op.anna holds qa_reviewer, not approved", outcome=NC, fm=["op.anna"],
     patch=user("op.anna", "roles", ["operator", "qa_reviewer"]), covers=["step:2", "step:3", "step:4"])
case(R, "Approval record of op.anna removed: active user without E", outcome=NC, fm=["op.anna"],
     patch=[test("/approved_access/0/user_id", "op.anna"), rm("/approved_access/0")], covers=["step:3", "step:4"])
case(R, "Active user new.user with no roles and no approval record: non_compliant (D7)", outcome=NC, fm=["new.user"],
     patch=[new_user("new.user", roles=[])], covers=["step:3", "step:4"])
case(R, "Active user new.user with no roles and an approval record with no roles: compliant", outcome=C,
     patch=[new_user("new.user", roles=[]), add("/approved_access/-", {"user_id": "new.user", "roles": []})],
     covers=["step:3", "step:4"])
case(R, "Disabled op.former with unapproved roles: ignored", outcome=C,
     patch=user("op.former", "roles", ["operator", "qp", "it_admin"]), covers=["step:2", "step:4"])
case(R, "Approval for an unknown user 'ghost' is ignored", outcome=C,
     patch=[add("/approved_access/-", {"user_id": "ghost", "roles": ["qp"]})], covers=["step:4"])
case(R, "Approval for the disabled op.former is ignored", outcome=C,
     patch=[add("/approved_access/-", {"user_id": "op.former", "roles": []})], covers=["step:4"])
case(R, "Approval keyed 'OP.ANNA' does not match op.anna (exact comparison)", outcome=NC, fm=["op.anna"],
     patch=appr("op.anna", "user_id", "OP.ANNA"), covers=["step:2", "step:3", "step:4"])
case(R, "approved_access empty: every active user is a finding, sorted", outcome=NC,
     fm=["it.admin", "lab.viewer", "op.anna", "qa.reviewer", "qp.marc"], patch=[rep("approved_access", [])],
     covers=["step:3", "step:4"])
case(R, "lab.viewer holds viewer and operator; op.anna without approval: sorted", outcome=NC,
     fm=["lab.viewer", "op.anna"],
     patch=[*user("lab.viewer", "roles", ["viewer", "operator"]), test("/approved_access/0/user_id", "op.anna"),
            rm("/approved_access/0")], covers=["step:3", "step:4"])
case(R, "Duplicate role values in users[].roles are a set (V5)", outcome=C,
     patch=user("op.anna", "roles", ["operator", "operator"]), covers=["step:4"])
case(R, "Unnamed field roles[].permissions malformed: ignored (V1: only role_id named)", outcome=C,
     patch=role("viewer", "permissions", ["superuser"]), covers=["v1:unlisted_ignored"])
users_roles_invalids(R, ["user_id", "status", "roles"], ["role_id"])
inv(R, "approved_access null", [rep("approved_access", None)], ["invalid:approved_access"])
inv(R, "approved_access missing", [rm("approved_access")], ["invalid:approved_access"])
inv(R, "approved_access element is a string", [add("/approved_access/-", "op.anna")], ["invalid:approved_access"])
inv(R, "approved_access[].user_id missing", [add("/approved_access/-", {"roles": []})],
    ["invalid:approved_access[].user_id"])
inv(R, "approved_access[].user_id empty", appr("qp.marc", "user_id", ""), ["invalid:approved_access[].user_id"])
inv(R, "Duplicate approved_access user_id op.anna (V6)", [add("/approved_access/-", {"user_id": "op.anna", "roles": []})],
    ["invalid:approved_access[].user_id", "v6:approved_access"])
inv(R, "approved_access[].roles null", appr("qp.marc", "roles", None), ["invalid:approved_access[].roles"])
inv(R, "approved_access[].roles element integer", appr("qp.marc", "roles", [2]), ["invalid:approved_access[].roles"])
inv(R, "approved_access[].roles references unknown role 'ghost' (V7)", appr("qp.marc", "roles", ["qp", "ghost"]),
    ["invalid:approved_access[].roles", "v7:approved_access"])
inv(R, "Approval for unknown user referencing unknown role: still invalid (V7 on every element)",
    [add("/approved_access/-", {"user_id": "ghost", "roles": ["nobody"]})],
    ["invalid:approved_access[].roles", "v7:approved_access"])
case(R, "Unnamed field users[].shared malformed: ignored (V1)", outcome=C, patch=user("op.anna", "shared", 3),
     covers=["v1:unlisted_ignored"])
v1_case(R)

# ---------------------------------------------------------------- CS-AC-03
R = "CS-AC-03"
case(R, "Compliant system: shared lab.viewer holds read-only permissions", outcome=C, covers=["step:2", "step:3"])
case(R, "Role viewer gains create_record: lab.viewer non-read-only", outcome=NC, fm=["lab.viewer"],
     patch=role_add_perm("viewer", "create_record"), covers=["step:2", "step:3"])
case(R, "lab.viewer also holds operator (sign, create)", outcome=NC, fm=["lab.viewer"],
     patch=user("lab.viewer", "roles", ["viewer", "operator"]), covers=["step:2", "step:3"])
case(R, "Shared lab.viewer disabled with operator: ignored", outcome=C,
     patch=[*user("lab.viewer", "status", "disabled"), *user("lab.viewer", "roles", ["operator"])],
     covers=["step:2", "step:3"])
case(R, "Shared lab.viewer with no roles: compliant", outcome=C, patch=user("lab.viewer", "roles", []),
     covers=["step:2", "step:3"])
case(R, "Non-shared op.anna with GMP permissions: not this check", outcome=C, covers=["step:2"])
case(R, "op.anna becomes shared (operator role): finding", outcome=NC, fm=["op.anna"],
     patch=user("op.anna", "shared", True), covers=["step:2", "step:3"])
case(R, "Two shared accounts with non-read-only permissions: sorted", outcome=NC, fm=["it.admin", "lab.viewer"],
     patch=[*user("it.admin", "shared", True), *role_add_perm("viewer", "delete_record")], covers=["step:2", "step:3"])
case(R, "Role viewer gains manage_users (admin, not read-only): finding", outcome=NC, fm=["lab.viewer"],
     patch=role_add_perm("viewer", "manage_users"), covers=["step:2", "step:3"])
users_roles_invalids(R, ["user_id", "status", "shared", "roles"], ["role_id", "permissions"])
case(R, "Unnamed field users[].person_ids empty: ignored (V1, V4 applies only when named)", outcome=C,
     patch=user("op.anna", "person_ids", []), covers=["v1:unlisted_ignored"])
v1_case(R)

# ---------------------------------------------------------------- CS-AC-04 (recommendation)
R = "CS-AC-04"
case(R, "Compliant system: no active user is both administrator and GMP user", outcome=C, covers=["step:2", "step:3"])
case(R, "Role operator gains manage_users: op.anna (op.former disabled ignored)", outcome=RNM, fr=["op.anna"],
     patch=role_add_perm("operator", "manage_users"), covers=["step:2", "step:3"])
case(R, "Role it_admin gains approve_record: it.admin", outcome=RNM, fr=["it.admin"],
     patch=role_add_perm("it_admin", "approve_record"), covers=["step:2", "step:3"])
case(R, "qa.reviewer also holds it_admin", outcome=RNM, fr=["qa.reviewer"],
     patch=user("qa.reviewer", "roles", ["qa_reviewer", "it_admin"]), covers=["step:2", "step:3"])
case(R, "Three users: sorted", outcome=RNM, fr=["it.admin", "op.anna", "qa.reviewer"],
     patch=[*role_add_perm("it_admin", "approve_record"), *role_add_perm("operator", "configure_system"),
            *user("qa.reviewer", "roles", ["qa_reviewer", "it_admin"])], covers=["step:2", "step:3"])
case(R, "Role operator gains edit_audit_trail (not in admin_permissions): compliant here", outcome=C,
     patch=role_add_perm("operator", "edit_audit_trail"), covers=["step:2", "step:3"])
case(R, "Role operator gains sign_on_behalf (not in admin_permissions): compliant here", outcome=C,
     patch=role_add_perm("operator", "sign_on_behalf"), covers=["step:2", "step:3"])
case(R, "Disabled op.former holds operator and it_admin: ignored", outcome=C,
     patch=user("op.former", "roles", ["operator", "it_admin"]), covers=["step:2", "step:3"])
case(R, "it.admin also holds viewer (read-only is not GMP)", outcome=C,
     patch=user("it.admin", "roles", ["it_admin", "viewer"]), covers=["step:2"])
users_roles_invalids(R, ["user_id", "status", "roles"], ["role_id", "permissions"])
v1_case(R)

# ---------------------------------------------------------------- CS-AC-05
R = "CS-AC-05"
AE, AD = "security.access_change_events_logged", "security.account_deletion_possible"
case(R, "Compliant system: all events logged, deletion possible and logged", outcome=C,
     covers=["step:2", "step:3", "step:4"])
case(R, "authorisation_changed not logged", outcome=NC, fm=["authorisation_changed"],
     patch=[rep(AE, ["account_created", "account_disabled", "account_deleted", "password_reset"])],
     covers=["step:3", "step:4"])
case(R, "Deletion possible, account_deleted not logged", outcome=NC, fm=["account_deleted"],
     patch=[rep(AE, ["account_created", "authorisation_changed", "account_disabled"])], covers=["step:2", "step:4"])
case(R, "Deletion not possible, account_deleted not logged: compliant", outcome=C,
     patch=[rep(AD, False), rep(AE, ["account_created", "authorisation_changed", "account_disabled"])],
     covers=["step:2", "step:4"])
case(R, "password_reset not required: compliant without it", outcome=C,
     patch=[rep(AE, ["account_created", "authorisation_changed", "account_disabled", "account_deleted"])],
     covers=["step:4"])
case(R, "Empty list, deletion not possible: three findings, sorted", outcome=NC,
     fm=["account_created", "account_disabled", "authorisation_changed"], patch=[rep(AD, False), rep(AE, [])],
     covers=["step:2", "step:3", "step:4"])
case(R, "Empty list, deletion possible: four findings, sorted", outcome=NC,
     fm=["account_created", "account_deleted", "account_disabled", "authorisation_changed"], patch=[rep(AE, [])],
     covers=["step:2", "step:3", "step:4"])
case(R, "Duplicates are a set (V5)", outcome=C,
     patch=[rep(AE, ["account_created", "account_created", "authorisation_changed", "account_disabled",
                     "account_deleted"])], covers=["step:4"])
vocab_list_invalid(R, AE, ["account_created", "authorisation_changed", "account_disabled", "account_deleted"])
bool_invalid(R, AD)
v1_case(R)

# ---------------------------------------------------------------- CS-AC-06 (recommendation, parameter)
R = "CS-AC-06"
TO, UD = "security.session_inactivity_timeout_minutes", "security.timeout_user_can_disable"
P = "max_inactivity_timeout_minutes"   # 15
case(R, "Compliant system: time-out 10, limit 15", outcome=C, covers=["step:2", "step:3", "step:4"])
case(R, "Time-out 14: below the limit", outcome=C, patch=[rep(TO, 14)], covers=["step:4", f"limit:{P}:below"])
case(R, "Time-out 15: at the limit", outcome=C, patch=[rep(TO, 15)], covers=["step:4", f"limit:{P}:at"])
case(R, "Time-out 16: one over the limit", outcome=RNM, fr=[TO], patch=[rep(TO, 16)],
     covers=["step:2", "step:4", f"limit:{P}:above"])
case(R, "No time-out (null)", outcome=RNM, fr=[TO], patch=[rep(TO, None)], covers=["step:2", f"null_allowed:{TO}"])
case(R, "Time-out key missing (= null)", outcome=RNM, fr=[TO], patch=[rm(TO)], covers=["step:2", f"null_allowed:{TO}"])
case(R, "User can disable the time-out", outcome=RNM, fr=[UD], patch=[rep(UD, True)], covers=["step:3", "step:4"])
case(R, "Both findings: sorted", outcome=RNM, fr=[TO, UD], patch=[rep(TO, None), rep(UD, True)],
     covers=["step:2", "step:3", "step:4"])
case(R, "Time-out 1: lowest valid value", outcome=C, patch=[rep(TO, 1)], covers=["step:4", f"bound:{TO}:min_ok"])
inv(R, "Time-out 0: below the lower bound", [rep(TO, 0)], [f"invalid:{TO}", f"bound:{TO}:min_bad"])
inv(R, "Time-out 10.0 (float)", [rep(TO, 10.0)], [f"invalid:{TO}"])
inv(R, "Time-out '10' (string)", [rep(TO, "10")], [f"invalid:{TO}"])
bool_invalid(R, UD)
inv(R, "Time-out 0 and parameter absent: invalid_input (E2 before E3)", [rep(TO, 0)], [f"invalid:{TO}", "e2:before_e3"],
    pdrop=[P])
case(R, "No time-out and parameter absent: parameter_missing (E3 before step 2)", outcome=PM, patch=[rep(TO, None)],
     pdrop=[P], covers=["step:1", f"param:{P}:missing"])
param_cases(R, P, 1, 525600, at_min=([rep(TO, 1)], C, {}), at_max=([rep(TO, 525600)], C, {}))
case(R, f"{P} = 525600 with time-out 525601: recommendation_not_met", outcome=RNM, fr=[TO], patch=[rep(TO, 525601)],
     pset={P: 525600}, covers=["step:2", f"limit:{P}:above"])
case(R, f"{P} = 1 with time-out 2: recommendation_not_met", outcome=RNM, fr=[TO], patch=[rep(TO, 2)], pset={P: 1},
     covers=["step:2"])
v1_case(R)

# ---------------------------------------------------------------- CS-PW-01
R = "CS-PW-01"
case(R, "Compliant system: all user ids unique (case-insensitive)", outcome=C, covers=["step:2", "step:3", "step:4"])
case(R, "Disabled OP.ANNA collides with op.anna (IC-08, IC-09): both, sorted by code point", outcome=NC,
     fm=["OP.ANNA", "op.anna"], patch=[new_user("OP.ANNA", status="disabled", person_ids=["P020"])],
     covers=["step:2", "step:3", "step:4"])
case(R, "Exact duplicate op.anna: a finding, not invalid_input (V6 exception); value listed once", outcome=NC,
     fm=["op.anna"], patch=[new_user("op.anna", status="disabled")], covers=["step:3", "step:4", "v6:users"])
case(R, "Three accounts in one collision group: OP.ANNA, Op.Anna, op.anna", outcome=NC,
     fm=["OP.ANNA", "Op.Anna", "op.anna"],
     patch=[new_user("OP.ANNA", status="disabled"), new_user("Op.Anna")], covers=["step:2", "step:3", "step:4"])
case(R, "Two collision groups: all four values, sorted", outcome=NC, fm=["IT.Admin", "OP.ANNA", "it.admin", "op.anna"],
     patch=[new_user("OP.ANNA", status="disabled"), new_user("IT.Admin")], covers=["step:2", "step:3", "step:4"])
case(R, "Non-ASCII letters are not folded: 'Ärzt' and 'ärzt' do not collide", outcome=C,
     patch=[new_user("Ärzt"), new_user("ärzt")], covers=["step:2", "step:4"])
case(R, "No trimming: 'op.anna ' (trailing space) does not collide with op.anna", outcome=C,
     patch=[new_user("op.anna ")], covers=["step:2", "step:4"])
case(R, "users empty (allowed): no collision", outcome=C, patch=[rep("users", [])], covers=["step:4"])
case(R, "Disabled accounts only colliding with each other: still a finding (IC-08)", outcome=NC,
     fm=["OP.FORMER", "op.former"], patch=[new_user("OP.FORMER", status="disabled")], covers=["step:3", "step:4"])
scope_cases(R, PW_SCOPE[:4], ([rep("users", None)], "users null"))
inv(R, "users null", [rep("users", None)], ["invalid:users"])
inv(R, "users missing", [rm("users")], ["invalid:users"])
inv(R, "users element is a string", [add("/users/-", "op.anna")], ["invalid:users"])
inv(R, "users[].user_id missing", user("qa.reviewer", "user_id", remove=True), ["invalid:users[].user_id"])
inv(R, "users[].user_id empty", user("qa.reviewer", "user_id", ""), ["invalid:users[].user_id"])
inv(R, "users[].user_id integer", user("qa.reviewer", "user_id", 12), ["invalid:users[].user_id"])
case(R, "Unnamed fields users[].status and users[].roles malformed (unknown role): ignored (V1; V7 not run)",
     outcome=C, patch=[*user("op.anna", "status", "bogus"), *user("op.anna", "roles", ["ghost"])],
     covers=["v1:unlisted_ignored"])
case(R, "security.password_authentication external: CS-PW-01 has no such condition, still applies", outcome=NC,
     fm=["OP.ANNA", "op.anna"], patch=[rep(PWAUTH, "external"), new_user("OP.ANNA", status="disabled")],
     covers=["step:4"])
v1_case(R)

# ---------------------------------------------------------------- CS-PW-02
R = "CS-PW-02"
PA, CI = "max_password_age_days", "credential_review_interval_days"     # 90, 180
AGE, CR = "security.password_max_age_days", "credential_review.last_date"
F2 = ["credential_review.last_date", "security.password_max_age_days"]
OVERDUE = [rep(CR, "2025-12-01")]   # + 180 = 2026-05-30 < 2026-06-30
case(R, "Compliant system: expiry 60 <= 90", outcome=C, covers=["step:3"])
case(R, "Expiry 89: below the maximum", outcome=C, patch=[rep(AGE, 89)], covers=["step:3", f"limit:{PA}:below"])
case(R, "Expiry 90: at the maximum", outcome=C, patch=[rep(AGE, 90)], covers=["step:3", f"limit:{PA}:at"])
case(R, "Expiry 90 at the maximum with an overdue credential review: compliant (step 3 decides)", outcome=C,
     patch=[rep(AGE, 90), *OVERDUE], covers=["step:3", f"limit:{PA}:at"])
case(R, "Expiry 91 (one over) with a current credential review (due 2026-09-28): compliant (D6a)", outcome=C,
     patch=[rep(AGE, 91)], covers=["step:4", "step:5", "step:6", f"limit:{PA}:above",
                                   "d6a:longer_expiry_current_review"])
case(R, "Expiry 91 (one over) with an overdue credential review (due 2026-05-30): non_compliant", outcome=NC, fm=F2,
     patch=[rep(AGE, 91), *OVERDUE], covers=["step:7", f"limit:{PA}:above"])
case(R, "D6a: expiry 3650 days (10 years, longer than the maximum) with a timely periodic credential check: compliant",
     outcome=C, patch=[rep(AGE, 3650)], covers=["step:4", "step:5", "step:6", "d6a:longer_expiry_current_review"])
case(R, "Expiry 3650 with an overdue credential check: non_compliant", outcome=NC, fm=F2,
     patch=[rep(AGE, 3650), *OVERDUE], covers=["step:7"])
case(R, "Passwords never expire (null) with a current credential check: compliant (D6a)", outcome=C,
     patch=[rep(AGE, None)], covers=["step:4", "step:6", f"null_allowed:{AGE}"])
case(R, "Expiry key missing (= null, never expires) with a current check: compliant", outcome=C, patch=[rm(AGE)],
     covers=["step:4", "step:6", f"null_allowed:{AGE}"])
case(R, "Never expires with an overdue check (N3 variant): non_compliant", outcome=NC, fm=F2,
     patch=[rep(AGE, None), *OVERDUE], covers=["step:4", "step:7"])
case(R, "Never expires, last check 2026-01-01: due 2026-06-30 == evaluation_date: compliant", outcome=C,
     patch=[rep(AGE, None), rep(CR, "2026-01-01")], covers=["step:6", f"limit:{CI}:at"])
case(R, "Never expires, last check 2025-12-31: due 2026-06-29: non_compliant", outcome=NC, fm=F2,
     patch=[rep(AGE, None), rep(CR, "2025-12-31")], covers=["step:7", f"limit:{CI}:above"])
case(R, "Never expires, last check 2026-01-02: due 2026-07-01: compliant", outcome=C,
     patch=[rep(AGE, None), rep(CR, "2026-01-02")], covers=["step:6", f"limit:{CI}:below"])
case(R, "Never expires, never checked: base operational_since 2024-01-15, due 2024-07-13: non_compliant", outcome=NC,
     fm=F2, patch=[rep(AGE, None), rep(CR, None)], covers=["step:5", "step:7", "ic06:base_operational_since",
                                                           f"null_allowed:{CR}"])
case(R, "Never expires, never checked, operational_since 2026-01-01: due 2026-06-30: compliant", outcome=C,
     patch=[rep(AGE, None), rep(CR, None), rep("system.operational_since", "2026-01-01")],
     covers=["step:5", "step:6", "ic06:base_operational_since"])
case(R, "Never expires, never checked, operational_since 2025-12-31: due 2026-06-29: non_compliant", outcome=NC,
     fm=F2, patch=[rep(AGE, None), rep(CR, None), rep("system.operational_since", "2025-12-31")],
     covers=["step:5", "step:7", "ic06:base_operational_since"])
case(R, "Never expires, check 2025-12-31 before operational_since 2026-02-01 still the base: due 2026-06-29",
     outcome=NC, fm=F2, patch=[rep(AGE, None), rep(CR, "2025-12-31"), rep("system.operational_since", "2026-02-01")],
     covers=["step:5", "step:7", "ic06:base_before_operational_since"])
case(R, "Never expires, check 2026-01-02 before operational_since 2026-02-01: due 2026-07-01: compliant", outcome=C,
     patch=[rep(AGE, None), rep(CR, "2026-01-02"), rep("system.operational_since", "2026-02-01")],
     covers=["step:6", "ic06:base_before_operational_since"])
case(R, "Never expires, operational_since 2026-07-01 after evaluation_date: not_applicable (IC-06, step 4)",
     outcome=NA, patch=[rep(AGE, None), rep("system.operational_since", "2026-07-01")],
     covers=["step:4", "ic06:not_applicable"])
case(R, "Expiry 91, operational_since after evaluation_date: not_applicable", outcome=NA,
     patch=[rep(AGE, 91), rep("system.operational_since", "2026-07-01")], covers=["step:4", "ic06:not_applicable"])
case(R, "Expiry 60 within the maximum, operational_since after evaluation_date: compliant (step 3 before step 4)",
     outcome=C, patch=[rep("system.operational_since", "2026-07-01")], covers=["step:3", "precedence:step3_before_ic06"])
case(R, "Never expires, operational_since after evaluation_date, parameter absent: parameter_missing "
        "(E3 in step 2 before step 4)", outcome=PM, patch=[rep(AGE, None), rep("system.operational_since", "2026-07-01")],
     pdrop=[CI], covers=["step:2", "precedence:e3_before_ic06", f"param:{CI}:missing"])
case(R, "Never expires, operational_since equal to evaluation_date, never checked: due 2026-12-27: compliant",
     outcome=C, patch=[rep(AGE, None), rep(CR, None), rep("system.operational_since", EVAL)],
     covers=["step:6", "ic06:at_operational_since"])
case(R, "Never expires, last check equal to evaluation_date: valid, due 2026-12-27: compliant", outcome=C,
     patch=[rep(AGE, None), rep(CR, EVAL)], covers=["step:1", "step:6", "future_date:at"])
inv(R, "Last check 2026-07-01 after evaluation_date: invalid_input (step 1)", [rep(CR, "2026-07-01")],
    ["future_date:invalid", f"invalid:{CR}"])
inv(R, "Last check after evaluation_date, expiry 60 within the maximum: still invalid_input (step 1 before step 3)",
    [rep(AGE, 60), rep(CR, "2026-07-01")], ["future_date:invalid"])
inv(R, "Last check after evaluation_date and parameters absent: invalid_input (step 1 before E3)",
    [rep(CR, "2026-07-01")], ["future_date:invalid", "precedence:future_before_e3"], params={})
inv(R, "Last check after evaluation_date and operational_since after evaluation_date: invalid_input (step 1 first)",
    [rep(AGE, None), rep(CR, "2026-07-02"), rep("system.operational_since", "2026-07-01")], ["future_date:invalid"])
inv(R, "Never expires, last check 9999-12-31 = evaluation_date, interval 1: due overflows -> invalid_input",
    [rep(AGE, None), rep(CR, "9999-12-31")], ["step:5", "overflow:invalid"], eval_date="9999-12-31", pset={CI: 1})
case(R, "Expiry 60, last check 9999-12-31 = evaluation_date, interval 1: compliant (step 3 before the overflow)",
     outcome=C, patch=[rep(CR, "9999-12-31")], eval_date="9999-12-31", pset={CI: 1},
     covers=["step:3", "precedence:step3_before_overflow"])
case(R, "Never expires, last check 9999-12-30, interval 1: due 9999-12-31 == evaluation_date: compliant", outcome=C,
     patch=[rep(AGE, None), rep(CR, "9999-12-30")], eval_date="9999-12-31", pset={CI: 1},
     covers=["step:6", "overflow:max_ok"])
case(R, "Expiry 1 (lowest valid)", outcome=C, patch=[rep(AGE, 1)], covers=["step:3", f"bound:{AGE}:min_ok"])
inv(R, "Expiry 0: below the lower bound 1", [rep(AGE, 0)], [f"invalid:{AGE}", f"bound:{AGE}:min_bad"])
inv(R, "Expiry 60.0 (float)", [rep(AGE, 60.0)], [f"invalid:{AGE}"])
inv(R, "Expiry '60' (string)", [rep(AGE, "60")], [f"invalid:{AGE}"])
inv(R, "Expiry false (boolean)", [rep(AGE, False)], [f"invalid:{AGE}"])
date_invalid(R, CR, nullable=True)
date_invalid(R, "system.operational_since", nullable=False)
eval_invalid(R)
inv(R, "Expiry 60 within the maximum but operational_since null: invalid_input (E2 validates every listed input)",
    [rep("system.operational_since", None)], ["invalid:system.operational_since"])
inv(R, "Expiry 0 and parameters absent: invalid_input (E2 before E3)", [rep(AGE, 0)], [f"invalid:{AGE}",
                                                                                       "e2:before_e3"], params={})
for p in (PA, CI):
    case(R, f"{p} absent, expiry 60 within the fixture maximum: parameter_missing (both required, step 2)",
         outcome=PM, pdrop=[p], covers=["step:2", f"param:{p}:missing"])
case(R, "Both parameters absent: parameter_missing", outcome=PM, params={},
     covers=["step:2", f"param:{PA}:missing", f"param:{CI}:missing"])
case(R, f"{PA} = 0 (invalid) and {CI} absent: invalid_input (present-and-invalid before absent, E3)", outcome=INV,
     pset={PA: 0}, pdrop=[CI], covers=["step:2", f"param:{PA}:below_min", "e3:invalid_before_missing"])
case(R, f"{CI} = 36501 (invalid) and {PA} absent: invalid_input (E3)", outcome=INV, pset={CI: 36501}, pdrop=[PA],
     covers=["step:2", f"param:{CI}:above_max", "e3:invalid_before_missing"])
for p in (PA, CI):
    for v, tag, d in [(0, "below_min", "0"), (36501, "above_max", "36501"), (float(PARAMS[p]), "wrong_type", "float"),
                      (str(PARAMS[p]), "wrong_type", "string"), (True, "wrong_type", "boolean true")]:
        case(R, f"{p} = {v!r} ({d}): invalid_input (V8)", outcome=INV, pset={p: v}, covers=["step:2",
                                                                                           f"param:{p}:{tag}"])
case(R, f"{PA} = 1 (range minimum) with expiry 1: compliant", outcome=C, patch=[rep(AGE, 1)], pset={PA: 1},
     covers=["step:3", f"param:{PA}:min"])
case(R, f"{PA} = 1 with expiry 2 and a current check: compliant via the check", outcome=C, patch=[rep(AGE, 2)],
     pset={PA: 1}, covers=["step:6"])
case(R, f"{PA} = 36500 (range maximum) with expiry 36500: compliant", outcome=C, patch=[rep(AGE, 36500)],
     pset={PA: 36500}, covers=["step:3", f"param:{PA}:max"])
case(R, f"{PA} = 36500 with expiry 36501 and an overdue check: non_compliant", outcome=NC, fm=F2,
     patch=[rep(AGE, 36501), *OVERDUE], pset={PA: 36500}, covers=["step:7"])
case(R, f"{CI} = 1 (range minimum), never expires, last check 2026-06-29: due 2026-06-30: compliant", outcome=C,
     patch=[rep(AGE, None), rep(CR, "2026-06-29")], pset={CI: 1}, covers=["step:6", f"param:{CI}:min"])
case(R, f"{CI} = 36500 (range maximum), never expires, never checked: due 2123-12-22: compliant", outcome=C,
     patch=[rep(AGE, None), rep(CR, None)], pset={CI: 36500}, covers=["step:6", f"param:{CI}:max"])
case(R, "Export contains company_parameters but none supplied with the run: parameter_missing", outcome=PM,
     params={}, patch=[add("/company_parameters", copy.deepcopy(PARAMS))],
     covers=[f"param:{PA}:missing", "call:export_company_parameters_ignored"])
scope_cases(R, PW_SCOPE, ([rep(AGE, 0)], "password_max_age_days 0"), has_params=True)
v1_case(R)

# ---------------------------------------------------------------- CS-PW-03 .. CS-PW-05 (parameter comparisons)
R = "CS-PW-03"
ML, P = "security.password_min_length", "min_password_length"   # 12 vs 10
case(R, "Compliant system: minimum length 12 >= 10", outcome=C, covers=["step:2"])
case(R, "Length 11: above the minimum", outcome=C, patch=[rep(ML, 11)], covers=["step:2", f"limit:{P}:above"])
case(R, "Length 10: at the minimum", outcome=C, patch=[rep(ML, 10)], covers=["step:2", f"limit:{P}:at"])
case(R, "Length 9: one below the minimum", outcome=NC, fm=[ML], patch=[rep(ML, 9)], covers=["step:3", f"limit:{P}:below"])
case(R, "Length 0 (lowest valid config value)", outcome=NC, fm=[ML], patch=[rep(ML, 0)],
     covers=["step:3", f"bound:{ML}:min_ok"])
inv(R, "Length -1: below the lower bound 0", [rep(ML, -1)], [f"invalid:{ML}", f"bound:{ML}:min_bad"])
inv(R, "Length 12.0 (float)", [rep(ML, 12.0)], [f"invalid:{ML}"])
inv(R, "Length '12' (string)", [rep(ML, "12")], [f"invalid:{ML}"])
inv(R, "Length null (not allowed)", [rep(ML, None)], [f"invalid:{ML}"])
inv(R, "Length missing (= null, not allowed)", [rm(ML)], [f"invalid:{ML}"])
inv(R, "Length null and parameter absent: invalid_input (E2 before E3)", [rep(ML, None)], [f"invalid:{ML}",
                                                                                          "e2:before_e3"], pdrop=[P])
case(R, "Length 9 and parameter absent: parameter_missing", outcome=PM, patch=[rep(ML, 9)], pdrop=[P],
     covers=["step:1", f"param:{P}:missing"])
param_cases(R, P, 1, 1024, at_min=([rep(ML, 1)], C, {}), at_max=([rep(ML, 1024)], C, {}))
case(R, f"{P} = 1024 with length 1023: non_compliant", outcome=NC, fm=[ML], patch=[rep(ML, 1023)], pset={P: 1024},
     covers=["step:3", f"limit:{P}:below"])
case(R, f"{P} = 1 with length 0: non_compliant", outcome=NC, fm=[ML], patch=[rep(ML, 0)], pset={P: 1}, covers=["step:3"])
case(R, "Unlisted parameter credential_review_interval_days = 0 (invalid) and max_password_age_days absent: "
        "not read by CS-PW-03", outcome=C, pset={"credential_review_interval_days": 0}, pdrop=["max_password_age_days"],
     covers=["step:2", "v1:unlisted_ignored"])
scope_cases(R, PW_SCOPE, ([rep(ML, -1)], "password_min_length -1"), has_params=True)
v1_case(R)

R = "CS-PW-04"
CC, P = "security.password_character_classes_required", "min_password_character_classes"   # 3 vs 3
case(R, "Compliant system: 3 classes, minimum 3 (at)", outcome=C, covers=["step:2", f"limit:{P}:at"])
case(R, "4 classes: above the minimum", outcome=C, patch=[rep(CC, 4)], covers=["step:2", f"limit:{P}:above",
                                                                             f"bound:{CC}:max_ok"])
case(R, "2 classes: one below the minimum", outcome=NC, fm=[CC], patch=[rep(CC, 2)], covers=["step:3", f"limit:{P}:below"])
case(R, "0 classes (lowest valid config value)", outcome=NC, fm=[CC], patch=[rep(CC, 0)],
     covers=["step:3", f"bound:{CC}:min_ok"])
inv(R, "-1 classes: below the range 0..4", [rep(CC, -1)], [f"invalid:{CC}", f"bound:{CC}:min_bad"])
inv(R, "5 classes: above the range 0..4", [rep(CC, 5)], [f"invalid:{CC}", f"bound:{CC}:max_bad"])
inv(R, "3.0 classes (float)", [rep(CC, 3.0)], [f"invalid:{CC}"])
inv(R, "null classes", [rep(CC, None)], [f"invalid:{CC}"])
inv(R, "Classes missing", [rm(CC)], [f"invalid:{CC}"])
inv(R, "5 classes and parameter absent: invalid_input (E2 before E3)", [rep(CC, 5)], [f"invalid:{CC}", "e2:before_e3"],
    pdrop=[P])
param_cases(R, P, 1, 4, at_min=([rep(CC, 1)], C, {}), at_max=([rep(CC, 4)], C, {}))
case(R, f"{P} = 1 with 0 classes: non_compliant", outcome=NC, fm=[CC], patch=[rep(CC, 0)], pset={P: 1},
     covers=["step:3", f"limit:{P}:below"])
case(R, f"{P} = 4 with 3 classes: non_compliant", outcome=NC, fm=[CC], pset={P: 4}, covers=["step:3", f"limit:{P}:below"])
scope_cases(R, PW_SCOPE, ([rep(CC, 5)], "password_character_classes_required 5"), has_params=True)
v1_case(R)

R = "CS-PW-05"
LT, P = "security.lockout_threshold", "max_failed_login_attempts"   # 3 vs 5
case(R, "Compliant system: lockout after 3, maximum 5", outcome=C, covers=["step:3"])
case(R, "Lockout after 4: below the maximum", outcome=C, patch=[rep(LT, 4)], covers=["step:3", f"limit:{P}:below"])
case(R, "Lockout after 5: at the maximum", outcome=C, patch=[rep(LT, 5)], covers=["step:3", f"limit:{P}:at"])
case(R, "Lockout after 6: one over the maximum", outcome=NC, fm=[LT], patch=[rep(LT, 6)],
     covers=["step:2", f"limit:{P}:above"])
case(R, "No lockout (null): non_compliant (D6b)", outcome=NC, fm=[LT], patch=[rep(LT, None)],
     covers=["step:2", f"null_allowed:{LT}"])
case(R, "Lockout key missing (= null, no lockout): non_compliant", outcome=NC, fm=[LT], patch=[rm(LT)],
     covers=["step:2", f"null_allowed:{LT}"])
case(R, "Lockout after 1 (lowest valid)", outcome=C, patch=[rep(LT, 1)], covers=["step:3", f"bound:{LT}:min_ok"])
inv(R, "Lockout 0: below the lower bound 1", [rep(LT, 0)], [f"invalid:{LT}", f"bound:{LT}:min_bad"])
inv(R, "Lockout 3.0 (float)", [rep(LT, 3.0)], [f"invalid:{LT}"])
inv(R, "Lockout '3' (string)", [rep(LT, "3")], [f"invalid:{LT}"])
inv(R, "Lockout true (boolean)", [rep(LT, True)], [f"invalid:{LT}"])
inv(R, "Lockout 0 and parameter absent: invalid_input (E2 before E3)", [rep(LT, 0)], [f"invalid:{LT}", "e2:before_e3"],
    pdrop=[P])
case(R, "No lockout and parameter absent: parameter_missing (E3 before step 2)", outcome=PM, patch=[rep(LT, None)],
     pdrop=[P], covers=["step:1", f"param:{P}:missing"])
param_cases(R, P, 1, 1000, at_min=([rep(LT, 1)], C, {}), at_max=([rep(LT, 1000)], C, {}))
case(R, f"{P} = 1 with lockout 2: non_compliant", outcome=NC, fm=[LT], patch=[rep(LT, 2)], pset={P: 1},
     covers=["step:2", f"limit:{P}:above"])
case(R, f"{P} = 1000 with lockout 1001: non_compliant", outcome=NC, fm=[LT], patch=[rep(LT, 1001)], pset={P: 1000},
     covers=["step:2", f"limit:{P}:above"])
scope_cases(R, PW_SCOPE, ([rep(LT, 0)], "lockout_threshold 0"), has_params=True)
v1_case(R)

# ---------------------------------------------------------------- CS-PW-06 / CS-PW-07 (booleans in scope)
for R, path in [("CS-PW-06", "security.failed_logins_logged"), ("CS-PW-07", "security.alert_on_lockout")]:
    case(R, f"Compliant system: {path} true", outcome=C, covers=["step:2"])
    case(R, f"{path} false", outcome=NC, fm=[path], patch=[rep(path, False)], covers=["step:2"])
    case(R, f"{path} false, external password authentication: not_applicable (IC-10)", outcome=NA,
         patch=[rep(path, False), rep(PWAUTH, "external")], covers=["step:1", "na:cond5"])
    bool_invalid(R, path)
    scope_cases(R, PW_SCOPE, ([rep(path, None)], f"{path} null"))
    v1_case(R)

# ---------------------------------------------------------------- CS-PW-10 (180 days, in scope)
interval_cases("CS-PW-10", "credential_review.last_date", "credential_review_interval_days", 180, {
    "baseline": "2026-09-28", "baseline_plus_1": "2026-09-29",
    "L_at": "2026-01-01", "L_over": "2025-12-31", "L_below": "2026-01-02",
    "eval_minus_1": "2026-06-29", "eval_plus_1": "2026-07-01",
    "op_default": "2024-07-13", "eval_plus_n": "2026-12-27", "leap": "2024-08-27", "op_min": "0001-06-30",
    "p1_baseline": "2026-04-02", "p_max": "2126-03-08"})
R = "CS-PW-10"
scope_cases(R, PW_SCOPE, ([rep("credential_review.last_date", "2026-02-30")], "credential_review.last_date invalid"),
            has_params=True)
case(R, "Passwords never expire: CS-PW-10 does not read the expiry; check current -> compliant", outcome=C,
     due="2026-09-28", patch=[rep("security.password_max_age_days", None)], covers=["step:7"])
case(R, "IC-06 inside scope: external authentication and operational_since after evaluation_date: not_applicable "
        "by E1 (condition 5)", outcome=NA, patch=[rep(PWAUTH, "external"), rep("system.operational_since", "2026-07-01")],
     covers=["na:cond5"])

# ---------------------------------------------------------------- CS-ES-01 .. CS-ES-03 (display fields)
DF = "signatures.display_fields"
for R, missing, keep in [("CS-ES-01", "printed_name", ["user_id", "date", "time", "time_zone", "meaning"]),
                         ("CS-ES-03", "meaning", ["printed_name", "user_id", "date", "time", "time_zone"])]:
    case(R, f"Compliant system: {missing} displayed", outcome=C, covers=["step:2"])
    case(R, f"Display without {missing}", outcome=NC, fm=[missing], patch=[rep(DF, keep)], covers=["step:2"])
    case(R, "Display fields empty", outcome=NC, fm=[missing], patch=[rep(DF, [])], covers=["step:2"])
    case(R, f"Display only [{missing}]: compliant", outcome=C, patch=[rep(DF, [missing])], covers=["step:2"])
    case(R, f"Display with duplicates [{missing}, {missing}, role] (V5)", outcome=C,
         patch=[rep(DF, [missing, missing, "role"])], covers=["step:2"])
    scope_cases(R, [ESIG], ([rep(DF, None)], "display_fields null"))
    case(R, f"Electronic signatures not used and display without {missing}: not_applicable", outcome=NA,
         patch=[rep(ESIG, False), rep(DF, keep)], covers=["na:cond1"])
    vocab_list_invalid(R, DF, [missing])
    v1_case(R)

R = "CS-ES-02"
case(R, "Compliant system: date and time displayed", outcome=C, covers=["step:2", "step:3"])
case(R, "Display without time", outcome=NC, fm=["time"], patch=[rep(DF, ["printed_name", "user_id", "date", "meaning"])],
     covers=["step:2", "step:3"])
case(R, "Display without date", outcome=NC, fm=["date"], patch=[rep(DF, ["printed_name", "time", "meaning"])],
     covers=["step:2", "step:3"])
case(R, "Display without date and time: both, sorted", outcome=NC, fm=["date", "time"],
     patch=[rep(DF, ["printed_name", "time_zone", "meaning"])], covers=["step:2", "step:3"])
case(R, "Display only [date, time]: compliant (time_zone not required here)", outcome=C, patch=[rep(DF, ["time", "date"])],
     covers=["step:2", "step:3"])
scope_cases(R, [ESIG], ([rep(DF, None)], "display_fields null"))
vocab_list_invalid(R, DF, ["date", "time"])
v1_case(R)

# ---------------------------------------------------------------- CS-ES-04 / CS-ES-05 (two booleans)
for R, a, b, bad_a, bad_b in [
        ("CS-ES-04", "signatures.shown_on_screen", "signatures.shown_on_printout", False, False),
        ("CS-ES-05", "signatures.can_be_removed", "signatures.can_be_copied_or_transferred", True, True)]:
    both = sorted([a, b])
    case(R, "Compliant system", outcome=C, covers=["step:2", "step:3"])
    case(R, f"{a} = {bad_a}", outcome=NC, fm=[a], patch=[rep(a, bad_a)], covers=["step:2", "step:3"])
    case(R, f"{b} = {bad_b}", outcome=NC, fm=[b], patch=[rep(b, bad_b)], covers=["step:2", "step:3"])
    case(R, "Both: sorted", outcome=NC, fm=both, patch=[rep(a, bad_a), rep(b, bad_b)], covers=["step:2", "step:3"])
    scope_cases(R, [ESIG], ([rep(a, None)], f"{a} null"))
    bool_invalid(R, a)
    bool_invalid(R, b)
    v1_case(R)

# ---------------------------------------------------------------- CS-ES-06
R = "CS-ES-06"
case(R, "Compliant system: no reassigned account; shared lab.viewer cannot sign", outcome=C,
     covers=["step:2", "step:3", "step:4", "step:5"])
case(R, "Disabled non-shared op.former reassigned to a second person (IC-08)", outcome=NC, fm=["op.former"],
     patch=user("op.former", "person_ids", ["P006", "P021"]), covers=["step:2", "step:4", "step:5"])
case(R, "Active non-shared it.admin (cannot sign) with two persons: finding (whatever its signing rights)",
     outcome=NC, fm=["it.admin"], patch=user("it.admin", "person_ids", ["P004", "P005"]), covers=["step:2", "step:5"])
case(R, "person_ids with a duplicate [P001, P001]: one distinct person (V5)", outcome=C,
     patch=user("op.anna", "person_ids", ["P001", "P001"]), covers=["step:2", "step:5"])
case(R, "person_ids [P006, p006]: two distinct values by exact comparison", outcome=NC, fm=["op.former"],
     patch=user("op.former", "person_ids", ["P006", "p006"]), covers=["step:2", "step:5"])
case(R, "Shared active lab.viewer gains operator (sign)", outcome=NC, fm=["lab.viewer"],
     patch=user("lab.viewer", "roles", ["viewer", "operator"]), covers=["step:3", "step:4", "step:5"])
case(R, "Role viewer gains sign: shared active lab.viewer can sign", outcome=NC, fm=["lab.viewer"],
     patch=role_add_perm("viewer", "sign"), covers=["step:3", "step:5"])
case(R, "Shared lab.viewer disabled with sign: not a finding", outcome=C,
     patch=[*user("lab.viewer", "status", "disabled"), *user("lab.viewer", "roles", ["operator"])],
     covers=["step:3", "step:5"])
case(R, "Shared lab.viewer with many persons, read-only: excluded from step 2 (D4)", outcome=C,
     patch=user("lab.viewer", "person_ids", ["P010", "P011", "P012"]), covers=["step:2", "step:5"])
case(R, "A and B together: union, sorted", outcome=NC, fm=["lab.viewer", "op.former"],
     patch=[*user("op.former", "person_ids", ["P006", "P021"]), *role_add_perm("viewer", "sign")],
     covers=["step:2", "step:3", "step:4", "step:5"])
case(R, "Shared account op.anna (sign via operator) with one person: in B", outcome=NC, fm=["op.anna"],
     patch=user("op.anna", "shared", True), covers=["step:3", "step:5"])
case(R, "Shared lab.viewer (two persons) holding only operator (sign): in B only, shared accounts are excluded from A",
     outcome=NC, fm=["lab.viewer"],
     patch=[*user("lab.viewer", "roles", ["operator"])], covers=["step:4", "step:5"])
scope_cases(R, [ESIG], ([rep("users", None)], "users null"))
users_roles_invalids(R, ["user_id", "person_ids", "shared", "status", "roles"], ["role_id", "permissions"])
case(R, "Unnamed field users[].qualified_person malformed: ignored (V1)", outcome=C,
     patch=user("qp.marc", "qualified_person", "yes"), covers=["v1:unlisted_ignored"])
v1_case(R)

# ---------------------------------------------------------------- CS-ES-07
R = "CS-ES-07"
case(R, "Compliant system: [user_id, password]", outcome=C, covers=["step:2"])
case(R, "One component [password]", outcome=NC, fm=[COMP], patch=[rep(COMP, ["password"])], covers=["step:3"])
case(R, "No components []", outcome=NC, fm=[COMP], patch=[rep(COMP, [])], covers=["step:3"])
case(R, "[user_id, user_id]: one distinct value (V5)", outcome=NC, fm=[COMP], patch=[rep(COMP, ["user_id", "user_id"])],
     covers=["step:3"])
case(R, "[user_id, biometric]: biometric counts as a component (D5)", outcome=C, patch=[rep(COMP, ["user_id", "biometric"])],
     covers=["step:2"])
case(R, "[token, one_time_code]: any two distinct components", outcome=C, patch=[rep(COMP, ["token", "one_time_code"])],
     covers=["step:2"])
case(R, "[password, pin, token]: three components", outcome=C, patch=[rep(COMP, ["password", "pin", "token"])],
     covers=["step:2"])
scope_cases(R, ES_METHOD_SCOPE, ([rep(COMP, None)], "components null"))
case(R, "Biometric method with a single component: not_applicable (CS-ES-12)", outcome=NA,
     patch=[rep(METHOD, "biometric"), rep(COMP, ["biometric"])], covers=["na:cond2"])
vocab_list_invalid(R, COMP, ["user_id", "password"])
case(R, "first_signing_components (unlisted) not a subset of components: ignored (V1)", outcome=C,
     patch=[rep("signatures.first_signing_components", ["token"])], covers=["v1:unlisted_ignored"])
v1_case(R)

# ---------------------------------------------------------------- CS-ES-08
R = "CS-ES-08"
FS, NS = "signatures.first_signing_components", "signatures.non_continuous_signing_components"
case(R, "Compliant system: first and non-continuous signings use all components", outcome=C,
     covers=["step:2", "step:3", "step:4"])
case(R, "First signing only password", outcome=NC, fm=[FS], patch=[rep(FS, ["password"])], covers=["step:3", "step:4"])
case(R, "Non-continuous signing only user_id", outcome=NC, fm=[NS], patch=[rep(NS, ["user_id"])],
     covers=["step:3", "step:4"])
case(R, "Both incomplete: sorted", outcome=NC, fm=[FS, NS], patch=[rep(FS, []), rep(NS, ["password"])],
     covers=["step:3", "step:4"])
case(R, "Components [user_id, password, token]; first all three, non-continuous without token", outcome=NC, fm=[NS],
     patch=[rep(COMP, ["user_id", "password", "token"]), rep(FS, ["token", "password", "user_id"]),
            rep(NS, ["user_id", "password"])], covers=["step:3", "step:4"])
case(R, "Components [user_id, biometric] with both signings complete (D5)", outcome=C,
     patch=[rep(COMP, ["user_id", "biometric"]), rep(FS, ["user_id", "biometric"]), rep(NS, ["biometric", "user_id"])],
     covers=["step:3", "step:4"])
case(R, "Components, first and non-continuous all empty: compliant (interpretation; fails CS-ES-07)", outcome=C,
     patch=[rep(COMP, []), rep(FS, []), rep(NS, [])], covers=["step:3", "step:4"])
case(R, "Duplicates in first signing (V5): compliant", outcome=C, patch=[rep(FS, ["user_id", "password", "password"])],
     covers=["step:4"])
inv(R, "First signing contains token, not in components: invalid_input (step 1)", [rep(FS, ["user_id", "password", "token"])],
    ["extra:subset_first"])
inv(R, "Non-continuous signing contains pin, not in components: invalid_input (step 1)", [rep(NS, ["pin"])],
    ["extra:subset_non_continuous"])
inv(R, "First signing [token] (also incomplete): invalid_input, not non_compliant (step 1 before step 3)",
    [rep(FS, ["token"])], ["extra:subset_first"])
inv(R, "Components empty, first [password]: password not in components -> invalid_input", [rep(COMP, []), rep(FS, ["password"])],
    ["extra:subset_first"])
scope_cases(R, ES_METHOD_SCOPE, ([rep(FS, None)], "first_signing_components null"))
case(R, "Biometric method with first signing outside components: not_applicable (E1 before the step-1 subset check)",
     outcome=NA, patch=[rep(METHOD, "biometric"), rep(FS, ["token"])], covers=["na:cond2", "e1:na_skips_e2"])
vocab_list_invalid(R, COMP, ["user_id", "password"])
vocab_list_invalid(R, FS, ["user_id", "password"])
vocab_list_invalid(R, NS, ["user_id", "password"])
case(R, "subsequent_signing_components (unlisted) outside components: ignored (V1)", outcome=C,
     patch=[rep("signatures.subsequent_signing_components", ["smart_card"])], covers=["v1:unlisted_ignored"])
v1_case(R)

# ---------------------------------------------------------------- CS-ES-09
R = "CS-ES-09"
SS = "signatures.subsequent_signing_components"
case(R, "Compliant system: subsequent signing [password]", outcome=C, covers=["step:2", "step:3"])
case(R, "Subsequent signing [user_id]: not owner-only", outcome=NC, fm=[SS], patch=[rep(SS, ["user_id"])], covers=["step:4"])
case(R, "Subsequent signing empty", outcome=NC, fm=[SS], patch=[rep(SS, [])], covers=["step:4"])
case(R, "Components with pin, subsequent [pin]: compliant", outcome=C,
     patch=[rep(COMP, ["user_id", "password", "pin"]), rep(SS, ["pin"])], covers=["step:3"])
case(R, "Components [user_id, biometric], subsequent [biometric]: compliant (D5)", outcome=C,
     patch=[rep(COMP, ["user_id", "biometric"]), rep(SS, ["biometric"])], covers=["step:3"])
case(R, "Subsequent [token] (possession, not owner-only)", outcome=NC, fm=[SS],
     patch=[rep(COMP, ["user_id", "password", "token"]), rep(SS, ["token"])], covers=["step:4"])
case(R, "Subsequent [smart_card, one_time_code, user_id]: none owner-only", outcome=NC, fm=[SS],
     patch=[rep(COMP, ["user_id", "smart_card", "one_time_code"]), rep(SS, ["smart_card", "one_time_code", "user_id"])],
     covers=["step:4"])
case(R, "Subsequent [token, password]: one owner-only component suffices", outcome=C,
     patch=[rep(COMP, ["user_id", "password", "token"]), rep(SS, ["token", "password"])], covers=["step:3"])
inv(R, "Subsequent [pin] with components [user_id, password]: not a subset -> invalid_input (step 1)", [rep(SS, ["pin"])],
    ["extra:subset_subsequent"])
inv(R, "Subsequent [user_id, token]: token not in components -> invalid_input, not non_compliant",
    [rep(SS, ["user_id", "token"])], ["extra:subset_subsequent"])
scope_cases(R, ES_METHOD_SCOPE, ([rep(SS, None)], "subsequent_signing_components null"))
vocab_list_invalid(R, COMP, ["user_id", "password"])
vocab_list_invalid(R, SS, ["password"])
v1_case(R)

# ---------------------------------------------------------------- CS-ES-10
R = "CS-ES-10"
PR = "security.passwords_retrievable"
case(R, "Compliant system: no sign_on_behalf, passwords not retrievable", outcome=C, covers=["step:2", "step:3"])
case(R, "Unassigned role proxy_signer with sign_on_behalf", outcome=NC, fm=["proxy_signer"],
     patch=[add("/roles/-", {"role_id": "proxy_signer", "permissions": ["sign_on_behalf"]})], covers=["step:2", "step:3"])
case(R, "Passwords retrievable by administrators", outcome=NC, fm=[PR], patch=[rep(PR, True)], covers=["step:2", "step:3"])
case(R, "Both: sorted", outcome=NC, fm=["proxy_signer", PR],
     patch=[add("/roles/-", {"role_id": "proxy_signer", "permissions": ["sign", "sign_on_behalf"]}), rep(PR, True)],
     covers=["step:2", "step:3"])
case(R, "Two roles with sign_on_behalf and retrievable passwords: sorted by code point", outcome=NC,
     fm=["Proxy", "qa_reviewer", PR],
     patch=[*role_add_perm("qa_reviewer", "sign_on_behalf"),
            add("/roles/-", {"role_id": "Proxy", "permissions": ["sign_on_behalf"]}), rep(PR, True)],
     covers=["step:2", "step:3"])
case(R, "Roles empty and passwords not retrievable", outcome=C, patch=[rep("roles", [])], covers=["step:3"])
scope_cases(R, [ESIG], ([rep(PR, None)], "passwords_retrievable null"))
bool_invalid(R, PR)
inv(R, "roles null", [rep("roles", None)], ["invalid:roles"])
inv(R, "roles element is an integer", [add("/roles/-", 1)], ["invalid:roles"])
inv(R, "roles[].role_id empty", role("viewer", "role_id", ""), ["invalid:roles[].role_id"])
inv(R, "Duplicate role_id qp (V6)", [add("/roles/-", {"role_id": "qp", "permissions": []})],
    ["invalid:roles[].role_id", "v6:roles"])
inv(R, "roles[].permissions null", role("qp", "permissions", None), ["invalid:roles[].permissions"])
inv(R, "roles[].permissions 'Sign_on_behalf' (not in vocabulary)", role("qp", "permissions", ["Sign_on_behalf"]),
    ["invalid:roles[].permissions"])
case(R, "users[].roles references unknown role: users not listed, no V7 (V1)", outcome=C,
     patch=user("op.anna", "roles", ["ghost"]), covers=["v1:unlisted_ignored"])
v1_case(R)

# ---------------------------------------------------------------- CS-BR-01
R = "CS-BR-01"
UB = "system.used_for_batch_certification"
case(R, "Compliant system: only QP qp.marc can release batches", outcome=C, covers=["step:2", "step:3"])
case(R, "qp.marc not a Qualified Person", outcome=NC, fm=["qp.marc"], patch=user("qp.marc", "qualified_person", False),
     covers=["step:2", "step:3"])
case(R, "op.anna (not QP) also holds qp", outcome=NC, fm=["op.anna"], patch=user("op.anna", "roles", ["operator", "qp"]),
     covers=["step:2", "step:3"])
case(R, "Both: sorted", outcome=NC, fm=["op.anna", "qp.marc"],
     patch=[*user("op.anna", "roles", ["operator", "qp"]), *user("qp.marc", "qualified_person", False)],
     covers=["step:2", "step:3"])
case(R, "Role operator gains release_batch: op.anna (disabled op.former ignored)", outcome=NC, fm=["op.anna"],
     patch=role_add_perm("operator", "release_batch"), covers=["step:2", "step:3"])
case(R, "Disabled op.former (not QP) holds qp: ignored", outcome=C, patch=user("op.former", "roles", ["qp"]),
     covers=["step:2", "step:3"])
case(R, "QP qa.reviewer without release rights: fine", outcome=C, patch=user("qa.reviewer", "qualified_person", True),
     covers=["step:3"])
scope_cases(R, [UB], ([rep("users", None)], "users null"))
case(R, "Not used for batch certification, qp.marc not QP: not_applicable", outcome=NA,
     patch=[rep(UB, False), *user("qp.marc", "qualified_person", False)], covers=["na:cond1"])
users_roles_invalids(R, ["user_id", "status", "roles", "qualified_person"], ["role_id", "permissions"])
v1_case(R)

# ---------------------------------------------------------------- CS-BR-02
R = "CS-BR-02"
BRS = "signatures.batch_release_requires_signature"
case(R, "Compliant system: batch release requires an electronic signature", outcome=C, covers=["step:2", "step:3"])
case(R, "Batch release does not require a signature", outcome=NC, fm=[BRS], patch=[rep(BRS, False)], covers=["step:3"])
case(R, "No signature required and electronic signatures not used (consistent): non_compliant", outcome=NC, fm=[BRS],
     patch=[rep(BRS, False), rep(ESIG, False)], covers=["step:3"])
inv(R, "Signature required but electronic signatures not used: inconsistent export -> invalid_input (step 1)",
    [rep(ESIG, False)], ["precedence:step1_inconsistent"])
scope_cases(R, [UB], ([rep(ESIG, None)], "electronic_signatures_used null"))
case(R, "Not used for batch certification with the inconsistent export: not_applicable (E1 before step 1)",
     outcome=NA, patch=[rep(UB, False), rep(ESIG, False)], covers=["na:cond1"])
bool_invalid(R, ESIG)
bool_invalid(R, BRS)
v1_case(R)


# ---------------------------------------------------------------- V8 (v0.2.3): a parameter present with value null
# counts as absent -> parameter_missing. E2 still comes before E3 (an invalid listed input wins), and within E3 a
# present-and-invalid parameter wins over an absent (or null) one.
NULL_PARAM_E2_BAD = {   # one invalid listed input per parameterised requirement (outcome invalid_input by V2/V3)
    "CS-BK-01": ([rep("backup.interval_hours", 0)], "backup.interval_hours 0"),
    "CS-BK-02": ([rep("backup.last_successful_restore_test_date", "x")], "last restore test date 'x'"),
    "CS-AT-09": ([rep("audit_trail.last_review_date", "x")], "last audit trail review date 'x'"),
    "CS-PR-01": ([rep("periodic_review.last_date", "x")], "last periodic review date 'x'"),
    "CS-AC-06": ([rep("security.session_inactivity_timeout_minutes", 0)], "inactivity time-out 0"),
    "CS-PW-02": ([rep("security.password_max_age_days", 0)], "password_max_age_days 0"),
    "CS-PW-03": ([rep("security.password_min_length", -1)], "password_min_length -1"),
    "CS-PW-04": ([rep("security.password_character_classes_required", 5)], "character classes 5"),
    "CS-PW-05": ([rep("security.lockout_threshold", 0)], "lockout_threshold 0"),
    "CS-PW-10": ([rep("credential_review.last_date", "x")], "last credential review date 'x'"),
}
E3_STEP = {"CS-BK-01": "step:2", "CS-BK-02": "step:4", "CS-AT-09": "step:4", "CS-PR-01": "step:4",
           "CS-PW-10": "step:4", "CS-PW-02": "step:2"}
for R in [rid for rid, r in REQS.items() if r.get("executable") and r.get("parameters")]:
    e2p, e2d = NULL_PARAM_E2_BAD[R]
    st = E3_STEP.get(R, "step:1")
    for P in REQS[R]["parameters"]:
        case(R, f"{P} present with value null: treated as absent -> parameter_missing (V8, v0.2.3)", outcome=PM,
             pset={P: None}, covers=[st, f"param:{P}:null"])
        case(R, f"{P} null and {e2d}: invalid_input (E2 before E3)", outcome=INV, patch=e2p, pset={P: None},
             covers=["step:1", f"param:{P}:null_after_e2"])
    if len(REQS[R]["parameters"]) >= 2:
        ps = list(REQS[R]["parameters"])
        for nul, bad in [(ps[0], ps[1]), (ps[1], ps[0])]:
            case(R, f"{nul} null and {bad} = 0 (present, invalid): invalid_input (present-and-invalid before absent, E3)",
                 outcome=INV, pset={nul: None, bad: 0}, covers=[st, f"param:{bad}:below_min", "e3:invalid_before_null"])
        case(R, "Both parameters null: parameter_missing", outcome=PM, pset={p: None for p in ps},
             covers=[st, *[f"param:{p}:null" for p in ps]])


# ====================================================================== output


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "tests/annex11_cases.yaml"))
    args = ap.parse_args()
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))
    header = ("# Generated by tests/generate_annex11_cases.py from register/annex11_part11.yaml v"
              f"{REG['catalog']['register_version']} and {BASE_REF} - do not edit by hand.\n"
              "# Case inputs: see tests/annex11_case_inputs.py. Expected outcomes were written by hand from the register.\n")
    body = yaml.safe_dump({"cases": cases}, sort_keys=False, allow_unicode=True, width=120)
    assert yaml.safe_load(body)["cases"] == cases, "YAML round trip changed the cases"
    Path(args.out).write_text(header + body, encoding="utf-8")
    print(f"{len(cases)} cases -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
