# GMP as code — explanation of branch 1: EU GMP Annex 1

This document explains what the project does. It covers three things: what Annex 1 says about cleanroom classification and environmental monitoring, how that text was translated into decision logic, and how the whole works technically and checks itself.

![Project overview](overview.svg)

> Learning and demonstration project, not a validated GxP system. It does not replace the source text, the Contamination Control Strategy or the judgement of QA.

Branch 2 (EU GMP Annex 11 and 21 CFR Part 11, checked against a system configuration export) has its own explanation: [explanation-annex11.md](explanation-annex11.md). Branch 3 (EU GMP Annex 15, 21 CFR 211, FDA process validation and EMA HBEL, checked against a validation status export) has its own explanation: [explanation-annex15.md](explanation-annex15.md).

## 1. The legislation

### Legal position

EU Directive 2017/1572 requires manufacturers of medicinal products to apply GMP. EudraLex Volume 4 is the guideline that sets out what that means in practice. **Annex 1** is the part for sterile products. The revised version of 22 August 2022 has applied since 25 August 2023.

The central idea of the revision is the **Contamination Control Strategy (CCS)**: each company justifies how it controls contamination. The tables in Annex 1 are the outer limits of that strategy, not the whole story.

### Grades and states

| Grade | Where | Example |
|---|---|---|
| A | Critical zone, product or sterile surfaces are exposed | Filling, stoppering |
| B | Background around grade A for aseptic preparation | Cleanroom around the isolator or RABS |
| C, D | Less critical steps | Preparing solutions, washing components |

Each grade is assessed in two states: **at rest** (the installation is running, without people or activity) and **in operation** (normal work).

### Two moments, hence two pairs of tables

| | Chapter 4: qualification | Chapter 9: monitoring |
|---|---|---|
| Question | Can the room achieve the grade? | Does it keep achieving it, day after day? |
| Total particles | Table 1 (§4.27) | Table 5 (§9.15) |
| Viable contamination | Table 2 (§4.31) | Table 6 (§9.30) |
| Frequency | Requalification: A and B every 6, C and D every 12 months (§4.32) | Continuous for grade A (§9.17), otherwise per plan |

A notable difference: for particles ≥ 5 µm in grade A, Table 1 says "not specified", while Table 5 for monitoring does give a limit of 29 per m³. Large particles are an early sign of a problem during monitoring, such as a leaking filter or an operator too close to the product.

### Alert and action (§9.9–9.13)

- **Action limits:** Tables 5 and 6 give the maximum. A company may apply stricter limits.
- **Alert levels:** set by the company itself, based on qualification data and trends. Annex 1 gives no number for them.
- **Action excursion:** root cause investigation, impact assessment (including the batches made between monitoring and reporting) and CAPA.
- **Alert excursion:** review and follow-up.
- **Grade A microbiology:** "no growth". Any colony leads to an investigation.

## 2. From text to logic

Translating the text required choices that the text does not make explicit. In a company, QA would have to approve exactly these choices.

| Text in Annex 1 | Translated as | Reason |
|---|---|---|
| "Maximum permitted" | ≤ limit = compliant | A maximum may be reached |
| "No growth" | limit 0, any count ≥ 1 is an excursion | Literal meaning |
| "Not specified" (footnote a) | outcome `no_limit_ccs` | Optional: only if the CCS or trends call for it |
| "Not predetermined" (footnote b) | outcome `limit_not_set`, unless a company limit is given | The manufacturer **must** set a limit itself |
| "6 months", "12 months" | calendar months; if the day does not exist, the last day of that month | Annex 1 does not define it: interpretation |
| "Consecutive or regular" low counts ≥ 5 µm in grade A | only the consecutive pattern is executable, with a threshold as company parameter | "Regular" is an open norm and remains a judgement by QA |

The difference between footnote (a) and (b) shows why formalising is useful. In the table both look like an empty cell, but legally they mean different things. Code forces you to make that difference explicit.

### What is not executable

Three requirements are in the register without an executable rule. They are there for complete traceability.

| Requirement | Why not executable |
|---|---|
| A1-EM-05: setting alert and action levels | Company choice; passed to the rules as a parameter |
| A1-EM-06: trend monitoring | Calls for a periodic trend analysis; only the consecutive pattern is in A1-EM-04 |
| A1-EM-07: continuous monitoring of grade A | System requirement for the monitoring system, to be verified during its qualification |

## 3. Technical design

### Layers

```
source/tables.yaml    what Annex 1 says (data only)
register/annex1.yaml  what the rule means (specification, ≈ URS)
rules/*.dmn           execution in DMN decision tables (implementation 1)
reference/annex1.py   independent execution in Python (implementation 2)
tests/cases.yaml      241 cases with expected outcome (≈ OQ)
checks/               comparison and traceability matrix
```

The limit values live in one place (`source/`). The DMN files were generated from them, and a test checks that the numbers stay equal. The Python reference reads them directly.

### DMN

DMN (Decision Model and Notation) is a standard of the Object Management Group for decision tables. Someone from QA can read the tables without programming knowledge, for example in Camunda Modeler or at [demo.bpmn.io/dmn](https://demo.bpmn.io/dmn). The project uses two kinds of tables:

- **UNIQUE:** exactly one row may match. This is how the Annex 1 tables were rebuilt: one row per cell.
- **FIRST:** the first matching row wins, from top to bottom. This is how the order of steps from the register was built.

The engine is [pyDMNrules](https://pypi.org/project/pyDMNrules/). Python only does what is awkward in a decision table: validating the inputs, adding a number of months to a date and finding the longest series of counts.

### The regulatory text next to the code

Every DMN decision table and rule row, and every rule function in `reference/annex1.py`, carries the text it implements: the requirement id, each source paragraph with its strength (for example 9.30 `[should]`), its verification status against `source/official/annex1_2022.txt` and its extract text, the table notes the register cites (for example Table 6 footnote (c)), and a basis flag (`regulation text as written`, or `interpretation` where an open norm is made concrete, as the company threshold of A1-EM-04). An inspector reading a rule row sees the paragraph next to it. The prose is generated by `rules/generate_dmn.py` and `reference/gen_annex1_docs.py` from the register, `source/annex1_extract.md` and `source/tables.yaml`, never typed; `rules/test_smoke.py` and `reference/test_annex1.py` fail when it is missing or out of date. It was added on 2026-12-23 without changing the logic: the DMN files are identical once the descriptions are removed, and the comparison file `checks/comparison.csv` is byte-identical.

### Example: one measurement from start to finish

Grade C, air sample, 51 CFU/m³. The company has an alert level of 50. The decision runs through three linked tables in `rules/a1_em_02_viable.dmn`.

1. **Table 6 – action limit viable** (UNIQUE): the row C + air gives `table_limit = 100`.
2. **Effective action limit** (FIRST):
    - no limit in the table → `no_limit`
    - grade A with an alert level or stricter limit → `invalid_input` (with "no growth" an alert level is meaningless)
    - stricter limit higher than the table limit → `invalid_input` (a company may not be less strict than Annex 1)
    - otherwise → action limit = 100
3. **Monitoring viable** (FIRST):
    - alert level higher than the action limit → `invalid_input`
    - cfu > action limit → `action_excursion`
    - cfu > alert level → **`alert_excursion`**: 51 > 50, so it stops here
    - otherwise → `within_limits`
4. **Follow-up** (§9.13) turns `alert_excursion` into the required action `review_and_follow_up`.

In Python:

```python
import sys; sys.path.insert(0, "rules")
from dmn_engine import evaluate

evaluate("monitoring_viable", {"grade": "C", "method": "air", "cfu": 51, "alert_level": 50})
# {'outcome': 'alert_excursion'}
evaluate("follow_up", {"outcome": "alert_excursion"})
# {'actions': ['review_and_follow_up']}
```

## 4. How the project checks itself

The project is built the way you find in GAMP 5 and Computer Software Assurance (CSA).

| CSV concept | In this project |
|---|---|
| URS | The register: each requirement with its source and exact meaning |
| Configured system | The DMN tables |
| OQ test scripts | 241 test cases with expected outcome: every limit just below, at and just above, plus edge cases |
| Independent verification | A second implementation in Python, built without seeing the DMN version or the test cases |
| Challenge test | Mutation test: a deliberately wrong limit must produce a failure |
| Traceability matrix | `traceability.csv`, generated automatically after every change |
| Validation report | `checks.md`: verdict and evidence per check |

### Result

- Both implementations give the same, expected outcome on all 241 cases.
- The mutation test works: an error in a DMN cell and an error in the source table were both detected.

### Weak spot

If a value in the source table is wrong, all layers agree on it, because they start from the same source. Only a check against the official text catches that. Since 2026-12-17 that check runs in code: `checks/check_extracts_official.py` compares every value in `source/tables.yaml` with the verbatim Annex 1 text in `source/official/annex1_2022.txt` (checksum verified), and a mutation test (11 of 11 caught) shows it notices a changed value. The grade A row of Tables 2 and 6 ("no growth") was confirmed on a rendering of the PDF pages (see `checks.md`).

What remains a reading task is whether each summary in `source/annex1_extract.md` renders its paragraph faithfully. A re-read on 2026-12-23 found 11 summary deviations in the Annex 1 rows, mostly omitted table notes and dropped words such as "appropriate" (`checks/extract_review.md`, Part 3, rows 10 to 20). None changes a limit value or a rule; they await Steven's decision and are not applied.

## 5. In practice

An environmental monitoring system (EMS) would send its measurements to these rules. Every excursion is then classified automatically, and the required actions go straight into the eQMS, with a reference to the paragraph in Annex 1. For that, the whole would first have to be validated as a GxP system itself.

## Source

EudraLex Volume 4, Annex 1: Manufacture of Sterile Medicinal Products, version 22-08-2022. [Official PDF](https://health.ec.europa.eu/document/download/e05af55b-38e9-42bf-8495-194bbf0b9262_en?filename=20220825_gmp-an1_en_0.pdf).
