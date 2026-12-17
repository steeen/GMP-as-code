# Agent workflow

**Status: approved by Steven on 2026-12-17.** Subagents are defined in `.claude/agents/`; the main session acts as project manager (`CLAUDE.md`). Branch 2 is the first branch run this way; its graph is in `graphs/branch-2-annex11-part11.md`.

## Goal

Make adherence to GMP, and the checking of it, drastically simpler, starting with pharmaceutical production and the disciplines that carry the most manual checking: verification, validation, QA and CSV. The project gets there one branch at a time (see the [regulatory map](overview.md#which-regulation-covers-which-part-of-production)). This workflow is how each branch gets built: quickly, repeatably and with the evidence an inspector would expect.

## The one design rule

**Agents write and propose. Deterministic code verifies. A human approves.**

This follows from GMP itself. A rule set that decides whether a cleanroom result is an excursion must give the same answer every time and must be traceable. Language models are neither deterministic nor self-evidencing, and the EU's draft Annex 22 (July 2025) proposed keeping such probabilistic models out of critical GMP applications altogether ([EMA](https://www.ema.europa.eu/nl/events/good-manufacturing-practice-multistakeholder-workshop-expert-contributions-artificial-intelligence-guidance-development-annex-22)). The final text is still under discussion. Here agents are therefore used where they are strong (reading regulation, drafting, challenging), never as the judge:

- every pass/fail decision is made by code (the checks, the comparison of two independent implementations, the mutation test);
- every interpretation of regulatory text is approved by a person.

![Agent workflow per branch](agent-workflow.svg)

## Roles

| Role | Kind | Does | Never does |
|---|---|---|---|
| Project manager | agent | Turns the roadmap into a branch graph, assigns nodes, tracks `progress.md`, enforces gates and retry limits | Write rules, tests or interpretations |
| Regulatory analyst | agent | Extracts the paragraphs in scope, writes the register with exact references, marks open norms | Fill in company parameters |
| QA reviewer | agent | Challenges every interpretation against the source text, as an inspector would | Approve; it only raises findings |
| Test designer | agent | Writes test cases from the register only: below, at and above every limit, plus edge cases | See the implementations |
| Rule author | agent | Writes the DMN decision tables | See the reference or the tests |
| Independent implementer | agent | Writes the Python reference | See the DMN or the tests |
| Verifier | code | Runs all checks, compares both implementations with the expected outcomes, runs the mutation test | Use a model |
| Documentation | agent + code | Regenerates the overviews, updates the narrative | Change rules |
| Regulatory watch | agent, scheduled | Scans official sources weekly for changes in the regulations in scope and reports them to Steven | Change the repository |
| Steven (QA) | human | Approves the plan (gate 1), the interpretation (gate 2) and the release (gate 3) | — |

## Loops

- **Review loop (register):** analyst drafts, reviewer raises findings, analyst revises. At most 3 rounds; anything still open goes to gate 2 as an explicit question.
- **Repair loop (implementation):** when the verifier fails, only the failing node is sent back, with the failing cases as evidence. At most 3 attempts, then the project manager escalates to Steven. A check is never weakened to pass.
- **Watch loop (regulation):** a scheduled run every Monday compares the regulations in scope with `docs/roadmap.yaml` and reports changes to Steven, for example the final Annex 11 or Annex 22. It never changes the repository; a change of scope goes through the gates like any other.

## Which route: research summary

Options compared (December 2026):

| Route | Strength | Weakness for this project |
|---|---|---|
| **Claude Code with subagents** (`.claude/agents/*.md`) | No infrastructure; state lives in git; already how branch 1 was built | Runs while a session runs; subagents cannot start further subagents, so the project manager must coordinate everything itself ([docs](https://code.claude.com/docs/en/agent-sdk/subagents)) |
| **Claude Agent SDK** (Python) | Same agents, but scriptable: can run unattended, on a schedule or in CI | Tied to one model provider |
| **LangGraph** | Explicit state machine with checkpoints: good for audit trails and resuming | More code to maintain; the graph here is small |
| **CrewAI** | Fast to set up role-based teams | Less deterministic, higher token use per step, weaker fit for an auditable process |

**Recommendation:** a two-step route.

1. **Now:** Claude Code with the roles above as subagent files, the main session as project manager, git as shared state, GitHub Actions as the deterministic verifier, and pull requests as gates. This costs nothing to set up and keeps every step visible in the repository.
2. **When branches must run unattended:** a small Python graph runner that reads the branch graph from YAML and calls the same agents through the Claude Agent SDK. The routing between nodes stays in code, not in a model, so every run is reproducible. LangGraph is the fallback if the graphs start to branch and resume in complex ways.

In both steps the agents are interchangeable; the register, the checks and the gates are the durable part.

## First use: branch 2 (Annex 11 and 21 CFR Part 11)

Branch 2 is the natural test of the workflow, because it is where CSV and CSA gain most:

| Node | Owner | Output |
|---|---|---|
| Plan | project manager | `graphs/branch-2-annex11-part11.md` → gate 1 |
| Source + register | regulatory analyst ⇄ QA reviewer | `register/annex11_part11.yaml`: Annex 11 (2011, with the 2025 draft as a watch item) and Part 11 requirements, typed and referenced → gate 2 |
| System model | test designer | A fictitious configuration export of a GxP system (users, roles, audit trail settings, signature settings, backup), with compliant and non-compliant variants |
| Rules | rule author | DMN tables for the deterministic requirements (audit trail on and protected, signature components, password policy, role separation, periodic review due) |
| Reference | independent implementer | Python reference |
| Verify | verifier | Comparison, mutation test, coverage |
| Report | documentation | An automatically generated "configuration verification report": in effect the evidence for a large part of an OQ |

## Approval (2026-12-17)

Steven approved this workflow. Done as a result:

- subagent files in `.claude/agents/`: `regulatory-analyst`, `qa-reviewer`, `test-designer`, `rule-author`, `independent-implementer`, `documentation`;
- the project manager role in `CLAUDE.md`;
- the plan for branch 2 in `graphs/branch-2-annex11-part11.md`, waiting at gate 1;
- a weekly regulatory watch as a scheduled task (Mondays, read-only, reports to Steven).
