# Graph — Branch 3: qualification and validation (EU GMP Annex 15, 21 CFR 211 and FDA process validation)

Status: **gate 1 passed (Steven, 2026-12-17), with cleaning limit calculation added to scope** · gate 2 passed (Steven, 2026-12-17, all recommended options) · N1–N8 done (2026-12-18) · gate 3 passed (Steven merged PR #10, 2026-12-18) · open: D32
Level: **Large** (several deliverables, multi-session, objectively verifiable)
Workflow: `docs/agent-workflow.md`; the main session is the project manager (`CLAUDE.md`).

## Why this branch

Qualification and validation take much of a QA and validation team's time: is this equipment qualified for this use, is requalification due, did a change trigger revalidation, may this batch be released on the current validation status? The paperwork (URS, DQ, IQ, OQ, PQ, protocols, reports) is written by people, but **the status logic around it is largely deterministic**. This branch makes that logic executable and checks it against a **validation status export** (fictitious equipment, systems, processes and cleaning procedures, with their qualification stages, approvals, changes and deviations).

## Inputs

| Field | Value |
|---|---|
| Task | Register of the Annex 15 and related US requirements, executable checks for the deterministic ones, run against fictitious validation status exports, with a generated verification report |
| Scope | EU GMP Annex 15 (2015): all sections (principle, 1–10, glossary). US: 21 CFR 211.63, 211.65, 211.67, 211.68 and 211.100(a); FDA Process Validation guidance (2011), stages 1–3 |
| Out of scope | Writing or judging the content of URS, risk assessments or protocols; statistical methods for PPQ batch numbers and continued process verification (open norms); computerised system validation (branch 2); deriving a PDE or HBEL itself (toxicological judgement: input, never computed) |
| Reused from branch 2 | Conventions that worked: `evaluation_call` (export, evaluation date, company parameters supplied separately), V8 null parameter = parameter_missing, `findings_mandatory` / `findings_recommendation`, form lists in `conventions.forms`, IC-06 interval start |
| Deliverable | `register/annex15.yaml`, `source/annex15_extract.md`, `tests/fixtures/annex15/`, DMN rules `rules/a15_*.dmn`, Python reference `reference/annex15.py`, test cases, comparison, mutation test, `docs/explanation-annex15.md`, generated verification report |
| Cleaning limit module (added at gate 1) | Calculation of carry-over limits from health-based exposure limits: maximum allowable carry-over (MACO) from the PDE of the previous product, the minimum batch size and the maximum daily dose of the next product; limit per surface area and per swab or rinse sample; comparison of a measured residue result with the limit. Every input (PDE, batch sizes, doses, shared surface area, swab area, recovery factor) is supplied, never defaulted. Formulas only where the source states them; otherwise marked as company method |
| Sources | EudraLex Vol. 4 Annex 15 (European Commission, 2015), EMA guideline on setting health-based exposure limits for use in risk identification in the manufacture of different medicinal products in shared facilities (2014) and its Q&A, 21 CFR Part 211 (eCFR), FDA "Process Validation: General Principles and Practices" (2011). Guidance used only for context: ASTM E2500, ISPE baseline guides |
| Allowed changes | Files in this repository. Push only after gate 3 |
| Limit | At most 3 rounds per loop; escalate to Steven after that |

## Gates

| Gate | When | Steven decides |
|---|---|---|
| 1 | Now | This graph: scope, nodes, acceptance criteria |
| 2 | After N2 | The register: every interpretation choice and every company parameter |
| 3 | After N8 | Push to GitHub (release) |

## Acceptance criteria

1. Every requirement cites an existing paragraph of Annex 15, 21 CFR 211 or the FDA guidance, and the extract covers every paragraph in scope (checked in code).
2. Every requirement has a type; open norms ("appropriate", "justified", "based on risk", statistical adequacy) are marked as not executable with an implementation note, never filled in silently.
3. Company choices (requalification interval per equipment class, revalidation triggers, number of cleaning validation runs if the company sets one) are input parameters with no default. Validated hold times and campaign length are export fields taken from the validation report, never defaulted; null means not established and is a finding (amended at gate 2, G2 with D11 = B).
8. Cleaning limit calculations: every formula cites its source or is labelled a company method (amended at gate 2, G1: no regulation states the MACO formula), every result is checked against hand-calculated cases with exact decimal arithmetic (rounding rules stated in the register), and DMN and reference agree to the stated precision.
4. At least 3 test cases per executable requirement, every rule step reached, every `invalid_input` and `parameter_missing` path covered, null parameter included (checked in code).
5. DMN, Python reference and expected outcome agree on 100% of the cases; a mutation test on each implementation shows the comparison catches a changed rule.
6. A generated verification report lists per requirement: source paragraph, result, and the export items it looked at; plus a traceability matrix paragraph → requirement → DMN decision → reference function → cases.
7. Overviews and `docs/legislation.md` updated; CI green.

## Executable candidates (to be confirmed in N2 and at gate 2)

| Area | Source | Example check on a validation status export |
|---|---|---|
| Qualification sequence | Annex 15 §3 | IQ approved before OQ starts, OQ before PQ; a stage may only start conditionally with a documented, approved justification |
| Use status | Annex 15 §3, 211.63 | Equipment used in GMP production has an approved PQ (or OQ where PQ is not required) and no open critical deviation on it |
| Protocol and report approval | Annex 15 §2 | Each stage has an approved protocol before execution and an approved report; deviations raised during it are closed or justified |
| Requalification | Annex 15 §4 | Last requalification or periodic evaluation within the company interval for the equipment class (interval form, due date) |
| Change control | Annex 15 §11, 211.100(a) | A change to qualified equipment, process or procedure has an assessment of revalidation need before implementation; where revalidation is required, it is approved before release of affected batches |
| Process validation status | Annex 15 §5, FDA PV stage 2 | A commercial batch is released only when the process has a completed, approved validation (or an approved concurrent validation with documented justification) |
| Continued process verification | Annex 15 §5.29–5.32, FDA PV stage 3 | A CPV plan exists for each validated process and its last review is within the company interval |
| Cleaning validation | Annex 15 §10 | Cleaning procedure validated for the product (or covering worst case); dirty and clean hold times within validated limits; revalidation triggered by a new product or a change |
| Cleaning limits (calculation) | Annex 15 §10.6, EMA HBEL guideline | MACO from PDE × minimum next batch size ÷ maximum next daily dose; limit per cm² and per swab; measured residue (corrected for recovery) against the limit; limit recalculated when a product is added to the shared line |
| Calibration and maintenance link | 211.67, 211.68 | Instruments used in qualification were in calibration on the execution date |

## Nodes

| Node | Owner | Input | Output | Check |
|---|---|---|---|---|
| **N1 Source extraction** | regulatory-analyst | Official texts | `source/annex15_extract.md` | Every paragraph in scope has a row (code) |
| **N2 Register** | regulatory-analyst ⇄ qa-reviewer | N1 | `register/annex15.yaml`, `checks/check_register_annex15.py`, glossary additions, review log | Schema and references (code); "no open findings" or open questions listed → **gate 2** |
| **N3 Export model and fixtures** | test-designer | N2 | Schema of a validation status export; `tests/fixtures/annex15/`: one compliant site and one non-compliant variant per executable requirement; validator | Schema validation of every fixture (code) |
| **N4 Test cases** | test-designer | N2, N3 | `tests/generate_annex15_cases.py`, `tests/annex15_cases.yaml`, `checks/check_annex15_cases.py` | Coverage per requirement and per rule step (code) |
| **N5 DMN rules** | rule-author | N2, N3 schema | `rules/a15_*.dmn`, generator, `rules/annex15_dmn.py`, smoke tests | Loads; numbers equal to the register; pytest |
| **N6 Python reference** | independent-implementer | N2, N3 schema | `reference/annex15.py`, pytest | pytest; built without seeing N4 or N5 |
| **N7 Verification** | code (project manager runs it) | N4, N5, N6 | `checks/compare_annex15.py` → `checks/comparison_annex15.csv`; mutation tests on both implementations; probes of flagged ambiguities | 0 differences; mutations caught |
| **N8 Report, traceability, documentation** | code + documentation | N2, N7 | verification report, traceability matrix, `docs/explanation-annex15.md`, roadmap B3, `docs/legislation.md` | Report and matrix complete (code); overviews current; CI green → **gate 3** |

## Dependencies

```
N1 → N2 ──(gate 2)──→ N3 → N4 ─┐
                        ├────→ N5 ─┼→ N7 → N8 ──(gate 3)
                        └────→ N6 ─┘
```

N5 and N6 need only the register and the export schema from N3; N4, N5 and N6 run in parallel without seeing each other.

## Lessons applied from branch 2

- **Probe ambiguities, not only cases:** in N7 the project manager runs both implementations on every ambiguity the implementers flagged; differences go to Steven before release.
- **Regenerate after every register bump:** DMN files, case files and the report are regenerated by code; CI catches stale files.
- **One fix round per finding batch:** QA findings are sent back together, decisions go to Steven together.

## Risks

- **More open norm than branch 2:** Annex 15 is risk-based and leaves much to justification. Expect fewer executable requirements; the register says so explicitly.
- **Fictitious export:** real QMS and validation tools (for example Veeva, Kneat, ValGenesis) export differently. The schema stays generic; a mapping per tool is a later step.
- **Annex 15 revision:** EMA concept paper (January 2026) plans a draft consultation in December 2026 and publication in April 2028. The register targets the 2015 text in force and maps the draft when it appears, as branch 2 did for Annex 11.
