"""Запис після «так» — рівно раз: транзакція `shown → writing`, рядки кроку, результати, `done`.

Джерело: docs/architecture.md — 2.6 «Згода» («пише в транзакції рівно раз»; «У продукті лише `gate/apply.py`
імпортує … `folders/create.py`»; «чим би питання не скінчилось, лишає моделі примітку»), 3.2 (таблиця станів:
рядки «Так», «записано», «`writing`, старше за `REQUEST_TIMEOUT_S` + 5 с»; `writing_at`), 4.5 «Де тримається
згода», 4.9 п. 1–2; docs/essence.md — E-17, E-47, E-50; «достатньо одного повідомлення» [власник, 2026-11-14];
«система питає, а потім створює сама» [власник, 2026-10-23].

Лише той виклик, що перевів питання з `shown` (чи мертвого `writing`, не пізніше 10 хвилин від `shown_at`) у
`writing`, пише; питання вже `writing` чи `done` — той самий підсумок без запису. Рядок `folder_create` (картка 16):
id папки — від id питання, тож повторне «так» після мертвого `writing` папки не двоїть.

Запис у календар і задачі (картка 27): docs/architecture.md — «Спільні домовленості» («Запис у Google»: запис наосліп
не повторюється, подія — власний id і читання перед створенням, задача — правило `existed`; «Хто що каже мамі»; «Хід
і відповідь»), 2.5 (химери Google: після запису Google кілька секунд віддає старе → підсумок з перечитаного з
накладеними власними записами), 2.6, 3.2 (`questions/{id}`, таблиця станів: рядок «частина рядків не записалась»),
4.2 кроки 5–7, 4.3 крок 3, 4.9 п. 1–3; docs/essence.md — E-06, E-17, E-28, E-35, E-70, уроки 14, 20, 21, 26;
docs/journeys/J-5-dodaty-podiiu-chy-zadachu.md S4 і S7. Рядки `calendar_add` і `task_add` поточного кроку пишуться
функціями `plans/write.py` по одному; `result` (id у Google) іде в `questions/{id}` одразу після запису рядка; збій
рядка не зупиняє решти; усі з `result` — `done`, частина — знову `shown` з `shown_at` = зараз і лише рядками без
`result`. Примітка моделі — `NOTE_SAID_YES` / `NOTE_PRESSED` з підсумком (`src/mamamemory/lead.py` гілки
`backup/before-rewrite-2026-12-17`).

Питання про папку для внесеного (картка 18а; 3.2 абзац «Питання про папку для внесеного», 4.5 п. 5, старий
`confirm_case`): «так» → `folders/create.py` у транзакції матеріалу кладе його в наявну чи нову папку
`c-{id матеріалу}`, тоді опис папки (`folders/notes.py`) і «Поклав у «…».»; повторне «так» на вже покладений — той
самий підсумок без запису.
"""

import time
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from mamamemory.base import clock, config, errors, texts
from mamamemory.folders import create, notes
from mamamemory.gate.questions import (
    ADD_OPS,
    CALENDAR_ADD,
    DONE,
    MATERIAL,
    QUESTIONS,
    SHOWN,
    SIGN_IN_WRITE,
    TALKS,
    TASK_ADD,
    WRITING,
    close_talk,
    effective,
    item,
    material,
    remind,
    shown_text,
    step_actions,
    step_text,
)
from mamamemory.plans import read, write
from mamamemory.store.account import Account

FOLDER_CREATE = "folder_create"
MATERIAL_PLACE = "material_place"
KNOWN_OPS = (FOLDER_CREATE, *ADD_OPS)
"""Рядки, які пише ця картка: папка (16) і додавання в календар та задачі (27). Зміни, видалення й «виконано» —
картки 28 і 28а."""


def apply(account: Account, question_id: str, note: str) -> tuple[dict[str, Any], str | None]:
    """«Так» на питання `questions/{question_id}`: (елемент питання в новому стані, текст підсумку чи None).
    Питання про папку — елемент `state=done` без тексту, як картка 16. Питання з додаванням у календар і задачі —
    `done` (чи `shown` з рядками без `result`, коли частина не записалась) і підсумок з перечитаного; на питання вже
    `done` чи `writing` — той самий підсумок без запису. Після запису в `talks/{talk}.notes` іде `note`
    (`NOTE_SAID_YES` чи `NOTE_PRESSED`) з підсумком. 401 Google на записі — `SignInAgain("записати")`."""
    path = f"{QUESTIONS}/{question_id}"
    now = datetime.now(UTC)
    took: list[bool] = []
    again: list[bool] = []
    unknown: list[str] = []

    def take(current: dict[str, Any] | None) -> dict[str, Any] | None:
        took.clear()
        again.clear()
        unknown.clear()
        if current is None or effective(current, now) != SHOWN:
            return None
        unknown.extend(str(op.get("op")) for op in _ops(current) if op.get("op") not in KNOWN_OPS)
        if unknown:
            return None
        took.append(True)
        if current.get("writing_at"):
            again.append(True)
        return {**current, "state": WRITING, "writing_at": now.isoformat()}

    taken = account.change(path, take)
    if unknown:
        raise ValueError(f"невідомий рядок питання: {unknown[0]!r}")
    if not took or taken is None:
        return answer(account, account.get(path) or {}, question_id)
    if not any(op.get("op") in ADD_OPS for op in _ops(taken)):
        return _folders(account, taken, question_id, note, now), None
    return _plans(account, taken, question_id, note, retry=bool(again))


def answer(account: Account, question: dict[str, Any], question_id: str) -> tuple[dict[str, Any], str | None]:
    """Без запису: елемент питання в нинішньому стані (`summary`) і, для питання з додаванням у календар і задачі в
    стані `done`, підсумок з перечитаного (картка 27); інакше текст None."""
    if question.get("state") == DONE and any(op.get("op") in ADD_OPS for op in _ops(question)):
        return summary(question, question_id), _summary_text(account, question, failed=False)
    return summary(question, question_id), None


def _folders(account: Account, taken: dict[str, Any], question_id: str, note: str, now: datetime) -> dict[str, Any]:
    """Рядки `folder_create` поточного кроку (картка 16)."""
    path = f"{QUESTIONS}/{question_id}"
    steps: list[dict[str, Any]] = [dict(step) for step in taken.get("steps") or []]
    cursor = int(taken.get("cursor") or 0)
    step = steps[cursor]
    ops = [dict(op) for op in step.get("ops") or []]
    for op in ops:
        if op.get("result") is None:
            op["result"] = create.create(account, str(op.get("title") or ""), question_id, now)
    steps[cursor] = {**step, "ops": ops, "state": DONE}
    done = {**taken, "steps": steps, "state": DONE}
    account.set(path, done)
    written = "; ".join(f"{op.get('op')} «{op.get('title')}»" for op in ops)
    close_talk(account, str(taken.get("talk") or ""), question_id, note.format(written))
    return summary(done, question_id)


def _plans(
    account: Account, taken: dict[str, Any], question_id: str, note: str, *, retry: bool
) -> tuple[dict[str, Any], str]:
    """Рядки `calendar_add` і `task_add` поточного кроку — по одному, лише рядки без `result`; `retry` — до цього
    переходу `writing_at` уже стояв (повтор після обриву чи збою), тоді задача спершу шукається в списку."""
    talk = str(taken.get("talk") or "")
    zone = _zone(account, talk)
    cursor = int(taken.get("cursor") or 0)
    ops = [dict(op) for op in (taken.get("steps") or [])[cursor].get("ops") or []]
    open_tasks: list[read.Task] | None = None
    wrote = False
    signed_out: errors.SignInAgain | None = None
    for index, op in enumerate(ops):
        if op.get("result") is not None or op.get("op") not in ADD_OPS:
            continue
        try:
            if op.get("op") == CALENDAR_ADD:
                result = _add_event(account, op, f"{question_id}:{cursor}:{index}", zone)
            else:
                if retry and open_tasks is None:
                    open_tasks = read.read_tasks(account, _deadline())
                result = _add_task(account, op, open_tasks if retry else None)
        except errors.SignInAgain as error:
            signed_out = error
            break
        except errors.GoogleFailed:
            continue
        if result is None:
            continue
        op["result"] = result
        wrote = True
        _keep_result(account, question_id, cursor, index, result)
    finished = _finish(account, question_id, cursor, ops)
    left = [op for op in ops if op.get("result") is None]
    text = _summary_text(account, finished, failed=bool(left))
    if wrote:
        if left:
            remind(account, talk, note.format(text))
        else:
            close_talk(account, talk, question_id, note.format(text))
    if signed_out is not None:
        raise errors.SignInAgain(SIGN_IN_WRITE) from signed_out
    if left:
        shown = item(question_id, "live", step_text(finished), step_actions(finished))
        return shown, text
    return summary(finished, question_id), text


def _add_event(account: Account, op: dict[str, Any], seed: str, zone: str) -> str | None:
    """Подія з власним id `event_id(seed)`: перед створенням — `read_event` за цим id; є й не скасована — уже
    записано; інакше `create_event` у поясі `zone`. Id у Google чи None (Google не дав id)."""
    own = write.event_id(seed)
    found = read.read_event(account, own, _deadline())
    if found is not None and found.get("status") != "cancelled":
        return own
    tz = ZoneInfo(zone)
    start = _moment(op.get("start")).astimezone(tz)
    end = _moment(op.get("end")).astimezone(tz)
    created = write.create_event(account, own, str(op.get("title") or ""), start, end, zone)
    if created is write.GONE:
        return None
    return str(created.get("id") or own)


def _add_task(account: Account, op: dict[str, Any], open_tasks: list[read.Task] | None) -> str | None:
    """Задача: `open_tasks` None (перша спроба) — створити без пошуку; інакше відкрита задача з тією самою назвою без
    різниці регістру, якої немає в `existed` рядка, — уже записано; інакше створити («Запис у Google»)."""
    title = str(op.get("title") or "")
    if open_tasks is not None:
        existed = set(op.get("existed") or [])
        for task in open_tasks:
            if task.title.casefold() == title.casefold() and task.id not in existed:
                return task.id
    raw_due = op.get("due")
    due = date.fromisoformat(str(raw_due)) if raw_due else None
    created = write.create_task(account, title, due)
    if created is write.GONE or not created.get("id"):
        return None
    return str(created["id"])


def _keep_result(account: Account, question_id: str, cursor: int, index: int, result: str) -> None:
    """`result` рядка `index` кроку `cursor` — у `questions/{id}` одразу після запису цього рядка."""

    def keep(current: dict[str, Any] | None) -> dict[str, Any] | None:
        if current is None:
            return None
        steps = [dict(step) for step in current.get("steps") or []]
        ops = [dict(op) for op in steps[cursor].get("ops") or []]
        ops[index] = {**ops[index], "result": result}
        steps[cursor] = {**steps[cursor], "ops": ops}
        return {**current, "steps": steps}

    account.change(f"{QUESTIONS}/{question_id}", keep)


def _finish(account: Account, question_id: str, cursor: int, ops: list[dict[str, Any]]) -> dict[str, Any]:
    """Кінець кроку за таблицею станів (3.2): усі рядки з `result` — питання й крок `done`; частина без `result` —
    `shown`, `shown_at` = зараз, текст кроку — лише рядки без `result` (J-5 S7: «у пропозиції лишається тільки
    решта»)."""
    now = datetime.now(UTC)
    left = [op for op in ops if op.get("result") is None]

    def end(current: dict[str, Any] | None) -> dict[str, Any] | None:
        if current is None:
            return None
        steps = [dict(step) for step in current.get("steps") or []]
        kept = {i: op.get("result") for i, op in enumerate(ops) if op.get("result") is not None}
        merged = [
            {**op, "result": kept.get(i, op.get("result"))} for i, op in enumerate(steps[cursor].get("ops") or [])
        ]
        if not left:
            steps[cursor] = {**steps[cursor], "ops": merged, "state": DONE}
            return {**current, "steps": steps, "state": DONE}
        text = _rest_text(left) if len(left) < len(ops) else steps[cursor].get("text")
        steps[cursor] = {**steps[cursor], "ops": merged, "state": SHOWN, "text": text}
        return {**current, "steps": steps, "state": SHOWN, "shown_at": now.isoformat()}

    return account.change(f"{QUESTIONS}/{question_id}", end) or {}


def _rest_text(left: list[dict[str, Any]]) -> str:
    """Питання лише про рядки без `result`: «Пропоную:», їхні рядки (`line`), «Записати?»."""
    return "\n".join([texts.PROPOSE.text, *(str(op.get("line") or "") for op in left), texts.ASK_WRITE.text])


def _summary_text(account: Account, question: dict[str, Any], *, failed: bool) -> str:
    """Підсумок поточного кроку з перечитаного (2.5): дні записаних подій і відкриті задачі — функціями
    `plans/read.py`; свій рядок — з прочитаного за id, а якщо Google ще віддає старе (чи не відповів) — із
    записаного. «Записав у календар: …», «Задачі без часу — у списку задач: …»; частина не записалась —
    записане й «Решту записати не вдалося — натисни «так» ще раз.»; нічого — «Не вдалося записати, спробуй ще
    раз.»."""
    zone = _zone(account, str(question.get("talk") or ""))
    tz = ZoneInfo(zone)
    written = [op for op in _ops(question) if op.get("op") in ADD_OPS and op.get("result") is not None]
    if not written:
        return texts.WRITE_FAILED.text
    events = [op for op in written if op.get("op") == CALENDAR_ADD]
    tasks = [op for op in written if op.get("op") == TASK_ADD]
    seen_events: dict[str, read.Event] = {}
    seen_tasks: dict[str, read.Task] = {}
    try:
        if events:
            days = [_moment(op.get("start")).astimezone(tz).date() for op in events]
            low, high = min(days), max(days) + timedelta(days=1)
            start = datetime(low.year, low.month, low.day, tzinfo=tz)
            end = datetime(high.year, high.month, high.day, tzinfo=tz)
            seen_events = {event.id: event for event in read.read_events(account, start, end, _deadline())}
    except (errors.GoogleFailed, errors.SignInAgain):
        seen_events = {}
    try:
        if tasks:
            seen_tasks = {task.id: task for task in read.read_tasks(account, _deadline())}
    except (errors.GoogleFailed, errors.SignInAgain):
        seen_tasks = {}
    lines: list[str] = []
    if events:
        shown = []
        for op in events:
            event = seen_events.get(str(op.get("result")))
            title = event.title if event is not None else str(op.get("title") or "")
            start = event.start if event is not None else _moment(op.get("start"))
            end = event.end if event is not None else _moment(op.get("end"))
            shown.append(
                texts.WRITTEN_EVENT.text.format(
                    day=clock.day_words(start, zone),
                    start=f"{start.astimezone(tz):%H:%M}",
                    end=f"{end.astimezone(tz):%H:%M}",
                    title=title,
                )
            )
        lines.append(texts.WRITTEN_EVENTS.text.format(events="; ".join(shown)))
    if tasks:
        titles = []
        for op in tasks:
            task = seen_tasks.get(str(op.get("result")))
            titles.append(task.title if task is not None else str(op.get("title") or ""))
        lines.append(texts.WRITTEN_TASKS.text.format(titles=", ".join(titles)))
    if failed:
        lines.append(texts.WRITE_REST_FAILED.text)
    return " ".join(lines)


def _ops(question: dict[str, Any]) -> list[dict[str, Any]]:
    """Рядки поточного кроку питання."""
    steps = question.get("steps") or []
    cursor = int(question.get("cursor") or 0)
    return list((steps[cursor].get("ops") or []) if 0 <= cursor < len(steps) else [])


def _zone(account: Account, talk: str) -> str:
    """Пояс розмови `talks/{talk}.zone` (3.2); немає — `clock.DEFAULT_ZONE`."""
    found = (account.get(f"{TALKS}/{talk}") or {}).get("zone") if talk else None
    return str(found or clock.DEFAULT_ZONE)


def _deadline() -> float:
    """Дедлайн одного читання Google — `CALL_TIMEOUT_S` від зараз (момент `time.monotonic()`)."""
    return time.monotonic() + config.load().call_timeout_s


def _moment(value: Any) -> datetime:
    """Час рядка питання — ISO UTC (3.2, «Час»)."""
    moment = datetime.fromisoformat(str(value))
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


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
