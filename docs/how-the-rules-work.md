# How the rules work — an explanation for non-specialists

This page explains, without assuming any knowledge of software or of GMP, how this project turns a sentence from a
GMP regulation into a rule that a computer checks, and how to read that rule yourself. Domain experts who want to go
straight to the rules can use the [logic index](logic-index.md).

## The problem in one paragraph

Medicines are made under GMP, Good Manufacturing Practice: European and American regulations that say how clean a
room must be, when equipment must be requalified, who may sign a batch release, and so on. These regulations are
written as prose. Every company translates that prose by hand into procedures, system settings and checklists, and
checks by hand that it was done. This project writes the part of GMP that has one right answer once, as rules a
computer can execute, and keeps every rule linked to the sentence it comes from. What needs human judgement stays with
the quality department, but is listed explicitly.

## From a sentence to a checked result, in four layers

| Layer | What it is | Example |
|---|---|---|
| 1. The regulation | The paragraph as published, kept word for word in `source/official/` and summarised per paragraph in an extract | EU GMP Annex 1, paragraph 4.27 and its Table 1: the maximum number of airborne particles per cubic metre for each cleanroom grade |
| 2. The requirement | One checkable statement, with the exact inputs, the possible outcomes and the steps of the rule in words. This register is the only specification | A1-CLS-01: "Classification by total particles according to Table 1" |
| 3. The decision tables | The steps of the requirement as tables that both a person and a computer can read (the DMN standard) | Two tables: look up the limit, then compare the measurement with it |
| 4. The check | The tables applied to real data: a measurement, a validation record or a system configuration | A count of 2 900 particles/m³ in a grade B room at rest gives the outcome `compliant` |

## Reading a decision table: a cleanroom example

Annex 1 says that a grade B cleanroom, at rest, may contain at most 3 520 particles of 0.5 µm or larger per cubic metre
of air. For particles of 5 µm or larger in the same room, Table 1 gives no number: its footnote (a) says that
classification at 5 µm may be considered where the company's contamination control strategy (CCS) or historical trends
indicate it.

The first table copies Table 1 of the regulation. Each row is one cell of the official table. Here are the four rows
for grade B (the full table is on the page [A1-CLS-01 decision tables](decision-tables/a1_cls_01_classification.md)):

| Grade | State | Particle size (µm) | Limit (particles/m³) | Cell status |
|---|---|---|---|---|
| B | at rest | 0.5 | 3 520 | limit |
| B | at rest | 5.0 | no number | not specified (footnote a) |
| B | in operation | 0.5 | 352 000 | limit |
| B | in operation | 5.0 | 2 930 | limit |

The second table decides the outcome. It is read from top to bottom, and the first row that fits gives the answer:

| # | If the cell status is | and the measured concentration is | then the outcome is | why |
|---|---|---|---|---|
| 1 | limit | at most the limit | compliant | the measurement is within the limit |
| 2 | limit | anything else | non compliant | the measurement is above the limit |
| 3 | not specified (footnote a) | anything | no limit (CCS) | Annex 1 sets no number; classification at 5 µm only where the CCS or trends indicate it |
| 4–6 | not predetermined (footnote b, grade D in operation) | … | … | compared with a limit the company set from a risk assessment, or "limit not set" when it set none |

Three measurements, worked through by the computer exactly as you would by hand:

| Measurement in a grade B room at rest | Limit found in table 1 | Row that fits in table 2 | Outcome |
|---|---|---|---|
| 2 900 particles/m³ of 0.5 µm | 3 520 | row 1 | `compliant` |
| 3 600 particles/m³ of 0.5 µm | 3 520 | row 2 | `non_compliant` |
| 10 particles/m³ of 5 µm | no number (footnote a) | row 3 | `no_limit_ccs` |

The third line shows an important principle: where the regulation leaves a choice to the company, the rule does not
invent a number. It says so, and the choice stays with the company.

## A second example: checking records instead of measurements

Most requirements check records, for example whether every cleaning of equipment was covered by a validated cleaning
procedure (requirement A15-CL-01, from EU GMP Annex 15 section 10 and 21 CFR 211.67). The input is an export of the
company's cleaning records. The table is applied to each cleaning, one at a time:

| # | If the cleaning … | then |
|---|---|---|
| 1 | was itself a run of the cleaning validation | it is not a routine cleaning and is left out |
| 2 | used a procedure whose validation report was approved on or before the cleaning date, and the product made before and the equipment are covered by that validation | fine |
| 3 | is not covered by the validation, but was verified by analytical testing (Annex 15, 10.3) | fine |
| 4 | none of the above | a finding, which names the cleaning |

If no routine cleaning is in the export, the outcome is `not_applicable`. If at least one cleaning is a finding, the
outcome is `non_compliant` and the report lists every cleaning concerned. Otherwise the outcome is `compliant`.
Rows 1 and 3 reflect choices that the regulation does not make by itself; they were decided by a person at a review
gate (decisions D18 and D25) and are named as such next to the table. See the
[A15-CL decision tables](decision-tables/a15_cl_cleaning.md).

## What the outcomes mean

| Outcome | Meaning |
|---|---|
| `compliant` | The requirement is met for everything the rule checked. |
| `non_compliant` | A mandatory requirement is not met. The findings list exactly which records, users or settings failed. |
| `recommendation_not_met` | A requirement that is a recommendation, not an obligation, is not met: the regulation says "should" without forcing a particular check, or the rule rests on a company method (for example the formula for cleaning limits). The findings are listed in the same way. |
| `not_applicable` | Nothing in the data falls under this requirement, for example no routine cleaning took place. |
| `parameter_missing` | The rule needs a choice that only the company can make, such as how often equipment must be requalified, and the company has not set it. The rule never fills in a value by itself. |
| `invalid_input` | The data is incomplete or inconsistent, for example a date in the wrong format, so no reliable answer can be given. |

Annex 1 (cleanrooms) also has outcomes specific to measurements, such as `alert_excursion` and `action_excursion`
for a result above an alert level or an action limit; they are listed in the [glossary](glossary.md#outcomes).

## Why the results can be trusted

- **One specification.** Every rule is written once, in the register, with the paragraph it comes from. Nothing else
  counts as the specification.
- **Built twice, independently.** Each rule is implemented twice: as decision tables and as a separate program in
  Python, by different authors who do not see each other's work. Both must give the same answer.
- **Tested on thousands of cases.** Test cases are written from the register alone: every limit just below, at and just
  above, every step of every rule, every kind of invalid data. Both implementations are run on every case and must
  match the expected outcome.
- **The tests are tested.** A deliberate error is introduced (a mutation test) to prove that the checks would catch it.
- **Every choice is visible.** Where the regulation is vague or silent, the choice made is recorded as a decision by
  a named person, listed in the [ambiguities](ambiguities.md), and shown next to every table it affects.
- **Traceable both ways.** From any paragraph of the regulation you can find the rules that implement it, and from any
  rule the paragraph it implements.

## What the rules do not do

They do not replace the quality department. Whether a risk assessment is adequate, whether a trend is adverse or
whether a justification is convincing are judgements. Such requirements are kept in the register as "not executable",
with their paragraph, so that nothing is lost, but no rule pretends to decide them.

## Where to go next

| I want to … | Go to |
|---|---|
| see which rules exist for a topic or a paragraph of the regulation | [Logic index](logic-index.md) |
| read the decision tables of a rule | the readable pages in [`decision-tables/`](decision-tables/), linked from the logic index |
| understand the project in one minute | [Overview](overview.md) |
| read the reasoning behind each branch | [Annex 1](explanation.md), [Annex 11 and Part 11](explanation-annex11.md), [Annex 15](explanation-annex15.md) |
| see every point where the regulation needed an interpretation | [Ambiguities](ambiguities.md) |
| look up a term | [Glossary](glossary.md) |
