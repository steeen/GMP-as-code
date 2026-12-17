# GMP as code — GMP regulations as executable rules

This project turns defined parts of the GMP regulations into a requirements register, executable decision rules and test cases. Every outcome can be traced back to the paragraph it comes from. **Branch 1** covers cleanroom classification and environmental monitoring (EU GMP Annex 1). **Branch 2** checks a computerised system's configuration export against EU GMP Annex 11 and 21 CFR Part 11 (built, verified and released on 2026-12-17).

[![checks](https://github.com/steeen/GMP-as-code/actions/workflows/checks.yml/badge.svg)](https://github.com/steeen/GMP-as-code/actions/workflows/checks.yml)

![Project status](docs/status.svg)

**Start here:** [docs/overview.md](docs/overview.md) explains the project in one minute, with an intuitive picture, the GMP hierarchy and a map of which regulation covers which part of pharmaceutical production (also as [PDF](docs/overview.pdf)).

| Document | Contents |
|---|---|
| [Overview](docs/overview.md) | Summary, intuitive explanation, regulatory map, roadmap |
| [Status tables](docs/overview-status.md) | Generated: domains, references, requirements, regulatory watch |
| [Explanation of branch 1](docs/explanation.md) | Annex 1, interpretation choices, technical design ([PDF](docs/explanation.pdf)) |
| [Explanation of branch 2](docs/explanation-annex11.md) | Annex 11 and Part 11, checking a configuration export, gate decisions, limits ([PDF](docs/explanation-annex11.pdf)) |
| [Branch 2 verification report](docs/annex11-verification-report.md) | Generated: per requirement the paragraph, severity, cases, comparison result and gate decisions |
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

## Structure

```
source/        tables and paragraphs from Annex 1 (limit values live only here)
register/      requirements register: source, type and exact rule per requirement (structure based on NIST OSCAL)
rules/         DMN 1.3 decision tables, run with pyDMNrules       (implementation 1)
reference/     independent implementation in plain Python          (implementation 2)
tests/         generators, fixtures and test cases with expected outcome (241 for branch 1, 1510 for branch 2)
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
python tools/verification_report.py --check  # branch 2 N8: verification report complete and current
python tests/generate_cases.py         # N3: regenerate the test cases
python checks/check_cases.py           # N3: coverage of the test cases
python checks/compare.py               # N6: DMN vs reference vs expected
python checks/traceability.py          # N7: traceability matrix
python tools/build_ambiguities.py --check  # ambiguities document current with the registers and implementations
python tools/build_overview.py         # regenerate the overviews (CI checks they are current)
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

- The limit values were taken from the official PDF via web access. The check in code against the PDF itself is still open, as is the confirmation of the grade A row of Tables 2 and 6 (see `checks.md`).
- Company choices remain inputs: alert levels, stricter action limits, limits for grade D in operation, and the threshold for "consecutive counts". They are never filled in silently.
- Open norms (trend analysis, setting alert levels) are in the register for traceability but are not executed.

## Source

EudraLex Volume 4, Annex 1: Manufacture of Sterile Medicinal Products, version 22-08-2022. [Official PDF](https://health.ec.europa.eu/document/download/e05af55b-38e9-42bf-8495-194bbf0b9262_en?filename=20220825_gmp-an1_en_0.pdf).
