"""Contract tests of cannot-do (f11 S4) on the readings the slice planner chose for the questions Q1 and Q2.

Written by a fresh slice tester from the sealed contract `.engine/slices/cannot-do.md` and the planner's
answers of 2026-12-02 (ledger `.engine/testing/ledger.md`), without the code (catch-up).

- Q1 («before it» in I1): the planner's reading is the question the S17 phrase is sent under, with
  `reply_to`. That case is already held by the sealed Seam 3 and I1 tests of
  `tests/test_cannot_do_contract.py`; a question left live by a phrase without `reply_to` is outside the
  slice, so no test here demands anything of it.
- Q2 (the list of eval ids): the list names the cases that must be in the file, not the whole file. Besides
  them the file may hold only the two cases of ADR-0010, `cannot-do-add-to` and `cannot-do-add-to-text`,
  each expecting `rename`; nothing else, and no id twice.
"""

from pathlib import Path

EVALS = Path(__file__).resolve().parent.parent / "evals" / "cannot-do.jsonl"
NAMED = {
    "cannot-do-repeat",
    "cannot-do-repeat-no-card",
    "cannot-do-repeat-daily",
    "cannot-do-reminder",
    "cannot-do-colour",
    "cannot-do-guests",
    "cannot-do-description",
    "cannot-do-place",
    "cannot-do-guest-add",
    "cannot-do-task-repeat",
    "cannot-do-move",
    "cannot-do-time",
    "cannot-do-task-move",
    "cannot-do-rename",
    "cannot-do-rename-change",
    "cannot-do-append",
    "cannot-do-add-task",
    "cannot-do-task-done",
    "cannot-do-delete",
    "cannot-do-help",
    "cannot-do-unclear",
}
ALLOWED_EXTRA = {"cannot-do-add-to": "rename", "cannot-do-add-to-text": "rename"}
"""The two spike phrases added after the full eval (ADR-0010), each a title change."""
