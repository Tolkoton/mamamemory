"""Інструменти читання календаря й задач для моделі розмови: `calendar_list(from, to)`, `tasks_list()`,
`show_schedule(from, to)`, `show_tasks()`.

Джерело: docs/architecture.md — 2.7 (таблиця інструментів: `calendar_list` і `tasks_list` — з id, для моделі, без
показу; `show_schedule` — картка «плани» на екран і ті самі рядки з id моделі, урок 25; `show_tasks` — картка
«Задачі в списку» з ✓ ✗), 2.5, «Спільні домовленості» («Інструмент для моделі»: опис українською з групою синонімів,
помилка — `{"error"}` моделі; «Хто що каже мамі»; «Збій для мами»; «Час»: моделі — місцевий час
`YYYY-MM-DDTHH:MM`), 9.3 Є-13 (будь-які слова про задачі, зокрема про покупки, — картка з усіма відкритими, фільтра
немає); docs/essence.md — E-24, E-25, E-26 (інший проміжок — словами з календаря, без картки), урок 25. Основа —
список `OWN` і функції `_own`, `_period`, `_event_row`, `_task_row` у `src/mamamemory/lead.py` гілки
`backup/before-rewrite-2026-12-17`, перекладено й доповнено групами слів з E-24, E-25 (картка 25). Картка 31:
описи `calendar_list` і `tasks_list` — «також для «сплануй тиждень»» (architecture 2.7, 4.3 крок 4; essence E-46),
слова — з опису `plan_week` у `src/mamamemory/tools.py` тієї ж гілки. Картка 36а: `tasks_list(list?)` і
`show_tasks(list?)` — список задач за назвою (architecture 2.5 «Списки задач за назвою», 2.7 таблиця інструментів,
3.2, 9.3 Є-13: без названого списку — список задач, як досі, покупки теж; «Так, додай цю таску. Це ж вроді базовий
функціонал Tasks. Так,» [власник, 2026-12-24]).

Нічого не пише. 401 Google — `SignInAgain("показати план")` наверх, моделі не віддається (`talk/loop.py` пропускає
збої для мами); інший збій читання — `{"error"}` моделі в `calendar_list` і `tasks_list`, а картки самі кажуть
«Не вдалося прочитати…».
"""

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from mamamemory.base import errors
from mamamemory.models.gemini import Ctx, Tool
from mamamemory.plans import cards, read

LOCAL = "%Y-%m-%dT%H:%M"


def _days(args: dict[str, Any]) -> tuple[date, date] | dict[str, Any]:
    try:
        low, high = date.fromisoformat(str(args.get("from"))), date.fromisoformat(str(args.get("to")))
    except ValueError:
        return {"error": "from і to — дні YYYY-MM-DD"}
    if high < low:
        return {"error": "to раніше за from"}
    return low, high


def _calendar(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    days = _days(args)
    if isinstance(days, dict):
        return days
    low, high = days
    tz = ZoneInfo(ctx.zone)
    start = datetime(low.year, low.month, low.day, tzinfo=tz)
    after = high + timedelta(days=1)
    end = datetime(after.year, after.month, after.day, tzinfo=tz)
    try:
        events = read.read_events(ctx.account, start, end, cards.monotonic_deadline(ctx.turn_deadline))
    except errors.SignInAgain as error:
        raise errors.SignInAgain(cards.SIGN_IN_ACTION) from error
    except errors.GoogleFailed:
        return {"error": "календар не відповів"}
    return {
        "events": [
            {
                "id": event.id,
                "title": event.title,
                "start": event.start.astimezone(tz).strftime(LOCAL),
                "end": event.end.astimezone(tz).strftime(LOCAL),
                "all_day": event.all_day,
            }
            for event in events
            if not event.cancelled
        ]
    }


NO_SUCH_LIST = "немає такого списку"
LISTS_FAILED = "списки задач не відповіли"


def _named(ctx: Ctx, args: dict[str, Any], deadline: float) -> read.TaskList | None | dict[str, Any]:
    """Список, який назвала людина (`list`, картка 36а): None — без `list` чи це сам список задач (`@default`, як
    без назви); немає такого — `{"error": "немає такого списку", "lists": […]}`; списки не прочитались — `{"error"}`.
    401 — `SignInAgain("показати план")`."""
    name = str(args.get("list") or "").strip()
    if not name:
        return None
    try:
        lists = read.read_lists(ctx.account, deadline)
    except errors.SignInAgain as error:
        raise errors.SignInAgain(cards.SIGN_IN_ACTION) from error
    except errors.GoogleFailed:
        return {"error": LISTS_FAILED}
    found = read.find_list(lists, name)
    if found is None:
        return {"error": NO_SUCH_LIST, "lists": [one.title for one in lists]}
    return None if found.default else found


def _tasks(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    deadline = cards.monotonic_deadline(ctx.turn_deadline)
    named = _named(ctx, args, deadline)
    if isinstance(named, dict):
        return named
    try:
        found = read.read_tasks(ctx.account, deadline, list_id=named.id if named is not None else None)
    except errors.SignInAgain as error:
        raise errors.SignInAgain(cards.SIGN_IN_ACTION) from error
    except errors.GoogleFailed:
        return {"error": "список задач не відповів"}
    answer: dict[str, Any] = {
        "tasks": [
            {"id": task.id, "title": task.title, "due": task.due.isoformat() if task.due else None} for task in found
        ]
    }
    if named is not None:
        return {"list": named.title, **answer}
    try:
        answer["lists"] = [one.title for one in read.read_lists(ctx.account, deadline)]
    except errors.GoogleFailed:
        pass
    return answer


def _shown(ctx: Ctx, item: dict[str, Any]) -> dict[str, Any]:
    """Картка — у відповідь ходу; моделі — що показано і ті самі рядки з id (урок 25)."""
    ctx.items.append(item)
    rows = [{"id": row["id"], "text": row["text"]} for row in item.get("rows") or []]
    return {"shown_to_user": str(item["text"]), "rows": rows} if rows else {"shown_to_user": str(item["text"])}


def _schedule(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    days = _days(args)
    if isinstance(days, dict):
        return days
    deadline = cards.monotonic_deadline(ctx.turn_deadline)
    item = cards.schedule_card(ctx.account, ctx.turn, days[0], days[1], ctx.zone, deadline)
    if item is None:
        return {
            "error": "картка — лише на сьогодні, завтра, цей чи наступний тиждень; інший проміжок прочитай "
            "calendar_list і скажи словами"
        }
    return _shown(ctx, item)


def _show_tasks(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    """Картка задач (без `list` чи названого списку). Списки не прочитались — людині той самий текст застосунку
    «Не вдалося прочитати задачі, спробуй ще раз.», що й на картці задач (E-25, architecture «Збій для мами», картка
    36в); «немає такого списку» — помилка й `lists` моделі, картки немає."""
    deadline = cards.monotonic_deadline(ctx.turn_deadline)
    named = _named(ctx, args, deadline)
    if isinstance(named, dict):
        if named.get("error") == LISTS_FAILED:
            return _shown(ctx, cards.tasks_failed(f"{cards.TASKS}{ctx.turn}"))
        return named
    return _shown(ctx, cards.tasks_card(ctx.account, ctx.turn, deadline, named))


LIST = {
    "type": "object",
    "properties": {
        "list": {
            "type": "string",
            "description": "назва списку в Google Tasks, як її сказала людина; лише коли людина сама назвала список",
        }
    },
}


DAYS = {
    "type": "object",
    "properties": {
        "from": {"type": "string", "description": "перший день, YYYY-MM-DD"},
        "to": {"type": "string", "description": "останній день включно, YYYY-MM-DD"},
    },
    "required": ["from", "to"],
}

calendar_list = Tool(
    "calendar_list",
    "Події календаря людини з дня from по день to включно: id, назва, початок і кінець (YYYY-MM-DDTHH:MM), чи на "
    "весь день — для тебе, не для показу. Для проміжку, на який картки немає («що в мене 5 січня?», «що було "
    "минулого тижня?», «що в мене цього місяця?») — прочитай і скажи словами; і щоб знайти id події. Також для "
    "«сплануй тиждень», «сплануй мені тиждень», «давай планувати» — календар на 7 днів від сьогодні, щоб знайти "
    "вільний час.",
    DAYS,
    _calendar,
)

tasks_list = Tool(
    "tasks_list",
    "Відкриті задачі людини: id, назва, термін (YYYY-MM-DD чи null) — для тебе, не для показу; щоб знайти id "
    "задачі. Без list — задачі зі списку задач і lists, назви всіх її списків у Google Tasks. З list — задачі "
    "списку з цією назвою; list — лише коли людина сама називає список («що в списку «…»?», «покажи список «…»», "
    "«що в «…»?» з назвою з lists); такого списку немає — помилка й lists. «Список задач», «які в мене задачі?» і "
    "будь-які слова про задачі, зокрема про покупки, без назви списку — без list. Показати людині — show_tasks. "
    "Також для «сплануй тиждень», «сплануй мені тиждень», «давай планувати» — відкриті задачі без часу й ті, що "
    "людина назвала.",
    LIST,
    _tasks,
)

show_schedule = Tool(
    "show_schedule",
    "Показати людині картку, що заплановано з дня from по день to включно: події її календаря по днях з часом, "
    "нижче «Задачі без часу» — задачі з терміном у ці дні. Лише на сьогодні, завтра, цей чи наступний тиждень. Для "
    "«які плани на сьогодні?», «що в мене сьогодні?», «що в мене завтра?», «які плани на тиждень?», «що в мене на "
    "цей тиждень?», «що на наступному тижні?»; без названого дня («які плани?», «що в мене?») — на сьогодні. "
    "Застосунок сам покаже картку; сам рядків не перелічуй.",
    DAYS,
    _schedule,
)

show_tasks = Tool(
    "show_tasks",
    "Показати людині картку з відкритими задачами, біля кожної ✓ і ✗. Без list — картка «Задачі в списку»: для "
    "«які в мене задачі?», «покажи задачі», «що в списку задач?», «покажи мої таски» і будь-яких інших слів про "
    "задачі, зокрема про покупки: без list — усі відкриті задачі списку задач, нічого з них не вибирай. З list — "
    "картка списку з цією назвою; list — лише коли людина сама називає список («що в списку «…»?», «покажи список "
    "«…»», «що в «…»?» з назвою з lists від tasks_list); такого списку немає — помилка й lists, картки немає. "
    "Застосунок сам покаже картку; сам рядків не перелічуй.",
    LIST,
    _show_tasks,
)

TOOLS: list[Tool] = [calendar_list, tasks_list, show_schedule, show_tasks]
