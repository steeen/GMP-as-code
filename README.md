# GMP as code — EU GMP Annex 1 as executable rules

This project turns a defined part of EU GMP Annex 1 (2022) into a requirements register, executable decision rules and test cases. Every outcome can be traced back to the paragraph it comes from. This is **branch 1**: cleanroom classification and environmental monitoring.

[![checks](https://github.com/steeen/GMP-as-code/actions/workflows/checks.yml/badge.svg)](https://github.com/steeen/GMP-as-code/actions/workflows/checks.yml)

![Project status](docs/status.svg)

**Start here:** [docs/overview.md](docs/overview.md) explains the project in one minute, with an intuitive picture, the GMP hierarchy and a map of which regulation covers which part of pharmaceutical production (also as [PDF](docs/overview.pdf)).

| Document | Contents |
|---|---|
| [Overview](docs/overview.md) | Summary, intuitive explanation, regulatory map, roadmap |
| [Status tables](docs/overview-status.md) | Generated: domains, references, requirements, regulatory watch |
| [Explanation of branch 1](docs/explanation.md) | Annex 1, interpretation choices, technical design ([PDF](docs/explanation.pdf)) |
| [Agent workflow](docs/agent-workflow.md) | How branches are built by AI agents under a project manager, with human gates |
| [Glossary](docs/glossary.md) | Every identifier used in the code |

![Project structure](docs/overview.svg)

> This is a learning and demonstration project, not a validated GxP system. It does not replace the source text, the Contamination Control Strategy or the judgement of QA.

## Scope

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

## Structure

```
source/        tables and paragraphs from Annex 1 (limit values live only here)
register/      requirements register: source, type and exact rule per requirement (structure based on NIST OSCAL)
rules/         DMN 1.3 decision tables, run with pyDMNrules       (implementation 1)
reference/     independent implementation in plain Python          (implementation 2)
tests/         generator and 241 test cases with expected outcome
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
python tests/generate_cases.py         # N3: regenerate the test cases
python checks/check_cases.py           # N3: coverage of the test cases
python checks/compare.py               # N6: DMN vs reference vs expected
python checks/traceability.py          # N7: traceability matrix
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

EudraLex Volume 4, Annex 1: Manufacture of Sterile Medicinal Products, version 22-08-2022. [Official PDF](https://health.ec.europa.eu/system/files/2022-08/20220825_gmp-an1_en_0.pdf).
