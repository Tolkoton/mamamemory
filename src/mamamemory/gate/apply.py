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

Зміна й видалення подій, серія кроків (картка 28): docs/architecture.md — «Спільні домовленості» («Запис у Google»,
«Хто що каже мамі»), 2.5 (химери Google: `reminders` не чіпати, 404 і 410 = «вже немає», підсумок з перечитаного з
накладеними власними записами), 2.6, 3.2 (`steps`, `cursor`; таблиця станів: рядок «крок записано, є наступний»),
4.4 кроки 4–6, 4.9 п. 3, 9.2 П6, 9.3 Є-12; docs/essence.md — E-06, E-21, E-36, E-38, E-41, E-43, уроки 20–22;
docs/journeys/J-2-zminyty-chy-vydalyty.md S4, S6; docs/facts.md П6 (входження серії — свій id з `recurringEventId`,
`PATCH` і `DELETE` за ним чіпають лише його; GET видаленої — `cancelled`). `calendar_update`: `read_event`, немає чи
`cancelled` — «Вже немає «…».»; інакше `update_event` лише з новою назвою і (чи) новим часом у поясі розмови, без
кінця — новий початок + стара тривалість (гілка `calendar_update` функції `_apply` старого `lead.py`).
`calendar_delete`: `delete_event`, `GONE` — «Вже немає «…».». Крок записано, а за ним ще крок — `cursor` + 1, питання
знову `shown` з `shown_at` = зараз, відповідь — підсумок кроку й питання наступного кроку тим самим id. Збій Google —
«Не вдалося змінити, спробуй ще раз.» і те саме питання; 401 — `SignInAgain("змінити")`.

Зміна, «виконано», видалення задачі й задача на годину (картка 28а): docs/architecture.md — «Спільні домовленості»
(«Запис у Google», «Хто що каже мамі»), 2.5 (задача на годину — подія на 60 хв і задача позначена виконаною, не
видалена; `due` — лише дата; повторювана задача повертається одразу), 2.13, 3.2, 4.4 кроки 4–6, 4.9 п. 3, 9.2 П7,
9.3 Є-12; docs/essence.md — E-37, E-42, E-44, уроки 21, 22; docs/journeys/J-2-zminyty-chy-vydalyty.md S4, S6, 3b;
docs/facts.md П7 (GET видаленої задачі — 200 з `deleted: true`, не 404; виконана — `status: completed`); «2б так»
[власник, 2026-11-22]; «підтвердити видалення кожне, це точно» [власник, 2026-11-15]. Перед записом — `read_task`:
немає чи `deleted` — «Вже немає «…».»; уже виконана — «Вже виконано «…».», рядок не пишеться. `task_to_event` —
подія з власним id (як `calendar_add`) на 60 хв, тоді `complete_task`; повтор після часткового збою не створює
події вдруге й не позначає задачу вдруге. Повторювана задача — логіка `_next_one` у `src/mamamemory/actions.py` гілки
`backup/before-rewrite-2026-12-17`: після видалення чи «виконано» задачі з терміном — відкрита з тією самою назвою без
різниці регістру, пізнішим терміном, не з рядків цього питання.

Задача в список за назвою (картка 36б): docs/architecture.md — 2.6 («Задача в список за назвою»: новий список — після
«Так», перед першою його задачею; спершу перечитати списки й шукати за назвою, і лише коли його немає — створити
одним запитом; id одразу в кожному рядку цього списку; не вдалося — решта його рядків без результату до наступного
«так»; підсумок — «Задачі без часу — у списку «…»: …» з перечитаного), «Запис у Google» (`existed` у межах списку),
3.2 («Списки задач у питанні й на картці»: `result` — посилання), 4.2 крок 6; docs/essence.md — E-35, уроки 20, 21;
«Так, додай цю таску. Це ж вроді базовий функціонал Tasks.» [власник, 2026-12-24].

Список, якого вже немає (картка 36ґ): docs/architecture.md — 2.6 («Списку з рядка вже немає…»), «Запис у Google»,
3.2 («Списки задач у питанні й на картці»; таблиця станів: рядок «частина рядків не записалась»); docs/essence.md —
уроки 20, 22; перевірка коду головною сесією 2026-12-24.

Порожній список (картка 36д): docs/architecture.md — 2.6 («Порожній список»: після «Так» — той самий шлях, що в нового
списку, `_ensure_list`; підсумок «Створив список «…».»; не вдалося — «Не вдалося записати, спробуй ще раз.» і те саме
питання), 3.2 (рядок `list_add`: після «Так» `list` і `result` — id створеного чи знайденого за назвою списку),
«Запис у Google»; docs/essence.md — E-35, урок 20; «Але краще зробити просто пустий список, якщо можливо.» [власник,
2026-12-26].

Видалити список (картка 36е): docs/architecture.md — 2.5 («Списки задач за назвою»: `DELETE users/@me/lists/{id}`,
один запит без повтору; Google видаляє список разом з його задачами), 2.6 («Видалити список»: «Видаляю…», підсумок
«Видалив список «…».», 404 і 410 — «Вже немає «…».», збій — «Не вдалося змінити, спробуй ще раз.», 401 — «Щоб
змінити, увійди знову.»), 3.2 (рядок `list_delete`: `result` — id списку чи `gone`); docs/essence.md — E-36, урок 22;
«Ну і функціонал витрати список не присутній.» [власник, 2026-12-26].

Перенести задачу в інший список (картка 36ж): docs/architecture.md — 2.5 («Списки задач за назвою»: `move_task`, один
запит без повтору), 2.6 («Перенести задачу в інший список»: «Записую…»; повторне «так» після обриву спершу шукає
задачу в списку, куди; підсумок «Переніс у список «…»: «…», «…».» з перечитаного списку, куди; «Вже немає «…».»,
«Вже виконано «…».», «Вже немає «<назва списку>».»; збій — «Не вдалося змінити, спробуй ще раз.»; 401 — «Щоб змінити,
увійди знову.»), 3.2 (рядок `task_move`: `result` — посилання там, куди, у списку задач — голий id, `gone`,
`completed` чи `list_gone`), 9.2 П20 (`docs/facts.md`: той самий id; повтор і список, якого вже немає, — 404);
docs/essence.md — уроки 20–22; знімок і слово власника 2026-12-26 (docs/answers.md).

Крок, який бачив екран (картка 36и): docs/architecture.md — 2.6, 3.2 (таблиця станів: «Так» — `writing` лише коли
`cursor` у транзакції дорівнює `step`), 4.2 «Де тримається згода», 4.9 п. 1, 9.1 ризик 23; docs/essence.md — урок 14;
«підтвердити видалення кожне, це точно» [власник, 2026-11-15]. `apply(…, step)`: інший `cursor` — `Moved`, нічого не
взято; `step_summary` — підсумок кроку, який показала б загублена відповідь.
"""

import time
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from mamamemory.base import clock, config, errors, log, texts
from mamamemory.folders import create, notes
from mamamemory.gate.questions import (
    ADD_OPS,
    CALENDAR_ADD,
    CALENDAR_DELETE,
    CALENDAR_UPDATE,
    DONE,
    EVENT_LENGTH,
    EVENT_OPS,
    LIST_ADD,
    LIST_DELETE,
    LIST_TASK_ADD,
    MATERIAL,
    QUESTIONS,
    SHOWN,
    SIGN_IN_CHANGE,
    SIGN_IN_WRITE,
    TALKS,
    TASK_ADD,
    TASK_COMPLETE,
    TASK_DELETE,
    TASK_MOVE,
    TASK_OPS,
    TASK_TO_EVENT,
    TASK_UPDATE,
    WRITE_ADD_OPS,
    WRITING,
    Moved,
    close_talk,
    effective,
    item,
    list_key,
    list_line,
    live_item,
    material,
    op_fragment,
    remind,
    shown_text,
)
from mamamemory.plans import read, write
from mamamemory.store.account import Account

FOLDER_CREATE = "folder_create"
MATERIAL_PLACE = "material_place"
CHANGE_OPS = (*EVENT_OPS, *TASK_OPS, LIST_DELETE, TASK_MOVE)
"""Зміни, видалення й «виконано» записів, що вже є (картки 28, 28а), видалення списку (картка 36е) і перенесення
задачі в інший список (картка 36ж)."""
PLAN_OPS = (*ADD_OPS, LIST_TASK_ADD, LIST_ADD, *CHANGE_OPS)
"""Рядки календаря й задач, які пише цей модуль: додавання (картка 27), зміна й видалення події (картка 28), зміна,
«виконано», видалення задачі й задача на годину (картка 28а), задача в список за назвою (картка 36б), порожній
список (картка 36д), видалення списку (картка 36е), перенесення задачі (картка 36ж)."""
KNOWN_OPS = (FOLDER_CREATE, *PLAN_OPS)
"""Рядки, які пише цей модуль: папка (16), додавання (27), зміна й видалення події (28), задачі (28а), задача в
список за назвою (36б), порожній список (36д), видалення списку (36е), перенесення задачі (36ж)."""
GONE_RESULT = "gone"
"""`result` рядка зміни чи видалення, коли запису вже немає (урок 22): id події в Calendar — від 5 знаків, тож
з id не сплутати."""
DONE_RESULT = "completed"
"""`result` рядка задачі, яку вже було виконано до запису (урок 22): «Вже виконано «…».», рядок не писано."""
LIST_GONE_RESULT = "list_gone"
"""`result` рядка `task_move`, коли списку, куди, вже немає (картка 36ж; 3.2): «Вже немає «<назва списку>».»."""


def apply(
    account: Account, question_id: str, note: str, step: int | None = None
) -> tuple[dict[str, Any], str | None]:
    """«Так» на питання `questions/{question_id}`: (елемент питання в новому стані, текст підсумку чи None).
    Питання про папку — елемент `state=done` без тексту, як картка 16. Питання з додаванням у календар і задачі —
    `done` (чи `shown` з рядками без `result`, коли частина не записалась) і підсумок з перечитаного; на питання вже
    `done` чи `writing` — той самий підсумок без запису. Після запису в `talks/{talk}.notes` іде `note`
    (`NOTE_SAID_YES` чи `NOTE_PRESSED`) з підсумком. 401 Google на записі — `SignInAgain("записати")`. `step` —
    крок, який бачив екран (картка 36и): у транзакції `cursor` інший — нічого не взято, `Moved`."""
    path = f"{QUESTIONS}/{question_id}"
    now = datetime.now(UTC)
    took: list[bool] = []
    again: list[bool] = []
    unknown: list[str] = []
    moved: list[bool] = []

    def take(current: dict[str, Any] | None) -> dict[str, Any] | None:
        took.clear()
        again.clear()
        unknown.clear()
        moved.clear()
        if current is None or effective(current, now) != SHOWN:
            return None
        if step is not None and step != int(current.get("cursor") or 0):
            moved.append(True)
            return None
        unknown.extend(str(op.get("op")) for op in _ops(current) if op.get("op") not in KNOWN_OPS)
        if unknown:
            return None
        took.append(True)
        if current.get("writing_at"):
            again.append(True)
        return {**current, "state": WRITING, "writing_at": now.isoformat()}

    taken = account.change(path, take)
    if moved:
        raise Moved(question_id)
    if unknown:
        raise ValueError(f"невідомий рядок питання: {unknown[0]!r}")
    if not took or taken is None:
        return answer(account, account.get(path) or {}, question_id)
    if not any(op.get("op") in PLAN_OPS for op in _ops(taken)):
        return _folders(account, taken, question_id, note, now), None
    return _plans(account, taken, question_id, note, retry=bool(again))


def answer(account: Account, question: dict[str, Any], question_id: str) -> tuple[dict[str, Any], str | None]:
    """Без запису: елемент питання в нинішньому стані (`summary`) і, для питання з календарем і задачами в стані
    `done`, підсумок останнього кроку з перечитаного (картки 27, 28); інакше текст None."""
    if question.get("state") == DONE and any(op.get("op") in PLAN_OPS for op in _ops(question)):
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
) -> tuple[dict[str, Any], str | None]:
    """Рядки календаря й задач поточного кроку — по одному, лише рядки без `result`; `retry` — до цього переходу
    `writing_at` уже стояв (повтор після обриву чи збою), тоді задача спершу шукається в списку. Крок записано, а за
    ним ще крок — елемент питання наступного кроку, чий текст починається підсумком цього (J-2 S6), без окремого
    тексту.

    Списку з рядка вже немає (docs/architecture.md 2.6, картка 36ґ): запис задачі в названий список не вдався чи на
    повторне «так» не прочитались задачі цього списку — перечитати списки (`_list_gone`); id серед них немає — рядки
    цього списку знову «Новий список «…»: …» (`_drop_list`), решта його рядків на цьому «Так» не пишеться, текст
    кроку — з рядків, а наступне «так» іде шляхом нового списку (`_ensure_list`). Id є чи списки не прочитались —
    рядок без результату до наступного «так». У журнал — рядок `list_gone` лише з тим, що відповів Google (код)."""
    talk = str(taken.get("talk") or "")
    zone = _zone(account, talk)
    cursor = int(taken.get("cursor") or 0)
    ops = [dict(op) for op in (taken.get("steps") or [])[cursor].get("ops") or []]
    open_tasks: list[read.Task] | None = None
    list_open: dict[str, list[read.Task]] = {}
    lists_failed: set[str] = set()
    relisted = False
    wrote = False
    signed_out: errors.SignInAgain | None = None
    signed_out_on_change = False
    others = _record_ids(taken)
    for index, op in enumerate(ops):
        if op.get("result") is not None or op.get("op") not in PLAN_OPS:
            continue
        seed = f"{question_id}:{cursor}:{index}"
        extra: dict[str, Any] = {}
        try:
            if op.get("op") == LIST_TASK_ADD:
                key = list_key(str(op.get("list_title") or ""))
                if key in lists_failed:
                    continue
                if not op.get("list"):
                    try:
                        list_id = _ensure_list(account, str(op.get("list_title") or ""))
                    except errors.GoogleFailed:
                        list_id = None
                    if list_id is None:
                        lists_failed.add(key)
                        continue
                    relisted = True
                    _set_list(account, question_id, cursor, ops, key, list_id)
                list_id = str(op.get("list"))
                why = "404 чи 410 чи без id"
                try:
                    if retry and list_id not in list_open:
                        list_open[list_id] = read.read_tasks(account, _deadline(), list_id=list_id)
                    result = _add_task(account, op, list_open.get(list_id) if retry else None, list_id)
                except errors.GoogleFailed as error:
                    result, why = None, str(error)
                if result is None:
                    if _list_gone(account, list_id):
                        log.event("list_gone", google=why)
                        relisted = True
                        _drop_list(account, question_id, cursor, ops, key, list_id)
                        lists_failed.add(key)
                    continue
            elif op.get("op") == LIST_ADD:
                # порожній список (картка 36д; 2.6): шлях нового списку, id — у `list` і `result`
                result = _ensure_list(account, str(op.get("list_title") or ""))
                if result is not None:
                    extra["list"] = result
            elif op.get("op") == LIST_DELETE:
                result = _delete_list(account, op)
            elif op.get("op") == CALENDAR_ADD:
                result = _add_event(account, op, seed, zone)
            elif op.get("op") == CALENDAR_UPDATE:
                result = _update_event(account, op, zone)
            elif op.get("op") == CALENDAR_DELETE:
                result = _delete_event(account, op)
            elif op.get("op") == TASK_TO_EVENT:
                result = _task_to_event(account, op, seed, zone)
            elif op.get("op") == TASK_MOVE:
                result = _move_task(account, op)
            elif op.get("op") in TASK_OPS:
                result = _change_task(account, op, extra, others)
            else:
                if retry and open_tasks is None:
                    open_tasks = read.read_tasks(account, _deadline())
                result = _add_task(account, op, open_tasks if retry else None)
        except errors.SignInAgain as error:
            signed_out = error
            signed_out_on_change = op.get("op") in CHANGE_OPS
            break
        except errors.GoogleFailed:
            continue
        if result is None:
            continue
        op.update(extra)
        op["result"] = result
        wrote = True
        _keep_result(account, question_id, cursor, index, {**extra, "result": result})
    finished = _finish(account, question_id, cursor, ops, relisted=relisted)
    left = [op for op in ops if op.get("result") is None]
    text = _summary_text(account, _at_step(finished, cursor), failed=bool(left))
    advanced = int(finished.get("cursor") or 0) > cursor
    if wrote:
        if left or advanced:
            remind(account, talk, note.format(text))
        else:
            close_talk(account, talk, question_id, note.format(text))
    if signed_out is not None:
        action = SIGN_IN_CHANGE if signed_out_on_change else SIGN_IN_WRITE
        raise errors.SignInAgain(action) from signed_out
    if advanced:
        return live_item(question_id, finished, text), None
    if left:
        return live_item(question_id, finished), text
    return summary(finished, question_id), text


def _update_event(account: Account, op: dict[str, Any], zone: str) -> str | None:
    """`calendar_update`: перечитати подію за id; немає чи `cancelled` — `GONE_RESULT`. Інакше `update_event` у поясі
    `zone`: нова назва — лише поле назви (коли `title` відрізняється від `was`); новий початок — з кінцем рядка, а
    без нього — новий початок + стара тривалість; `reminders` не чіпаються (2.5). Входження серії має свій id —
    міняється лише воно (П6). Id події чи None (Google не дав відповіді-об'єкта)."""
    event_id = str(op.get("id") or "")
    found = read.read_event(account, event_id, _deadline())
    current = read.event_of(found, zone) if found is not None else None
    if found is None or current is None or found.get("status") == "cancelled":
        return GONE_RESULT
    title = str(op.get("title") or "")
    rename = title if title and title != str(op.get("was") or "") else None
    tz = ZoneInfo(zone)
    start = _moment(op.get("start")).astimezone(tz) if op.get("start") else None
    end: datetime | None = None
    if start is not None:
        end = _moment(op.get("end")).astimezone(tz) if op.get("end") else start + (current.end - current.start)
    if rename is None and start is None:
        return event_id
    changed = write.update_event(account, event_id, title=rename, start=start, end=end, zone=zone)
    if changed is write.GONE:
        return GONE_RESULT
    return str(changed.get("id") or event_id)


def _delete_event(account: Account, op: dict[str, Any]) -> str:
    """`calendar_delete`: `delete_event` за id (входження серії — лише воно, П6); 404 і 410 — `GONE_RESULT`."""
    event_id = str(op.get("id") or "")
    deleted = write.delete_event(account, event_id)
    return GONE_RESULT if deleted is write.GONE else event_id


def _delete_list(account: Account, op: dict[str, Any]) -> str:
    """`list_delete` (картка 36е; 2.5, 2.6 «Видалити список»): `delete_list` за id списку одним запитом без повтору
    (Google видаляє його разом з усіма його задачами); 404 і 410 — `GONE_RESULT`, інакше id списку."""
    list_id = str(op.get("id") or "")
    deleted = write.delete_list(account, list_id)
    return GONE_RESULT if deleted is write.GONE else list_id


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


def _add_task(
    account: Account, op: dict[str, Any], open_tasks: list[read.Task] | None, list_id: str | None = None
) -> str | None:
    """Задача: `open_tasks` None (перша спроба) — створити без пошуку; інакше відкрита задача з тією самою назвою без
    різниці регістру, якої немає в `existed` рядка, — уже записано; інакше створити («Запис у Google»). `list_id` —
    задача в список за назвою (картка 36б): `open_tasks` — задачі цього списку, а id — посилання (3.2)."""
    title = str(op.get("title") or "")
    if open_tasks is not None:
        existed = set(op.get("existed") or [])
        for task in open_tasks:
            if task.title.casefold() == title.casefold() and task.id not in existed:
                return task.id
    raw_due = op.get("due")
    due = date.fromisoformat(str(raw_due)) if raw_due else None
    created = write.create_task(account, title, due, list_id)
    if created is write.GONE or not created.get("id"):
        return None
    return read.ref(list_id, str(created["id"]))


def _ensure_list(account: Account, title: str) -> str | None:
    """Новий список після «Так» (картка 36б; 2.6, «Запис у Google»): спершу перечитати списки й шукати за назвою
    (`find_list`) — є, то його id; немає — `create_list` одним запитом. Id списку чи None (Google не дав id)."""
    found = read.find_list(read.read_lists(account, _deadline()), title)
    if found is not None:
        return found.id
    created = write.create_list(account, title)
    if created is write.GONE or not created.get("id"):
        return None
    return str(created["id"])


def _set_list(
    account: Account, question_id: str, cursor: int, ops: list[dict[str, Any]], key: str, list_id: str
) -> None:
    """Id щойно знайденого чи створеного списку — одразу в `list` кожного рядка цього списку в кроці, а `line` —
    «У список «…»: …» з частиною рядка: у локальних `ops` і в `questions/{id}` (`_keep_result`) — повторне «так»
    другого списку не створить (2.6)."""
    for index, op in enumerate(ops):
        if op.get("op") != LIST_TASK_ADD or op.get("list") or list_key(str(op.get("list_title") or "")) != key:
            continue
        fields = {"list": list_id, "line": list_line(str(op.get("list_title") or ""), [op_fragment(op)], False)}
        op.update(fields)
        _keep_result(account, question_id, cursor, index, fields)


def _list_gone(account: Account, list_id: str) -> bool:
    """Списку з рядка вже немає (картка 36ґ; 2.6): перечитані списки (`read_lists`) не мають цього id. Списки не
    прочитались — False: рядок лишається до наступного «так», як досі."""
    try:
        lists = read.read_lists(account, _deadline())
    except errors.GoogleFailed:
        return False
    return all(one.id != list_id for one in lists)


def _drop_list(
    account: Account, question_id: str, cursor: int, ops: list[dict[str, Any]], key: str, list_id: str
) -> None:
    """Списку `list_id` вже немає (картка 36ґ; 2.6): у кожному рядку цього списку в кроці без `result` — `list`
    null, `existed` порожній, `line` — «Новий список «…»: …», у локальних `ops` і в `questions/{id}`
    (`_keep_result`); наступне «так» іде шляхом нового списку (`_ensure_list`)."""
    for index, op in enumerate(ops):
        if op.get("op") != LIST_TASK_ADD or op.get("result") is not None or op.get("list") != list_id:
            continue
        if list_key(str(op.get("list_title") or "")) != key:
            continue
        fields: dict[str, Any] = {
            "list": None,
            "existed": [],
            "line": list_line(str(op.get("list_title") or ""), [op_fragment(op)], True),
        }
        op.update(fields)
        _keep_result(account, question_id, cursor, index, fields)


def _read_task(account: Account, task_id: str) -> tuple[dict[str, Any] | None, bool]:
    """Задача за id перед записом: (JSON Google чи None, коли її вже немає — 404, 410 чи `deleted: true`, П7;
    виконана — `status: completed`)."""
    found = read.read_task(account, task_id, _deadline())
    if found is None or found.get("deleted"):
        return None, False
    return found, found.get("status") == "completed"


def _change_task(account: Account, op: dict[str, Any], extra: dict[str, Any], others: set[str]) -> str | None:
    """`task_update`, `task_complete`, `task_delete`: перечитати задачу (`_read_task`); немає — `GONE_RESULT`, уже
    виконана — `DONE_RESULT`, нічого не пишеться. `task_update` — `update_task` з новою назвою (коли `title`
    відрізняється від `was`) і (чи) терміном-датою, у `extra` — `had_due` (чи був термін до зміни: «Поставив термін»
    чи «Переніс термін»); `task_complete` — `complete_task`; `task_delete` — `delete_task`; задача з терміном після
    них — `extra["next"]` (`_next_one`). Id задачі (для задачі названого списку — посилання) чи None (Google не дав
    відповіді-об'єкта)."""
    task_id = str(op.get("id") or "")
    found, completed = _read_task(account, task_id)
    if found is None:
        return GONE_RESULT
    if completed:
        return DONE_RESULT
    list_id = read.split_ref(task_id)[0]
    task = read.task_of(found, list_id)
    if op.get("op") == TASK_UPDATE:
        title = str(op.get("title") or "")
        rename = title if title and title != str(op.get("was") or "") else None
        raw_due = op.get("due")
        due = date.fromisoformat(str(raw_due)) if raw_due else None
        extra["had_due"] = task.due is not None
        if rename is None and due is None:
            return task_id
        changed = write.update_task(account, task_id, title=rename, due=due)
    elif op.get("op") == TASK_COMPLETE:
        changed = write.complete_task(account, task_id)
    else:
        changed = write.delete_task(account, task_id)
    if changed is write.GONE:
        return GONE_RESULT
    if op.get("op") in (TASK_COMPLETE, TASK_DELETE) and task.due is not None:
        extra["next"] = _next_one(account, task, others)
    # задача названого списку: `result` — посилання (3.2), Google віддає голий id тієї самої задачі (П7, П19)
    return task_id if list_id else str(changed.get("id") or task_id)


def _move_task(account: Account, op: dict[str, Any]) -> str | None:
    """`task_move` (картка 36ж; architecture 2.5, 2.6 «Перенести задачу в інший список», 3.2 рядок `task_move`, 9.2
    П20): перечитати задачу там, звідки (`_read_task`); виконана — `DONE_RESULT`; є — `move_task` одним запитом без
    повтору, `result` — посилання там, куди (у списку задач — голий id; той самий id — П20). Немає чи `GONE` (повтор
    того самого запиту й список, якого вже немає, Google відповідає 404 — П20) — шукати її там, куди (повтор після
    обриву, урок 20): є — її посилання; немає, а списку, куди, немає (`_list_gone`) — `LIST_GONE_RESULT`; інакше
    `GONE_RESULT`. None — Google не дав відповіді-об'єкта."""
    task_id = str(op.get("id") or "")
    list_id = str(op.get("list") or "")
    into = list_id if "list_title" in op else None
    found, completed = _read_task(account, task_id)
    if found is not None and completed:
        return DONE_RESULT
    if found is not None:
        moved = write.move_task(account, task_id, list_id)
        if moved is not write.GONE:
            bare = str(moved.get("id") or "")
            return read.ref(into, bare) if bare else None
    bare = read.split_ref(task_id)[1]
    try:
        there = read.read_tasks(account, _deadline(), list_id=into)
    except errors.GoogleFailed:
        if _list_gone(account, list_id):
            return LIST_GONE_RESULT
        raise
    same = next((task.id for task in there if read.split_ref(task.id)[1] == bare), None)
    if same is not None:
        return same
    return LIST_GONE_RESULT if _list_gone(account, list_id) else GONE_RESULT


def _next_one(account: Account, task: read.Task, others: set[str]) -> str | None:
    """Наступна повторюваної задачі (`_next_one` старого `actions.py`): відкрита задача з тією самою назвою без
    різниці регістру й пізнішим терміном, якої немає серед інших рядків цього питання (`others` без id самої
    задачі), — найближчий такий термін `YYYY-MM-DD`; немає чи список не прочитався — None. Задача названого списку
    (посилання, картка 36а; architecture 3.2) — шукається в тому самому списку."""
    if task.due is None:
        return None
    try:
        open_tasks = read.read_tasks(account, _deadline(), list_id=read.split_ref(task.id)[0])
    except (errors.GoogleFailed, errors.SignInAgain):
        return None
    skip = others - {task.id}
    title = task.title.casefold().strip()
    later = sorted(
        one.due
        for one in open_tasks
        if one.title.casefold().strip() == title and one.id not in skip and one.due is not None and one.due > task.due
    )
    return later[0].isoformat() if later else None


def _task_to_event(account: Account, op: dict[str, Any], seed: str, zone: str) -> str | None:
    """`task_to_event` («2б так», 2.5): перечитати задачу; немає — `GONE_RESULT`. Подія з власним id
    `event_id(seed)` (як `_add_event`): уже є й не скасована — не створюється; інакше задачу вже виконано —
    `DONE_RESULT`, а ні — `create_event` з назвою задачі на 60 хв у поясі `zone`. Тоді `complete_task`, якщо задача
    ще не виконана (повтор після часткового збою не позначає вдруге); задачу не видаляє. Id події, коли вдалося
    обидва; None — Google не дав відповіді-об'єкта на створення."""
    task_id = str(op.get("id") or "")
    found, completed = _read_task(account, task_id)
    if found is None:
        return GONE_RESULT
    own = write.event_id(seed)
    event = read.read_event(account, own, _deadline())
    if event is None or event.get("status") == "cancelled":
        if completed:
            return DONE_RESULT
        tz = ZoneInfo(zone)
        start = _moment(op.get("start")).astimezone(tz)
        title = read.task_of(found).title
        created = write.create_event(account, own, title, start, start + EVENT_LENGTH, zone)
        if created is write.GONE:
            return None
        own = str(created.get("id") or own)
    if not completed:
        write.complete_task(account, task_id)
    return own


def _record_ids(question: dict[str, Any]) -> set[str]:
    """Id записів у рядках усіх кроків питання (для `_next_one`: «не з рядків цього питання»)."""
    return {str(op.get("id")) for step in question.get("steps") or [] for op in step.get("ops") or [] if op.get("id")}


def _keep_result(account: Account, question_id: str, cursor: int, index: int, fields: dict[str, Any]) -> None:
    """`result` рядка `index` кроку `cursor` (і поля, які знадобляться підсумку: `had_due`, `next` задачі) — у
    `questions/{id}` одразу після запису цього рядка."""

    def keep(current: dict[str, Any] | None) -> dict[str, Any] | None:
        if current is None:
            return None
        steps = [dict(step) for step in current.get("steps") or []]
        ops = [dict(op) for op in steps[cursor].get("ops") or []]
        ops[index] = {**ops[index], **fields}
        steps[cursor] = {**steps[cursor], "ops": ops}
        return {**current, "steps": steps}

    account.change(f"{QUESTIONS}/{question_id}", keep)


def _finish(
    account: Account, question_id: str, cursor: int, ops: list[dict[str, Any]], *, relisted: bool = False
) -> dict[str, Any]:
    """Кінець кроку за таблицею станів (3.2): усі рядки з `result` і кроків більше немає — питання й крок `done`;
    усі з `result`, а за кроком ще крок — крок `done`, `cursor` + 1, наступний крок і питання `shown`, `shown_at` =
    зараз (10 хвилин наново); частина без `result` — `shown`, `shown_at` = зараз, текст кроку — лише рядки без
    `result` (J-5 S7: «у пропозиції лишається тільки решта»), а крок з одним рядком — той самий текст і лічба.
    `relisted` — цим «Так» створено чи знайдено новий список (картка 36б) чи список рядка зник (картка 36ґ): текст
    кроку теж з рядків, навіть коли жодного не записано («Новий список» став «У список» чи навпаки)."""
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
        if not left and cursor + 1 < len(steps):
            steps[cursor] = {**steps[cursor], "ops": merged, "state": DONE}
            steps[cursor + 1] = {**steps[cursor + 1], "state": SHOWN}
            return {
                **current,
                "steps": steps,
                "cursor": cursor + 1,
                "state": SHOWN,
                "shown_at": now.isoformat(),
                "writing_at": None,
            }
        if not left:
            steps[cursor] = {**steps[cursor], "ops": merged, "state": DONE}
            return {**current, "steps": steps, "state": DONE}
        text = _rest_text(left) if len(left) < len(ops) or relisted else steps[cursor].get("text")
        steps[cursor] = {**steps[cursor], "ops": merged, "state": SHOWN, "text": text}
        return {**current, "steps": steps, "state": SHOWN, "shown_at": now.isoformat()}

    return account.change(f"{QUESTIONS}/{question_id}", end) or {}


def _at_step(question: dict[str, Any], cursor: int) -> dict[str, Any]:
    """Питання, у якому поточний — крок `cursor` (для підсумку щойно записаного кроку після `cursor` + 1)."""
    return {**question, "cursor": cursor}


def _rest_text(left: list[dict[str, Any]]) -> str:
    """Питання лише про рядки без `result`: «Пропоную:», їхні рядки (`line`), «Записати?». Рядки одного названого
    списку (картка 36б) — одним рядком «У список «…»: …» (чи «Новий список «…»: …», коли його ще немає)."""
    lines: list[str] = []
    listed: dict[str, tuple[int, list[dict[str, Any]]]] = {}
    for op in left:
        if op.get("op") != LIST_TASK_ADD:
            lines.append(str(op.get("line") or ""))
            continue
        key = list_key(str(op.get("list_title") or ""))
        if key not in listed:
            listed[key] = (len(lines), [])
            lines.append("")
        listed[key][1].append(op)
    for at, ops in listed.values():
        title = str(ops[0].get("list_title") or "")
        lines[at] = list_line(title, [op_fragment(op) for op in ops], new=not ops[0].get("list"))
    return "\n".join([texts.PROPOSE.text, *lines, texts.ASK_WRITE.text])


def _summary_text(account: Account, question: dict[str, Any], *, failed: bool) -> str:
    """Підсумок поточного кроку з перечитаного (2.5): дні записаних подій і відкриті задачі — функціями
    `plans/read.py`; свій рядок — з прочитаного за id, а якщо Google ще віддає старе (чи не відповів) — із
    записаного. «Записав у календар: …», «Задачі без часу — у списку задач: …»; частина не записалась —
    записане й «Решту записати не вдалося — натисни «так» ще раз.»; нічого — «Не вдалося записати, спробуй ще
    раз.»; у кроці зміни чи видалення — «Не вдалося змінити, спробуй ще раз.». Записаний порожній список (картка
    36д) — «Створив список «…».» (назва з `list_title`) після рядків задач названих списків. Зміни й видалення подій —
    рядком кожна після додавань (`_change_lines`)."""
    zone = _zone(account, str(question.get("talk") or ""))
    tz = ZoneInfo(zone)
    step = _ops(question)
    written = [op for op in step if op.get("op") in WRITE_ADD_OPS and op.get("result") is not None]
    changed = [op for op in step if op.get("op") in CHANGE_OPS and op.get("result") is not None]
    if not written and not changed:
        if any(op.get("op") in CHANGE_OPS for op in step):
            return texts.CHANGE_FAILED.text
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
    lines.extend(_list_lines(account, [op for op in written if op.get("op") == LIST_TASK_ADD]))
    lines.extend(
        texts.LIST_CREATED.text.format(list=str(op.get("list_title") or ""))
        for op in written
        if op.get("op") == LIST_ADD
    )
    lines.extend(_change_lines(account, changed, zone))
    if failed:
        lines.append(texts.WRITE_REST_FAILED.text)
    return " ".join(lines)


def _list_lines(account: Account, written: list[dict[str, Any]]) -> list[str]:
    """Рядки підсумку задач названих списків (картка 36б; 2.6, 4.2 крок 6): кожен список — «Задачі без часу — у
    списку «…»: …», назви — з перечитаного цього списку (2.5), а якщо Google ще віддає старе чи не відповів — із
    записаного."""
    by_list: dict[str, list[dict[str, Any]]] = {}
    for op in written:
        by_list.setdefault(str(op.get("list") or ""), []).append(op)
    lines: list[str] = []
    for list_id, ops in by_list.items():
        try:
            seen = {task.id: task for task in read.read_tasks(account, _deadline(), list_id=list_id or None)}
        except (errors.GoogleFailed, errors.SignInAgain):
            seen = {}
        titles = []
        for op in ops:
            task = seen.get(str(op.get("result")))
            titles.append(task.title if task is not None else str(op.get("title") or ""))
        title = str(ops[0].get("list_title") or "")
        lines.append(texts.WRITTEN_LIST_TASKS.text.format(list=title, titles=", ".join(titles)))
    return lines


def _change_lines(account: Account, changed: list[dict[str, Any]], zone: str) -> list[str]:
    """Рядки підсумку записаних змін і видалень подій (J-2 S4, S6): запису вже не було — «Вже немає «…».»; інакше
    подія перечитується за id (2.5): входження серії (`recurringEventId`) — «лише цього разу (<день>, <ГГ:ХХ>)» з
    `originalStartTime`; назва й час — з перечитаного з накладеним записаним (Google кілька секунд віддає старе), не
    відповів — із записаного. Перенесено — «Переніс «<назва до зміни>» на <день тижня>, <дата>, <ГГ:ХХ>.»;
    перейменовано — «Змінив назву: «<нова назва>».»; видалено — «Видалив «<назва>».»; видалено список (картка 36е) —
    «Видалив список «<назва з Google>».». Перенесення задач (картка 36ж) подіями не читаються: списку, куди, вже
    немає — «Вже немає «<назва списку>».», решта — `_moved_lines` після інших рядків. «Вже немає» про список — раз на
    список (`op['list']`), на місці першого такого рядка, хоч би скільки задач туди переносили (картка 36й; 2.6
    «Перенести задачу в інший список»)."""
    tz = ZoneInfo(zone)
    lines: list[str] = []
    transfers: list[dict[str, Any]] = []
    lists_gone: set[str] = set()
    for op in changed:
        was = str(op.get("was") or op.get("title") or "")
        if op.get("result") == GONE_RESULT:
            lines.append(texts.ALREADY_GONE.text.format(title=was))
            continue
        if op.get("result") == DONE_RESULT:
            lines.append(texts.ALREADY_DONE.text.format(title=was))
            continue
        if op.get("op") == TASK_MOVE:
            if op.get("result") == LIST_GONE_RESULT:
                gone = str(op.get("list") or "")
                if gone not in lists_gone:
                    lists_gone.add(gone)
                    lines.append(texts.ALREADY_GONE.text.format(title=str(op.get("list_title") or "")))
            else:
                transfers.append(op)
            continue
        if op.get("op") == LIST_DELETE:
            lines.append(texts.LIST_DELETED.text.format(list=was))
            continue
        if op.get("op") in TASK_OPS:
            lines.extend(_task_lines(account, op, was, zone))
            continue
        try:
            found = read.read_event(account, str(op.get("result")), _deadline())
        except (errors.GoogleFailed, errors.SignInAgain):
            found = None
        event = read.event_of(found, zone) if found is not None else None
        once = _occurrence(found, tz)
        day, time = (clock.day_words(once, zone).split(", ", 1)[0], f"{once:%H:%M}") if once else ("", "")
        if op.get("op") == CALENDAR_DELETE:
            deleted = texts.EVENT_DELETED_ONCE if once else texts.EVENT_DELETED
            lines.append(deleted.text.format(title=was, day=day, time=time))
            continue
        title = str(op.get("title") or "")
        renamed = bool(title) and title != was
        if op.get("start"):
            start = _moment(op.get("start")).astimezone(tz)
            to = f"{clock.day_words(start, zone)}, {start:%H:%M}"
            moved = texts.EVENT_MOVED_ONCE if once else texts.EVENT_MOVED
            lines.append(moved.text.format(title=was, to=to, day=day, time=time))
        if renamed:
            name = title if event is None or event.title == was else event.title
            named = texts.EVENT_RENAMED_ONCE if once else texts.EVENT_RENAMED
            lines.append(named.text.format(title=name, day=day, time=time))
    lines.extend(_moved_lines(account, transfers))
    return lines


def _moved_lines(account: Account, moved: list[dict[str, Any]]) -> list[str]:
    """Рядки підсумку перенесень (картка 36ж; architecture 2.6, 2.5): на кожен список, куди, — «Переніс у список
    «…»: «…», «…».» (у список задач — «у список задач»), назви — з перечитаного списку, куди, а якщо Google ще віддає
    старе чи не відповів — із записаного (`was`)."""
    by_list: dict[str, list[dict[str, Any]]] = {}
    for op in moved:
        by_list.setdefault(str(op.get("list") or ""), []).append(op)
    lines: list[str] = []
    for list_id, ops in by_list.items():
        into = list_id if "list_title" in ops[0] else None
        try:
            seen = {task.id: task for task in read.read_tasks(account, _deadline(), list_id=into)}
        except (errors.GoogleFailed, errors.SignInAgain):
            seen = {}
        names = []
        for op in ops:
            task = seen.get(str(op.get("result")))
            names.append(task.title if task is not None else str(op.get("was") or op.get("title") or ""))
        titles = ", ".join(f"«{name}»" for name in names)
        if into is None:
            lines.append(texts.MOVED_TO_TASKS.text.format(titles=titles))
        else:
            lines.append(texts.MOVED_TO_LIST.text.format(list=str(ops[0].get("list_title") or ""), titles=titles))
    return lines


def _task_lines(account: Account, op: dict[str, Any], was: str, zone: str) -> list[str]:
    """Рядки підсумку записаної зміни задачі (J-2 S4, S6, 3b; картка 28а) — з перечитаного з накладеним записаним
    (2.5): задача на годину — подія за id `result`, не відповіла — із записаного: «Поставив «…» в календар на <день
    тижня>, <дата>, <ГГ:ХХ>.»; термін — «Поставив термін «…» — <день>.» (терміну не було) чи «Переніс термін «…» на
    <день>.»; назва — «Змінив назву: «…».»; «виконано» — «Позначив «…» виконаною.» і, коли Google поставив наступну,
    «Наступна — до <дата>.»; видалено — «Видалив «…».» і текст про повторювану."""
    if op.get("op") == TASK_TO_EVENT:
        try:
            found = read.read_event(account, str(op.get("result")), _deadline())
        except (errors.GoogleFailed, errors.SignInAgain):
            found = None
        event = read.event_of(found, zone) if found is not None else None
        title = event.title if event is not None else was
        start = event.start if event is not None else _moment(op.get("start"))
        to = f"{clock.day_words(start, zone)}, {start.astimezone(ZoneInfo(zone)):%H:%M}"
        return [texts.TO_EVENT_DONE.text.format(title=title, to=to)]
    following = _date_words(date.fromisoformat(str(op["next"])), zone) if op.get("next") else None
    if op.get("op") == TASK_COMPLETE:
        lines = [texts.TASK_COMPLETED.text.format(title=was)]
        if following:
            lines.append(texts.NEXT_AFTER_COMPLETE.text.format(day=following.split(", ", 1)[1]))
        return lines
    if op.get("op") == TASK_DELETE:
        lines = [texts.EVENT_DELETED.text.format(title=was)]
        if following:
            lines.append(texts.NEXT_AFTER_DELETE.text.format(day=following.split(", ", 1)[1]))
        return lines
    lines = []
    if op.get("due"):
        day = _date_words(date.fromisoformat(str(op["due"])), zone)
        due_text = texts.DUE_MOVED if op.get("had_due") else texts.DUE_SET
        lines.append(due_text.text.format(title=was, day=day))
    title = str(op.get("title") or "")
    if title and title != was:
        try:
            found = read.read_task(account, str(op.get("result")), _deadline())
        except (errors.GoogleFailed, errors.SignInAgain):
            found = None
        seen = read.task_of(found).title if found is not None and not found.get("deleted") else was
        lines.append(texts.EVENT_RENAMED.text.format(title=title if seen == was else seen))
    return lines


def _date_words(day: date, zone: str) -> str:
    """Термін задачі (лише дата, 2.5) словами `clock.day_words`: «понеділок, 21 грудня»."""
    return clock.day_words(datetime(day.year, day.month, day.day, 12, tzinfo=ZoneInfo(zone)), zone)


def _occurrence(found: dict[str, Any] | None, tz: ZoneInfo) -> datetime | None:
    """Початок входження серії за `originalStartTime` (у поясі `tz`), якщо перечитана подія — входження
    (`recurringEventId`, П6); інакше None."""
    if not found or not found.get("recurringEventId"):
        return None
    original = found.get("originalStartTime") or {}
    raw = original.get("dateTime") if isinstance(original, dict) else None
    if not raw:
        return None
    try:
        return _moment(raw).astimezone(tz)
    except ValueError:
        return None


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
    «Не записано.» під ним (`shown_text`, картка 26); `step` — `cursor` (картка 36и)."""
    state = str(question.get("state") or "")
    shown_state = DONE if state in (WRITING, DONE) else state
    step = int(question.get("cursor") or 0)
    return item(question_id, shown_state, shown_text(question, state), [], step=step)


def step_summary(account: Account, question: dict[str, Any], step: int) -> str:
    """Підсумок кроку `step` питання з перечитаного (`_summary_text`), як у відповіді, що записала цей крок, — для
    натиску чи слова з кроком, який уже позаду (картка 36и; 3.2, 4.9 п. 1)."""
    return _summary_text(account, _at_step(question, step), failed=False)
