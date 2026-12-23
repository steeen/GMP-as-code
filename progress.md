# Progress — Branch 1: Annex 1

Last updated: 2026-12-17

## Status

| Node | Status | Output |
|---|---|---|
| N1 Source extraction | done, check against PDF open | `source/tables.yaml`, `source/annex1_extract.md` |
| N2 Requirements register | done | `register/annex1.yaml` |
| N3 Test cases | done | `tests/generate_cases.py`, `tests/cases.yaml` (241) |
| N4 DMN rules | done, opening in a modeler open | `rules/*.dmn`, `rules/dmn_engine.py` |
| N5 Python reference | done | `reference/annex1.py` |
| N6 Comparison | done | `checks/comparison.csv` (241/241) |
| N7 Traceability and README | done | `traceability.csv`, `README.md`, `docs/` |

## Decisions and changes to the graph

- Rule language: **DMN 1.3** with pyDMNrules
- A1-EM-04 refers to Table 5 via `uses_limit_of: A1-EM-01`, so every table belongs to exactly one requirement (acceptance criterion unchanged).
- Storage: GitHub, repository `steeen/GMP-as-code` (renamed from `gmp-als-code` on 2026-12-17), public.
- 2026-12-17: the whole project was translated to English, including folders, file names and identifiers (Steven's request). Names follow `docs/glossary.md`. The logic is unchanged: the 241 test cases map one-to-one onto the Dutch ones (one test value, 'onbekend', became 'unknown'), and the comparison and mutation test were run again after the translation (see checks.md).

## Overviews and agent workflow (2026-12-17)

- Added `docs/overview.md` (one-minute summary, intuitive explanation, GMP hierarchy, regulatory map), generated pictures and tables (`tools/build_overview.py`, driven by `docs/roadmap.yaml`), PDFs (`tools/build_pdfs.py`) and `CLAUDE.md` with the rule to keep the overviews current.
- CI (`.github/workflows/checks.yml`) reruns every check on each push and fails if the generated overviews or check outputs are out of date.
- `docs/agent-workflow.md`: multi-agent workflow (project manager, specialist agents, deterministic verifier, three human gates) and the route choice. **Approved by Steven on 2026-12-17.**
- Subagents in `.claude/agents/`; project manager role in `CLAUDE.md`; `graph.md` is now an index, branch graphs live in `graphs/`.
- Weekly regulatory watch set up as a scheduled task (Mondays 13:39 Brussels time, read-only, reports to Steven).
- Branch 2 graph drafted: `graphs/branch-2-annex11-part11.md`, **waiting at gate 1**.

## Open issues

1. **N1 check against the PDF:** `health.ec.europa.eu` is blocked. Needed: the PDF as an attachment, or the domain allowed.
2. **Grade A row of Tables 2 and 6:** confirm on a rendering of the page.
3. **Open the DMN in a modeler:** check visually in Camunda Modeler or at demo.bpmn.io.
4. **Difference between the implementations outside the test set:** the DMN engine raises `ValueError` for an unknown `decision`; the reference does not necessarily. Outside the register; possibly add a case.

## Next step

- Branch 2: gate 1 passed (2026-12-17). N1–N2 done by the regulatory-analyst agent: `source/annex11_part11_extract.md` (72 paragraphs), `source/annex11_draft2025_map.md`, `register/annex11_part11.yaml` (86 requirements: 47 executable, 39 not; 9 company parameters without default; 10 cross-cutting interpretations), `checks/check_register_annex11.py` (added to CI). Now: qa-reviewer round 1; then gate 2.

- Once the PDF is available: a check script that reads the tables from the PDF and compares them with `source/tables.yaml`.
- Then branch 2 (proposal: Annex 11 and 21 CFR Part 11 as automated checks on a system configuration).

### 2026-12-17 · Branch 2 after gate 2
- QA round 4 on register v0.2.0: 2 major and 6 minor findings. All sent back to the regulatory analyst as one repair (attempt 1 of 3), target v0.2.1.
- Steven's decision on CS-PW-02: a configured expiry longer than the maximum is compliant when the periodic credential review is on time (recorded in D6a).
- GitHub Project "GMP as code — roadmap" (public): issues #1–#8 for B1–B8; B1 Done, B2 In Progress.
- Next: verify v0.2.1 in code (check_register_annex11.py and mutation tests), then N3–N6 in parallel.
- Register v0.2.1 verified in code (PASS, mutation test caught). N1–N2 done. Next: N3 (fixtures) and N4 (test cases), N5 (DMN) and N6 (reference) in parallel, isolated.
- N3 done: tests/fixtures/annex11/ (schema.yaml, compliant_system.yaml, 48 variants), validator added to CI and README. Two variants (CS-AT-03, CS-PW-02) also fail a related requirement by construction (CS-AC-04, CS-PW-10); documented in the variants.
- Register fix v0.2.2 in progress (interval list three vs four; where evaluation_date comes from). N4–N6 start after it.
- Register v0.2.2 verified (PASS, mutation caught). N4 (test cases), N5 (DMN) and N6 (Python reference) started in parallel, isolated from each other. Next: N7 comparison and mutation test in code.
- N4 done (1485 cases, coverage PASS, in CI). N6 done (567 tests). Preliminary: reference matches all 1485 expected outcomes. Waiting for N5 (DMN).
- N5 done (222 tests). N7: 1485/1485 agree, mutation caught (attempt 1 invalid, logged). One divergence outside the cases: null company parameter. Steven decided parameter_missing (2026-12-17). Register v0.2.3 in progress; then new test cases (N4) and a reference repair (N6, attempt 1), then N7 again, then N8.
- N7 done: 1510/1510 agree after register v0.2.3, N4 update and N6 repair; mutation caught on both DMN and reference. Next: N8 (report, traceability, documentation), then gate 3.
- N8 done. DMN files regenerated (version string only). All checks pass. Awaiting gate 3 (Steven approves commit and push).
- Gate 3 passed (Steven, 2026-12-17): branch 2 committed and pushed; roadmap B2 → done.
- 2026-12-17: branch 3 graph drafted (graphs/branch-3-annex15.md), awaiting gate 1. docs/legislation.md in progress.
- Gate 1 for branch 3 passed (Steven, 2026-12-17) with a scope addition: cleaning limit calculation module (MACO from PDE). N1–N2 started.
- docs/legislation.md added. roadmap regulatory_watch corrected (no official adoption date for Annex 11/Ch. 4/Annex 22) and extended (Annex 15 revision, new EU pharma legislation, Annex 19 revised).
- B3 N1–N2 first draft done (register v0.1.0). Key finding: no regulation gives a MACO formula; treated as company method CM-1 (decision D12). Checker in CI. Next: QA review round 1, then gate 2.
- B3 QA round 2: not ready for gate 2 (partial requalification cycles, PQ with process validation vs QS-04). Repair attempt 2 → v0.3.0.
- B3 QA round 3: no blockers; one rule error (R3-1) fixed in repair attempt 3 (v0.3.1), then gate 2.
- B3 register v0.3.1 verified. Gate 2 put to Steven (28 decisions, G1–G6, Q1).
- B3 register v0.4.0 approved_gate_2 (no rule change verified). N3 started.
- B3 N3 done (schema, SITE-DEMO, 27 variants). Steven decided D29–D31; register v0.4.1 in progress; then N4–N6 in parallel.
- B3 register v0.4.1 verified (D32 open, current behaviour C). N4, N5, N6 started in parallel. docs/ambiguities.md (generated overview of all vague points) in progress.
- Principle added to CLAUDE.md (Steven, 2026-12-17): prose next to code — every DMN rule and reference function carries paragraph id, extract text and decision ids, generated and tested. Applied to B3 N5/N6 now; B1 and B2 to be retrofitted in a separate PR.
- Verbatim official texts for B3 stored in source/official/ (Steven approved extraction via his Chrome). N6 done. Waiting for N4 and N5. Annex 1, Annex 11 and Part 11 still to fetch for B1/B2.
- 2026-12-17: verbatim Annex 1 (2022), Annex 11 (2011) and 21 CFR Part 11 added to source/official/ (branch verbatim-annex1-11). New check `checks/check_extracts_official.py` (ids, quotes, Annex 1 table values; mutation 11/11). All values in tables.yaml match; B1 open issues 1 and 2 resolved. Summary review: 10 deviations (wording, types, links), listed in `checks/extract_review.md`, awaiting Steven before any extract change.
- 2026-12-17: Steven approved all 10 extract corrections; applied by the regulatory analyst (wording, types A11 5 and P11 11.300(d) now include open norm, folded lead-ins named, current source links). No register change; registers' types stay consistent (CS-DA-01, CS-PW-03..07). Two further type questions (4.32, 11.10(k)) noted in checks/extract_review.md.
- B3 N5 done. Waiting for N4 (cases), then N7 comparison and probes.
- B3 N7: 2643/2643 agree, mutation caught. One open divergence outside the cases (D33). Next: D33 decision, N8 report and docs, then PR.
- B3 verbatim check done (docs/verbatim-check-annex15.md): corrections and modal-word convention go to Steven.
- Steven decided: apply all B3 extract corrections, strength column per row, D33 A (ignore). Analyst applying; then reference repair (D33), DMN/docstring regeneration, new cases, N7 rerun, N8.
- B3 N8 done (pending the extract corrections, D33 and the 1-ppm rounding cases). Then rerun everything and open the PR (gate 3).
- Register v0.4.2. Proposals P1–P6 from the re-assessment go to Steven. Parser updates, D33 reference repair and new cases in progress.
- B3 complete and verified (register v0.4.3, 2660/2660, extract verified verbatim). PR opened for gate 3.
- 2026-12-18: Steven merged PR #10 (gate 3 for B3); roadmap B3 → done. D32 still open.
- 2026-12-19: two graphs drafted for gate 1: `graphs/retrofit-prose-b1-b2.md` (prose next to code for B1 and B2, no rule change, with extract questions Q1–Q3) and `graphs/branch-4-batch-release.md` (batch record review and release, questions Q1–Q3). Proposed order: retrofit first, then B4. Nothing executed behind gate 1.
- 2026-12-23: gate 1 for both graphs recorded. Steven wrote "werk voort" while the gate 1 card was open; recorded as the recommended option (retrofit first, then B4; all questions Q1–Q3 = A in both graphs). Steven can still adjust. Retrofit started: extract columns and types first (regulatory analyst), then R1 and R2 in parallel.
- 2026-12-23: retrofit extracts done (Strength/Src/Verification columns in B1/B2; 4.32 and 11.10(k)(1) types). The re-read found 20 summary deviations (checks/extract_review.md Part 3), not applied, put to Steven.
- 2026-12-23: R1 (DMN prose, rule-author) and R2 (reference docstrings, independent-implementer) done in parallel; R3 verified in code; main merged (PR #12) and the logic index regenerated; R4 documentation done. Next: Steven's decision on the 20 deviations (then regenerate prose with one command per branch), then gate 3 via PR #11. B4 N1 needs the official texts of Chapters 4, 5, Annex 16 and 21 CFR 211.186–211.192 (hosts blocked in the container).
