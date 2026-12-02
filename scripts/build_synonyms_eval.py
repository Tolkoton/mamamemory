"""Eval cases of loop-synonyms (f11 S5, card 1725), kind `loop`: the synonym phrases of
`poc/spike_synonyms.py` (P-LOOP-SYNONYMS-BASE) with the same exchanges, so `scripts/eval_run.py` keeps them on
the loop model (3 runs each): every verb of a group → the group's tool, each neighbour → its own tool, an
unclear phrase → no tool. «викресли …» is left out while the owner decides what it means (tasks/blocked/1735).

    uv run python scripts/build_synonyms_eval.py   # writes evals/synonyms.jsonl
"""

import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 2, 8, 30, tzinfo=UTC)
OWNER_DECIDES = {"del-vykresly"}


def _spike() -> Any:
    spec = importlib.util.spec_from_file_location("spike_synonyms", ROOT / "poc" / "spike_synonyms.py")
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
    expect: dict[str, Any] = (
        {"no_tool": True}
        if expected.get("no_tool")
        else {
            "tool": expected["tool"],
            "args_contain": {"*": [expected["title"]]} if "title" in expected else {},
        }
    )
    return {
        "id": f"synonyms-{name}",
        "kind": "loop",
        "phrase": phrase,
        "input": {
            "memory": "# MEMORY.md",
            "exchanges": items,
            "zone": "Europe/Berlin",
            "now": NOW.isoformat(),
        },
        "expect": expect,
        "source": "spike:loop-synonyms",
    }


def main() -> int:
    rows = [_case(*case) for case in _spike().CASES if case[0] not in OWNER_DECIDES]
    path = ROOT / "evals" / "synonyms.jsonl"
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    print(f"{path.relative_to(ROOT)}: {len(rows)} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
