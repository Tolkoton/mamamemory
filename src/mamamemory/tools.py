"""Інструменти асистента (F6 S1 tools-loop): реєстр для циклу Gemini function calling.

`calendar_list` і `tasks_list` — читання; їхня `Reply` (картка) показується мамі як є.
Не робить: змін, видалень, документів (S3, S5).
"""

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from mamamemory import actions, cases, matching, planning
from mamamemory.access import Session
from mamamemory.cases import documents, recall
from mamamemory.config import Config
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_work import GoogleWork, TaskItem
from mamamemory.integrations.store import Store
from mamamemory.planning import schedule
from mamamemory.replies import CANNOT_DO_TEXT, CANNOT_TEXT, Reply


@dataclass(frozen=True)
class ToolContext:
    session: Session
    text: str
    now: datetime
    deadline: datetime
    store: Store
    calendar: GoogleWork
    ai: AI
    config: Config
    message_id: str | None = None
    pending_action: Any = None
    clock: Callable[[], datetime] | None = None
    exchanges: list[dict[str, Any]] = field(default_factory=list)
    """Ті самі обміни, що в підказці циклу (rename-core: картка дня для «таски на 16:00»)."""


@dataclass(frozen=True)
class ToolResult:
    reply: Reply | None
    summary: str


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters_json_schema: dict[str, Any]
    run: Callable[[ToolContext, dict[str, Any]], ToolResult]


PERIOD_PHRASES = {
    "today": "сьогодні", "tomorrow": "завтра", "week": "цей тиждень", "next_week": "наступний тиждень",
}  # fmt: skip


def _calendar_list(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    """Картка періоду — той самий `schedule.show`, що на «які плани на …»."""
    reply = schedule.show(
        context.session, PERIOD_PHRASES[args["period"]], calendar=context.calendar, now=context.now,
        config=context.config,
    )  # fmt: skip
    return ToolResult(reply, reply.text)


def _tasks_list(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    """Картка задач — той самий `schedule.tasks`, що на «які в мене задачі?»."""
    reply = schedule.tasks(calendar=context.calendar, config=context.config)
    return ToolResult(reply, reply.text)


calendar_list = Tool(
    "calendar_list",
    "Show the events of Mom's Google Calendar (and her Google Tasks with a due date in the period) "
    "for a period. "
    "Use when she asks what is planned: «що в мене на цей тиждень?» → week, «що в мене завтра?» → tomorrow, "
    "«які плани на наступний тиждень?» → next_week; «які плани?» without a period → today.",
    {
        "type": "object",
        "properties": {"period": {"type": "string", "enum": list(PERIOD_PHRASES)}},
        "required": ["period"],
    },
    _calendar_list,
)
tasks_list = Tool(
    "tasks_list",
    "Show all of Mom's open Google Tasks, with their due dates. "
    "Use when she asks about her tasks or to-do list without a period: "
    "«які в мене задачі?», «що в списку справ?», «покажи задачі».",
    {"type": "object", "properties": {}},
    _tasks_list,
)
READ_TOOLS = [calendar_list, tasks_list]

TITLE = {
    "type": "object",
    "properties": {"title": {"type": "string", "description": "The name Mom said, its words in any ending"}},
    "required": ["title"],
}
TITLES = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "The (first) name Mom said, its words in any ending"},
        "other_titles": {
            "type": "array",
            "items": {"type": "string"},
            "description": "more names when she names several in one phrase",
        },
    },
    "required": ["title"],
}
SEVERAL = (
    "She may name several in one phrase: the first goes to title, the rest to other_titles "
    "(«видали «написати нотаріусу» і тестові таски»). "
    # loop-flash-all: Flash 3.8 left «видали їх усі» after a list without a tool (eval 2026-11-23, 1/3); this
    # sentence, not the exchanges header, measured 109/109 (.engine/artifacts/spikes/loop-flash-all-several-*)
    "After a list in the recent exchanges, «їх усі», «усі», «обидві» mean every task named in it: "
    "the first goes to title, the rest to other_titles."
)


def _titles(args: dict[str, Any]) -> list[str]:
    """`title`, потім `other_titles` (рядок — одна назва; не рядок — пропущено)."""
    more = args.get("other_titles")
    others = [more] if isinstance(more, str) else more if isinstance(more, list) else []
    return [str(args["title"])] + [t for t in others if isinstance(t, str)]


SEARCH_DAYS = 365  # [тех] find_events потребує time_max (confirm-core Q3)


def _not_found(title: str) -> ToolResult:
    text = (
        f"Не знайшла задачі чи події «{title}». Скажіть назву інакше чи спитайте «які в мене задачі?», щоб "
        "побачити список."
    )
    return ToolResult(Reply(text, state="no-match"), text)


def _propose_tasks(kind: str) -> Callable[[ToolContext, dict[str, Any]], ToolResult]:
    """Знайти задачі за назвою — повністю, розірваною чи вгаданою (task-names) — і лише запропонувати дію
    (виконає сервер на «так» — `actions.answer`); не знайдені назви — у «Не знайшла»."""

    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        found, missing = _tasks_for(context.calendar, _titles(args))
        if not found:
            return _not_found(str(args["title"]))
        items = [_task_item(task, guess_for) for task, guess_for in found.values()]
        reply = actions.propose(context, kind, items, missing=missing)
        return ToolResult(reply, reply.text)

    return run


def _tasks_for(
    calendar: GoogleWork, names: list[str]
) -> tuple[dict[str, tuple[TaskItem, list[str]]], list[str]]:
    """Задачі за `id` у порядку назв, кожна з назвами, для яких її вгадано (порожньо — знайдена повністю), і
    назви без жодної; відкриті задачі читаються щонайбільше раз."""
    found: dict[str, tuple[TaskItem, list[str]]] = {}
    missing: list[str] = []
    listed: list[TaskItem] | None = None
    for name in names:
        if not matching.words(name) and len(matching.compact(name)) < 3:
            continue
        full = calendar.find_tasks(name) if matching.words(name) else []
        guessed: list[TaskItem] = []
        if not full:
            listed = calendar.list_open_tasks() if listed is None else listed
            full = [t for t in listed if matching.same_letters(name, t.title)]
            guessed = [] if full else [t for t in listed if matching.near(name, t.title)]
        for task in full:
            found[task.id] = (task, [])
        for task in guessed:
            _add_guess(found, task, name)
        if not full and not guessed and _said(name) not in {_said(m) for m in missing}:
            missing.append(name)
    return found, missing


def _add_guess(found: dict[str, tuple[TaskItem, list[str]]], task: TaskItem, name: str) -> None:
    """Здогадка для назви: нова — елемент; уже вгадана — ще одна назва; знайдена повністю — не здогадка."""
    if task.id not in found:
        found[task.id] = (task, [name])
    elif found[task.id][1]:
        found[task.id][1].append(name)


def _said(name: str) -> str:
    return name.casefold().strip()


def _task_item(task: TaskItem, guess_for: list[str]) -> dict[str, Any]:
    return {
        "id": task.id,
        "title": task.title,
        "when": "",
        "due": task.due.isoformat() if task.due else "",
        "guess_for": guess_for,
    }


def _calendar_delete(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    """Знайти майбутні події за назвою (від початку сьогоднішньої доби, рік) і запропонувати видалення."""
    zone = context.calendar.timezone()
    today = datetime.combine(context.now.astimezone(ZoneInfo(zone)).date(), time(), tzinfo=ZoneInfo(zone))
    titles = _titles(args)
    if len(titles) == 1:
        found = context.calendar.find_events(titles[0], today, today + timedelta(days=SEARCH_DAYS))
    else:
        found = context.calendar.find_events_any(titles, today, today + timedelta(days=SEARCH_DAYS))
    if not found:
        return _not_found(str(args["title"]))
    found = [e for n, e in enumerate(found) if e.id not in {f.id for f in found[:n]}]
    items = [{"id": e.id, "title": e.title, "when": actions.event_when(e.start, zone)} for e in found]
    reply = actions.propose(context, "delete_event", items)
    return ToolResult(reply, reply.text)


tasks_delete = Tool(
    "tasks_delete",
    "Propose deleting Mom's Google Tasks whose title has the same words, in any ending; "
    "nothing is deleted until she says «так». "
    "Use for «видали задачу …», «прибери задачу …», «видали тестові таски». " + SEVERAL,
    TITLES,
    _propose_tasks("delete_task"),
)
tasks_complete = Tool(
    "tasks_complete",
    "Propose marking Mom's Google Task done; nothing changes until she says «так». "
    "Use when she says she has done it: «я зробила …», «… вже зроблено», «відміть виконаною …». "
    "The task's title has the same words, in any ending. " + SEVERAL,
    TITLES,
    _propose_tasks("complete_task"),
)
calendar_delete = Tool(
    "calendar_delete",
    "Propose deleting upcoming events of Mom's Google Calendar "
    "whose title has the same words, in any ending; "
    "nothing is deleted until she says «так». "
    "Use for «прибери з календаря …», «видали подію …», «скасуй лікаря». " + SEVERAL,
    TITLES,
    _calendar_delete,
)


def _calendar_edit(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    """Знайти майбутні події з часом за назвою і лише запропонувати перенос (виконає `actions.answer`)."""
    zone = context.calendar.timezone()
    today = datetime.combine(context.now.astimezone(ZoneInfo(zone)).date(), time(), tzinfo=ZoneInfo(zone))
    found = context.calendar.find_events(str(args["title"]), today, today + timedelta(days=SEARCH_DAYS))
    timed = [e for e in found if not e.all_day and e.start is not None and e.end is not None]
    if not timed:
        return _not_found(str(args["title"]))
    items = [
        {"id": e.id, "title": e.title, "start": e.start.isoformat(), "end": e.end.isoformat()}
        for e in timed
        if e.start is not None and e.end is not None
    ]
    new_start = planning._start_local(args.get("new_start_local"))
    reply = actions.propose_edit(
        context,
        "edit_event",
        items,
        new_start[:16] if new_start else None,
        planning._day(args.get("new_day")),
    )
    return ToolResult(reply, reply.text)


def _tasks_edit(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    """Знайти задачі за назвою і лише запропонувати нову дату (виконає `actions.answer`)."""
    found = context.calendar.find_tasks(str(args["title"]))
    if not found:
        return _not_found(str(args["title"]))
    items = [{"id": t.id, "title": t.title, "due": t.due.isoformat() if t.due else None} for t in found]
    reply = actions.propose_edit(context, "edit_task", items, None, planning._day(args.get("new_day")))
    return ToolResult(reply, reply.text)


NEW_TIME = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "The name Mom said, its words in any ending"},
        "new_start_local": {
            "type": "string",
            "description": "New date and time YYYY-MM-DDTHH:MM, if she said it",
        },
        "new_day": {"type": "string", "description": "New date YYYY-MM-DD, if she said a day"},
    },
    "required": ["title"],
}
NEW_DAY = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "The name Mom said, its words in any ending"},
        "new_day": {"type": "string", "description": "New due date YYYY-MM-DD, if she said a day"},
    },
    "required": ["title"],
}
calendar_edit = Tool(
    "calendar_edit",
    "Propose moving an upcoming event of Mom's Google Calendar to another day and time; "
    "nothing changes until she says «так». "
    "Use for «перенеси лікаря на четвер о десятій», «перенеси зустріч на завтра». "
    "Dates are in the calendar's time zone; a weekday without «наступний» is the nearest such day.",
    NEW_TIME,
    _calendar_edit,
)
tasks_edit = Tool(
    "tasks_edit",
    "Propose a new due date for Mom's Google Task; nothing changes until she says «так». "
    "Use for «перенеси задачу купити ліки на п'ятницю». "
    # rename-core eval 2026-12-02: with `rename` declared, «перенеси обидві на завтра» after a list of two
    # moved one task (3 of 11 right in full runs; 15/15 before) — moving several is not offered, so no call
    "One task per call: «обидві», «усі», «їх» after a list of several mean several tasks — "
    "then do not call it.",
    NEW_DAY,
    _tasks_edit,
)


def _rename(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    """Зміна назви задачі чи події (rename-core): предмет — час із сьогоднішньої картки дня, назва чи «це»;
    лише запропонувати (виконає `actions.answer`). Чого S1 не розв'язує — NO_SUBJECT."""
    append = _text(args.get("append"))
    new_title = _text(args.get("new_title"))
    ask = None if append or new_title else _ask(args)
    if not append and not new_title and ask is None:
        return NO_SUBJECT
    zone = context.calendar.timezone()
    if _text(args.get("at_time")):
        return _rename_by_time(context, args, new_title, append, ZoneInfo(zone), ask)
    else:
        title = _text(args.get("title"))
        if not title:
            return NO_SUBJECT
        today = datetime.combine(context.now.astimezone(ZoneInfo(zone)).date(), time(), tzinfo=ZoneInfo(zone))
        events = [
            e for e in context.calendar.find_events(title, today, today + timedelta(days=SEARCH_DAYS))
            if not e.all_day and e.start is not None and e.end is not None
        ]  # fmt: skip
        found_tasks = context.calendar.find_tasks(title)
        if events and found_tasks:
            return NO_SUBJECT
        if not events and not found_tasks:
            return _not_found(title)
        items = (
            [_event_item(e.id, e.title, e.start, e.end) for e in events if e.start and e.end]
            if events
            else [{"type": "task", "id": t.id, "title": t.title, "due": t.due.isoformat() if t.due else None,
                   "recurring": False} for t in found_tasks]
        )  # fmt: skip
    reply = actions.propose_rename(context, items, new_title, append, "voice", ask=ask)
    return ToolResult(reply, reply.text)


def _ask(args: dict[str, Any]) -> Literal["append", "new_title"] | None:
    """Яке вужче питання поставити, коли тексту немає (rename-narrow-name Seam 2); інше значення — жодного."""
    found = args.get("ask")
    return "append" if found == "append" else "new_title" if found == "new_title" else None


NO_SUBJECT = ToolResult(Reply(CANNOT_TEXT), "no subject")
"""Предмет S1 не визначено: хід закінчується цією відповіддю, інші інструменти не виконуються (rename-core).
"""


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _event_item(event_id: str, title: str, start: datetime, end: datetime) -> dict[str, Any]:
    times = {"start": start.isoformat(), "end": end.isoformat()}
    return {"type": "event", "id": event_id, "title": title, **times, "recurring": False}  # fmt: skip


def _rename_by_time(
    context: ToolContext,
    args: dict[str, Any],
    new_title: str | None,
    append: str | None,
    tz: ZoneInfo,
    ask: Literal["append", "new_title"] | None = None,
) -> ToolResult:
    """Предмет названо часом з картки (name-by-time): рядок — питання; два — вибір; інакше — текст без
    питання."""
    found = resolve_by_time(
        _shown_card(context.exchanges), str(args["at_time"]), _text(args.get("day")) or "", context.now, tz
    )
    if isinstance(found, NotFound):
        return NO_SUBJECT if found.text == CANNOT_TEXT else ToolResult(Reply(found.text), "not on the plan")
    rows = [found] if isinstance(found, Row) else list(found.rows)
    if len(rows) > 2:
        return NO_SUBJECT
    items = _row_items(context, rows)
    if items is None:
        return NO_SUBJECT
    choice = found.kind if isinstance(found, Choice) else None
    reply = actions.propose_rename(
        context, items, new_title, append, "voice", choice=choice, missed=found.missed, ask=ask
    )
    return ToolResult(reply, "rename proposed")


def _row_items(context: ToolContext, rows: list["Row"]) -> list[dict[str, Any]] | None:
    """Предмети пропозиції з рядків картки (`day_label` рядка); подія зникла чи видалена — `None`."""
    items: list[dict[str, Any]] = []
    for row in rows:
        event = context.calendar.get_event(row.row_id)
        if event is None or event.cancelled:
            return None
        items.append(
            _event_item(event.id, event.title, event.start, event.end) | {"day_label": row.day_label}
        )
    return items


NO_PLAN = "Не бачу вище плану з {}. Спитайте «що в мене сьогодні?» і скажіть ще раз."
EMPTY_AT = (
    "У плані вище о {} нічого немає. Скажіть усе ще раз із назвою, наприклад: «допиши до Standup нотатки»."
)


@dataclass(frozen=True)
class Row:
    """Рядок картки, названий часом (контракт f11 «S2 → S3b», `Item`)."""

    row_id: str
    date: date
    day_label: str | None
    missed: str = ""


@dataclass(frozen=True)
class Choice:
    """Кілька рядків з тим самим часом: різних днів — `days`, одного — `rows`."""

    kind: Literal["days", "rows"]
    rows: tuple[Row, ...]
    missed: str = ""


@dataclass(frozen=True)
class NotFound:
    text: str


def _shown_card(exchanges: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Картка агенди форми S1 з найновішого з трьох останніх обмінів, де вона є (вік тут не перевіряється)."""
    for exchange in reversed(exchanges[-3:]):
        card = exchange.get("card") if isinstance(exchange, dict) else None
        source = card.get("source") if isinstance(card, dict) else None
        if (
            _card_rows(card) is not None
            and isinstance(source, dict)
            and source.get("title") in schedule.HEADERS.values()
        ):
            return card
    return None


def resolve_by_time(
    card: dict[str, Any] | None, at_time: str, day: str, now: datetime, tz: ZoneInfo
) -> Row | Choice | NotFound:
    """Рядок картки з цим часом (J-2 1k, name-by-time Seam): картки немає чи вона з минулого тижня — NO_PLAN;
    о цій годині нічого — EMPTY_AT; названо день без рядка — `missed` і решта рядків; один — `Row`; кілька —
    `Choice`."""
    clock = _hhmm(at_time)
    if clock is None:
        return NotFound(CANNOT_TEXT)
    said = f"{int(clock[:2])}:{clock[3:]}"
    if card is None or _last_week(card, now, tz):
        return NotFound(NO_PLAN.format(said))
    at = [(row, when) for row, when in _dated_rows(card, tz) if row.get("time") == clock]
    if not at:
        return NotFound(EMPTY_AT.format(said))
    at, missed = _on_day(at, day, said)
    named = [(row, when) for row, when in at if row.get("row_id")]
    if not named:
        return NotFound(CANNOT_TEXT)
    today = now.astimezone(tz).date()
    picked = [pair for pair in named if pair[1] == today] or named
    plain_today = card["source"].get("title") == schedule.HEADERS["today"] and not missed
    rows = tuple(_row(row, when, today, said, plain_today, missed) for row, when in picked)
    if len(rows) == 1:
        return rows[0]
    kind: Literal["days", "rows"] = "days" if len({r.date for r in rows}) > 1 else "rows"
    return Choice(kind, rows, missed)


def _hhmm(at_time: str) -> str | None:
    """«9:00», «09:00», «9.00» → «09:00»; інше — `None`."""
    found = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", at_time)
    if found is None or int(found[1]) > 23 or int(found[2]) > 59:
        return None
    return f"{int(found[1]):02d}:{found[2]}"


def _last_week(card: dict[str, Any], now: datetime, tz: ZoneInfo) -> bool:
    """Вікно картки скінчилось до понеділка поточного тижня (Q6)."""
    today = now.astimezone(tz).date()
    monday = datetime.combine(today - timedelta(days=today.weekday()), time(), tzinfo=tz)
    try:
        return datetime.fromisoformat(str(card["source"].get("end"))) <= monday
    except ValueError:
        return True


def _dated_rows(card: dict[str, Any], tz: ZoneInfo) -> list[tuple[dict[str, Any], date]]:
    """Рядки картки з датою (Q1): картка дня — дата початку вікна; тижня — дата вікна з числом заголовка."""
    source = card["source"]
    try:
        start = datetime.fromisoformat(str(source.get("start"))).astimezone(tz).date()
        end = (
            (datetime.fromisoformat(str(source.get("end"))) - timedelta(microseconds=1)).astimezone(tz).date()
        )
    except ValueError:
        return []
    window = [start + timedelta(days=n) for n in range((end - start).days + 1)]
    week = source.get("title") in (schedule.HEADERS["week"], schedule.HEADERS["next_week"])
    dated: list[tuple[dict[str, Any], date]] = []
    for section in card["sections"]:
        when = _section_date(section.get("heading"), window) if week else start
        if when is not None:
            dated += [(row, when) for row in section["rows"]]
    return dated


def _section_date(heading: Any, window: list[date]) -> date | None:
    number = re.search(r"\d+", heading) if isinstance(heading, str) else None
    return next((d for d in window if number is not None and d.day == int(number[0])), None)


def _on_day(
    at: list[tuple[dict[str, Any], date]], day: str, said: str
) -> tuple[list[tuple[dict[str, Any], date]], str]:
    """Названий день — рядки того дня тижня (Q7); їх немає — усі й «У <день> о <час> нічого немає. »."""
    try:
        weekday = date.fromisoformat(day[:10]).weekday() if day else None
    except ValueError:
        weekday = None
    if weekday is None:
        return at, ""
    same = [pair for pair in at if pair[1].weekday() == weekday]
    if same:
        return same, ""
    return at, f"У {actions.ACCUSATIVE[weekday]} о {said} нічого немає. "


def _row(row: dict[str, Any], when: date, today: date, said: str, plain_today: bool, missed: str) -> Row:
    if plain_today and when == today:
        label = None
    else:
        label = f"{'сьогодні' if when == today else actions.WEEKDAYS[when.weekday()]}, {said}"
    return Row(str(row["row_id"]), when, label, missed)


def _card_rows(card: Any) -> list[dict[str, Any]] | None:
    """Рядки картки форми rename-core (розділи зі списками рядків-словників); інакше `None`."""
    sections = card.get("sections") if isinstance(card, dict) else None
    if not isinstance(sections, list):
        return None
    rows: list[dict[str, Any]] = []
    for section in sections:
        found = section.get("rows") if isinstance(section, dict) else None
        if not isinstance(found, list) or not all(isinstance(r, dict) for r in found):
            return None
        rows += found
    return rows


rename = Tool(
    "rename",
    "Propose changing the title of Mom's task or calendar event; nothing changes until she says «так». "
    "Use for «допиши до … X», «додай до назви … X», «відредагуй …, допиши X», «перейменуй … на Y», "
    "«зміни назву … на Y», «виправ назву …». The item is named by its title, by «це» / «його», "
    "or by its time on the plan just shown («таска на 16:00», «та, що о четвертій»). "
    "«додай задачу X» or «додай X» without an existing item is a new task (tasks_add), not this. "
    # name-by-time Q4: without it the model stays silent on a time on several days of a week card (3/3)
    "Only when she names the item by a time that is on several days of a week plan: "
    "still call it with at_time "
    "(and day only if she said one), the app picks the row or asks which. For «це» / «його» still put the "
    "item's title from the exchanges into title. "
    # rename-narrow-name Seam 2 (P-LOOP-NARROW 99/99, placed before the cannot-do sentence that stays last)
    "When she names the item but not the text — «допиши до лікаря», «додай щось до назви лікаря», "
    "«перейменуй задачу купити хліб», «зміни назву лікаря» — still call this tool, with no append and no "
    "new_title, and ask: append for adding to the title, new_title for a whole new title; the app asks her "
    "for the text. "
    # cannot-do Q5: without it «додай до Prep Codecentric нотатки» goes to cannot_do (eval 0/3; with it 69/69)
    "Whatever X is — «нотатки», a word, a note — «додай до <item> X» and «допиши X» add X to the title: "
    "this tool, never cannot_do.",
    {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "The item's name as Mom said it, if she named it"},
            "at_time": {
                "type": "string",
                "description": "HH:MM — the item's time on the shown plan, if named by time",
            },
            "day": {"type": "string", "description": "YYYY-MM-DD, if she named the item's day"},
            "append": {"type": "string", "description": "Text to add at the end of the title («допиши X»)"},
            "new_title": {"type": "string", "description": "The whole new title («перейменуй на Y»)"},
            "ask": {
                "type": "string",
                "enum": ["append", "new_title"],
                "description": (
                    "Only when she did not say the text: «допиши до …» → append; «перейменуй …» → new_title"
                ),
            },
        },
    },
    _rename,
)


def _case_show_material(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    """Документ справи (show-document): названої чи тієї, про яку щойно розповідали."""
    name = args.get("case_name")
    reply = documents.show(
        context.session,
        name.strip() if isinstance(name, str) and name.strip() else None,
        store=context.store,
        ai=context.ai,
        calendar=context.calendar,
    )
    return ToolResult(reply, reply.text)


case_show_material = Tool(
    "case_show_material",
    "Show Mom the document itself (a photo or a PDF) of one of her cases, right in the conversation. "
    "Use for «покажи мені сам документ», «відкрий документ», «покажи аналізи пані Шмідт». "
    "A document she names by what it is («моє резюме») — document_find. "
    "Pass case_name only when she names the case; "
    "for «сам документ» after talking about a case, leave it out.",
    {
        "type": "object",
        "properties": {
            "case_name": {"type": "string", "description": "The person or project she named, as said"},
        },
    },
    _case_show_material,
)
TOOLS = READ_TOOLS + [
    tasks_delete,
    tasks_complete,
    calendar_delete,
    calendar_edit,
    tasks_edit,
    rename,
    case_show_material,
]


NO_ARGS: dict[str, Any] = {"type": "object", "properties": {}}


def _clock(context: ToolContext) -> Callable[[], datetime]:
    return context.clock or (lambda: context.now)


def _key(context: ToolContext) -> str:
    return context.message_id or uuid.uuid4().hex


def _answered(reply: Reply) -> ToolResult:
    return ToolResult(reply, reply.text)


def _start(week: bool) -> Callable[[ToolContext, dict[str, Any]], ToolResult]:
    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        return _answered(
            planning.start(
                context.session,
                context.text,
                ai=context.ai,
                calendar=context.calendar,
                store=context.store,
                now=context.now,
                config=context.config,
                week=week,
                replace_asking=True,
            )  # fmt: skip
        )

    return run


def _case_note(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    return _answered(
        cases.add_note(
            context.session,
            context.text,
            _key(context),
            ai=context.ai,
            store=context.store,
            now=context.now,
            config=context.config,
            deadline=context.deadline,
            clock=_clock(context),
        )  # fmt: skip
    )


def _case_move(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    return _answered(
        cases.move_material(
            context.session,
            context.text,
            ai=context.ai,
            store=context.store,
            now=context.now,
            config=context.config,
            deadline=context.deadline,
            clock=_clock(context),
        )  # fmt: skip
    )


def _case_recall(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    return _answered(
        recall.recall(
            context.session,
            context.text,
            store=context.store,
            ai=context.ai,
            calendar=context.calendar,
            now=context.now,
        )  # fmt: skip
    )


def _journal_working_on(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    return _answered(
        cases.worklog.add(context.session, context.text, _key(context), store=context.store, now=context.now)
    )


def _journal_ask(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    return _answered(
        cases.worklog.answer(
            context.session,
            context.text,
            store=context.store,
            ai=context.ai,
            calendar=context.calendar,
            now=context.now,
        )  # fmt: skip
    )


def _help(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    from mamamemory import access, assistant

    return _answered(Reply(assistant.guide_text(access.language(context.session, context.store))))


BOTH = (
    "A phrase both about a person and an action («пані Шмідт просила передзвонити», «пан Кох просив …») is "
    "ambiguous: call no tool at all."
)
tasks_add = Tool(
    "tasks_add",
    "Add a new task or appointment for Mom to plan into her calendar. "
    "Use for «додай задачу купити хліб», «треба ще в аптеку», «лікар у середу о десятій». "
    "Not for writing down facts about a person or a case (case_note), "
    "not for showing her tasks (tasks_list), not for planning the whole week (plan_week). " + BOTH,
    NO_ARGS,
    _start(False),
)
plan_week = Tool(
    "plan_week",
    "Plan Mom's week: only when she asks to plan («сплануй мені тиждень», «давай планувати»), even if the "
    "same phrase names tasks. A single new task is tasks_add.",
    NO_ARGS,
    _start(True),
)
case_note = Tool(
    "case_note",
    "Write down a note with facts about a person or a case (a patient, a project) — "
    "not a task for the calendar. "
    "Use for «запиши до справи пані Шмідт, що в неї алергія», «запиши до пані Шмідт, що …», "
    "«запам'ятай, що пан Кох переїхав». Moving an existing note to another case is case_move. " + BOTH,
    NO_ARGS,
    _case_note,
)
case_move = Tool(
    "case_move",
    "Move a note, photo or document that is already saved into another case. "
    "Use for «нотатку про Шмідт перенеси в Мюллер», «переклади це до пана Коха», «це не до X, а до Y». "
    "Writing a new note is case_note.",
    NO_ARGS,
    _case_move,
)
case_recall = Tool(
    "case_recall",
    "Tell Mom what is known about a person or a case from its notes and documents. "
    "Use for «що ми знаємо про пані Шмідт?», «що вже з'ясували по городу?», «нагадай про пана Коха». "
    "Not what she herself did (journal_ask), not her calendar (calendar_list).",
    NO_ARGS,
    _case_recall,
)
journal_working_on = Tool(
    "journal_working_on",
    "Record what Mom is working on right now, in her work journal. "
    "Use for «зараз працюю над звітом», «я зараз роблю …», «сиджу над …». "
    "Not a note about a person, not a task for later.",
    NO_ARGS,
    _journal_working_on,
)
journal_ask = Tool(
    "journal_ask",
    "Answer what Mom did or worked on, from her work journal. "
    "Use for «що я робила вчора?», «що я робила з договором?», «над чим я працювала?». "
    "Not what is planned in her calendar (calendar_list), not what is known about a case (case_recall).",
    NO_ARGS,
    _journal_ask,
)
help = Tool(
    "help",
    "Tell Mom what the assistant can do. Use for «що ти вмієш?», «як з тобою працювати?», «допоможи».",
    NO_ARGS,
    _help,
)
TOOLS = TOOLS + [
    tasks_add,
    plan_week,
    case_note,
    case_move,
    case_recall,
    journal_working_on,
    journal_ask,
    help,
]


def _document_find(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    """Документ за тим, що це за документ (find-document, J-3 v2)."""
    reply = documents.find(
        context.session,
        str(args.get("what") or "").strip(),
        store=context.store,
        ai=context.ai,
        calendar=context.calendar,
        deadline=context.deadline,
    )
    return ToolResult(reply, reply.text)


def _documents_list(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    """Картка «Справи й файли» (find-document, J-3 v2 S11)."""
    reply = documents.catalogue(
        context.session,
        store=context.store,
        ai=context.ai,
        calendar=context.calendar,
        deadline=context.deadline,
    )
    return ToolResult(reply, reply.text)


document_find = Tool(
    "document_find",
    "Show Mom a document she names by what it is, from any of her cases or from files without a case. "
    "Use for «покажи моє резюме», «відкрий аналізи від 13-го», «де мій договір?». "
    "If she names the case («покажи документ пані Шмідт») or says «сам документ», use case_show_material.",
    {
        "type": "object",
        "properties": {"what": {"type": "string"}},
        "required": ["what"],
    },
    _document_find,
)
documents_list = Tool(
    "documents_list",
    "Show Mom the list of her cases and the files in each, and files without a case. "
    "Use for «які в мене справи?», «які є папки і файли?», «що в мене збережено?».",
    NO_ARGS,
    _documents_list,
)
TOOLS = TOOLS + [document_find, documents_list]


def _cannot_do(context: ToolContext, args: dict[str, Any]) -> ToolResult:
    """Зміна, якої жоден інструмент не робить (J-2 S17): лише текст, нічого не читає й не пише (cannot-do)."""
    return ToolResult(Reply(CANNOT_DO_TEXT, state="no-match"), "cannot do")


cannot_do = Tool(
    "cannot_do",
    "Mom asks to change something about an existing task or event that no other tool can change: make it "
    "repeat, add or change a reminder, a colour, guests or attendees, a description, a location. Nothing is "
    "changed; the app tells her what it can do instead. Not for moving or changing its time or day "
    "(calendar_edit / tasks_edit), its title (rename), deleting, completing, or adding a new task.",
    {"type": "object", "properties": {"what": {"type": "string", "description": "What she asked to change"}}},
    _cannot_do,
)
TOOLS = TOOLS + [cannot_do]  # останнім — порядок, у якому спайк P-LOOP-CANNOT оголошував інструменти
