# Extract review against the verbatim official texts (B1, B2)

Date: 2026-12-17. Official texts: `source/official/annex1_2022.txt`, `annex11_2011.txt`, `cfr21_11.txt` (checksums in `source/official/README.md`).

## Part 1 — checked in code (`checks/check_extracts_official.py`)

| Check | Result |
|---|---|
| Every paragraph id in `annex1_extract.md` (12) and `annex11_part11_extract.md` (72) exists in the official text | pass |
| The one verbatim quote in the extracts (11.100(c)(1)) occurs word for word in the eCFR text | pass |
| Annex 1 Tables 1 and 5: every row of `tables.yaml`, printed as the PDF prints it, occurs in the official table | pass |
| Annex 1 Tables 2 and 6: rows B–D equal; grade A is one merged "No growth" cell, so 0 in every column | pass |
| 4.32 requalification 6 / 12 months; 4.29 clean-up "< 20 minutes"; 4.30 "0.36 – 0.54 m/s"; 9.17 "28 litres (1ft3) per minute" | pass |
| Mutation test: 11 mutations (table cells, intervals, quote, paragraph ids, official text) | 11/11 caught |

The grade A row of Tables 2 and 6 was also checked on a rendering of PDF pages 14 and 47: "No growth" is one cell spanning every method column (Table 6: "No growth(c)"). This settles B1 open issue 2.

Coverage (information): every Annex 11 paragraph has a row. Part 11 lead-ins without a row of their own: 11.10(k), 11.50(a), 11.100(c), 11.200(a), 11.300. The extract explains 11.200(a) and 11.300; the other three are not mentioned.

## Part 2 — summaries read against the official paragraph (judgement, for Steven)

No summary contradicts its paragraph and no limit value differs. Steven approved all 10 proposals on 2026-12-17; the regulatory analyst applied them (4.29 type became "process requirement + guidance value"). The table keeps the text as found, for the record.

| # | File · paragraph | Official text | Extract | Proposal |
|---|---|---|---|---|
| 1 | tables.yaml · table_2 title | "Maximum permitted microbial contamination level during qualification" | "Maximum limits for viable particle contamination during qualification" | Use the official title |
| 2 | tables.yaml · header, table_2/6 `uncertain` | Values confirmed (Part 1) | "Check in code against the PDF itself: OPEN"; grade A marked uncertain | Mark as verified, remove `uncertain` |
| 3 | annex1_extract · 4.29 | Classification in "at rest" and "in operation" states, with definitions of both; (iii) clean-up < 20 min | Only the clean-up guidance value | Add the two states to the summary |
| 4 | annex1_extract · 4.32 | Minimum test list, max interval, and requalification after remedial action or changes | Only the max intervals | Add "minimum tests listed; also after remedial action or relevant change" |
| 5 | annex11_part11_extract · A11 3.1 | "...modify or retain a computerised system or related service or for data processing" | Omits "or for data processing" | Add it |
| 6 | annex11_part11_extract · A11 5 | "should include appropriate built-in checks" | "include built-in checks"; type `process` | Keep "appropriate"; consider type `process + open norm` (register impact: none executable) |
| 7 | annex11_part11_extract · P11 11.100(c)(1) | (c) is the certification duty; (c)(1) only says how it is signed and where it is sent | Row merges (c) and (c)(1); note says the quote is still "subject to the verbatim check (open item 26)" | State that the (c) lead-in is folded into this row; replace the pending note with "verified verbatim" |
| 8 | annex11_part11_extract · P11 11.300(d) | "...to the system security unit, and, as appropriate, to organizational management" | Type `configuration` only | Consider `configuration + open norm` for the management part |
| 9 | annex11_part11_extract · intro | Lead-ins 11.10(k) and 11.50(a) are also folded into their sub-rows | Only 11.200(a) and 11.300 named | Name all folded lead-ins |
| 10 | both extracts, tables.yaml · source links and status | Current links are `health.ec.europa.eu/document/download/...`; eCFR "up to date as of 12/15/2026" (Part 11 last amended 2023) | Old `system/files/...` links; eCFR date 2026-07-16; status "verbatim check open" | Update links, date and status lines |

Changing an extract row changes the generated prose in `rules/` and `reference/` (prose-next-to-code rule), so those files are regenerated after Steven's decision.

Open points raised while applying (not part of the 10, for a later decision): 4.32 could be typed `interval + process requirement + open norm`; the 11.10(k) lead-in ("appropriate controls") could add `open norm` to 11.10(k)(1).

## Part 3 — B1/B2 retrofit re-read (2026-12-23), for Steven

While adding the Strength, Src and Verification columns (retrofit gate 1, Q1–Q3 = A), the regulatory analyst re-read every B1/B2 row against `source/official/`. No limit value, paragraph id or verbatim quote differs, and every code check passes. The summaries below differ from the official text; **none is applied** until Steven decides.

| # | Row | Official text | Extract | Proposal |
|---|---|---|---|---|
| 1 | A11 P2 | "The application should be validated; IT infrastructure should be qualified." | "must be validated … must be qualified" | Use "should" (now contradicts Strength = should) |
| 2 | A11 P3 | "there should be no resultant decrease … There should be no increase" | "must not decrease … must not increase" | Same as 1 |
| 3 | A11 14 | "…may be signed electronically. Electronic signatures are expected to:" | Only the first sentence | Add "electronic signatures are expected to:" |
| 4 | A11 2 | "all relevant personnel such as Process Owner, System Owner, Qualified Persons and IT" | Reads as a closed list | "All relevant personnel (such as …)" |
| 5 | A11 16 | "based on risk and appropriate for a particular system and the business process … adequately documented and tested" | "risk-based … documented and tested" | Add "appropriate for the system and process" and "adequately" |
| 6 | A11 11 | (no such sentence) | Adds "No interval is given" | Mark it as our note |
| 7 | P11 11.10 | lead-in of 11.10 | Adds the 11.3(b)(4) definition of closed system; omits "create, modify, maintain, or transmit" | Cite it as the 11.3(b)(4) definition; add the verbs |
| 8 | P11 11.10(b) | "Persons should contact the agency if there are any questions…" | Omitted | Add, or note as omitted |
| 9 | P11 11.30 | "as necessary under the circumstances" | Omitted | Add |
| 10 | 4.27 | Table 1 note (a): 5 µm classification "may be considered where indicated by the CCS or historical trends"; note (b): grade D in-operation limits set by the manufacturer on a risk assessment | Notes omitted | Add both; (b) is an obligation |
| 11 | 4.30 | "homogeneous air speed … unless otherwise scientifically justified in the CCS" | "unless justified in the CCS" | Add "homogeneous" and "scientifically" |
| 12 | 4.31 | Sampling locations based on a documented risk assessment; "both at rest and in operation"; Table 2 notes 1–4 | Only "limits according to Table 2" | Add the two states and notes 1 and 3 |
| 13 | 4.32 | "following defined procedures"; "Appropriate requalification … or after changes … as appropriate. The significance of a change should be determined through the change management process", examples i–iii | "after relevant changes"; "appropriate" dropped; change management and examples omitted | Restore them (supports the open norm type of Q2) |
| 14 | 9.9 | "Both viable and total particle alert levels should be established based on results of cleanroom qualification tests and periodically reviewed" | "both derived from qualification results and reviewed periodically" reads as alert levels and action limits; "Appropriate" dropped | Say the alert levels are based on qualification results and reviewed periodically |
| 15 | 9.10 | "detected and addressed" | "detected" | Add "and addressed" |
| 16 | 9.11 | "Monitoring procedures should define the approach to trending"; "include, but are not limited to"; (iv) flora type, numbers and predominance | Shortened | Add the procedure sentence and "not limited to" |
| 17 | 9.13 | "operating procedures should prescribe …" | Actions stated directly | Add "procedures prescribe" |
| 18 | 9.15 | Table 5 note (a) and note 1 | Only note 2 | Name notes (a) and 1 |
| 19 | 9.17 | Correlation of each result with alert and action levels; procedures define actions on alarms, incl. additional microbial monitoring | Omitted | Add |
| 20 | 9.30 | Table 6 notes (a), (b), 1 and 2 | Only footnote (c) | Name the omitted notes |

Strength interpretation choices (branch 3 convention, strongest modal word wins): an Annex 1 paragraph includes its sub-items, tables and table notes (9.15 and 9.30 become `should` through their notes); 4.32 is `must` through "it is required for filling zones supplied with unidirectional airflow"; a sub-item without a verb takes its lead-in's modal word (A11 14(a)–(c) `should`, every Part 11 row `must`). Every row is marked verified (2026-12-23) with the deviations above open.
