"""Eval cases of cannot-do (f11 S4), kind `loop`: the spike's phrases (`poc/spike_cannot_do.py`,
P-LOOP-CANNOT) with the same exchanges, so `scripts/eval_run.py` judges the loop model on them (3 runs each):
the S17 changes → `cannot_do`, each neighbour → its own tool, an unclear phrase → no tool.

    uv run python scripts/build_cannot_do_eval.py   # writes evals/cannot-do.jsonl
"""

import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 2, 8, 30, tzinfo=UTC)


def _spike() -> Any:
    spec = importlib.util.spec_from_file_location("spike_cannot_do", ROOT / "poc" / "spike_cannot_do.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _case(
    name: str, exchanges: list[tuple[str, str]], phrase: str, expected: dict[str, Any]
) -> dict[str, Any]:
    items = [
        {
            "said": said,
            "answered": answered,
            "at": (NOW - timedelta(minutes=2 * (len(exchanges) - n))).isoformat(),
        }
        for n, (said, answered) in enumerate(exchanges)
    ]
    tool = expected["tool"]
    expect: dict[str, Any] = {"no_tool": True} if tool is None else {"tool": tool, "args_contain": {}}
    return {
        "id": f"cannot-do-{name}",
        "kind": "loop",
        "phrase": phrase,
        "input": {
            "memory": "# MEMORY.md",
            "exchanges": items,
            "zone": "Europe/Berlin",
            "now": NOW.isoformat(),
        },
        "expect": expect,
        "source": "spike:cannot-do",
    }


def main() -> int:
    rows = [_case(*case) for case in _spike().CASES]
    path = ROOT / "evals" / "cannot-do.jsonl"
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    print(f"{path.relative_to(ROOT)}: {len(rows)} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
