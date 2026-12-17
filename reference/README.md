# Reference implementation (Python)

Independent Python implementations of the register, one module per branch:

| Module | Branch | Specification | Tests |
|---|---|---|---|
| `annex1.py` | 1: EU GMP Annex 1 (2022) | `register/annex1.yaml`, `source/tables.yaml` | `test_annex1.py` |
| `annex11.py` | 2: EU GMP Annex 11 (2011) and 21 CFR Part 11 | `register/annex11_part11.yaml` (v0.2.3) | `test_annex11.py` |

Both are written without seeing the DMN rules (`rules/`) or the test cases (`tests/`).

## Branch 1: Annex 1

An independent implementation of branch 1 of EU GMP Annex 1 (2022): classification and
environmental monitoring. It serves as a cross-check for the DMN implementation and is
written solely from:

- `register/annex1.yaml`: the requirements and their rules;
- `source/tables.yaml`: the limit values (read at load time, not hard-coded).

## Usage

```python
from annex1 import evaluate

evaluate("classification", {"grade": "A", "state": "at_rest", "size": "0.5", "concentration": 3520})
# {'outcome': 'compliant'}
evaluate("requalification", {"grade": "B", "last_date": "2025-08-31", "evaluation_date": "2026-01-10"})
# {'outcome': 'valid', 'due_date': '2026-02-28'}
evaluate("follow_up", {"outcome": "action_excursion"})
# {'actions': ['root_cause_investigation', 'batch_impact_assessment', 'capa']}
```

Decisions: `classification` (A1-CLS-01), `qualification` (A1-QUAL-01), `requalification`
(A1-REQ-01), `clean_up` (A1-CU-01), `monitoring_particles` (A1-EM-01), `monitoring_viable`
(A1-EM-02), `follow_up` (A1-EM-03), `grade_a_series` (A1-EM-04).

Invalid input never raises an exception; it returns `{"outcome": "invalid_input"}`
(for `requalification` with `"due_date": None`).

### Running

```bash
cd reference
python -m pytest -q test_annex1.py
```

### Interpretations

- Integers must be real `int` values: `bool`, `float` (including `1.0`) and strings are invalid.
  Only `minutes` in `clean_up` may be a non-integer number (register: "number >= 0").
- An optional field with value `None` counts as not given. Unknown extra fields are ignored.
- Dates must be exactly `YYYY-MM-DD`.
- The kind of empty cell ('not specified' or 'not predetermined') is derived from the text of
  the note, not from the footnote letter (which differs between table 1 and table 5).
- Where a rule says "stop" (A1-EM-01 step 3, A1-EM-02 step 3), later parameter checks are
  skipped; the type validation of step 1 always runs first.

## Branch 2: Annex 11 and Part 11

`annex11.py` implements the 48 executable requirements of `register/annex11_part11.yaml` against a
configuration export. Vocabularies, enum values and the ranges of the company parameters are read from
the register at load time; company limits come only from the caller and have no default.

```python
from annex11 import evaluate

evaluate("CS-PW-03", export, "2026-12-17", {"min_password_length": 8})
# {'outcome': 'compliant', 'findings_mandatory': [], 'findings_recommendation': []}
evaluate("CS-PR-01", export, "2026-12-17", {"periodic_review_interval_days": 730})
# {'outcome': 'compliant', 'findings_mandatory': [], 'findings_recommendation': [], 'due_date': '2027-06-01'}
```

- Signature: `evaluate(requirement_id, export, evaluation_date, company_parameters)`. `requirement_id` is a
  `CS-*` id; the decision name (for example `password_length`) is accepted as well.
- Output: always `outcome`, `findings_mandatory` and `findings_recommendation` (sorted, unique); the interval
  requirements CS-AT-09, CS-BK-02, CS-PR-01 and CS-PW-10 also return `due_date` (null unless compliant or
  non_compliant). CS-PW-02 has no `due_date`.
- Each rule function follows the numbered steps of its requirement, including the position of E1, E2, E3
  and any step inserted between them. Its docstring starts with the requirement id.
- Never raises: an unknown or non-executable requirement id, a non-object export or any invalid input
  returns `invalid_input`.

### Running

```bash
cd reference
python -m pytest -q test_annex11.py
```

`test_annex11.py` also checks the transcription against the register: the set of executable ids,
decision names, severity, listed inputs and named list fields, parameters, applies_if and the interval form.

### Interpretations (literal readings where the register leaves room)

- A section of the export that is missing or null makes its fields null (V3). A section that is present but
  not an object (for example a string) is `invalid_input`.
- A company parameter key that is present with value null is treated as absent: `parameter_missing`
  (V8 as of register v0.2.3, Steven's decision of 2026-12-17). `company_parameters` null counts as empty; any
  other non-mapping is `invalid_input` (only for requirements with parameters).
- A non-object export gives `invalid_input` before any applies_if condition is evaluated.
- V6 uniqueness is checked once per listed list, only when its key field is named; V7 runs at the end of E2.
