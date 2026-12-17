# Branch 2 — gate 2: decisions for Steven

The register `register/annex11_part11.yaml` (90 requirements: 47 executable, 43 not) passed three review rounds. Before the rules are built, Steven decides the eleven policy questions below. Every rule currently implements the provisional choice; a different choice changes only the requirements listed.

The project manager's recommendation is a proposal, not a decision.

| Id | Question | Options | Provisional | Recommendation | Affects |
|---|---|---|---|---|---|
| D1 | Where Annex 11 and Part 11 differ: apply the stricter text to every system, or switch per market? | A stricter for all · B `jurisdictions` input; single-text requirements become not applicable outside their market | A | **A** — most production sites supply both markets; B can be added later without changing rules | 34 requirements |
| D2 | Requirements the 2011 texts do not force (no GMP user can disable the audit trail, segregation of duties, inactivity time-out, time zone, clock synchronisation, system-enforced reason, electronic audit trail copy) | A keep as requirements · B report as "recommendation", not as non-compliance · C remove | A | **B** — keeps them visible (the 2025 draft moves in this direction) without claiming non-compliance the text does not support | CS-AT-03, AT-06, AT-08, AC-04, AC-06, TM-02, TM-03 |
| D3 | Part 11 11.300 password controls: every system with local passwords, or only within its own scope (signatures based on ID + password)? | A every system · B only within the 11.300 scope | A | **B** — follows the text literally; Annex 11 §12 still covers access control in general | CS-PW-01 to 07, PW-10 |
| D4 | Shared accounts | A allowed if read-only · B none when e-signatures are used · C none at all | A | **A** — common, defensible practice; any shared account with write or signing rights still fails | CS-AC-03, ES-06 |
| D5 | Components accepted for later signings within one session | A password or PIN · B password, PIN or biometric · C password or biometric, no PIN alone (draft 2025) · D password only | A | **B** — matches the current text of 11.200(a)(1)(i) ("only executable by the individual") | CS-ES-07, 08, 09 |
| D6a | Can "password never expires" be compliant? | A no · B yes, if user IDs and passwords are checked periodically in another way | A | **B** — 11.300(b) says "periodically checked, recalled, or revised", not "expire"; matches current security practice | CS-PW-02, PW-10 |
| D6b | Can "no lockout" be compliant? | A no · B yes, with another safeguard | A | **A** — keep it simple and strict | CS-PW-05 |
| D6c | Is an automatic alert at lockout enough as "report any attempts in an immediate and urgent manner"? | A yes · B alert on every failed attempt | A | **A** — an alert per failed attempt creates noise without adding control | CS-PW-07 |
| D7 | Active account with no roles and no approval record | A compliant · B non-compliant | A | **B** — being able to log in is access, and Annex 11 12.1 restricts access to authorised persons | CS-AC-02 |
| D8 | Intervals in days or months; start of the first interval; an item missing from the export | days or months · `operational_since` or not applicable · `invalid_input` or `non_compliant` | days · `operational_since` · `invalid_input` | **As provisional** — Annex 11 gives no interval, so the company's own unit applies; a missing item means the export is incomplete, not that the system fails | CS-AT-09, BK-02, PR-01; V3 for all |
| D9 | Handwritten signatures on electronic records (11.70) | A process requirement · B executable · C excluded | A | **A** — it is a procedure, not a configuration item | CS-ES-17 |

## Open items after the review loop

| Item | What | Proposal |
|---|---|---|
| R3-1 | CS-AT-03 rests on Part 11 alone but has no D1 marker | Small fix by the analyst after the decisions |
| R3-2 | D3 option B needs a "contains" condition in the rule format and the check | Needed only if D3 = B |
| R3-3 | CS-BK-01 interpretation refers to a removed term | Small fix by the analyst after the decisions |
| 26 | The extract is a paraphrase; verbatim check against the official texts is blocked | Needs the Annex 11 PDF and the Part 11 text attached, or `health.ec.europa.eu` and `www.ecfr.gov` allowed |

## What approval means

Approving gate 2 with the chosen options lets the regulatory analyst apply them (and fix R3-1 to R3-3) in one last pass, checked in code, after which nodes N3 to N6 start: the configuration model and test cases, the DMN rules and the independent Python reference, built in parallel.

## Decision (2026-12-17)

Steven approved gate 2 with the project manager's recommendations:

| Id | Chosen |
|---|---|
| D1 | A — stricter text for every system |
| D2 | B — report as "recommendation", not as non-compliance |
| D3 | B — 11.300 controls only within the 11.300 scope (signatures based on ID + password) |
| D4 | A — shared accounts allowed if read-only |
| D5 | B — password, PIN or biometric |
| D6a | B — "never expires" can be compliant with a periodic check of IDs and passwords |
| D6b | A — "no lockout" is non-compliant |
| D6c | A — an alert at lockout is enough |
| D7 | B — active account without roles and approval record is non-compliant |
| D8 | As provisional — days; first interval from `operational_since`; missing export item = `invalid_input` |
| D9 | A — process requirement |

Next: the regulatory analyst applies these choices and fixes R3-1 to R3-3 (R3-2 is required because D3 = B); the qa-reviewer verifies the changes; then N3 to N6 start.
