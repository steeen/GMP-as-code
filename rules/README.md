# rules/ — DMN decision tables

This folder holds the DMN implementation of three registers:

- **Branch 1**: EU GMP Annex 1, `register/annex1.yaml` → `a1_*.dmn`, `dmn_engine.py`, `generate_dmn.py`,
  `test_smoke.py` (described first, below).
- **Branch 2**: EU GMP Annex 11 (2011) and 21 CFR Part 11, `register/annex11_part11.yaml` v0.2.3 →
  `a11_*.dmn`, `annex11_dmn.py`, `generate_annex11_dmn.py`, `test_annex11_smoke.py` (see
  [Branch 2](#branch-2--annex-11--part-11-node-n5) below).
- **Branch 3**: EU GMP Annex 15 (2015), 21 CFR 211.63–211.68 / 211.100(a), FDA process validation (2011) and EMA
  HBEL (2014), `register/annex15.yaml` v0.4.3 → `a15_*.dmn`, `annex15_dmn.py`, `generate_annex15_dmn.py`,
  `test_annex15_smoke.py` (see [Branch 3](#branch-3--annex-15-node-n5) at the end).

Run everything: `cd rules && python3 -m pytest -q` (322 tests: 34 for branch 1, 195 for branch 2, 93 for branch 3).

In all three branches every decision table and rule row carries the regulatory prose of its requirements (paragraph ids,
strength, verification status, extract text, gate decisions, interpretations and basis flags), generated from the
register and the extract and checked by a test that fails when it is missing or out of date. Branch 3 was built this
way; branches 1 and 2 were retrofitted on 2026-12-23 with the logic unchanged (the files are identical once the
`<description>` elements are removed).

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
python3 -m pytest -q test_smoke.py          # smoke tests (34 tests)
python3 -c "from dmn_engine import evaluate; print(evaluate('classification', {'grade':'A','state':'at_rest','size':'0.5','concentration':3520}))"
```

Interface: `evaluate(decision: str, inputs: dict) -> dict`, see the docstring in `dmn_engine.py`.
Output keys: `outcome`; plus `due_date` for `requalification`; `follow_up` returns `actions` (or
`outcome: invalid_input`). Invalid inputs always give `{"outcome": "invalid_input"}` (requalification:
`"due_date": None`) and never an exception. An unknown `decision` does give `ValueError`, and an error of
the DMN engine for valid inputs gives `DMNError`: that is a programming error, which should not be masked
as invalid input.

`test_smoke.py` also checks that the numbers in the DMN lookup tables are exactly equal to
`source/tables.yaml`, that the `.dmn` files are byte-identical to the generator output, and the prose below.

## Prose next to the code (provenance)

Every file, decision table and rule row carries, generated from `register/annex1.yaml`,
`source/annex1_extract.md` and `source/tables.yaml` (never typed): the requirement ids with their register
type, every source paragraph id with its strength (`[should]`, `[must]`, from the extract's Strength column),
its verification status ("verified against source/official/annex1_2022.txt (2026-12-23)") and its extract text;
the table notes the register cites (`table 6 footnote (c)`, `table 5 footnote (a)`, `table 5 note 2`),
resolved through `source/tables.yaml` to their paragraph (9.30, 9.15) and note text; the source table
(`Data: source/tables.yaml table_1 "..." (paragraph 4.27)`); `Gate decisions: none` and
`Interpretations: none` (the Annex 1 register records neither); and per requirement the basis flags:
`interpretation (register open_norm): "..."` and `interpretation: open norm made concrete by a company
parameter (consecutive_threshold)` for A1-EM-04, `uses the limit of A1-EM-01`, or `regulation text as written`.
A rule row reads `<step note> || <provenance>`. An empty lookup cell also shows the footnote text of its letter.
The prose lives only in `<description>` elements; the tables are unchanged by it. `test_smoke.py` parses the
register, the extract and `tables.yaml` itself and fails when any decision or rule row lacks its prose or
shows other paragraphs, text, strength, verification, notes or basis than these give; a mutation test checks
that a dropped paragraph text, a changed strength, a dropped note or a wrong paragraph id is noticed.

## Changing the files

The `.dmn` files are the executable source of truth. They are generated with `python3 rules/generate_dmn.py`
(one command) from `source/tables.yaml` (numbers), the register and the extract (prose) and the table
definitions in that script (this avoids typing errors and adds a DRD layout). After a change to the extract
summaries or the register, rerun that command; `test_dmn_files_equal_generator_output` fails until you do.
The script does not run during evaluation. If you edit a `.dmn` file in the Modeler, make the same change in
the script, or stop running the script.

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
- The Table 2 and Table 6 values for grade A ("no growth", stored as 0) were confirmed on a rendering of the PDF
  pages; all values in `source/tables.yaml` are checked against `source/official/annex1_2022.txt` by
  `checks/check_extracts_official.py`.

# Branch 2 — Annex 11 / Part 11 (node N5)

One of two independent implementations of `register/annex11_part11.yaml` v0.2.3 (the other is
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

## Prose next to the code (provenance)

Every file, decision table and rule row carries, generated from `register/annex11_part11.yaml` and
`source/annex11_part11_extract.md` (never typed): the requirement ids with their severity, every source paragraph
id with its strength, verification status and extract text, the gate decisions (with the chosen option in file
and table descriptions, ids only in rule rows), the interpretation ids (IC-xx) cited by the requirement's rule
or interpretation text, and per requirement the basis flags: `interpretation: reported as recommendation (D2,
S2)` / `mixed severity (D2, S3)`, `interpretation: open norm made concrete by company parameters (...)` or
`company parameters (...)`, `interpretation: shaped by gate decisions ...`, `interpretation text in the
register`, or `regulation text as written`. Tables named `CS-xx-nn ...` carry that requirement; each
applicability table carries the requirements with its applies_if; in `a11_common.dmn` the E3, routing and
outcome tables carry `Register convention (...)`, and each row of "Company parameter ranges" and "Severity per
requirement" carries the requirements that use that parameter or have that severity. The prose is added by
`annotate()` after a model is built, so it only touches `<description>` elements. After a change to the
register or the extract, rerun `python3 rules/generate_annex11_dmn.py` (one command).

## Checks (`test_annex11_smoke.py`, 195 tests)

- every `a11_*.dmn` loads in pyDMNrules 1.4.5; ids unique; DMNDI shape for every decision and input;
- the files are byte-identical to what `generate_annex11_dmn.py` makes from the register and the extract;
- prose: `test_every_decision_and_rule_carries_its_prose` parses the extract itself and fails when a decision
  or rule row lacks its provenance or shows other requirements, paragraphs, text, strength, verification, gate
  decisions, interpretations or basis flags than the register and extract give; a mutation test checks that a
  dropped paragraph text, a changed decision id, a dropped IC id, a changed strength or a dropped flag is noticed;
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

# Branch 3 — Annex 15 (node N5)

One of two independent implementations of `register/annex15.yaml` v0.4.3 (the other is `reference/`). All 27
executable requirements are implemented. Built from the register, `docs/glossary.md`, `source/annex15_extract.md`,
`source/annex15_tables.yaml` and the export schema only.

## Interface

```python
from annex15_dmn import evaluate
evaluate(requirement_id, export, evaluation_date, company_parameters) -> dict
```

- `requirement_id`: `"A15-QS-01"` (the decision name, `"qualification_sequence"`, is accepted too).
- `export`: the validation status export (`conventions.export_model`); `evaluation_date`: ISO string (a
  `datetime.date` is accepted); `company_parameters`: dict or `None`. Keys named `evaluation_date` or
  `company_parameters` inside the export are ignored (`conventions.evaluation_call`).
- Returns `outcome`, `findings_mandatory`, `findings_recommendation` (unique, sorted by code point), plus
  `due_dates` (A15-RQ-01, A15-OV-02: `[{id, due_date}]`), `calculated_limits` (A15-CM-01:
  `[{limit_id, maco_mg, limit_ug_per_cm2}]`) or `evaluated_results` (A15-CM-02:
  `[{result_id, sample_limit, corrected, limit_source}]`); each extra list is empty on the outcomes where the
  register says so. Decimal values are strings (R3).
- Invalid input never raises (`invalid_input`). Unknown or non-executable id → `ValueError`; engine error on
  validated input → `DMNError`.

## Files

| File | Requirements | Tables |
|---|---|---|
| `a15_common.dmn` | all 27 | Company parameter ranges (kind and range, V8) · Company parameter check (E3) · Severity per requirement · Finding routing (S1–S3) · Outcome from findings (S1–S3) |
| `a15_derived.dmn` | users named per table | Qualification level order · Qualification levels of an item (final_level, pv_level) · In GMP use · Implemented · Release date of a stage · Initial cycle stage · Qualified on: level / stage / result · First commercial release: batch |
| `a15_qs_qualification.dmn` | A15-QS-01–06 | per stage / per deviation / per item / per calibration tables, a scope table each |
| `a15_rq_requalification.dmn` | A15-RQ-01 | per item (scope, base) · scope · due date |
| `a15_pv_ov_process_validation.dmn` | A15-PV-01–03, A15-OV-01, A15-OV-02 | per batch / per process / per item of a process, scope, OV-02 due date |
| `a15_cl_cleaning.dmn` | A15-CL-01–06 | per event / per procedure / per result, scope |
| `a15_cm_cleaning_limits.dmn` | A15-CM-01–03 | CM-1 unit conversions · CM-1 rounding · per limit · sampled area (step 1) · applied limit (F3) · sample limit formula (F4/F5) · corrected value basis (F6) · per result (COLLECT of suffixes) · per pair |
| `a15_cc_change_control.dmn` | A15-CC-01–04, A15-CC-08, A15-CC-09 | per change / per impact / per batch or cleaning after change / anchor / concurrent decision |

Table names start with the requirement id (`A15-QS-01 lower level`). Per-element tables return `in_scope` and
`is_finding`; `<id> scope` turns the number in scope into `not_applicable` or `findings`.

## Prose next to the code (provenance)

Every decision table and every rule row carries, generated from the register and the extract (never typed):
the requirement ids, every source paragraph id with its normative strength (`[must]`, `[should]`, `[may]`, ...
from the extract's Strength column), its verification status (for example "verified against
source/official/annex15_2015.txt (2026-12-18)") and its extract text, the gate decisions (with the chosen option in the table description;
D32 shown as OPEN with current behaviour C), the interpretation ids (IC-xx) the requirement cites, and basis
flags: `company method CM-1 (D12)`, `interpretation` (recommendation/mixed severity, parameterised open norm,
gate decisions, register interpretation text) or `regulation text as written`. Shared tables carry the
provenance of every requirement that uses them; the convention tables (E3, routing, outcome) carry
`Register convention (...)`. `test_every_decision_and_rule_carries_its_prose` fails if any decision or rule
lacks a paragraph id, its strength, its extract text or a gate decision of its requirements; a mutation test
checks that this test notices a dropped paragraph, strength or decision.

## What is in DMN and what is in Python (`annex15_dmn.py`)

In DMN: every condition → scope / finding / outcome mapping, in register step order; every not_applicable;
the rule-step invalid_input decisions (A15-CM-02 step 1, due date beyond 9999-12-31); E3; severity and S1–S3;
the derived terms (final/pv level, in_gmp_use, implemented, release_date, initial cycle, qualified_on,
first_commercial_release); the qualification level order; the base date of every interval (IC-06); the
F3 choice of applied limit, the F4/F5 choice, the F6 value basis; the CM-02 finding suffixes; the company
parameter kinds and ranges; the CM-1 unit conversions (10^6 mg/kg, 10^3 µg/mg, 100 %) and rounding rules
(round_down / round_up, 3 significant figures) from `source/annex15_tables.yaml`.

In Python, and only this:
1. **Validation** V1–V6, V8, V10–V17 (types, nulls, decimals as strings, keys, compound keys, references,
   event dates not after `evaluation_date`, order and nullity constraints, contiguous covers, one initial
   cycle, no OQ+PQ initial stage for PQ-with-PV items). Field specs are copied from the register; the smoke
   tests compare them with `export_model`.
2. **Iteration and joins by id** (ids never enter FEEL), counting table answers, the earliest date of a set
   (first commercial release; T in A15-QS-06), the lowest level of `covers` (minimum of table values).
3. **Date arithmetic**: base + N calendar days (`None` beyond 9999-12-31).
4. **Exact arithmetic (open item O3)**: F1, F2, F4–F7, R2 and R5 with `fractions.Fraction` (R1). pyDMNrules
   evaluates FEEL numbers as floats, which is not exact enough for the 10^-21…10^37 range of these values.
   Only comparison results (`less` / `equal` / `greater`) and exactly rounded values cross into the tables.
   Every decimal comparison (including A15-CL-06 recovery and the CM-02 sampled area) is done this way.
5. **Exact integers**: two unbounded export integers (hold times, campaign length) are passed as their rank when
   either exceeds 2^53; an export integer compared with a parameter (≤ 100) is capped at 2^53.
6. Sorting, de-duplication, R3 decimal strings.

## Checks (`test_annex15_smoke.py`, 93 tests)

- every `a15_*.dmn` loads in pyDMNrules 1.4.5; byte-identical to the generator output; ids unique; DMNDI complete;
- engine inputs (the register strings), parameters, extra outputs, field specs, vocabularies, keys, references,
  parameter ranges, severity, level order and CM-1 constants equal the register / source tables;
- every number in a table is a register or source value or the count test `0`; every string is a register
  value, a CM-1 formula/field name or a technical token;
- provenance of every decision and rule (above);
- behaviour: a compliant baseline for all 27 and, per requirement, findings, boundaries (same day, equality,
  D30 release-day boundary), not_applicable, invalid_input, parameter_missing, the exact-arithmetic and double
  rounding examples of R2/D14, and "invalid input never raises".

## Choices where the register leaves room (flagged, not silently resolved)

- **Mapping parameter with a null value for a key**: decided by D33 (V8, register v0.4.2): a needed key with
  null counts as lacking (`parameter_missing`), an unneeded key with null is ignored; a non-null unneeded key is
  still validated by type. Implemented as such and covered by a smoke test.
- **`company_parameters` not a dict**: `invalid_input` for requirements with parameters, at their E3 step;
  ignored by the others (as branch 2).
- **V12/V13 are validation (glue)**, not DMN rows; rule-step invalid_input conditions are in DMN.
- **A15-QS-01 "each stage gives at most one finding"**: a stage missing two lower levels gives one finding; a
  missing IQ in the initial cycle makes both OQ and PQ stages findings (each lacks level iq).
- **A15-QS-03**: the finding uses `deviations[].object_id` as item_id.
- **A15-QS-06**: pairs use the set of `instrument_ids` (duplicates ignored, V5).
- **A15-CC-03 / CC-04 / CC-08 joins**: an impact is paired with batches/events by id; the object_type
  condition is decided in DMN, so an impact of another type with an equal id string is never in scope.
- **D32 open**: no order of `conditional_release_date` relative to the stage's own dates is checked (current C).
- **datetime.date accepted** as a date; `datetime.datetime` is not.

## Regenerating

`python3 rules/generate_annex15_dmn.py` rewrites the `a15_*.dmn` files from the register, the extract and the
source tables. Editing a `.dmn` by hand makes `test_dmn_files_equal_generator_output` fail on purpose.
