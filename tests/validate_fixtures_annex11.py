"""Validate the branch-2 configuration fixtures (node N3) in code.

Checks, each failure printed and counted; exit code 1 if any failure:
  A. Schema against register: tests/fixtures/annex11/schema.yaml covers exactly the fields of
     conventions.config_model, run_inputs and company_parameters, with the register's types, enums, bounds,
     nullability and vocabularies; every requirement input (and every field named in "list of {...}") and every
     applies_if path exists in the schema.
  B. Fixtures against schema: compliant_system.yaml and every variant (patch applied) validate against the schema
     (jsonschema, draft 2020-12, format "date" asserted, integer = JSON integer only, never a float such as 8.0).
  C. Well-formedness beyond JSON Schema: key uniqueness (V6), role references (V7), and no invalid_input condition
     of a rule step (dates not after evaluation_date, component subsets, CS-BR-02 consistency, due date range).
  D. Variants: one file per executable requirement and none for anything else; the file name equals its
     requirement; the patch applies (RFC 6902 subset: test, add, remove, replace), changes the compliant system,
     and at least one changing operation touches an input listed by that requirement.

Usage: python tests/validate_fixtures_annex11.py [--fixtures DIR] [--register FILE]
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import re
import sys
from pathlib import Path

import jsonschema
import yaml

ROOT = Path(__file__).resolve().parent.parent
FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)


# ---------------------------------------------------------------- jsonschema validator


def _is_strict_integer(_checker, instance) -> bool:
    return isinstance(instance, int) and not isinstance(instance, bool)


_TYPE_CHECKER = jsonschema.Draft202012Validator.TYPE_CHECKER.redefine("integer", _is_strict_integer)
StrictValidator = jsonschema.validators.extend(jsonschema.Draft202012Validator, type_checker=_TYPE_CHECKER)

_FORMAT_CHECKER = jsonschema.FormatChecker()


@_FORMAT_CHECKER.checks("date", raises=ValueError)
def _check_date(instance) -> bool:
    if not isinstance(instance, str):
        return True  # type keyword reports non-strings
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", instance):
        raise ValueError("not YYYY-MM-DD")
    dt.date.fromisoformat(instance)  # raises for 0000-.., month 13, 2026-02-30 ...
    return True


# ---------------------------------------------------------------- A. schema against register


def resolve(schema: dict, node: dict) -> dict:
    while "$ref" in node:
        ref = node["$ref"]
        assert ref.startswith("#/$defs/"), ref
        extra = {k: v for k, v in node.items() if k != "$ref"}
        node = {**schema["$defs"][ref[len("#/$defs/"):]], **extra}
    return node


def ref_name(node: dict) -> str | None:
    ref = node.get("$ref")
    return ref[len("#/$defs/"):] if ref else None


def types_of(node: dict) -> set[str]:
    t = node.get("type")
    if t is None:
        return set()
    return {t} if isinstance(t, str) else set(t)


def check_field(schema: dict, where: str, desc: str, node: dict, vocab: dict) -> None:
    """Compare one schema field with its config_model description string."""
    head = re.split(r" \(|:", desc, maxsplit=1)[0].strip()
    or_null = "or null" in desc
    r = resolve(schema, node)

    def expect(cond: bool, what: str) -> None:
        if not cond:
            fail(f"A {where}: {what} (register: {desc!r})")

    if re.fullmatch(r"[a-z_]+( \| [a-z_]+)+", head):
        expect(r.get("enum") == [v.strip() for v in head.split("|")], f"enum {r.get('enum')}")
    elif head.startswith("boolean"):
        expect(types_of(r) == {"boolean"}, f"type {r.get('type')}")
    elif head.startswith("ISO date"):
        expect(ref_name(node) == ("date_or_null" if or_null else "date"), f"$ref {node.get('$ref')}")
    elif head.startswith("integer"):
        expect(types_of(r) == ({"integer", "null"} if or_null else {"integer"}), f"type {r.get('type')}")
        m = re.match(r"integer >= (\d+)", head)
        rng = re.match(r"integer (\d+)\.\.(\d+)", head)
        if m:
            expect(r.get("minimum") == int(m.group(1)) and "maximum" not in r, f"bounds {r.get('minimum')}..{r.get('maximum')}")
        elif rng:
            expect((r.get("minimum"), r.get("maximum")) == (int(rng.group(1)), int(rng.group(2))),
                   f"bounds {r.get('minimum')}..{r.get('maximum')}")
        else:
            fail(f"A {where}: cannot parse integer description {desc!r}")
    elif head.startswith("list of values from vocabularies."):
        name = head.split("vocabularies.")[1].split()[0]
        items = resolve(schema, r.get("items", {}))
        expect(types_of(r) == {"array"}, "not an array")
        expect(name in vocab and items.get("enum") == vocab[name], f"items enum {items.get('enum')} != vocabularies.{name}")
    elif head.startswith("list of role_id values"):
        expect(types_of(r) == {"array"} and ref_name(r.get("items", {})) == "role_reference", "items not role_reference")
    elif head.startswith("list of non-empty strings"):
        expect(types_of(r) == {"array"} and ref_name(r.get("items", {})) == "non_empty_string", "items not non_empty_string")
        expect(("at least one" in desc) == (r.get("minItems") == 1), f"minItems {r.get('minItems')}")
    elif head.startswith("non-empty string"):
        expect(ref_name(node) == "non_empty_string", f"$ref {node.get('$ref')}")
    elif head.startswith("string or null"):
        expect(types_of(r) == {"string", "null"}, f"type {r.get('type')}")
    else:
        fail(f"A {where}: description not understood by the validator: {desc!r}")


def check_schema_against_register(schema: dict, reg: dict) -> None:
    conv = reg["conventions"]
    model, vocab, params = conv["config_model"], conv["vocabularies"], conv["company_parameters"]
    props = schema["properties"]

    expected_top = set(model) | set(conv["run_inputs"]) | {"company_parameters"}
    if set(props) != expected_top:
        fail(f"A top level: schema {sorted(set(props) ^ expected_top)} differ from register")
    if set(schema.get("required", [])) != expected_top:
        fail("A top level: required list differs from register sections")
    if schema.get("additionalProperties") is not False:
        fail("A top level: additionalProperties must be false")

    for vname, values in vocab.items():
        if vname in ("gmp_permissions", "admin_permissions", "read_only_permissions", "owner_only_components"):
            base = vocab["permissions"] if vname != "owner_only_components" else vocab["signature_components"]
            if not set(values) <= set(base):
                fail(f"A vocabularies.{vname} not a subset of its base vocabulary")

    for section, spec in model.items():
        if section not in props:
            continue
        node = resolve(schema, props[section])
        if isinstance(spec, list):  # list of objects
            fields = spec[0]
            if types_of(node) != {"array"}:
                fail(f"A {section}: must be an array")
                continue
            obj = resolve(schema, node["items"])
        else:
            fields, obj = spec, node
        sprops = obj.get("properties", {})
        if set(sprops) != set(fields):
            fail(f"A {section}: fields {sorted(set(sprops) ^ set(fields))} differ from register")
        if set(obj.get("required", [])) != set(fields):
            fail(f"A {section}: required differs from register fields")
        if obj.get("additionalProperties") is not False:
            fail(f"A {section}: additionalProperties must be false")
        for f, desc in fields.items():
            if f in sprops:
                check_field(schema, f"{section}.{f}", str(desc), sprops[f], vocab)
    if model["record_types"] and resolve(schema, props["record_types"]).get("minItems") != 1:
        fail("A record_types: minItems must be 1 (V4)")

    for run_input in conv["run_inputs"]:
        if ref_name(props.get(run_input, {})) != "date":
            fail(f"A {run_input}: must be a date")

    cp = resolve(schema, props["company_parameters"])
    if set(cp.get("properties", {})) != set(params) or set(cp.get("required", [])) != set(params):
        fail("A company_parameters: names differ from register")
    for name, spec in params.items():
        if name in cp.get("properties", {}):
            check_field(schema, f"company_parameters.{name}", spec["type"], cp["properties"][name], vocab)

    # every requirement input / applies_if path exists in the schema
    for req in reg["requirements"]:
        if not req.get("executable"):
            continue
        paths = list(req.get("inputs", {}))
        for cond in (req.get("applies_if") or "").split(" and "):
            if cond:
                paths.append(re.split(r" == | contains ", cond)[0].strip())
        for p in paths:
            if not schema_has_path(schema, p):
                fail(f"A {req['id']}: input {p!r} not in schema")
        for p, desc in req.get("inputs", {}).items():
            m = re.match(r"list of \{([^}]*)\}", str(desc))
            if m:
                items = resolve(schema, resolve(schema, props[p])["items"]).get("properties", {})
                for f in (x.strip() for x in m.group(1).split(",")):
                    if f not in items:
                        fail(f"A {req['id']}: field {p}[].{f} not in schema")


def schema_has_path(schema: dict, path: str) -> bool:
    node = schema
    for part in path.split("."):
        node = resolve(schema, node)
        if types_of(node) == {"array"}:
            node = resolve(schema, node["items"])
        if part not in node.get("properties", {}):
            return False
        node = node["properties"][part]
    return True


# ---------------------------------------------------------------- C. well-formedness beyond JSON Schema


def date_or_none(s):
    try:
        return dt.date.fromisoformat(s) if isinstance(s, str) else None
    except ValueError:
        return None


def check_consistency(name: str, fx: dict) -> None:
    def bad(msg):
        fail(f"C {name}: {msg}")

    for lst, key in (("record_types", "name"), ("roles", "role_id"), ("users", "user_id"),
                     ("approved_access", "user_id"), ("change_log", "change_id")):
        keys = [e.get(key) for e in fx.get(lst) or [] if isinstance(e, dict)]
        dups = sorted({k for k in keys if keys.count(k) > 1}, key=str)
        if dups:
            bad(f"duplicate {lst}[].{key} {dups} (V6)")
    role_ids = {r.get("role_id") for r in fx.get("roles") or [] if isinstance(r, dict)}
    for lst in ("users", "approved_access"):
        for e in fx.get(lst) or []:
            if isinstance(e, dict):
                for r in e.get("roles") or []:
                    if r not in role_ids:
                        bad(f"{lst} {e.get('user_id')!r} refers to unknown role {r!r} (V7)")

    ev = date_or_none(fx.get("evaluation_date"))
    for section, field in (("backup", "last_successful_restore_test_date"), ("audit_trail", "last_review_date"),
                           ("periodic_review", "last_date"), ("credential_review", "last_date")):
        d = date_or_none((fx.get(section) or {}).get(field))
        if d and ev and d > ev:
            bad(f"{section}.{field} after evaluation_date (invalid_input in its rule)")
    # interval due dates must stay within 9999-12-31 (value_ranges.date_arithmetic)
    cp = fx.get("company_parameters") or {}
    op = date_or_none((fx.get("system") or {}).get("operational_since"))
    for section, field, param in (("backup", "last_successful_restore_test_date", "restore_test_interval_days"),
                                  ("audit_trail", "last_review_date", "audit_trail_review_interval_days"),
                                  ("periodic_review", "last_date", "periodic_review_interval_days"),
                                  ("credential_review", "last_date", "credential_review_interval_days")):
        base = date_or_none((fx.get(section) or {}).get(field)) or op
        n = cp.get(param)
        if base and isinstance(n, int) and not isinstance(n, bool):
            if base.toordinal() + n > dt.date.max.toordinal():
                bad(f"due date of {section}.{field} beyond 9999-12-31")

    sig = fx.get("signatures") or {}
    comps = set(sig.get("components") or [])
    for f in ("first_signing_components", "non_continuous_signing_components", "subsequent_signing_components"):
        extra = set(sig.get(f) or []) - comps
        if extra:
            bad(f"signatures.{f} has {sorted(extra)} not in components (invalid_input in CS-ES-08/CS-ES-09)")
    if sig.get("batch_release_requires_signature") is True and (fx.get("system") or {}).get("electronic_signatures_used") is False:
        bad("batch_release_requires_signature without electronic signatures (invalid_input in CS-BR-02)")


# ---------------------------------------------------------------- D. variants (JSON Patch subset)


def _split(path: str) -> list[str]:
    if not path.startswith("/"):
        raise ValueError(f"bad path {path!r}")
    return [p.replace("~1", "/").replace("~0", "~") for p in path[1:].split("/")]


def apply_patch(doc, patch: list):
    doc = copy.deepcopy(doc)
    for op in patch:
        kind, parts = op["op"], _split(op["path"])
        parent = doc
        for p in parts[:-1]:
            parent = parent[int(p)] if isinstance(parent, list) else parent[p]
        last = parts[-1]
        if isinstance(parent, list):
            idx = len(parent) if (last == "-" and kind == "add") else int(last)
            if kind != "add" and not 0 <= idx < len(parent):
                raise IndexError(op["path"])
            if kind == "test":
                if parent[idx] != op["value"]:
                    raise ValueError(f"test failed at {op['path']}: {parent[idx]!r} != {op['value']!r}")
            elif kind == "add":
                parent.insert(idx, copy.deepcopy(op["value"]))
            elif kind == "replace":
                parent[idx] = copy.deepcopy(op["value"])
            elif kind == "remove":
                del parent[idx]
            else:
                raise ValueError(f"unsupported op {kind}")
        else:
            if kind == "test":
                if parent[last] != op["value"]:
                    raise ValueError(f"test failed at {op['path']}: {parent[last]!r} != {op['value']!r}")
            elif kind == "add":
                parent[last] = copy.deepcopy(op["value"])
            elif kind == "replace":
                if last not in parent:
                    raise KeyError(op["path"])
                parent[last] = copy.deepcopy(op["value"])
            elif kind == "remove":
                del parent[last]
            else:
                raise ValueError(f"unsupported op {kind}")
    return doc


def touched_input(op_path: str, inputs: list[str]) -> bool:
    parts = _split(op_path)
    if parts[0] in ("record_types", "roles", "users", "approved_access", "change_log"):
        return parts[0] in inputs
    if parts[0] in ("evaluation_date",):
        return "evaluation_date" in inputs
    if parts[0] == "company_parameters":
        return False
    return ".".join(parts[:2]) in inputs


# ---------------------------------------------------------------- main


def load(path: Path):
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", type=Path, default=ROOT / "tests" / "fixtures" / "annex11")
    ap.add_argument("--register", type=Path, default=ROOT / "register" / "annex11_part11.yaml")
    args = ap.parse_args()

    reg = load(args.register)
    schema = load(args.fixtures / "schema.yaml")
    StrictValidator.check_schema(schema)
    validator = StrictValidator(schema, format_checker=_FORMAT_CHECKER)

    check_schema_against_register(schema, reg)

    def validate(name: str, fx) -> None:
        for err in sorted(validator.iter_errors(fx), key=lambda e: list(e.absolute_path)):
            loc = "/" + "/".join(str(p) for p in err.absolute_path)
            fail(f"B {name}: {loc}: {err.message}")
        if isinstance(fx, dict):
            check_consistency(name, fx)

    compliant = load(args.fixtures / "compliant_system.yaml")
    validate("compliant_system.yaml", compliant)

    executable = {r["id"]: r for r in reg["requirements"] if r.get("executable")}
    variant_files = sorted((args.fixtures / "variants").glob("*.yaml"))
    seen: dict[str, str] = {}
    for vf in variant_files:
        name = f"variants/{vf.name}"
        v = load(vf)
        if not isinstance(v, dict) or set(v) != {"requirement", "description", "patch"}:
            fail(f"D {name}: keys must be exactly requirement, description, patch")
            continue
        rid = v["requirement"]
        if vf.stem != rid:
            fail(f"D {name}: requirement {rid!r} does not match the file name")
        if rid not in executable:
            fail(f"D {name}: {rid!r} is not an executable requirement of the register")
            continue
        if rid in seen:
            fail(f"D {name}: second variant for {rid} (also {seen[rid]})")
        seen[rid] = name
        if not isinstance(v["description"], str) or not v["description"].strip():
            fail(f"D {name}: empty description")
        patch = v["patch"]
        if not isinstance(patch, list) or not patch:
            fail(f"D {name}: patch must be a non-empty list")
            continue
        try:
            fx = apply_patch(compliant, patch)
        except Exception as exc:  # noqa: BLE001 - every patch error is a fixture failure
            fail(f"D {name}: patch does not apply: {exc!r}")
            continue
        if fx == compliant:
            fail(f"D {name}: patch does not change the compliant system")
        inputs = list(executable[rid].get("inputs", {}))
        changing = [op for op in patch if op["op"] != "test"]
        if not any(touched_input(op["path"], inputs) for op in changing):
            fail(f"D {name}: no patch operation touches an input of {rid} ({inputs})")
        validate(name, fx)

    missing = sorted(set(executable) - set(seen))
    for rid in missing:
        fail(f"D coverage: no variant for executable requirement {rid}")

    print(f"register: {args.register.relative_to(ROOT) if args.register.is_relative_to(ROOT) else args.register}"
          f" v{reg['catalog']['register_version']}, executable requirements: {len(executable)}")
    print(f"fixtures: compliant_system.yaml + {len(variant_files)} variants; requirements with a variant: "
          f"{len(seen)}/{len(executable)}")
    if FAILURES:
        print(f"FAIL: {len(FAILURES)} problem(s)")
        for f in FAILURES:
            print("  " + f)
        return 1
    print("OK: schema matches register; every fixture validates; every executable requirement has one variant")
    return 0


if __name__ == "__main__":
    sys.exit(main())
