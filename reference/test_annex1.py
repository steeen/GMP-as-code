"""Own tests for the reference implementation, written from register/annex1.yaml."""

import pytest

from annex1 import evaluate

INV = {"outcome": "invalid_input"}


def o(decision, **inputs):
    return evaluate(decision, inputs)["outcome"]


# ---------------- A1-CLS-01 ----------------
class TestClassification:
    def test_equal_to_limit_is_compliant(self):
        assert o("classification", grade="A", state="at_rest", size="0.5", concentration=3520) == "compliant"

    def test_above_limit(self):
        assert o("classification", grade="A", state="at_rest", size="0.5", concentration=3521) == "non_compliant"

    def test_c_in_operation_5um(self):
        assert o("classification", grade="C", state="in_operation", size="5.0", concentration=29300) == "compliant"
        assert o("classification", grade="C", state="in_operation", size="5.0", concentration=29301) == "non_compliant"

    @pytest.mark.parametrize("grade,state", [("A", "at_rest"), ("A", "in_operation"), ("B", "at_rest")])
    def test_not_specified(self, grade, state):
        assert o("classification", grade=grade, state=state, size="5.0", concentration=10**9) == "no_limit_ccs"
        assert o("classification", grade=grade, state=state, size="5.0", concentration=5,
                 company_limit=1) == "no_limit_ccs"

    @pytest.mark.parametrize("size", ["0.5", "5.0"])
    def test_not_predetermined(self, size):
        base = dict(grade="D", state="in_operation", size=size)
        assert o("classification", concentration=1, **base) == "limit_not_set"
        assert o("classification", concentration=1, company_limit=None, **base) == "limit_not_set"
        assert o("classification", concentration=100, company_limit=100, **base) == "compliant"
        assert o("classification", concentration=101, company_limit=100, **base) == "non_compliant"

    def test_company_limit_ignored_when_table_has_value(self):
        assert o("classification", grade="B", state="in_operation", size="0.5", concentration=352000,
                 company_limit=1) == "compliant"

    @pytest.mark.parametrize("inputs", [
        dict(grade="E", state="at_rest", size="0.5", concentration=1),
        dict(grade="a", state="at_rest", size="0.5", concentration=1),
        dict(grade="A", state="at rest", size="0.5", concentration=1),
        dict(grade="A", state="at_rest", size="0,5", concentration=1),
        dict(grade="A", state="at_rest", size=0.5, concentration=1),
        dict(grade="A", state="at_rest", size="0.5", concentration=-1),
        dict(grade="A", state="at_rest", size="0.5", concentration=1.5),
        dict(grade="A", state="at_rest", size="0.5", concentration=True),
        dict(grade="A", state="at_rest", size="0.5", concentration="10"),
        dict(grade="A", state="at_rest", size="0.5"),
        dict(grade="A", state="at_rest", size="0.5", concentration=None),
        dict(grade="A", state="at_rest", size="0.5", concentration=1, company_limit=0),
        dict(grade="D", state="in_operation", size="0.5", concentration=1, company_limit=-5),
        dict(grade="A", state="at_rest", size="0.5", concentration=1, company_limit=True),
    ])
    def test_invalid(self, inputs):
        assert evaluate("classification", inputs) == INV


# ---------------- A1-QUAL-01 ----------------
class TestQualification:
    def test_no_growth_grade_a(self):
        assert o("qualification", grade="A", method="air", cfu=0) == "compliant"
        assert o("qualification", grade="A", method="contact_plate", cfu=1) == "non_compliant"

    def test_boundaries(self):
        assert o("qualification", grade="C", method="contact_plate", cfu=25) == "compliant"
        assert o("qualification", grade="C", method="contact_plate", cfu=26) == "non_compliant"
        assert o("qualification", grade="D", method="settle_plate", cfu=100) == "compliant"

    @pytest.mark.parametrize("inputs", [
        dict(grade="B", method="glove_print", cfu=0),
        dict(grade="B", method="air", cfu=-1),
        dict(grade="B", method="air", cfu=False),
        dict(grade="X", method="air", cfu=0),
        dict(grade="B", method="air"),
    ])
    def test_invalid(self, inputs):
        assert evaluate("qualification", inputs) == INV


# ---------------- A1-REQ-01 ----------------
class TestRequalification:
    def test_grade_a_six_months(self):
        r = evaluate("requalification", dict(grade="A", last_date="2026-01-15", evaluation_date="2026-07-15"))
        assert r == {"outcome": "valid", "due_date": "2026-07-15"}
        r = evaluate("requalification", dict(grade="A", last_date="2026-01-15", evaluation_date="2026-07-16"))
        assert r == {"outcome": "expired", "due_date": "2026-07-15"}

    def test_grade_c_twelve_months(self):
        r = evaluate("requalification", dict(grade="C", last_date="2025-03-01", evaluation_date="2026-03-01"))
        assert r == {"outcome": "valid", "due_date": "2026-03-01"}

    def test_end_of_month(self):
        r = evaluate("requalification", dict(grade="B", last_date="2025-08-31", evaluation_date="2025-09-01"))
        assert r["due_date"] == "2026-02-28"
        r = evaluate("requalification", dict(grade="B", last_date="2027-08-31", evaluation_date="2027-09-01"))
        assert r["due_date"] == "2028-02-29"
        r = evaluate("requalification", dict(grade="D", last_date="2024-02-29", evaluation_date="2024-03-01"))
        assert r["due_date"] == "2025-02-28"

    def test_same_day(self):
        r = evaluate("requalification", dict(grade="A", last_date="2026-01-01", evaluation_date="2026-01-01"))
        assert r["outcome"] == "valid"

    @pytest.mark.parametrize("inputs", [
        dict(grade="A", last_date="2026-02-01", evaluation_date="2026-01-31"),
        dict(grade="A", last_date="2026-02-30", evaluation_date="2026-03-01"),
        dict(grade="A", last_date="01-02-2026", evaluation_date="2026-03-01"),
        dict(grade="A", last_date="20260201", evaluation_date="2026-03-01"),
        dict(grade="A", last_date="2026-02-01"),
        dict(grade="Z", last_date="2026-02-01", evaluation_date="2026-03-01"),
        dict(grade="A", last_date=20260201, evaluation_date="2026-03-01"),
    ])
    def test_invalid(self, inputs):
        assert evaluate("requalification", inputs) == {"outcome": "invalid_input", "due_date": None}


# ---------------- A1-CU-01 ----------------
class TestCleanUp:
    @pytest.mark.parametrize("m,expected", [(0, "within_guidance"), (19, "within_guidance"),
                                            (19.9, "within_guidance"), (20, "above_guidance"),
                                            (45, "above_guidance")])
    def test_boundary(self, m, expected):
        assert o("clean_up", minutes=m) == expected

    @pytest.mark.parametrize("m", [-1, True, "10", None, float("nan")])
    def test_invalid(self, m):
        assert evaluate("clean_up", {"minutes": m}) == INV


# ---------------- A1-EM-01 ----------------
class TestMonitoringParticles:
    def test_table_limit(self):
        b = dict(grade="A", state="in_operation", size="5.0")
        assert o("monitoring_particles", concentration=29, **b) == "within_limits"
        assert o("monitoring_particles", concentration=30, **b) == "action_excursion"

    def test_alert(self):
        b = dict(grade="B", state="in_operation", size="0.5", alert_level=100000)
        assert o("monitoring_particles", concentration=100000, **b) == "within_limits"
        assert o("monitoring_particles", concentration=100001, **b) == "alert_excursion"
        assert o("monitoring_particles", concentration=352001, **b) == "action_excursion"

    def test_stricter_limit(self):
        b = dict(grade="C", state="at_rest", size="5.0", stricter_action_limit=1000)
        assert o("monitoring_particles", concentration=1000, **b) == "within_limits"
        assert o("monitoring_particles", concentration=1001, **b) == "action_excursion"
        assert o("monitoring_particles", concentration=1, grade="C", state="at_rest", size="5.0",
                 stricter_action_limit=2930) == "within_limits"

    def test_looser_limit_invalid(self):
        assert o("monitoring_particles", grade="C", state="at_rest", size="5.0", concentration=1,
                 stricter_action_limit=2931) == "invalid_input"

    def test_alert_above_action_invalid(self):
        assert o("monitoring_particles", grade="A", state="at_rest", size="5.0", concentration=1,
                 alert_level=30) == "invalid_input"
        assert o("monitoring_particles", grade="C", state="at_rest", size="5.0", concentration=1,
                 stricter_action_limit=100, alert_level=101) == "invalid_input"
        assert o("monitoring_particles", grade="C", state="at_rest", size="5.0", concentration=1,
                 stricter_action_limit=100, alert_level=100) == "within_limits"

    def test_grade_d_in_operation(self):
        b = dict(grade="D", state="in_operation", size="0.5")
        assert o("monitoring_particles", concentration=1, **b) == "limit_not_set"
        # The stop in step 3 takes precedence over the alert check in step 4.
        assert o("monitoring_particles", concentration=1, alert_level=10**9, **b) == "limit_not_set"
        assert o("monitoring_particles", concentration=500, stricter_action_limit=500, **b) == "within_limits"
        assert o("monitoring_particles", concentration=501, stricter_action_limit=500, **b) == "action_excursion"
        assert o("monitoring_particles", concentration=401, stricter_action_limit=500, alert_level=400,
                 **b) == "alert_excursion"

    def test_action_limit_zero(self):
        assert o("monitoring_particles", grade="A", state="at_rest", size="5.0", concentration=1,
                 stricter_action_limit=0) == "action_excursion"

    @pytest.mark.parametrize("extra", [dict(concentration=-1), dict(concentration=1, alert_level=-1),
                                       dict(concentration=1, stricter_action_limit=1.0),
                                       dict(concentration=1, alert_level=True)])
    def test_invalid(self, extra):
        assert evaluate("monitoring_particles", dict(grade="B", state="at_rest", size="0.5", **extra)) == INV


# ---------------- A1-EM-02 ----------------
class TestMonitoringViable:
    def test_no_growth(self):
        assert o("monitoring_viable", grade="A", method="glove_print", cfu=0) == "within_limits"
        assert o("monitoring_viable", grade="A", method="settle_plate", cfu=1) == "action_excursion"

    def test_grade_a_parameters_invalid(self):
        assert o("monitoring_viable", grade="A", method="air", cfu=0, alert_level=0) == "invalid_input"
        assert o("monitoring_viable", grade="A", method="air", cfu=0, stricter_action_limit=0) == "invalid_input"

    def test_no_limit_glove_print(self):
        assert o("monitoring_viable", grade="C", method="glove_print", cfu=999) == "no_limit"
        # Step 3 stops before the parameter checks.
        assert o("monitoring_viable", grade="D", method="glove_print", cfu=1, stricter_action_limit=10**6,
                 alert_level=10**7) == "no_limit"

    def test_alert_and_action(self):
        b = dict(grade="B", method="air", alert_level=5)
        assert o("monitoring_viable", cfu=5, **b) == "within_limits"
        assert o("monitoring_viable", cfu=6, **b) == "alert_excursion"
        assert o("monitoring_viable", cfu=10, **b) == "alert_excursion"
        assert o("monitoring_viable", cfu=11, **b) == "action_excursion"

    def test_stricter(self):
        assert o("monitoring_viable", grade="D", method="contact_plate", cfu=31, stricter_action_limit=30) == "action_excursion"
        assert o("monitoring_viable", grade="D", method="contact_plate", cfu=1, stricter_action_limit=51) == "invalid_input"
        assert o("monitoring_viable", grade="D", method="contact_plate", cfu=1, stricter_action_limit=30,
                 alert_level=31) == "invalid_input"

    @pytest.mark.parametrize("inputs", [dict(grade="B", method="swab", cfu=0), dict(grade="B", method="air", cfu=-2),
                                        dict(grade="B", method="air")])
    def test_invalid(self, inputs):
        assert evaluate("monitoring_viable", inputs) == INV


# ---------------- A1-EM-03 ----------------
class TestFollowUp:
    @pytest.mark.parametrize("outcome,actions", [
        ("action_excursion", ["root_cause_investigation", "batch_impact_assessment", "capa"]),
        ("investigate", ["root_cause_investigation"]),
        ("alert_excursion", ["review_and_follow_up"]),
        ("limit_not_set", ["set_limit_by_risk_assessment"]),
        ("within_limits", []), ("no_signal", []), ("no_limit", []),
    ])
    def test_actions(self, outcome, actions):
        assert evaluate("follow_up", {"outcome": outcome}) == {"actions": actions}

    @pytest.mark.parametrize("outcome", ["compliant", "invalid_input", "parameter_missing", "", None, 3])
    def test_invalid(self, outcome):
        assert evaluate("follow_up", {"outcome": outcome}) == INV

    def test_missing(self):
        assert evaluate("follow_up", {}) == INV


# ---------------- A1-EM-04 ----------------
class TestGradeASeries:
    def test_action_excursion_takes_precedence(self):
        assert o("grade_a_series", counts=[0, 30, 0]) == "action_excursion"
        assert o("grade_a_series", counts=[30]) == "action_excursion"  # also without a threshold

    def test_29_is_not_an_action(self):
        assert o("grade_a_series", counts=[29], consecutive_threshold=2) == "no_signal"

    def test_parameter_missing(self):
        assert o("grade_a_series", counts=[1, 1, 1]) == "parameter_missing"
        assert o("grade_a_series", counts=[1, 1], consecutive_threshold=None) == "parameter_missing"

    def test_consecutive(self):
        assert o("grade_a_series", counts=[0, 1, 2, 0], consecutive_threshold=2) == "investigate"
        assert o("grade_a_series", counts=[1, 0, 1, 0, 1], consecutive_threshold=2) == "no_signal"
        assert o("grade_a_series", counts=[1, 1, 0, 1, 1, 1], consecutive_threshold=3) == "investigate"
        assert o("grade_a_series", counts=[1, 1, 0, 1, 1], consecutive_threshold=3) == "no_signal"
        assert o("grade_a_series", counts=[0, 0, 0], consecutive_threshold=2) == "no_signal"

    @pytest.mark.parametrize("inputs", [
        dict(counts=[], consecutive_threshold=2),
        dict(counts=[1, -1], consecutive_threshold=2),
        dict(counts=[1, 1], consecutive_threshold=1),
        dict(counts=[1, 1], consecutive_threshold=True),
        dict(counts=[1, True], consecutive_threshold=2),
        dict(counts=[1, 1.0], consecutive_threshold=2),
        dict(counts="1,1", consecutive_threshold=2),
        dict(counts=[50, -1]),  # validation takes precedence over action_excursion
        dict(counts=[50], consecutive_threshold=0),
        dict(consecutive_threshold=2),
    ])
    def test_invalid(self, inputs):
        assert evaluate("grade_a_series", inputs) == INV


# ---------------- General ----------------
def test_unknown_decision():
    assert evaluate("does_not_exist", {}) == INV
    assert evaluate(None, {}) == INV


def test_inputs_not_a_dict():
    assert evaluate("classification", None) == INV
    assert evaluate("requalification", []) == {"outcome": "invalid_input", "due_date": None}


def test_limits_from_yaml():
    import annex1
    assert annex1.TABLES["table_5"]["values"]["A"]["in_operation_5_0"] == 29


# ---------------- Prose next to the code: generated docstrings ----------------
import ast  # noqa: E402

import annex1  # noqa: E402
import gen_annex1_docs  # noqa: E402

A1_REGISTER = gen_annex1_docs.load_register()
A1_EXTRACT = gen_annex1_docs.load_extract()
A1_TABLES = gen_annex1_docs.load_tables()
A1_EXECUTABLE = {r["id"]: r for r in gen_annex1_docs.executable(A1_REGISTER)}
A1_SOURCE = gen_annex1_docs.MODULE_PATH.read_text(encoding="utf-8")
A1_RULE_FUNCTIONS = gen_annex1_docs.rule_function_requirements(A1_SOURCE, A1_REGISTER)

# Functions that implement no requirement of their own: they carry no requirement docstring.
A1_HELPERS = {
    "_load_tables", "_is_int", "_required", "_optional", "_int_min", "_choice", "_date", "_cell",
    "_empty_cell_kind", "_compare", "_add_months", "_monitoring_outcome", "evaluate",
}


def _function_qualnames(source: str) -> dict:
    """Qualified name -> docstring of every function in the source (module level, methods, nested)."""
    out = {}

    def visit(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out[prefix + child.name] = ast.get_docstring(child, clean=False)
                visit(child, prefix + child.name + ".<locals>.")
            elif isinstance(child, ast.ClassDef):
                visit(child, prefix + child.name + ".")
            else:
                visit(child, prefix)

    visit(ast.parse(source), "")
    return out


def _rule_function_of(rid):
    names = [fn for fn, reqs in A1_RULE_FUNCTIONS.items() if rid in [r["id"] for r in reqs]]
    assert len(names) == 1, (rid, names)
    return names[0]


def _norm(text):
    return " ".join(str(text).split())


def test_docstrings_are_generated_and_current():
    """Fails when a rule docstring is missing or differs from the output of gen_annex1_docs.py."""
    assert gen_annex1_docs.render(A1_SOURCE, A1_REGISTER, A1_EXTRACT, A1_TABLES) == A1_SOURCE, \
        "run: python reference/gen_annex1_docs.py"


def test_every_function_is_a_rule_function_or_a_listed_helper():
    names = set(_function_qualnames(A1_SOURCE))
    assert not (set(A1_RULE_FUNCTIONS) & A1_HELPERS)
    assert names == set(A1_RULE_FUNCTIONS) | A1_HELPERS


def test_every_executable_requirement_has_exactly_one_rule_function():
    served = [r["id"] for reqs in A1_RULE_FUNCTIONS.values() for r in reqs]
    assert sorted(served) == sorted(A1_EXECUTABLE)


def test_rule_functions_have_a_requirement_docstring():
    docs = _function_qualnames(A1_SOURCE)
    for fn, reqs in A1_RULE_FUNCTIONS.items():
        doc = docs[fn]
        assert doc, (fn, "no docstring")
        assert doc.startswith(reqs[0]["id"] + ":"), fn
        for r in reqs:
            assert f"{r['id']}: {r['title']}" in doc, (fn, r["id"])


def test_helpers_have_no_requirement_docstring():
    docs = _function_qualnames(A1_SOURCE)
    for fn in A1_HELPERS:
        assert not gen_annex1_docs.REQ_ID_RE.match(docs[fn] or ""), fn


@pytest.mark.parametrize("rid", sorted(A1_EXECUTABLE))
def test_docstring_carries_prose(rid):
    req = A1_EXECUTABLE[rid]
    doc = _norm(getattr(annex1, _rule_function_of(rid)).__doc__)
    assert f"{rid}: {_norm(req['title'])}" in doc
    for pid in gen_annex1_docs.paragraph_ids(req):
        content, strength, verification = A1_EXTRACT[pid]
        assert _norm(content) in doc, (rid, pid, "extract text")
        assert f"{pid} [strength: {strength}; {verification}]" in doc, (rid, pid, "strength and verification")
    for ref, table, key in gen_annex1_docs.table_note_refs(req, A1_TABLES):
        assert _norm(A1_TABLES[table]["footnotes"][key]) in doc, (rid, ref)
    for line in str(req["rule"]).splitlines():
        assert _norm(line) in doc, (rid, "rule line", line)
    if req.get("open_norm"):
        assert f"{rid} [open norm]: {_norm(req['open_norm'])}" in doc


def test_generator_detects_missing_paragraph_text_and_missing_docstring():
    """In-memory mutations: the generator output must differ from a mutated module."""
    content = A1_EXTRACT["4.27"][0]
    wrapped_first = gen_annex1_docs._wrap(content, "")[0]
    mutated = A1_SOURCE.replace(wrapped_first, "", 1)
    assert mutated != A1_SOURCE
    assert gen_annex1_docs.render(mutated, A1_REGISTER, A1_EXTRACT, A1_TABLES) != mutated
    doc = '    """' + _function_qualnames(A1_SOURCE)["classification"] + '"""\n'
    assert doc in A1_SOURCE
    stripped = A1_SOURCE.replace(doc, "", 1)
    assert gen_annex1_docs.render(stripped, A1_REGISTER, A1_EXTRACT, A1_TABLES) == A1_SOURCE
