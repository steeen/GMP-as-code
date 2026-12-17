# rules/ — EU GMP Annex 1 (branch 1) as DMN decision tables (node N4)

One of two independent implementations of `register/annex1.yaml`. All limit values and all decision
logic that leads to an outcome are in DMN 1.3 decision tables that a QA reviewer can read in Camunda
Modeler or on demo.bpmn.io. Python only does input validation and a few calculations that do not fit
well in a decision table.

All identifiers (decisions, input fields, values, outcomes, actions) follow `docs/glossary.md`.

## Which file implements which requirement

| File | Requirement (register id) | `decision` | Decision tables (execution order) |
|---|---|---|---|
| `a1_cls_01_classification.dmn` | A1-CLS-01 | `classification` | Table 1 - classification limit (UNIQUE) → Classification (FIRST) |
| `a1_qual_01_qualification.dmn` | A1-QUAL-01 | `qualification` | Table 2 - qualification limit (UNIQUE) → Qualification (FIRST) |
| `a1_req_01_requalification.dmn` | A1-REQ-01 | `requalification` | Maximum requalification interval (UNIQUE) → [Python: + N months] → Requalification status (FIRST) |
| `a1_cu_01_clean_up.dmn` | A1-CU-01 | `clean_up` | Clean-up guidance value → Clean-up (FIRST) |
| `a1_em_01_04_particles.dmn` | A1-EM-01 | `monitoring_particles` | Table 5 - monitoring limit (UNIQUE) → Effective action limit particles (FIRST) → Monitoring of total particles (FIRST) |
| `a1_em_01_04_particles.dmn` | A1-EM-04 | `grade_a_series` | Series parameters → Table 5 - monitoring limit → Series of low counts grade A (FIRST) |
| `a1_em_02_viable.dmn` | A1-EM-02 | `monitoring_viable` | Table 6 - viable action limit (UNIQUE) → Effective action limit viable (FIRST) → Monitoring viable (FIRST) |
| `a1_em_03_follow_up.dmn` | A1-EM-03 | `follow_up` | Follow-up (FIRST, last rule `-` = any other value) |

A1-EM-05, A1-EM-06 and A1-EM-07 are `executable: false` in the register and have no DMN.

Why it is built this way:
- **Lookup tables (UNIQUE)** are one-to-one copies of the Annex 1 tables. Each cell is one rule, with
  an annotation (source, unit, or why the cell is empty). An empty cell gives `table_limit = null` and a
  `cell_status` (`not_specified_a`, `not_predetermined_b`, `not_predetermined_a`, `no_limit_in_table`),
  so 'not specified' and 'not predetermined' can lead to different outcomes.
- **Logic tables (FIRST)** follow the numbered steps of the register, from top to bottom. The
  annotation of each rule names the step. A cell such as `<= table_limit` compares with the output of
  the lookup table, so a value equal to the limit is compliant. `null` / `not(null)` test whether an
  optional field is missing or given.
- A1-EM-01 and A1-EM-04 share one Table 5, so the action limit 29 (grade A, 5 µm, in operation) is
  stored in one place only. The table "Series parameters" records in DMN which cell A1-EM-04 uses.
- The clean-up guidance value (20 min) and the requalification intervals (6/12 months) are also in
  separate DMN tables, not as loose numbers in the logic.

## What is in DMN and what is in Python (`dmn_engine.py`)

In DMN: all limit values (Tables 1, 2, 5, 6 and the intervals) and all decision logic: comparison with
the limit, the choice of the effective action limit, 'company limit looser than the table' →
`invalid_input`, `alert_level` > action limit → `invalid_input`, grade A + alert level or stricter limit
for viable monitoring → `invalid_input`, `evaluation_date` before `last_date` → `invalid_input`, an empty
due date for invalid inputs, the series threshold, the follow-up actions in fixed order and 'any other
value → `invalid_input`'.

In Python, and only this:
1. **Input validation against the input domains of the register** (→ `invalid_input`): required
   fields present; grade/state/size/method from the allowed list (for `qualification` without
   `glove_print`, as the register says); integers ≥ 0; `company_limit` > 0; `consecutive_threshold`
   ≥ 2; `counts` a non-empty list; dates as valid ISO dates `YYYY-MM-DD`; `minutes` a finite number ≥ 0.
2. **last_date + N calendar months** (last day of the month if the day does not exist). N comes from
   the DMN table "Maximum requalification interval". This is why there are two DMN calls.
3. **max_count and longest_run_above_zero** from the list `counts` (pyDMNrules works with single values
   per column; list functions are not in its S-FEEL).
4. **Orchestration**: `CHAINS` lists, per decision, which file and which tables run in which order.
   pyDMNrules' `decideTables` does not follow the `informationRequirement`s itself; the order in
   `CHAINS` is the same as in the DRD.

Deliberately *not* in DMN, and why:
- **Type and domain validation.** In DMN this would need a catch-all rule per table. Also, the FEEL
  parser of pyDMNrules crashes on strings containing quotes (a Python exception, not a clean error).
  That is why `follow_up` only passes names made of `[a-z_]` to DMN; anything else is not a known
  outcome anyway and gives `invalid_input`.
- **Date arithmetic.** The assignment puts this in Python. FEEL can express `date + duration("P6M")`,
  but pySFeel has not been tested for rounding to the end of the month.

## How to run

```bash
cd rules
python3 -m pytest -q test_smoke.py          # smoke tests (30 tests)
python3 -c "from dmn_engine import evaluate; print(evaluate('classification', {'grade':'A','state':'at_rest','size':'0.5','concentration':3520}))"
```

Interface: `evaluate(decision: str, inputs: dict) -> dict`, see the docstring in `dmn_engine.py`.
Output keys: `outcome`; plus `due_date` for `requalification`; `follow_up` returns `actions` (or
`outcome: invalid_input`). Invalid inputs always give `{"outcome": "invalid_input"}` (requalification:
`"due_date": None`) and never an exception. An unknown `decision` does give `ValueError`, and an error of
the DMN engine for valid inputs gives `DMNError`: that is a programming error, which should not be masked
as invalid input.

`test_smoke.py` also checks that the numbers in the DMN lookup tables are exactly equal to
`source/tables.yaml`.

## Changing the files

The `.dmn` files are the executable source of truth. They were generated with `generate_dmn.py` from
`source/tables.yaml` (numbers) and the table definitions in that script (this avoids typing errors and
adds a DRD layout). The script does not run during evaluation. If you edit a `.dmn` file in the Modeler,
make the same change in the script, or stop running the script.

## Known limitations

- The files have not been opened in Camunda Modeler or dmn-js here; that was not possible in this
  environment. Checked: well-formed XML, unique ids, DMN 1.3 namespace, DMNDI shapes and edges (with
  `dmnElementRef`), and that pyDMNrules loads every file without errors. Opening them in the Modeler
  remains an open check.
- FEEL dialect: the cells use simple FEEL (`"A"`, `<= table_limit`, `null`, `not(null)`, `-`, list
  literals). This is standard DMN, but it has not been tested with Camunda's engine.
- In `a1_em_01_04_particles.dmn`, "Series parameters" has outputs with the same names as the inputData
  `grade`/`state`/`size`. pyDMNrules uses one glossary per file, so this works. Strict DMN modelling
  would need a separate variable; in the DRD this shows up as two sources for Table 5.
- Strict types: `concentration=1.0` (float) and `minutes="5"` (string) give `invalid_input`. Integers
  must be Python `int` (not `bool`). Dates may be ISO strings or `datetime.date`.
- pyDMNrules computes with floats internally. For the magnitudes used here (≤ 3 520 000) this is exact.
- A due date after the year 9999 cannot be computed and gives `invalid_input`.
- The Table 2 and Table 6 values for grade A are marked 'uncertain' in the source (see
  `source/tables.yaml`). They have been taken over unchanged.
