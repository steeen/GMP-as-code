"""Generate the rule docstrings of reference/annex1.py from the register, the source extract and the tables.

Project principle (CLAUDE.md): the regulatory prose stays next to the code. Every rule function's
docstring carries the requirement id, its source paragraph ids with the extract text, obligation strength and
verification status of each paragraph (source/annex1_extract.md), the table notes and footnotes it cites
(source/tables.yaml), the register inputs and rule, and the open norm and other register keys that shaped it,
flagged as such. The text is generated, never hand-typed; test_annex1.py fails when a docstring differs from
this output.

A rule function is a function named as a value in the _DECISIONS mapping of reference/annex1.py (static
parse); it serves every executable requirement whose decision is one of its keys. Every other function is a
helper and is left untouched.

Usage (from the repository root or reference/):
    python reference/gen_annex1_docs.py          # rewrite the docstrings in place
    python reference/gen_annex1_docs.py --check  # exit 1 if any docstring is missing or out of date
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
REGISTER_PATH = _ROOT / "register" / "annex1.yaml"
EXTRACT_PATH = _ROOT / "source" / "annex1_extract.md"
TABLES_PATH = _ROOT / "source" / "tables.yaml"
MODULE_PATH = _HERE / "annex1.py"

_WIDTH = 112
_INDENT = "    "
# "table 6 footnote (c)", "table 5 footnote (a)", "table 5 note 2", "table 5 note 1"
_TABLE_REF_RE = re.compile(r"^table (\d+) (?:footnote \((\w+)\)|note (\d+))$")
REQ_ID_RE = re.compile(r"^A1-[A-Z]+-\d{2}\b")


def _load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_register() -> dict:
    return _load_yaml(REGISTER_PATH)


def load_tables() -> dict:
    return _load_yaml(TABLES_PATH)


def load_extract() -> dict:
    """Paragraph id -> (content, strength, verification) from the table of source/annex1_extract.md.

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


def paragraph_refs(req: dict) -> list:
    """The items of source.paragraph (separated by ", " in register/annex1.yaml)."""
    return [p.strip() for p in str(req["source"]["paragraph"]).split(",")]


def table_ref(ref: str):
    """'table 5 note 2' -> ('table_5', 'note_2'); 'table 6 footnote (c)' -> ('table_6', 'c'); else None."""
    m = _TABLE_REF_RE.match(ref.strip())
    if not m:
        return None
    return f"table_{m.group(1)}", (m.group(2) if m.group(2) else f"note_{m.group(3)}")


def paragraph_ids(req: dict) -> list:
    """Paragraph ids of source.paragraph that are rows of the extract (table notes excluded)."""
    return [p for p in paragraph_refs(req) if table_ref(p) is None]


def table_note_refs(req: dict, tables: dict) -> list:
    """(reference text, table, key) of every table note cited by source.paragraph or by the paragraph field of
    the intervals entry named in source.table."""
    refs = [p for p in paragraph_refs(req) if table_ref(p) is not None]
    table = req["source"].get("table")
    if table and table.startswith("intervals."):
        entry = tables["intervals"][table.split(".", 1)[1]]
        refs += [p for p in (x.strip() for x in str(entry["paragraph"]).split("/")) if table_ref(p) is not None]
    return [(r,) + table_ref(r) for r in refs]


def _wrap(text: str, indent: str) -> list:
    text = " ".join(str(text).split())
    return textwrap.wrap(text, width=_WIDTH, initial_indent=indent, subsequent_indent=indent + "    ",
                         break_long_words=False, break_on_hyphens=False)


def _table_lines(req: dict, tables: dict) -> list:
    lines = []
    table = req["source"].get("table")
    if table:
        if table.startswith("intervals."):
            key = table.split(".", 1)[1]
            entry = tables["intervals"][key]
            values = [k for k in entry if k not in ("paragraph", "kind")]
            text = f"{table}: paragraph {entry['paragraph']}"
            if entry.get("kind"):
                text += f"; kind: {entry['kind']}"
            text += f"; read at run time: {', '.join(values)}"
            lines.extend(_wrap(text, "    "))
        else:
            t = tables[table]
            text = f"{table}: {t['title']} (paragraph {t['paragraph']}"
            text += f"; unit {t['unit']})" if t.get("unit") else ")"
            lines.extend(_wrap(text + "; limit values read at run time.", "    "))
            for cell, note in (t.get("notes") or {}).items():
                lines.extend(_wrap(f"cell note {cell}: {note}", "        "))
            for key, note in (t.get("footnotes") or {}).items():
                lines.extend(_wrap(f"footnote {key}: {note}", "        "))
    for ref, tname, key in table_note_refs(req, tables):
        lines.extend(_wrap(f"{ref} (source/tables.yaml {tname}.footnotes.{key}): "
                           f"{tables[tname]['footnotes'][key]}", "    "))
    return lines


def requirement_block(req: dict, extract: dict, tables: dict) -> list:
    """The generated docstring lines of one executable requirement."""
    lines = [f"{req['id']}: {req['title']}", ""]
    lines.append(f"Decision name: {req['decision']}. Type: {req['type']}.")
    if req.get("uses_limit_of"):
        lines.append(f"Uses the limit of: {req['uses_limit_of']} (register key uses_limit_of).")
    lines.append("")
    lines.append("Source paragraphs (source/annex1_extract.md; a summary in own words, checked against the official text):")
    for pid in paragraph_ids(req):
        content, strength, verification = extract[pid]
        lines.append(f"    {pid} [strength: {strength}; {verification}]")
        lines.extend(_wrap(content, "        "))
    table_lines = _table_lines(req, tables)
    if table_lines:
        lines.append("")
        lines.append("Tables and table notes (source/tables.yaml):")
        lines.extend(table_lines)
    lines.append("")
    lines.append("Inputs and outputs (register/annex1.yaml):")
    for name, spec in (req.get("inputs") or {}).items():
        lines.extend(_wrap(f"{name}: {spec}", "    "))
    for name, spec in (req.get("extra_outputs") or {}).items():
        lines.extend(_wrap(f"extra output {name}: {spec}", "    "))
    if req.get("output"):
        lines.extend(_wrap(f"output: {req['output']}", "    "))
    lines.append("")
    lines.append("Register rule (register/annex1.yaml):")
    for raw in str(req["rule"]).rstrip().splitlines():  # verbatim, line by line
        lines.append(("    " + raw).rstrip())
    lines.append("")
    if req.get("open_norm"):
        lines.append("Open norm (register key open_norm):")
        lines.extend(_wrap(f"{req['id']} [open norm]: {req['open_norm']}", "    "))
        lines.append("")
    lines.append("Gate decisions, interpretations and company methods: none recorded in register/annex1.yaml.")
    return lines


def docstring_lines(reqs: list, extract: dict, tables: dict) -> list:
    """Docstring lines of a rule function serving the requirements reqs (in register order)."""
    lines = []
    for i, req in enumerate(reqs):
        if i:
            lines.append("")
        lines.extend(requirement_block(req, extract, tables))
    for line in lines:
        if '"""' in line or "\\" in line:  # pragma: no cover - would break the docstring literal
            raise ValueError(f"unsupported characters in generated docstring: {line!r}")
    return lines


def executable(register: dict) -> list:
    return [r for r in register["requirements"] if r.get("executable")]


def rule_function_decisions(source: str) -> dict:
    """Function name -> decision names, from the _DECISIONS mapping of the module (static parse)."""
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_DECISIONS" for t in node.targets):
            result = {}
            for k, v in zip(node.value.keys, node.value.values):
                result.setdefault(v.id, []).append(k.value)
            return result
    raise ValueError("_DECISIONS not found")  # pragma: no cover


def rule_function_requirements(source: str, register: dict) -> dict:
    """Function name -> executable requirements it serves (register order)."""
    decisions = rule_function_decisions(source)
    return {fn: [r for r in executable(register) if r["decision"] in names] for fn, names in decisions.items()}


def render_docstring(lines: list) -> str:
    """The docstring statement as source text, indented for a module-level function."""
    out = _INDENT + '"""' + lines[0] + "\n"
    out += "".join((_INDENT + line).rstrip() + "\n" for line in lines[1:])
    return out + _INDENT + '"""\n'


def render(source: str, register: dict, extract: dict, tables: dict) -> str:
    """Source with the docstring of every rule function replaced (or inserted) by the generated one."""
    funcs = rule_function_requirements(source, register)
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    edits = []
    for node in tree.body:
        if not (isinstance(node, ast.FunctionDef) and node.name in funcs):
            continue
        doc = render_docstring(docstring_lines(funcs[node.name], extract, tables))
        first = node.body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
            edits.append((first.lineno - 1, first.end_lineno, doc))
        else:
            edits.append((first.lineno - 1, first.lineno - 1, doc))
    for start, end, doc in sorted(edits, reverse=True):
        lines[start:end] = [doc]
    return "".join(lines)


def main(argv) -> int:
    register, extract, tables = load_register(), load_extract(), load_tables()
    source = MODULE_PATH.read_text(encoding="utf-8")
    new = render(source, register, extract, tables)
    if "--check" in argv:
        if new != source:
            print("reference/annex1.py docstrings are out of date; run python reference/gen_annex1_docs.py")
            return 1
        return 0
    MODULE_PATH.write_text(new, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
