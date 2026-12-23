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
5. Every row of both extracts has the six columns Paragraph | Content (summarised) | Type | Strength | Src |
   Verification (the branch 3 format), a source key from the file's Src table, a verification mark naming the
   official file of that source, and a Strength equal to the one derived here from the modal words of the
   official paragraph (strength_of). The official paragraph is located in code:
   - Annex 1: from its number to the next numbered paragraph, including its sub-items, tables and table notes;
   - Annex 11: from its number to the next number; P1-P3 are the three Principle paragraphs in document order;
     14(a)-(c) are the lettered items of 14, which also take the lead-in of 14 ("are expected to");
   - Part 11: the paragraph plus the lead-ins of its parent levels, because sub-items such as 11.10(a) or
     11.50(a)(1) have no verb of their own ("... shall include the following:").
   Strength is the strongest class found: must (must, shall, "GMP requirement", "is/are required"), should
   (should, "is/are expected", "need(s) to", "not acceptable"), may (may, could, can), else statement. These are
   the word lists of the branch 3 convention (source/annex15_extract.md).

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
    """First column of every paragraph row (the Src table of the sources is skipped)."""
    return [m.group(1).strip() for m in re.finditer(r"^\| ([^|]+?) \|", md, re.M)
            if m.group(1).strip() not in ("Paragraph", "---", "Src") and not re.fullmatch(r"S\d+", m.group(1).strip())]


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


# ------------------------------------------------------------------ official paragraphs and strength
PAGE_MARK = re.compile(r"^<<<PAGE \d+>>>$\n?", re.M)
STRENGTH_WORDS = (
    ("must", [r"\bmust\b", r"\bshall\b", r"\bGMP requirement\b", r"\b(?:is|are) required\b"]),
    ("should", [r"\bshould\b", r"\b(?:is|are) expected\b", r"\bneeds? to\b", r"\bnot acceptable\b"]),
    ("may", [r"\bmay\b", r"\bcould\b", r"\bcan\b"]),
)
STRENGTHS_B1_B2 = {"must", "should", "may", "statement"}
VERIFICATION = re.compile(r"verified against source/official/(\S+) \((\d{4}-\d{2}-\d{2})\)")
ROW_HEADER = "| Paragraph | Content (summarised) | Type | Strength | Src | Verification |"


def modal_words(text):
    """{strength class: [words found]} for the official text of one paragraph."""
    return {name: [m.group(0) for p in pats for m in re.finditer(p, text, re.I)] for name, pats in STRENGTH_WORDS}


def strength_of(text):
    found = modal_words(text)
    return next((name for name, _ in STRENGTH_WORDS if found[name]), "statement")


def a1_paragraphs(text):
    """Annex 1 paragraph id -> text from its number to the next numbered paragraph (tables and notes included)."""
    out, cur, buf = {}, None, []
    for line in PAGE_MARK.sub("", text).splitlines():
        m = re.match(r"^(\d+\.\d+)\s", line)
        if m:
            if cur:
                out.setdefault(cur, norm(" ".join(buf)))
            cur, buf = m.group(1), [line]
        elif cur:
            buf.append(line)
    if cur:
        out.setdefault(cur, norm(" ".join(buf)))
    return out


A11_PRINCIPLE_STARTS = ("This annex applies", "The application should", "Where a computerised system replaces")


def a11_paragraphs(text):
    """Annex 11 row id -> official text; 14(a)-(c) carry the lead-in of 14."""
    text = PAGE_MARK.sub("", text)
    principle = text[text.index("\nPrinciple\n") + len("\nPrinciple\n"):text.index("\nGeneral\n")]
    starts = [principle.index(s) for s in A11_PRINCIPLE_STARTS] + [len(principle)]
    out = {f"A11 P{i + 1}": norm(principle[starts[i]:starts[i + 1]]) for i in range(3)}
    cur, buf = None, []
    for line in text[text.index("\nGeneral\n"):text.index("\nGlossary\n")].splitlines():
        num, letter = re.match(r"^(\d+(?:\.\d+)?)[ .]", line), re.match(r"^([abc])\. ", line)
        if num or (letter and cur and cur.startswith("A11 14")):
            if cur:
                out[cur] = norm(" ".join(buf))
            cur = "A11 " + num.group(1).rstrip(".") if num else f"A11 14({letter.group(1)})"
            buf = [line]
        elif cur:
            buf.append(line)
    if cur:
        out[cur] = norm(" ".join(buf))
    for x in "abc":
        out[f"A11 14({x})"] = out["A11 14"] + " " + out[f"A11 14({x})"]
    return out


def p11_paragraphs(text):
    """Part 11 row id -> paragraph text plus the lead-ins of its parent levels."""
    idx = p11_index(text)
    out = {}
    for key, own in idx.items():
        sec, labels = key.split("(")[0], re.findall(r"\([^)]+\)", key)
        parents = [sec + "".join(labels[:i]) for i in range(len(labels))]
        lead_ins = [re.sub(r"\[\d+ FR [^\]]*\]", "", idx[p]) for p in parents]  # drop amendment notes
        out["P11 " + key] = norm(" ".join(lead_ins + [own]))
    return out


def extract_rows(md):
    """(line number, [cells]) for every paragraph row of the six-column tables; the Src table is skipped."""
    rows, in_table = [], False
    for n, line in enumerate(md.splitlines(), 1):
        if line.startswith("| Paragraph |"):
            in_table = line.strip() == ROW_HEADER
            if not in_table:
                rows.append((n, None))  # wrong header
            continue
        if not line.startswith("|"):
            in_table = False
            continue
        if in_table and not line.startswith("|---"):
            rows.append((n, [c.strip() for c in line.strip()[1:-1].split("|")]))
    return rows


# Src key of each extract -> official file in source/official/ (as OFFICIAL_FILE in check_register_annex15.py)
OFFICIAL_FILE = {
    "annex1_extract.md": {"S1": "annex1_2022.txt"},
    "annex11_part11_extract.md": {"S1": "annex11_2011.txt", "S2": "cfr21_11.txt"},
}


def src_table(md):
    return set(re.findall(r"^\| (S\d+) \| [^|]+ \| [^|]+ \|$", md, re.M))


def check_columns(name, md, official_by_src, errors):
    """Six columns, Src key, verification mark and Strength derived from the official paragraph."""
    srcs = OFFICIAL_FILE[name]
    if src_table(md) != set(srcs):
        errors.append(f"{name}: Src table lists {sorted(src_table(md))}, expected {sorted(srcs)}")
    rows = extract_rows(md)
    if not rows:
        errors.append(f"{name}: no rows under the header {ROW_HEADER}")
    for n, cols in rows:
        if cols is None:
            errors.append(f"{name}:{n}: table header is not '{ROW_HEADER}'")
            continue
        if len(cols) != 6:
            errors.append(f"{name}:{n}: {len(cols)} columns, expected 6")
            continue
        pid, _, _, strength, src, ver = cols
        if src not in srcs:
            errors.append(f"{name} {pid}: Src '{src}' is not in the Src table {sorted(srcs)}")
            continue
        vm = VERIFICATION.fullmatch(ver)
        if not vm:
            errors.append(f"{name} {pid}: verification must read 'verified against source/official/<file> (YYYY-MM-DD)'")
        elif vm.group(1) != srcs[src]:
            errors.append(f"{name} {pid}: verified against {vm.group(1)}, but {src} is {srcs[src]}")
        if strength not in STRENGTHS_B1_B2:
            errors.append(f"{name} {pid}: strength '{strength}' must be one of {sorted(STRENGTHS_B1_B2)}")
            continue
        official = official_by_src.get(srcs[src], {}).get(pid)
        if official is None:
            errors.append(f"{name} {pid}: no official paragraph found in {srcs[src]}")
            continue
        derived = strength_of(official)
        if strength != derived:
            found = {k: sorted(set(v)) for k, v in modal_words(official).items() if v}
            errors.append(f"{name} {pid}: strength '{strength}', but the official text gives '{derived}' "
                          f"(modal words {found or 'none'})")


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
            if not line.startswith("| ") or re.match(r"^\| (Src|S\d+) \|", line):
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

    # 5. Strength, Src and Verification columns
    a1_para = a1_paragraphs(a1)
    seq = list(a1_para)
    for pid in extract_ids(data["ex1"]):  # the paragraph after each row is the next number: no split inside a row
        if pid in seq and seq.index(pid) + 1 < len(seq):
            nxt, (s, x) = seq[seq.index(pid) + 1], pid.split(".")
            if nxt != f"{s}.{int(x) + 1}":
                errors.append(f"annex1_2022.txt: paragraph {pid} is followed by {nxt}, expected {s}.{int(x) + 1}")
    check_columns("annex1_extract.md", data["ex1"], {"annex1_2022.txt": a1_para}, errors)
    check_columns("annex11_part11_extract.md", data["ex11"],
                  {"annex11_2011.txt": a11_paragraphs(a11), "cfr21_11.txt": p11_paragraphs(p11)}, errors)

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
    print("PASS — extract ids, quotes, Annex 1 table values and the strength of every row match the official texts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
