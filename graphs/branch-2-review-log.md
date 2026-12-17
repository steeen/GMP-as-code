# Branch 2 — register review log

## Round 1 (2026-12-17) — qa-reviewer

27 findings on `register/annex11_part11.yaml` (9 major, 18 minor). The project manager split them into specification defects (back to the regulatory analyst) and policy decisions (to Steven at gate 2).

### Specification defects → regulatory analyst, round 2

| # | Requirement | Severity | Finding (short) |
|---|---|---|---|
| 1 | V1 / E2 | major | V1 validates only listed inputs, E2 always validates `evaluation_date`: contradiction |
| 2 | V1 / V5, several | major | Unclear whether unnamed fields of listed objects and role references are validated |
| 3 | config model lists | major | Empty-list rule undefined for `users`, `roles`, `approved_access` |
| 4 | string lists | minor | Duplicates, whitespace and case in role and person lists undefined |
| 9 | CS-PW-01 | minor | Findings report a lower-cased key instead of the user id |
| 10 | P11 11.70 | major | Handwritten signatures on electronic records not covered by any requirement |
| 11 | CS-AT-07 | major | Configured retention used as stand-in for required retention without an interpretation |
| 12 | CS-AT-08 | minor | Relies on P11 11.10(b) without citing it |
| 14 | CS-PW-02 | minor | The ID-issuance part of 11.300(b) has no requirement |
| 15 | CS-PR-01, AT-09, BK-02 | minor | Inconsistent typing of parameterised open norms |
| 16 | CS-BK-02, PW-04 | minor | Parameters beyond acceptance criterion 3 not declared |
| 18 | interval rules, dates | minor | No upper bound on intervals or date range; implementations could diverge |
| 19 | CS-ES-07/08/09 | minor | Biometric not_applicable step placed after validation |
| 20 | CS-ES-07 | minor | "Biometric" inside a non-biometric method is contradictory |
| 22 | CS-DA-02 | minor | Gating on GMP relevance not declared |
| 23 | CS-RC-01 | minor | "Human readable" not defined as printable |
| 24 | A11 10 | minor | Procedural part of change control has no requirement |
| 25 | IC-10 | minor | External identity provider check undefined |
| 27 | extract P11 11.100(c)(1) | minor | Summary adds "or electronically"; to be corrected |

### Policy decisions → Steven at gate 2

| Decision | Findings | Question |
|---|---|---|
| D1 | IC-01 | Apply the stricter of Annex 11 and Part 11 to every system, or switch per market |
| D2 | — | Keep requirements not forced by the 2011 texts (CS-AT-03, AC-04, AC-06, TM-02, TM-03, AT-06, second half of AT-08) |
| D3 | 7 | Apply 11.300 password controls to every system with local passwords, or only to ID+password e-signatures |
| D4 | 5, 8 | Shared accounts: allowed read-only, or banned when e-signatures are used |
| D5 | 6 | Accepted components for later signings: password, PIN, biometric |
| D6 | 13, 17 | Password expiry and lockout: may "no expiry" or "no lockout" ever be compliant; is an alert at lockout enough as "report any attempts" |
| D7 | 21 | Active accounts without an approval record but with no roles: compliant or not |
| D8 | IC-05, IC-06, IC-02 | Intervals in days or calendar months; starting point; missing export item = invalid_input or non_compliant |
| D9 | 10 | Handwritten signatures on electronic records (11.70) in scope or excluded |

### Open item outside the register

| # | Finding | Status |
|---|---|---|
| 26 | The extract is a paraphrase; acceptance criterion 1 needs the verbatim texts | Open: `health.ec.europa.eu` and `www.ecfr.gov` are blocked in the work environment. Needs the PDFs attached or the domains allowed |

## Round 2 (2026-12-17) — regulatory analyst, then qa-reviewer

Analyst: 18 of 19 defects fixed; register now 90 requirements (47 executable, 43 not); D1–D9 recorded in `conventions.pending_decisions` (34 requirements marked). Finding 27 not applied: the current eCFR wording of 11.100(c)(1) allows submission "in electronic or paper form". Reviewer confirmed the analyst is right and withdrew finding 27.

Reviewer, round 2: defects 1, 2, 3, 4, 9, 10, 11, 12, 14, 18, 19, 20, 22, 23, 24, 25 resolved. New or remaining findings (2 major, 12 minor), all sent to the analyst for round 3:

| # | Requirement | Severity | Finding (short) |
|---|---|---|---|
| R2-1 | D4 / CS-ES-06 step 2 | major | Provisional choice D4-A not applied: read-only shared accounts still fail CS-ES-06 |
| R2-2 | D1 options | major | Option B covers Part 11-only requirements for EU-only systems, not Annex 11-only requirements for US-only systems |
| R2-3 | CS-AT-08, CS-ES-05 | minor | Part 11-only rule parts lack the D1 marker |
| R2-4 | D5 options | minor | Draft-2025 position (password or biometric, no PIN alone) missing as an option; effect of option B on CS-ES-07 unstated |
| R2-5 | D6 options | minor | Three independent questions combined; split into D6a, D6b, D6c |
| R2-6 | CS-PW-10 | minor | Missing D3 marker |
| R2-7 | extract 11.300 lead-in | minor | Note frames D3 non-neutrally |
| R2-8 | CS-PR-01 | minor | Missing interpretation line for the interval parameter |
| R2-9 | company_parameters origin | minor | Origins not traceable to repository files; inconsistent for expiry and complexity |
| R2-10 | V1 / V2 | minor | Non-object element inside a list of objects undefined |
| R2-11 | `decision_pending`, `form` | minor | Not defined for implementers: implement the provisional choice |
| R2-12 | extract P11 11.70 | minor | Type should be configuration + process |
| R2-13 | extract P11 11.100(c)(1) | minor | State how the wording was obtained; move review discussion to this log |
| R2-14 | checks/check_register_annex11.py | minor | V7 claim and D-consequence markers not enforced in code |
| 26 | extract (whole) | major | Verbatim check still open: blocked domains |

## Round 3 (2026-12-17) — regulatory analyst, then qa-reviewer

Analyst: R2-1 to R2-14 fixed; D6 split into D6a, D6b, D6c (11 decisions); register 90 requirements (47 executable, 43 not), 44 requirements carry a decision marker (D1 alone: 34). Six new checks mutation-tested (all caught).

Reviewer, round 3: R2-1 to R2-14 resolved; options of every decision complete and neutral; provisional choices applied consistently. Five new minor findings:

| # | Requirement | Finding (short) | Status |
|---|---|---|---|
| R3-1 | CS-AT-03 | Rests on Part 11 alone by its own interpretation, but has no D1 marker | To Steven at gate 2 (loop limit) |
| R3-2 | D3 option B | Would need a "contains" condition in E1 and in the check script; consequence does not say so | To Steven at gate 2 (loop limit) |
| R3-3 | CS-BK-01 | Interpretation still refers to the removed origin `task_list` | To Steven at gate 2 (loop limit) |
| R3-4 | checks.md | Evidence not updated since round 1; new checks not logged | Closed by the project manager: mutation tests run (5 of 5 caught) and logged |
| R3-5 | this log | Round 2 count ambiguous; no round 3 entry | Closed: this entry |

The review loop reached its limit of 3 rounds. Open items for gate 2: R3-1 to R3-3 (minor) and item 26 (verbatim check, blocked).
