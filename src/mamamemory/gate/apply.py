"""Запис після «так» — рівно раз: транзакція `shown → writing`, рядки кроку, результати, `done`.

Джерело: docs/architecture.md — 2.6 «Згода» («пише в транзакції рівно раз»; «У продукті лише `gate/apply.py`
імпортує … `folders/create.py`»; «чим би питання не скінчилось, лишає моделі примітку»), 3.2 (таблиця станів:
рядки «Так», «записано», «`writing`, старше за `REQUEST_TIMEOUT_S` + 5 с»; `writing_at`), 4.5 «Де тримається
згода», 4.9 п. 1–2; docs/essence.md — E-17, E-47, E-50; «достатньо одного повідомлення» [власник, 2026-11-14];
«система питає, а потім створює сама» [власник, 2026-10-23].

Лише той виклик, що перевів питання з `shown` (чи мертвого `writing`, не пізніше 10 хвилин від `shown_at`) у
`writing`, пише; питання вже `writing` чи `done` — той самий підсумок без запису. Поки що єдиний вид рядка —
`folder_create` (картка 16); id папки — від id питання, тож повторне «так» після мертвого `writing` папки не
двоїть.

Питання про папку для внесеного (картка 18а; 3.2 абзац «Питання про папку для внесеного», 4.5 п. 5, старий
`confirm_case`): «так» → `folders/create.py` у транзакції матеріалу кладе його в наявну чи нову папку
`c-{id матеріалу}`, тоді опис папки (`folders/notes.py`) і «Поклав у «…».»; повторне «так» на вже покладений — той
самий підсумок без запису.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from mamamemory.base import config, texts
from mamamemory.folders import create, notes
from mamamemory.gate.questions import (
    DONE,
    MATERIAL,
    QUESTIONS,
    SHOWN,
    WRITING,
    close_talk,
    effective,
    item,
    material,
    shown_text,
)
from mamamemory.store.account import Account

FOLDER_CREATE = "folder_create"
MATERIAL_PLACE = "material_place"


def apply(account: Account, question_id: str, note: str) -> dict[str, Any]:
    """«Так» на питання `questions/{question_id}`: підсумок — елемент питання зі `state=done` без дій. Після
    запису в `talks/{talk}.notes` іде `note` (`NOTE_SAID_YES` чи `NOTE_PRESSED`) з переліком записаного."""
    path = f"{QUESTIONS}/{question_id}"
    now = datetime.now(UTC)
    took: list[bool] = []

    def take(current: dict[str, Any] | None) -> dict[str, Any] | None:
        took.clear()
        if current is None or effective(current, now) != SHOWN:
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
    written = "; ".join(f"{op.get('op')} «{op.get('title')}»" for op in ops)
    close_talk(account, str(taken.get("talk") or ""), question_id, note.format(written))
    return summary(done, question_id)


def place(account: Account, talk: str, material_id: str, note: str) -> str | None:
    """«Так» на «Створити папку «…»?» матеріалу: «Поклав у «…».» (і той самий текст на вже покладений, без
    запису); None — матеріал не `pending` з `asked=create` і не покладений. Лише виклик, що поклав, пише опис
    папки (до `CALL_TIMEOUT_S`) і лишає моделі `note` (`NOTE_SAID_YES` чи `NOTE_PRESSED`), знявши живе питання."""
    now = datetime.now(UTC)
    case, took = create.place(account, material_id, now)
    if case is None:
        return None
    if took:
        placed = material(account, material_id)
        if placed is not None:
            deadline = now + timedelta(seconds=config.load().call_timeout_s)
            notes.refresh(account, case, [placed], deadline)
        close_talk(account, talk, MATERIAL + material_id, note.format(f"{MATERIAL_PLACE} «{case.name}»"))
    return texts.PLACED.text.format(name=case.name)


def summary(question: dict[str, Any], question_id: str) -> dict[str, Any]:
    """Елемент питання в його нинішньому стані, без дій: текст поточного кроку; пропозиція `expired` — з рядком
    «Не записано.» під ним (`shown_text`, картка 26)."""
    state = str(question.get("state") or "")
    return item(question_id, DONE if state in (WRITING, DONE) else state, shown_text(question, state), [])
