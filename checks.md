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

## Known weakness in the check chain

The Python reference and the test generator both read `source/tables.yaml`. An error in that source table is only caught in N6 because the DMN holds its own copy of the values (mutation B). If the DMN is regenerated from the same wrong table, N6 does not see the error. The only real protection against a wrong source value is the open N1 check against the PDF.

## Failed attempts

- N1, attempt 1: downloading the PDF from the cloud workspace → refused by the network proxy (403).
- N1, attempt 2: downloading the PDF from the environment on the laptop → also refused (domain not on the allowlist).
- N6, first mutation test: neither mutation hit anything (one landed in a `<description>`, the other did not find its target text). After correction they produced the expected failures.
