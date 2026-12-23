"""Authoring tool: writes the DMN 1.3 files rules/a1_*.dmn (branch 1, EU GMP Annex 1) from source/tables.yaml
(limit values) and the decision tables below (derived from register/annex1.yaml).

Provenance (prose next to code) is generated, never typed here: every decision table and every rule row carries
the requirement id(s) it implements, the source paragraph ids of those requirements (register source.paragraph)
with the extract text, strength and verification of each paragraph (source/annex1_extract.md, columns
Paragraph | Content | Type | Strength | Src | Verification), the table notes the register cites ("table 6 footnote
(c)", resolved to their paragraph and text through source/tables.yaml), the source table of the requirement, and
the basis flags: the register's open norm text and the "open norm made concrete by a company parameter" flag,
flagged as interpretation. register/annex1.yaml records no gate decisions and no interpretation ids; the prose
says "none". rules/test_smoke.py checks the prose against the register and the extract, parsed independently.

The .dmn files are the executable source of truth; this script does NOT run
during evaluation. It only exists to avoid typing errors in the limit values and
to add a DRD layout (DMNDI), so the files open cleanly in Camunda Modeler /
demo.bpmn.io.

Note: if you edit the .dmn files in the Modeler, do not run this script again
without making the same change here.

Usage:  python3 rules/generate_dmn.py
"""
from __future__ import annotations

import functools
import itertools
import re
from pathlib import Path
from xml.sax.saxutils import escape

import yaml

HERE = Path(__file__).resolve().parent
TABLES = HERE.parent / "source" / "tables.yaml"
A1_REGISTER = HERE.parent / "register" / "annex1.yaml"
A1_EXTRACT = HERE.parent / "source" / "annex1_extract.md"

NS_DMN = "https://www.omg.org/spec/DMN/20191111/MODEL/"
NS_DMNDI = "https://www.omg.org/spec/DMN/20191111/DMNDI/"
NS_DC = "http://www.omg.org/spec/DMN/20180521/DC/"
NS_DI = "http://www.omg.org/spec/DMN/20180521/DI/"

GRADES = ["A", "B", "C", "D"]
STATES = [("at_rest", "at_rest"), ("in_operation", "in_operation")]
SIZES = [("0.5", "0_5"), ("5.0", "5_0")]

ANY = "-"


def q(s: str) -> str:
    """FEEL string literal."""
    return f'"{s}"'


def num(v) -> str:
    return "null" if v is None else str(v)


class Model:
    """Builds one DMN definitions file with decisions, inputData and DMNDI."""

    def __init__(self, ident: str, name: str, documentation: str):
        self.ident = ident
        self.name = name
        self.doc = documentation
        self.inputs: list[tuple[str, str, str]] = []  # (id, name, typeRef)
        self.decisions: list[dict] = []
        self._counter = itertools.count(1)

    def nid(self, prefix: str) -> str:
        return f"{prefix}_{next(self._counter)}"

    def input_data(self, name: str, type_ref: str) -> None:
        self.inputs.append((f"in_{name}", name, type_ref))

    def decision(self, ident, name, description, hit_policy, input_columns, output_columns,
                 rules, required_decisions=(), required_inputs=()):
        """input_columns: [(label, typeRef)], output_columns: [(name, typeRef|None)],
        rules: [([input entries], [output entries], annotation)]"""
        for in_entries, out_entries, _ in rules:
            assert len(in_entries) == len(input_columns), (name, in_entries)
            assert len(out_entries) == len(output_columns), (name, out_entries)
        self.decisions.append(dict(
            id=ident, name=name, description=description, hp=hit_policy,
            cin=input_columns, cout=output_columns, rules=rules,
            req_d=list(required_decisions), req_i=list(required_inputs)))

    # ------------------------------------------------------------------ XML
    def xml(self) -> str:
        o: list[str] = []
        o.append('<?xml version="1.0" encoding="UTF-8"?>')
        o.append(
            f'<definitions xmlns="{NS_DMN}" xmlns:dmndi="{NS_DMNDI}" xmlns:dc="{NS_DC}" '
            f'xmlns:di="{NS_DI}" id="{self.ident}" name="{escape(self.name)}" '
            f'namespace="https://gmp-as-code/annex1/{self.ident}">')
        o.append(f"  <description>{escape(self.doc)}</description>")
        for d in self.decisions:
            o.append(f'  <decision id="{d["id"]}" name="{escape(d["name"])}">')
            o.append(f"    <description>{escape(d['description'])}</description>")
            for r in d["req_d"]:
                o.append(f'    <informationRequirement id="ir_{d["id"]}__{r}">'
                         f'<requiredDecision href="#{r}"/></informationRequirement>')
            for r in d["req_i"]:
                o.append(f'    <informationRequirement id="ir_{d["id"]}__in_{r}">'
                         f'<requiredInput href="#in_{r}"/></informationRequirement>')
            o.append(f'    <decisionTable id="dt_{d["id"]}" hitPolicy="{d["hp"]}">')
            for label, tr in d["cin"]:
                o.append(f'      <input id="{self.nid("inp")}" label="{label}">'
                         f'<inputExpression id="{self.nid("ie")}" typeRef="{tr}">'
                         f"<text>{label}</text></inputExpression></input>")
            for name, tr in d["cout"]:
                trs = f' typeRef="{tr}"' if tr else ""
                o.append(f'      <output id="{self.nid("out")}" label="{name}" name="{name}"{trs}/>')
            for in_e, out_e, note in d["rules"]:
                o.append(f'      <rule id="{self.nid("rule")}">')
                if note:
                    o.append(f"        <description>{escape(note)}</description>")
                for e in in_e:
                    o.append(f'        <inputEntry id="{self.nid("ie")}"><text>{escape(e)}</text></inputEntry>')
                for e in out_e:
                    o.append(f'        <outputEntry id="{self.nid("oe")}"><text>{escape(e)}</text></outputEntry>')
                o.append("      </rule>")
            o.append("    </decisionTable>")
            o.append("  </decision>")
        for iid, name, tr in self.inputs:
            o.append(f'  <inputData id="{iid}" name="{name}">'
                     f'<variable id="var_{name}" name="{name}" typeRef="{tr}"/></inputData>')
        o.extend(self._dmndi())
        o.append("</definitions>")
        return "\n".join(o) + "\n"

    def _dmndi(self) -> list[str]:
        # Simple layout: decisions in one column (first at the bottom), inputs on the left.
        pos = {}
        n = len(self.decisions)
        for k, d in enumerate(self.decisions):
            pos[d["id"]] = (420, 80 + (n - 1 - k) * 140, 220, 80)
        for k, (iid, _, _) in enumerate(self.inputs):
            pos[iid] = (40, 60 + k * 70, 170, 45)
        o = ["  <dmndi:DMNDI>", f'    <dmndi:DMNDiagram id="drd_{self.ident}">']
        for ident, (x, y, w, h) in pos.items():
            o.append(f'      <dmndi:DMNShape id="shape_{ident}" dmnElementRef="{ident}">'
                     f'<dc:Bounds height="{h}" width="{w}" x="{x}" y="{y}"/></dmndi:DMNShape>')
        for d in self.decisions:
            dx, dy, dw, dh = pos[d["id"]]
            for r in d["req_d"]:
                sx, sy, sw, sh = pos[r]
                o.append(f'      <dmndi:DMNEdge id="edge_{d["id"]}__{r}" dmnElementRef="ir_{d["id"]}__{r}">'
                         f'<di:waypoint x="{sx + sw // 2}" y="{sy}"/>'
                         f'<di:waypoint x="{dx + dw // 2}" y="{dy + dh}"/></dmndi:DMNEdge>')
            for r in d["req_i"]:
                sx, sy, sw, sh = pos[f"in_{r}"]
                o.append(f'      <dmndi:DMNEdge id="edge_{d["id"]}__in_{r}" dmnElementRef="ir_{d["id"]}__in_{r}">'
                         f'<di:waypoint x="{sx + sw}" y="{sy + sh // 2}"/>'
                         f'<di:waypoint x="{dx}" y="{dy + dh // 2}"/></dmndi:DMNEdge>')
        o += ["    </dmndi:DMNDiagram>", "  </dmndi:DMNDI>"]
        return o


# ====================================================================== provenance (branch 1)
# Model above is shared with the branch 2 and 3 generators and stays unchanged; A1Model adds the branch 1 prose.
@functools.cache
def a1_register() -> dict:
    reg = yaml.safe_load(A1_REGISTER.read_text(encoding="utf-8"))
    return {r["id"]: r for r in reg["requirements"]}


@functools.cache
def a1_extract() -> dict[str, tuple[str, str, str]]:
    """paragraph id -> (content, verification, strength) from source/annex1_extract.md
    (columns: Paragraph | Content | Type | Strength | Src | Verification)."""
    out = {}
    for line in A1_EXTRACT.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| "):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 6 or cells[0] in ("Paragraph", "Src") or set(cells[0]) <= set("-"):
            continue
        out[cells[0]] = (cells[1], cells[5], cells[3])
    return out


NOTE_REF = re.compile(r"table (\d+) (?:footnote \(([a-z])\)|note (\d+))")


def a1_sources(rid: str) -> tuple[list[str], list[tuple[str, str, str, str]]]:
    """(paragraph ids, table notes) of a requirement. source.paragraph is a list separated by ", "; an item
    "table N footnote (x)" / "table N note k" is a note of tables.yaml table_N, part of that table's paragraph:
    (register text, tables.yaml path, paragraph, note text)."""
    tab = load_tables()
    paras, notes = [], []
    for item in (t.strip() for t in a1_register()[rid]["source"]["paragraph"].split(",")):
        m = NOTE_REF.fullmatch(item)
        if m:
            key, fkey = f"table_{m.group(1)}", m.group(2) or f"note_{m.group(3)}"
            parent = tab[key]["paragraph"]
            paras.append(parent)
            notes.append((item, f"{key}.footnotes.{fkey}", parent, tab[key]["footnotes"][fkey]))
        else:
            paras.append(item)
    return list(dict.fromkeys(paras)), notes


def a1_data(rid: str) -> str | None:
    """Source table of a requirement (register source.table, a dotted path into source/tables.yaml)."""
    key = a1_register()[rid]["source"].get("table")
    if not key:
        return None
    node = load_tables()
    for part in key.split("."):
        node = node[part]
    title = f' "{node["title"]}"' if "title" in node else ""
    return f"source/tables.yaml {key}{title} (paragraph {node['paragraph']})"


def a1_basis(rid: str) -> list[str]:
    r = a1_register()[rid]
    flags = []
    if r["type"] == "open_norm_parameterised":
        params = [k for k, d in r["inputs"].items() if "company parameter" in str(d)]
        flags.append("interpretation: open norm made concrete by a company parameter (" + ", ".join(params) + ")")
    if r.get("open_norm"):
        flags.append(f"interpretation (register open_norm): \"{' '.join(str(r['open_norm']).split())}\"")
    if r.get("uses_limit_of"):
        flags.append(f"uses the limit of {r['uses_limit_of']} (register uses_limit_of)")
    return flags or ["regulation text as written (no interpretation recorded)"]


def a1_provenance(rids: list[str]) -> str:
    reg, ext = a1_register(), a1_extract()
    paras, notes, data = [], [], []
    for rid in rids:
        p, n = a1_sources(rid)
        paras += p
        notes += n
        if a1_data(rid):
            data.append(a1_data(rid))
    paras, notes, data = (list(dict.fromkeys(x)) for x in (paras, notes, data))
    parts = ["Requirements: " + ", ".join(f"{r} (type {reg[r]['type']})" for r in rids) + "."]
    src = []
    for p in paras:
        content, verification, strength = ext[p]
        src.append(f'{p} [{strength}] [{verification}]: "{content}"')
    parts.append("Source: " + " | ".join(src) + ".")
    if notes:
        parts.append("Table notes (summaries in source/tables.yaml): " + " | ".join(
            f'{item} = {path}, part of {parent}: "{text}"' for item, path, parent, text in notes) + ".")
    if data:
        parts.append("Data: " + " | ".join(data) + ".")
    parts.append("Gate decisions: none.")
    parts.append("Interpretations: none.")
    parts.append("Basis: " + " | ".join(f"{rid}: " + "; ".join(a1_basis(rid)) for rid in rids) + ".")
    return " ".join(parts)


class A1Model(Model):
    """Model whose file, decisions and rule rows carry the branch 1 provenance."""

    def __init__(self, ident: str, name: str, documentation: str, rids: list[str]):
        super().__init__(ident, name, f"{documentation} {a1_provenance(rids)}")

    def decision(self, ident, name, description, hit_policy, input_columns, output_columns,
                 rules, required_decisions=(), required_inputs=(), *, rids):
        prov = a1_provenance(rids)
        rules = [(i, o, f"{note or 'Rule row'} || {prov}") for i, o, note in rules]
        super().decision(ident, name, f"{description} {prov}", hit_policy, input_columns, output_columns,
                         rules, required_decisions, required_inputs)


def footnote_text(table: dict, source_note: str) -> str:
    """' - footnote (x): <text>' for a cell note ending in '(x)', from source/tables.yaml; else ''."""
    m = re.search(r"\(([a-z])\)$", source_note)
    return f" - footnote ({m.group(1)}): {table['footnotes'][m.group(1)]}" if m else ""


# ====================================================================== tables
def load_tables() -> dict:
    with open(TABLES, encoding="utf-8") as f:
        return yaml.safe_load(f)


def particles_lookup(m: Model, ident, name, table, table_name, paragraph, statuses, rids):
    """Lookup table (grade, state, size) -> table_limit, cell_status."""
    rules = []
    for g in GRADES:
        for s, sk in STATES:
            for z, zk in SIZES:
                key = f"{sk}_{zk}"
                value = table["values"][g][key]
                source_note = (table.get("notes") or {}).get(f"{g}.{key}")
                if value is None:
                    status = statuses[source_note]
                    note = f"{table_name} ({paragraph}): empty cell, '{source_note}'" + footnote_text(table, source_note)
                else:
                    status = "limit"
                    note = f"{table_name} ({paragraph}): {value} particles/m3"
                rules.append(([q(g), q(s), q(z)], [num(value), q(status)], note))
    m.decision(ident, name,
               f"{table_name} of EU GMP Annex 1 (paragraph {paragraph}). Values taken from source/tables.yaml. "
               "cell_status 'limit' = the cell holds a number; otherwise the cell is empty and the status says why.",
               "UNIQUE",
               [("grade", "string"), ("state", "string"), ("size", "string")],
               [("table_limit", "number"), ("cell_status", "string")],
               rules, required_inputs=["grade", "state", "size"], rids=rids)


def viable_lookup(m: Model, ident, name, table, table_name, paragraph, methods, rids):
    rules = []
    for g in GRADES:
        for method, key in methods:
            value = table["values"][g][key]
            if value is None:
                source_note = table["notes"][f"{g}.{key}"]
                rules.append(([q(g), q(method)], ["null", q("no_limit_in_table")],
                              f"{table_name} ({paragraph}): empty cell, '{source_note}'"))
            else:
                extra = " ('no growth')" if value == 0 else ""
                rules.append(([q(g), q(method)], [num(value), q("limit")],
                              f"{table_name} ({paragraph}): {value} cfu ({key}){extra}"))
    m.decision(ident, name,
               f"{table_name} of EU GMP Annex 1 (paragraph {paragraph}). Values taken from source/tables.yaml. "
               "0 = 'no growth': any count >= 1 is an exceedance.",
               "UNIQUE", [("grade", "string"), ("method", "string")],
               [("table_limit", "number"), ("cell_status", "string")],
               rules, required_inputs=["grade", "method"], rids=rids)


# ====================================================================== models
def model_classification(tab) -> Model:
    m = A1Model("a1_cls_01", "A1-CLS-01 Classification by total particles (Table 1)",
                "Requirement A1-CLS-01 from register/annex1.yaml. Decision 'classification'.", ["A1-CLS-01"])
    for n, t in [("grade", "string"), ("state", "string"), ("size", "string"),
                 ("concentration", "number"), ("company_limit", "number")]:
        m.input_data(n, t)
    particles_lookup(m, "table_1", "Table 1 - classification limit", tab["table_1"], "Table 1", "4.27",
                     {"not specified (a)": "not_specified_a", "not predetermined (b)": "not_predetermined_b"},
                     ["A1-CLS-01"])
    m.decision("classification", "Classification (A1-CLS-01)",
               "Steps 3-5 of the rule of A1-CLS-01. Hit policy FIRST: the first matching rule from top to "
               "bottom applies. Equal to the limit is compliant. Input validation (step 1) happens beforehand.",
               "FIRST",
               [("cell_status", "string"), ("concentration", "number"), ("company_limit", "number")],
               [("outcome", "string")],
               [
                   ([q("limit"), "<= table_limit", ANY], [q("compliant")],
                    "Step 3: number in the table; any company_limit is ignored"),
                   ([q("limit"), ANY, ANY], [q("non_compliant")], "Step 3: above the table limit"),
                   ([q("not_specified_a"), ANY, ANY], [q("no_limit_ccs")],
                    "Step 4: 'not specified (a)' - classification at 5 um only according to CCS/trends"),
                   ([q("not_predetermined_b"), ANY, "null"], [q("limit_not_set")],
                    "Step 5: 'not predetermined (b)' without company_limit"),
                   ([q("not_predetermined_b"), "<= company_limit", ANY], [q("compliant")],
                    "Step 5: comparison with the company_limit"),
                   ([q("not_predetermined_b"), ANY, ANY], [q("non_compliant")],
                    "Step 5: above the company_limit"),
               ],
               required_decisions=["table_1"], required_inputs=["concentration", "company_limit"],
               rids=["A1-CLS-01"])
    return m


def model_qualification(tab) -> Model:
    m = A1Model("a1_qual_01", "A1-QUAL-01 Microbial limits during qualification (Table 2)",
                "Requirement A1-QUAL-01 from register/annex1.yaml. Decision 'qualification'.", ["A1-QUAL-01"])
    for n, t in [("grade", "string"), ("method", "string"), ("cfu", "number")]:
        m.input_data(n, t)
    viable_lookup(m, "table_2", "Table 2 - qualification limit", tab["table_2"], "Table 2", "4.31",
                  [("air", "air_cfu_m3"), ("settle_plate", "settle_plate_cfu_4h"),
                   ("contact_plate", "contact_plate_cfu_plate")], ["A1-QUAL-01"])
    m.decision("qualification", "Qualification (A1-QUAL-01)",
               "Step 2 of A1-QUAL-01: cfu <= limit -> compliant. 'glove_print' is not in Table 2 and is rejected "
               "as invalid_input by input validation (step 1).",
               "FIRST", [("cfu", "number")], [("outcome", "string")],
               [
                   (["<= table_limit"], [q("compliant")], "cfu less than or equal to the limit"),
                   ([ANY], [q("non_compliant")], "above the limit (for 0 = 'no growth': any growth)"),
               ],
               required_decisions=["table_2"], required_inputs=["cfu"], rids=["A1-QUAL-01"])
    return m


def model_requalification(tab) -> Model:
    m = A1Model("a1_req_01", "A1-REQ-01 Maximum requalification interval",
              "Requirement A1-REQ-01 from register/annex1.yaml. Decision 'requalification'. Two steps: the engine "
              "first reads the interval (months) from the table; the Python glue adds that number of calendar "
              "months to last_date (last day of the month if the day does not exist) and passes the result to "
              "the status table as computed_due_date.", ["A1-REQ-01"])
    for n, t in [("grade", "string"), ("last_date", "date"), ("evaluation_date", "date"),
                 ("computed_due_date", "date")]:
        m.input_data(n, t)
    interval = tab["intervals"]["requalification"]
    m.decision("requalification_interval", "Maximum requalification interval",
               f"Paragraph {interval['paragraph']}: maximum interval between (re)qualifications, in calendar months.",
               "UNIQUE", [("grade", "string")], [("max_interval_months", "number")],
               [([q(g)], [num(interval["max_interval_months"][g])],
                 f"Grade {g}: {interval['max_interval_months'][g]} months") for g in GRADES],
               required_inputs=["grade"], rids=["A1-REQ-01"])
    m.decision("requalification_status", "Requalification status (A1-REQ-01)",
               "Steps 1 (date order), 3 and 4 of A1-REQ-01. Hit policy FIRST. On the due date itself the "
               "qualification is still valid.",
               "FIRST", [("evaluation_date", "date")],
               [("outcome", "string"), ("due_date", "date")],
               [
                   (["< last_date"], [q("invalid_input"), "null"],
                    "Step 1: evaluation date before the last qualification; due_date empty (step 4)"),
                   (["<= computed_due_date"], [q("valid"), "computed_due_date"],
                    "Step 3: on or before the due date"),
                   ([ANY], [q("expired"), "computed_due_date"], "Step 3: after the due date"),
               ],
               required_decisions=["requalification_interval"],
               required_inputs=["last_date", "evaluation_date", "computed_due_date"], rids=["A1-REQ-01"])
    return m


def model_clean_up(tab) -> Model:
    t = tab["intervals"]["clean_up"]
    m = A1Model("a1_cu_01", "A1-CU-01 Clean-up to at-rest limits",
              "Requirement A1-CU-01 from register/annex1.yaml. Decision 'clean_up'. A guidance value is not a hard "
              "limit: above_guidance calls for a justification in the qualification, not a rejection.", ["A1-CU-01"])
    m.input_data("minutes", "number")
    m.decision("clean_up_guidance", "Clean-up guidance value",
               f"Paragraph {t['paragraph']}: clean-up in less than {t['guidance_minutes']} minutes ({t['kind']}).",
               "UNIQUE", [], [("guidance_minutes", "number")],
               [([], [num(t["guidance_minutes"])], "Guidance value: 'less than' this value")], rids=["A1-CU-01"])
    m.decision("clean_up", "Clean-up (A1-CU-01)",
               "minutes < guidance value -> within_guidance; the guidance value itself is therefore already "
               "above_guidance.",
               "FIRST", [("minutes", "number")], [("outcome", "string")],
               [
                   (["< guidance_minutes"], [q("within_guidance")], "strictly less than the guidance value"),
                   ([ANY], [q("above_guidance")], "equal to or above the guidance value"),
               ],
               required_decisions=["clean_up_guidance"], required_inputs=["minutes"], rids=["A1-CU-01"])
    return m


def model_particles(tab) -> Model:
    m = A1Model("a1_em_01_04", "A1-EM-01 and A1-EM-04 Monitoring of total particles (Table 5)",
              "Requirements A1-EM-01 (decision 'monitoring_particles': Table 5 -> Effective action limit -> "
              "Monitoring) and A1-EM-04 (decision 'grade_a_series': Series parameters -> Table 5 -> Series). Both "
              "use the same Table 5, so the action limit for grade A, 5 um is stored in one place only.",
                ["A1-EM-01", "A1-EM-04"])
    for n, t in [("grade", "string"), ("state", "string"), ("size", "string"),
                 ("concentration", "number"), ("stricter_action_limit", "number"), ("alert_level", "number"),
                 ("max_count", "number"), ("longest_run_above_zero", "number"),
                 ("consecutive_threshold", "number")]:
        m.input_data(n, t)
    particles_lookup(m, "table_5", "Table 5 - monitoring limit", tab["table_5"], "Table 5", "9.15",
                     {"not predetermined (a)": "not_predetermined_a"}, ["A1-EM-01", "A1-EM-04"])
    m.decision("effective_action_limit", "Effective action limit particles (A1-EM-01)",
               "Step 3 of A1-EM-01. A company action limit may be stricter (9.9), not looser. "
               "step = 'continue' if there is an effective action limit; otherwise the outcome to stop with.",
               "FIRST", [("cell_status", "string"), ("stricter_action_limit", "number")],
               [("action_limit", "number"), ("step", "string")],
               [
                   ([q("limit"), "null"], ["table_limit", q("continue")],
                    "T is a number, no company limit: L = T"),
                   ([q("limit"), "> table_limit"], ["null", q("invalid_input")],
                    "Company limit looser than the table: not allowed"),
                   ([q("limit"), ANY], ["stricter_action_limit", q("continue")], "L = stricter company limit"),
                   ([q("not_predetermined_a"), "null"], ["null", q("limit_not_set")],
                    "Grade D in operation without company limit: stop"),
                   ([q("not_predetermined_a"), ANY], ["stricter_action_limit", q("continue")],
                    "Grade D in operation: L = company limit"),
               ],
               required_decisions=["table_5"], required_inputs=["stricter_action_limit"], rids=["A1-EM-01"])
    m.decision("monitoring_particles", "Monitoring of total particles (A1-EM-01)",
               "Steps 4-7 of A1-EM-01. Hit policy FIRST, in the order of the register.",
               "FIRST", [("step", "string"), ("alert_level", "number"), ("concentration", "number")],
               [("outcome", "string")],
               [
                   ([q("invalid_input"), ANY, ANY], [q("invalid_input")],
                    "Step 3: company limit looser than the table"),
                   ([q("limit_not_set"), ANY, ANY], [q("limit_not_set")], "Step 3: no limit"),
                   ([q("continue"), "> action_limit", ANY], [q("invalid_input")],
                    "Step 4: alert_level above the action limit"),
                   ([q("continue"), ANY, "> action_limit"], [q("action_excursion")], "Step 5: above the action limit"),
                   ([q("continue"), "not(null)", "> alert_level"], [q("alert_excursion")],
                    "Step 6: above the alert level"),
                   ([q("continue"), ANY, ANY], [q("within_limits")], "Step 7"),
               ],
               required_decisions=["effective_action_limit"], required_inputs=["alert_level", "concentration"],
               rids=["A1-EM-01"])
    m.decision("series_parameters", "Series parameters (A1-EM-04)",
               "A1-EM-04 uses the action limit from Table 5 for grade A, in operation, >= 5 um.",
               "UNIQUE", [], [("grade", "string"), ("state", "string"), ("size", "string")],
               [([], [q("A"), q("in_operation"), q("5.0")], "Table 5, grade A, in operation, 5 um")],
               rids=["A1-EM-04"])
    m.decision("grade_a_series", "Series of low counts grade A (A1-EM-04)",
               "Steps 2-5 of A1-EM-04. The glue code computes max_count (highest count) and "
               "longest_run_above_zero (longest run of consecutive counts > 0). 'Regular but not "
               "consecutive' remains a judgement by QA (open norm).",
               "FIRST", [("max_count", "number"), ("consecutive_threshold", "number"),
                         ("longest_run_above_zero", "number")],
               [("outcome", "string")],
               [
                   (["> table_limit", ANY, ANY], [q("action_excursion")],
                    "Step 2: a count above the action limit (Table 5, A, 5 um, in operation)"),
                   ([ANY, "null", ANY], [q("parameter_missing")], "Step 3: no consecutive_threshold"),
                   ([ANY, ANY, ">= consecutive_threshold"], [q("investigate")],
                    "Step 4: at least threshold consecutive counts > 0"),
                   ([ANY, ANY, ANY], [q("no_signal")], "Step 5"),
               ],
               required_decisions=["table_5", "series_parameters"],
               required_inputs=["max_count", "consecutive_threshold", "longest_run_above_zero"], rids=["A1-EM-04"])
    return m


def model_viable(tab) -> Model:
    m = A1Model("a1_em_02", "A1-EM-02 Monitoring of viable contamination (Table 6)",
                "Requirement A1-EM-02 from register/annex1.yaml. Decision 'monitoring_viable'.", ["A1-EM-02"])
    for n, t in [("grade", "string"), ("method", "string"), ("cfu", "number"),
                 ("stricter_action_limit", "number"), ("alert_level", "number")]:
        m.input_data(n, t)
    viable_lookup(m, "table_6", "Table 6 - viable action limit", tab["table_6"], "Table 6", "9.30",
                  [("air", "air_cfu_m3"), ("settle_plate", "settle_plate_cfu_4h"),
                   ("contact_plate", "contact_plate_cfu_plate"), ("glove_print", "glove_print_cfu_glove")],
                  ["A1-EM-02"])
    m.decision("effective_action_limit_viable", "Effective action limit viable (A1-EM-02)",
               "Steps 3-5 of A1-EM-02. step = 'continue' if there is an effective action limit; otherwise the "
               "outcome to stop with.",
               "FIRST", [("cell_status", "string"), ("grade", "string"), ("stricter_action_limit", "number"),
                         ("alert_level", "number")],
               [("action_limit", "number"), ("step", "string")],
               [
                   ([q("no_limit_in_table"), ANY, ANY, ANY], ["null", q("no_limit")],
                    "Step 3: empty cell (glove_print in C or D): stop"),
                   ([q("limit"), q("A"), "not(null)", ANY], ["null", q("invalid_input")],
                    "Step 4: grade A ('no growth') with stricter action limit"),
                   ([q("limit"), q("A"), ANY, "not(null)"], ["null", q("invalid_input")],
                    "Step 4: grade A ('no growth') with alert level"),
                   ([q("limit"), ANY, "null", ANY], ["table_limit", q("continue")], "Step 5: L = T"),
                   ([q("limit"), ANY, "> table_limit", ANY], ["null", q("invalid_input")],
                    "Step 5: company limit looser than the table"),
                   ([q("limit"), ANY, ANY, ANY], ["stricter_action_limit", q("continue")], "Step 5: L = S"),
               ],
               required_decisions=["table_6"],
               required_inputs=["grade", "stricter_action_limit", "alert_level"], rids=["A1-EM-02"])
    m.decision("monitoring_viable", "Monitoring viable (A1-EM-02)",
               "Steps 6-7 of A1-EM-02. Hit policy FIRST.",
               "FIRST", [("step", "string"), ("alert_level", "number"), ("cfu", "number")],
               [("outcome", "string")],
               [
                   ([q("no_limit"), ANY, ANY], [q("no_limit")], "Step 3"),
                   ([q("invalid_input"), ANY, ANY], [q("invalid_input")], "Step 4 or 5"),
                   ([q("continue"), "> action_limit", ANY], [q("invalid_input")],
                    "Step 6: alert_level above the action limit"),
                   ([q("continue"), ANY, "> action_limit"], [q("action_excursion")], "Step 7: above the action limit"),
                   ([q("continue"), "not(null)", "> alert_level"], [q("alert_excursion")],
                    "Step 7: above the alert level"),
                   ([q("continue"), ANY, ANY], [q("within_limits")], "Step 7"),
               ],
               required_decisions=["effective_action_limit_viable"], required_inputs=["alert_level", "cfu"],
               rids=["A1-EM-02"])
    return m


def model_follow_up() -> Model:
    m = A1Model("a1_em_03", "A1-EM-03 Follow-up after a monitoring result",
              "Requirement A1-EM-03 from register/annex1.yaml. Decision 'follow_up'. The actions are in the fixed "
              "order of the register.", ["A1-EM-03"])
    m.input_data("outcome", "string")
    as_list = lambda *a: "[" + ", ".join(q(x) for x in a) + "]"  # noqa: E731
    m.decision("follow_up", "Follow-up (A1-EM-03)",
               "Required actions per monitoring outcome (9.13, Table 6 footnote c, Table 5 footnote a). "
               "Any other value -> invalid_input.",
               "FIRST", [("outcome", "string")], [("actions", None), ("result", "string")],
               [
                   ([q("action_excursion")],
                    [as_list("root_cause_investigation", "batch_impact_assessment", "capa"), q("actions")],
                    "Action excursion"),
                   ([q("investigate")], [as_list("root_cause_investigation"), q("actions")], "Series of low counts"),
                   ([q("alert_excursion")], [as_list("review_and_follow_up"), q("actions")], "Alert excursion"),
                   ([q("limit_not_set")], [as_list("set_limit_by_risk_assessment"), q("actions")],
                    "Grade D in operation without a limit"),
                   ([q("within_limits")], ["[]", q("actions")], "No action"),
                   ([q("no_signal")], ["[]", q("actions")], "No action"),
                   ([q("no_limit")], ["[]", q("actions")], "No action"),
                   ([ANY], ["null", q("invalid_input")], "Any other value"),
               ],
               required_inputs=["outcome"], rids=["A1-EM-03"])
    return m


FILES = {
    "a1_cls_01_classification.dmn": model_classification,
    "a1_qual_01_qualification.dmn": model_qualification,
    "a1_req_01_requalification.dmn": model_requalification,
    "a1_cu_01_clean_up.dmn": model_clean_up,
    "a1_em_01_04_particles.dmn": model_particles,
    "a1_em_02_viable.dmn": model_viable,
    "a1_em_03_follow_up.dmn": lambda tab: model_follow_up(),
}


def build(name: str) -> str:
    return FILES[name](load_tables()).xml()


def main() -> None:
    missing = {p for r in a1_register() if a1_register()[r].get("executable") for p in a1_sources(r)[0]
               if p not in a1_extract()}
    assert not missing, f"paragraph ids not in the extract: {sorted(missing)}"
    for name in FILES:
        (HERE / name).write_text(build(name), encoding="utf-8")
        print("written:", name)


if __name__ == "__main__":
    main()
