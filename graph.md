# Graph index

Each branch has its own graph in `graphs/`. The main session acts as project manager (see `CLAUDE.md` and `docs/agent-workflow.md`).

| Branch | Graph | Status |
|---|---|---|
| B1 Cleanrooms and environmental monitoring (Annex 1) | [graphs/branch-1-annex1.md](graphs/branch-1-annex1.md) | executed |
| B2 Computerised systems (Annex 11, 21 CFR Part 11) | [graphs/branch-2-annex11-part11.md](graphs/branch-2-annex11-part11.md) | N1–N8 done · gate 3 passed (Steven, 2026-12-17) |
| B3 Qualification and validation (Annex 15, 21 CFR 211, FDA PV 2011) | [graphs/branch-3-annex15.md](graphs/branch-3-annex15.md) | gate 1 and gate 2 passed (2026-12-17) · N1–N8 done (2026-12-18) · awaiting gate 3 |

## Confirmed rules for every branch

- The register is the only specification; the implementations read nothing else.
- Two independent implementations (DMN + Python), built without seeing each other's code or the test cases.
- Limit values live in one place (`source/`); the DMN values are checked against that source in a test.
- Every comparison gets a mutation test: a deliberate error must produce a failure.
- Company parameters and open norms are never filled in silently.
- Agents propose, code verifies, Steven approves at three gates (plan, register, release).
- All text and identifiers are in English; names follow `docs/glossary.md`.
