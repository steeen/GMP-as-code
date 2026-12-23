# Graph — Branch 4: batch record review and release (EU GMP Chapters 4 and 5, Annex 16, 21 CFR 211.186–211.192)

Status: **gate 1 passed (2026-12-23): Steven wrote "werk voort" while the gate 1 card recommended "both, retrofit first, then B4" with all questions answered A; recorded as that reading, Steven can still adjust** · Q1 = A, Q2 = A, Q3 = A · starts after the retrofit
Level: **Large** (several deliverables, multi-session, objectively verifiable)
Workflow: `docs/agent-workflow.md`; the main session is the project manager (`CLAUDE.md`).

## Why this branch

Batch release is where the earlier branches meet. Before a batch may be certified and released, someone checks that the batch record is complete, that every critical step and parameter is within its limits, that yields and reconciliations are within their ranges, that every deviation is investigated and closed or assessed, that the QC results are approved, and that the equipment, process and systems used were in a qualified and validated state. In most companies that review is still done page by page. **Most of the prerequisites are deterministic**; only the judgement on the impact of an unexpected deviation is not. This branch makes the prerequisites executable and checks them against an **electronic batch record export** (fictitious batches with steps, recorded parameters, signatures, yields, reconciliations, deviations, QC results and certification status). The result is a review-by-exception list: what a reviewer or QP still has to look at, with the paragraph that requires it.

## Inputs

| Field | Value |
|---|---|
| Task | Register of the batch record and release requirements, executable checks for the deterministic ones, run against fictitious batch record exports, with a generated verification report and a review-by-exception list per batch |
| Scope | EU GMP Chapter 4 (2011): batch processing and packaging records (§4.17–4.21 area, exact ids in N1); Chapter 5 (2014): production paragraphs on yields, reconciliation, deviations, line clearance and labelling checks that a batch record evidences; Annex 16 (2016): certification by a QP and batch release, all sections (certification process, reliance on third-party GMP assessments, unexpected deviations, release, glossary). US: 21 CFR 211.186 (master production and control records), 211.188 (batch production and control records), 211.192 (production record review), with 211.22(a) and 211.103 where 211.192 depends on them |
| Out of scope | Judging the impact of a deviation on quality (open norm: input as an approved assessment, never computed); writing or approving the master record itself; QC test methods and OOS investigations (branch 7); deviation classification and CAPA workflow (branch 5); marketing authorisation content (input: the registered specification as export data); import testing and Annex 21 |
| Reused from earlier branches | Conventions: `evaluation_call` (export, evaluation date, company parameters separate), V8 null parameter = parameter_missing (with D33 for mapping parameters), `findings_mandatory` / `findings_recommendation`, form lists, prose next to code generated from the register and extract from the first commit |
| Relation to B2 and B3 | Validated status of equipment, process and computerised systems is taken as **export fields** (status and reference), not by calling the B2/B3 rules, so the implementations stay independent per branch. Question Q1 below |
| Deliverable | `register/batch_release.yaml`, `source/batch_release_extract.md` (verbatim-checked against `source/official/`), `tests/fixtures/batch_release/`, DMN rules `rules/br_*.dmn`, Python reference `reference/batch_release.py`, test cases, comparison, mutation test, `docs/explanation-batch-release.md`, generated verification report and review-by-exception list |
| Sources | EudraLex Vol. 4 Part I Chapters 4 and 5 and Annex 16 (European Commission), 21 CFR Part 211 (eCFR). Guidance only for context: ISPE material on review by exception, PIC/S PE 009 (same text as EU for these chapters) |
| Allowed changes | Files in this repository. Push only after gate 3 |
| Limit | At most 3 rounds per loop; escalate to Steven after that |

## Gates

| Gate | When | Steven decides |
|---|---|---|
| 1 | Now | This graph: scope, nodes, acceptance criteria, questions Q1–Q3 |
| 2 | After N2 | The register: every interpretation choice and every company parameter |
| 3 | After N8 | Merge of the pull request (release) |

## Acceptance criteria

1. Every requirement cites an existing paragraph of Chapter 4, Chapter 5, Annex 16 or 21 CFR 211, and the extract covers every paragraph in scope (checked in code). The extract is checked word for word against the official text before gate 2 (`checks/check_extracts_official.py` extended); deviations go to Steven before any change.
2. Every requirement has a type; open norms ("appropriate", "significant discrepancy", "quality risk management", "justified") are marked as not executable with an implementation note, never filled in silently.
3. Company choices (yield and reconciliation ranges per product and step, which parameters are critical, which deviation classes block certification, review-by-exception scope) are input parameters or master record fields with no default.
4. At least 3 test cases per executable requirement, every rule step reached, every `invalid_input` and `parameter_missing` path covered, null parameter included (checked in code).
5. DMN, Python reference and expected outcome agree on 100% of the cases; a mutation test on each implementation shows the comparison catches a changed rule.
6. Every DMN decision and rule row and every reference function carries its source paragraph id, the extract text and the shaping decision ids, generated and tested from the start.
7. A generated verification report per requirement and a review-by-exception list per fixture batch: open item, paragraph, export items looked at. Traceability matrix paragraph → requirement → DMN decision → reference function → cases.
8. Overviews, `docs/legislation.md` and `docs/ambiguities.md` updated; CI green.

## Executable candidates (to be confirmed in N2 and at gate 2)

| Area | Source | Example check on a batch record export |
|---|---|---|
| Record completeness | Ch. 4 batch processing and packaging record; 211.188(b)(1)–(11) | Every required entry is present: dates, equipment and lines used, component lots and quantities, in-process results, signatures of the person performing and checking each significant step, labelling controls, yields |
| Master record conformity | 211.186, 211.188(a) | The batch record refers to the current approved master record version on the manufacturing date |
| Critical parameters | Ch. 5, 211.188(b) | Every recorded critical parameter is within its master record range, or the excursion is linked to a deviation |
| Yield and reconciliation | Ch. 5 (yields, reconciliation of printed packaging), 211.103, 211.192 | Actual yield and reconciliation within the company range, or a deviation with an investigation exists |
| Deviations | Ch. 5, 211.192, Annex 16 §3 | Every deviation on the batch is closed, or (Annex 16 §3) assessed and approved with the registered specification met, before certification; unexplained discrepancies extended to other batches that may be affected (211.192) |
| QC and specification | Annex 16 §1, 211.192 | QC results approved and within the registered specification before certification |
| Validated state | Annex 16 §1 | Process, equipment, cleaning and computerised systems used were in a validated or qualified state on the manufacturing dates (export fields; see Q1) |
| Review before release | 211.192, Annex 16 §1 and §4 | Production record review approved by the quality unit before release; the QP certification recorded in the register before the batch is released for sale; certifier is a named QP on the evaluation date |
| Release order | Annex 16 §4 | No sale or distribution date earlier than certification |

## Nodes

| Node | Owner | Input | Output | Check |
|---|---|---|---|---|
| **N1 Source extraction** | regulatory-analyst | Official texts (fetched verbatim into `source/official/`, as for B1–B3) | `source/batch_release_extract.md` | Every paragraph in scope has a row; verbatim check against the official text (code) |
| **N2 Register** | regulatory-analyst ⇄ qa-reviewer | N1 | `register/batch_release.yaml`, `checks/check_register_batch_release.py`, glossary additions, review log | Schema and references (code); "no open findings" or open questions listed → **gate 2** |
| **N3 Export model and fixtures** | test-designer | N2 | Schema of a batch record export; `tests/fixtures/batch_release/`: one compliant batch and one non-compliant variant per executable requirement; validator | Schema validation of every fixture (code) |
| **N4 Test cases** | test-designer | N2, N3 | `tests/generate_batch_release_cases.py`, `tests/batch_release_cases.yaml`, `checks/check_batch_release_cases.py` | Coverage per requirement and per rule step (code) |
| **N5 DMN rules** | rule-author | N2, N3 schema | `rules/br_*.dmn`, generator with prose, `rules/batch_release_dmn.py`, smoke tests | Loads; prose present and current; pytest |
| **N6 Python reference** | independent-implementer | N2, N3 schema | `reference/batch_release.py`, docstring generator, pytest | pytest; built without seeing N4 or N5 |
| **N7 Verification** | code (project manager runs it) | N4, N5, N6 | `checks/compare_batch_release.py` → `checks/comparison_batch_release.csv`; mutation tests on both implementations; probes of flagged ambiguities | 0 differences; mutations caught |
| **N8 Report, traceability, documentation** | code + documentation | N2, N7 | verification report, review-by-exception list, traceability matrix, `docs/explanation-batch-release.md`, roadmap B4, `docs/legislation.md` | Report and matrix complete (code); overviews current; CI green → pull request → **gate 3** |

## Dependencies

```
N1 → N2 ──(gate 2)──→ N3 → N4 ─┐
                        ├────→ N5 ─┼→ N7 → N8 ──(gate 3)
                        └────→ N6 ─┘
```

N5 and N6 need only the register and the export schema from N3; N4, N5 and N6 run in parallel without seeing each other.

## Questions for gate 1

| # | Question | Options | Recommendation |
|---|---|---|---|
| Q1 | How does B4 know whether equipment, process and systems were validated? | A export fields (status and reference per item) · B call the B2 and B3 rules on their exports | **A**: keeps each branch independently verifiable; linking the branches is a later integration step |
| Q2 | Chapter 4 also belongs to B6 (documentation and data integrity). Where do the batch record paragraphs go? | A batch processing and packaging record paragraphs in B4, the rest of Chapter 4 in B6 · B all of Chapter 4 in B6 | **A**: the batch record is what B4 checks |
| Q3 | Deviation classes (critical, major, minor) are company definitions. In B4 or B5? | A B4 takes the class and its approval as export fields; classification logic in B5 · B classify in B4 | **A**: B4 only needs "is this deviation resolved enough to certify" |

## Risks

- **Annex 16 is largely QP responsibility and judgement.** Many paragraphs will be open norms or process requirements; the register says so rather than over-formalising. The executable part is the set of prerequisites.
- **Registered specification and master record are company and authority data.** They are export inputs, never invented.
- **New EU pharmaceutical legislation** (Directive (EU) 2026/2649) changes the legal basis of QP certification over time; Annex 16 itself is unchanged for now. The regulatory watch flags it.
- **Fictitious batch records:** real MES exports differ. The schema stays generic; a mapping per system is a later step.
