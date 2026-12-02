"""Eval cases of rename-core (f11 S1), kind `loop`: the spike's phrases (`poc/spike_rename.py`, P-LOOP-RENAME)
with the same exchanges, so `scripts/eval_run.py` judges the loop model on them (3 runs each).

    uv run python scripts/build_rename_eval.py   # writes evals/rename.jsonl

«ні, допиши Z» under a live question is parsed in code (rename-core Q3), so those spike cases are not here.
"""

import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 2, 8, 30, tzinfo=UTC)
SKIP = ("no-append-time", "no-append-name")


def _spike() -> Any:
    spec = importlib.util.spec_from_file_location("spike_rename", ROOT / "poc" / "spike_rename.py")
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
    contain = {key: [str(value)] for key, value in expected.items() if key not in ("tool", "title_not")}
    return {
        "id": name if name.startswith("rename") else f"rename-{name}",
        "kind": "loop",
        "phrase": phrase,
        "input": {
            "memory": "# MEMORY.md",
            "exchanges": items,
            "zone": "Europe/Berlin",
            "now": NOW.isoformat(),
        },
        "expect": {"tool": expected["tool"], "args_contain": contain},
        "source": "spike:rename-core",
    }


def main() -> int:
    rows = [_case(*case) for case in _spike().CASES if case[0] not in SKIP]
    path = ROOT / "evals" / "rename.jsonl"
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    print(f"{path.relative_to(ROOT)}: {len(rows)} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
