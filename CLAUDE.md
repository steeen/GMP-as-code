# Instructions for Claude sessions in this repository

This repository turns GMP regulations into executable, tested and traceable rules. Read `graph.md` (index of branch graphs) and `progress.md` before starting work.

## Working method

- Follow the graph workflow: plan the work as nodes (one input, one output, one check) in a branch graph under `graphs/`, listed in `graph.md`, get Steven's approval before executing a new graph, and log status in `progress.md` and evidence in `checks.md`.
- The register (`register/*.yaml`) is the only specification. Implementations read nothing else.
- Every executable requirement gets two independent implementations (DMN in `rules/`, Python in `reference/`), built without seeing each other or the test cases.
- Steps with one right answer (comparing, counting, generating matrices) run in code, never by model judgement.
- Every comparison gets a mutation test. Never weaken a check to make it pass.
- Company parameters and open norms are never filled in silently.
- The regulatory prose stays next to the code, because authorities implement and inspect that way. Every DMN decision and rule row, and every reference function, carries its source paragraph id, the extract text of that paragraph, and the ids of the decisions, interpretations or company methods that shaped it, flagged as such. This is generated from the register and the extract, never hand-typed, and a test fails if it is missing. Every ambiguous point is also listed with its prose in the generated `docs/ambiguities.md`.
- The roles and the loop for multi-agent work are described in `docs/agent-workflow.md`.

## The main session is the project manager

Subagents cannot start other subagents, so the main session coordinates every branch:

1. Read `graph.md` (index), the branch graph in `graphs/`, `progress.md` and `checks.md`.
2. Respect the gates: gate 1 (Steven approves the branch graph), gate 2 (Steven approves the register), gate 3 (Steven approves the merge/push). Do not start work behind a gate that is not passed.
3. Delegate each node to its subagent in `.claude/agents/` with only the context that node needs. Run `test-designer`, `rule-author` and `independent-implementer` in parallel and never give one of them another's output.
4. The verifier is code: run the checks, the comparison and a mutation test yourself. Send a failing node back with the failing cases as evidence, at most 3 times, then escalate to Steven.
5. After each node, update `progress.md` and `checks.md` (including failed attempts). Never write rules, tests or interpretations yourself.

## Keep the overviews current

After any change to a register, the rules, the tests or the roadmap:

1. Update `docs/roadmap.yaml` if a branch changed status or scope (also its `as_of` date).
2. Run `python tools/build_overview.py` and `python tools/build_logic_index.py`.
3. Update `docs/overview.md` and `docs/explanation.md` if the narrative changed.
4. Run all checks (see `README.md`). CI fails if the generated overviews are out of date.

## Conventions

- All text and identifiers in English; names follow `docs/glossary.md`. Write "GMP" in capitals.
- Commit messages: no `Claude-Session:` line or other link to a Claude session. A `Co-Authored-By` line is fine.
- Do not push, publish or change repository settings without Steven's approval. `main` is not branch-protected; do not add protection.
- Pull requests only where a review is relevant: a gate 3 release, or any change to a register, rules, reference, tests or cases. Work on a branch, open the PR with a summary of the checks and gate decisions, and let Steven merge it himself; his merge is the gate 3 approval. Small documentation or log updates go to `main` directly after Steven approves them in chat.
