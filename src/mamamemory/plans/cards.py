"""Картки «плани» (сьогодні, завтра, цей чи наступний тиждень: події по днях, нижче «Задачі без часу») і «Задачі в
списку» (усі відкриті з ✓ ✗), складені з прочитаного в Google щоразу наново.

Джерело: docs/architecture.md — 2.5 «Календар і задачі» (складає картки «плани» — події з часом, нижче «Задачі без
часу» з терміном у періоді [В 2026-11-13] — і «Задачі в списку» — усі відкриті [В 2026-11-14]), «Спільні
домовленості» («Хід і відповідь»: елемент `{id, kind, state, text, rows?, actions, speech}`, рядок `{id, text,
actions}`, ✓ ✗ у рядку задачі; «Збій для мами»; «Час»), 2.11 (`GET /api/card` будує картку наново), 4.4 крок 1,
4.9 крок 3, 9.3 Є-12 (повторювана задача — звичайним рядком з новим терміном), Є-23 (✓ ✗), Є-31; docs/essence.md —
E-24, E-25, E-06 («Щоб показати план, увійди знову.»), E-40, урок 25 (модель бачить показане з id рядків);
docs/journeys/J-1-shcho-v-mene.md S3–S6, S12; J-2-zminyty-chy-vydalyty.md S1–S2; «✓ ✗ праворуч» [власник,
2026-12-03]; «2 список» [власник, 2026-11-27]. Основа — `HEADERS`, `agenda_card`, `_day_sections`, `_card_item`,
`tasks_card`, `_task_line`, `_due_in`, `_window` у `src/mamamemory/planning/schedule.py` і `_period` у
`src/mamamemory/lead.py` гілки `backup/before-rewrite-2026-12-17` (картка 25).

Id картки: `plans:{хід}:{перший день}:{останній день}` (місцеві дати вікна), `tasks:{хід}` і
`tasks:{хід}:{id списку}` — картка названого списку (картка 36а; architecture 2.5 «Списки задач за назвою», 3.2;
«Так, додай цю таску. Це ж вроді базовий функціонал Tasks. Так,» [власник, 2026-12-24]); з id `GET /api/card`
будує ту саму картку наново (`talk/turn.py`). Натиск ✓ ✗ лише будує питання Згоди (картка 28б). Нічого не пише.

Рядки вибору з кількох однакових подій чи задач (`choice_rows`, картка 26а): docs/architecture.md — 2.7
(`offer_choice`: «тексти рядків застосунок бере сам за id; … натиск на подію чи задачу повертає вибір моделі»),
«Хід і відповідь» (дія «вибрати»), 4.4 п. 3; docs/journeys/J-2-zminyty-chy-vydalyty.md S9; docs/essence.md — E-41,
урок 21; «Всі, що в майбутньому показати.» [власник, 2026-11-15].
"""

import time
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import Any
from zoneinfo import ZoneInfo

from mamamemory.base import clock, errors, texts
from mamamemory.plans import read
from mamamemory.plans.read import Event, Task, TaskList
from mamamemory.store.account import Account

TODAY = "today"
TOMORROW = "tomorrow"
WEEK = "week"
NEXT_WEEK = "next_week"
HEADERS: dict[str, texts.Text] = {
    TODAY: texts.ON_TODAY,
    TOMORROW: texts.ON_TOMORROW,
    WEEK: texts.ON_WEEK,
    NEXT_WEEK: texts.ON_NEXT_WEEK,
}
"""Заголовок картки за періодом (старий `HEADERS`)."""
WEEKS = (WEEK, NEXT_WEEK)

SCHEDULE = "plans:"
"""Префікс id картки «плани»: `plans:{хід}:{перший день}:{останній день}`."""
TASKS = "tasks:"
"""Префікс id картки «Задачі в списку»: `tasks:{хід}`; картка названого списку — `tasks:{хід}:{id списку}`."""
APP_ROW = "p:"
"""Префікс id рядків застосунку (день, «Задачі без часу», «нічого немає», «не вдалося прочитати»); у рядку події
чи задачі id — id запису Google чи посилання `<id списку>.<id задачі>` (у них двокрапки немає)."""
DAY_ROW = APP_ROW + "day:"
DUE_ROW = APP_ROW + "due"
NOTHING_ROW = APP_ROW + "none"
TASKS_FAILED_ROW = APP_ROW + "tasks-failed"

SIGN_IN_ACTION = "показати план"
"""Дія в «Щоб показати план, увійди знову.» (E-06; J-1 S6, крок 5c)."""
DONE = "done"
DELETE = "delete"
PRINT = "print"
"""Дія картки «Друкувати» на картці списку задач з рядками — як `PRINT` у `web/items.js`: натиск не йде на сервер,
телефон сам відкриває вікно друку цієї картки (картка 36л; architecture «Хід і відповідь», 2.12)."""


def print_action() -> dict[str, Any]:
    """«Друкувати» під карткою списку задач; дієслова немає — натиск не стає реплікою (картка 36л; 2.12)."""
    return {"id": PRINT, "label": texts.PRINT.text, "verb": ""}


def actions() -> list[dict[str, Any]]:
    """✓ і ✗ у рядку задачі; дієслово — «Думаю…»: натиск лише будує питання (картка 28б)."""
    return [
        {"id": DONE, "label": texts.DONE_MARK.text, "verb": texts.THINKING.text},
        {"id": DELETE, "label": texts.DELETE_MARK.text, "verb": texts.THINKING.text},
    ]


def period(today: date, low: date, high: date) -> str | None:
    """Період картки з днів `low`…`high` включно: сьогодні, завтра, цей чи наступний тиждень; інше — None (старий
    `_period`)."""
    monday = today + timedelta(days=7 - today.weekday())
    if low == high == today:
        return TODAY
    if low == high == today + timedelta(days=1):
        return TOMORROW
    if today <= low <= high < monday:
        return WEEK
    if monday <= low <= high < monday + timedelta(days=7):
        return NEXT_WEEK
    return None


def window(kind: str, local_now: datetime) -> tuple[datetime, datetime]:
    """Межі періоду в поясі календаря; кінець — наступна місцева північ, не включно; сьогодні й цей тиждень — від
    «зараз» (старий `_window`)."""
    today = local_now.date()
    tz = local_now.tzinfo
    if kind == TOMORROW:
        return _midnight(today + timedelta(days=1), tz), _midnight(today + timedelta(days=2), tz)
    if kind == WEEK:
        return local_now, _midnight(today + timedelta(days=7 - today.weekday()), tz)
    if kind == NEXT_WEEK:
        monday = today + timedelta(days=7 - today.weekday())
        return _midnight(monday, tz), _midnight(monday + timedelta(days=7), tz)
    return local_now, _midnight(today + timedelta(days=1), tz)


def schedule_card(
    account: Account, turn: str, start_day: date, end_day: date, zone: str, deadline: float
) -> dict[str, Any] | None:
    """Картка «плани» на дні `start_day`…`end_day` (місцеві, включно) у поясі `zone`: період — `period`, вікно —
    `window`; у тижні — рядок дня «Понеділок, 21 грудня» без дій; подія — «10:00 Назва» чи «весь день Назва», id
    рядка — id події; далі «Задачі без часу» і задачі з терміном у вікні. Порожньо — «<Заголовок> в календарі нічого
    немає.»; подій немає, задачі є — рядок «В календарі нічого немає.» і задачі; календар не прочитався — «Не вдалося
    прочитати календар…»; задачі не прочитались — картка й рядок «Задачі зараз не вдалося прочитати.». Дні не
    сьогодні, не завтра й не тиждень — None. 401 — `SignInAgain("показати план")`. `deadline` — момент
    `time.monotonic()`."""
    tz = ZoneInfo(zone)
    local_now = clock.now(zone)
    kind = period(local_now.date(), start_day, end_day)
    if kind is None:
        return None
    start, end = window(kind, local_now)
    first, after = start.date(), end.date()
    card_id = f"{SCHEDULE}{turn}:{first.isoformat()}:{(after - timedelta(days=1)).isoformat()}"
    header = HEADERS[kind].text
    try:
        plans = read.read_plans(account, start, end, deadline)
    except errors.SignInAgain as error:
        raise errors.SignInAgain(SIGN_IN_ACTION) from error
    except errors.GoogleFailed:
        return _text(card_id, texts.CALENDAR_FAILED.text)
    if plans.events_failed:
        return _text(card_id, texts.CALENDAR_FAILED.text)
    # скасоване входження повторюваної події — не план (read.py віддає його з `cancelled`)
    events = [event for event in plans.events if not event.cancelled]
    due = [task for task in plans.tasks if task.due is not None and first <= task.due < after]
    if not events and not due and not plans.tasks_failed:
        return _text(card_id, texts.NOTHING_IN_PERIOD.text.format(header=header))
    rows: list[dict[str, Any]] = []
    if events:
        rows.extend(_event_rows(kind, events, first, tz))
    else:
        rows.append(_row(NOTHING_ROW, texts.NOTHING_IN_CALENDAR.text))
    if due:
        rows.append(_row(DUE_ROW, texts.NO_TIME_TASKS.text))
        rows.extend(_row(task.id, task.title) for task in due)
    if plans.tasks_failed:
        rows.append(_row(TASKS_FAILED_ROW, texts.TASKS_NOT_READ.text))
    return _card(card_id, header, rows)


def tasks_card(account: Account, turn: str, deadline: float, task_list: TaskList | None = None) -> dict[str, Any]:
    """Картка «Задачі в списку» (`tasks:{хід}`): усі відкриті задачі в порядку списку, рядок «Назва — до 21
    листопада» (термін — де є; повторювана — звичайним рядком з тим терміном, що дав Google, Є-12), id рядка — id
    задачі, дії ✓ ✗. Порожньо — «Відкритих задач немає.»; не прочиталось — «Не вдалося прочитати задачі…». 401 —
    `SignInAgain("показати план")`. `task_list` — названий список (картка 36а; architecture 2.5, 3.2): id картки
    `tasks:{хід}:{id списку}`, заголовок — назва списку з Google, id рядка — посилання `<id списку>.<id задачі>`;
    порожньо й збій — ті самі тексти. Картка з рядками (загальна й названого списку) має дію картки «Друкувати»
    (картка 36л; «Хід і відповідь», 2.12); текст «Відкритих задач немає.» і текст збою — без неї."""
    card_id = f"{TASKS}{turn}" if task_list is None else f"{TASKS}{turn}:{task_list.id}"
    try:
        found = read.read_tasks(account, deadline, list_id=task_list.id if task_list is not None else None)
    except errors.SignInAgain as error:
        raise errors.SignInAgain(SIGN_IN_ACTION) from error
    except errors.GoogleFailed:
        return tasks_failed(card_id)
    if not found:
        return _text(card_id, texts.NO_OPEN_TASKS.text)
    rows = [{"id": task.id, "text": task_line(task), "actions": actions()} for task in found]
    card = _card(card_id, texts.TASKS_TITLE.text if task_list is None else task_list.title, rows)
    card["actions"] = [print_action()]
    return card


def tasks_failed(card_id: str) -> dict[str, Any]:
    """«Не вдалося прочитати задачі…» з id картки задач (і коли не прочитались самі списки, картка 36а)."""
    return _text(card_id, texts.TASKS_FAILED.text)


def task_line(task: Task) -> str:
    """«Назва — до 21 листопада»; без терміну — «Назва» (старий `_task_line`)."""
    if task.due is None:
        return task.title
    return f"{task.title} — {texts.DUE.text.format(day=day_and_month(task.due))}"


EVENT_ROW = "events:"
TASK_ROW = "tasks:"
"""Префікси id рядка вибору з кількох однакових (`offer_choice`, картка 26а): `events:ІД` / `tasks:ІД`."""
PICK = "pick"


def choice_rows(account: Account, of: str, ids: list[str], zone: str, deadline: float) -> list[dict[str, Any]]:
    """Рядки вибору з кількох однакових (картка 26а; architecture 2.7 `offer_choice`, 4.4 п. 3; J-2 S9) з
    перечитаного за id (`read_event` / `read_task`; урок 21): подія — «<назва> — <день тижня>, <число> <місяця>,
    <ГГ:ХХ>», лише майбутні й не скасовані («Всі, що в майбутньому показати.» [власник, 2026-11-15]); задача —
    `task_line`. Id рядка — `events:ІД` / `tasks:ІД`, дія «вибрати» з дієсловом «Думаю…». Немає, скасоване чи
    минуле — без рядка. `SignInAgain` іде вгору як є (дію підставляє той, хто кличе)."""
    now = clock.now(zone)
    rows: list[dict[str, Any]] = []
    for record_id in dict.fromkeys(ids):
        text = choice_text(account, of, record_id, zone, deadline, now)
        if text is not None:
            prefix = EVENT_ROW if of == "events" else TASK_ROW
            rows.append({"id": prefix + record_id, "text": text, "actions": [pick_action()]})
    return rows


def choice_text(
    account: Account, of: str, record_id: str, zone: str, deadline: float, now: datetime | None = None
) -> str | None:
    """Текст рядка вибору за id (див. `choice_rows`); None — запису немає, він скасований чи вже минув."""
    if of == "events":
        item = read.read_event(account, record_id, deadline)
        event = read.event_of(item, zone) if item is not None else None
        if event is None or event.cancelled or event.start < (now or clock.now(zone)):
            return None
        return f"{event.title} — {clock.day_words(event.start, zone)}, {event.start.astimezone(ZoneInfo(zone)):%H:%M}"
    found = read.read_task(account, record_id, deadline)
    if found is None or found.get("deleted"):
        return None
    return task_line(read.task_of(found))


def pick_action() -> dict[str, Any]:
    """Дія рядка вибору: «вибрати», дієслово «Думаю…» (натиск повертає вибір моделі)."""
    return {"id": PICK, "label": texts.PICK.text, "verb": texts.THINKING.text}


def day_and_month(day: date) -> str:
    """«21 листопада» — частина після коми `clock.day_words`."""
    return clock.day_words(datetime(day.year, day.month, day.day, 12, tzinfo=UTC), "UTC").split(", ", 1)[-1]


def monotonic_deadline(deadline: datetime) -> float:
    """Дедлайн-момент (aware datetime) → момент `time.monotonic()`, якого чекає `plans/read.py`."""
    return time.monotonic() + max(0.0, (deadline - datetime.now(UTC)).total_seconds())


def _event_rows(kind: str, events: list[Event], first: date, tz: ZoneInfo) -> list[dict[str, Any]]:
    """Події по днях (не раніше першого дня вікна): у тижні — рядок дня без дій перед подіями кожного дня (старий
    `_day_sections`)."""
    rows: list[dict[str, Any]] = []
    shown: date | None = None
    for event in events:
        day = max(event.start.astimezone(tz).date(), first)
        if kind in WEEKS and day != shown:
            words = clock.day_words(datetime(day.year, day.month, day.day, 12, tzinfo=tz), str(tz))
            rows.append(_row(DAY_ROW + day.isoformat(), words[:1].upper() + words[1:]))
        shown = day
        rows.append(_row(event.id, _event_line(event, tz)))
    return rows


def _event_line(event: Event, tz: ZoneInfo) -> str:
    """«10:00 Назва» чи «весь день Назва» (старий `_card_item`)."""
    if event.all_day:
        return f"{texts.ALL_DAY.text} {event.title}"
    return f"{event.start.astimezone(tz):%H:%M} {event.title}"


def _row(row_id: str, text: str) -> dict[str, Any]:
    return {"id": row_id, "text": text, "actions": []}


def _card(card_id: str, title: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Елемент `card`; `speech` — заголовок і ті самі рядки текстом."""
    speech = "\n".join([title, *(str(row["text"]) for row in rows)])
    return {
        "id": card_id,
        "kind": "card",
        "state": "live",
        "text": title,
        "rows": rows,
        "actions": [],
        "speech": speech,
    }


def _text(card_id: str, text: str) -> dict[str, Any]:
    """Порожньо чи збій читання — елемент `text` з id картки (як «Поки немає жодного файла…» у `folders/listing.py`)."""
    return {"id": card_id, "kind": "text", "state": "live", "text": text, "actions": [], "speech": text}


def _midnight(day: date, tz: tzinfo | None) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=tz)
