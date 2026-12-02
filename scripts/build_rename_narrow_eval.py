"""Eval cases of rename-narrow-name (f11 S3a): kind `loop` from the 10 narrow phrases of
`poc/spike_rename_narrow.py` (P-LOOP-NARROW) — the eight without text with `ask` and `args_empty`, the two
with a text with it — and kind `rename_answer` from the 33 phrases of `poc/spike_rename_classify.py`
(P-RENAME-CLASSIFY, with the J-2 S18 interference rows), so `scripts/eval_run.py` judges both (3 runs each).

    uv run python scripts/build_rename_narrow_eval.py   # writes evals/rename-narrow.jsonl
"""

import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 2, 8, 30, tzinfo=UTC)
ZONE = "Europe/Berlin"
STRIPPED = {"е-е розказати Сему": "розказати Сему"}


def _module(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / "poc" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _exchanges(exchanges: list[tuple[str, str]]) -> list[dict[str, str]]:
    return [
        {
            "said": said,
            "answered": answered,
            "at": (NOW - timedelta(minutes=2 * (len(exchanges) - n))).isoformat(),
        }
        for n, (said, answered) in enumerate(exchanges)
    ]


def _loop(
    name: str, exchanges: list[tuple[str, str]], phrase: str, expected: dict[str, Any]
) -> dict[str, Any]:
    if expected.get("empty"):
        expect = {
            "tool": "rename",
            "args_contain": {"ask": [expected["ask"]]},
            "args_empty": ["append", "new_title"],
        }
    else:
        key = "append" if "append" in expected else "new_title"
        expect = {"tool": "rename", "args_contain": {key: [expected[key]]}}
    return {
        "id": f"rename-narrow-{name}",
        "kind": "loop",
        "phrase": phrase,
        "input": {
            "memory": "# MEMORY.md",
            "exchanges": _exchanges(exchanges),
            "zone": ZONE,
            "now": NOW.isoformat(),
        },
        "expect": expect,
        "source": "spike:rename-narrow-name",
    }


def _answer(number: int, stage: str, title: str, phrase: str, want: str) -> dict[str, Any]:
    expect = {"kind": "other"} if want == "other" else {"kind": "text", "text": STRIPPED.get(phrase, phrase)}
    return {
        "id": f"rename-answer-{number}",
        "kind": "rename_answer",
        "phrase": phrase,
        "input": {"stage": stage, "item": {"title": title}, "zone": ZONE, "now": NOW.isoformat()},
        "expect": expect,
        "source": "spike:rename-narrow-name",
    }


def main() -> int:
    rows = [_loop(*case) for case in _module("spike_rename_narrow").NARROW]
    rows += [_answer(n, *case) for n, case in enumerate(_module("spike_rename_classify").CASES, start=1)]
    path = ROOT / "evals" / "rename-narrow.jsonl"
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    print(f"{path.relative_to(ROOT)}: {len(rows)} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
