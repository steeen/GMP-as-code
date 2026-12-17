# Reference implementation (Python)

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

## Running

Requires Python 3.9+ and PyYAML (and pytest for the tests).

```bash
cd reference
python -m pytest -q test_annex1.py
```

## Interpretations

- Integers must be real `int` values: `bool`, `float` (including `1.0`) and strings are invalid.
  Only `minutes` in `clean_up` may be a non-integer number (register: "number >= 0").
- An optional field with value `None` counts as not given. Unknown extra fields are ignored.
- Dates must be exactly `YYYY-MM-DD`.
- The kind of empty cell ('not specified' or 'not predetermined') is derived from the text of
  the note, not from the footnote letter (which differs between table 1 and table 5).
- Where a rule says "stop" (A1-EM-01 step 3, A1-EM-02 step 3), later parameter checks are
  skipped; the type validation of step 1 always runs first.
