# Checks — Branch 1: Annex 1

Last run: 2026-12-17, after the translation to English.

| Node | Requirement | Verdict | Evidence |
|---|---|---|---|
| N1 | Tables complete: every cell is a number or an empty cell with a note | pass | `python checks/check_register.py` → PASS |
| N1 | Internal consistency (0.5 µm equal in tables 1 and 5; table 2 = table 6 for B–D) | pass | same |
| N1 | Values identical to the official PDF | pass | `python checks/check_extracts_official.py` → PASS against `source/official/annex1_2022.txt` (verbatim, SHA-256 checked); mutation 11/11 caught (2026-12-17) |
| N1 | Grade A row of tables 2 and 6 (all cells 'no growth') | pass | Rendering of PDF pages 14 and 47: one merged 'No growth' cell across every column (2026-12-17); see `checks/extract_review.md` |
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
| N1 | Extract matches the verbatim official texts | pass | `check_extracts_official.py` PASS: all 72 ids exist in `annex11_2011.txt` / `cfr21_11.txt`, the 11.100(c)(1) quote is verbatim. Summaries read against the text: 10 deviations, none in a value; Steven approved all 10, applied 2026-12-17 (`checks/extract_review.md`); all checks re-run PASS except the pre-existing Annex 15 DMN tests on the base |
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
| docs | docs/legislation.md (layered summary, status per text with official sources) | pass | written by regulatory-analyst; unverified items marked "not verified"; build_overview --check PASS |

### Branch 3 · Annex 15 (2026-12-17)

| Node | Requirement | Verdict | Evidence |
|---|---|---|---|
| N1 | Extract covers every paragraph in scope (188) | pass, verbatim open | check_register_annex15.py PASS; every row "not verified verbatim" (hosts blocked) |
| N2 | Register v0.1.0 (99 requirements, 25 executable, 7 parameters, 19 decisions) | pass (pre-QA) | checker PASS; analyst mutations 10/10 caught |
| N2 | Own mutation test, attempts 1–2 (pattern did not match: invalid) | invalid attempt | no change applied |
| N2 | Own mutation test, attempt 3: citation A15 6.1 → 6.9 | pass (caught) | 2 errors, exit 1 |
| N2 | QA round 1 on v0.1.0: 3 blockers, 15 major, 12 minor | fail → sent back (attempt 1) | qa-reviewer round 1 report |
| N2 | Register v0.2.0 (103 reqs, 27 executable, 4 params, 28 decisions + G1–G5, Q1) | pass (pre-QA round 2) | checker PASS; analyst mutations 34/34 caught (2 survived first, checks tightened); own mutation (clean_hold_ended_by renamed) see run |
| N2 | QA round 2 on v0.2.0: 19/30 resolved, 5 → decisions, 6 partly; new: 2 blockers, 4 major, 6 minor | fail → sent back (attempt 2) | qa-reviewer round 2 report |
| N2 | Register v0.3.0 (repair attempt 2) | pass (pre-QA round 3) | checker PASS; analyst mutations 59 caught (2 survived first, tightened); own mutation (as_left → as_found) see run |
| N2 | QA round 3 on v0.3.0: N1–N12 resolved or decisions; new R3-1 (rule error, first_commercial_release scope), R3-2 (decision), R3-3–R3-5 minor | fail → repair attempt 3 (last) | qa-reviewer round 3 report |
| N2 | Register v0.3.1 (repair attempt 3, last) | pass | checker PASS; analyst mutations all caught (N10 tightened); own mutation (R3-1 comparison flipped) → exit 1. Loop limit reached: remaining minor items R3-3 (→ N3), O1 (verbatim) go to Steven with gate 2 |
| gate 2 | B3 register approved by Steven: all recommended options, G1–G6, Q1 (highest dose on one day of administration) | pass | AskUserQuestion 2026-12-17; graph criteria 3 and 8 amended (G1, G2) |
| N2 | Gate 2 recorded in register v0.4.0 (approved_gate_2) | pass | checker PASS; requirements identical to v0.3.1 (parsed compare); analyst mutations 9/9 + 24 re-run caught |
| N3 | Export schema, compliant site, 27 variants, validator | pass | validate_fixtures_annex15.py OK; test-designer mutations 15/15 caught; own mutation (QS-04 variant deleted) see run. O7 confirmed: V17 at item level rejects a realistic later combined OQ/PQ cycle → Steven |
| N3 → N2 | Steven's decisions on N3 questions: V17 initial cycle only; first_commercial_release excludes only concurrent PPQ releases; CC-08 uses the same change's concurrent decision | decided | AskUserQuestion 2026-12-17 → register v0.4.1 (D29–D31) |
| sources | Verbatim official texts for B3: Annex 15, EMA HBEL guideline and Q&A, FDA PV 2011, 21 CFR 211 sections | pass | SHA-256 computed in the browser equals the workspace copy for all 5; check_official_texts.py PASS; mutation (one character changed) caught |
| N6 | B3 Python reference (27 requirements) | reported pass, to verify in N7 | reference pytest 1094 passed (agent report); 9 ambiguities flagged |
| sources | Verbatim official texts for B1/B2: Annex 1 (2022), Annex 11 (2011), 21 CFR Part 11 | pass | Taken in the Claude desktop browser (pdf.js text layer, eCFR page text); SHA-256 in the browser equals the workspace copy for all 3; check_official_texts.py PASS (8 files); mutation (one word changed in cfr21_11.txt) caught |
| N5 | B3 DMN rules (27 requirements, 8 files, generated prose next to every row) | pass (pre-N7) | rules pytest 315 passed; regeneration byte-identical; 7 choices flagged (V8 unneeded null key differs from N6 → probe in N7) |
| N4 | B3 case repair, attempt 1 (3 cases violated V11/V10; generator now self-validates inputs) | pass | check_annex15_cases.py PASS: 2643 cases, 1098 coverage items |
| N7 | B3 DMN vs reference vs expected | pass | compare_annex15.py: 2643/2643 (first run 2639/2642: 3 test-case errors, both implementations agreed) |
| N7 | Mutation test: reference recovery cap (D13) removed | pass (caught) | 34 fails; file restored, rerun 2643/2643 |
| N7 | Probe: mapping parameter with an unneeded key set to null | fail (divergence) | DMN compliant, reference invalid_input; register V8 ambiguous → D33 open for Steven (recommended: ignore) |
| N1 | B3 extract checked against verbatim official texts | fail → Steven | docs/verbatim-check-annex15.md: 188 rows, 141 faithful, 45 material differences (9 major, cited by executable PV-01, PV-03, CL-01, CM-01, CC-03, CC-04, CC-08, RQ-01, OV-01–03), 2 wrong ids (FDA-PV IV.C.3, HBEL 4), 0 gaps |
| N1/N2 | Steven 2026-12-18: apply all extract corrections, add a strength column, D33 = ignore unneeded null mapping key | decided | AskUserQuestion; register v0.4.2 in progress |
| N8 | B3 verification report, traceability (235 rows), explanation, overviews, CI | pass | all README checks PASS; documentation mutations M1–M4, M5b, M6–M9 caught |
| N8 | Mutation M5: reference F1 unit constant 1000000 → 1000001 | not caught by the worked-example check (rounded outputs unchanged) | gap: add cases where the exact F1/F2 lies within 1 ppm of a 3-significant-figure rounding step, so such an error flips the rounded value |
| N1/N2 | Extract corrected (187 rows, strength column, all verified against source/official), register v0.4.2 with D33 | pass | check_register_annex15 PASS; analyst mutations 14/14 caught; downstream parsers (DMN generator, reference docstrings, ambiguities, report) need the 6-column format → sent to their owners |
| N2 | Steven 2026-12-18: P1 PV-03 stays mandatory (add A15 2.2, 2.7; D34); P5 keep D6, process change = procedure change (D35); P2–P4, P6 source and not_checked additions | decided | AskUserQuestion; register v0.4.3 in progress, no rule change |
| N6 | Reference repair attempt 1: D33 + 6-column extract docstrings | pass | reference pytest 1096 passed; gen_annex15_docs --check exit 0; evidence case RQ-01 unused null key → compliant |
| N5 | DMN regenerated for v0.4.2 (strength in prose; D33 already ignored) | pass | rules pytest 315 passed; regeneration byte-identical |
| N2 | Register v0.4.3 (D34, D35, PV-01 sources, N9–N11; no rule change) | pass | check_register_annex15 PASS (187 paragraphs, 35 decisions); analyst 13+13 mutations caught |
| N5/N6 | DMN and docstrings regenerated for v0.4.3 | pass | rules pytest 315, reference pytest 1096, gen_annex15_docs --check exit 0 |
| N8 | Doc tools updated for v0.4.3 (strength shown, D33 closed, verified extract in limits) | pass (pending final case run) | all non-B3-case checks PASS; traceability_annex15 and report --check wait for the regenerated comparison |
| N4 | D33 cases and 1-ppm rounding cases (2660 cases, 1115 coverage items) | pass | check_annex15_cases PASS; test-designer mutations M5–M8 caught |
| N7 | Final comparison | pass | compare_annex15: 2660/2660 |
| N7 | Mutation: reference kg→mg constant +1 (1 ppm), previously undetected | pass (caught) | 3 fails (CM-01-017, -020, -021); restored, rerun 2660/2660 |
| all | Full check run before gate 3 | pass | every README check PASS; rules 315, reference 1096 |
| gate 1 | Retrofit B1/B2 prose and B4 graphs | passed (reading) | Steven "werk voort" 2026-12-23 with the card open on "both, retrofit first, then B4", Q1–Q3 = A; not answered per question |
| retrofit extracts | B1/B2 Strength, Src, Verification columns; 4.32 and 11.10(k)(1) types | pass | check_extracts_official PASS (strength derived from source/official in code); 13/13 mutations caught; types used by no executability decision (all 23 CI steps unchanged with only the type edits) |
| retrofit extracts | Re-read of B1/B2 summaries against source/official | 20 deviations → Steven | checks/extract_review.md Part 3; no limit value, id or quote differs; not applied |
| R1 | DMN prose B1/B2 (18 files) | pass | rules pytest 322; prose tests with in-test mutations; mutation: paragraph text deleted from a generated file → 4 fails |
| R2 | Reference docstrings B1/B2 | pass | reference pytest 1165; gen_annex1_docs/gen_annex11_docs --check exit 0; mutations (paragraph text deleted, docstring deleted) → 5 fails each |
| R3 | Logic unchanged | pass | 20 files equal to HEAD before R1/R2 with descriptions/docstrings stripped (mutation `> 1`→`> 2` caught); comparison.csv and comparison_annex11.csv byte-identical; mutation reference `<=`→`<` in annex1 caught (2 fails) |
| R3 | Merge of main (PR #12) | pass | logic index and 26 decision table pages regenerated; all 22 CI steps OK locally |
| R4 | Documentation | pass | verification report B2 limits text current; READMEs, overview, explanations; all CI steps OK |
