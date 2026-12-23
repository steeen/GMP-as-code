"""Smoke tests for the DMN implementation of register/annex11_part11.yaml (branch 2).

Written from the register text only (own examples; no test-case file is read). Two parts:
  1. the DMN files and the engine tables agree with the register (every number, vocabulary value,
     severity, applies_if, input list and parameter range); provenance: every decision and every rule row carries
     its paragraph ids, their extract text, strength and verification, its gate decisions and interpretations
     (project principle: the prose stays next to the code), checked against the register and
     source/annex11_part11_extract.md parsed here;
  2. behaviour per requirement: one compliant baseline export plus small changes per rule step.
"""
from __future__ import annotations

import copy
import datetime as dt
import re
import xml.etree.ElementTree as et
from pathlib import Path

import pytest
import yaml

import annex11_dmn as eng
from annex11_dmn import evaluate

HERE = Path(__file__).resolve().parent
REG = yaml.safe_load((HERE.parent / "register" / "annex11_part11.yaml").read_text(encoding="utf-8"))
CONV = REG["conventions"]
VOC = CONV["vocabularies"]
REQ = {r["id"]: r for r in REG["requirements"]}
EXECUTABLE = [r["id"] for r in REG["requirements"] if r.get("executable")]
NS = {"d": "https://www.omg.org/spec/DMN/20191111/MODEL/"}
DMN_FILES = sorted(p.name for p in HERE.glob("a11_*.dmn"))


# ====================================================================== part 1: DMN and tables vs register
def _decisions(file):
    root = et.parse(HERE / file).getroot()
    for d in root.findall("d:decision", NS):
        table = d.find("d:decisionTable", NS)
        rules = []
        for r in table.findall("d:rule", NS):
            ins = [e.find("d:text", NS).text for e in r.findall("d:inputEntry", NS)]
            outs = [e.find("d:text", NS).text for e in r.findall("d:outputEntry", NS)]
            rules.append((ins, outs))
        outputs = [o.get("name") for o in table.findall("d:output", NS)]
        yield d.get("id"), d.get("name"), outputs, rules


def _table(file, name):
    for _, n, outputs, rules in _decisions(file):
        if n == name:
            return outputs, rules
    raise KeyError(name)


def test_expected_files_exist():
    assert DMN_FILES == sorted(["a11_common.dmn", "a11_applicability.dmn", "a11_va_validation.dmn",
                                "a11_da_bk_rc_data_backup_copies.dmn", "a11_at_audit_trail.dmn", "a11_tm_time.dmn",
                                "a11_cc_pr_change_review.dmn", "a11_ac_access.dmn", "a11_pw_passwords.dmn",
                                "a11_es_signatures.dmn", "a11_br_batch_release.dmn"])


def test_all_dmn_files_load():
    import pyDMNrules
    for file in DMN_FILES:
        assert pyDMNrules.DMN().useXML((HERE / file).read_text(encoding="utf-8")) == {}, file


def test_dmn_files_equal_generator_output():
    """The committed .dmn files are exactly what the generator makes from the register."""
    import generate_annex11_dmn as gen
    for name in gen.FILES:
        assert (HERE / name).read_text(encoding="utf-8") == gen.build(name), name


def test_every_file_names_its_requirements():
    covered = set()
    for file in DMN_FILES:
        root = et.parse(HERE / file).getroot()
        covered |= set(re.findall(r"CS-[A-Z]{2}-\d{2}", root.find("d:description", NS).text))
    assert set(EXECUTABLE) <= covered


def test_engine_covers_exactly_the_executable_requirements():
    assert len(EXECUTABLE) == 48
    assert set(eng.REQS) == set(EXECUTABLE)
    for rid in EXECUTABLE:
        assert eng.REQS[rid].decision == REQ[rid]["decision"], rid


def _named_fields(spec: str):
    m = re.match(r"list of \{([^}]*)\}", spec)
    return tuple(x.strip() for x in m.group(1).split(",")) if m else None


def test_engine_inputs_parameters_scope_equal_register():
    for rid in EXECUTABLE:
        r, e = REQ[rid], eng.REQS[rid]
        assert list(e.inputs) == list(r["inputs"]), rid
        for path, spec in r["inputs"].items():
            assert e.inputs[path] == _named_fields(spec), (rid, path)
        assert e.params == list(r.get("parameters") or {}), rid
        assert e.interval == (r.get("form") == "interval"), rid
        assert e.interval == ("due_date" in (r.get("extra_outputs") or {})), rid
        if r.get("applies_if"):
            paths = list(dict.fromkeys(p.split(" ")[0] for p in r["applies_if"].split(" and ")))
            assert eng.SCOPES[e.scope] == paths, rid
        else:
            assert e.scope is None, rid
        # e3_table only where the rule is '1. E1-E3.' and there are parameters
        assert e.e3_table == (bool(e.params) and r["rule"].lstrip().startswith("1. E1-E3.")), rid


def test_interval_form_list():
    assert sorted(CONV["forms"]["interval"]["requirements"]) == sorted(r for r in EXECUTABLE if eng.REQS[r].interval)


def test_engine_field_specs_equal_config_model():
    flat = {}
    for section, body in CONV["config_model"].items():
        if isinstance(body, list):
            flat[section] = body[0]
        else:
            for f, spec in body.items():
                flat[f"{section}.{f}"] = spec
    assert set(flat) | {"evaluation_date"} == set(eng.FIELDS)

    def check(spec: str, f: eng.F, where):
        s = spec.split(":")[0] if spec.startswith("boolean") else spec
        if s.startswith("boolean"):
            assert f.kind == "bool", where
        elif s.startswith("ISO date"):
            assert f.kind == "date" and f.nullable == ("or null" in s), where
        elif s.startswith("integer"):
            m = re.match(r"integer (?:>= (\d+)|(\d+)\.\.(\d+))", s)
            lo = int(m.group(1) or m.group(2))
            hi = int(m.group(3)) if m.group(3) else None
            assert (f.kind, f.minimum, f.maximum, f.nullable) == ("int", lo, hi, "or null" in s), where
        elif s.startswith("list of values from vocabularies."):
            assert f.kind == "vlist" and f.vocab == s.split("vocabularies.")[1].split()[0], where
        elif s.startswith("non-empty string"):
            assert f.kind == "str", where
        elif s.startswith("string or null"):
            assert f.kind == "str_any" and f.nullable, where
        elif s.startswith("list of non-empty strings"):
            assert f.kind == "slist" and f.min_items == (1 if "at least one" in s else 0), where
        elif s.startswith("list of role_id"):
            assert f.kind == "slist" and f.min_items == 0, where
        elif "|" in s:
            assert f.kind == "enum" and f.values == [x.strip() for x in s.split("(")[0].split("|")], where
        else:
            raise AssertionError((where, spec))

    for path, spec in flat.items():
        f = eng.FIELDS[path]
        if isinstance(spec, dict):
            assert f.kind == "olist" and set(f.fields) == set(spec), path
            for name, sub in spec.items():
                check(sub, f.fields[name], f"{path}[].{name}")
        else:
            check(spec, f, path)
    assert eng.FIELDS["record_types"].min_items == 1          # V4
    assert eng.FIELDS["users"].fields["person_ids"].min_items == 1   # V4
    assert {k: eng.FIELDS[k].key for k in ("record_types", "roles", "users", "approved_access", "change_log")} == \
        {"record_types": "name", "roles": "role_id", "users": "user_id", "approved_access": "user_id",
         "change_log": "change_id"}                          # V6


def test_engine_vocabularies_equal_register():
    for name, values in eng.VOCAB.items():
        assert values == VOC[name], name


def test_cc_whitespace_equals_register():
    assert "(space, tab, carriage return, line feed)" in REQ["CS-CC-01"]["rule"]
    assert sorted(eng.CC_WHITESPACE) == sorted(" \t\r\n")


def test_parameter_ranges_equal_register():
    _, rules = _table("a11_common.dmn", "Company parameter ranges")
    dmn = {ins[0].strip('"'): (int(outs[0]), int(outs[1])) for ins, outs in rules}
    reg = {k: tuple(int(x) for x in re.fullmatch(r"integer (\d+)\.\.(\d+)", p["type"]).groups())
           for k, p in CONV["company_parameters"].items()}
    assert dmn == reg


def test_severity_table_equals_register():
    _, rules = _table("a11_common.dmn", "Severity per requirement")
    assert {ins[0].strip('"'): outs[0].strip('"') for ins, outs in rules} == \
        {r: REQ[r]["severity"] for r in EXECUTABLE}


NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w-])")


def test_every_number_in_the_dmn_comes_from_the_register():
    """Numbers in cells: parameter ranges (checked above), the CS-ES-07 minimum from the register text, and the
    structural count tests 0 ('none') and 1 ('more than one') only."""
    es07_min = re.search(r"components >= (\d+)", REQ["CS-ES-07"]["rule"]).group(1)
    for file in DMN_FILES:
        for _, name, _, rules in _decisions(file):
            numbers = {n for ins, outs in rules for cell in ins + outs if cell for n in NUMBER.findall(
                re.sub(r'"[^"]*"', "", cell))}
            if name == "Company parameter ranges":
                continue
            if name == "CS-ES-07 signature_component_count":
                assert numbers == {es07_min}, name
            else:
                assert numbers <= {"0", "1"}, (file, name, numbers)
                if "1" in numbers:
                    assert name in ("CS-PW-01 per account", "CS-ES-06 per account"), name   # "> 1" = collision


def test_every_string_value_in_the_dmn_is_a_register_value():
    universe = set(CONV["outcomes"]["check"])
    for values in VOC.values():
        universe |= set(values)
    for section, body in CONV["config_model"].items():
        fields = body[0] if isinstance(body, list) else body
        for f, spec in fields.items():
            universe.add(f"{section}.{f}")
            if isinstance(spec, str) and "|" in spec and not spec.startswith(("integer", "list")):
                universe |= {x.strip() for x in spec.split("(")[0].split("|")}
    universe |= set(EXECUTABLE) | set(CONV["company_parameters"]) | {"mandatory", "recommendation", "mixed"}
    technical = {"findings", "pending", "applicable", "valid", "invalid", "missing", "findings_mandatory",
                 "findings_recommendation"}
    for file in DMN_FILES:
        for _, name, outputs, rules in _decisions(file):
            for ins, outs in rules:
                for cell in ins + outs:
                    for s in re.findall(r'"([^"]*)"', cell or ""):
                        assert s in universe | technical, (file, name, s)
            if "status" in outputs:
                k = outputs.index("status")
                for _, outs in rules:
                    assert outs[k].strip('"') in set(CONV["outcomes"]["check"]) | {"findings"}, (file, name)


def _contains_sets(cell):
    return [set(re.findall(r'list contains\(\w+, "([a-z_]+)"\)', part)) for part in cell.split(" and ")]


def test_vocabulary_groups_in_the_dmn_equal_register():
    _, rules = _table("a11_ac_access.dmn", "CS-AC-04 per user")
    assert _contains_sets(rules[0][0][1]) == [set(VOC["admin_permissions"]), set(VOC["gmp_permissions"])]
    _, rules = _table("a11_at_audit_trail.dmn", "CS-AT-03 per user")
    assert _contains_sets(rules[0][0][1]) == [{"disable_audit_trail", "change_system_time"},
                                              set(VOC["gmp_permissions"])]
    _, rules = _table("a11_ac_access.dmn", "CS-AC-03 per user")
    assert _contains_sets(rules[0][0][2]) == [set(VOC["permissions"]) - set(VOC["read_only_permissions"])]
    _, rules = _table("a11_es_signatures.dmn", "CS-ES-09 signature_subsequent_component")
    assert _contains_sets(rules[1][0][1]) == [set(VOC["owner_only_components"])]
    _, rules = _table("a11_at_audit_trail.dmn", "CS-AT-02 per role")
    assert _contains_sets(rules[0][0][0]) == [{"edit_audit_trail", "delete_audit_trail"}]


@pytest.mark.parametrize("file,table,rid", [
    ("a11_at_audit_trail.dmn", "CS-AT-04 audit_trail_event_coverage", "CS-AT-04"),
    ("a11_at_audit_trail.dmn", "CS-AT-05 audit_trail_field_coverage", "CS-AT-05"),
    ("a11_es_signatures.dmn", "CS-ES-02 signature_date_time", "CS-ES-02"),
    ("a11_ac_access.dmn", "CS-AC-05 access_changes_logged", "CS-AC-05"),
])
def test_required_sets_equal_register(file, table, rid):
    m = re.search(r"(?:required = |values of )\{([^}]*)\}", REQ[rid]["rule"])
    required = {x.strip() for x in m.group(1).split(",")}
    if rid == "CS-AC-05":
        required.add(re.search(r"add ([a-z_]+) if account_deletion_possible", REQ[rid]["rule"]).group(1))
    _, rules = _table(file, table)
    assert {outs[0].strip('"') for _, outs in rules if outs[0] != "null"} == required


def test_applicability_tables_equal_register():
    """Each applies_if condition value appears in its table; every requirement with applies_if has a table."""
    names = {n for _, n, _, _ in _decisions("a11_applicability.dmn")}
    for rid in EXECUTABLE:
        text = REQ[rid].get("applies_if")
        if not text:
            continue
        table = f"Applicability {eng.REQS[rid].scope}"
        assert table in names
        _, rules = _table("a11_applicability.dmn", table)
        final = rules[-1][0]
        assert rules[-1][1] == ['"applicable"']
        for cond in text.split(" and "):
            path, op, value = cond.split(" ")
            col = eng.SCOPES[eng.REQS[rid].scope].index(path)
            expected = (value if value in ("true", "false") else f'"{value}"') if op == "==" else \
                f'list contains({eng.v(path)}, "{value}")'
            assert expected in final[col], (rid, cond)


# ---------------------------------------------------------------------- provenance (prose next to code)
def _extract():
    out = {}
    for line in (HERE.parent / "source" / "annex11_part11_extract.md").read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("| ") and len(cells) == 6 and cells[0] not in ("Paragraph", "Src") \
                and not set(cells[0]) <= set("-"):
            out[cells[0]] = (cells[1], cells[3], cells[5])   # content, strength, verification
    return out


EXTRACT = _extract()
DECISIONS = CONV["decisions"]


def _paras(rid):
    return [p.strip() for p in REQ[rid]["source"]["paragraph"].split(";")]


def _section(text, start, end):
    return text.split(start, 1)[1].split(end, 1)[0]


def _check_provenance(text, where, long=False):
    """Returns the requirement ids the prose names (empty for a register convention)."""
    if "Register convention (" in text:
        assert "Basis: register convention." in text and "Requirements:" not in text, where
        return []
    assert "Requirements: " in text, ("no provenance", where)
    rids = re.findall(r"CS-[A-Z]{2}-\d{2}", _section(text, "Requirements: ", ". Source: "))
    assert rids and set(rids) <= set(EXECUTABLE), where
    for rid in rids:
        assert f"{rid} ({REQ[rid]['severity']})" in text, (where, rid)
    source = _section(text, ". Source: ", ". Gate decisions: ")
    expected = list(dict.fromkeys(p for rid in rids for p in _paras(rid)))
    assert [item.split(" [")[0] for item in source.split(" | ")] == expected, where
    for p in expected:
        content, strength, verification = EXTRACT[p]
        assert strength and verification.startswith("verified against "), p
        assert f'{p} [{strength}] [{verification}]: "{content}"' in source, (where, p)
    decs = list(dict.fromkeys(d for rid in rids for d in REQ[rid].get("gate_decisions") or []))
    shown = _section(text, ". Gate decisions: ", ". Interpretations: ")
    if not decs:
        assert shown == "none", where
    else:
        assert re.findall(r"\bD\d+[a-z]?\b(?= \(|,|$)", shown) == decs, (where, shown)
        for d in decs:
            if long:
                assert f"{d} (chosen: {DECISIONS[d]['chosen']})" in shown, (where, d)
    ics = sorted({i for rid in rids for i in re.findall(
        r"IC-\d{2}", str(REQ[rid].get("rule", "")) + " " + str(REQ[rid].get("interpretation", "")))})
    assert _section(text, ". Interpretations: ", ". Basis: ") == (", ".join(ics) if ics else "none"), where
    basis = text.split(". Basis: ", 1)[1]
    for rid in rids:
        own = basis.split(f"{rid}: ", 1)[1].split(" | CS-")[0]
        r = REQ[rid]
        flagged = False
        if r["severity"] == "recommendation":
            assert "interpretation: reported as recommendation (D2" in own, where
            flagged = True
        if r["severity"] == "mixed":
            assert "interpretation: mixed severity (D2" in own, where
            flagged = True
        for prm in r.get("parameters") or {}:
            assert prm in own, (where, prm)
            flagged = True
        if r["type"] == "open_norm_parameterised":
            assert "interpretation: open norm made concrete by company parameters" in own, where
        if r.get("gate_decisions"):
            assert "interpretation: shaped by gate decisions " + ", ".join(r["gate_decisions"]) in own, where
            flagged = True
        if r.get("interpretation"):
            assert "interpretation text in the register" in own, where
            flagged = True
        if not flagged:
            assert own.startswith("regulation text as written"), where
    return rids


def _decisions_with_prose(file):
    root = et.parse(HERE / file).getroot()
    for d in root.findall("d:decision", NS):
        rules = []
        for r in d.findall("d:decisionTable/d:rule", NS):
            note = r.find("d:description", NS)
            rules.append(([e.find("d:text", NS).text for e in r.findall("d:inputEntry", NS)],
                          note.text if note is not None else ""))
        yield d.get("id"), d.get("name"), d.find("d:description", NS).text, rules


def _expected_rids(file, ident, name, desc):
    """Requirement ids a decision must carry, from its name or (applicability) its applies_if and the register."""
    m = re.match(r"(CS-[A-Z]{2}-\d{2}) ", name)
    if m:
        return [m.group(1)]
    if file == "a11_applicability.dmn":
        text = re.match(r'applies_if "([^"]+)"', desc).group(1)
        return [r for r in EXECUTABLE if REQ[r].get("applies_if") == text]
    return None   # a11_common.dmn: a register convention, rows checked below


def test_every_decision_and_rule_carries_its_prose():
    covered = set()
    for file in DMN_FILES:
        root = et.parse(HERE / file).getroot()
        covered |= set(_check_provenance(root.find("d:description", NS).text, file, long=True))
        for ident, name, desc, rules in _decisions_with_prose(file):
            rids = _check_provenance(desc, (file, name), long=True)
            assert rids == _expected_rids(file, ident, name, desc) or (rids == [] and file == "a11_common.dmn"), \
                (file, name, rids)
            assert rules, (file, name)
            for k, (ins, note) in enumerate(rules):
                assert note and " || " in note, (file, name, k)
                row = _check_provenance(note.split(" || ", 1)[1], (file, name, k))
                if name == "Company parameter ranges":
                    prm = ins[0].strip('"')
                    assert row == [r for r in EXECUTABLE if prm in (REQ[r].get("parameters") or {})], (name, prm)
                elif name == "Severity per requirement":
                    assert row == [ins[0].strip('"')], (name, k)
                elif file == "a11_common.dmn":
                    assert row == [], (name, k)
                else:
                    assert row == rids, (file, name, k)
                covered |= set(row)
    assert covered == set(EXECUTABLE)


def test_every_paragraph_of_the_register_is_in_the_extract():
    for rid in EXECUTABLE:
        for p in _paras(rid):
            assert p in EXTRACT, (rid, p)


def test_provenance_check_catches_a_missing_paragraph():
    """Mutation of the provenance test: dropping one paragraph's text, a gate decision, an interpretation or a
    strength must be detected."""
    _, name, desc, _ = next(d for d in _decisions_with_prose("a11_pw_passwords.dmn") if d[1].startswith("CS-PW-01"))
    _check_provenance(desc, name, long=True)
    content = EXTRACT["P11 11.300(a)"][0]
    for mutated in (desc.replace(content, "x"), desc.replace("D3 (chosen", "Dx (chosen"),
                    desc.replace("IC-08, IC-09", "IC-08"), desc.replace("11.300(a) [must]", "11.300(a) [should]"),
                    desc.replace("interpretation text in the register", "")):
        with pytest.raises(AssertionError):
            _check_provenance(mutated, name, long=True)


# ====================================================================== part 2: behaviour
EVAL = "2026-12-17"
PARAMS = {"max_password_age_days": 90, "min_password_length": 8, "min_password_character_classes": 3,
          "max_failed_login_attempts": 5, "max_inactivity_timeout_minutes": 15, "max_backup_interval_hours": 24,
          "restore_test_interval_days": 365, "audit_trail_review_interval_days": 365,
          "periodic_review_interval_days": 730, "credential_review_interval_days": 365}
BASE = {
    "system": {"validation_status": "validated", "infrastructure_qualified": True, "operational_since": "2020-01-01",
               "electronic_signatures_used": True, "used_for_batch_certification": True,
               "holds_batch_release_records": True},
    "record_types": [{"name": "batch_record", "gmp_relevant": True, "audit_trail_enabled": True,
                      "reason_for_change_required": True, "retention_days": 3650, "critical_manual_entry": True,
                      "manual_entry_accuracy_check": "second_person"},
                     {"name": "canteen_menu", "gmp_relevant": False, "audit_trail_enabled": False,
                      "reason_for_change_required": False, "retention_days": None, "critical_manual_entry": True,
                      "manual_entry_accuracy_check": "none"}],
    "roles": [{"role_id": "operator", "permissions": ["read_record", "create_record", "sign"]},
              {"role_id": "qp", "permissions": ["read_record", "release_batch", "sign", "approve_record"]},
              {"role_id": "admin", "permissions": ["manage_users", "manage_roles", "configure_system",
                                                   "change_system_time"]},
              {"role_id": "viewer", "permissions": ["read_record", "view_audit_trail"]}],
    "users": [{"user_id": "alice", "person_ids": ["p1"], "shared": False, "status": "active", "roles": ["operator"],
               "qualified_person": False},
              {"user_id": "bob", "person_ids": ["p2"], "shared": False, "status": "active", "roles": ["qp"],
               "qualified_person": True},
              {"user_id": "carol", "person_ids": ["p3"], "shared": False, "status": "active", "roles": ["admin"],
               "qualified_person": False},
              {"user_id": "kiosk", "person_ids": ["p1", "p2"], "shared": True, "status": "active",
               "roles": ["viewer"], "qualified_person": False},
              {"user_id": "old", "person_ids": ["p9"], "shared": False, "status": "disabled",
               "roles": ["operator", "admin"], "qualified_person": False}],
    "approved_access": [{"user_id": "alice", "roles": ["operator"]}, {"user_id": "bob", "roles": ["qp", "viewer"]},
                        {"user_id": "carol", "roles": ["admin"]}, {"user_id": "kiosk", "roles": ["viewer"]},
                        {"user_id": "ghost", "roles": ["admin"]}],
    "audit_trail": {"events": ["create", "modify", "delete", "confirm", "sign"],
                    "fields": ["user_id", "date_time", "record_id", "action", "old_value", "new_value", "reason"],
                    "retention_days": None, "export_human_readable": True, "export_electronic": True,
                    "last_review_date": "2026-06-01"},
    "time": {"timestamp_source": "system_clock", "timestamps_include_utc_offset": True, "clock_synchronised": True},
    "security": {"authentication_required": True, "anonymous_access_enabled": False,
                 "access_change_events_logged": ["account_created", "authorisation_changed", "account_disabled",
                                                 "account_deleted"],
                 "account_deletion_possible": True, "session_inactivity_timeout_minutes": 15,
                 "timeout_user_can_disable": False, "password_authentication": "local", "password_min_length": 12,
                 "password_character_classes_required": 3, "password_max_age_days": 90, "lockout_threshold": 5,
                 "failed_logins_logged": True, "alert_on_lockout": True, "passwords_retrievable": False},
    "signatures": {"method": "non_biometric", "components": ["user_id", "password"],
                   "first_signing_components": ["user_id", "password"], "subsequent_signing_components": ["password"],
                   "non_continuous_signing_components": ["user_id", "password"],
                   "display_fields": ["printed_name", "date", "time", "meaning"], "shown_on_screen": True,
                   "shown_on_printout": True, "can_be_removed": False, "can_be_copied_or_transferred": False,
                   "batch_release_requires_signature": True},
    "records_export": {"human_readable": True, "electronic": True, "printout_shows_changes": True},
    "backup": {"scheduled": True, "interval_hours": 24, "last_successful_restore_test_date": "2026-06-01"},
    "periodic_review": {"last_date": "2026-01-01"},
    "credential_review": {"last_date": "2026-06-01"},
    "change_log": [{"change_id": "C1", "change_control_ref": "CC-001"}],
}

_DEL = object()


def ex(**changes):
    """Copy of BASE with changes; key 'section__field' (double underscore) or top-level key; _DEL removes."""
    e = copy.deepcopy(BASE)
    for k, value in changes.items():
        if "__" in k:
            s, f = k.split("__")
            if value is _DEL:
                e[s].pop(f, None)
            else:
                e[s][f] = value
        elif value is _DEL:
            e.pop(k, None)
        else:
            e[k] = value
    return e


def P(**changes):
    p = dict(PARAMS)
    for k, value in changes.items():
        if value is _DEL:
            p.pop(k)
        else:
            p[k] = value
    return p


def run(rid, export=None, params=None, date=EVAL):
    return evaluate(rid, BASE if export is None else export, date, PARAMS if params is None else params)


def test_baseline_is_compliant_for_every_requirement():
    for rid in EXECUTABLE:
        out = run(rid)
        assert out["outcome"] == "compliant", (rid, out)
        assert out["findings_mandatory"] == [] and out["findings_recommendation"] == [], rid
        assert ("due_date" in out) == eng.REQS[rid].interval, rid


def _o(outcome, m=(), r=()):
    return {"outcome": outcome, "findings_mandatory": list(m), "findings_recommendation": list(r)}


NC = "non_compliant"
RNM = "recommendation_not_met"
NA = "not_applicable"
INV = "invalid_input"
PM = "parameter_missing"

CASES = [
    # --- VA
    ("CS-VA-01", ex(system__validation_status="validation_in_progress"), None, _o(NC, ["system.validation_status"])),
    ("CS-VA-01", ex(system__operational_since="2026-12-18", system__validation_status="x"), None, _o(INV)),
    ("CS-VA-01", ex(system__operational_since="2026-12-18", system__validation_status="not_validated"), None, _o(NA)),
    ("CS-VA-02", ex(system__infrastructure_qualified=False), None, _o(NC, ["system.infrastructure_qualified"])),
    ("CS-VA-02", ex(system__infrastructure_qualified="true"), None, _o(INV)),
    # --- DA-02
    ("CS-DA-02", ex(record_types=[dict(BASE["record_types"][0], manual_entry_accuracy_check="none")]), None,
     _o(NC, ["batch_record"])),
    ("CS-DA-02", ex(record_types=[BASE["record_types"][1]]), None, _o(NA)),
    ("CS-DA-02", ex(record_types=[]), None, _o(INV)),
    ("CS-DA-02", ex(record_types=[BASE["record_types"][0], BASE["record_types"][0]]), None, _o(INV)),
    # unnamed field malformed is ignored (V1)
    ("CS-DA-02", ex(record_types=[dict(BASE["record_types"][0], audit_trail_enabled="x")]), None, _o("compliant")),
    # --- BK-01
    ("CS-BK-01", ex(backup__scheduled=False, backup__interval_hours=None), None, _o(NC, ["backup.scheduled"])),
    ("CS-BK-01", ex(backup__interval_hours=25), None, _o(NC, ["backup.interval_hours"])),
    ("CS-BK-01", ex(backup__interval_hours=None), None, _o(INV)),
    ("CS-BK-01", ex(backup__interval_hours=None), P(max_backup_interval_hours=_DEL), _o(INV)),
    ("CS-BK-01", ex(), P(max_backup_interval_hours=_DEL), _o(PM)),
    ("CS-BK-01", ex(), P(max_backup_interval_hours=0), _o(INV)),
    ("CS-BK-01", ex(), P(max_backup_interval_hours=876001), _o(INV)),
    ("CS-BK-01", ex(backup__interval_hours=2 ** 60), None, _o(NC, ["backup.interval_hours"])),
    ("CS-BK-01", ex(backup__interval_hours=24.0), None, _o(INV)),
    # --- RC
    ("CS-RC-01", ex(records_export__human_readable=False), None, _o(NC, ["records_export.human_readable"])),
    ("CS-RC-02", ex(records_export__electronic=False), None, _o(NC, ["records_export.electronic"])),
    ("CS-RC-03", ex(system__holds_batch_release_records=False, records_export__printout_shows_changes="x"), None,
     _o(NA)),
    ("CS-RC-03", ex(records_export__printout_shows_changes=False), None,
     _o(NC, ["records_export.printout_shows_changes"])),
    ("CS-RC-03", ex(system__holds_batch_release_records=None), None, _o(INV)),
    # --- AT
    ("CS-AT-01", ex(record_types=[dict(BASE["record_types"][0], audit_trail_enabled=False),
                                  BASE["record_types"][1]]), None, _o(NC, ["batch_record"])),
    ("CS-AT-01", ex(record_types=[BASE["record_types"][1]]), None, _o(NA)),
    ("CS-AT-02", ex(roles=BASE["roles"] + [{"role_id": "unused", "permissions": ["delete_audit_trail"]}]), None,
     _o(NC, ["unused"])),
    ("CS-AT-02", ex(roles=BASE["roles"] + [{"role_id": "bad", "permissions": ["fly"]}]), None, _o(INV)),
    ("CS-AT-03", ex(roles=[dict(BASE["roles"][0], permissions=["create_record", "change_system_time"])] +
                    BASE["roles"][1:]), None, _o(RNM, [], ["alice"])),
    ("CS-AT-04", ex(audit_trail__events=["create", "modify", "sign"]), None, _o(NC, ["confirm", "delete"])),
    ("CS-AT-04", ex(audit_trail__events=["create", "modify", "delete", "confirm", "Create"]), None, _o(INV)),
    ("CS-AT-05", ex(audit_trail__fields=["user_id", "full_name"]), None,
     _o(NC, ["action", "date_time", "new_value", "old_value", "record_id"])),
    ("CS-AT-06", ex(record_types=[dict(BASE["record_types"][0], reason_for_change_required=False)]), None,
     _o(RNM, [], ["batch_record"])),
    ("CS-AT-06", ex(record_types=[BASE["record_types"][1]]), None, _o(NA)),
    ("CS-AT-07", ex(audit_trail__retention_days=3650), None, _o("compliant")),
    ("CS-AT-07", ex(audit_trail__retention_days=3649), None, _o(NC, ["batch_record"])),
    ("CS-AT-07", ex(audit_trail__retention_days=10,
                    record_types=[dict(BASE["record_types"][0], retention_days=None)]), None, _o(NC, ["batch_record"])),
    ("CS-AT-07", ex(audit_trail__retention_days=2 ** 53,
                    record_types=[dict(BASE["record_types"][0], retention_days=2 ** 53 + 1)]), None,
     _o(NC, ["batch_record"])),
    ("CS-AT-07", ex(audit_trail__retention_days=2 ** 53 + 1,
                    record_types=[dict(BASE["record_types"][0], retention_days=2 ** 53 + 1)]), None,
     _o("compliant")),
    ("CS-AT-07", ex(record_types=[BASE["record_types"][1]], audit_trail__retention_days=10), None, _o(NA)),
    ("CS-AT-08", ex(audit_trail__export_electronic=False), None, _o(RNM, [], ["audit_trail.export_electronic"])),
    ("CS-AT-08", ex(audit_trail__export_human_readable=False, audit_trail__export_electronic=False), None,
     _o(NC, ["audit_trail.export_human_readable"], ["audit_trail.export_electronic"])),
    ("CS-AT-08", ex(audit_trail__export_human_readable=False), None, _o(NC, ["audit_trail.export_human_readable"])),
    # --- TM
    ("CS-TM-01", ex(time__timestamp_source="client_clock"), None, _o(NC, ["time.timestamp_source"])),
    ("CS-TM-02", ex(time__timestamps_include_utc_offset=False), None,
     _o(RNM, [], ["time.timestamps_include_utc_offset"])),
    ("CS-TM-03", ex(time__clock_synchronised=False), None, _o(RNM, [], ["time.clock_synchronised"])),
    # --- CC
    ("CS-CC-01", ex(change_log=[]), None, _o("compliant")),
    ("CS-CC-01", ex(change_log=[{"change_id": "C1", "change_control_ref": None},
                                {"change_id": "C2", "change_control_ref": " \t\r\n"},
                                {"change_id": "C3", "change_control_ref": ""},
                                {"change_id": "C4", "change_control_ref": "\u00a0"},
                                {"change_id": "C5", "change_control_ref": 'CC "quoted"'}]), None,
     _o(NC, ["C1", "C2", "C3"])),
    ("CS-CC-01", ex(change_log=[{"change_id": "C1", "change_control_ref": 5}]), None, _o(INV)),
    ("CS-CC-01", ex(change_log=None), None, _o(INV)),
    # --- AC
    ("CS-AC-01", ex(security__authentication_required=False, security__anonymous_access_enabled=True), None,
     _o(NC, ["security.anonymous_access_enabled", "security.authentication_required"])),
    ("CS-AC-02", ex(approved_access=[a for a in BASE["approved_access"] if a["user_id"] != "carol"]), None,
     _o(NC, ["carol"])),
    ("CS-AC-02", ex(approved_access=[{"user_id": "alice", "roles": []}] + BASE["approved_access"][1:]), None,
     _o(NC, ["alice"])),
    ("CS-AC-02", ex(approved_access=BASE["approved_access"] + [{"user_id": "x", "roles": ["nope"]}]), None, _o(INV)),
    ("CS-AC-02", ex(users=BASE["users"] + [{"user_id": "dave", "status": "active", "roles": []}]), None,
     _o(NC, ["dave"])),   # D7; unnamed fields of dave are not needed
    ("CS-AC-03", ex(users=[dict(BASE["users"][3], roles=["operator"])] + BASE["users"][:3]), None, _o(NC, ["kiosk"])),
    ("CS-AC-04", ex(users=[dict(BASE["users"][0], roles=["operator", "admin"])] + BASE["users"][1:]), None,
     _o(RNM, [], ["alice"])),
    ("CS-AC-05", ex(security__access_change_events_logged=["account_created"]), None,
     _o(NC, ["account_deleted", "account_disabled", "authorisation_changed"])),
    ("CS-AC-05", ex(security__access_change_events_logged=["account_created", "authorisation_changed",
                                                           "account_disabled"],
                    security__account_deletion_possible=False), None, _o("compliant")),
    ("CS-AC-06", ex(security__session_inactivity_timeout_minutes=None, security__timeout_user_can_disable=True), None,
     _o(RNM, [], ["security.session_inactivity_timeout_minutes", "security.timeout_user_can_disable"])),
    ("CS-AC-06", ex(security__session_inactivity_timeout_minutes=16), None,
     _o(RNM, [], ["security.session_inactivity_timeout_minutes"])),
    ("CS-AC-06", ex(), P(max_inactivity_timeout_minutes=_DEL), _o(PM)),
    ("CS-AC-06", ex(), P(max_inactivity_timeout_minutes=True), _o(INV)),
    # --- PW
    ("CS-PW-01", ex(users=BASE["users"] + [{"user_id": "ALICE"}, {"user_id": "Bob"}, {"user_id": "bob"}]), None,
     _o(NC, ["ALICE", "Bob", "alice", "bob"])),
    ("CS-PW-01", ex(users=[{"user_id": "\u00c9va"}, {"user_id": "\u00e9va"}]), None, _o("compliant")),
    ("CS-PW-01", ex(signatures__components=["user_id", "pin"], users="garbage"), None, _o(NA)),
    ("CS-PW-03", ex(security__password_min_length=7), None, _o(NC, ["security.password_min_length"])),
    ("CS-PW-03", ex(security__password_authentication="external", security__password_min_length=-1), None, _o(NA)),
    ("CS-PW-03", ex(security__password_min_length=-1), None, _o(INV)),
    ("CS-PW-03", ex(), P(min_password_length=_DEL), _o(PM)),
    ("CS-PW-03", ex(signatures__method="biometric"), P(min_password_length=_DEL), _o(NA)),
    ("CS-PW-04", ex(security__password_character_classes_required=2), None,
     _o(NC, ["security.password_character_classes_required"])),
    ("CS-PW-04", ex(security__password_character_classes_required=5), None, _o(INV)),
    ("CS-PW-05", ex(security__lockout_threshold=None), None, _o(NC, ["security.lockout_threshold"])),
    ("CS-PW-05", ex(security__lockout_threshold=6), None, _o(NC, ["security.lockout_threshold"])),
    ("CS-PW-05", ex(security__lockout_threshold=2 ** 70), None, _o(NC, ["security.lockout_threshold"])),
    ("CS-PW-06", ex(security__failed_logins_logged=False), None, _o(NC, ["security.failed_logins_logged"])),
    ("CS-PW-07", ex(security__alert_on_lockout=False), None, _o(NC, ["security.alert_on_lockout"])),
    ("CS-PW-07", ex(system__electronic_signatures_used=False, signatures__method="nonsense"), None, _o(NA)),
    ("CS-PW-07", ex(signatures__method="nonsense"), None, _o(INV)),
    # --- ES
    ("CS-ES-01", ex(signatures__display_fields=["user_id", "date", "time", "meaning"]), None, _o(NC, ["printed_name"])),
    ("CS-ES-02", ex(signatures__display_fields=["printed_name", "meaning"]), None, _o(NC, ["date", "time"])),
    ("CS-ES-03", ex(signatures__display_fields=["printed_name"]), None, _o(NC, ["meaning"])),
    ("CS-ES-03", ex(system__electronic_signatures_used=False, signatures__display_fields=None), None, _o(NA)),
    ("CS-ES-04", ex(signatures__shown_on_printout=False), None, _o(NC, ["signatures.shown_on_printout"])),
    ("CS-ES-05", ex(signatures__can_be_removed=True, signatures__can_be_copied_or_transferred=True), None,
     _o(NC, ["signatures.can_be_copied_or_transferred", "signatures.can_be_removed"])),
    ("CS-ES-06", ex(users=[dict(BASE["users"][4], person_ids=["p9", "p10"])] + BASE["users"][:4]), None,
     _o(NC, ["old"])),
    ("CS-ES-06", ex(users=[dict(BASE["users"][0], person_ids=["p1", "p1"])] + BASE["users"][1:]), None,
     _o("compliant")),
    ("CS-ES-06", ex(users=[dict(BASE["users"][3], roles=["operator"])] + BASE["users"][:3]), None, _o(NC, ["kiosk"])),
    ("CS-ES-06", ex(users=[dict(BASE["users"][3], roles=["operator"], status="disabled")] + BASE["users"][:3]), None,
     _o("compliant")),
    ("CS-ES-06", ex(users=[dict(BASE["users"][0], person_ids=[])] + BASE["users"][1:]), None, _o(INV)),
    ("CS-ES-06", ex(users=[dict(BASE["users"][0], roles=["ghost_role"])] + BASE["users"][1:]), None, _o(INV)),
    ("CS-ES-07", ex(signatures__components=["password", "password"],
                    signatures__first_signing_components=["password"]), None, _o(NC, ["signatures.components"])),
    ("CS-ES-07", ex(signatures__components=["user_id", "biometric"]), None, _o("compliant")),
    ("CS-ES-07", ex(signatures__method="biometric", signatures__components="x"), None, _o(NA)),
    ("CS-ES-08", ex(signatures__first_signing_components=["password"]), None,
     _o(NC, ["signatures.first_signing_components"])),
    ("CS-ES-08", ex(signatures__first_signing_components=["password"],
                    signatures__non_continuous_signing_components=[]), None,
     _o(NC, ["signatures.first_signing_components", "signatures.non_continuous_signing_components"])),
    ("CS-ES-08", ex(signatures__first_signing_components=["user_id", "password", "token"]), None, _o(INV)),
    ("CS-ES-08", ex(signatures__components=[], signatures__first_signing_components=[],
                    signatures__non_continuous_signing_components=[]), None, _o("compliant")),
    ("CS-ES-09", ex(signatures__subsequent_signing_components=["user_id"]), None,
     _o(NC, ["signatures.subsequent_signing_components"])),
    ("CS-ES-09", ex(signatures__subsequent_signing_components=[]), None,
     _o(NC, ["signatures.subsequent_signing_components"])),
    ("CS-ES-09", ex(signatures__subsequent_signing_components=["pin"]), None, _o(INV)),
    ("CS-ES-09", ex(signatures__components=["user_id", "biometric"],
                    signatures__subsequent_signing_components=["biometric"]), None, _o("compliant")),
    ("CS-ES-10", ex(roles=BASE["roles"] + [{"role_id": "proxy", "permissions": ["sign_on_behalf"]}],
                    security__passwords_retrievable=True), None,
     _o(NC, ["proxy", "security.passwords_retrievable"])),
    # --- BR
    ("CS-BR-01", ex(users=[dict(BASE["users"][1], qualified_person=False)] + BASE["users"][:1]), None, _o(NC, ["bob"])),
    ("CS-BR-01", ex(users=[dict(BASE["users"][1], qualified_person=False, status="disabled")]), None,
     _o("compliant")),
    ("CS-BR-01", ex(system__used_for_batch_certification=False, users=None), None, _o(NA)),
    ("CS-BR-02", ex(signatures__batch_release_requires_signature=False), None,
     _o(NC, ["signatures.batch_release_requires_signature"])),
    ("CS-BR-02", ex(system__electronic_signatures_used=False), None, _o(INV)),
    ("CS-BR-02", ex(system__electronic_signatures_used=False, signatures__batch_release_requires_signature=False),
     None, _o(NC, ["signatures.batch_release_requires_signature"])),
]


@pytest.mark.parametrize("rid,export,params,expected", CASES)
def test_outcome(rid, export, params, expected):
    out = run(rid, export, params)
    out.pop("due_date", None)
    assert out == expected


# ---- interval requirements (due_date)
@pytest.mark.parametrize("rid,section,field,param", [
    ("CS-BK-02", "backup", "last_successful_restore_test_date", "restore_test_interval_days"),
    ("CS-AT-09", "audit_trail", "last_review_date", "audit_trail_review_interval_days"),
    ("CS-PR-01", "periodic_review", "last_date", "periodic_review_interval_days"),
    ("CS-PW-10", "credential_review", "last_date", "credential_review_interval_days"),
])
def test_interval(rid, section, field, param):
    path = f"{section}.{field}"
    # due date itself is compliant; day after is not
    e = ex(**{f"{section}__{field}": "2025-12-17"})
    assert run(rid, e, P(**{param: 365})) == dict(_o("compliant"), due_date="2026-12-17")
    assert run(rid, e, P(**{param: 364})) == dict(_o(NC, [path]), due_date="2026-12-16")
    # never done: base = operational_since (IC-06)
    e = ex(**{f"{section}__{field}": None})
    assert run(rid, e, P(**{param: 36500})) == dict(_o("compliant"), due_date="2119-12-08")
    assert run(rid, e, P(**{param: 1}))["findings_mandatory"] == [path]
    # earlier than operational_since still counts as base
    e = ex(**{f"{section}__{field}": "2019-06-01"}, system__operational_since="2019-07-01")
    assert run(rid, e, P(**{param: 1}))["due_date"] == "2019-06-02"
    # not yet in GMP use -> not_applicable, before the date check and E3
    e = ex(system__operational_since="2027-01-01", **{f"{section}__{field}": "2027-06-01"})
    assert run(rid, e, P(**{param: _DEL})) == dict(_o(NA), due_date=None)
    # last date after evaluation date -> invalid_input, before E3
    e = ex(**{f"{section}__{field}": "2026-12-18"})
    assert run(rid, e, P(**{param: _DEL})) == dict(_o(INV), due_date=None)
    # E3
    assert run(rid, ex(), P(**{param: _DEL})) == dict(_o(PM), due_date=None)
    assert run(rid, ex(), P(**{param: 36501})) == dict(_o(INV), due_date=None)
    assert run(rid, ex(), P(**{param: "365"})) == dict(_o(INV), due_date=None)
    # beyond 9999-12-31 -> invalid_input
    e = ex(**{f"{section}__{field}": "9999-12-01"})
    assert run(rid, e, P(**{param: 30}), date="9999-12-31") == dict(_o("compliant"), due_date="9999-12-31")
    assert run(rid, e, P(**{param: 31}), date="9999-12-31") == dict(_o(INV), due_date=None)
    # evaluation_date validated
    assert run(rid, ex(), date="2026-02-30") == dict(_o(INV), due_date=None)
    assert run(rid, ex(), date=None) == dict(_o(INV), due_date=None)


def test_password_age_cs_pw_02():
    r = "CS-PW-02"
    assert run(r, ex(security__password_max_age_days=90)) == _o("compliant")
    # never expires or too long: compliant with a current periodic check (D6a)
    assert run(r, ex(security__password_max_age_days=None)) == _o("compliant")
    assert run(r, ex(security__password_max_age_days=3650)) == _o("compliant")
    both = ["credential_review.last_date", "security.password_max_age_days"]
    old = ex(security__password_max_age_days=3650, credential_review__last_date="2025-12-16")
    assert run(r, old) == _o(NC, both)
    assert run(r, ex(security__password_max_age_days=None, credential_review__last_date="2025-12-17")) == \
        _o("compliant")
    # expiry within the maximum: compliant whatever the credential check
    assert run(r, ex(credential_review__last_date="2000-01-01", system__operational_since="1999-01-01")) == \
        _o("compliant")
    # both parameters required (step 2)
    assert run(r, ex(), P(credential_review_interval_days=_DEL)) == _o(PM)
    assert run(r, ex(), P(max_password_age_days=_DEL, credential_review_interval_days=0)) == _o(INV)
    # step 1 before E3
    assert run(r, ex(credential_review__last_date="2026-12-18"), P(max_password_age_days=_DEL)) == _o(INV)
    # step 4: not yet in GMP use (only when expiry is not within the maximum)
    assert run(r, ex(system__operational_since="2027-01-01", credential_review__last_date=None,
                     security__password_max_age_days=None)) == _o(NA)
    assert run(r, ex(system__operational_since="2027-01-01", credential_review__last_date=None)) == _o("compliant")
    # no due_date key
    assert "due_date" not in run(r, old)
    # never checked: base operational_since
    assert run(r, ex(credential_review__last_date=None, security__password_max_age_days=None)) == \
        _o(NC, both)
    # external identity provider (IC-10)
    assert run(r, ex(security__password_authentication="external", credential_review__last_date="bad")) == _o(NA)


def test_e1_order_and_single_validation():
    # condition 1 false: later condition inputs are not validated
    e = ex(system__electronic_signatures_used=False, signatures__method=None, signatures__components=None)
    for rid in ("CS-PW-01", "CS-PW-03", "CS-ES-07", "CS-ES-01"):
        assert run(rid, e)["outcome"] == NA, rid
    # condition 1 input invalid -> invalid_input
    assert run("CS-ES-01", ex(system__electronic_signatures_used="yes"))["outcome"] == INV
    # contains: exact, case-sensitive; vocabulary checked in E1
    assert run("CS-PW-06", ex(signatures__components=["user_id", "Password"]))["outcome"] == INV
    assert run("CS-PW-06", ex(signatures__components=["user_id", "pin"]))["outcome"] == NA
    assert run("CS-PW-06", ex(signatures__components=["password"], security__failed_logins_logged="x"))["outcome"] \
        == NA


def test_missing_and_malformed_sections():
    assert run("CS-TM-01", ex(time=_DEL))["outcome"] == INV
    assert run("CS-TM-01", ex(time="not an object"))["outcome"] == INV
    # missing nullable field = null: allowed
    assert run("CS-BK-02", ex(backup__last_successful_restore_test_date=_DEL))["outcome"] == NC
    # unlisted malformed inputs are ignored (V1)
    assert run("CS-TM-01", ex(security="garbage", users=5))["outcome"] == "compliant"
    # export keys named like run inputs do not supply them
    e = ex()
    e["evaluation_date"] = EVAL
    e["company_parameters"] = PARAMS
    assert evaluate("CS-PR-01", e, None, None)["outcome"] == INV
    assert evaluate("CS-PR-01", e, EVAL, None)["outcome"] == PM


def test_dates_strict():
    for bad in ["2026-1-01", "20261201", "2026-12-17T00:00", "\u0662026-12-17", 20261217, "0000-01-01"]:
        assert run("CS-VA-01", ex(system__operational_since=bad))["outcome"] == INV, bad
    assert run("CS-VA-01", ex(system__operational_since="0001-01-01"))["outcome"] == "compliant"
    assert evaluate("CS-VA-01", BASE, dt.date(2026, 12, 17), None)["outcome"] == "compliant"
    assert evaluate("CS-VA-01", BASE, dt.datetime(2026, 12, 17), None)["outcome"] == INV


def test_parameters_not_needed_are_ignored():
    assert evaluate("CS-TM-01", BASE, EVAL, "garbage")["outcome"] == "compliant"
    assert evaluate("CS-PW-03", BASE, EVAL, "garbage")["outcome"] == INV
    assert evaluate("CS-PW-03", BASE, EVAL, None)["outcome"] == PM
    assert evaluate("CS-PW-03", BASE, EVAL, {"min_password_length": None})["outcome"] == PM


@pytest.mark.parametrize("rid", EXECUTABLE)
def test_invalid_input_never_raises(rid):
    for export in (None, {}, "x", [], {"system": [], "users": {}, "roles": "x", "signatures": 1}):
        for date in (EVAL, None, "garbage", 5):
            for params in (PARAMS, None, "x", {k: "x" for k in PARAMS}):
                out = evaluate(rid, export, date, params)
                assert out["outcome"] in CONV["outcomes"]["check"], rid
                assert out["findings_mandatory"] == [] and out["findings_recommendation"] == [], rid


def test_decision_name_alias_and_unknown_id():
    assert evaluate("audit_trail_enabled", BASE, EVAL, PARAMS) == evaluate("CS-AT-01", BASE, EVAL, PARAMS)
    with pytest.raises(ValueError):
        evaluate("CS-SC-01", BASE, EVAL, PARAMS)
    with pytest.raises(ValueError):
        evaluate("A1-CLS-01", BASE, EVAL, PARAMS)


def test_findings_sorted_by_code_point_and_unique():
    e = ex(users=BASE["users"] + [{"user_id": "Zed", "status": "active", "roles": ["admin", "operator"]},
                                  {"user_id": "adam", "status": "active", "roles": ["admin", "operator"]}])
    out = run("CS-AC-04", e)
    assert out["findings_recommendation"] == ["Zed", "adam"]


def test_order_independence_of_calls():
    """pyDMNrules models are cached; a previous call must not influence the next one."""
    bad = ex(audit_trail__events=[])
    first = run("CS-AT-04", bad)
    assert run("CS-AT-04") == _o("compliant")
    assert run("CS-AT-04", bad) == first


def test_xml_ids_unique_and_dmndi_complete():
    for file in DMN_FILES:
        root = et.parse(HERE / file).getroot()
        ids = [e.get("id") for e in root.iter() if e.get("id")]
        assert len(ids) == len(set(ids)), file
        shapes = {e.get("dmnElementRef") for e in root.iter("{https://www.omg.org/spec/DMN/20191111/DMNDI/}DMNShape")}
        elements = {e.get("id") for e in root.findall("d:decision", NS)} | \
            {e.get("id") for e in root.findall("d:inputData", NS)}
        assert shapes == elements, file
