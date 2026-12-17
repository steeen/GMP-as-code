# Glossary: identifiers used in this project

All identifiers are English. This table lists every input field, decision, outcome and action, so the register, the DMN rules, the Python reference and the test cases use exactly the same names.

## Decisions

| Decision | Requirement |
|---|---|
| `classification` | A1-CLS-01 |
| `qualification` | A1-QUAL-01 |
| `requalification` | A1-REQ-01 |
| `clean_up` | A1-CU-01 |
| `monitoring_particles` | A1-EM-01 |
| `monitoring_viable` | A1-EM-02 |
| `follow_up` | A1-EM-03 |
| `grade_a_series` | A1-EM-04 |

## Input fields and values

| Field | Values / type |
|---|---|
| `grade` | `A`, `B`, `C`, `D` |
| `state` | `at_rest`, `in_operation` |
| `size` | `"0.5"`, `"5.0"` (µm, as strings) |
| `concentration` | integer ≥ 0, particles per m³ |
| `company_limit` | optional integer > 0 (classification, cells with footnote b only) |
| `method` | `air`, `settle_plate`, `contact_plate`, `glove_print` |
| `cfu` | integer ≥ 0 |
| `stricter_action_limit` | optional integer ≥ 0 |
| `alert_level` | optional integer ≥ 0 |
| `last_date` | ISO date `YYYY-MM-DD` of the last (re)qualification |
| `evaluation_date` | ISO date `YYYY-MM-DD` |
| `minutes` | number ≥ 0 |
| `counts` | list of integers ≥ 0 |
| `consecutive_threshold` | optional integer ≥ 2 |
| `outcome` | input of `follow_up`: an outcome of another decision |

## Outputs

| Key | Meaning |
|---|---|
| `outcome` | the outcome of a decision |
| `due_date` | `requalification` only: ISO date or `null` |
| `actions` | `follow_up` only: list of required actions |

## Outcomes

| Outcome | Used by |
|---|---|
| `compliant`, `non_compliant` | classification, qualification |
| `no_limit_ccs` | classification (cells "not specified (a)") |
| `limit_not_set` | classification, monitoring_particles (cells "not predetermined") |
| `within_limits`, `alert_excursion`, `action_excursion` | monitoring_particles, monitoring_viable |
| `no_limit` | monitoring_viable (glove print in grade C and D) |
| `valid`, `expired` | requalification |
| `within_guidance`, `above_guidance` | clean_up |
| `no_signal`, `investigate`, `parameter_missing` | grade_a_series (also `action_excursion`) |
| `invalid_input` | all decisions |

## Actions (follow_up)

| Outcome | Actions, in this fixed order |
|---|---|
| `action_excursion` | `root_cause_investigation`, `batch_impact_assessment`, `capa` |
| `investigate` | `root_cause_investigation` |
| `alert_excursion` | `review_and_follow_up` |
| `limit_not_set` | `set_limit_by_risk_assessment` |
| `within_limits`, `no_signal`, `no_limit` | none |
