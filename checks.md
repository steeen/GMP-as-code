# Checks — Branch 1: Annex 1

Last run: 2026-12-17, after the translation to English.

| Node | Requirement | Verdict | Evidence |
|---|---|---|---|
| N1 | Tables complete: every cell is a number or an empty cell with a note | pass | `python checks/check_register.py` → PASS |
| N1 | Internal consistency (0.5 µm equal in tables 1 and 5; table 2 = table 6 for B–D) | pass | same |
| N1 | Values identical to the official PDF | **unresolved** | PDF not reachable from the work environment (`health.ec.europa.eu` blocked in the cloud and on the laptop). The values come from web access to the same PDF |
| N1 | Grade A row of tables 2 and 6 (all cells 'no growth') | **unresolved** | Only 'No growth' is legible in the text layer; to be verified on a rendering of the page |
| N2 | Schema valid, unique ids, known types | pass | `python checks/check_register.py` → PASS (11 requirements, 8 executable) |
| N2 | Every source paragraph is in the source extract | pass | same |
| N2 | Every table and interval belongs to exactly one requirement | pass | same |
| N3 | ≥ 3 cases per executable requirement | pass | `python checks/check_cases.py` → PASS (241 cases) |
| N3 | Every numeric cell: a case below (if > 0), at and above the limit | pass | same |
| N4 | DMN loads and runs | pass | `rules/`: `pytest -q` → 30 passed; the smoke test also checks that the numbers in the DMN equal `source/tables.yaml` |
| N4 | DMN opens in Camunda Modeler / dmn-js | **unresolved** | Only XML validity, namespace and loading in pyDMNrules checked; not yet opened in a modeler |
| N5 | Reference runs | pass | `reference/`: `pytest -q` → 101 passed |
| N6 | 0 differences between DMN, reference and expected | pass | `python checks/compare.py` → 241 pass, 0 fail; details in `checks/comparison.csv` |
| N6 | The comparison catches real errors (mutation test) | pass | Mutation A: one DMN output cell 352000 → 352500 → 1 fail (A1-CLS-01-012). Mutation B: table 6 C air 100 → 101 in `tables.yaml` → 2 fails (A1-EM-02-022, -043). Both in a throwaway copy |
| N7 | Traceability matrix without empty cells | pass | `python checks/traceability.py` → PASS (11 requirements) |

## Translation to English (2026-12-17)

| Check | Verdict | Evidence |
|---|---|---|
| Test cases unchanged in content | pass | All 241 English cases map one-to-one onto the Dutch cases (same order, inputs and expected outcomes after renaming); one test value, 'onbekend', became 'unknown' |
| DMN rules unchanged | pass | Old Dutch generator reproduced the old .dmn files byte for byte; the new files are structurally identical after renaming (17 decision tables, 114 rules); old and new engine agree on 6,000 random inputs |
| Python reference unchanged | pass | Same 101 tests pass with translated names |
| No Dutch left in text or identifiers | pass | Whole-word grep over all .py, .md, .yaml, .dmn, .svg and .csv files |

## Branch 2 — Annex 11 / 21 CFR Part 11

| Node | Requirement | Verdict | Evidence |
|---|---|---|---|
| N1 | Every paragraph in scope has a row in the extract | pass | `python checks/check_register_annex11.py` → PASS (72 of 72) |
| N1 | Extract matches the verbatim official texts | **unresolved** | Web access returns paraphrases only; `health.ec.europa.eu` and `www.ecfr.gov` are blocked in the work environment (open item 26) |
| N2 | Schema, ids, types, complete executable requirements | pass | same → PASS (90 requirements: 47 executable, 43 not) |
| N2 | Every cited paragraph exists and every extract paragraph is cited | pass | same |
| N2 | Company parameters: no default, bounded range, origin traceable to the branch graph | pass | same (9 parameters) |
| N2 | Pending decisions consistent: markers = `affects` = ids named in the consequence; V7 role references | pass | same (11 decisions, 44 requirements marked) |
| N2 | The register check catches errors (mutation tests, throwaway copies) | pass | Round 1: 4 faults caught (analyst). Round 3: 6 faults caught (analyst: V7 roles input, marker removed/added, consequence/affects mismatch, unknown decision id). Project manager, after round 3: parameter origin changed, parameter default added, non-existent paragraph cited, rule step skipped, D9 marker removed → 5 of 5 caught |
| N2 | QA review: no open findings | **unresolved** | After 3 rounds: 5 minor findings open (R3-1 to R3-5); R3-4 and R3-5 closed by the project manager (this table, review log); R3-1 to R3-3 go to Steven at gate 2 (loop limit reached) |
| N2 | Gate 2: Steven approves the register | pass | Approved 2026-12-17 with the recommended options (`graphs/branch-2-gate2.md`); applying them is a final analyst pass, verified by the qa-reviewer |

## Known weakness in the check chain

The Python reference and the test generator both read `source/tables.yaml`. An error in that source table is only caught in N6 because the DMN holds its own copy of the values (mutation B). If the DMN is regenerated from the same wrong table, N6 does not see the error. The only real protection against a wrong source value is the open N1 check against the PDF.

## Failed attempts

- N1, attempt 1: downloading the PDF from the cloud workspace → refused by the network proxy (403).
- N1, attempt 2: downloading the PDF from the environment on the laptop → also refused (domain not on the allowlist).
- Branch 2, N2: review loop reached its limit of 3 rounds with 3 minor findings open (R3-1 to R3-3); escalated to Steven at gate 2.
- N6, first mutation test: neither mutation hit anything (one landed in a `<description>`, the other did not find its target text). After correction they produced the expected failures.

### Branch 2 · QA review round 4 (after gate 2, 2026-12-17)

| Node | Requirement | Verdict | Evidence |
|---|---|---|---|
| N2 | Gate 2 decisions D1–D9 applied to the listed requirements only | pass | qa-reviewer round 4: all decisions applied, nothing weakened beyond a decision |
| N2 | `contains` conditions validated against the vocabulary (E1) | fail → sent back (attempt 1) | round 4 finding 1 (major) |
| N2 | CS-PW-02 configured expiry too long + timely credential review | fail → decided by Steven: compliant | round 4 finding 2; AskUserQuestion 2026-12-17 |
| N2 | Minor findings 3–8 (IC-06 step, effect texts, stale wording, mixed-severity output) | fail → sent back (attempt 1) | round 4 findings 3–8 |
| N2 | Round 4 repairs (v0.2.1), attempt 1 | pass | check_register_annex11.py PASS (90/48/42, 10 params, 11 decisions on 44 reqs); analyst mutation tests 9/9 caught; own mutation test (parameter renamed) → 3 errors caught |
| N3 | Configuration schema and fixtures (compliant system + 48 variants) | pass | tests/validate_fixtures_annex11.py exit 0; test-designer 11/11 mutations caught; own mutation (variant CS-AC-02 deleted) → exit 1 |
| N2 | Register v0.2.2 (interval list, evaluation call) | pass | check_register_annex11.py PASS; fixture validator still OK; analyst mutations 4/4 caught; own mutation (CS-PW-10 removed from interval list) → exit 1 |
| N6 | Python reference for 48 executable requirements | pass | reference pytest: 567 passed (incl. branch 1); built without rules/ or test cases; 8 register ambiguities flagged (kept for N7 triage) |
| N4 | Test cases (1485 cases, 750 coverage items, 48 requirements) | pass | check_annex11_cases.py PASS; test-designer mutations m1–m4 caught; added to CI and README |
| N7 (preliminary) | Python reference against the 1485 test cases | pass | 0 mismatches (built independently); full N7 comparison waits for N5 |
| N5 | DMN rules for 48 executable requirements (11 files) | pass | rules pytest: 222 passed (incl. branch 1); all files load in pyDMNrules; generator output byte-identical |
| N7 | DMN vs reference vs expected, 1485 cases | pass | checks/compare_annex11.py: 1485 pass, 0 fail → checks/comparison_annex11.csv |
| N7 | Mutation test, attempt 1 (sed inserted the match text: syntax error, not a logic change) | invalid attempt | 149 fails, all DMNError — not counted as a mutation result |
| N7 | Mutation test, attempt 2: CS-PW-05 `> max_failed_login_attempts` → `>=` | pass (caught) | 3 fails (CS-PW-05-003, -020, …), DMN non_compliant vs expected compliant; file restored, rerun 1485/1485 |
| N7 | Probe outside the cases: company parameter present with value null | fail (divergence) | DMN parameter_missing, reference invalid_input; V8 does not decide it → Steven |
| N6 | Repair attempt 1: null parameter → parameter_missing (V8, v0.2.3) | pass | reference pytest: 568 passed; probe CS-PW-05 null parameter now parameter_missing |
| N4 | Test cases for v0.2.3 (null parameter) | pass | check_annex11_cases.py PASS: 1510 cases, 773 coverage items; mutations m5–m7 caught |
| N7 | DMN vs reference vs expected, 1510 cases (rerun) | pass | compare_annex11.py: 1510 pass, 0 fail |
| N7 | Mutation test: reference null handling reverted | pass (caught) | 12 fails (e.g. CS-BK-01-035 reference invalid_input vs expected parameter_missing); file restored, rerun 1510/1510 |
| N8 | Verification report, traceability, explanation, overviews | pass | verification_report.py --check PASS (90 reqs, 1510 cases); traceability_annex11.py PASS (121 rows); documentation mutations M1–M6 caught (one invalid sed attempt, redone) |
| N8 | DMN files regenerated after register v0.2.3 (version string only) | pass | rules pytest 222 passed; compare_annex11 1510/1510 |
| all | Full check run before gate 3 | pass | every README check PASS; reference 568, rules 222, branch 1 241/241 |
