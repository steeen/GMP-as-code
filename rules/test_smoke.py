"""Smoke tests for the DMN implementation (own examples based on register/annex1.yaml)."""
import xml.etree.ElementTree as et
from pathlib import Path

import pytest
import yaml

from dmn_engine import CHAINS, evaluate

HERE = Path(__file__).resolve().parent
NS = {"d": "https://www.omg.org/spec/DMN/20191111/MODEL/"}


@pytest.mark.parametrize("decision,inputs,expected", [
    # A1-CLS-01
    ("classification", dict(grade="A", state="at_rest", size="0.5", concentration=3520), "compliant"),
    ("classification", dict(grade="A", state="at_rest", size="0.5", concentration=3521), "non_compliant"),
    ("classification", dict(grade="B", state="at_rest", size="5.0", concentration=0), "no_limit_ccs"),
    ("classification", dict(grade="D", state="in_operation", size="0.5", concentration=10), "limit_not_set"),
    ("classification", dict(grade="D", state="in_operation", size="0.5", concentration=10, company_limit=10),
     "compliant"),
    ("classification", dict(grade="C", state="at_rest", size="0.5", concentration=1, company_limit=0),
     "invalid_input"),
    # A1-QUAL-01
    ("qualification", dict(grade="A", method="settle_plate", cfu=1), "non_compliant"),
    ("qualification", dict(grade="D", method="air", cfu=200), "compliant"),
    ("qualification", dict(grade="B", method="glove_print", cfu=0), "invalid_input"),
    # A1-CU-01
    ("clean_up", dict(minutes=19), "within_guidance"),
    ("clean_up", dict(minutes=20), "above_guidance"),
    # A1-EM-01
    ("monitoring_particles", dict(grade="B", state="in_operation", size="5.0", concentration=2930), "within_limits"),
    ("monitoring_particles", dict(grade="B", state="in_operation", size="5.0", concentration=2931),
     "action_excursion"),
    ("monitoring_particles", dict(grade="B", state="at_rest", size="5.0", concentration=20, alert_level=15),
     "alert_excursion"),
    ("monitoring_particles", dict(grade="B", state="at_rest", size="5.0", concentration=1, stricter_action_limit=30),
     "invalid_input"),
    ("monitoring_particles", dict(grade="D", state="in_operation", size="0.5", concentration=1, alert_level=5),
     "limit_not_set"),
    # A1-EM-02
    ("monitoring_viable", dict(grade="A", method="glove_print", cfu=1), "action_excursion"),
    ("monitoring_viable", dict(grade="A", method="air", cfu=0, alert_level=0), "invalid_input"),
    ("monitoring_viable", dict(grade="D", method="glove_print", cfu=500, stricter_action_limit=1), "no_limit"),
    ("monitoring_viable", dict(grade="C", method="air", cfu=60, alert_level=50), "alert_excursion"),
    # A1-EM-04
    ("grade_a_series", dict(counts=[0, 2, 3, 0], consecutive_threshold=2), "investigate"),
    ("grade_a_series", dict(counts=[0, 2, 0, 3], consecutive_threshold=2), "no_signal"),
    ("grade_a_series", dict(counts=[30]), "action_excursion"),
    ("grade_a_series", dict(counts=[1, 1]), "parameter_missing"),
    ("grade_a_series", dict(counts=[1, 1], consecutive_threshold=1), "invalid_input"),
])
def test_outcome(decision, inputs, expected):
    assert evaluate(decision, inputs) == {"outcome": expected}


def test_requalification_end_of_month():
    assert evaluate("requalification", dict(grade="A", last_date="2025-08-31", evaluation_date="2026-02-28")) == \
        {"outcome": "valid", "due_date": "2026-02-28"}
    assert evaluate("requalification", dict(grade="A", last_date="2025-08-31", evaluation_date="2026-03-01")) == \
        {"outcome": "expired", "due_date": "2026-02-28"}
    assert evaluate("requalification", dict(grade="C", last_date="2025-03-10", evaluation_date="2025-03-09")) == \
        {"outcome": "invalid_input", "due_date": None}


def test_follow_up():
    assert evaluate("follow_up", {"outcome": "action_excursion"}) == \
        {"actions": ["root_cause_investigation", "batch_impact_assessment", "capa"]}
    assert evaluate("follow_up", {"outcome": "within_limits"}) == {"actions": []}
    assert evaluate("follow_up", {"outcome": "compliant"}) == {"outcome": "invalid_input"}


def test_invalid_input_raises_no_exception():
    for d in ["classification", "qualification", "clean_up", "monitoring_particles", "monitoring_viable",
              "follow_up", "grade_a_series"]:
        assert evaluate(d, {}) == {"outcome": "invalid_input"}
        assert evaluate(d, None) == {"outcome": "invalid_input"}
    assert evaluate("requalification", {"grade": "A", "last_date": "2025-02-30",
                                        "evaluation_date": "2025-03-01"}) == \
        {"outcome": "invalid_input", "due_date": None}


def _lookup(file: str, decision_id: str) -> dict:
    root = et.parse(HERE / file).getroot()
    table = root.find(f"d:decision[@id='{decision_id}']/d:decisionTable", NS)
    out = {}
    for rule in table.findall("d:rule", NS):
        key = tuple(e.find("d:text", NS).text.strip('"') for e in rule.findall("d:inputEntry", NS))
        value = rule.findall("d:outputEntry", NS)[0].find("d:text", NS).text
        out[key] = None if value == "null" else int(value)
    return out


def test_dmn_limits_equal_source():
    """The limit values in the DMN lookup tables are exactly those of source/tables.yaml."""
    tab = yaml.safe_load((HERE.parent / "source" / "tables.yaml").read_text(encoding="utf-8"))
    for file, ident, key in [("a1_cls_01_classification.dmn", "table_1", "table_1"),
                             ("a1_em_01_04_particles.dmn", "table_5", "table_5")]:
        dmn = _lookup(file, ident)
        expected = {(g, s, z): tab[key]["values"][g][f"{s}_{z.replace('.', '_')}"]
                    for g in "ABCD" for s in ("at_rest", "in_operation") for z in ("0.5", "5.0")}
        assert dmn == expected
    for file, ident, key in [("a1_qual_01_qualification.dmn", "table_2", "table_2"),
                             ("a1_em_02_viable.dmn", "table_6", "table_6")]:
        dmn = _lookup(file, ident)
        # Column keys look like 'settle_plate_cfu_4h': the method is the part before '_cfu'.
        expected = {(g, k.split("_cfu")[0]): v for g, row in tab[key]["values"].items() for k, v in row.items()}
        assert dmn == expected
    assert _lookup("a1_req_01_requalification.dmn", "requalification_interval") == \
        {(g,): n for g, n in tab["intervals"]["requalification"]["max_interval_months"].items()}


def test_all_dmn_files_load():
    import pyDMNrules
    for file in sorted({f for f, _ in CHAINS.values()}):
        assert pyDMNrules.DMN().useXML((HERE / file).read_text(encoding="utf-8")) == {}


# ====================================================================== provenance (prose next to code)
# Parsed here independently of rules/generate_dmn.py: the register, source/annex1_extract.md and source/tables.yaml.
import re  # noqa: E402

ROOT = HERE.parent
A1_REG = yaml.safe_load((ROOT / "register" / "annex1.yaml").read_text(encoding="utf-8"))
A1_REQ = {r["id"]: r for r in A1_REG["requirements"]}
A1_EXECUTABLE = [r["id"] for r in A1_REG["requirements"] if r.get("executable")]
A1_TABLES = yaml.safe_load((ROOT / "source" / "tables.yaml").read_text(encoding="utf-8"))
A1_FILES = sorted(p.name for p in HERE.glob("a1_*.dmn"))
RID = r"A1-[A-Z]+-\d{2}"


def _a1_extract():
    out = {}
    for line in (ROOT / "source" / "annex1_extract.md").read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("| ") and len(cells) == 6 and cells[0] not in ("Paragraph", "Src") \
                and not set(cells[0]) <= set("-"):
            out[cells[0]] = (cells[1], cells[3], cells[5])   # content, strength, verification
    return out


A1_EXTRACT = _a1_extract()


def _a1_expected(rid):
    """(paragraph ids, note fragments, data fragment) the prose of rid must show, from register + tables.yaml."""
    paras, notes = [], []
    for item in (t.strip() for t in A1_REQ[rid]["source"]["paragraph"].split(",")):
        m = re.fullmatch(r"table (\d+) (?:footnote \(([a-z])\)|note (\d+))", item)
        if m:
            key = f"table_{m.group(1)}"
            fkey = m.group(2) or f"note_{m.group(3)}"
            parent = A1_TABLES[key]["paragraph"]
            paras.append(parent)
            notes.append(f'{item} = {key}.footnotes.{fkey}, part of {parent}: "{A1_TABLES[key]["footnotes"][fkey]}"')
        else:
            paras.append(item)
    data = None
    if A1_REQ[rid]["source"].get("table"):
        key = A1_REQ[rid]["source"]["table"]
        node = A1_TABLES
        for part in key.split("."):
            node = node[part]
        title = f' "{node["title"]}"' if "title" in node else ""
        data = f"source/tables.yaml {key}{title} (paragraph {node['paragraph']})"
    return list(dict.fromkeys(paras)), notes, data


def _check_a1_provenance(text, where):
    m = re.search(r"Requirements: (.*?)\. Source: (.*?)\. (?:Table notes|Data|Gate decisions)", text)
    assert m, ("no provenance", where)
    rids = re.findall(RID, m.group(1))
    assert rids and set(rids) <= set(A1_EXECUTABLE), where
    shown = [item.split(" [")[0] for item in m.group(2).split(" | ")]
    expected = list(dict.fromkeys(p for rid in rids for p in _a1_expected(rid)[0]))
    assert shown == expected, (where, shown, expected)
    for rid in rids:
        assert f"{rid} (type {A1_REQ[rid]['type']})" in m.group(1), (where, rid)
        paras, notes, data = _a1_expected(rid)
        for p in paras:
            content, strength, verification = A1_EXTRACT[p]
            assert strength and verification.startswith("verified against "), (rid, p)
            assert f'{p} [{strength}] [{verification}]: "{content}"' in text, (where, rid, p)
        for note in notes:
            assert note in text.split("Table notes (summaries in source/tables.yaml): ")[1], (where, note)
        if data:
            assert data in text.split("Data: ")[1], (where, data)
        basis = text.split("Basis: ")[1]
        own = basis.split(f"{rid}: ")[1].split(" | A1-")[0]
        r = A1_REQ[rid]
        if r.get("open_norm"):
            assert f"interpretation (register open_norm): \"{' '.join(r['open_norm'].split())}\"" in own, where
        if r["type"] == "open_norm_parameterised":
            assert "interpretation: open norm made concrete by a company parameter" in own, where
        if not (r.get("open_norm") or r.get("uses_limit_of") or r["type"] == "open_norm_parameterised"):
            assert own.startswith("regulation text as written"), where
    # register/annex1.yaml records no gate decisions or interpretation ids; extend the generator when it does.
    assert "Gate decisions: none." in text and "Interpretations: none." in text, where


def _a1_decisions(file):
    root = et.parse(HERE / file).getroot()
    for d in root.findall("d:decision", NS):
        notes = [r.find("d:description", NS) for r in d.findall("d:decisionTable/d:rule", NS)]
        yield d.get("name"), d.find("d:description", NS).text, [n.text if n is not None else "" for n in notes]


def test_dmn_files_equal_generator_output():
    """The committed .dmn files are byte-identical to what the generator makes (logic and prose)."""
    import generate_dmn as gen
    assert A1_FILES == sorted(gen.FILES)
    for name in gen.FILES:
        assert (HERE / name).read_text(encoding="utf-8") == gen.build(name), name


def test_register_paragraphs_are_in_the_extract():
    assert not any(k in r for r in A1_REQ.values() for k in ("gate_decisions", "interpretation"))
    for rid in A1_EXECUTABLE:
        for p in _a1_expected(rid)[0]:
            assert p in A1_EXTRACT, (rid, p)


def test_every_a1_decision_and_rule_carries_its_prose():
    covered = set()
    for file in A1_FILES:
        root = et.parse(HERE / file).getroot()
        _check_a1_provenance(root.find("d:description", NS).text, file)
        for name, desc, notes in _a1_decisions(file):
            _check_a1_provenance(desc, (file, name))
            covered |= set(re.findall(RID, desc.split("Source:")[0]))
            m = re.search(rf"\(({RID})\)$", name)
            if m:   # a table named after its requirement carries that requirement's provenance
                assert m.group(1) in desc.split("Source:")[0], name
            assert notes, (file, name)
            for k, note in enumerate(notes):
                assert note and " || " in note, (file, name, k)
                _check_a1_provenance(note.split(" || ", 1)[1], (file, name, k))
    assert covered == set(A1_EXECUTABLE)


def test_a1_provenance_check_catches_a_missing_paragraph():
    """Mutation of the provenance test: dropping or changing one paragraph's text, strength or a note must fail."""
    name, desc, _ = next(n for n in _a1_decisions("a1_em_03_follow_up.dmn"))
    content = A1_EXTRACT["9.13"][0]
    _check_a1_provenance(desc, name)
    for mutated in (desc.replace(content, "x"), desc.replace("9.13 [should]", "9.13 [may]"),
                    desc.replace(A1_TABLES["table_6"]["footnotes"]["c"], "x"),
                    desc.replace(' | 9.15 [', ' | 9.16 [')):
        with pytest.raises(AssertionError):
            _check_a1_provenance(mutated, name)
