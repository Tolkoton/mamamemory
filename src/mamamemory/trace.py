"""Траса однієї відповіді `POST /api/message` (turn-trace, F8 S1): один рядок журналу `{"event": "turn", …}`.

Збирач запиту живе в `contextvars`: його відкриває HTTP-шар (`turn`), наповнюють `AI` (виклики моделі),
`assistant.handle_message` і `planning.try_answer_when` (кроки, намір, інструменти); без відкритого збирача
кожна функція нічого не робить. Будь-який виняток усередині — рядок `TraceFailed`, відповідь та сама.
Не робить: вивантаження, випадків, прогонів (F8 S2–S4); маскування.
"""

import copy
import dataclasses
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from functools import wraps
from typing import Any

LIMIT_BYTES = 64 * 1024
"""Рядок, довший за це в байтах UTF-8, друкується без входів кроків (`context_cut`)."""


@dataclasses.dataclass
class _Turn:
    head: dict[str, Any]
    path: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    tools: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    calls: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    intent: str | None = None


_TURN: ContextVar[_Turn | None] = ContextVar("turn", default=None)


def _safe[**P](fn: Callable[P, None]) -> Callable[P, None]:
    """Нічого без відкритого збирача; виняток — рядок `TraceFailed` без подробиць, далі не йде."""

    @wraps(fn)
    def run(*args: P.args, **kwargs: P.kwargs) -> None:
        if _TURN.get() is None:
            return
        try:
            fn(*args, **kwargs)
        except Exception:
            print(json.dumps({"event": "error", "kind": "TraceFailed"}), flush=True)

    return run


@contextmanager
def turn(
    *, account: str, conversation: str | None, message_id: str, text: str, revision: str, now: datetime
) -> Iterator[None]:
    """Відкриває збирач запиту; на виході нічого не друкує сам."""
    head = {
        "at": _jsonable(now), "revision": revision, "account": account, "conversation": conversation,
        "message_id": message_id, "text": text,
    }  # fmt: skip
    token = _TURN.set(_Turn(head))
    try:
        yield
    finally:
        _TURN.reset(token)


@_safe
def step(name: str, input: dict[str, Any] | None = None, result: str | None = None) -> None:
    """Крок шляху (`pending`, `loop`, `which`, `short`, `clarify`, `route`); вхід — копія в цю мить."""
    copied = _jsonable(copy.deepcopy(input))
    json.dumps(copied, ensure_ascii=False)
    _open().path.append({"step": name, "input": copied, "result": result})


@_safe
def call(task_type: str, model: str, seconds: float, outcome: str) -> None:
    """Виклик моделі: тип, модель, секунди, `"ok"` чи ім'я класу винятку."""
    _open().calls.append(
        {"type": task_type, "model": model, "seconds": round(seconds, 3), "outcome": outcome}
    )


@_safe
def tool(name: str, args: dict[str, Any]) -> None:
    """Інструмент, покликаний циклом, з аргументами."""
    copied = _jsonable(copy.deepcopy(args))
    json.dumps(copied, ensure_ascii=False)
    _open().tools.append({"name": name, "args": copied})


@_safe
def intent(name: str) -> None:
    """Намір маршрутизатора."""
    _open().intent = name


def last_tool() -> str | None:
    """Ім'я останнього інструмента відкритого збирача (результат кроку `loop`); без збирача — `None`."""
    current = _TURN.get()
    return current.tools[-1]["name"] if current is not None and current.tools else None


@_safe
def emit(reply_text: str, reply_kind: str, seconds: float, error: str | None) -> None:
    """Один рядок `{"event": "turn", …}` відкритого збирача; понад `LIMIT_BYTES` — без входів кроків."""
    current = _open()
    record = {
        "event": "turn", **current.head, "path": current.path, "context_cut": False, "intent": current.intent,
        "tools": current.tools, "reply": {"text": reply_text, "kind": reply_kind}, "calls": current.calls,
        "seconds": round(seconds, 3), "error": error,
    }  # fmt: skip
    line = json.dumps(record, ensure_ascii=False)
    if len(line.encode("utf-8")) > LIMIT_BYTES:
        cut = [{**item, "input": None} for item in current.path]
        line = json.dumps(record | {"path": cut, "context_cut": True}, ensure_ascii=False)
    print(line, flush=True)


def _open() -> _Turn:
    current = _TURN.get()
    if current is None:
        raise LookupError("no open turn")
    return current


def _jsonable(value: Any) -> Any:
    """Вхід кроку для JSON: питання — `{kind, id}`, час — ISO UTC, словники й списки — вглиб."""
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    if dataclasses.is_dataclass(value) and not isinstance(value, type) and hasattr(value, "kind"):
        return {"kind": value.kind, "id": getattr(value, "id", None)}
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(item) for item in value]
    return value
