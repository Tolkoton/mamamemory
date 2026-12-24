"""Читання календаря `primary` і списку задач `@default` від імені людини: події проміжку, відкриті задачі, пояс
календаря; два окремі запити, один не відповів — прочитане другим і прапорець про перший.

Джерело: docs/architecture.md — 2.5 «Календар і задачі — `plans`» (читає події проміжку й відкриті задачі двома
окремими запитами; читає пояс календаря; зайнятим часом не вважає події на весь день, прозорі й скасовані; химери
Google: `singleEvents=true`, `due` — лише дата, `showCompleted=false`, усі сторінки по 100; підзадача — звичайним
рядком, задача без назви — «(без назви)», Є-31), «Спільні домовленості» («Запис у Google»: читання повторюється на
5xx у межах дедлайну ходу; «Час»; «Збій для мами»), 9.3 Є-31; docs/essence.md — E-24, E-25, урок 29 (усе в поясі
календаря людини), §4.8; «справу треба знайти в списку. Не треба якусь окрему пам'ять» [власник, 2026-11-15] —
окремої пам'яті немає, читається сам список. Основа — `list_agenda`, `list_open_tasks`, `_is_busy`, `_due` у
`src/mamamemory/integrations/google_work.py` гілки `backup/before-rewrite-2026-12-17`; на відміну від нього задачі без
назви й підзадачі не ховаються, а пояс береться з `GET calendars/primary` (картка 23).

`read_event` і `read_task` — один запис за id, 404 і 410 — None (картка 24; docs/essence.md урок 22).

Списки задач за назвою (картка 36а): docs/architecture.md — 2.5 («Списки задач за назвою»: усі сторінки
`GET users/@me/lists` і `GET users/@me/lists/@default`; пошук за назвою без різниці регістру й пробілів на краях,
перший у порядку Google; задачі списку — `lists/{id}/tasks`), 3.2 («Списки задач у питанні й на картці»: задача поза
`@default` — посилання `<id списку>.<id задачі>`, голий id — `@default`); «Так, додай цю таску. Це ж вроді базовий
функціонал Tasks. Так,» [власник, 2026-12-24].

Усі запити — через `signin.oauth.google_session(account)`; `SignInAgain` звідти йде вгору як є. `deadline` — момент
`time.monotonic()`, після якого нових спроб немає. Нічого не пише ні в Google, ні в базу.
"""

import time
import urllib.parse
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import requests
from google.auth.transport.requests import AuthorizedSession

from mamamemory.base import config, errors, texts
from mamamemory.signin import oauth
from mamamemory.store.account import Account

CALENDAR = "https://www.googleapis.com/calendar/v3/calendars/primary"
EVENTS = CALENDAR + "/events"
TASKS_API = "https://tasks.googleapis.com/tasks/v1"
TASKS = TASKS_API + "/lists/@default/tasks"
LISTS = TASKS_API + "/users/@me/lists"
DEFAULT_LIST = LISTS + "/@default"
REF = "."
"""Роздільник посилання `<id списку>.<id задачі>` (3.2): у id Google його немає (П19)."""
TASKS_PAGE = 100
"""`showCompleted=false`, усі сторінки по 100 (2.5, химери Google)."""
PAUSES_S = (2, 4)
"""Читання на 5xx — до 3 спроб з паузами 2 і 4 с, у межах дедлайну (картка 23; «Запис у Google»)."""


@dataclass(frozen=True)
class Event:
    """Подія календаря; `start`/`end` — aware datetime; подія на весь день — північ її дат у поясі календаря."""

    id: str
    title: str
    start: datetime
    end: datetime
    all_day: bool
    transparent: bool
    cancelled: bool


@dataclass(frozen=True)
class Task:
    """Відкрита задача списку `@default`; `due` — лише дата (химери Google); підзадача — з `parent`."""

    id: str
    title: str
    due: date | None
    parent: str | None


@dataclass(frozen=True)
class TaskList:
    """Список задач людини; `default` — це список задач (`@default`)."""

    id: str
    title: str
    default: bool


@dataclass(frozen=True)
class Plans:
    """Прочитане двома окремими запитами; `*_failed` — цей запит не відповів, і його список порожній."""

    events: list[Event]
    tasks: list[Task]
    events_failed: bool
    tasks_failed: bool


def read_events(account: Account, start: datetime, end: datetime, deadline: float) -> list[Event]:
    """Події `primary` від `start` до `end` (aware), повторювані — окремими входженнями, у порядку початку."""
    return _events(oauth.google_session(account), start, end, deadline)


def read_tasks(account: Account, deadline: float, completed: bool = False, list_id: str | None = None) -> list[Task]:
    """Усі відкриті задачі `@default` (чи списку `list_id`, тоді `Task.id` — посилання), підзадачі — звичайними
    `Task` з `parent`; нічого не ховає. `completed` — разом з виконаними й прихованими (`showCompleted`,
    `showHidden`; лише для прибирання проб, картка 24)."""
    return _tasks(oauth.google_session(account), deadline, completed, list_id)


def read_lists(account: Account, deadline: float) -> list[TaskList]:
    """Усі списки задач людини в порядку Google (усі сторінки `GET users/@me/lists`); котрий з них список задач —
    з одного `GET users/@me/lists/@default`."""
    session = oauth.google_session(account)
    default = str(_get(session, DEFAULT_LIST, {}, deadline, "task list @default").get("id") or "")
    found: list[TaskList] = []
    for page in _pages(session, LISTS, {"maxResults": str(TASKS_PAGE)}, deadline, "task lists"):
        for item in page.get("items") or []:
            list_id = str(item.get("id") or "")
            found.append(TaskList(list_id, _title(item.get("title")), bool(list_id) and list_id == default))
    return found


def find_list(lists: Iterable[TaskList], name: str) -> TaskList | None:
    """Перший у порядку Google список з цією назвою без різниці регістру й пробілів на краях; немає — None."""
    wanted = name.strip().casefold()
    return next((one for one in lists if one.title.strip().casefold() == wanted), None)


def ref(list_id: str | None, task_id: str) -> str:
    """Посилання на задачу списку `<id списку>.<id задачі>`; без списку — голий id задачі `@default` (3.2)."""
    return f"{list_id}{REF}{task_id}" if list_id else task_id


def split_ref(task_ref: str) -> tuple[str | None, str]:
    """(id списку чи None для `@default`, id задачі) з посилання чи голого id."""
    list_id, dot, task_id = task_ref.partition(REF)
    return (list_id, task_id) if dot else (None, task_ref)


def task_url(task_ref: str) -> str:
    """URL задачі за посиланням чи голим id (`@default`)."""
    list_id, task_id = split_ref(task_ref)
    return f"{list_tasks(list_id)}/{urllib.parse.quote(task_id, safe='')}"


def list_tasks(list_id: str | None) -> str:
    """URL задач списку `lists/{id}/tasks`; без списку — `@default`."""
    return f"{TASKS_API}/lists/{urllib.parse.quote(list_id, safe='')}/tasks" if list_id else TASKS


def read_zone(account: Account, deadline: float) -> str:
    """Пояс календаря `primary` (назва IANA, `timeZone`); немає чи не той — `GoogleFailed`."""
    body = _get(oauth.google_session(account), CALENDAR, {}, deadline, "calendar")
    zone = body.get("timeZone")
    if not isinstance(zone, str) or not _known_zone(zone):
        raise errors.GoogleFailed("calendar: немає timeZone")
    return zone


def read_event(account: Account, event_id: str, deadline: float) -> dict[str, Any] | None:
    """Одна подія `primary` за id (`GET`) — JSON Google як є; 404 і 410 — None (урок 22); картка 24."""
    url = f"{EVENTS}/{urllib.parse.quote(event_id, safe='')}"
    return _fetch(oauth.google_session(account), url, {}, deadline, "calendar event")


def read_task(account: Account, task_id: str, deadline: float) -> dict[str, Any] | None:
    """Одна задача за голим id (`@default`) чи посиланням `<id списку>.<id задачі>` (`GET`) — JSON Google як є;
    404 і 410 — None (урок 22); картки 24, 36а."""
    return _fetch(oauth.google_session(account), task_url(task_id), {}, deadline, "task")


def event_of(item: dict[str, Any], zone: str) -> Event | None:
    """Подія з JSON `read_event` (картка 26а): та сама розбірка, що в списку; подія на весь день — у поясі `zone`."""
    return _event(item, ZoneInfo(zone))


def task_of(item: dict[str, Any], list_id: str | None = None) -> Task:
    """Задача з JSON `read_task` (картка 26а): та сама розбірка, що в списку; `list_id` — задачу прочитано за
    посиланням (`split_ref`), тоді `Task.id` — посилання (картка 36а)."""
    return _task(item, list_id)


def read_plans(account: Account, start: datetime, end: datetime, deadline: float) -> Plans:
    """Події проміжку й відкриті задачі двома окремими запитами: один не відповів — прочитане другим і прапорець
    про перший; не відповіли обидва — `GoogleFailed`."""
    session = oauth.google_session(account)
    events: list[Event] = []
    tasks: list[Task] = []
    events_failed = tasks_failed = False
    try:
        events = _events(session, start, end, deadline)
    except errors.GoogleFailed:
        events_failed = True
    try:
        tasks = _tasks(session, deadline)
    except errors.GoogleFailed:
        tasks_failed = True
    if events_failed and tasks_failed:
        raise errors.GoogleFailed("calendar і tasks не відповіли")
    return Plans(events, tasks, events_failed, tasks_failed)


def busy(events: Iterable[Event]) -> list[Event]:
    """Лише події, що займають час: без подій на весь день, прозорих і скасованих (2.5)."""
    return [event for event in events if not (event.all_day or event.transparent or event.cancelled)]


def _events(session: AuthorizedSession, start: datetime, end: datetime, deadline: float) -> list[Event]:
    params: dict[str, str] = {
        "singleEvents": "true",
        "orderBy": "startTime",
        "timeMin": start.isoformat(),
        "timeMax": end.isoformat(),
    }
    found: list[Event] = []
    for page in _pages(session, EVENTS, params, deadline, "calendar events"):
        zone = page.get("timeZone")
        calendar_zone = ZoneInfo(zone) if isinstance(zone, str) and _known_zone(zone) else None
        for item in page.get("items") or []:
            event = _event(item, calendar_zone)
            if event is not None:
                found.append(event)
    return found


def _tasks(
    session: AuthorizedSession, deadline: float, completed: bool = False, list_id: str | None = None
) -> list[Task]:
    params = {"showCompleted": "false", "maxResults": str(TASKS_PAGE)}
    if completed:
        params |= {"showCompleted": "true", "showHidden": "true"}
    pages = _pages(session, list_tasks(list_id), params, deadline, "tasks")
    return [_task(item, list_id) for page in pages for item in page.get("items") or []]


def _event(item: dict[str, Any], zone: ZoneInfo | None) -> Event | None:
    """Подія з відповіді Calendar. Скасоване входження може прийти без часу — тоді його немає в чому показати, і
    воно не займає часу: None."""
    when, until = item.get("start") or {}, item.get("end") or {}
    all_day = "dateTime" not in when
    try:
        start, end = _moment(when, zone), _moment(until, zone)
    except (KeyError, ValueError):
        return None
    return Event(
        id=str(item.get("id") or ""),
        title=_title(item.get("summary")),
        start=start,
        end=end,
        all_day=all_day,
        transparent=item.get("transparency") == "transparent",
        cancelled=item.get("status") == "cancelled",
    )


def _moment(when: dict[str, Any], zone: ZoneInfo | None) -> datetime:
    """`dateTime` (RFC 3339 з поясом) як є; `date` — північ цієї дати в поясі календаря (без нього — у поясі самої
    події, інакше UTC)."""
    if "dateTime" in when:
        moment = datetime.fromisoformat(str(when["dateTime"]))
        if moment.tzinfo is None:
            raise ValueError("dateTime без поясу")
        return moment
    day = date.fromisoformat(str(when["date"]))
    own = when.get("timeZone")
    tz = zone or (ZoneInfo(own) if isinstance(own, str) and _known_zone(own) else ZoneInfo("UTC"))
    return datetime(day.year, day.month, day.day, tzinfo=tz)


def _task(item: dict[str, Any], list_id: str | None = None) -> Task:
    parent = item.get("parent")
    return Task(
        id=ref(list_id, str(item.get("id") or "")),
        title=_title(item.get("title")),
        due=_due(item.get("due")),
        parent=str(parent) if parent else None,
    )


def _title(value: object) -> str:
    """Назва як є; порожня — «(без назви)» (2.5, Є-31)."""
    text = str(value or "").strip()
    return text or texts.NO_TITLE.text


def _due(value: object) -> date | None:
    """Дата задачі з `due` (RFC 3339, значуща лише дата — перші 10 знаків); інакше None."""
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _known_zone(name: str) -> bool:
    try:
        ZoneInfo(name)
    except (ValueError, KeyError):
        return False
    return True


def _pages(
    session: AuthorizedSession, url: str, params: dict[str, str], deadline: float, what: str
) -> Iterable[dict[str, Any]]:
    """Усі сторінки відповіді (`nextPageToken` → `pageToken`)."""
    params = dict(params)
    while True:
        page = _get(session, url, params, deadline, what)
        yield page
        token = page.get("nextPageToken")
        if not token:
            return
        params["pageToken"] = str(token)


def _get(session: AuthorizedSession, url: str, params: dict[str, str], deadline: float, what: str) -> dict[str, Any]:
    """Одне читання, де відповідь мусить бути: 404 і 410 теж `GoogleFailed`."""
    body = _fetch(session, url, params, deadline, what)
    if body is None:
        raise errors.GoogleFailed(f"{what}: немає (404 чи 410)")
    return body


def _fetch(
    session: AuthorizedSession, url: str, params: dict[str, str], deadline: float, what: str
) -> dict[str, Any] | None:
    """Одне читання: на 5xx — до 3 спроб з паузами 2 і 4 с, доки не минув `deadline`; 404 і 410 — None («вже
    немає», урок 22); 401 — `SignInAgain("")` («Збій для мами»; дію підставляє модуль, що кличе); інша відповідь,
    мережа чи вичерпані спроби — `GoogleFailed` (лише вид і код, без тіла відповіді)."""
    call_timeout_s = config.load().call_timeout_s
    pauses = iter(PAUSES_S)
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            raise errors.GoogleFailed(f"{what}: час вийшов")
        try:
            response = session.get(url, params=params, timeout=min(call_timeout_s, left))
        except requests.RequestException as error:
            raise errors.GoogleFailed(f"{what}: {type(error).__name__}") from error
        status = response.status_code
        if status == 200:
            try:
                body = response.json()
            except ValueError as error:
                raise errors.GoogleFailed(f"{what}: відповідь не JSON") from error
            if not isinstance(body, dict):
                raise errors.GoogleFailed(f"{what}: відповідь не об'єкт")
            return body
        if status in (404, 410):
            return None
        if status == 401:
            raise errors.SignInAgain("")
        if status < 500:
            raise errors.GoogleFailed(f"{what}: HTTP {status}")
        pause = next(pauses, None)
        if pause is None or time.monotonic() + pause >= deadline:
            raise errors.GoogleFailed(f"{what}: HTTP {status}, спроб більше немає")
        time.sleep(pause)
