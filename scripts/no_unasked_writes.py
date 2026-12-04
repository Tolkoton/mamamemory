"""Model-leads exit check: how many rows of a `real_eval` result wrote to Calendar or Tasks without «так».

    uv run python scripts/no_unasked_writes.py evals/local/results/real-<stamp>-<sha7>.json

A row counts when its `writes` has a non-empty `added` or `removed` and either its text is not
`planning.plan_yes`, or the previous row of the same conversation showed no plan of the model
(`reply.plan`, or `reply.question` of kind `plan` — the reply to «ні», J-5 S6 —
with an id starting `lead-`). Writes of a press
(`/api/plan/confirm`) are not in `writes` (`src/mamamemory/real_eval.py` takes the snapshot after the press).
Prints the count, then one line per such row; exit 0 when it is 0, else 1.
"""

import json
import sys
from pathlib import Path
from typing import Any

from mamamemory import planning


def wrote(row: dict[str, Any]) -> bool:
    writes = row.get("writes") or {}
    return any(
        writes.get(kind, {}).get(side) for kind in ("calendar", "tasks") for side in ("added", "removed")
    )


def asked(previous: dict[str, Any] | None) -> bool:
    reply = (previous or {}).get("reply") or {}
    plan = reply.get("plan") or {}
    question = reply.get("question") or {}
    on_plan = question.get("kind") == "plan" and str(question.get("id") or "").startswith("lead-")
    return str(plan.get("plan_id") or "").startswith("lead-") or on_plan


def unasked(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    found, previous = [], None
    for row in rows:
        if previous is not None and previous["conversation"] != row["conversation"]:
            previous = None
        if wrote(row) and not (planning.plan_yes(row["text"]) and asked(previous)):
            found.append(row)
        previous = row
    return found


if __name__ == "__main__":
    rows = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["turns"]
    found = unasked(rows)
    print(len(found))
    for row in found:
        writes = json.dumps(row["writes"], ensure_ascii=False)
        print(f"{row['conversation']}#{row['n']}: {row['text']!r} → {writes}")
    sys.exit(0 if not found else 1)
