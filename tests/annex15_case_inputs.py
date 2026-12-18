"""Turn a case of tests/annex15_cases.yaml into one evaluation call (register/annex15.yaml conventions.evaluation_call).

A case's inputs have the form

    inputs:
      export:
        base: tests/fixtures/annex15/compliant_site.yaml
        patch: [RFC 6902 operations: test, add, remove, replace]
      evaluation_date: '2026-06-30'      # omitted = the run input is absent (MISSING)
      company_parameters: {...}          # the parameters supplied; a missing key = parameter absent

The base export is compliant_site.yaml WITHOUT its top-level keys evaluation_date and company_parameters (they sit in
the fixture file only so that one fixture is one complete run; they are not part of the export). The patch is applied
to that export. A patch may add keys named evaluation_date or company_parameters to the export: by the register they do
not supply the run input or the parameters.

Usage (for a runner, node N7):
    from annex15_case_inputs import materialise, MISSING
    export, evaluation_date, company_parameters = materialise(case)
    # evaluation_date is MISSING when the run input is absent
"""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
BASE_REF = "tests/fixtures/annex15/compliant_site.yaml"
RUN_KEYS = ("evaluation_date", "company_parameters")


class _Missing:
    def __repr__(self) -> str:
        return "MISSING"


MISSING = _Missing()


def load_fixture() -> dict:
    return yaml.safe_load((ROOT / BASE_REF).read_text(encoding="utf-8"))


def base_export() -> dict:
    fx = load_fixture()
    return {k: v for k, v in fx.items() if k not in RUN_KEYS}


def _split(path: str) -> list[str]:
    if not path.startswith("/"):
        raise ValueError(f"JSON pointer must start with '/': {path!r}")
    return [p.replace("~1", "/").replace("~0", "~") for p in path[1:].split("/")]


def apply_patch(doc, patch: list):
    """RFC 6902 subset (test, add, remove, replace). Raises on a failing test or a bad path."""
    doc = copy.deepcopy(doc)
    for op in patch:
        kind, parts = op["op"], _split(op["path"])
        if parts == [""]:
            raise ValueError("whole-document operations are not used")
        parent = doc
        for p in parts[:-1]:
            parent = parent[int(p)] if isinstance(parent, list) else parent[p]
        last = parts[-1]
        if isinstance(parent, list):
            idx = len(parent) if (last == "-" and kind == "add") else int(last)
            if kind == "add":
                if not 0 <= idx <= len(parent):
                    raise IndexError(op["path"])
            elif not 0 <= idx < len(parent):
                raise IndexError(op["path"])
            if kind == "test":
                if parent[idx] != op["value"] or type(parent[idx]) is not type(op["value"]):
                    raise ValueError(f"test failed at {op['path']}: {parent[idx]!r} != {op['value']!r}")
            elif kind == "add":
                parent.insert(idx, copy.deepcopy(op["value"]))
            elif kind == "replace":
                parent[idx] = copy.deepcopy(op["value"])
            elif kind == "remove":
                del parent[idx]
            else:
                raise ValueError(f"unsupported op {kind}")
        elif isinstance(parent, dict):
            if kind == "test":
                if last not in parent or parent[last] != op["value"] or type(parent[last]) is not type(op["value"]):
                    raise ValueError(f"test failed at {op['path']}")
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
        else:
            raise TypeError(f"cannot apply {op['path']}: parent is {type(parent).__name__}")
    return doc


def materialise(case: dict):
    """Return (export, evaluation_date or MISSING, company_parameters) for one case."""
    inp = case["inputs"]
    if inp["export"]["base"] != BASE_REF:
        raise ValueError(f"{case['id']}: unknown base {inp['export']['base']!r}")
    export = apply_patch(base_export(), inp["export"]["patch"])
    evaluation_date = inp["evaluation_date"] if "evaluation_date" in inp else MISSING
    return export, evaluation_date, copy.deepcopy(inp["company_parameters"])
