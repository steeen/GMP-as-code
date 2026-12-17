"""Check the source extracts and tables against the verbatim official texts in source/official/.

The extracts (source/annex1_extract.md, source/annex11_part11_extract.md) summarise each paragraph
in our own words, so they cannot be compared character by character. This script checks the parts
that have one right answer:

1. Every paragraph id cited in an extract exists in the official text.
2. Every passage the extracts quote between double quotes occurs verbatim in the official text.
3. Every limit value in source/tables.yaml equals the value in the official table row
   (Annex 1 Tables 1, 2, 5 and 6), plus the requalification intervals (4.32) and the
   guidance values the extract names (4.29, 4.30, 9.17).
4. It lists, for information, the official paragraphs of Annex 11 and of Part 11 Subparts B and C
   that have no row in the extract (coverage).

Whether each summary renders its paragraph faithfully is a reading task; see
checks/extract_review.md for that review.
"""
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OFF = ROOT / "source" / "official"


def norm(s):
    """Collapse whitespace and line breaks so a quote can span the source's layout lines."""
    return re.sub(r"\s+", " ", s).strip()


def load(paths=None):
    paths = paths or {}
    get = lambda key, default: Path(paths.get(key, default)).read_text(encoding="utf-8")
    return {
        "a1": get("a1", OFF / "annex1_2022.txt"),
        "a11": get("a11", OFF / "annex11_2011.txt"),
        "p11": get("p11", OFF / "cfr21_11.txt"),
        "ex1": get("ex1", ROOT / "source" / "annex1_extract.md"),
        "ex11": get("ex11", ROOT / "source" / "annex11_part11_extract.md"),
        "tables": yaml.safe_load(get("tables", ROOT / "source" / "tables.yaml")),
    }


def extract_ids(md):
    return [m.group(1).strip() for m in re.finditer(r"^\| ([^|]+?) \|", md, re.M)
            if m.group(1).strip() not in ("Paragraph", "---")]


def p11_index(text):
    """Map every Part 11 paragraph (e.g. '11.200(a)(1)(i)') to its text, following the nesting."""
    index = {}
    for section in text.split("<<<SECTION>>>"):
        head = re.search(r"§ (11\.\d+) ", section)
        if not head:
            continue
        sec = head.group(1)
        paras = [p.strip() for p in section.strip().split("\n\n")[1:]]
        index[sec] = " ".join(p for p in paras if not re.match(r"\(", p))  # lead-in
        stack = []
        for p in paras:
            m = re.match(r"\(([a-z]+|\d+)\)", p)
            if not m:
                continue
            label = m.group(1)
            if re.fullmatch(r"\d+", label):
                level = 1
            elif re.fullmatch(r"[ivx]+", label) and stack and len(stack) >= 2:
                level = 2
            else:
                level = 0
            stack = stack[:level] + [label]
            index[sec + "".join(f"({x})" for x in stack)] = p
    return index


def a11_ids(text):
    ids = {f"A11 P{i}" for i in (1, 2, 3)}
    for m in re.finditer(r"^(\d+(?:\.\d+)?)[ .]", text, re.M):
        ids.add("A11 " + m.group(1).rstrip("."))
    for m in re.finditer(r"^([abc])\. ", text, re.M):
        ids.add(f"A11 14({m.group(1)})")
    return ids


def a1_ids(text):
    return {m.group(1) for m in re.finditer(r"^(\d+\.\d+)\s?", text, re.M)}


def table_rows(text, title):
    """Return {grade: [values]} for a table whose numeric rows follow `title` in the text layer."""
    start = text.index(title)
    block = text[start:start + 1500]
    rows = {}
    for grade in "ABCD":
        m = re.search(rf"^{grade} (.+)$", block, re.M)
        rows[grade] = m.group(1) if m else ""
    return rows


def check(data):
    errors, info = [], []
    a1, a11, p11 = data["a1"], data["a11"], data["p11"]

    # 1. paragraph ids
    known_a1 = a1_ids(a1)
    for pid in extract_ids(data["ex1"]):
        if pid.startswith("A11"):
            errors.append(f"annex1_extract.md: stray row '{pid}' (an Annex 11 paragraph in the Annex 1 extract)")
        elif pid not in known_a1:
            errors.append(f"annex1_extract.md: paragraph {pid} not found in annex1_2022.txt")
    known_a11, known_p11 = a11_ids(a11), p11_index(p11)
    ex11_ids = extract_ids(data["ex11"])
    for pid in ex11_ids:
        if pid.startswith("A11 "):
            if pid not in known_a11:
                errors.append(f"annex11_part11_extract.md: {pid} not found in annex11_2011.txt")
        elif pid.startswith("P11 "):
            if pid[4:] not in known_p11:
                errors.append(f"annex11_part11_extract.md: {pid} not found in cfr21_11.txt")
        else:
            errors.append(f"annex11_part11_extract.md: unknown id form '{pid}'")

    # 2. verbatim quotes inside table rows
    for name, md, official in (("annex1_extract.md", data["ex1"], a1),
                               ("annex11_part11_extract.md", data["ex11"], a11 + "\n" + p11)):
        for line in md.splitlines():
            if not line.startswith("| "):
                continue
            for q in re.findall(r'"([^"]{12,})"', line):
                if norm(q) not in norm(official):
                    errors.append(f"{name}: quoted text not verbatim in the official text: \"{q}\"")

    # 3. tables
    t = data["tables"]
    particle_cols = ["at_rest_0_5", "in_operation_0_5", "at_rest_5_0", "in_operation_5_0"]
    def fmt(n):
        return f"{n:,}".replace(",", " ")
    for key, title, note in (("table_1", "Table 1: Maximum permitted total particle concentration for classification", "b"),
                             ("table_5", "Table 5: Maximum permitted total particle concentration for monitoring.", "a")):
        block = a1[a1.index(title):][:900]
        v = t[key]["values"]
        # Rebuild each row as the PDF prints it (thin-space thousands, placeholders for null cells)
        # and require it verbatim: any changed value changes the row text.
        for grade in "ABC":
            cells = [fmt(v[grade][c]) if v[grade][c] is not None else "Not specified (a)" for c in particle_cols]
            row = f"{grade} " + " ".join(cells)
            if not re.search(rf"^{re.escape(row)}$", block, re.M):
                errors.append(f"tables.yaml {key} row {grade} gives '{row}', not found in the official table")
        d = v["D"]
        if d["in_operation_0_5"] is not None or d["in_operation_5_0"] is not None:
            errors.append(f"tables.yaml {key} D in-operation limits should be null ('Not predetermined')")
        row_d = (f"D {fmt(d['at_rest_0_5'])} Not\npredetermined ({note})\n"
                 f"{fmt(d['at_rest_5_0'])} Not\npredetermined ({note})")
        if row_d not in block:
            errors.append(f"tables.yaml {key} row D gives {row_d!r}, not found in the official table")
    for key, title, cols in (("table_2", "Table 2: Maximum permitted microbial contamination level during qualification",
                              ["air_cfu_m3", "settle_plate_cfu_4h", "contact_plate_cfu_plate"]),
                             ("table_6", "Table 6: Maximum action limits for viable particle contamination",
                              ["air_cfu_m3", "settle_plate_cfu_4h", "contact_plate_cfu_plate", "glove_print_cfu_glove"])):
        rows = table_rows(a1, title)
        for grade, raw in rows.items():
            if grade == "A":
                if not raw.startswith("No growth"):
                    errors.append(f"{key} grade A row is '{raw}', expected 'No growth'")
                values = [0] * len(cols)   # one merged 'No growth' cell across every column
            else:
                values = [None if x == "-" else int(x) for x in raw.split()]
                values += [None] * (len(cols) - len(values))
            for col, official in zip(cols, values):
                if t[key]["values"][grade][col] != official:
                    errors.append(f"tables.yaml {key} {grade}.{col} = {t[key]['values'][grade][col]}, "
                                  f"official {official}")
    req = t["intervals"]["requalification"]["max_interval_months"]
    for grades, months in (("A & B", 6), ("C & D", 12)):
        if f"requalification of grade {grades} areas, is {months} months" not in a1:
            errors.append(f"4.32: '{grades} ... {months} months' not in the official text")
        for g in grades.split(" & "):
            if req[g] != months:
                errors.append(f"tables.yaml requalification {g} = {req[g]}, official {months}")
    if t["intervals"]["clean_up"]["guidance_minutes"] != 20 or "guidance value of less than 20 minutes" not in a1:
        errors.append("clean-up guidance value does not match '< 20 minutes' in 4.29 / Table 5 note 1")
    for needle in ("0.36 – 0.54 m/s (guidance value)", "at least 28 litres (1ft3) per minute"):
        if needle not in a1:
            errors.append(f"expected official wording missing: {needle}")

    # 4. coverage (information only)
    a11_paras = sorted(i for i in known_a11 if not re.fullmatch(r"A11 (3|4|7|8|12)", i))
    missing_a11 = [i for i in a11_paras if i not in ex11_ids]
    in_scope = [k for k in known_p11 if re.match(r"11\.(10|30|50|70|100|200|300)", k)]
    missing_p11 = [k for k in in_scope if "P11 " + k not in ex11_ids]
    info.append(f"Annex 11 paragraphs without a row: {missing_a11 or 'none'}")
    info.append(f"Part 11 Subpart B/C paragraphs without a row: {missing_p11 or 'none'}")
    return errors, info


def main():
    errors, info = check(load())
    for line in info:
        print("info:", line)
    if errors:
        print("FAIL\n  - " + "\n  - ".join(errors))
        return 1
    print("PASS — extract ids, quotes and Annex 1 table values match the official texts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
