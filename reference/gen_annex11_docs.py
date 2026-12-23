"""Generate the rule docstrings of reference/annex11.py from the register and the source extract.

Project principle (CLAUDE.md): the regulatory prose stays next to the code. Every rule function's
docstring carries the requirement id, its source paragraph ids with the extract text, obligation strength and
verification status of each paragraph (source/annex11_part11_extract.md), the register rule, and the ids of
the gate decisions, interpretations and company parameters that shaped it, flagged as such. The text is
generated, never hand-typed; test_annex11.py fails when a docstring differs from this output.

A rule function is a function decorated with _register(Spec("<id>", ...)) in reference/annex11.py (static
parse); a function registered for several requirements lists them all. Every other function is a helper and
is left untouched.

Usage (from the repository root or reference/):
    python reference/gen_annex11_docs.py          # rewrite the docstrings in place
    python reference/gen_annex11_docs.py --check  # exit 1 if any docstring is missing or out of date
"""

from __future__ import annotations

import ast
import re
import sys
import textwrap
from pathlib import Path

import yaml

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
REGISTER_PATH = _ROOT / "register" / "annex11_part11.yaml"
EXTRACT_PATH = _ROOT / "source" / "annex11_part11_extract.md"
MODULE_PATH = _HERE / "annex11.py"

_WIDTH = 112
_INDENT = "    "
_IC_RE = re.compile(r"\bIC-\d{2}\b")
REQ_ID_RE = re.compile(r"^CS-[A-Z]{2}-\d{2}\b")

_SEVERITY_FLAG = {
    "mandatory": " [conventions.severity S1: findings give non_compliant]",
    "recommendation": " [conventions.severity S2: findings give recommendation_not_met, not non_compliant]",
    "mixed": " [conventions.severity S3: each finding labelled mandatory or recommendation]",
}


def load_register() -> dict:
    with open(REGISTER_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_extract() -> dict:
    """Paragraph id -> (content, strength, verification) from the tables of source/annex11_part11_extract.md.

    Columns: Paragraph | Content (summarised) | Type | Strength | Src | Verification.
    """
    rows = {}
    with open(EXTRACT_PATH, encoding="utf-8") as f:
        for line in f:
            if not line.startswith("| ") or line.startswith("| Paragraph") or line.startswith("|---"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) == 6:
                rows[cells[0]] = (cells[1], cells[3], cells[5])
    return rows


def paragraph_ids(req: dict) -> list:
    """source.paragraph split on "; " (conventions.paragraph_citation)."""
    return req["source"]["paragraph"].split("; ")


def interpretation_ids(req: dict) -> list:
    """IC ids cited by the requirement's title, rule or interpretation."""
    text = " ".join(str(req.get(k, "")) for k in ("title", "rule", "interpretation"))
    return sorted(set(_IC_RE.findall(text)))


def _wrap(text: str, indent: str) -> list:
    text = " ".join(str(text).split())
    return textwrap.wrap(text, width=_WIDTH, initial_indent=indent, subsequent_indent=indent + "    ",
                         break_long_words=False, break_on_hyphens=False)


def requirement_block(req: dict, register: dict, extract: dict) -> list:
    """The generated docstring lines of one executable requirement."""
    conv = register["conventions"]
    lines = [f"{req['id']}: {req['title']}", ""]
    sev = req["severity"]
    lines.extend(_wrap(f"Severity: {sev}{_SEVERITY_FLAG.get(sev, '')}. Decision name: {req['decision']}. "
                       f"Type: {req['type']}" + (f", form {req['form']}." if req.get("form") else "."), ""))
    if req.get("applies_if"):
        lines.extend(_wrap(f"Applies if: {req['applies_if']} (otherwise not_applicable, E1).", ""))
    lines.append("")
    lines.append("Source paragraphs (source/annex11_part11_extract.md; a summary in own words, checked against the "
                 "official text):")
    for pid in paragraph_ids(req):
        content, strength, verification = extract[pid]
        lines.append(f"    {pid} [strength: {strength}; {verification}]")
        lines.extend(_wrap(content, "        "))
    lines.append("")
    lines.append("Register rule (register/annex11_part11.yaml):")
    for raw in str(req["rule"]).rstrip().splitlines():  # verbatim, line by line
        lines.append(("    " + raw).rstrip())
    decisions = req.get("gate_decisions") or []
    lines.append("")
    if decisions:
        lines.append("Gate decisions that shaped this rule:")
        for did in decisions:
            d = conv["decisions"][did]
            if d.get("status") == "open":
                lines.extend(_wrap(f"{did} [gate decision, OPEN: current behaviour {d.get('current')}, "
                                   f"recommendation {d.get('recommendation')}]: {d['question']} "
                                   f"Options: {d.get('options')}", "    "))
            else:
                lines.extend(_wrap(f"{did} [gate decision, decided by {d['decided_by']} on {d['date']}]: "
                                   f"{d['question']} Chosen: {d['chosen']}", "    "))
    else:
        lines.append("Gate decisions that shaped this rule: none.")
    ics = interpretation_ids(req)
    lines.append("")
    if ics or req.get("interpretation"):
        lines.append("Interpretations:")
        for ic in ics:
            lines.extend(_wrap(f"{ic} [interpretation]: {conv['interpretations'][ic]}", "    "))
        if req.get("interpretation"):
            lines.extend(_wrap(f"{req['id']} [interpretation]: {req['interpretation']}", "    "))
    else:
        lines.append("Interpretations: none.")
    params = req.get("parameters") or {}
    lines.append("")
    if params:
        lines.append("Company parameters (supplied by the company, no default; not regulation):")
        for name in params:
            p = conv["company_parameters"][name]
            lines.extend(_wrap(f"{name} [company parameter]: {p['type']}; origin {p['origin']}: {p['ref']}", "    "))
    else:
        lines.append("Company parameters: none.")
    return lines


def docstring_lines(reqs: list, register: dict, extract: dict) -> list:
    """Docstring lines of a rule function serving the requirements reqs."""
    lines = []
    for i, req in enumerate(reqs):
        if i:
            lines.append("")
        lines.extend(requirement_block(req, register, extract))
    for line in lines:
        if '"""' in line or "\\" in line:  # pragma: no cover - would break the docstring literal
            raise ValueError(f"unsupported characters in generated docstring: {line!r}")
    return lines


def executable(register: dict) -> dict:
    return {r["id"]: r for r in register["requirements"] if r.get("executable")}


def _registered_ids(node: ast.FunctionDef) -> list:
    """Requirement ids of the _register(Spec("<id>", ...)) decorators of a function."""
    ids = []
    for dec in node.decorator_list:
        if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Name) and dec.func.id == "_register"
                and dec.args and isinstance(dec.args[0], ast.Call) and isinstance(dec.args[0].func, ast.Name)
                and dec.args[0].func.id == "Spec" and dec.args[0].args
                and isinstance(dec.args[0].args[0], ast.Constant)):
            ids.append(dec.args[0].args[0].value)
    return ids


def rule_function_ids(source: str) -> dict:
    """Function name -> requirement ids it is registered for (static parse)."""
    return {node.name: _registered_ids(node) for node in ast.parse(source).body
            if isinstance(node, ast.FunctionDef) and _registered_ids(node)}


def render_docstring(lines: list) -> str:
    """The docstring statement as source text, indented for a module-level function."""
    out = _INDENT + '"""' + lines[0] + "\n"
    out += "".join((_INDENT + line).rstrip() + "\n" for line in lines[1:])
    return out + _INDENT + '"""\n'


def render(source: str, register: dict, extract: dict) -> str:
    """Source with the docstring of every rule function replaced (or inserted) by the generated one."""
    reqs = executable(register)
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    edits = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        ids = _registered_ids(node)
        if not ids:
            continue
        doc = render_docstring(docstring_lines([reqs[i] for i in ids], register, extract))
        first = node.body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
            edits.append((first.lineno - 1, first.end_lineno, doc))
        else:
            edits.append((first.lineno - 1, first.lineno - 1, doc))
    for start, end, doc in sorted(edits, reverse=True):
        lines[start:end] = [doc]
    return "".join(lines)


def main(argv) -> int:
    register, extract = load_register(), load_extract()
    source = MODULE_PATH.read_text(encoding="utf-8")
    new = render(source, register, extract)
    if "--check" in argv:
        if new != source:
            print("reference/annex11.py docstrings are out of date; run python reference/gen_annex11_docs.py")
            return 1
        return 0
    MODULE_PATH.write_text(new, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
