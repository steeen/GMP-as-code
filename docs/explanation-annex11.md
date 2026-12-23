# GMP as code — explanation of branch 2: EU GMP Annex 11 and 21 CFR Part 11

Branch 2 checks a computerised system's configuration export against EU GMP Annex 11 and 21 CFR Part 11, automatically and the same way every time. The register has 90 requirements: 48 are executable checks and 42 stay with QA, each with a written reason. Two independent implementations agree with the expected outcome on all 1510 test cases. This document explains what the two texts require, how an export is checked, what the outcomes mean, which choices Steven made at the gates, and where the limits are.

> Learning and demonstration project, not a validated GxP system. It does not replace the source texts, the validation of a real system or the judgement of QA.

## 1. What the regulations require

### Two texts, one system

| | EU GMP Annex 11 | 21 CFR Part 11 |
|---|---|---|
| Publisher | European Commission, EudraLex Volume 4 | US FDA, Code of Federal Regulations |
| Version used | Revision 1, in operation since 30 June 2011 | eCFR text as of 2026-07-16 |
| Style | Principle-based: "based on a risk assessment", "appropriate", "regularly" | More prescriptive, especially for electronic signatures (Subpart C) |
| Scope in this branch | The principle and all 17 sections | Subpart B (11.10, 11.30, 11.50, 11.70) and Subpart C (11.100, 11.200, 11.300) |

A system that supports products for both the EU and the US market has to meet both texts. The extract `source/annex11_part11_extract.md` lists the 72 paragraphs in scope, one row each, and every register requirement cites one or more of them.

### What is checkable in a configuration

The paragraphs fall into two groups. Some describe a setting you can read from the system: is the audit trail on (A11 9, P11 11.10(e)), does a signed record show the signer's printed name, the date and time, and the meaning (P11 11.50(a)), does the account lock after failed log-ins (P11 11.300(d)). Others describe a process or a judgement: supplier assessment (A11 3.2), the extent of validation "based on risk" (A11 1), incident management (A11 13). The register keeps both, but only the first group becomes code.

| Area | Paragraphs (examples) | Executable | Not executable |
|---|---|---|---|
| Validation | A11 P2, A11 4.1–4.8, P11 11.10(a) | 2 | 10 |
| Data, backup, record copies | A11 5–8, P11 11.10(b), (c), (e) | 6 | 4 |
| Audit trail and time | A11 9, A11 12.4, A11 14(c), P11 11.10(b), (e) | 12 | 0 |
| Change control and periodic review | A11 10, A11 11 | 2 | 2 |
| Access control, user ids and passwords | A11 12.1–12.4, P11 11.10(d)–(h), 11.300 | 14 | 5 |
| Electronic signatures | A11 14, P11 11.10(j), 11.50, 11.70, 11.100, 11.200 | 10 | 7 |
| Batch release | A11 15 | 2 | 0 |
| Scope, risk, personnel, suppliers, incidents, continuity, archiving, open systems, documentation | A11 P1, 1–3, 13, 16, 17, P11 11.10, 11.10(i), 11.10(k), 11.30 | 0 | 14 |

The full list, with the reason for every non-executable requirement, is in the generated [verification report](annex11-verification-report.md).

## 2. From text to logic: the interpretation choices

Annex 11 is short and leaves much to the company. Turning it into code forces choices the text does not make. The register writes them down (`conventions.interpretations`, IC-01 to IC-10); the most important ones:

| Text | Translated as | Why |
|---|---|---|
| Annex 11 and Part 11 differ (A11 9 "consider" an audit trail; P11 11.10(e) requires one) | The stricter text applies to every system (IC-01, decision D1) | Gate 2 reasoning: most sites supply both markets; a per-market switch can be added later |
| "Regularly", "periodically" (A11 7.2, 9, 11; P11 11.300(b)) | An interval in days, set by the company, with no default (IC-05) | The texts give no number; a hidden default would be an invented requirement |
| No previous review or test yet | The first interval counts from `operational_since` (IC-06) | Otherwise a new system could never be late |
| Which records are GMP-relevant, which manual entries are critical | Input from the company's risk assessment (IC-04) | A11 1 makes this a risk decision, not a configuration fact |
| Item missing from the export | `invalid_input`: the export is incomplete (IC-02) | Absence of evidence is not evidence of failure |
| Protection at database or network level | Not checked; shown in the OQ (IC-03) | The rules read what the application declares |
| Passwords delegated to a directory | The directory is assessed as a separate run (IC-10) | The application itself holds no password settings |

**Company parameters.** Ten values are company choices, not regulation: maximum password age, minimum length and character classes, lockout threshold, inactivity time-out, backup interval, and the intervals for restore tests, audit trail review, periodic evaluation and credential review. They are supplied per system or site and have no default. Without them a check returns `parameter_missing`, never a silent assumption.

## 3. How a configuration export is checked

One evaluation takes three separate things:

1. **The configuration export**: a generic, vendor-neutral description of the system (validation status, record types, roles, users, approved access, audit trail settings, clock, security settings, signature settings, backup, review dates, change log). The schema is in `tests/fixtures/annex11/schema.yaml`.
2. **The evaluation date**, supplied with the run, never taken from the export.
3. **The company parameters**, supplied by the company, never taken from the export.

Each requirement reads only the items it lists, validates them, checks whether it applies (for example, the password checks apply only when electronic signatures use a user id and password, decision D3), checks the company parameters, and then applies its numbered rule steps.

### What the outcomes mean

| Outcome | Meaning for QA | Typical next step |
|---|---|---|
| `compliant` | The configuration meets the requirement | None; the result is the evidence |
| `non_compliant` | The configuration fails a requirement the texts make mandatory; `findings_mandatory` names what failed (a user id, role, record type or setting) | Deviation or change request |
| `recommendation_not_met` | The configuration misses a practice the 2011 texts do not force but the company chose to expect (decision D2); not a GMP non-compliance | Assess; fix where justified |
| `not_applicable` | The requirement does not apply (for example no electronic signatures, or the system is not yet in GMP use) | None |
| `parameter_missing` | A company parameter was not supplied | Set the parameter in the company's standard |
| `invalid_input` | The export is incomplete or malformed | Fix the export, then run again |

Seven executable requirements carry the severity `recommendation` or `mixed`: CS-AT-03 (GMP users cannot disable the audit trail or change the time), CS-AT-06 (system-enforced reason for change), CS-AT-08 (electronic copy of the audit trail; the human-readable half is mandatory), CS-AC-04 (segregation of duties), CS-AC-06 (inactivity time-out), CS-TM-02 (time zone in time stamps) and CS-TM-03 (clock synchronisation).

### Worked example: CS-PW-02, password expiry

**The text.** P11 11.300(b): identification code and password issuances are periodically checked, recalled or revised, for example by password aging.

**The register.** CS-PW-02 is compliant when passwords expire within the company maximum (`max_password_age_days`). If they never expire, or expire later than the maximum, it is still compliant when the periodic check of all issued user ids and passwords (`credential_review.last_date`) is within `credential_review_interval_days`. Otherwise it is non-compliant. Both parameters are required.

**The input.** The fictitious system LIMS-DEMO (`tests/fixtures/annex11/compliant_system.yaml`), evaluated on 2026-06-30, with `max_password_age_days` 90 and `credential_review_interval_days` 180. Its last credential review was on 2026-04-01.

| Situation | Export | Outcome (DMN and reference agree) |
|---|---|---|
| Passwords expire after 60 days | `password_max_age_days: 60` | `compliant` (60 ≤ 90) |
| Expiry set to 10 years, review on time | `password_max_age_days: 3650`; review 2026-04-01, due 2026-09-28 | `compliant` (Steven's decision under D6a) |
| Never expire, review overdue (the CS-PW-02 variant) | `password_max_age_days: null`; review 2025-12-01, due 2026-05-30 | `non_compliant`, findings `credential_review.last_date`, `security.password_max_age_days` |
| Company left the maximum empty | parameter `max_password_age_days: null` | `parameter_missing` (Steven's decision under V8) |

The overdue case also fails CS-PW-10 (the periodic credential check itself, due 2026-05-30), because both use the same review date and interval. In Python:

```python
import sys; sys.path[:0] = ["tests", "reference"]
from annex11_case_inputs import base_export, load_fixture
import annex11

fixture = load_fixture()
annex11.evaluate("CS-PW-02", base_export(), "2026-06-30", fixture["company_parameters"])
# {'outcome': 'compliant', 'findings_mandatory': [], 'findings_recommendation': []}
```

The same call on `rules/annex11_dmn.py` runs the DMN tables in `rules/a11_pw_passwords.dmn` ("CS-PW-02 pre-checks and base", then "CS-PW-02 status") and gives the same result. CS-PW-02 has 119 test cases, the most of any requirement, because of its two parameters and two routes to compliance.

## 4. The gate decisions in plain words

Steven approved the register at gate 2 on 2026-12-17 with eleven decisions. In plain words:

| Id | Decision | Consequence |
|---|---|---|
| D1 | Apply the stricter of Annex 11 and Part 11 to every system | No per-market switch; for example an audit trail is required, not "considered" |
| D2 | Keep requirements the 2011 texts do not force, but report them as recommendations | Seven requirements give `recommendation_not_met` instead of `non_compliant` |
| D3 | Apply the 11.300 password controls only where Part 11 does: signatures based on user id and password | CS-PW-01 to 07 and CS-PW-10 are `not_applicable` for other systems |
| D4 | Shared accounts are allowed with read-only rights | A shared account with write or signing rights fails CS-AC-03 |
| D5 | Password, PIN or biometric count as components only the owner can execute | Accepted for later signings in one session (CS-ES-07 to 09) |
| D6a | "Never expires" can be compliant with a periodic credential check | CS-PW-10 added as its own interval check; CS-PW-02 has two routes |
| D6b | "No lockout" is never compliant | CS-PW-05 fails when `lockout_threshold` is null |
| D6c | An automatic alert at lockout is "immediate and urgent" reporting | CS-PW-07 accepts `alert_on_lockout: true` |
| D7 | An active account without an approval record fails, even with no roles | Being able to log in is access (CS-AC-02) |
| D8 | Intervals in days, first interval from `operational_since`, missing item = `invalid_input` | Applies to all interval checks and to every requirement |
| D9 | Handwritten signatures on electronic records (11.70) stay a process requirement | CS-ES-17 is not executable |

Two later decisions settled cases that review and verification found undecided:

- **CS-PW-02 (under D6a), 2026-12-17, QA review round 4:** an expiry longer than the maximum, for example 10 years, is compliant when the periodic credential check is on time. The check satisfies 11.300(b) whatever the expiry setting.
- **Null company parameter (under V8), 2026-12-17, found by the N7 probe outside the test cases:** a parameter supplied as `null` counts as not supplied, so the outcome is `parameter_missing`, not `invalid_input`. The DMN and the reference had differed here; the register now decides it, and 25 cases were added (1485 → 1510).

## 5. How the branch checks itself

The same chain as branch 1, applied to a larger and less numerical subject:

| CSV concept | In branch 2 |
|---|---|
| URS | `register/annex11_part11.yaml` v0.2.3: 90 requirements, each citing its paragraphs |
| Configured system | 11 DMN files `rules/a11_*.dmn` with a thin Python layer `rules/annex11_dmn.py` for validation, list iteration and date arithmetic |
| Independent verification | `reference/annex11.py`, built from the register only, without seeing the DMN or the test cases |
| OQ test scripts | `tests/annex11_cases.yaml`: 1510 cases, at least 8 per executable requirement, every rule step and every `invalid_input` path covered (773 coverage items, checked in code) |
| Test data | `tests/fixtures/annex11/`: one compliant system and one non-compliant variant per executable requirement (48) |
| Challenge test | Mutation tests: changing `>` to `>=` in the CS-PW-05 DMN rule gave 3 failures; reverting the reference's null-parameter handling gave 12 failures |
| Traceability matrix | `traceability_annex11.csv`: paragraph → requirement → DMN decision → reference function → case ids, generated by `checks/traceability_annex11.py` |
| Validation report | [`docs/annex11-verification-report.md`](annex11-verification-report.md), generated by `tools/verification_report.py`; CI fails if it is out of date |
| Regulatory text next to the code | Every DMN decision and rule row and every rule function in `reference/annex11.py` carries its paragraph ids, strength, verification status, extract text, gate decisions and IC interpretations, each flagged; generated by `rules/generate_annex11_dmn.py` and `reference/gen_annex11_docs.py` (added 2026-12-23, logic unchanged, `checks/comparison_annex11.csv` byte-identical); `rules/test_annex11_smoke.py` and `reference/test_annex11.py` fail when it is missing or out of date |

### Result

- DMN, reference and expected outcome agree on 1510 of 1510 cases (`checks/comparison_annex11.csv`).
- On the fixtures, the compliant system is compliant on all 48 executable requirements and each variant is caught by its own requirement, in both implementations.
- The register passed four QA review rounds; every finding is in `graphs/branch-2-review-log.md` and `checks.md`.

## 6. Limits

- **The extract summarises; the official text decides.** `source/annex11_part11_extract.md` summarises each paragraph in our own words. Since 2026-12-17 the verbatim texts are stored in `source/official/` (`annex11_2011.txt`, `cfr21_11.txt`, checksums verified), and `checks/check_extracts_official.py` checks in CI that every paragraph id exists there, that every quoted passage occurs verbatim and that every row's strength (must, should, may) matches the official wording. Whether a summary is faithful remains a reading task: ten corrections from the first review were applied on 2026-12-17, and a re-read on 2026-12-23 found nine further deviations for this branch, for example A11 P2 summarised with "must" where the official text says "should" (`checks/extract_review.md`, Part 3, rows 1 to 9). They await Steven's decision and are not applied; none changes a rule.
- **The DMN files are not yet opened in a modeler.** They load and run in pyDMNrules and are generated reproducibly; opening them in Camunda Modeler or demo.bpmn.io is still to be done.
- **Declared, not observed.** The checks read what the configuration declares. Whether the system behaves that way is still for the OQ.
- **Fictitious systems.** Real systems export differently; each would need a mapping to the configuration model. The linked run for an external identity provider (IC-10) is not implemented yet.
- **Draft Annex 11 (July 2025).** Mapped in `source/annex11_draft2025_map.md` and marked as draft; not implemented. The register follows the 2011 text in force.

## Sources

- EudraLex Volume 4, Annex 11: Computerised Systems, revision 1, in operation since 30 June 2011. [Official PDF](https://health.ec.europa.eu/document/download/8d305550-dd22-4dad-8463-2ddb4a1345f1_en?filename=annex11_01-2011_en.pdf).
- 21 CFR Part 11, Electronic Records; Electronic Signatures. [eCFR](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-A/part-11).
