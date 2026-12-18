# GMP as code — explanation of branch 3: qualification and validation (EU GMP Annex 15)

Branch 3 checks a site's validation status export against EU GMP Annex 15, the equipment and procedure sections of 21 CFR 211, the FDA process validation guidance and the EMA guideline on health-based exposure limits (HBEL). It answers the questions a validation or QA team asks every week: is this equipment qualified for this use, is requalification due, did a change trigger revalidation, may this batch be released on the current validation status, and is this residue result within its cleaning limit? The register has 103 requirements: 27 are executable checks and 76 stay with QA, each with a written reason. Two independent implementations agree with the expected outcome on all 2660 test cases. This document explains what the texts require, how an export is checked, how cleaning limits are calculated, which choices Steven made at the gates, and what is deliberately left out.

> Learning and demonstration project, not a validated GxP system. It does not replace the source texts, the validation master plan, the toxicological assessment or the judgement of QA.

## 1. What the regulations require

### Four texts, one validation programme

| Text | Publisher, version | Used for |
|---|---|---|
| EU GMP Annex 15 "Qualification and Validation" | European Commission, EudraLex Volume 4, 30 March 2015, in operation since 1 October 2015 | All sections: principle, general, 1–11 and the glossary |
| 21 CFR 211.63, 211.65, 211.67, 211.68, 211.100(a) | US FDA, eCFR | Equipment design, cleaning and maintenance, calibration, written procedures approved by the quality unit |
| "Process Validation: General Principles and Practices" | US FDA, January 2011, Revision 1 | Stages 1–3 (II.B, IV.A–IV.D), concurrent release (V), documentation (VI) |
| Guideline on setting health-based exposure limits, and its Q&A | EMA, adopted 20 November 2014; Q&A 19 April 2018 | The PDE and its use in cleaning limits (sections 1, 2, 4, 5, 6; all 13 Q&A questions) |

The extract `source/annex15_extract.md` lists the 187 paragraphs in scope, one row each, summarised in our own words. Every row is verified against the verbatim official texts stored in `source/official/` (with checksums), and records the **strength** of the official wording: *must*, *should*, *may*, *recommendation*, *statement* or *definition*. The difference matters most for the FDA guidance, which states that its "should" means recommended, not required; a "must" there cites a CGMP requirement. Every register requirement cites one or more rows. Paragraphs quoted in this document carry their strength in brackets.

### What is checkable in a validation status export

Annex 15 is risk-based. Much of it describes what a protocol must contain or asks for a justified, documented risk assessment ("appropriate frequency", "based on a risk assessment", "justified"). That stays with QA. What is checkable is the **status logic around the documents**: dates, approvals, statuses and numbers that the validation records already hold.

| Area | Paragraphs (examples) | Executable | Not executable |
|---|---|---|---|
| Scope, organisation, documentation | A15 P, G, 1.1–1.8, 2.1–2.9, glossary | 0 | 21 |
| Qualification (IQ, OQ, PQ) and requalification | A15 2.2–2.10, 3.1–3.14, 4.1–4.2, 211.68(a) | 7 | 6 |
| Process validation and continued process verification | A15 5.1–5.32, FDA-PV II.B, IV, V, VI | 5 | 16 |
| Transport, packaging, utilities, test methods | A15 6–9 | 0 | 5 |
| Cleaning validation | A15 10.1–10.15, 211.67 | 6 | 14 |
| Cleaning limits (company method CM-1) | A15 10.6, 10.6.1, EMA HBEL, Q&A | 3 | 3 |
| Change control | A15 11.1–11.7, 211.100(a) | 6 | 4 |
| US equipment sections | 211.63, 211.65, 211.67(b), 211.68, 211.100(a) | 0 | 7 |

The full list, with the reason for every non-executable requirement, is in the generated [verification report](annex15-verification-report.md).

## 2. From text to logic: the interpretation choices

Turning risk-based text into code forces choices the text does not make. The register writes them down (`conventions.interpretations`, IC-01 to IC-14); the most important ones:

| Text | Translated as | Why |
|---|---|---|
| "OQ normally follows IQ" (A15 3.10 [may], which also allows a combined IOQ); "PQ should normally follow the successful completion of IQ and OQ" (A15 3.13 [should]) | Levels IQ < OQ < PQ; a combined document is one stage covering several levels; a conditional release (A15 2.10) lets the next stage start but never counts as qualified for use (IC-07, D1) | The order is the norm; the text names its own exceptions |
| Requalification, periodic evaluation and requalification after a change all produce new IQ/OQ/PQ documents | Every stage belongs to a cycle (initial, requalification, post_change); order is checked within a cycle; qualification for first use is judged on the initial cycle (IC-12, D20) | Otherwise a later partial requalification would look like an out-of-order initial qualification |
| "Evaluated at an appropriate frequency" (A15 4.1 [should]); process variability "should be periodically assessed" (FDA-PV IV.D) | An interval in days per equipment class, set by the company, with no default; the first interval counts from the start of GMP use (IC-05, IC-06) | The texts give no number; a hidden default would be an invented requirement |
| Which items need PQ, which deviations are critical, which products a cleaning procedure covers, the PDE | Company determinations, supplied in the export, never decided by the rules (IC-04) | They are risk assessment and toxicology outcomes, not facts the rules can derive |
| Item missing from the export, or a reference that does not resolve | `invalid_input`: the export is incomplete (IC-02) | Absence of evidence is not evidence of failure |
| The content of a protocol, report or justification | Not checked; the rules read declared dates and statuses (IC-03) | Content adequacy is QA's judgement |

**Company parameters.** Four values are company choices, not regulation: `requalification_interval_days_by_class` (one interval per equipment class), `cpv_review_interval_days`, `min_cleaning_validation_runs` and `min_recovery_percent`. They have no default. Without them a check returns `parameter_missing`, never a silent assumption. Validated hold times and campaign lengths are not parameters: they come from the cleaning validation report, as export fields (D11).

## 3. How a validation status export is checked

One evaluation takes three separate things:

1. **The validation status export**: a generic description of a site. It lists items (equipment, facilities, utilities) with their qualification stages and dates, instruments with calibrations, deviations, processes with validation and CPV dates, batches, changes with their impacts, products with PDE, batch size and dose, cleaning procedures and events, equipment trains, cleaning limits and residue results. The schema is in `tests/fixtures/annex15/schema.yaml`; the fictitious site SITE-DEMO is `tests/fixtures/annex15/compliant_site.yaml`.
2. **The evaluation date**, supplied with the run. The export is read as a snapshot on that date (IC-01).
3. **The company parameters**, supplied by the company, never taken from the export.

Each requirement reads only the items it lists, validates them, checks the company parameters, and then applies its numbered rule steps. Findings name the export objects that failed, for example `WFI-01/PQ` (item and stage) or `CHG-01/MAB1-26-006` (change and batch).

### The four subjects

**Qualification cycles (A15 2–4).** A15-QS-01 checks that a stage starts only after the lower levels of its cycle are released or combined in the same document (A15 3.8, 3.10, 3.13, 2.10). A15-QS-02 checks that the protocol was approved on or before execution started (A15 2.2, 2.4). A15-QS-03 checks that critical deviations raised during a stage are closed by its report approval, and major and minor ones closed or justified in the report (A15 2.8, 2.10, D4). A15-QS-04 checks that an item is qualified to its final level before GMP use, or, when PQ is done together with process validation (A15 3.13), by the first commercial release (D21). A15-QS-06 checks that the instruments used in a stage were in calibration for the whole execution (A15 3.9, 211.68(a), D10). A15-RQ-01 checks that each item in use was requalified or periodically evaluated within its class interval, and reports the next due date per item (A15 4.1, D5).

**Process validation and continued process verification (A15 5, FDA-PV stages 2 and 3).** A15-PV-01 checks that a commercial batch is released only after the process validation report is approved, or under a concurrent validation decision approved on or before the batch was made (A15 5.3, 5.14, 5.16, 5.17 and the glossary term "concurrent validation"; FDA-PV V; D8). A15-PV-02 checks that the items used are qualified when validation starts (A15 5.9). A15-PV-03 checks that validation starts under an approved protocol: A15 5.21 [should] asks for a protocol, A15 2.2 [should] for approved documents, and A15 2.7 [should] speaks of "the approved protocol during execution"; read together, Steven decided this is mandatory (D34). The FDA sentence alone ("should not begin", FDA-PV IV.C.4) would only be a recommendation. A15-OV-01 checks that each commercial process has an approved ongoing verification plan (A15 5.31, D9), and A15-OV-02 that its data review is within the company interval (A15 5.29). The statistics of CPV are not checked (open norm).

**Change control (A15 11, 211.100(a)).** A15-CC-01 checks that an implemented change was assessed per affected object before implementation (A15 11.4, D7). A15-CC-02 checks approval before implementation (A15 11.5). A15-CC-09 adds quality unit approval for procedure changes (211.100(a) [must], D6). A planned change to the process counts as such a procedure change and is marked `procedure_change` in the export (D35); this matches FDA-PV IV.D [must], which requires quality unit approval before implementation of process changes and cites 211.100. A15-CC-03, A15-CC-04 and A15-CC-08 follow the change into its consequences: batches released only after process revalidation is approved, routine cleaning only after cleaning revalidation is approved (or verified), and an item used for a batch only after its requalification is approved (D22, D23).

**Cleaning validation (A15 10, 211.67).** A15-CL-01 checks that each routine cleaning used a procedure validated for the previous product and the item, or was verified analytically (A15 10.1, 10.3, D25). A15-CL-02, A15-CL-03 and A15-CL-04 compare dirty hold time, clean hold time and campaign length with the validated maxima from the cleaning validation report (A15 10.8, 10.9; a value not established is a finding). Only use after an exceeded clean hold is a finding; re-cleaning is the control (D24). A15-CL-05 checks the number of passed validation runs against the company minimum (A15 10.13), and A15-CL-06 the recovery of the sampling method (A15 10.12). Cleaning events of the validation itself are excluded from the routine checks (D18).

### What the outcomes mean

| Outcome | Meaning for QA | Typical next step |
|---|---|---|
| `compliant` | The recorded status meets the requirement | None; the result is the evidence |
| `non_compliant` | The status fails a requirement the texts make mandatory; `findings_mandatory` names the objects | Deviation, stop use or hold the batch, as the QMS requires |
| `recommendation_not_met` | The status misses a practice the register derives from an interpretation, a company method or an analyst-added parameter; not a GMP non-compliance in itself | Assess; fix where justified |
| `not_applicable` | Nothing to evaluate (for example no residue results, or the item is not yet in use) | None |
| `parameter_missing` | A company parameter was not supplied | Set the parameter in the company's standard |
| `invalid_input` | The export is incomplete or inconsistent (for example an event dated after the evaluation date, or a reference to an unknown item) | Fix the export, then run again |

Seven executable requirements are not plain mandatory (D19): A15-QS-05 (no open critical deviation on an item in use), A15-QS-06 (instruments in calibration), A15-CL-06 (recovery) and the three cleaning limit checks A15-CM-01 to A15-CM-03 are `recommendation`; A15-OV-01 is `mixed` (no plan is mandatory, a plan approved after commercial supply started is a recommendation).

## 4. Cleaning limits: company method CM-1

**The text.** A15 10.6 [should]: "Limits for the carryover of product residues should be based on a toxicological evaluation", justified in a risk assessment; acceptance criteria consider the cumulative effect of the equipment train. The EMA Q&A (Q6 [should]) says the HBEL guideline "may be used to justify cleaning limits", but "is not intended to be used to set cleaning limits at the level of the calculated HBEL"; historically used limits "should be retained" as alert limits where they prevent excursions above the HBEL. The register reads this as: a recorded company limit stricter than the calculated one is compliant. For therapeutic macromolecules and peptides that degrade during cleaning, "a toxicological evaluation may therefore not be applicable" (A15 10.6.1 [may]; also HBEL 5.3 [should]). Q6 also asks for an investigation of results above the alert cleaning limit; that is not checked (N10). Quotes are from the verbatim texts in `source/official/`.

**What no text says.** No source in scope states a formula for the maximum allowable carry-over (MACO) or for a limit per surface area, swab or rinse. The register therefore implements the industry formula as **company method CM-1** (decision D12), labels every result as such, and reports findings as `recommendation_not_met`, never `non_compliant`. The PDE itself is an input from the toxicologist; it is never computed.

| Step | Formula (register `conventions.company_methods` CM-1) |
|---|---|
| F1 MACO | PDE of the previous product (mg/day) × minimum batch size of the next product (kg) × 1 000 000 ÷ maximum daily dose of the next product (mg/day) |
| F2 limit per area | MACO × 1000 ÷ shared product contact surface (cm²), rounded down to 3 significant figures (µg/cm²) |
| F3 applied limit | The stricter of F2 and the recorded company limit; for an inactivated macromolecule only the recorded limit |
| F4 / F5 sample limit | F3 × swabbed area, or F3 × rinsed area ÷ rinse volume, rounded down again to 3 significant figures |
| F6 corrected result | Measured value (or the LOQ, if below it) × 100 ÷ recovery %, recovery above 100 % counted as 100 % (D13, D28) |
| F7 corrected LOQ | LOQ × 100 ÷ recovery %; above the sample limit it is a finding, because the method cannot show compliance (A15 9.1) |

All arithmetic is exact (rational numbers, no floating point); rounding happens only where a formula says so (D14).

### Worked example: from input to outcome

**The input.** SITE-DEMO, evaluated on 2026-06-30. Limit L-BA covers product MAB-B followed by MAB-A on train TRAIN-DS1:

| Input | Value | Where |
|---|---|---|
| PDE of MAB-B (previous product) | 1.2 mg/day | `products[]` |
| Minimum batch size of MAB-A (next product) | 25 kg | `products[]` |
| Maximum daily dose of MAB-A | 700 mg | `products[]` |
| Shared product contact surface | 1 185 000 cm² | `cleaning_limits[]` L-BA |
| Recorded company limit | 36.1 µg/cm² | `cleaning_limits[]` L-BA |
| Swab result R-01 | 125.5 µg on 100 cm², recovery 85 %, LOQ 1 µg | `residue_results[]` |

**The calculation.**

1. F1: 1.2 × 25 × 1 000 000 ÷ 700 = 300 000/7 ≈ 42 857.14 mg (reported as 42 800).
2. F2: 42 857.14 × 1000 ÷ 1 185 000 = 20 000/553 ≈ 36.166 µg/cm², rounded down to **36.1 µg/cm²**.
3. A15-CM-01: the recorded limit 36.1 is not higher than 36.1, so **compliant**.
4. F3: F2 ≤ recorded, so the applied limit is 36.1 µg/cm² with `limit_source` calculated.
5. F4: 36.1 × 100 cm² = **3610 µg per swab**.
6. F6: 125.5 × 100 ÷ 85 = 2510/17 ≈ 147.6 µg (shown as 148). F7: 1 × 100 ÷ 85 ≈ 1.18 µg.
7. A15-CM-02: 147.6 ≤ 3610 and 1.18 ≤ 3610, so **compliant**.

**The variant.** `tests/fixtures/annex15/variants/A15-CM-02.yaml` changes the measured value of R-01 to 3100 µg. Corrected: 3100 × 100 ÷ 85 = 62 000/17 ≈ 3647.1 µg, above 3610. Outcome **`recommendation_not_met`** with finding `R-01/exceeds`. Note that the raw value 3100 is below the limit: only the recovery correction shows the excursion.

**A stricter recorded limit.** For limit L-CB (PEP-C followed by MAB-B), F2 gives 0.455 µg/cm², but the company recorded 0.45. The recorded limit is stricter, so it applies (`limit_source` recorded), as the Q&A (Q6) allows.

The verification report recomputes this example in code with exact fractions and compares it with both implementations; the report fails to generate if any value differs. In Python:

```python
import sys; sys.path[:0] = ["tests", "reference"]
from annex15_case_inputs import base_export, load_fixture
import annex15

fixture = load_fixture()
annex15.evaluate("A15-CM-02", base_export(), "2026-06-30", fixture["company_parameters"])
# {'outcome': 'compliant', ..., 'evaluated_results': [{'result_id': 'R-01', 'sample_limit': '3610',
#   'corrected': '148', 'limit_source': 'calculated'}, ...]}
```

The same call on `rules/annex15_dmn.py` runs the DMN tables in `rules/a15_cm_cleaning_limits.dmn` and gives the same result.

## 5. The gate decisions in plain words

Steven approved the register at gate 2 on 2026-12-17, choosing the recommended option for D1–D28. He decided D29–D31 after the export design (N3, 2026-12-17) and D33–D35 on 2026-12-18, after the N7 probe and the word-for-word check of the extract. The decisions that change outcomes most:

| Id | Decision | Consequence |
|---|---|---|
| D1, D20 | A stage may start early only with a combined document or an approved conditional release; order is checked per cycle | A15-QS-01 accepts IOQ and conditional release; partial requalification cycles are allowed |
| D2, D21, D30 | PQ is required unless the company marks it not required; PQ done with process validation must be complete by the first commercial release, concurrent PPQ releases excluded | A15-QS-04, A15-PV-02 |
| D4 | Critical deviations closed by report approval; major and minor closed or justified | A15-QS-03 |
| D5 | A documented periodic evaluation resets the requalification interval, as a requalification does | A15-RQ-01 |
| D6, D7 | Every change assessed and approved before implementation, per affected object; quality unit approval for procedure changes | A15-CC-01, A15-CC-02, A15-CC-09 |
| D8, D23 | Concurrent release only with a decision approved on or before the batch was made, also for revalidation after a change | A15-PV-01, A15-CC-03 |
| D10 | "In calibration" means an as-left pass covering the whole execution, and no unassessed as-found fail afterwards | A15-QS-06 |
| D11 | Hold times and campaign length come from the cleaning validation report; not established is a finding | A15-CL-02 to A15-CL-04 |
| D12, D14 | Cleaning limit formulas as company method CM-1; round down to 3 significant figures, twice | A15-CM-01, A15-CM-02 |
| D13, D28 | Correct results for recovery (capped at 100 %); results below LOQ compared at the LOQ | A15-CM-02 |
| D16 | After a product is added to a shared train, a limit must exist for every ordered product pair | A15-CM-03 |
| D17, D26 | Inactivated macromolecules need a recorded company limit; a missing recorded limit for a PDE-based pair is a finding, and the calculated limit is applied meanwhile | A15-CM-01, A15-CM-02 |
| D19 | Interpretations, the cleaning limit module and analyst-added parameters report recommendations; the rest is mandatory | Six recommendation requirements, one mixed |
| D22 | Requalification after a change must be approved before the first batch made with the item after implementation | A15-CC-08 |
| D33 | In the requalification interval per class, a class the rule does not need may be left empty (null); a needed class left empty still gives `parameter_missing` | A15-RQ-01; the DMN and the reference now agree on this case |
| D34 | A protocol approved before process validation starts stays mandatory, based on A15 5.21, 2.2 and 2.7 | A15-PV-03 |
| D35 | A planned process change counts as a change to production and process control procedures, so the quality unit approves it before implementation | A15-CC-09 |

The full table of D1–D35 is in the [verification report](annex15-verification-report.md).

**Open.** D32 (should a conditional release date be ordered relative to the execution and report dates of the same stage?) is open; until decided, no order constraint applies.

## 6. What is deliberately not checked

Three kinds of things stay outside the code, each listed in the register:

- **Content and judgement (76 requirements).** Protocol and report content, risk assessments, the justification of intervals, bracketing and worst-case selection, statistics for PPQ batch numbers and CPV, the derivation of a PDE. Each has an implementation note saying why and, where relevant, which executable check covers the status side.
- **Deliberate non-checks (N1–N8 confirmed by Steven at gate 2, G3; N9–N11 added on 2026-12-18 after the word-for-word check).** For example open process deviations at batch release (a QP judgement on the batch record), maximum campaign duration in time (only the number of batches is checked), how often manual cleaning effectiveness is confirmed, limits for cleaning agents and surrogate parameters such as TOC or conductivity, and deviations raised during process validation at PPQ report approval. The three later ones: reassessing concurrently released lots after a negative PPQ finding (FDA-PV V [must], N9), investigating results above a cleaning alert limit (HBEL-QA Q6, N10), and the impact of a change on the control strategy (A15 P, N11). The export has no field for any of them.
- **Out of branch scope.** Computerised system validation (branch 2), URS and DQ content, transport (a future GDP branch).

## 7. How the branch checks itself

| Validation concept | In branch 3 |
|---|---|
| URS | `register/annex15.yaml` v0.4.3: 103 requirements, each citing its paragraphs; approved at gate 2 after three QA review rounds |
| Configured system | 8 DMN files `rules/a15_*.dmn` with a thin Python layer `rules/annex15_dmn.py`; every rule row carries its paragraph id, the extract text and the decision ids, generated from the register |
| Independent verification | `reference/annex15.py`, built from the register only, without seeing the DMN or the test cases |
| OQ test scripts | `tests/annex15_cases.yaml`: 2660 cases, at least 47 per executable requirement; every rule step, every `invalid_input` and `parameter_missing` path and a null parameter covered (1115 coverage items, checked in code) |
| Test data | `tests/fixtures/annex15/`: one compliant site and one non-compliant variant per executable requirement (27) |
| Challenge test | Mutation test: removing the recovery cap (D13) from the reference gave 34 failures in the comparison |
| Traceability matrix | `traceability_annex15.csv`: paragraph → requirement → DMN decision → reference function → case ids, generated by `checks/traceability_annex15.py` (240 rows, 187 paragraphs) |
| Validation report | [`docs/annex15-verification-report.md`](annex15-verification-report.md), generated by `tools/verification_report.py --branch 3`; CI fails if it is out of date |

### Result

- DMN, reference and expected outcome agree on 2660 of 2660 cases (`checks/comparison_annex15.csv`).
- On the fixtures, the compliant site is compliant on all 27 executable requirements and each variant is caught by its own requirement, in both implementations, without side effects on the other 26.
- The cleaning limit worked example gives the same values in the register formulas, the DMN and the reference.

## 8. Limits

- **Summaries, now verified.** `source/annex15_extract.md` still summarises each paragraph in our own words, but every row is now verified against the official texts in `source/official/`. The word-for-word check (`docs/verbatim-check-annex15.md`, 2026-12-18) first found 141 of 188 rows faithful, 45 with a material difference (9 major) and 2 wrong paragraph ids; the most common issue was dropped modal words. Steven approved all corrections, the strength column was added, HBEL 4 was merged into HBEL 4.1, and the register (v0.4.3), the DMN prose and the reference docstrings were regenerated. Where a summary and the official text differ, the official text is the authority.
- **The DMN files are not yet opened in a modeler.** They load and run in pyDMNrules and are generated reproducibly; opening them in Camunda Modeler or demo.bpmn.io is still to be done.
- **Company method, not regulation.** CM-1 proves the arithmetic is applied consistently, not that it is the right method for a site.
- **Declared, not judged.** The checks read the dates and statuses the export declares; whether the documents behind them are adequate stays with QA.
- **Fictitious site.** Real QMS and validation tools export differently; each would need a mapping to the export model.
- **Annex 15 revision.** The EMA concept paper of January 2026 plans a draft for consultation in December 2026 (roadmap regulatory watch). The register follows the 2015 text in force.

## Sources

- EudraLex Volume 4, Annex 15: Qualification and Validation, 30 March 2015, in operation since 1 October 2015. [Official PDF](https://health.ec.europa.eu/system/files/2016-11/2015-10_annex15_0.pdf).
- 21 CFR Part 211, subparts D and F. [eCFR](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-C/part-211).
- FDA, Process Validation: General Principles and Practices, Revision 1, January 2011. [FDA](https://www.fda.gov/media/71021/download).
- EMA, Guideline on setting health-based exposure limits for use in risk identification in the manufacture of different medicinal products in shared facilities, EMA/CHMP/CVMP/SWP/169430/2012. [EMA](https://www.ema.europa.eu/en/documents/scientific-guideline/guideline-setting-health-based-exposure-limits-use-risk-identification-manufacture-different-medicinal-products-shared-facilities_en.pdf).
- EMA, Questions and answers on implementation of risk-based prevention of cross-contamination in production, EMA/CHMP/CVMP/SWP/246844/2018. [EMA](https://www.ema.europa.eu/en/documents/other/questions-and-answers-implementation-risk-based-prevention-cross-contamination-production-and-guideline-setting-health-based-exposure-limits-use-risk-identification-manufacture-different_en.pdf).
