# GMP as code — GMP regulations as executable rules

This project turns defined parts of the GMP regulations into a requirements register, executable decision rules and test cases. Every outcome can be traced back to the paragraph it comes from. **Branch 1** covers cleanroom classification and environmental monitoring (EU GMP Annex 1). **Branch 2** checks a computerised system's configuration export against EU GMP Annex 11 and 21 CFR Part 11 (built, verified and released on 2026-12-17). **Branch 3** checks a site's validation status export against EU GMP Annex 15, 21 CFR 211, the FDA process validation guidance and the EMA HBEL guideline, including cleaning limit calculation (built, verified and released on 2026-12-18).

[![checks](https://github.com/steeen/GMP-as-code/actions/workflows/checks.yml/badge.svg)](https://github.com/steeen/GMP-as-code/actions/workflows/checks.yml)

![Project status](docs/status.svg)

**New to GMP or to software?** [docs/how-the-rules-work.md](docs/how-the-rules-work.md) explains, with worked examples, how a sentence of a regulation becomes a checked rule and how to read the decision tables.

**Looking for the code behind a rule?** [docs/logic-index.md](docs/logic-index.md) lists every requirement per branch and topic, with one-click links to its paragraph, its DMN decision tables (also as [readable tables](docs/decision-tables/), no XML), its Python reference function and its test cases.

**Start here:** [docs/overview.md](docs/overview.md) explains the project in one minute, with an intuitive picture, the GMP hierarchy and a map of which regulation covers which part of pharmaceutical production (also as [PDF](docs/overview.pdf)).

| Document | Contents |
|---|---|
| [Overview](docs/overview.md) | Summary, intuitive explanation, regulatory map, roadmap |
| [How the rules work](docs/how-the-rules-work.md) | For non-specialists: from a sentence of the regulation to a checked result, two worked examples, what the outcomes mean, why the results can be trusted |
| [Logic index](docs/logic-index.md) | Generated: per branch and topic, every requirement with links to its paragraph, DMN decisions, reference function and cases; also from paragraph to requirement. Every DMN decision table as a readable table in [docs/decision-tables/](docs/decision-tables/) |
| [Status tables](docs/overview-status.md) | Generated: domains, references, requirements, regulatory watch |
| [Explanation of branch 1](docs/explanation.md) | Annex 1, interpretation choices, technical design ([PDF](docs/explanation.pdf)) |
| [Explanation of branch 2](docs/explanation-annex11.md) | Annex 11 and Part 11, checking a configuration export, gate decisions, limits ([PDF](docs/explanation-annex11.pdf)) |
| [Branch 2 verification report](docs/annex11-verification-report.md) | Generated: per requirement the paragraph, severity, cases, comparison result and gate decisions |
| [Explanation of branch 3](docs/explanation-annex15.md) | Annex 15, 21 CFR 211, FDA process validation and EMA HBEL: qualification cycles, process validation, change control, cleaning validation, cleaning limits with a worked example, gate decisions, non-checks ([PDF](docs/explanation-annex15.pdf)) |
| [Branch 3 verification report](docs/annex15-verification-report.md) | Generated: per requirement the paragraph, severity, cases, comparison result and gate decisions; decisions, non-checks and the cleaning limit example cross-checked against both implementations |
| [Branch 3 verbatim check](docs/verbatim-check-annex15.md) | Word-for-word comparison of the branch 3 extract with the official texts in `source/official/`, with the corrections Steven approved |
| [Ambiguities](docs/ambiguities.md) | Generated: every point where the regulations are vague, silent or open to interpretation, with the source paragraph, the decision or interpretation taken, and where it is implemented |
| [Legislation guide](docs/legislation.md) | The GMP laws, rules and guidance covered, current status and coming changes |
| [Agent workflow](docs/agent-workflow.md) | How branches are built by AI agents under a project manager, with human gates |
| [Glossary](docs/glossary.md) | Every identifier used in the code |

![Project structure](docs/overview.svg)

> This is a learning and demonstration project, not a validated GxP system. It does not replace the source text, the Contamination Control Strategy or the judgement of QA.

## Scope

### Branch 1: EU GMP Annex 1 (2022)

| Requirement | Subject | Source | Executable |
|---|---|---|---|
| A1-CLS-01 | Classification by total particles (Table 1) | §4.27 | yes |
| A1-QUAL-01 | Microbial limits during qualification (Table 2) | §4.31 | yes |
| A1-REQ-01 | Maximum requalification interval (6 / 12 months) | §4.32 | yes |
| A1-CU-01 | Clean-up to at-rest limits (< 20 min, guidance value) | §4.29 | yes |
| A1-EM-01 | Monitoring total particles: action limit and alert level (Table 5) | §9.9, 9.10, 9.15 | yes |
| A1-EM-02 | Monitoring viable contamination (Table 6) | §9.9, 9.10, 9.30 | yes |
| A1-EM-03 | Follow-up after an excursion | §9.13 | yes |
| A1-EM-04 | Series of low ≥ 5 µm counts in grade A | Table 5, note 2 | yes, with a company parameter |
| A1-EM-05 | Setting and reviewing alert and action levels | §9.9, 9.10 | no: open norm |
| A1-EM-06 | Trend monitoring | §9.11 | no: open norm |
| A1-EM-07 | Continuous monitoring of grade A with alarms | §9.17 | no: system requirement |

The full chain requirement → paragraph → rule → test cases → result is in [`traceability.csv`](traceability.csv).

### Branch 2: EU GMP Annex 11 (2011) and 21 CFR Part 11

90 requirements from 72 paragraphs (`register/annex11_part11.yaml` v0.2.3), checked against a vendor-neutral configuration export.

| Area | Requirements | Executable | Examples of what is checked |
|---|---|---|---|
| Validation | CS-VA-01 to 12 | 2 | Application validated, infrastructure qualified (A11 P2) |
| Data, backup, record copies | CS-DA, CS-BK, CS-RC | 6 | Second-person check of critical manual entries (A11 6), backup interval and restore test (A11 7.2), printouts (A11 8) |
| Audit trail and time | CS-AT-01 to 09, CS-TM-01 to 03 | 12 | Audit trail on for GMP records, cannot be edited, records who/what/when/old/new, reviewed in time (A11 9, P11 11.10(e)) |
| Change control and periodic review | CS-CC, CS-PR | 2 | Every change has a change control reference (A11 10); periodic evaluation in time (A11 11) |
| Access control, user ids and passwords | CS-AC-01 to 09, CS-PW-01 to 10 | 14 | Access matches approval, no shared accounts with write rights, lockout, password rules, periodic credential check (A11 12, P11 11.300) |
| Electronic signatures | CS-ES-01 to 17 | 10 | Name, date and time, meaning shown; signature linked to record; two components (P11 11.50, 11.70, 11.200) |
| Batch release | CS-BR-01, 02 | 2 | Only Qualified Persons release, with an electronic signature (A11 15) |
| Scope, risk, personnel, suppliers, incidents, continuity, archiving, open systems, documentation | CS-SC, RM, PE, SU, IN, BC, AR, OS, DC | 0 | Not executable: process requirements and open norms, left to QA with a written reason |

Total: 48 executable (41 mandatory, 6 recommendation, 1 mixed), 42 not executable. Company choices (10 parameters such as password length or review intervals) have no default. Per requirement detail: [verification report](docs/annex11-verification-report.md); chain paragraph → requirement → DMN decision → reference function → case ids: [`traceability_annex11.csv`](traceability_annex11.csv).

### Branch 3: EU GMP Annex 15 (2015), 21 CFR 211, FDA process validation (2011), EMA HBEL (2014)

103 requirements from 187 paragraphs (`register/annex15.yaml` v0.4.3), checked against a validation status export.

| Area | Requirements | Executable | Examples of what is checked |
|---|---|---|---|
| Qualification and requalification | A15-QS-01 to 11, A15-RQ-01, 02 | 7 | IQ, OQ, PQ in order within a cycle (A15 3.10, 3.13); protocol approved before execution (A15 2.2); qualified before GMP use; instruments in calibration (A15 3.9, 211.68(a)); requalification within the class interval (A15 4.1) |
| Process validation and continued process verification | A15-PV-01 to 17, A15-OV-01 to 04 | 5 | Batch released only on approved validation or a pre-defined concurrent decision (A15 5.14, 5.16, FDA-PV V); CPV plan approved and data reviewed in time (A15 5.29, 5.31) |
| Cleaning validation | A15-CL-01 to 20 | 6 | Procedure validated for the product and item, or verified (A15 10.1, 10.3); dirty and clean hold times and campaign length within validated maxima (A15 10.8, 10.9); validation runs and recovery (A15 10.12, 10.13) |
| Cleaning limits (company method CM-1) | A15-CM-01 to 06 | 3 | MACO and limit per cm² from the PDE, sample limit per swab or rinse, recovery-corrected result against the limit, limit for every product pair on a shared train (A15 10.6, EMA HBEL) |
| Change control | A15-CC-01 to 10 | 6 | Impact assessed and change approved before implementation (A15 11.4, 11.5); quality unit approval of procedure changes (211.100(a)); revalidation or requalification approved before batches or use |
| Scope, organisation, documentation, transport, packaging, utilities, test methods, US equipment sections | A15-SC, OP, DO, TR, PK, UT, TM, EQ | 0 | Not executable: protocol content, risk assessments and open norms, left to QA with a written reason |

Total: 27 executable (20 mandatory, 6 recommendation, 1 mixed), 76 not executable. Four company parameters (requalification interval per equipment class, CPV review interval, minimum cleaning validation runs, minimum recovery) have no default. No regulation states a MACO formula, so the cleaning limit formulas are a company method approved at gate 2 (D12) and report recommendations only. Per requirement detail: [verification report](docs/annex15-verification-report.md); chain paragraph → requirement → DMN decision → reference function → case ids: [`traceability_annex15.csv`](traceability_annex15.csv).

## Structure

```
source/        extracts of the regulations per branch, limit tables, and verbatim official texts in source/official/
register/      requirements register: source, type and exact rule per requirement (structure based on NIST OSCAL)
rules/         DMN 1.3 decision tables, run with pyDMNrules       (implementation 1)
reference/     independent implementation in plain Python          (implementation 2)
tests/         generators, fixtures and test cases with expected outcome (241 for branch 1, 1510 for branch 2, 2660 for branch 3)
checks/        check scripts and the comparison of both implementations
docs/          overview, explanation, agent workflow, glossary; roadmap.yaml drives the generated pictures
tools/         generators for the overviews and diagrams
.github/       CI: every push reruns all checks and verifies the overviews are current
graph.md       index of the branch graphs in graphs/ (work plans as nodes with checks)
.claude/agents/ subagent definitions for the agent workflow
checks.md      verdict and evidence per check
progress.md    progress, decisions and open items
```

The DMN files can be opened in [Camunda Modeler](https://camunda.com/download/modeler/) or at [demo.bpmn.io](https://demo.bpmn.io/dmn). Someone from QA can read the limits and the decision logic directly in them.

## Why two implementations

The DMN rules and the Python reference were built independently of each other, each from the register only. Both must give the expected outcome on every test case. An error in one of them becomes visible this way, as a mutation test confirmed (see `checks.md`).

## The regulatory text next to the code

In all three branches every DMN decision and rule row, and every reference rule function, carries its source paragraph ids, the obligation strength and extract text of each paragraph, its verification status against `source/official/`, and the ids of the gate decisions, interpretations or company methods that shaped it, each flagged as such. This prose is generated from the register and the extract (`rules/generate_dmn.py`, `rules/generate_annex11_dmn.py`, `rules/generate_annex15_dmn.py`; `reference/gen_annex1_docs.py`, `reference/gen_annex11_docs.py`, `reference/gen_annex15_docs.py`), never typed, and a test per branch fails when it is missing or out of date. Branch 3 was built this way; branches 1 and 2 were retrofitted on 2026-12-23 without any change to the logic: the DMN files are identical once the descriptions are removed, the reference modules are identical once the docstrings are removed, and the comparison files `checks/comparison.csv` and `checks/comparison_annex11.csv` are byte-identical.

## Running

Requires Python 3.11 or later.

```bash
pip install -r requirements.txt

python checks/check_register.py        # N1 + N2: tables and register
python checks/check_register_annex11.py  # branch 2: Annex 11 / Part 11 register
python checks/check_register_annex15.py  # branch 3: Annex 15 register
python checks/check_official_texts.py     # verbatim official texts: checksums
python checks/check_extracts_official.py  # extracts and Annex 1 tables against the verbatim texts
python tests/validate_fixtures_annex11.py  # branch 2 N3: configuration fixtures
python checks/check_annex11_cases.py      # branch 2 N4: test cases and coverage
python checks/compare_annex11.py          # branch 2 N7: DMN vs reference vs expected
python checks/traceability_annex11.py     # branch 2 N8: traceability matrix
python tests/validate_fixtures_annex15.py  # branch 3 N3: validation status fixtures
python checks/check_annex15_cases.py      # branch 3 N4: test cases and coverage (a few minutes)
python checks/compare_annex15.py          # branch 3 N7: DMN vs reference vs expected (a few minutes)
python checks/traceability_annex15.py     # branch 3 N8: traceability matrix
python tools/verification_report.py --check  # branches 2 and 3 N8: verification reports complete and current (--branch 2 or 3 for one)
python tests/generate_cases.py         # N3: regenerate the test cases
python checks/check_cases.py           # N3: coverage of the test cases
python checks/compare.py               # N6: DMN vs reference vs expected
python checks/traceability.py          # N7: traceability matrix
python tools/build_ambiguities.py --check  # ambiguities document current with the registers and implementations
cd rules && python -m pytest -q; cd ..   # DMN smoke tests (all branches)
cd reference && python -m pytest -q; cd ..  # reference tests (all branches)
python tools/build_overview.py         # regenerate the overviews (CI checks they are current)
python tools/build_logic_index.py      # regenerate docs/logic-index.md and docs/decision-tables/ (CI checks they are current)
```

Calling a decision:

```python
import sys; sys.path.insert(0, "rules")
from dmn_engine import evaluate

evaluate("monitoring_particles",
         {"grade": "B", "state": "in_operation", "size": "0.5",
          "concentration": 120000, "alert_level": 100000})
# {'outcome': 'alert_excursion'}

evaluate("follow_up", {"outcome": "action_excursion"})
# {'actions': ['root_cause_investigation', 'batch_impact_assessment', 'capa']}
```

## Limitations

- The limit values in `source/tables.yaml` are checked in code against the verbatim Annex 1 text in `source/official/` (`checks/check_extracts_official.py`); the grade A row of Tables 2 and 6 ("no growth") was confirmed on a rendering of the PDF pages (see `checks.md`).
- Company choices remain inputs: alert levels, stricter action limits, limits for grade D in operation, and the threshold for "consecutive counts". They are never filled in silently.
- Open norms (trend analysis, setting alert levels) are in the register for traceability but are not executed.
- The extracts summarise each paragraph in our own words. In all three branches every extract row is verified against the verbatim texts in `source/official/` and records the strength of the wording (must, should, may, recommendation); paragraph ids, quoted passages and strengths are checked in code. For branches 1 and 2, 20 summary deviations found on 2026-12-23 (11 in Annex 1, 9 in Annex 11 and Part 11; `checks/extract_review.md`, Part 3) await Steven's decision and are not applied; no limit value, paragraph id or quote is affected. Branch 3: see [the verbatim check](docs/verbatim-check-annex15.md). In branch 3 the cleaning limit formulas are a company method, not regulation (decision D12).

## Source

EudraLex Volume 4, Annex 1: Manufacture of Sterile Medicinal Products, version 22-08-2022. [Official PDF](https://health.ec.europa.eu/document/download/e05af55b-38e9-42bf-8495-194bbf0b9262_en?filename=20220825_gmp-an1_en_0.pdf).
