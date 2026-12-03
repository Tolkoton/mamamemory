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

Cited: 2026-11-16 tools-speed (overseer BLOCK #1 false-DONE); 2026-11-18 walker-mode (overseer BLOCK #1 false-DONE). Origin: lesson #c3974d9a (overseer, tools-speed, 2026-11-16).

## 2026-12-02 — A change to a tool description or prompt is proven only by the full eval run (scripts/eval

A change to a tool description or prompt is proven only by the full eval run (scripts/eval_run.py), not by an isolated spike of the one case: the move-both regression passed 10/10 alone and failed in full runs; and two full runs with no S2 code flip unrelated cases 3/3↔2/3 — read the runner's ok (more than half), not k==runs.

Cited: 2026-12-02 rename-core-move-both (BLOCK #1, then PASS on full eval); 2026-12-02 name-by-time (PASS, full eval 20261202T195740Z). Origin: lesson #48779b15 (overseer, name-by-time, 2026-12-02).
