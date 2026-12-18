"""Generate the rule docstrings of reference/annex15.py from the register and the source extract.

Project principle (CLAUDE.md): the regulatory prose stays next to the code. Every rule function's
docstring carries the requirement id, its source paragraph ids with the extract text, obligation strength and
verification status of each paragraph (source/annex15_extract.md), the register rule, and the ids of
the gate decisions, interpretations and company methods that shaped it, flagged as such. The text is
generated, never hand-typed; test_annex15.py fails when a docstring differs from this output.

Usage (from the repository root or reference/):
    python reference/gen_annex15_docs.py          # rewrite the docstrings in place
    python reference/gen_annex15_docs.py --check  # exit 1 if any docstring is out of date
"""

from __future__ import annotations

import re
import sys
import textwrap
from pathlib import Path

import yaml

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
REGISTER_PATH = _ROOT / "register" / "annex15.yaml"
EXTRACT_PATH = _ROOT / "source" / "annex15_extract.md"
MODULE_PATH = _HERE / "annex15.py"

_WIDTH = 112
_IC_RE = re.compile(r"\bIC-\d{2}\b")
# A rule docstring: starts with an A15 requirement id (optionally as a {{placeholder}}).
DOCSTRING_RE = re.compile(r'"""(?:\{\{)?(A15-[A-Z]{2}-\d{2})\b.*?"""', re.DOTALL)


def load_register() -> dict:
    with open(REGISTER_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_extract() -> dict:
    """Paragraph id -> (content, strength, verification) from the tables of source/annex15_extract.md.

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
    return req["source"]["paragraph"].split("; ")


def interpretation_ids(req: dict) -> list:
    """IC ids cited by the requirement's title, rule or interpretation."""
    text = " ".join(str(req.get(k, "")) for k in ("title", "rule", "interpretation"))
    return sorted(set(_IC_RE.findall(text)))


def company_methods(req: dict) -> list:
    """Company methods the requirement implements (form company_method -> CM-1)."""
    return ["CM-1"] if req.get("form") == "company_method" else []


def _wrap(text: str, indent: str) -> list:
    text = " ".join(str(text).split())
    return textwrap.wrap(text, width=_WIDTH, initial_indent=indent, subsequent_indent=indent + "    ",
                         break_long_words=False, break_on_hyphens=False)


def docstring(req: dict, register: dict, extract: dict) -> str:
    """The generated docstring body of one executable requirement (without the triple quotes)."""
    conv = register["conventions"]
    lines = [f"{req['id']}: {req['title']}", ""]
    sev = req["severity"]
    sev_flag = " [interpretation: severity recommendation, conventions.severity S2]" if sev == "recommendation" else ""
    lines.append(f"Severity: {sev}{sev_flag}. Decision name: {req['decision']}. Type: {req['type']}"
                 + (f", form {req['form']}." if req.get("form") else "."))
    lines.append("")
    lines.append("Source paragraphs (source/annex15_extract.md; a summary in own words, checked against the official text):")
    for pid in paragraph_ids(req):
        content, strength, verification = extract[pid]
        lines.append(f"    {pid} [strength: {strength}; {verification}]")
        lines.extend(_wrap(content, "        "))
    lines.append("")
    lines.append("Register rule (register/annex15.yaml):")
    for raw in str(req["rule"]).rstrip().splitlines():  # verbatim, line by line
        lines.append(("    " + raw).rstrip())
    decisions = req.get("gate_decisions") or []
    lines.append("")
    if decisions:
        lines.append("Gate decisions that shaped this rule:")
        for did in decisions:
            d = conv["decisions"][did]
            if d.get("status") == "open":
                lines.extend(_wrap(f"{did} [gate decision, OPEN: current behaviour {d['current']}, "
                                   f"recommendation {d['recommendation']}]: {d['question']} Options: {d['options']}",
                                   "    "))
            else:
                lines.extend(_wrap(f"{did} [gate decision, decided by {d['decided_by']} on {d['date']}]: "
                                   f"{d['chosen']}", "    "))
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
    cms = company_methods(req)
    if cms:
        lines.append("")
        lines.append("Company methods (not regulation):")
        for cm in cms:
            method = conv["company_methods"][cm]
            lines.extend(_wrap(f"{cm} [company method]: {method['status']}", "    "))
            for fid, formula in method["formulas"].items():
                lines.extend(_wrap(f"{fid}: {formula}", "        "))
    return "\n    ".join(lines) + "\n    "


def executable(register: dict) -> dict:
    return {r["id"]: r for r in register["requirements"] if r.get("executable")}


def render(source: str, register: dict, extract: dict) -> str:
    reqs = executable(register)

    def repl(m):
        return '"""' + docstring(reqs[m.group(1)], register, extract) + '"""'

    return DOCSTRING_RE.sub(repl, source)


def main(argv) -> int:
    register, extract = load_register(), load_extract()
    source = MODULE_PATH.read_text(encoding="utf-8")
    new = render(source, register, extract)
    if "--check" in argv:
        if new != source:
            print("reference/annex15.py docstrings are out of date; run python reference/gen_annex15_docs.py")
            return 1
        return 0
    MODULE_PATH.write_text(new, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
