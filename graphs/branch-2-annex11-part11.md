# Graph — Branch 2: computerised systems (EU GMP Annex 11 and 21 CFR Part 11)

Status: **gate 1 passed (Steven, 2026-12-17)** · gate 2 passed (2026-12-17) · N1–N8 done · gate 3 passed (Steven, 2026-12-17)
Level: **Large** (several deliverables, multi-session, objectively verifiable)
Workflow: `docs/agent-workflow.md`; the main session is the project manager (`CLAUDE.md`).

## Why this branch

Computerised system validation is where a large share of manual GMP checking sits: verifying, system by system, that audit trails, signatures, access control and backups are configured as the regulations require, and re-verifying after every change. Most of those requirements are deterministic. This branch makes them executable and checks them against a **system configuration export**, producing the evidence an OQ would otherwise produce by hand, and producing it again after every change.

## Inputs

| Field | Value |
|---|---|
| Task | Register of the Annex 11 and Part 11 requirements, executable checks for the deterministic ones, run against fictitious configuration exports of a GxP system, with an automatically generated verification report |
| Scope | EU GMP Annex 11 (2011, in force): all 17 sections and the principle. 21 CFR Part 11: Subpart B (11.10, 11.30, 11.50, 11.70) and Subpart C (11.100, 11.200, 11.300) |
| Watch item | Draft Annex 11 (July 2025): mapped to the 2011 requirements and marked as "draft", so the register can switch when the final text appears; not implemented as rules yet |
| Out of scope | System-specific validation deliverables (URS, risk assessment content), supplier audits, Annex 22 (AI) |
| Deliverable | `register/annex11_part11.yaml`, `source/annex11_part11_extract.md`, `tests/fixtures/annex11/`, DMN rules, Python reference, test cases, comparison, mutation test, `docs/explanation-annex11.md`, a generated verification report |
| Sources | EudraLex Vol. 4 Annex 11 (European Commission), 21 CFR Part 11 (eCFR), FDA Part 11 scope guidance (2003), draft Annex 11 (2025) |
| Allowed changes | Files in this repository. Push only after gate 3 |
| Limit | At most 3 rounds per loop; escalate to Steven after that |

## Gates

| Gate | When | Steven decides |
|---|---|---|
| 1 | Now | This graph: scope, nodes, acceptance criteria |
| 2 | After N2 | The register: every interpretation choice and every company parameter |
| 3 | After N8 | Push to GitHub (release) |

## Acceptance criteria

1. Every requirement in the register cites an existing paragraph of Annex 11 or Part 11, and the extract covers every paragraph in scope (checked in code).
2. Every requirement has a type; open norms (for example "appropriate controls", risk management, supplier assessment) are marked as not executable with an implementation note, never filled in silently.
3. Company choices (password length, lockout threshold, inactivity time-out, periodic review interval, audit trail review frequency) are input parameters with no default.
4. At least 3 test cases per executable requirement, every rule step reached, every `invalid_input` path covered (checked in code).
5. DMN, Python reference and expected outcome agree on 100% of the cases; a mutation test shows the comparison catches a changed rule.
6. Running the checks on the fixtures produces a verification report that lists, per requirement: source paragraph, result (pass / fail / not executable), and the configuration items it looked at.
7. Overviews regenerated; CI green.

## Executable candidates (to be confirmed in N2 and at gate 2)

| Area | Annex 11 | Part 11 | Example check on a configuration export |
|---|---|---|---|
| Audit trail | §9 | 11.10(e) | Enabled for GMP-relevant records; not editable or disableable by users; captures who, what, when, old and new value, reason |
| Electronic signature content | §14 | 11.50 | Signature shows printed name, date and time, and meaning |
| Signature-record link | §14 | 11.70 | Signatures cannot be copied or transferred to other records |
| Signature components | §14 | 11.200(a) | Two components (ID + password) for the first signing in a session |
| Unique user IDs | §12 | 11.100(a), 11.300(a) | No shared or generic accounts with GMP rights |
| Passwords | §12 | 11.300(b) | Expiry and complexity meet the company parameters |
| Failed log-ins | §12 | 11.300(d) | Lockout after the company threshold and attempts are logged |
| Role separation | §12 | 11.10(d), (g) | No user holds both administrator and GMP-user rights; changes to rights are logged |
| Periodic evaluation | §11 | — | Last periodic review within the company interval |
| Backup | §7.2 | 11.10(c) | Backups are scheduled and the last restore test is within the company interval |
| Time | §9, §14 | 11.10(e) | System clock synchronised; time stamps include time zone |

## Nodes

| Node | Owner | Input | Output | Check |
|---|---|---|---|---|
| **N1 Source extraction** | regulatory-analyst | Official texts | `source/annex11_part11_extract.md`, draft-2025 mapping | Every paragraph in scope has a row (code) |
| **N2 Register** | regulatory-analyst ⇄ qa-reviewer | N1 | `register/annex11_part11.yaml`, glossary additions, review findings log | Schema and references (code); "no open findings" or open questions listed → **gate 2** |
| **N3 Configuration model and fixtures** | test-designer | N2 | Schema of a configuration export; `tests/fixtures/annex11/`: one compliant system and one non-compliant variant per requirement | Schema validation of every fixture (code) |
| **N4 Test cases** | test-designer | N2, N3 | `tests/generate_annex11_cases.py`, `tests/annex11_cases.yaml` | Coverage per requirement and per rule step (code) |
| **N5 DMN rules** | rule-author | N2, N3 schema | `rules/a11_*.dmn`, engine extension, smoke tests | Loads; numbers equal to source; pytest |
| **N6 Python reference** | independent-implementer | N2, N3 schema | `reference/annex11.py`, pytest | pytest; built without seeing N5 or N4 |
| **N7 Verification** | code (project manager runs it) | N4, N5, N6 | `checks/comparison_annex11.csv`, mutation test result | 0 differences; mutation caught |
| **N8 Report, traceability, documentation** | code + documentation | N2, N7 | `tools/verification_report.py` → `docs/annex11-verification-report.md`; traceability; `docs/explanation-annex11.md`; roadmap B2 → done | Report and matrix complete (code); overviews current; CI green → **gate 3** |

## Dependencies

```
N1 → N2 ──(gate 2)──→ N3 → N4 ─┐
                        ├────→ N5 ─┼→ N7 → N8 ──(gate 3)
                        └────→ N6 ─┘
```

N5 and N6 need only the register and the configuration schema from N3, not the fixtures or cases; N4, N5 and N6 run in parallel without seeing each other.

## Risks

- **Interpretation load:** Annex 11 (2011) is short and principle-based; much will be open norm. The register will say so explicitly rather than over-formalise.
- **Draft Annex 11 (2025):** much more detailed. If it is finalised during the branch, the project manager pauses and brings a scope change to Steven.
- **Fictitious configuration:** real systems export differently. The schema is kept generic, with a mapping layer per system as a later step.
