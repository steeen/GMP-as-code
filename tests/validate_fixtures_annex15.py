"""Validate the branch-3 validation status export fixtures (node N3) in code.

Checks, each failure printed and counted; exit code 1 if any failure:
  A. Schema against register, both ways: tests/fixtures/annex15/schema.yaml has exactly the sections and fields of
     conventions.export_model (nested lists included), run_inputs and company_parameters, with the register's types,
     enums (each equal to a vocabulary), bounds, nullability, the V11 decimal pattern and the V14 id pattern; every
     requirement input, every field named in "list of {...}" (nested) and every parameter exists in the schema.
  B. Fixtures against schema: compliant_site.yaml and every variant (patch applied) validate against the schema
     (jsonschema draft 2020-12, format "date" asserted, integer = JSON integer only, never 8.0 or a boolean).
  C. Well-formedness the schema cannot express, derived from the register text where possible:
     V6 key uniqueness (keys parsed from V6; stage_id within an item; impacts per change; limit triple),
     V10 references (parsed from the field descriptions), V12 (event) dates (fields marked "(event)"),
     V13 constraints (parsed from "(order a <= b)", "not null only if", "not null exactly when", "differs from",
     "same cycle_type"; every description carrying such a phrase must parse), V15, V16, V17, and the rule-step
     invalid_input / parameter_missing conditions (A15-CM-02 step 1, interval due dates <= 9999-12-31, needed keys of
     requalification_interval_days_by_class for the items in GMP use).
  D. Variants: one file per executable requirement and none for anything else; the file name equals its
     requirement; the patch applies (RFC 6902 subset: test, add, remove, replace), changes the compliant site,
     and at least one changing operation touches a field (or parameter, or evaluation_date) that the requirement lists.

Usage: python tests/validate_fixtures_annex15.py [--fixtures DIR] [--register FILE]
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import re
import sys
from fractions import Fraction
from pathlib import Path

import jsonschema
import yaml

ROOT = Path(__file__).resolve().parent.parent
FAILURES: list[str] = []
NOTES: list[str] = []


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
        return True
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", instance):
        raise ValueError("not YYYY-MM-DD")
    dt.date.fromisoformat(instance)  # raises for 0000-.., month 13, 2026-02-30 ...
    return True


# ---------------------------------------------------------------- register helpers


def model_fields(model: dict, prefix: str = ""):
    """Yield (path, field, spec) for every field of export_model; spec is a str or a nested list of one dict."""
    for section, spec in model.items():
        path = f"{prefix}{section}"
        if isinstance(spec, list):
            for f, d in spec[0].items():
                yield path, f, d
                if isinstance(d, list):
                    yield from model_fields({f: d}, prefix=f"{path}.")
        else:
            raise AssertionError(f"export_model section {path} is not a list of objects")


def parse_list_spec(s: str) -> list[str]:
    """'list of {a, b: list of {c, d}}' -> ['a', 'b', 'b.c', 'b.d']."""
    s = s.strip()
    m = re.match(r"list of \{(.*)\}$", s, re.S)
    if not m:
        return []
    body, out, depth, cur = m.group(1), [], 0, ""
    parts = []
    for ch in body:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    for p in (x.strip() for x in parts):
        if ":" in p:
            name, rest = p.split(":", 1)
            name = name.strip()
            out.append(name)
            out.extend(f"{name}.{sub}" for sub in parse_list_spec(rest))
        else:
            out.append(p)
    return out


def requirement_paths(req: dict) -> set[str]:
    """Dot paths of every section and field a requirement lists, e.g. items, items.stages, items.stages.stage_id."""
    paths = set()
    for inp, desc in (req.get("inputs") or {}).items():
        paths.add(inp)
        for f in parse_list_spec(str(desc)):
            parts = f.split(".")
            for i in range(1, len(parts) + 1):
                paths.add(".".join([inp] + parts[:i]))
    return paths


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


def head_of(desc: str) -> str:
    return re.split(r" \(|:|;|,", desc, maxsplit=1)[0].strip()


def is_or_null(desc: str) -> bool:
    return re.search(r"\bor null\b", desc) is not None


def check_field(schema: dict, where: str, desc: str, node: dict, vocab: dict) -> None:
    head, or_null = head_of(desc), is_or_null(desc)
    r = resolve(schema, node)

    def expect(cond: bool, what: str) -> None:
        if not cond:
            fail(f"A {where}: {what} (register: {desc!r})")

    if re.fullmatch(r"[a-z_]+( \| [a-z_]+)+", head):
        values = [v.strip() for v in head.split("|")]
        expect(r.get("enum") == values + ([None] if or_null else []), f"enum {r.get('enum')}")
        expect(values in vocab.values(), f"enum {values} equals no vocabulary")
    elif head == "boolean":
        expect(types_of(r) == ({"boolean", "null"} if or_null else {"boolean"}), f"type {r.get('type')}")
    elif head == "ISO date" or head.startswith("ISO date of "):
        expect(ref_name(node) == ("date_or_null" if or_null else "date"), f"$ref {node.get('$ref')}")
    elif head.startswith("integer"):
        expect(types_of(r) == ({"integer", "null"} if or_null else {"integer"}), f"type {r.get('type')}")
        m = re.fullmatch(r"integer >= (\d+)", head)
        rng = re.fullmatch(r"integer (\d+)\.\.(\d+)", head)
        if m:
            expect(r.get("minimum") == int(m.group(1)) and "maximum" not in r, f"bounds {r.get('minimum')}..{r.get('maximum')}")
        elif rng:
            expect((r.get("minimum"), r.get("maximum")) == (int(rng.group(1)), int(rng.group(2))),
                   f"bounds {r.get('minimum')}..{r.get('maximum')}")
        else:
            fail(f"A {where}: cannot parse integer description {desc!r}")
    elif head in ("decimal > 0", "decimal >= 0"):
        base = "decimal_positive" if head == "decimal > 0" else "decimal"
        expect(ref_name(node) == (base + "_or_null" if or_null else base), f"$ref {node.get('$ref')}")
    elif head in ("id string", "product id", "id string of a stage of that item"):
        expect(ref_name(node) == ("id_string_or_null" if or_null else "id_string"), f"$ref {node.get('$ref')}")
    elif head == "non-empty string":
        expect(ref_name(node) == "non_empty_string", f"$ref {node.get('$ref')}")
    elif head.startswith("list of values from vocabularies."):
        name = head.split("vocabularies.")[1].split()[0]
        items = resolve(schema, r.get("items", {}))
        expect(types_of(r) == {"array"}, "not an array")
        expect(name in vocab and items.get("enum") == vocab[name], f"items enum {items.get('enum')} != vocabularies.{name}")
        expect(("at least one" in desc) == (r.get("minItems") == 1), f"minItems {r.get('minItems')}")
        expect("uniqueItems" not in r, "uniqueItems not allowed (V5: duplicates allowed)")
    elif head in ("list of id strings", "list of product ids"):
        expect(types_of(r) == {"array"} and ref_name(r.get("items", {})) == "id_string", "items not id_string")
        expect("minItems" not in r and "uniqueItems" not in r, "list may be empty and may hold duplicates (V4, V5)")
    elif head.startswith("mapping of non-empty string to integer"):
        rng = re.search(r"integer (\d+)\.\.(\d+)", desc)
        ap = resolve(schema, r.get("additionalProperties") or {})
        expect(types_of(r) == {"object"}, "not an object")
        expect(ref_name(r.get("propertyNames", {})) == "non_empty_string", "propertyNames not non_empty_string")
        expect(rng is not None and types_of(ap) == {"integer"}
               and (ap.get("minimum"), ap.get("maximum")) == (int(rng.group(1)), int(rng.group(2))), "value bounds")
    else:
        fail(f"A {where}: description not understood by the validator: {desc!r}")


def schema_node(schema: dict, path: str) -> dict | None:
    node = schema
    for part in path.split("."):
        node = resolve(schema, node)
        if types_of(node) == {"array"}:
            node = resolve(schema, node["items"])
        if part not in node.get("properties", {}):
            return None
        node = node["properties"][part]
    return node


def check_schema_against_register(schema: dict, reg: dict) -> None:
    conv = reg["conventions"]
    model, vocab, params = conv["export_model"], conv["vocabularies"], conv["company_parameters"]
    props = schema["properties"]

    expected_top = set(model) | set(conv["run_inputs"]) | {"company_parameters"}
    if set(props) != expected_top:
        fail(f"A top level: {sorted(set(props) ^ expected_top)} differ from register")
    if set(schema.get("required", [])) != expected_top:
        fail("A top level: required list differs from register sections")
    if schema.get("additionalProperties") is not False:
        fail("A top level: additionalProperties must be false")

    # V11 decimal pattern and V14 id string, copied from the register text
    m = re.search(r"matching (\^.*?\$) ", conv["validation"])
    if not m or schema["$defs"]["decimal"].get("pattern") != m.group(1):
        fail(f"A $defs.decimal: pattern differs from V11 ({m.group(1) if m else 'V11 not found'})")
    if schema["$defs"]["decimal"].get("type") != "string":
        fail("A $defs.decimal: must be a JSON string (V11, D15)")
    idd = schema["$defs"]["id_string"]
    if not ("does not contain the character \"/\"" in conv["validation"] and idd.get("pattern") == "^[^/]+$"
            and idd.get("minLength") == 1):
        fail("A $defs.id_string: must be non-empty and exclude '/' (V14)")

    # every export field, both ways (nested lists included)
    sections = {p for p, _, _ in model_fields(model)} | set(model)
    for path in sorted(sections):
        node = schema_node(schema, path)
        if node is None:
            fail(f"A {path}: missing in schema")
            continue
        arr = resolve(schema, node)
        if types_of(arr) != {"array"}:
            fail(f"A {path}: must be an array")
            continue
        if "minItems" in arr:
            fail(f"A {path}: lists may be empty (V4)")
        obj = resolve(schema, arr["items"])
        fields = {f: d for p, f, d in model_fields(model) if p == path}
        sprops = obj.get("properties", {})
        if set(sprops) != set(fields):
            fail(f"A {path}: fields {sorted(set(sprops) ^ set(fields))} differ from register")
        if set(obj.get("required", [])) != set(fields):
            fail(f"A {path}: required differs from register fields")
        if obj.get("additionalProperties") is not False:
            fail(f"A {path}: additionalProperties must be false")
        for f, d in fields.items():
            if f in sprops and not isinstance(d, list):
                check_field(schema, f"{path}.{f}", str(d), sprops[f], vocab)

    used_vocab = set()
    for _, _, d in model_fields(model):
        if isinstance(d, str):
            h = head_of(d)
            if "|" in h:
                used_vocab.update(k for k, v in vocab.items() if v == [x.strip() for x in h.split("|")])
            mm = re.search(r"vocabularies\.(\w+)", d)
            if mm:
                used_vocab.add(mm.group(1))
    output_only = {"limit_sources"}  # outputs.evaluated_results limit_source, not an export field
    for name in sorted(set(vocab) - used_vocab - output_only):
        fail(f"A vocabularies.{name}: used by no export field")

    for run_input in conv["run_inputs"]:
        if ref_name(props.get(run_input, {})) != "date":
            fail(f"A {run_input}: must be a date")

    cp = resolve(schema, props["company_parameters"])
    if set(cp.get("properties", {})) != set(params) or set(cp.get("required", [])) != set(params):
        fail("A company_parameters: names differ from register")
    if cp.get("additionalProperties") is not False:
        fail("A company_parameters: additionalProperties must be false")
    for name, spec in params.items():
        if name in cp.get("properties", {}):
            check_field(schema, f"company_parameters.{name}", spec["type"], cp["properties"][name], vocab)

    read = set()
    for req in reg["requirements"]:
        if not req.get("executable"):
            continue
        for p in sorted(requirement_paths(req)):
            read.add(p)
            if schema_node(schema, p) is None:
                fail(f"A {req['id']}: input {p!r} not in schema")
        for p in req.get("parameters") or {}:
            if p not in params:
                fail(f"A {req['id']}: parameter {p!r} not in company_parameters")
    unread = sorted(f"{p}.{f}" for p, f, d in model_fields(model) if f"{p}.{f}" not in read)
    NOTES.append(f"export fields read by no executable requirement (informational): {', '.join(unread) or 'none'}")


# ---------------------------------------------------------------- C. well-formedness beyond JSON Schema


def date_or_none(s):
    try:
        return dt.date.fromisoformat(s) if isinstance(s, str) else None
    except ValueError:
        return None


def walk(fx: dict, model: dict):
    """Yield (path, obj, parents) for every object of every export list; parents = tuple of enclosing objects."""
    def rec(path, lst, spec, parents):
        for o in lst if isinstance(lst, list) else []:
            if not isinstance(o, dict):
                continue
            yield path, o, parents
            for f, d in spec.items():
                if isinstance(d, list):
                    yield from rec(f"{path}.{f}", o.get(f), d[0], parents + (o,))
    for section, spec in model.items():
        yield from rec(section, fx.get(section), spec[0], ())


def parse_constraints(model: dict) -> list[tuple]:
    """V13 constraints from the export_model text. Each description carrying a marker phrase must yield one."""
    out, markers = [], ("(order", "not null only if", "not null exactly when", "differs from", "same cycle_type")
    for path, f, d in model_fields(model):
        if not isinstance(d, str):
            continue
        found = 0
        for m in re.finditer(r"\(order (\w+) <= (\w+)\)(?: when (\w+) == (\w+))?", d):
            cond = (m.group(3), "==", m.group(4)) if m.group(3) else None
            out.append((path, "order", m.group(1), m.group(2), cond)); found += 1
        for kind in ("only if", "exactly when"):
            m = re.search(rf"not null {kind} (\w+) (?:== (\w+)|is not null)", d)
            if m:
                cond = (m.group(1), "==", m.group(2)) if m.group(2) else (m.group(1), "notnull", None)
                out.append((path, kind.replace(" ", "_"), f, None, cond)); found += 1
        m = re.search(r"differs from (\w+)", d)
        if m:
            out.append((path, "differs", f, m.group(1), None)); found += 1
        if "same cycle_type" in d:
            out.append((path, "same_cycle_type", f, "cycle_type", None)); found += 1
        expected = sum(d.count(mk) for mk in markers)
        if found != expected:
            fail(f"C register: {path}.{f}: {expected} constraint phrase(s), {found} parsed: {d!r}")
    return out


def literal(v: str):
    return {"true": True, "false": False}.get(v, v)


def cond_true(o: dict, cond) -> bool:
    field, op, val = cond
    return o.get(field) is not None if op == "notnull" else o.get(field) == literal(val)


def as_comparable(v):
    if isinstance(v, str) and re.fullmatch(r"[0-9]+(\.[0-9]+)?", v):
        return Fraction(v)
    return v


def parse_references(model: dict) -> list[tuple]:
    """(path, field, target) from the field descriptions; target = (list, key) | 'poly' | 'stage'."""
    refs = []
    for path, f, d in model_fields(model):
        if not isinstance(d, str):
            continue
        if "must exist in the list named by object_type" in d:
            refs.append((path, f, "poly", "must exist"))
        elif "of a stage of that item" in d:
            refs.append((path, f, "stage", "V10 text"))
        else:
            m = re.search(r"(\w+)\[\]\.(\w+)", d)
            if m:
                marked = "must exist" if "must exist" in d else ("product id" if "product id" in d else "unmarked")
                refs.append((path, f, (m.group(1), m.group(2)), marked))
    return refs


def check_consistency(name: str, fx: dict, reg: dict) -> None:
    def bad(msg):
        fail(f"C {name}: {msg}")

    conv = reg["conventions"]
    model = conv["export_model"]
    objs = list(walk(fx, model))

    # V6 keys, parsed from the V6 text
    v6 = conv["validation"].split("V6.")[1].split("V7.")[0]
    for lst, key in re.findall(r"(\w+)\[\]\.(\w+)", v6):
        if lst == "stages":
            for item in fx.get("items") or []:
                ids = [s.get(key) for s in item.get("stages") or [] if isinstance(s, dict)]
                dups = sorted({k for k in ids if ids.count(k) > 1}, key=str)
                if dups:
                    bad(f"duplicate stage_id {dups} in item {item.get('item_id')!r} (V6)")
            continue
        keys = [o.get(key) for p, o, _ in objs if p == lst]
        dups = sorted({k for k in keys if keys.count(k) > 1}, key=str)
        if dups:
            bad(f"duplicate {lst}[].{key} {dups} (V6)")
    if "(object_type, object_id) must be unique within the impacts" not in v6 or "(train_id, previous_product, next_product)" not in v6:
        bad("register V6 text changed: impacts pair / limit triple no longer found")
    for c in fx.get("changes") or []:
        pairs = [(i.get("object_type"), i.get("object_id")) for i in c.get("impacts") or []]
        if len(pairs) != len(set(pairs)):
            bad(f"duplicate (object_type, object_id) in impacts of {c.get('change_id')!r} (V6)")
    triples = [(lm.get("train_id"), lm.get("previous_product"), lm.get("next_product")) for lm in fx.get("cleaning_limits") or []]
    if len(triples) != len(set(triples)):
        bad("duplicate (train_id, previous_product, next_product) in cleaning_limits (V6)")

    # V10 references
    index: dict[tuple, set] = {}  # (top-level list, field) -> values, for every scalar field of top-level objects
    for p, o, parents in objs:
        if not parents:
            for f, v in o.items():
                if isinstance(v, str):
                    index.setdefault((p, f), set()).add(v)
    poly = {"item": ("items", "item_id"), "process": ("processes", "process_id"),
            "cleaning_procedure": ("cleaning_procedures", "procedure_id")}
    items_by_id = {i.get("item_id"): i for i in fx.get("items") or []}
    for path, f, target, marked in parse_references(model):
        for p, o, _ in objs:
            if p != path or o.get(f) is None:
                continue
            vals = o[f] if isinstance(o[f], list) else [o[f]]
            if target == "poly":
                tgt = poly.get(o.get("object_type"))
                for v in vals:
                    if tgt is None or v not in index.get(tgt, set()):
                        bad(f"{path}.{f} {v!r} does not resolve for object_type {o.get('object_type')!r} (V10)")
            elif target == "stage":
                item = items_by_id.get(o.get("object_id")) if o.get("object_type") == "item" else None
                stage_ids = {s.get("stage_id") for s in (item or {}).get("stages") or []}
                for v in vals:
                    if v not in stage_ids:
                        bad(f"{path}.{f} {v!r} is not a stage of {o.get('object_id')!r} (V10)")
            else:
                for v in vals:
                    if v not in index.get(target, set()):
                        bad(f"{path}.{f} {v!r} not in {target[0]}[].{target[1]} (V10, {marked})")

    # V12 (event) dates
    ev = date_or_none(fx.get("evaluation_date"))
    event_fields = {(p, f) for p, f, d in model_fields(model) if isinstance(d, str) and "(event)" in d}
    for p, o, _ in objs:
        for f in o:
            d = date_or_none(o.get(f))
            if (p, f) in event_fields and d and ev and d > ev:
                bad(f"{p}.{f} {o[f]} of {first_id(o)} after evaluation_date (V12)")

    # V13 constraints, parsed from the register
    for path, kind, a, b, cond in parse_constraints(model):
        if kind == "same_cycle_type":
            for item in fx.get("items") or []:
                seen = {}
                for s in item.get("stages") or []:
                    t = seen.setdefault(s.get("cycle_id"), s.get("cycle_type"))
                    if t != s.get("cycle_type"):
                        bad(f"item {item.get('item_id')!r} cycle {s.get('cycle_id')!r} has two cycle_types (V13)")
            continue
        for p, o, _ in objs:
            if p != path:
                continue
            if kind == "order":
                if cond and not cond_true(o, cond):
                    continue
                x, y = as_comparable(o.get(a)), as_comparable(o.get(b))
                if x is not None and y is not None and type(x) is type(y) and x > y:
                    bad(f"{path} {first_id(o)}: {a} {o.get(a)} > {b} {o.get(b)} (V13)")
            elif kind == "only_if":
                if o.get(a) is not None and not cond_true(o, cond):
                    bad(f"{path} {first_id(o)}: {a} not null although {cond} is false (V13)")
            elif kind == "exactly_when":
                if (o.get(a) is not None) != cond_true(o, cond):
                    bad(f"{path} {first_id(o)}: {a} null-ness does not match {cond} (V13)")
            elif kind == "differs":
                if o.get(a) == o.get(b):
                    bad(f"{path} {first_id(o)}: {a} equals {b} (V13)")

    # V15, V16, V17
    allowed = [{"iq"}, {"oq"}, {"pq"}, {"iq", "oq"}, {"oq", "pq"}, {"iq", "oq", "pq"}]
    for item in fx.get("items") or []:
        iid = item.get("item_id")
        stages = [s for s in item.get("stages") or [] if isinstance(s, dict)]
        for s in stages:
            if set(s.get("covers") or []) not in allowed:
                bad(f"item {iid!r} stage {s.get('stage_id')!r} covers {s.get('covers')} not contiguous (V15)")
        initial = {s.get("cycle_id") for s in stages if s.get("cycle_type") == "initial"}
        if len(initial) > 1:
            bad(f"item {iid!r} has {len(initial)} initial cycle_ids {sorted(initial)} (V16)")
        if item.get("pq_required") is True and item.get("pq_with_process_validation") is True:
            for s in stages:
                if s.get("superseded") is False and {"oq", "pq"} <= set(s.get("covers") or []):
                    bad(f"item {iid!r} stage {s.get('stage_id')!r} covers oq and pq although PQ is done with "
                        f"process validation (V17)")

    # rule-step conditions: A15-CM-02 step 1
    limits = {lm.get("limit_id"): lm for lm in fx.get("cleaning_limits") or []}
    for r in fx.get("residue_results") or []:
        lm = limits.get(r.get("limit_id"))
        try:
            if lm and Fraction(r["sampled_area_cm2"]) > Fraction(lm["shared_surface_area_cm2"]):
                bad(f"residue {r.get('result_id')!r} sampled area above shared surface area (A15-CM-02 step 1)")
        except (KeyError, TypeError, ValueError):
            pass  # type errors are reported by the schema
    # interval due dates (value_ranges.date_arithmetic) and needed mapping keys (A15-RQ-01 step 3)
    cp = fx.get("company_parameters") or {}
    mapping = cp.get("requalification_interval_days_by_class") or {}
    for item in fx.get("items") or []:
        use = date_or_none(item.get("gmp_use_since"))
        if not (use and ev and use <= ev):
            continue
        n = mapping.get(item.get("item_class"))
        if not isinstance(n, int) or isinstance(n, bool):
            bad(f"item {item.get('item_id')!r}: no interval for class {item.get('item_class')!r} (parameter_missing in A15-RQ-01)")
            continue
        base = date_or_none(item.get("last_requalification_date")) or use
        if base.toordinal() + n > dt.date.max.toordinal():
            bad(f"item {item.get('item_id')!r}: due date beyond 9999-12-31 (A15-RQ-01)")
    n = cp.get("cpv_review_interval_days")
    for p in fx.get("processes") or []:
        cs = date_or_none(p.get("commercial_since"))
        if cs and ev and cs <= ev and isinstance(n, int) and not isinstance(n, bool):
            base = date_or_none(p.get("last_cpv_review_date")) or cs
            if base.toordinal() + n > dt.date.max.toordinal():
                bad(f"process {p.get('process_id')!r}: due date beyond 9999-12-31 (A15-OV-02)")


def first_id(o: dict) -> str:
    for k, v in o.items():
        if k.endswith("_id") and isinstance(v, str):
            return repr(v)
    return "?"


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
            if not 0 <= idx <= len(parent) or (kind != "add" and idx == len(parent)):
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


def touched_input(op_path: str, req: dict) -> bool:
    parts = [p for p in _split(op_path) if not (p.isdigit() or p == "-")]
    if parts[0] == "company_parameters":
        return len(parts) > 1 and parts[1] in (req.get("parameters") or {})
    if parts[0] == "evaluation_date":
        return "evaluation_date" in (req.get("inputs") or {})
    return ".".join(parts) in requirement_paths(req)


# ---------------------------------------------------------------- main


def load(path: Path):
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", type=Path, default=ROOT / "tests" / "fixtures" / "annex15")
    ap.add_argument("--register", type=Path, default=ROOT / "register" / "annex15.yaml")
    args = ap.parse_args()

    reg = load(args.register)
    schema = load(args.fixtures / "schema.yaml")
    StrictValidator.check_schema(schema)
    validator = StrictValidator(schema, format_checker=_FORMAT_CHECKER)

    check_schema_against_register(schema, reg)
    n_constraints = len(parse_constraints(reg["conventions"]["export_model"]))
    n_refs = parse_references(reg["conventions"]["export_model"])
    unmarked = sorted(f"{p}.{f}" for p, f, _, m in n_refs if m == "unmarked")
    NOTES.append(f"V13 constraints parsed from the register: {n_constraints}; reference fields: {len(n_refs)}")
    if unmarked:
        NOTES.append("reference fields not marked 'must exist in' nor 'product id' (V10 does not clearly cover them; "
                     f"the fixtures still resolve them): {', '.join(unmarked)}")

    def validate(name: str, fx) -> None:
        for err in sorted(validator.iter_errors(fx), key=lambda e: list(e.absolute_path)):
            loc = "/" + "/".join(str(p) for p in err.absolute_path)
            fail(f"B {name}: {loc}: {err.message}")
        if isinstance(fx, dict):
            check_consistency(name, fx, reg)

    compliant = load(args.fixtures / "compliant_site.yaml")
    validate("compliant_site.yaml", compliant)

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
        for op in patch:
            parts = _split(op["path"]) if isinstance(op, dict) and "path" in op else []
            list_idx = [i for i, p in enumerate(parts) if p.isdigit()]
            if list_idx and op.get("op") != "test":
                guarded = any(o.get("op") == "test" and _split(o["path"])[: list_idx[0] + 1] == parts[: list_idx[0] + 1]
                              for o in patch if isinstance(o, dict))
                if not guarded:
                    fail(f"D {name}: list index in {op['path']} not guarded by a test operation")
        try:
            fx = apply_patch(compliant, patch)
        except Exception as exc:  # noqa: BLE001 - every patch error is a fixture failure
            fail(f"D {name}: patch does not apply: {exc!r}")
            continue
        if fx == compliant:
            fail(f"D {name}: patch does not change the compliant site")
        changing = [op for op in patch if op["op"] != "test"]
        if not any(touched_input(op["path"], executable[rid]) for op in changing):
            fail(f"D {name}: no patch operation touches a field, parameter or run input listed by {rid}")
        validate(name, fx)

    for rid in sorted(set(executable) - set(seen)):
        fail(f"D coverage: no variant for executable requirement {rid}")

    rel = args.register.relative_to(ROOT) if args.register.is_relative_to(ROOT) else args.register
    print(f"register: {rel} v{reg['catalog']['register_version']}, executable requirements: {len(executable)}")
    print(f"fixtures: compliant_site.yaml + {len(variant_files)} variants; requirements with a variant: "
          f"{len(seen)}/{len(executable)}")
    for n in NOTES:
        print(f"note: {n}")
    if FAILURES:
        print(f"FAIL: {len(FAILURES)} problem(s)")
        for f in FAILURES:
            print("  " + f)
        return 1
    print("OK: schema matches register; every fixture validates; every executable requirement has one variant")
    return 0


if __name__ == "__main__":
    sys.exit(main())
