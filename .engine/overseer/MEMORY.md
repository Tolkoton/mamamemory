# Overseer cross-slice memory

Entries here are added only when a pattern recurs across 3+ slices, OR when
the user has manually ratified a pattern. Empty initially.

## Citation-or-prune rule (load-bearing)

Every entry in this file MUST cite at least two ledger.md entries by
date+slice. Uncited entries are deleted on next read. This prevents
memory pollution and confabulation amplification.

## Source-of-truth pointers

- Project conventions: `CLAUDE.md`
- Slice ledger: `.engine/PROGRESS.md`
- Architectural decisions: `docs/adr/`
- TDD discipline: slice-builder skill
- Overseer ledger: `.engine/overseer/ledger.md`
- Human escalations log: `.engine/overseer/escalations.md`
- Self-improvement proposals: `.engine/overseer/audit.md`

## Cross-slice patterns

## 2026-11-19 — PROGRESS marks a slice DONE only when every line of its sealed exit criterion is met or pa

PROGRESS marks a slice DONE only when every line of its sealed exit criterion is met or parked on the board; until then CODE COMPLETE — SMOKE PENDING/PARKED.

Cited: c3974d9a; 4d5a1f1f. Origin: lesson #c3974d9a (overseer, tools-speed, 2026-11-16).
