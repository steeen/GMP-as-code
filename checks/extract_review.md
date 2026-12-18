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
