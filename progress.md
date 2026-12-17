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

- Rule language: **DMN 1.3** with pyDMNrules instead of Catala (Steven: "most appropriate"). Catala cannot be installed in the work environment and adds nothing for limit tables.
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

- Gate 1 for branch 2: Steven approves or changes `graphs/branch-2-annex11-part11.md`. Then N1 (source extraction) starts with the regulatory-analyst agent.

- Once the PDF is available: a check script that reads the tables from the PDF and compares them with `source/tables.yaml`.
- Then branch 2 (proposal: Annex 11 and 21 CFR Part 11 as automated checks on a system configuration).
