# Branch 3 — gate 2: decisions for Steven

Register `register/annex15.yaml` v0.3.1, status `draft_for_gate_2` when presented; **gate 2 passed on 2026-12-17**, recorded in v0.4.0 (status `approved_gate_2`, see section Decision at the end). Contents:

- 103 requirements: 27 executable, 76 not executable.
- 188 paragraphs in `source/annex15_extract.md`.
- Severity (provisional): 20 mandatory, 6 recommendation, 1 mixed.

Version 0.2.0 repaired QA review round 1 (3 blockers, 15 major, 12 minor findings). Version 0.3.0 repaired QA round 2 (N1–N12); v0.3.1 repairs QA round 3 (R3-1, R3-2, R3-4, R3-5). `checks/check_register_annex15.py` passes.

Every rule implements the **recommended** option, which is listed first in each row. Letters are the register's option letters (`conventions.decisions`); the bold letter in each row equals the register's `provisional` option (checked in code). A different choice changes only the requirements listed under "Affects". The recommendations are the analyst's proposal, not a decision.

## Read this first: the cleaning limit formulas have no regulatory source

None of the sources in scope gives a formula for the maximum allowable carry-over (MACO), or for a limit per cm², per swab or per rinse sample. The following were checked:

- Annex 15 10.6
- the EMA HBEL guideline: it gives only the derivation of the PDE itself (4.1)
- the EMA Q&A: Q6 says cleaning limits need not be set at the HBEL itself
- PIC/S PI 043-1: 4.7 says it prescribes no method

The formula in the gate 1 graph is industry practice. The register calls it **company method CM-1** (`conventions.company_methods`) and reports results as recommendations (D19). D12 asks whether to keep it.

| Formula | Meaning | Unit |
|---|---|---|
| F1 | MACO = PDE(previous) × min batch size(next) × 1 000 000 ÷ max daily dose(next) | mg |
| F2 | limit per cm² = round_down_3sf(MACO × 1000 ÷ shared area) | µg/cm² |
| F3 | applied limit = the stricter of F2 and the recorded company limit (source reported) | µg/cm² |
| F4 | swab limit = round_down_3sf(applied × swabbed area) | µg/swab |
| F5 | rinse limit = round_down_3sf(applied × rinsed area ÷ rinse volume) | µg/mL |
| F6 | corrected = (measured, or the LOQ if below LOQ) × 100 ÷ min(recovery %, 100), exact | as measured |
| F7 | corrected LOQ = LOQ × 100 ÷ min(recovery %, 100), exact | as measured |

Worked example, computed in exact arithmetic:

- Inputs: PDE 0.05 mg/day, minimum batch 40 kg, maximum daily dose 300 mg/day, shared area 185 000 cm².
- MACO = 6666.666… mg (exact 20000/3), reported as 6660 mg.
- Limit per cm²: the exact value is 36.036…, reported as 36 µg/cm².
- Swab of 25 cm²: limit 900 µg/swab (36 × 25, rounded a second time).
- Measured 720 µg/swab at 80 % recovery gives a corrected 900: compliant, because equality counts as compliant.
- Measured 750 µg/swab gives a corrected 937.5: a finding.

## Decisions, grouped

### 1. Qualification of equipment, facilities and utilities

| Id | Question | Recommended (implemented) | Alternatives | Affects |
|---|---|---|---|---|
| D20 | How are requalification, post-change and repeated stages kept apart from the initial qualification? *(new in v0.2.0; partial cycles added in v0.3.0)* | **A** (partial cycles allowed; implemented). Stages carry `cycle_id` (unique within an item), `cycle_type` and `superseded`. Order is checked within one cycle. The initial cycle must be complete; requalification and post-change cycles may be **partial** (an OQ-only or PQ-only requalification is fine: a level the cycle does not repeat counts as satisfied). Qualification for first use is judged on the initial cycle | B as A, but every cycle complete, so partial cycles are not allowed (requalification repeats IQ) · C judge on the latest complete cycle · D no cycles (v0.1.0) | QS-01, QS-04, PV-02 |
| D1 | May a stage start before the lower level is released? | **A** Only with a combined document or an approved conditional release (A15 2.5, 2.10, 3.10, 3.13) | B never · C order only a recommendation | QS-01 |
| D2 | Is PQ required for every item? | **A** Yes, unless the company sets `pq_required: false` | B PQ always | QS-04, PV-02 |
| D21 | PQ performed together with process validation (A15 3.13), and how it combines with concurrent release *(new in v0.2.0; extended in v0.3.0 and v0.3.1)* | **A** Item flag `pq_with_process_validation`. Such items need IQ and OQ at validation start and at `gmp_use_since` (the PPQ batches are the first GMP use), and the PQ report by the first commercial release. Only batches made on or after `gmp_use_since` count. A PPQ batch released under an approved concurrent decision (allowed by PV-01) does not count as the first commercial release. After a change, PPQ batches are judged against the requalification approval at release, except those released under an approved concurrent decision (allowed by CC-03). A combined OQ+PQ stage is then invalid (V17) | B as A, but a concurrent release counts as the first commercial release (PQ with PPQ then excludes concurrent release) · C PQ always approved before process validation and before GMP use (no flag) | PV-02, QS-04, CC-08 |
| D4 | Deviations raised in a stage, at report approval *(option C added)* | **C** Critical deviations closed; major and minor closed or justified in the report | A any deviation closed or justified · B all closed | QS-03 |
| D3 | Which open deviations block GMP use? | **A** Open critical only | B critical or major · C any open | QS-05 |
| D10 | Instruments used in a stage: "in calibration"? *(as found / as left split in v0.3.0)* | **B** One calibration with as-left pass covers the whole execution, and no as-found failure without impact assessment among the calibrations after the start, up to and including the first one after the end | A coverage only · C contiguous calibrations | QS-06 |
| D5 | What resets the requalification interval, and which date is authoritative? | **A** A requalification or a documented periodic evaluation; the first interval runs from `gmp_use_since`; `last_requalification_date` in the export is authoritative (IC-14) | B only re-testing · C derive the date from the latest approved report of a requalification cycle | RQ-01 |

### 2. Process validation and continued verification

| Id | Question | Recommended (implemented) | Alternatives | Affects |
|---|---|---|---|---|
| D8 | Concurrent validation: by when must the decision be approved? *(reframed, finding 7)* | **A** On or before the batch's `manufactured_on`, so release is pre-defined (A15 5.14, FDA-PV V) | B by validation start · C by release (v0.1.0) · D no concurrent release | PV-01 |
| D9 | When must the CPV plan exist? *(reframed, finding 12)* | **A** Mixed: no plan is a mandatory finding; a plan approved after commercial start is a recommendation finding | B by commercial start, mandatory · C at any time, no timeliness check | OV-01, OV-02 |

### 3. Change control

| Id | Question | Recommended (implemented) | Alternatives | Affects |
|---|---|---|---|---|
| D6 | Who approves a change, and when? *(reframed, finding 9)* | **A** Assessment and approval by the responsible persons (A15 11.4, 11.5) before implementation, every change. Quality unit approval also, for procedure changes (211.100(a)) | B quality unit approves every change · C approval only before close-out | CC-01, CC-02, CC-09 |
| D7 | Is the need for requalification/revalidation recorded per affected object? *(reframed, finding 18)* | **A** Per object (`changes[].impacts`), each with its own approval date | B one flag per change for all objects | CC-01, CC-03, CC-04, CC-08 |
| D22 | Requalification of an item after a change: approved before what? *(new, finding 6)* | **A** Before the first batch made with the item after implementation; the impact's approval date is authoritative, not the post-change stages (IC-14) | B before the implementation date · C not checked | CC-08 |
| D23 | May revalidation batches be released concurrently? *(new, finding 8)* | **A** Yes, with the logic of PV-01 (PPQ batch, concurrent decision approved before manufacture) | B no | CC-03 |

### 4. Cleaning validation

| Id | Question | Recommended (implemented) | Alternatives | Affects |
|---|---|---|---|---|
| D11 | Validated hold times and campaign length: export fields or company parameters? *(recommendation changed, finding 29)* | **B** Fields of `cleaning_procedures`, taken from the cleaning validation report; "not established" is a finding | A company parameters per procedure (graph; see G2) | CL-02, CL-03, CL-04 |
| D24 | Clean hold time exceeded, then the equipment re-cleaned (not used) *(new, finding 5)* | **A** Only use after an exceeded clean hold is a finding | B every exceeded hold | CL-03 |
| D25 | Cleaning verification instead of validation (A15 10.3); equipment scope *(new, finding 11)* | **A** Acceptable when validated for the product and the item (`validated_item_ids`), or when the cleaning was verified analytically | B validation only | CL-01, CC-04 |
| D18 | Cleaning runs of the validation itself | **A** Excluded from the routine checks | B included | CL-01–04, CC-04 |

### 5. Cleaning limits (company method)

| Id | Question | Recommended (implemented) | Alternatives | Affects |
|---|---|---|---|---|
| D12 | Keep the formulas that have no regulatory source? | **A** Executable as company method CM-1, labelled as such | B compare results with the recorded company limit only · C drop the module | CM-01, CM-02 |
| D27 | Where do PDE, batch size and daily dose live? *(new, finding 16)* | **A** Once per product in `products[]`, consistent by construction | B per limit record, with a consistency check | CM-01, CM-02, CM-03 |
| D26 | No recorded limit for a PDE-based pair *(new, finding 14)* | **A** A finding in CM-01; CM-02 applies the calculated limit and reports `limit_source: calculated` | B no finding · C results not evaluated | CM-01, CM-02 |
| D17 | Macromolecules and peptides inactivated by cleaning (A15 10.6.1, HBEL 5.3) *(reworded, blocker 3)* | **A** No PDE calculation, but a recorded company limit is required. Without one, the limit and every result against it are findings, never silently accepted | B always a PDE-based limit | CM-01, CM-02 |
| D28 | Results below the LOQ *(new, finding 17)* | **A** Compared at the LOQ (corrected for recovery). Findings have distinct suffixes: `/no_limit`, `/exceeds`, `/loq`. A below-LOQ result gives only `/loq`; a measured result can give `/exceeds` and `/loq`. A measured value below the LOQ is invalid input | B below LOQ counts as zero · C company reports a value (v0.1.0) | CM-02 |
| D13 | Recovery correction | **A** Divide by recovery; above 100 % counts as 100 % | B uncapped · C no correction | CM-02 |
| D14 | Rounding | **A** F2 rounded down to 3 significant figures, then F4/F5 rounded down again (double rounding). The decision uses the rounded sample limit; results stay exact (R1–R5) | B decision on exact limits, rounding for display only · C significant figures as a company parameter | CM-01, CM-02 |
| D15 | Decimal inputs | **A** JSON strings with at most 9 + 6 digits; JSON numbers are invalid | B JSON numbers | CM-01, CM-02, CL-06 |
| D16 | Limit set after a product is added to a train | **A** One limit per ordered product pair | B one worst-case limit per train | CM-03 |

### 6. Severity

| Id | Question | Recommended (implemented) | Alternatives | Affects |
|---|---|---|---|---|
| D19 | Which checks report non-compliance, and which only a recommendation (as branch 2, D2 = B)? *(reframed in v0.2.0; CM-03 added in v0.3.0)* | **B** Interpretations, the whole cleaning limit module and analyst-added parameters are recommendations: QS-05, QS-06, CL-06, CM-01, CM-02, CM-03. OV-01 is mixed. All others mandatory, each with a stated reason (`conventions.severity` S5) | A all mandatory · C all recommendations · D as B, but the cleaning limit module mandatory once CM-1 is approved as the company's SOP | QS-05, QS-06, CL-06, CM-01, CM-02, CM-03, OV-01 |

The v0.1.0 text claimed that QS-02 and PV-03 rest only on FDA guidance. That was wrong: they also rest on A15 2.2, 2.4, 2.8 and 5.21, and stay mandatory under A, B and D.

Why some checks shaped by a gate decision stay mandatory (S5): a decision that fixes an anchor date or a representation does not turn a stated obligation into an interpretation.

| Requirement | Obligation stated in |
|---|---|
| QS-01 | the order is stated as the norm ("normally", A15 3.10, 3.13), with the conditional release stated in A15 2.10; its mandatory reading is decision D1 |
| PV-01 | release after validation, or pre-defined concurrent release (A15 5.3, 5.14, 5.16) |
| CC-08 | requalification after a change (A15 11.4); D22 only fixes the date (see G6) |
| CL-02, CL-03, CL-04 | hold times and campaign length are defined and form the basis of validation (A15 10.8, 10.9), so "not established" is a finding |

## Questions on the graph and scope (gate 2 also decides these)

| Id | Question | Recommendation |
|---|---|---|
| G1 | Acceptance criterion 8 says "every formula cites its source". CM-1 has no regulatory source. Amend it to "every formula cites its source or is labelled a company method approved at gate 2"? | Yes. The project manager amends the graph; the analyst does not edit it |
| G2 | Acceptance criterion 3 lists the cleaning hold times as company parameters. If D11 = B they become export fields. Amend criterion 3 accordingly? | Yes, together with D11 |
| G3 | Confirm the deliberate non-checks in `conventions.not_checked`: N1 open process deviations at release · N2 pre-definition of market release of validation batches, and validation batches made before validation start · N3 frequency of confirming manual cleaning (A15 10.15) · N4 campaign duration in time · N5 use of items outside processes after a change · N6 how long verification may replace validation · N7 cleaning agent limits, surrogate parameters, test method validation · N8 deviations at PPQ report approval (FDA-PV IV.C.4), the process counterpart of QS-03 | Confirm. Each can become a check in a later version |
| G4 | Annex 15 section 11 (change control) is included although the N1 task said "sections 1–10" | Keep it: the gate 1 graph cites it |
| G5 | FDA-PV sections I–III and VII (analytical methods) are outside scope | Confirm, or add VII to A15-TM-01 |
| G6 | Severity of CM-03 (pair-wise limit matrix) and CC-08 (requalification before use after a change) | CM-03 recommendation, like the rest of the cleaning limit module (implemented). CC-08 mandatory, because A15 11.4 requires the requalification; only its anchor date is a choice (implemented) |

## Question for Steven (practice)

**Q1. Daily dose of biologics (IC-09).** For a product not dosed daily (for example a mAb every 2 weeks), which "maximum daily dose" should the company supply?

- **Recommended:** the highest dose given on one day of administration, in mg, on the same mass basis as the batch size.
- **Alternative:** add a dose and a dosing interval, and let the register divide. This gives a lower daily dose and therefore a higher MACO, which is less conservative.

## Company parameters (no defaults)

| Parameter | Type | Used by | Origin |
|---|---|---|---|
| `requalification_interval_days_by_class` | mapping equipment class → days | A15-RQ-01 | graph, acceptance criterion 3 |
| `cpv_review_interval_days` | days | A15-OV-02 | graph, candidate table |
| `min_cleaning_validation_runs` | integer | A15-CL-05 | graph, acceptance criterion 3 |
| `min_recovery_percent` | integer | A15-CL-06 | added by analyst (A15 10.12) |

The hold-time and campaign parameters of v0.1.0 are removed: under D11 = B they are export fields. A mapping parameter that lacks a key the rule needs gives `parameter_missing`, the same as a null parameter (V8).

## Open items

| Item | What | Proposal |
|---|---|---|
| O1 | Every extract row is "not verified verbatim": the official hosts are blocked for the shell | Attach the PDFs, or allow `health.ec.europa.eu`, `www.ecfr.gov`, `www.fda.gov` and `www.ema.europa.eu` |
| O3 | CM-1 needs exact arithmetic: rational numbers, or a decimal with at least 100 digits (R1). FEEL decimals have 34 | Flag in the N5 brief (helper function) |
| O5 | `checks/check_register_annex15.py` is not yet in CI or the README | Project manager |
| O6 | QA round 3 done on v0.3.0; v0.3.1 repairs it | Final QA confirmation before gate 2 |
| O7 | R3-3: V17 forbids a combined OQ+PQ stage at item level, whatever the cycle; whether it should apply per cycle (for example a post-change cycle that combines OQ and PQ) | Deferred to N3 (export model and fixtures) |

## What approval means

Steven chooses an option for D1–D28 and answers G1–G6 and Q1. The regulatory analyst then does the following in one pass, checked in code:

- record the choices in `conventions.decisions` (`chosen`, date, `decided_by`)
- set the status to `approved_gate_2`
- apply any option that differs from the recommended one

After that, nodes N3 to N6 start.

## Decision (2026-12-17)

Steven approved gate 2 and chose the recommended option for every decision and question. The decisions are recorded in `register/annex15.yaml` v0.4.0, `conventions.decisions`: `chosen`, `date` 2026-12-17, `decided_by` Steven. Status is `approved_gate_2`. No rule changed: the rules already implemented these options, and the requirements are identical to v0.3.1.

| Id | Chosen |
|---|---|
| D1 | A: early start only with a combined document or an approved conditional release |
| D2 | A: PQ unless `pq_required: false` |
| D3 | A: only open critical deviations block GMP use |
| D4 | C: critical deviations closed by report approval; major and minor closed or justified |
| D5 | A: requalification or periodic evaluation resets the interval; `last_requalification_date` authoritative |
| D6 | A: responsible persons approve every change before implementation; quality unit also for procedure changes |
| D7 | A: revalidation need per affected object (impacts) |
| D8 | A: concurrent decision approved on or before `manufactured_on` |
| D9 | A: CPV plan mixed (none = mandatory finding; late = recommendation finding) |
| D10 | B: as-left pass covers the execution; as-found fail without impact assessment is a finding |
| D11 | B: validated hold times and campaign length are export fields |
| D12 | A: cleaning limit formulas executable as company method CM-1 |
| D13 | A: recovery correction, capped at 100 % |
| D14 | A: double round-down to 3 significant figures; decision against the rounded sample limit |
| D15 | A: decimals as JSON strings (9 + 6 digits) |
| D16 | A: one limit per ordered product pair |
| D17 | A: inactivated macromolecules need a recorded company limit; otherwise findings |
| D18 | A: cleaning validation runs excluded from routine checks |
| D19 | B: recommendation for QS-05, QS-06, CL-06, CM-01, CM-02, CM-03; OV-01 mixed; others mandatory |
| D20 | A: qualification cycles; partial requalification and post-change cycles allowed |
| D21 | A: PQ with process validation, including sub-option A (concurrent PPQ releases do not count as first commercial release; CC-08 skips them) |
| D22 | A: requalification approved before the first batch after implementation |
| D23 | A: concurrent release of revalidation batches allowed, with the PV-01 logic |
| D24 | A: only use after an exceeded clean hold is a finding |
| D25 | A: analytical cleaning verification accepted when not covered by validation |
| D26 | A: missing recorded limit is a finding; CM-02 applies the calculated limit |
| D27 | A: products table |
| D28 | A: below-LOQ results compared at the LOQ; LOQ above the sample limit is a finding |

| Question | Chosen |
|---|---|
| G1 | Amend acceptance criterion 8 to "cites its source or is labelled a company method approved at gate 2" (the project manager amends the graph) |
| G2 | Amend acceptance criterion 3: hold times are export fields (the project manager amends the graph) |
| G3 | Deliberate non-checks N1–N8 confirmed |
| G4 | Annex 15 section 11 stays in scope |
| G5 | FDA-PV sections I–III and VII stay out of scope |
| G6 | CM-03 recommendation; CC-08 mandatory |
| Q1 | The maximum daily dose of a product not dosed daily is the highest dose given on one day of administration (recorded in IC-09) |

Open items carried forward:

| Item | What |
|---|---|
| O1 | Closed 2026-12-18: every extract row verified against `source/official/` (docs/verbatim-check-annex15.md), corrections applied in v0.4.2 |
| O3 | DMN (N5) needs a helper for exact rational arithmetic (R1) |
| O7 | R3-3: V17 applies at item level; whether it should apply per cycle is decided in N3 |

## Decisions after gate 2 (N3 export design, 2026-12-17)

N3 raised points that the register did not settle. Steven decided D29–D31 on 2026-12-17. They are recorded in `register/annex15.yaml` v0.4.1; the status stays `approved_gate_2`. D32 is open: recommendation A; until it is decided, no constraint applies (C).

| Id | Question | Decision | Alternatives | Affects |
|---|---|---|---|---|
| D29 | Does V17 (no combined OQ+PQ stage when PQ is done with process validation) apply to every cycle? | **A** Only to the initial cycle. Requalification and post-change cycles may combine OQ and PQ in one stage | B every cycle (v0.4.0) | QS-04, PV-02 |
| D30 | Which PPQ batches does `first_commercial_release` exclude? | **A** Only PPQ batches released under an approved concurrent decision, that is before the process validation report approval. PPQ batches released after the report count | B every PPQ batch with an approved concurrent decision (v0.4.0) | QS-04 |
| D31 | In CC-08, which concurrent decision lets a PPQ batch be skipped? | **A** Only a decision on a process impact of the same change (confirmed, no change). The process-level date does not count | B also the process-level `concurrent_validation_approved_date` | CC-08 |
| D32 | Order of `conditional_release_date` relative to the stage's own dates *(open, not decided)* | **A** (recommended) Not null only if execution has started; start ≤ conditional release ≤ report approval. A15 2.10 allows a conditional release while some criteria are still open, so it need not wait for the end of execution, but it makes no sense after the report is approved | B end of execution ≤ conditional release ≤ report approval · C no constraint (current) | QS-01 |

Clarity fixes in v0.4.1 (no rule change):

- `validated_item_ids` must exist in `items[].item_id` (checked by V10).
- `cycle_id` is scoped to the item; several stages share one cycle id.
- V16 ignores superseded stages, so an initial qualification redone under a new cycle id, with the old stages superseded, is valid.
- `conditional_release_date` refers to open decision D32.

## Decisions after gate 2 (verbatim check and N5/N6, 2026-12-18)

Steven decided D33 on 2026-12-18, together with applying all corrections of the verbatim check of the extract (`docs/verbatim-check-annex15.md`) and adding a Strength column to the extract. Recorded in `register/annex15.yaml` v0.4.2; the status stays `approved_gate_2`.

| Id | Question | Decision | Alternatives | Affects |
|---|---|---|---|---|
| D33 | V8: a key of a mapping parameter that the rule does not need has the value null (for example a class in `requalification_interval_days_by_class` that no item in GMP use has) | **A** Ignore it. A needed key with null still counts as lacking (`parameter_missing`, unchanged) | B `invalid_input` | RQ-01 |

Re-assessment of the executable requirements after the verbatim check (Steven, 2026-12-18), recorded in v0.4.3. No rule, severity or outcome changed.

| Id | Question | Decision | Alternatives | Affects |
|---|---|---|---|---|
| D34 | PV-03 (protocol approved before process validation starts) is mandatory, but A15 5.21 only says a protocol should be prepared and the FDA sentence is a recommendation | **A** Mandatory. A15 2.2 (documents approved) and A15 2.7 ("the approved protocol during execution") are added to the source, and the interpretation states the reading | B recommendation (D19) | PV-03 |
| D35 | FDA-PV IV.D requires quality unit approval before a planned process change; D6 limits quality unit approval to procedure changes | **A** Keep D6. A planned change to the process counts as a change to production and process control procedures (211.100(a)), so the export marks it `procedure_change = true` | B widen CC-09 to every change with a process impact | CC-09 |

Also in v0.4.3: PV-01 cites A15 5.17 and the glossary term concurrent validation, on which its concurrent release reading rests. New deliberate non-checks (`conventions.not_checked`): N9 assessment of concurrently released lots after a negative PPQ finding (FDA-PV V) · N10 investigation of results above a cleaning alert limit and repeated excursions (HBEL-QA Q6) · N11 impact of a change on the control strategy (A15 Principle).

Extract changes in v0.4.2 (no rule changed): A15-SC-03 cites HBEL 4.1 instead of HBEL 4 (a heading without text); A15-PV-03 also cites FDA-PV IV.C.4, where the sentence on starting PPQ only after protocol approval is. 21 CFR 211.22(c) and 211.100(b) stay out of scope.

Next: N3 (export model and fixtures), then N4–N6 in parallel.
