"""Історія для моделі: `contents` ходу як записи JSON і збирання їх з ходів розмови.

Джерело: docs/architecture.md — 2.7 «Розмова» (цілі `Content` кожного ходу з thought signatures, останні 30
ходів, до 400 000 байт), 3.2 (`talks/{talk}/turns/{turn}`, «Історія для моделі»: відповідь інструмента до 2 000
знаків у збереженому); docs/essence.md — урок 3 (`candidates[0].content` у історію без змін); основа — `_entry`,
`_cut`, `trimmed`, `_shorter_results`, `_size`, сталі `HISTORY_TURNS`, `HISTORY_BYTES`, `CUT_RESULT_CHARS`, `CUT`
у `src/mamamemory/lead.py` гілки `backup/before-rewrite-2026-12-17`.
"""

import json
from typing import Any

from google.genai import types

from mamamemory.store.account import Account
from mamamemory.talk.turn import DONE, TALKS, TURNS

HISTORY_TURNS = 30
HISTORY_BYTES = 400_000
CUT_RESULT_CHARS = 2_000
CUT = "…обрізано"


def cut(result: dict[str, Any], limit: int) -> dict[str, Any]:
    """Відповідь інструмента, довша за `limit` знаків JSON, — `{"cut": початок + «…обрізано»}` (старий `_cut`)."""
    dumped = json.dumps(result, ensure_ascii=False)
    return result if len(dumped) <= limit else {"cut": dumped[:limit] + CUT}


def entry(content: types.Content) -> dict[str, Any]:
    """`Content` як запис JSON (старий `_entry`): thought signatures — base64."""
    dumped: dict[str, Any] = content.model_dump(mode="json", exclude_none=True)
    return dumped


def said(text: str) -> dict[str, Any]:
    """Фраза людини записом JSON."""
    return entry(types.Content(role="user", parts=[types.Part(text=text)]))


def answered(content: types.Content) -> dict[str, Any]:
    """Відповіді функцій записом JSON, кожна — до `CUT_RESULT_CHARS` знаків (старий `_shorter_results`)."""
    item = entry(content)
    shorter = []
    for part in item.get("parts") or []:
        response = part.get("function_response")
        if response:
            part = part | {
                "function_response": response | {"response": cut(response.get("response") or {}, CUT_RESULT_CHARS)}
            }
        shorter.append(part)
    return item | {"parts": shorter}


def content(item: dict[str, Any]) -> types.Content:
    """Запис JSON → `Content`: через JSON, щоб base64 thought signature стала тими самими байтами."""
    return types.Content.model_validate_json(json.dumps(item, ensure_ascii=False))


def history(account: Account, talk: str) -> list[types.Content]:
    """`contents` ходів розмови у стані `done` за `at`: останні `HISTORY_TURNS`, і поки JSON більший за
    `HISTORY_BYTES` байт — без найстарішого ходу (старий `trimmed`)."""
    turns = [data for _, data in account.list(f"{TALKS}/{talk}/{TURNS}") if data.get("state") == DONE]
    turns.sort(key=lambda data: str(data.get("at") or ""))
    kept = [list(data.get("contents") or []) for data in turns[-HISTORY_TURNS:]]
    while kept and _size([item for turn in kept for item in turn]) > HISTORY_BYTES:
        kept.pop(0)
    return [content(item) for turn in kept for item in turn]


def _size(items: list[dict[str, Any]]) -> int:
    return len(json.dumps(items, ensure_ascii=False).encode())
