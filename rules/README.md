# rules/ — DMN decision tables

This folder holds the DMN implementation of two registers:

- **Branch 1**: EU GMP Annex 1, `register/annex1.yaml` → `a1_*.dmn`, `dmn_engine.py`, `generate_dmn.py`,
  `test_smoke.py` (described first, below).
- **Branch 2**: EU GMP Annex 11 (2011) and 21 CFR Part 11, `register/annex11_part11.yaml` v0.2.2 →
  `a11_*.dmn`, `annex11_dmn.py`, `generate_annex11_dmn.py`, `test_annex11_smoke.py` (see
  [Branch 2](#branch-2--annex-11--part-11-node-n5) at the end).

Run everything: `cd rules && python3 -m pytest -q`.

# Branch 1 — EU GMP Annex 1 as DMN decision tables (node N4)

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

# Branch 2 — Annex 11 / Part 11 (node N5)

One of two independent implementations of `register/annex11_part11.yaml` v0.2.2 (the other is
`reference/`). All 48 executable requirements are implemented. Built from the register, `docs/glossary.md`
and the input schema only.

## Interface

```python
from annex11_dmn import evaluate
evaluate(requirement_id, export, evaluation_date, company_parameters) -> dict
```

- `requirement_id`: `"CS-AT-01"` (the decision name, `"audit_trail_enabled"`, is accepted too).
- `export`: the configuration export (`conventions.config_model`); `evaluation_date`: ISO string
  `YYYY-MM-DD` (a `datetime.date` is accepted); `company_parameters`: dict or `None`.
- Returns `outcome`, `findings_mandatory`, `findings_recommendation` (sorted by code point, unique) and,
  for CS-BK-02, CS-AT-09, CS-PR-01 and CS-PW-10 only, `due_date` (ISO string; `None` unless the outcome is
  `compliant` or `non_compliant`). CS-PW-02 has no `due_date` (the register says so).
- Invalid input never raises: it gives `invalid_input` with empty findings. An unknown or non-executable
  requirement id raises `ValueError`; an engine error on validated input raises `DMNError` (a bug, not
  masked as invalid input).

## Files

| File | Requirements | Tables |
|---|---|---|
| `a11_common.dmn` | all 48 | Company parameter ranges (V8) · Company parameter check (E3) · Severity per requirement · Finding routing (S1–S3) · Outcome from findings (S1–S3) |
| `a11_applicability.dmn` | the 21 with `applies_if` | one table per distinct `applies_if` (6), conditions left to right (E1) |
| `a11_va_validation.dmn` | CS-VA-01, CS-VA-02 | one table each |
| `a11_da_bk_rc_data_backup_copies.dmn` | CS-DA-02, CS-BK-01, CS-BK-02, CS-RC-01–03 | per record type + scope (DA-02) · BK-01 · pre-checks + status (BK-02) · one table each (RC) |
| `a11_at_audit_trail.dmn` | CS-AT-01–09 | per record type + scope (AT-01/06/07) · per role (AT-02) · per user (AT-03) · COLLECT (AT-04/05/08) · pre-checks + status (AT-09) |
| `a11_tm_time.dmn` | CS-TM-01–03 | one table each |
| `a11_cc_pr_change_review.dmn` | CS-CC-01, CS-PR-01 | per change · pre-checks + status |
| `a11_ac_access.dmn` | CS-AC-01–06 | COLLECT (AC-01/05/06) · per user (AC-02/03/04) |
| `a11_pw_passwords.dmn` | CS-PW-01–07, CS-PW-10 | per account (PW-01) · pre-checks + status (PW-02, PW-10) · one table each (PW-03–07) |
| `a11_es_signatures.dmn` | CS-ES-01–10 | one table / COLLECT each · per account (ES-06) · per role + system table (ES-10) |
| `a11_br_batch_release.dmn` | CS-BR-01, CS-BR-02 | per user · one table |

Variable names are register paths with `.` replaced by `_` (`security.lockout_threshold` →
`security_lockout_threshold`). Per-element tables use `record_*`, `role_*`, `user_*` facts. Every rule has an
annotation naming the register step it implements.

## How one evaluation runs

1. **E1 (glue + DMN)**: for each `applies_if` input in order, the glue validates it and calls
   `Applicability <scope>`; the table answers `pending`, `not_applicable` (stop) or `applicable`.
2. **E2 (glue)**: validate every other listed input (V1–V7).
3. **E3 (glue validates, DMN decides where it applies)**: V8 gives `parameter_status` = `invalid` / `missing`
   / `valid` (ranges read from the DMN table *Company parameter ranges*). Rules that are plain "E1-E3" use
   *Company parameter check (E3)*; rules with steps before E3 (CS-BK-01, the interval checks, CS-PW-02)
   have `parameter_status` as a column of their own first table, in register order.
4. **Rule steps (DMN)**: the requirement's tables return `status` (`findings` = continue, otherwise the
   outcome itself) and findings. Per-element tables say `is_finding`; the glue adds that element's key.
5. **Severity (DMN)**: *Finding routing* puts each finding in `findings_mandatory` or
   `findings_recommendation`; *Outcome from findings* gives `non_compliant` / `recommendation_not_met` /
   `compliant`.

## What is in DMN and what is in Python (`annex11_dmn.py`)

In DMN: every condition → outcome/finding mapping; every not_applicable, invalid_input (cross-field:
dates after the evaluation date, CS-BK-01 step 1, CS-ES-08/09 step 1, CS-BR-02 step 1, due date beyond
9999-12-31) and parameter_missing decision in its register order; the applies_if conditions; all vocabulary
values the rules use (permission groups, owner-only components, required event/field/display/access-change
sets); all finding paths; company parameter ranges; severity per requirement and S1–S3; the base date of
every interval (IC-06); the CS-ES-07 minimum.

In Python, and only this:
1. **Validation** V1–V8 (types, nulls, vocabulary membership, empty lists, key uniqueness, role references)
   and the E1/E2 order of validation. Field specifications and vocabularies are copied from the register;
   the smoke tests compare them with it.
2. **Preparing per-element facts**: effective permissions (union over a user's roles), distinct person_ids,
   accounts per `user_id_key` (ASCII A–Z → a–z), number of user roles outside the approval record,
   list values outside / missing from `signatures.components`, visible characters of
   `change_control_ref` (characters other than space, tab, CR, LF; free text never goes into FEEL).
3. **Iteration** over lists and collecting the keys of elements the DMN marks as findings; sorting and
   de-duplication of findings.
4. **Date arithmetic**: `base_date + N` calendar days (`None` if beyond 9999-12-31).
5. **Exact integers**: pyDMNrules computes in floats. Export integers above 2^53 compared with a parameter
   are passed as 2^53 (every parameter maximum is far below, so the result is unchanged); in CS-AT-07, where
   two unbounded export integers are compared, both are replaced by their rank among the two when either
   exceeds 2^53.

## Checks (`test_annex11_smoke.py`, 192 tests)

- every `a11_*.dmn` loads in pyDMNrules 1.4.5; ids unique; DMNDI shape for every decision and input;
- the files are byte-identical to what `generate_annex11_dmn.py` makes from the register;
- every number in the tables is a register value (parameter ranges, CS-ES-07 minimum) or a structural
  count test (`0`, `> 0`, `> 1`); every string value is an outcome, vocabulary value, enum value, register
  path, requirement id, parameter name or one of the technical tokens; `status` outputs are outcomes or
  `findings`;
- severity, parameter ranges, required sets, permission groups and applies_if equal the register;
  engine inputs, named fields, parameters, scopes, field types and vocabularies equal the register;
- behaviour: a compliant baseline for all 48, and per requirement the finding, not_applicable,
  invalid_input and parameter_missing paths written from the register text, the interval edge cases
  (due date itself, IC-06 base, 9999-12-31), CS-PW-02 (D6a), E1 order, and "invalid input never raises".

## Regenerating

`python3 rules/generate_annex11_dmn.py` rewrites the `a11_*.dmn` files from the register. It reads limits,
vocabularies, severities, applies_if, required sets and finding paths from the register; vocabulary values
named only in a rule's prose are asserted to be in the vocabulary and in that rule's text. The script does
not run during evaluation. Editing a `.dmn` by hand makes `test_dmn_files_equal_generator_output` fail on
purpose.

## Choices where the register leaves room (flagged, not silently resolved)

- A company parameter present with value `null` is treated as absent (`parameter_missing`).
- `company_parameters` that is not a dict gives `invalid_input` for requirements with parameters and is
  ignored by the others.
- A config section that is present but not an object (`"time": "x"`) gives `invalid_input` when a listed
  input lives in it; a missing or null section makes its fields null.
- `datetime.date` values are accepted as dates (YAML loads unquoted dates that way); `datetime.datetime` is not.
- CS-PW-02 is implemented in register step order: an expiry within `max_password_age_days` is compliant
  before step 4, so it is compliant even when `operational_since > evaluation_date`.
- The glossary's `due_date` row lists three interval requirements; the register (forms.interval, CS-PW-10
  extra_outputs) has four. The register is followed.

## Known limitations

- Not opened in Camunda Modeler / dmn-js here (same as branch 1). FEEL used: literals, comparisons,
  `null`, `not(...)`, `list contains(...)` joined with `and` / `or`, list literals.
- `a11_applicability.dmn` and the per-element tables need the glue to call them in order; pyDMNrules
  `decideTables` does not follow the DRD.
