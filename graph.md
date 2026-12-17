# Graph — Branch 1: Annex 1, cleanroom classification and environmental monitoring

Status: **executed** (approved by Steven on 2026-12-13; see progress.md and checks.md). Translated to English on 2026-12-17.
Level: **Large** (several deliverables, several sessions, objectively verifiable)

## Confirmed rules for later branches

- The register is the only specification; the implementations read nothing else.
- Two independent implementations (DMN + Python), built without seeing each other's code or the test cases.
- Limit values live in one place (`source/`); the DMN values are checked against that source in a test.
- Every comparison gets a mutation test: a deliberate error must produce a failure.
- Company parameters and open norms are never filled in silently.
- All text and identifiers are in English; names follow `docs/glossary.md`.

## Inputs

| Field | Value |
|---|---|
| Task | Turn a defined part of EU GMP Annex 1 (2022) into a requirements register, executable rules and test cases, fully traceable to the source text |
| Scope | §4.27–4.32 (classification, Tables 1 and 2, requalification intervals) and §9.9–9.17 + §9.30 (alert and action limits, Tables 5 and 6, response to excursions) |
| Out of scope | The rest of Annex 1, the content of the CCS, setting company alert levels (remains an input parameter) |
| Deliverable | Repository with register, rules, reference implementation, test cases, traceability matrix and README |
| Location | GitHub: `steeen/GMP-as-code` |
| Source | EudraLex Vol. 4, Annex 1, version 22-08-2022: https://health.ec.europa.eu/system/files/2022-08/20220825_gmp-an1_en_0.pdf |
| Allowed changes | Files in this repository only. Publishing to GitHub with Steven's approval |
| Limit | At most 3 repair attempts per node; if the run stops, status and remaining steps go into progress.md |

## Acceptance criteria

1. Every limit value in the register is identical to the official PDF (checked in code against text extracted from the PDF itself).
2. Every requirement has a type (numeric limit, interval, decision logic, process requirement, open norm) and refers to a paragraph present in the source extract.
3. Every executable requirement has at least 3 test cases: below, at and above the limit.
4. Two independent implementations (DMN and Python) give the same outcome on 100% of the test cases.
5. The traceability matrix (requirement → paragraph → rule → test cases) is generated in code and has no empty cells.
6. Open norms and company parameters (alert levels, grade D in operation, stricter CCS limits) are explicitly marked as non-executable or as input parameters, never filled in silently.

## Nodes

| Node | Input | Output | Check |
|---|---|---|---|
| **N1 Source extraction** | Official PDF | `source/annex1_extract.md` (paragraphs in scope) and `source/tables.yaml` (Tables 1, 2, 5, 6 with footnotes) | Code extracts the text from the PDF again and compares every value; illegible cells (grade A in Table 6) are verified on a rendering of the page, otherwise marked `unresolved` |
| **N2 Requirements register** | N1 | `register/annex1.yaml` with atomic requirements (schema based on the OSCAL structure: catalog → control → parameter) | Schema validation in code; every `source` reference exists in N1; every table from N1 belongs to exactly one requirement |
| **N3 Test cases** | N2 | `tests/cases.yaml` with fictitious measurements and the expected outcome per requirement | Code counts: ≥ 3 cases per executable requirement, including boundaries and edge cases (grade D in operation, ≥ 5 µm in grade A, growth in grade A) |
| **N4 DMN rules** | N2 | `rules/*.dmn` + `rules/dmn_engine.py` (pyDMNrules) | Loads; runs every case from N3; DMN values equal to `source/` |
| **N5 Python reference** | N2 | `reference/annex1.py` + pytest | Built without seeing N4; pytest runs every case from N3 |
| **N6 Comparison** | N3, N4, N5 | `checks/comparison.csv` | Diff in code: 0 differences between N4, N5 and the expected outcome |
| **N7 Traceability and README** | N2, N4, N6 | `traceability.csv`, `README.md` | Matrix generated in code, no empty cells; README describes use and limitations |

## Dependencies

```
N1 → N2 → N3 ─┐
         ├→ N4 ─┼→ N6 → N7
         └→ N5 ─┘
```

N4 and N5 run in parallel and do not see each other's code, so N5 is a genuinely independent check on N4.

## Deterministic in code (no model judgement)

- Comparing values from the PDF with the register
- Validating references and schema
- Counting test cases
- Comparing the outcomes of N4 and N5
- Building the traceability matrix

## Decided at approval (2026-12-13)

1. Location: directly on GitHub.
2. Rule language: DMN (Catala cannot be installed in the work environment and adds nothing for limit tables).
3. Graph approved, including subagents for N4 and N5.
