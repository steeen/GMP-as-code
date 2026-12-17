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
