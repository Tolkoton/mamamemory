"""Запис після «так» — рівно раз: транзакція `shown → writing`, рядки кроку, результати, `done`.

Джерело: docs/architecture.md — 2.6 «Згода» («пише в транзакції рівно раз»; «У продукті лише `gate/apply.py`
імпортує … `folders/create.py`»), 3.2 (таблиця станів: рядки «Так» і «записано»; `writing_at`), 4.5 «Де
тримається згода»; docs/essence.md — E-17, E-47, E-50; «достатньо одного повідомлення» [власник, 2026-11-14];
«система питає, а потім створює сама» [власник, 2026-10-23].

Лише той виклик, що перевів питання з `shown` у `writing`, пише; питання вже `writing` чи `done` — той самий
підсумок без запису. Поки що єдиний вид рядка — `folder_create` (картка 16); «Ні» — картка 17.
"""

from datetime import UTC, datetime
from typing import Any

from mamamemory.folders import create
from mamamemory.gate.questions import DONE, QUESTIONS, SHOWN, TALKS, WRITING, item
from mamamemory.store.account import Account

FOLDER_CREATE = "folder_create"


def apply(account: Account, question_id: str) -> dict[str, Any]:
    """«Так» на питання `questions/{question_id}`: підсумок — елемент питання зі `state=done` без дій."""
    path = f"{QUESTIONS}/{question_id}"
    now = datetime.now(UTC)
    took: list[bool] = []

    def take(current: dict[str, Any] | None) -> dict[str, Any] | None:
        took.clear()
        if current is None or current.get("state") != SHOWN:
            return None
        took.append(True)
        return {**current, "state": WRITING, "writing_at": now.isoformat()}

    taken = account.change(path, take)
    if not took or taken is None:
        return summary(account.get(path) or {}, question_id)

    steps: list[dict[str, Any]] = [dict(step) for step in taken.get("steps") or []]
    cursor = int(taken.get("cursor") or 0)
    step = steps[cursor]
    ops = [dict(op) for op in step.get("ops") or []]
    for op in ops:
        if op.get("result") is not None:
            continue
        if op.get("op") != FOLDER_CREATE:
            raise ValueError(f"невідомий рядок питання: {op.get('op')!r}")
        op["result"] = create.create(account, str(op.get("title") or ""), question_id, now)
    steps[cursor] = {**step, "ops": ops, "state": DONE}
    done = {**taken, "steps": steps, "state": DONE}
    account.set(path, done)
    _release(account, str(taken.get("talk") or ""), question_id)
    return summary(done, question_id)


def summary(question: dict[str, Any], question_id: str) -> dict[str, Any]:
    """Елемент питання в його нинішньому стані, без дій: текст поточного кроку."""
    steps = question.get("steps") or []
    cursor = int(question.get("cursor") or 0)
    text = str(steps[cursor].get("text") or "") if 0 <= cursor < len(steps) else ""
    state = str(question.get("state") or "")
    return item(question_id, DONE if state in (WRITING, DONE) else state, text, [])


def _release(account: Account, talk: str, question_id: str) -> None:
    """Знімає `talks/{talk}.live`, лише якщо там досі це питання."""
    if not talk:
        return

    def release(current: dict[str, Any] | None) -> dict[str, Any] | None:
        if current is None or current.get("live") != question_id:
            return None
        return {**current, "live": None}

    account.change(f"{TALKS}/{talk}", release)
