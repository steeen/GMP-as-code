"""Generates the project overviews from their sources, so they never drift from the project.

Sources : docs/roadmap.yaml, register/*.yaml, tests/cases.yaml, tests/annex11_cases.yaml, tests/annex15_cases.yaml,
          checks/comparison.csv, checks/comparison_annex11.csv, checks/comparison_annex15.csv, checks.md
Outputs : docs/status.svg            dashboard with live numbers
          docs/regulatory-map.svg    which GMP regulation covers which part of production, and project status
          docs/landscape.svg         regulatory hierarchy and where each project layer sits
          docs/overview-status.md    the same information as tables

Usage:  python tools/build_overview.py          regenerate the outputs
        python tools/build_overview.py --check  exit 1 if any output is out of date (used in CI)
"""
import csv
import html
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FONT = "DejaVu Sans, Helvetica, Arial, sans-serif"

STATUS_STYLE = {  # fill, stroke, label
    "done": ("#e7f6ec", "#15803d", "done"),
    "in_progress": ("#e8f0fe", "#2563eb", "in progress"),
    "next": ("#fff4e5", "#b45309", "next"),
    "planned": ("#f5f5f5", "#9ca3af", "planned"),
}
LIFECYCLE = [
    ("facility", "Facility"),
    ("equipment", "Equipment"),
    ("systems", "Computerised systems"),
    ("production", "Production"),
    ("qc", "QC laboratory"),
    ("qms", "Quality system"),
]


CASE_FILES = [  # (test cases, comparison) per branch
    ("tests/cases.yaml", "checks/comparison.csv"),
    ("tests/annex11_cases.yaml", "checks/comparison_annex11.csv"),
    ("tests/annex15_cases.yaml", "checks/comparison_annex15.csv"),
]


# --- helpers ---------------------------------------------------------------------------
def esc(s):
    return html.escape(str(s), quote=True)


def wrap(text, max_chars):
    """Greedy word wrap on an approximate character budget."""
    words, lines, line = str(text).split(), [], ""
    for w in words:
        if len(line) + len(w) + (1 if line else 0) > max_chars:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}" if line else w
    if line:
        lines.append(line)
    return lines or [""]


def text(x, y, s, size=13, weight=400, fill="#111", anchor="start", italic=False):
    style = ' font-style="italic"' if italic else ""
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'text-anchor="{anchor}"{style}>{esc(s)}</text>')


def svg(width, height, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
            f'height="{height}" font-family="{FONT}" role="img" aria-label="{esc(title)}">\n'
            f'<rect width="{width}" height="{height}" fill="#ffffff"/>\n' + "\n".join(body) + "\n</svg>\n")


# --- data ------------------------------------------------------------------------------
def load():
    roadmap = yaml.safe_load((ROOT / "docs/roadmap.yaml").read_text(encoding="utf-8"))
    requirements = []
    for f in sorted((ROOT / "register").glob("*.yaml")):
        requirements += yaml.safe_load(f.read_text(encoding="utf-8"))["requirements"]
    cases, comparison = [], []
    for case_file, comparison_file in CASE_FILES:  # every branch: its test cases and its comparison
        cases += yaml.safe_load((ROOT / case_file).read_text(encoding="utf-8"))["cases"]
        comparison += list(csv.DictReader((ROOT / comparison_file).open(encoding="utf-8")))
    checks_md = (ROOT / "checks.md").read_text(encoding="utf-8")
    first_table = checks_md.split("\n## ")[0]
    verdicts = Counter(m.lower() for m in re.findall(r"\|\s*\**(pass|fail|unresolved)\**\s*\|", first_table, flags=re.I))
    return roadmap, requirements, cases, comparison, verdicts


def metrics(requirements, cases, comparison, verdicts):
    passed = sum(r["verdict"] == "pass" for r in comparison)
    return {
        "requirements": len(requirements),
        "executable": sum(1 for r in requirements if r.get("executable")),
        "open_norms": sum(1 for r in requirements if not r.get("executable")),
        "cases": len(cases),
        "passed": passed,
        "compared": len(comparison),
        "checks_pass": verdicts.get("pass", 0),
        "checks_open": verdicts.get("unresolved", 0) + verdicts.get("fail", 0),
    }


# --- status dashboard -----------------------------------------------------------------
def status_svg(roadmap, m):
    domains = roadmap["domains"]
    n_done = sum(d["status"] == "done" for d in domains)
    tiles = [
        ("GMP domains covered", f"{n_done} / {len(domains)}", "branches done / planned"),
        ("Requirements", str(m["requirements"]), f"{m['executable']} executable · {m['open_norms']} for QA judgement"),
        ("Test cases", str(m["cases"]), "boundaries, edge cases, invalid input"),
        ("Implementations agree", f"{m['passed']} / {m['compared']}", "DMN = Python = expected"),
        ("Checks", f"{m['checks_pass']} pass", f"{m['checks_open']} open (see checks.md)"),
    ]
    w, h, gap, x0, y0 = 224, 112, 16, 24, 70
    body = [text(24, 34, "GMP as code — project status", 20, 700),
            text(24, 56, f"Generated from the register and the test results · as of {roadmap['as_of']}", 12.5, fill="#555")]
    for i, (label, value, sub) in enumerate(tiles):
        x = x0 + i * (w + gap)
        ok = not (label == "Checks" and m["checks_open"])
        stroke = "#15803d" if ok and label != "GMP domains covered" else ("#b45309" if not ok else "#2563eb")
        body += [f'<rect x="{x}" y="{y0}" width="{w}" height="{h}" rx="10" fill="#fff" stroke="{stroke}" stroke-width="1.6"/>',
                 text(x + 16, y0 + 28, label, 12.5, 600, "#444"),
                 text(x + 16, y0 + 66, value, 28, 700),
                 text(x + 16, y0 + 92, sub, 11.5, fill="#666")]
    width = x0 * 2 + len(tiles) * w + (len(tiles) - 1) * gap
    return svg(width, y0 + h + 24, body, "GMP as code — project status")


# --- regulatory map -------------------------------------------------------------------
def regulatory_map_svg(roadmap):
    domains = roadmap["domains"]
    W = 1180
    col = {"lane": 24, "card": 190, "eu": 590, "us": 820, "status": 1060}
    body = [text(24, 36, "Which GMP rules cover which part of pharmaceutical production", 20, 700),
            text(24, 58, f"Colour = project status. Generated from docs/roadmap.yaml · as of {roadmap['as_of']}", 12.5, fill="#555")]
    y = 92
    body += [text(col["card"], y, "Domain and what the project makes executable", 12, 700, "#444"),
             text(col["eu"], y, "EU / PIC/S GMP", 12, 700, "#444"),
             text(col["us"], y, "US FDA", 12, 700, "#444"),
             text(col["status"], y, "Status", 12, 700, "#444")]
    y += 12
    for lc_id, lc_name in LIFECYCLE:
        group = [d for d in domains if d["lifecycle"] == lc_id]
        if not group:
            continue
        top = y
        for d in group:
            fill, stroke, label = STATUS_STYLE[d["status"]]
            name_lines = wrap(f"{d['id']} · {d['name']}", 48)
            what_lines = wrap(d["what"], 60)
            eu_lines = [l for r in d["eu"] for l in wrap(r, 30)]
            us_lines = [l for r in d["us"] for l in wrap(r, 30)]
            n = max(len(name_lines) + len(what_lines), len(eu_lines), len(us_lines), 2)
            hgt = 22 + n * 16
            body.append(f'<rect x="{col["card"] - 12}" y="{y}" width="{W - col["card"] - 12}" height="{hgt}" rx="8" '
                        f'fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>')
            ty = y + 20
            for i, l in enumerate(name_lines):
                body.append(text(col["card"], ty + i * 16, l, 13.5, 700))
            ty += len(name_lines) * 16
            for i, l in enumerate(what_lines):
                body.append(text(col["card"], ty + i * 16, l, 11.5, fill="#444"))
            for i, l in enumerate(eu_lines):
                body.append(text(col["eu"], y + 20 + i * 16, l, 12))
            for i, l in enumerate(us_lines):
                body.append(text(col["us"], y + 20 + i * 16, l, 12))
            body.append(f'<rect x="{col["status"]}" y="{y + 9}" width="92" height="22" rx="11" fill="#fff" stroke="{stroke}" stroke-width="1.3"/>')
            body.append(text(col["status"] + 46, y + 24, label, 12, 600, stroke, "middle"))
            disc = " · ".join(d["disciplines"])
            body.append(text(col["status"], y + 48, disc if len(disc) < 17 else d["disciplines"][0], 10.5, fill="#666"))
            y += hgt + 8
        body.append(f'<rect x="{col["lane"]}" y="{top}" width="140" height="{y - top - 8}" rx="8" fill="#f8fafc" stroke="#cbd5e1"/>')
        for i, l in enumerate(wrap(lc_name, 16)):
            body.append(text(col["lane"] + 70, top + (y - top - 8) / 2 + 4 - (len(wrap(lc_name, 16)) - 1) * 8 + i * 16,
                             l, 13, 700, "#334155", "middle"))
        y += 6
    # legend
    y += 8
    x = 24
    for key in ["done", "in_progress", "next", "planned"]:
        fill, stroke, label = STATUS_STYLE[key]
        body.append(f'<rect x="{x}" y="{y}" width="16" height="16" rx="4" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>')
        body.append(text(x + 22, y + 13, label, 12, fill="#444"))
        x += 120
    body.append(text(x + 20, y + 13, "References are the main texts; each branch lists the exact paragraphs in its register.", 11.5, fill="#666"))
    return svg(W, y + 34, body, "Regulatory map of GMP as code")


# --- regulatory landscape -------------------------------------------------------------
def landscape_svg(roadmap):
    layers = roadmap["layers"]
    W, x0, w_left, gap = 1080, 24, 600, 40
    body = [text(24, 36, "Where the project sits in the GMP hierarchy", 20, 700),
            text(24, 58, "Left: the rules, from binding law down to evidence. Right: the project layer that captures each level.", 12.5, fill="#555")]
    y = 84
    shades = ["#1e3a8a", "#1d4ed8", "#3b82f6", "#93c5fd", "#dbeafe"]
    for i, layer in enumerate(layers):
        inset = i * 22
        lines = wrap(layer["examples"], 70)
        hgt = max(34 + 16 * len(lines), 62)
        fill = shades[i]
        fg = "#fff" if i < 3 else "#0f172a"
        body.append(f'<rect x="{x0 + inset}" y="{y}" width="{w_left - 2 * inset}" height="{hgt}" rx="8" fill="{fill}"/>')
        body.append(text(x0 + inset + 16, y + 22, layer["name"], 14, 700, fg))
        for j, l in enumerate(lines):
            body.append(text(x0 + inset + 16, y + 40 + j * 16, l, 11.5, fill=fg))
        px = x0 + w_left + gap
        if layer["project"] != "—":
            body.append(f'<path d="M{x0 + w_left - inset + 4} {y + hgt / 2}H{px - 6}" stroke="#64748b" stroke-width="1.3" stroke-dasharray="4 3" fill="none"/>')
            folder, _, desc = layer["project"].partition(" — ")
            plines = wrap(desc, 52)
            body.append(f'<rect x="{px}" y="{y + 4}" width="{W - px - 24}" height="{hgt - 8}" rx="8" fill="#f8fafc" stroke="#94a3b8"/>')
            body.append(text(px + 14, y + 24, folder, 13, 700, "#0f172a"))
            for j, l in enumerate(plines):
                body.append(text(px + 14, y + 41 + j * 15, l, 11.5, 400, "#334155"))
        else:
            body.append(text(px + 14, y + hgt / 2 + 4, "Out of scope: the project starts from the guidelines", 12, fill="#64748b", italic=True))
        y += hgt + 10
    body.append(text(24, y + 14, "Binding force decreases from top to bottom; concreteness increases. The project makes the middle layers executable and links them to evidence.", 11.5, fill="#666"))
    return svg(W, y + 34, body, "GMP hierarchy and project layers")


# --- markdown -------------------------------------------------------------------------
def overview_md(roadmap, requirements, m):
    out = [
        "# Project status (generated)",
        "",
        f"Generated by `tools/build_overview.py` from `docs/roadmap.yaml`, the register and the test results. As of {roadmap['as_of']}. Do not edit by hand.",
        "",
        "![Status](status.svg)",
        "",
        "## Domains of pharmaceutical production",
        "",
        "| Branch | Domain | Status | Disciplines | EU / PIC/S | US FDA | Industry guidance |",
        "|---|---|---|---|---|---|---|",
    ]
    for d in roadmap["domains"]:
        status = STATUS_STYLE[d["status"]][2] + (f": {d['note']}" if d.get("note") else "")
        out.append(f"| {d['id']} | {d['name']} | {status} | {', '.join(d['disciplines'])} | "
                   f"{'<br>'.join(d['eu'])} | {'<br>'.join(d['us'])} | {'<br>'.join(d['guidance']) or '—'} |")
    out += ["", "## Requirements implemented so far", "",
            "| Requirement | Title | Source | Type | Executable |", "|---|---|---|---|---|"]
    for r in requirements:
        out.append(f"| {r['id']} | {r['title']} | §{r['source'].get('paragraph', '')} | {r['type'].replace('_', ' ')} | "
                   f"{'yes' if r.get('executable') else 'no'} |")
    out += ["", "## Regulatory watch", "", "| Item | Status |", "|---|---|"]
    for w in roadmap["regulatory_watch"]:
        out.append(f"| {w['item']} | {w['status']} |")
    out += ["", "## Numbers", "",
            f"- Requirements: {m['requirements']} ({m['executable']} executable, {m['open_norms']} left to human judgement)",
            f"- Test cases: {m['cases']}; DMN, reference and expected outcome agree on {m['passed']} of {m['compared']}",
            f"- Checks in `checks.md`: {m['checks_pass']} pass, {m['checks_open']} open", ""]
    return "\n".join(out)


def main():
    roadmap, requirements, cases, comparison, verdicts = load()
    m = metrics(requirements, cases, comparison, verdicts)
    outputs = {
        "docs/status.svg": status_svg(roadmap, m),
        "docs/regulatory-map.svg": regulatory_map_svg(roadmap),
        "docs/landscape.svg": landscape_svg(roadmap),
        "docs/overview-status.md": overview_md(roadmap, requirements, m),
    }
    if "--check" in sys.argv:
        stale = [p for p, c in outputs.items() if not (ROOT / p).exists() or (ROOT / p).read_text(encoding="utf-8") != c]
        if stale:
            print("FAIL — out of date, run `python tools/build_overview.py`:", ", ".join(stale))
            sys.exit(1)
        print("PASS — overviews are up to date")
        return
    for p, c in outputs.items():
        (ROOT / p).write_text(c, encoding="utf-8")
    print("written:", ", ".join(outputs))


if __name__ == "__main__":
    main()
