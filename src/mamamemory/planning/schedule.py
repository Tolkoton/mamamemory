"""Показ запланованого (поправка F2 show-schedule): «які плани на сьогодні / завтра / тиждень»,
«наступний тиждень» — події календаря мами за період, по днях, і задачі Google Tasks з датою в періоді
(calm-open). Нічого не записує.
"""

import dataclasses
import json
import re
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any
from zoneinfo import ZoneInfo

from mamamemory.access import Session
from mamamemory.config import Config
from mamamemory.errors import LoginExpired, MissingScopes, NotSignedIn
from mamamemory.integrations.google_work import AgendaItem, Change, GoogleWork, TaskItem
from mamamemory.replies import Card, CardItem, CardSection, Reply

HEADERS = {
    "today": "На сьогодні",
    "tomorrow": "На завтра",
    "week": "На цей тиждень",
    "next_week": "На наступний тиждень",
}
TASKS_HEADER = "Задачі без часу:"
LIST_HEADER = "Задачі в списку:"
NO_OPEN_TASKS = "Відкритих задач немає."
TASKS_OFF = "Список задач вимкнено."
NOTHING_ROW = "В календарі нічого немає."
TASKS_FAILED = "Не вдалося прочитати задачі, спробуйте ще раз."
CALENDAR_FAILED = "Не вдалося прочитати календар, спробуйте ще раз."
WEEKDAYS = ("Понеділок", "Вівторок", "Середа", "Четвер", "П'ятниця", "Субота", "Неділя")
MONTHS = (
    "січня", "лютого", "березня", "квітня", "травня", "червня",
    "липня", "серпня", "вересня", "жовтня", "листопада", "грудня",
)  # fmt: skip


def period(text: str) -> str:
    """`today`, `tomorrow`, `week` чи `next_week` — за цілими словами тексту."""
    words = re.findall(r"[\w'ʼ’]+", text.casefold())
    week = any(w.startswith(("тижд", "тижн")) for w in words)
    if "завтра" in words:
        return "tomorrow"
    if week and any(w.startswith("наступн") for w in words):
        return "next_week"
    return "week" if week else "today"


def show(session: Session, text: str, *, calendar: GoogleWork, now: datetime, config: Config) -> Reply:
    """Події календаря за період з тексту, по днях; немає — «На … в календарі нічого немає.»; календар не
    прочитався — `CALENDAR_FAILED` (read-failure-words); протухлий вхід піднімається."""
    kind = period(text)
    try:
        tz = ZoneInfo(calendar.timezone())
        start, end = _window(kind, now.astimezone(tz))
        items = calendar.list_agenda(start, end)
    except (LoginExpired, MissingScopes, NotSignedIn):
        raise
    except Exception as exc:
        failed = {"event": "error", "kind": "CalendarFailed", "error": type(exc).__name__}
        print(json.dumps(failed), flush=True)
        return Reply(CALENDAR_FAILED, state="error")
    found = _open_tasks(calendar) if config.use_tasks else []
    if not items and not _due_in(found, start.date(), end.date()):
        return Reply(f"{HEADERS[kind]} в календарі нічого немає.", state="empty")
    source = agenda_source(HEADERS[kind], start, end)
    card, text = agenda_card(source, now=now, tz=tz, config=config, events=items, tasks=found)
    return Reply(text, card=card)


def agenda_source(title: str, start: datetime, end: datetime) -> dict[str, str]:
    """`source` картки дня й тижня (redraw-all): межі вікна в поясі календаря і заголовок."""
    return {"kind": "agenda", "start": start.isoformat(), "end": end.isoformat(), "title": title}


KINDS = {title: kind for kind, title in HEADERS.items()}


def agenda_card(
    source: dict[str, str],
    *,
    now: datetime,
    tz: ZoneInfo,
    config: Config,
    events: list[AgendaItem],
    tasks: list[TaskItem],
) -> tuple[Card, str]:
    """Картка дня чи тижня і її текст для 🔊 (redraw-all, один будівник з `show`): вікно від `max(start, now)`
    до `end` у поясі `tz`; події — уже прочитані й накладені; задачі — з терміном у вікні з переданого списку
    (без `use_tasks` — без задач); порожнє вікно — рядок `NOTHING_ROW`. Google не читає."""
    title = source["title"]
    kind = KINDS[title]
    start = max(datetime.fromisoformat(source["start"]), now).astimezone(tz)
    end = datetime.fromisoformat(source["end"])
    first = start.date()
    due = _due_in(tasks, first, end.astimezone(tz).date()) if config.use_tasks else []
    lines = (
        [f"{title}:", *_lines(kind, events, first, tz)] if events else [f"{title} в календарі нічого немає."]
    )
    listed = [TASKS_HEADER, *(f"• {task.title}" for task in due)] if due else []
    nothing = [CardSection(None, [CardItem(None, NOTHING_ROW)])]
    sections = _day_sections(kind, events, first, tz) if events else nothing
    if due:
        rows = [CardItem(None, task.title, row_id=task.id) for task in due]
        sections.append(CardSection(TASKS_HEADER.rstrip(":"), rows))
    card = Card(title, sections, source=agenda_source(title, start, end))
    return card, "\n".join([*lines, *listed])


def _day_sections(kind: str, items: list[AgendaItem], first: date, tz: ZoneInfo) -> list[CardSection]:
    """Події по днях, як `_lines`: для тижня — розділ на день із заголовком дня; інакше — один без
    заголовка."""
    sections: list[CardSection] = []
    shown: date | None = None
    for item in items:
        day = max(item.day, first)
        if not sections or (kind in ("week", "next_week") and day != shown):
            heading = f"{WEEKDAYS[day.weekday()]}, {day.day} {MONTHS[day.month - 1]}"
            sections.append(CardSection(heading if kind in ("week", "next_week") else None, []))
        shown = day
        sections[-1].items.append(_card_item(item, tz))
    return sections


def _card_item(item: AgendaItem, tz: ZoneInfo) -> CardItem:
    row_id = item.id or None
    if item.all_day or item.start is None:
        return CardItem("весь день", item.title, row_id=row_id)
    return CardItem(f"{item.start.astimezone(tz):%H:%M}", item.title, row_id=row_id)


def tasks(*, calendar: GoogleWork, config: Config) -> Reply:
    """«Які в мене задачі?» (tasks-list): усі відкриті задачі Google Tasks у порядку списку, з датою,
    де вона є. Будь-яка помилка читання — текст збою. Нічого не пише."""
    if not config.use_tasks:
        return Reply(TASKS_OFF)
    try:
        found = calendar.list_open_tasks()
    except Exception:
        return Reply(TASKS_FAILED, state="error")
    if not found:
        return Reply(NO_OPEN_TASKS, state="empty")
    card, text = tasks_card(found)
    return Reply(text, card=card)


TASKS_SOURCE = {"kind": "tasks"}


def tasks_card(found: list[TaskItem]) -> tuple[Card, str]:
    """Картка «Задачі в списку» з `id` задачі в кожному рядку (row-press) і її текст для 🔊; порожній список —
    один рядок «Відкритих задач немає.» (лише перемальовування — `tasks` на порожній відповідає текстом)."""
    title = LIST_HEADER.rstrip(":")
    if not found:
        return Card(
            title, [CardSection(None, [CardItem(None, NO_OPEN_TASKS)])], source=dict(TASKS_SOURCE)
        ), NO_OPEN_TASKS
    card = Card(title, [CardSection(None, [_task_item(task) for task in found])], source=dict(TASKS_SOURCE))
    return card, "\n".join([LIST_HEADER, *(_task_line(task) for task in found)])


def _task_item(task: TaskItem) -> CardItem:
    due = f"до {task.due.day} {MONTHS[task.due.month - 1]}" if task.due is not None else None
    return CardItem(None, task.title, due, task_id=task.id)


def _task_line(task: TaskItem) -> str:
    if task.due is None:
        return f"• {task.title}"
    return f"• {task.title} — до {task.due.day} {MONTHS[task.due.month - 1]}"


def _due_in(tasks: list[TaskItem], first: date, end: date) -> list[TaskItem]:
    """Задачі з датою від `first` включно до `end` не включно (місцеві дати вікна), у порядку списку."""
    return [task for task in tasks if task.due is not None and first <= task.due < end]


def _open_tasks(calendar: GoogleWork) -> list[TaskItem]:
    """Відкриті задачі Google Tasks; будь-яка помилка — без розділу задач (календар лишається)."""
    try:
        return calendar.list_open_tasks()
    except Exception:
        return []


def _window(kind: str, local_now: datetime) -> tuple[datetime, datetime]:
    """Межі періоду в зоні календаря; кінець — наступна місцева північ (не включно)."""
    today = local_now.date()
    tz = local_now.tzinfo
    if kind == "tomorrow":
        return _midnight(today + timedelta(days=1), tz), _midnight(today + timedelta(days=2), tz)
    if kind == "week":
        return local_now, _midnight(today + timedelta(days=7 - today.weekday()), tz)
    if kind == "next_week":
        monday = today + timedelta(days=7 - today.weekday())
        return _midnight(monday, tz), _midnight(monday + timedelta(days=7), tz)
    return local_now, _midnight(today + timedelta(days=1), tz)


def _midnight(day: date, tz: tzinfo | None) -> datetime:
    return datetime.combine(day, time(), tzinfo=tz)


def _lines(kind: str, items: list[AgendaItem], first: date, tz: ZoneInfo) -> list[str]:
    """По днях (не раніше першого дня періоду); рядок дня — лише для тижня."""
    lines: list[str] = []
    shown: date | None = None
    for item in items:
        day = max(item.day, first)
        if kind in ("week", "next_week") and day != shown:
            lines.append(f"{WEEKDAYS[day.weekday()]}, {day.day} {MONTHS[day.month - 1]}:")
        shown = day
        lines.append(_item_line(item, tz))
    return lines


def _item_line(item: AgendaItem, tz: ZoneInfo) -> str:
    if item.all_day or item.start is None:
        return f"• весь день — {item.title}"
    return f"• {item.start.astimezone(tz):%H:%M} {item.title}"


# ------------------------------------------------------------------ redraw-all: накладання власних записів


CLOSING = ("delete_task", "complete_task")


def overlaid(
    reread: list[TaskItem], changes: list[Change], task_inserts: list[Change] | None = None
) -> list[TaskItem]:
    """Перечитаний список з власними записами запиту (row-press): закрите входження прибрано (той самий `id` з
    пізнішим терміном — наступна повторювана — лишається); змінені назва й термін — нові; вставлена задача,
    якої перечитування ще не має, — у кінці (redraw-all)."""
    closed = {item_id: fields.get("due", "") for op, item_id, fields in changes if op in CLOSING}
    patched: dict[str, dict[str, str]] = {}
    for op, item_id, fields in changes:
        if op == "patch_task":
            patched[item_id] = patched.get(item_id, {}) | fields
    found = [_patched(task, patched.get(task.id)) for task in reread if not _closed_occurrence(task, closed)]
    known = {task.id for task in reread}
    for _op, item_id, fields in task_inserts or []:
        if item_id not in known and item_id not in closed:
            known.add(item_id)
            found.append(_patched(TaskItem(item_id, fields.get("title", ""), None), patched.get(item_id)))
    return found


def _closed_occurrence(task: TaskItem, closed: dict[str, str]) -> bool:
    if task.id not in closed:
        return False
    written = closed[task.id]
    return not (written and task.due is not None and task.due > date.fromisoformat(written))


def _patched(task: TaskItem, fields: dict[str, str] | None) -> TaskItem:
    if not fields:
        return task
    due = date.fromisoformat(fields["due"]) if fields.get("due") else task.due
    return dataclasses.replace(task, title=fields.get("title", task.title), due=due)


def overlaid_events(
    reread: list[AgendaItem],
    event_changes: list[Change],
    window_start: datetime,
    window_end: datetime,
    tz: ZoneInfo,
) -> list[AgendaItem]:
    """Перечитані події вікна з власними записами подій запиту: видалена прибрана; перенесена — з новим часом
    (поза вікном — прибрана); вставлена, якої перечитування ще не має, — додана (у вікні); порядок — за часом,
    як `list_agenda` (на весь день — перед подіями з часом свого дня); рівний початок — перечитані, далі
    вставлені."""
    deleted = {item_id for op, item_id, _ in event_changes if op == "delete_event"}
    moved = {item_id: fields for op, item_id, fields in event_changes if op == "move_event"}
    titled = {item_id: fields["title"] for op, item_id, fields in event_changes if op == "patch_event"}
    found: list[AgendaItem] = []
    for item in reread:
        if item.id in deleted:
            continue
        if item.id in titled:
            item = dataclasses.replace(item, title=titled[item.id])
        if item.id in moved:
            item = _moved(item, moved[item.id], tz)
            if not _in_window(item, window_start, window_end):
                continue
        found.append(item)
    known = {item.id for item in reread}
    for op, item_id, fields in event_changes:
        if op != "insert_event" or item_id in known or item_id in deleted:
            continue
        known.add(item_id)
        item = _moved(
            AgendaItem(fields.get("title", ""), None, window_start.date(), False, item_id), fields, tz
        )
        item = _moved(item, moved[item_id], tz) if item_id in moved else item
        item = dataclasses.replace(item, title=titled[item_id]) if item_id in titled else item
        if _in_window(item, window_start, window_end):
            found.append(item)
    return sorted(found, key=lambda item: _order(item, tz))


def _moved(item: AgendaItem, fields: dict[str, str], tz: ZoneInfo) -> AgendaItem:
    start = datetime.fromisoformat(fields["start"]).astimezone(UTC_ZONE)
    end = datetime.fromisoformat(fields["end"]).astimezone(UTC_ZONE) if fields.get("end") else None
    return dataclasses.replace(item, start=start, end=end, day=start.astimezone(tz).date(), all_day=False)


def _in_window(item: AgendaItem, window_start: datetime, window_end: datetime) -> bool:
    if item.start is None:
        return True
    finish = item.end if item.end is not None else item.start
    return item.start < window_end and (finish > window_start or item.start >= window_start)


def _order(item: AgendaItem, tz: ZoneInfo) -> tuple[date, int, datetime]:
    if item.all_day or item.start is None:
        return item.day, 0, datetime.min.replace(tzinfo=UTC_ZONE)
    return item.start.astimezone(tz).date(), 1, item.start


UTC_ZONE = ZoneInfo("UTC")


def stale_record(
    card_id: str, source: dict[str, str], changes: list[Change], event_changes: list[Change]
) -> dict[str, Any] | None:
    """Запис `redraw` застарілої картки (redraw-all, власник 2026-11-28): вікно не перечитується; закрите,
    перенесене поза вікно й видалене — `drop`, перейменоване — `patch: {title}`, подія, перенесена в межах
    того самого дня на картці одного дня, — `patch: {time}`; нічого — `None`. Дні й «HH:MM» — у зсуві
    `source.start`."""
    start = datetime.fromisoformat(source["start"])
    offset = start.tzinfo
    end = datetime.fromisoformat(source["end"]).astimezone(offset)
    one_day = KINDS[source["title"]] in ("today", "tomorrow")
    drop: list[str] = []
    patch: dict[str, dict[str, str]] = {}
    for op, item_id, fields in changes:
        if op in CLOSING:
            drop.append(item_id)
        elif op == "patch_task":
            due = fields.get("due")
            if due and not start.date() <= date.fromisoformat(due) < end.date():
                drop.append(item_id)
            elif fields.get("title"):
                patch[item_id] = patch.get(item_id, {}) | {"title": fields["title"]}
    for op, item_id, fields in event_changes:
        if op == "delete_event":
            drop.append(item_id)
        elif op == "move_event":
            moved = datetime.fromisoformat(fields["start"]).astimezone(offset)
            if one_day and moved.date() == start.date():
                patch[item_id] = patch.get(item_id, {}) | {"time": f"{moved:%H:%M}"}
            else:
                drop.append(item_id)
        elif op == "patch_event":
            patch[item_id] = patch.get(item_id, {}) | {"title": fields["title"]}
    drop = list(dict.fromkeys(drop))
    patch = {item_id: fields for item_id, fields in patch.items() if item_id not in drop}
    if not drop and not patch:
        return None
    return {"card_id": card_id, "drop": drop, "patch": patch}
