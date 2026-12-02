"""Google Calendar через REST (S3, `integrations.google_work`): часовий пояс, події, створення з власним `id`.

`AuthorizedSession` з облікових даних сесії; кожен виклик — з таймаутом `CALL_TIMEOUT_S`, ланцюжок запиту — з
дедлайном. Не робить: Google Tasks (F2), повторів створення.
"""

import base64
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

from mamamemory import matching

EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
TIMEZONE_URL = "https://www.googleapis.com/calendar/v3/users/me/settings/timezone"
UNTITLED = "(без назви)"
TASKS_URL = "https://tasks.googleapis.com/tasks/v1/lists/@default/tasks"
GONE = (404, 410)


@dataclass(frozen=True)
class Event:
    id: str
    start: datetime
    end: datetime
    title: str = ""
    """Назва події (proposal-content: рядок «У цей час уже є …»); порожня в Google — `UNTITLED`."""
    recurring: bool = False
    """Входження повторюваної події (`recurringEventId`, rename-core: «лише цього разу»)."""
    cancelled: bool = False
    """Видалена в Google (`status: cancelled`, name-by-time Seam 17); `get_event` її все одно повертає."""


@dataclass(frozen=True)
class AgendaItem:
    """Подія для показу (show-schedule): назва, початок (UTC; `None` — на весь день), день у зоні."""

    title: str
    start: datetime | None
    day: date
    all_day: bool
    id: str = ""
    end: datetime | None = None


@dataclass(frozen=True)
class TaskItem:
    id: str
    title: str
    due: date | None = None


Change = tuple[str, str, dict[str, str]]
"""Успішний запис цього об'єкта (row-press): операція, `id`, поля, з якими його записано."""


class DeadlinePassed(Exception):
    """Немає часу на ще один виклик у межах запиту."""


def event_id(plan_id: str, task_id: str) -> str:
    """`base32hex(plan_id + task_id)` малими літерами без `=`."""
    return base64.b32hexencode((plan_id + task_id).encode()).decode().lower().rstrip("=")


class GoogleWork:
    def __init__(
        self, session: Any, *, call_timeout_s: float, deadline: datetime, now: Callable[[], datetime]
    ) -> None:
        """`session` — `AuthorizedSession` (або підставний з тим самим `request`); `now` — годинник."""
        self._session, self._call_timeout_s = session, call_timeout_s
        self._deadline, self._now = deadline, now
        self.changes: list[Change] = []
        self.event_changes: list[Change] = []
        """Власні записи подій запиту з полями (redraw-all): `insert_event` — `{title, start, end}`,
        `move_event` — `{start, end}` (ISO з поясом переданого `datetime`), `delete_event` — `{}`."""
        self.task_inserts: list[Change] = []
        """Вставлені задачі запиту з назвою (redraw-all): `("insert_task", id, {title})`."""

    def timezone(self) -> str:
        return str(self._call("GET", TIMEZONE_URL).json()["value"])

    def list_events(self, time_min: datetime, time_max: datetime) -> list[Event]:
        """Flow: усі сторінки → лише зайнятість (без подій на весь день, прозорих і скасованих)."""
        params: dict[str, str] = {
            "timeMin": _rfc3339(time_min),
            "timeMax": _rfc3339(time_max),
            "singleEvents": "true",
            "orderBy": "startTime",
        }
        items: list[dict[str, Any]] = []
        while True:
            page = self._call("GET", EVENTS_URL, params=params).json()
            items += page.get("items", [])
            if not page.get("nextPageToken"):
                break
            params = params | {"pageToken": page["nextPageToken"]}
        return [_event(item) for item in items if _is_busy(item)]

    def list_agenda(self, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        """Усі події періоду для показу: без скасованих, на весь день теж, у порядку Calendar."""
        params: dict[str, str] = {
            "timeMin": _rfc3339(time_min),
            "timeMax": _rfc3339(time_max),
            "singleEvents": "true",
            "orderBy": "startTime",
        }
        found: list[AgendaItem] = []
        while True:
            page = self._call("GET", EVENTS_URL, params=params).json()
            zone = page.get("timeZone")
            found += [
                _agenda_item(item, zone)
                for item in page.get("items", [])
                if item.get("status") != "cancelled"
            ]
            if not page.get("nextPageToken"):
                return found
            params = params | {"pageToken": page["nextPageToken"]}

    def get_event(self, event_id: str) -> Event | None:
        response = self._call("GET", f"{EVENTS_URL}/{event_id}", allow=GONE)
        if response.status_code in GONE:
            return None
        return _event(response.json())

    def insert_event(self, event_id: str, title: str, start: datetime, end: datetime) -> str:
        """Створення без повтору; 409 на повторний `id` — подія вже є."""
        body = {
            "id": event_id,
            "summary": title,
            "start": {"dateTime": _rfc3339(start)},
            "end": {"dateTime": _rfc3339(end)},
        }
        response = self._call("POST", EVENTS_URL, json=body, allow=(409,))
        found = event_id if response.status_code == 409 else str(response.json().get("id", event_id))
        self.changes.append(("insert_event", found, {}))
        times = {"start": start.isoformat(), "end": end.isoformat()}
        self.event_changes.append(("insert_event", found, {"title": title} | times))
        return found

    def list_open_tasks(self) -> list[TaskItem]:
        """Відкриті задачі списку `@default` (усі сторінки), без порожніх назв і підзадач."""
        params: dict[str, str] = {"showCompleted": "false", "showHidden": "false"}
        items: list[dict[str, Any]] = []
        while True:
            page = self._call("GET", TASKS_URL, params=params).json()
            items += page.get("items", [])
            if not page.get("nextPageToken"):
                break
            params = params | {"pageToken": page["nextPageToken"]}
        return [
            TaskItem(str(item["id"]), str(item["title"]).strip(), _due(item.get("due")))
            for item in items
            if str(item.get("title") or "").strip() and not item.get("parent")
        ]

    def get_task(self, task_id: str) -> TaskItem | Literal["completed", "gone"]:
        """Одна задача за `id` (row-press): 404 / 410 чи `deleted` — `"gone"`; виконана — `"completed"`."""
        url = f"{TASKS_URL}/{urllib.parse.quote(task_id, safe='')}"
        response = self._call("GET", url, allow=GONE)
        if response.status_code in GONE:
            return "gone"
        item = response.json()
        if item.get("deleted") or str(item.get("id")) != task_id:
            return "gone"
        if item.get("status") == "completed":
            return "completed"
        return TaskItem(task_id, str(item.get("title") or "").strip(), _due(item.get("due")))

    def insert_task(self, title: str, due: date | None = None) -> str:
        """Нова задача в `@default` з назвою й, коли названо, терміном (лише дата; ADR-0002); без повторів."""
        body = {"title": title} | ({"due": f"{due.isoformat()}T00:00:00.000Z"} if due else {})
        found = str(self._call("POST", TASKS_URL, json=body).json()["id"])
        self.changes.append(("insert_task", found, {}))
        self.task_inserts.append(("insert_task", found, {"title": title}))
        return found

    def complete_task(self, task_id: str, *, due: str = "") -> bool:
        """Закрити задачу; 404 — її вже нема (`False`). `due` — термін цього входження, лише для `changes`."""
        url = f"{TASKS_URL}/{task_id}"
        done = self._call("PATCH", url, json={"status": "completed"}, allow=(404,)).status_code != 404
        if done:
            self.changes.append(("complete_task", task_id, {"due": due}))
        return bool(done)

    def find_tasks(self, text: str) -> list[TaskItem]:
        """Відкриті задачі з тими самими словами в назві, будь-яке закінчення (`matching.matches`)."""
        if not matching.words(text):
            return []
        return [task for task in self.list_open_tasks() if matching.matches(text, task.title)]

    def find_events_any(self, texts: list[str], time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        """Події вікна, що збігаються хоч з однією назвою, у порядку часу (match-words): один прохід."""
        wanted = [text for text in texts if matching.words(text)]
        if not wanted:
            return []
        return [
            item
            for item, summary in self._window(time_min, time_max)
            if any(matching.matches(text, summary) for text in wanted)
        ]

    def find_events(self, text: str, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        """Події вікна з тими самими словами в назві, будь-яке закінчення; без `q` (шукає цілі слова)."""
        return self.find_events_any([text], time_min, time_max)

    def _window(self, time_min: datetime, time_max: datetime) -> list[tuple[AgendaItem, str]]:
        """Усі не скасовані події вікна (усі сторінки) з їхніми назвами, у порядку часу."""
        params: dict[str, str] = {
            "timeMin": _rfc3339(time_min),
            "timeMax": _rfc3339(time_max),
            "singleEvents": "true",
            "orderBy": "startTime",
        }
        found: list[tuple[AgendaItem, str]] = []
        while True:
            page = self._call("GET", EVENTS_URL, params=params).json()
            zone = page.get("timeZone")
            found += [
                (_agenda_item(item, zone), str(item.get("summary") or ""))
                for item in page.get("items", [])
                if item.get("status") != "cancelled"
            ]
            if not page.get("nextPageToken"):
                return found
            params = params | {"pageToken": page["nextPageToken"]}

    def delete_task(self, task_id: str, *, due: str = "") -> bool:
        """Видалити задачу; 404 — її вже немає (`False`). `due` — термін входження, лише для `changes`."""
        done = self._call("DELETE", f"{TASKS_URL}/{task_id}", allow=(404,)).status_code != 404
        if done:
            self.changes.append(("delete_task", task_id, {"due": due}))
        return bool(done)

    def patch_task(self, task_id: str, *, title: str | None = None, due: date | None = None) -> bool:
        """Змінити лише названі поля; 404 / 410 — `False`."""
        body: dict[str, str] = {}
        if title is not None:
            body["title"] = title
        if due is not None:
            body["due"] = f"{due.isoformat()}T00:00:00.000Z"
        if not body:
            raise ValueError("patch_task: no field named")
        done = self._call("PATCH", f"{TASKS_URL}/{task_id}", json=body, allow=GONE).status_code not in GONE
        if done:
            fields = {"title": title} if title is not None else {}
            self.changes.append(("patch_task", task_id, fields | ({"due": due.isoformat()} if due else {})))
        return bool(done)

    def patch_event(self, event_id: str, title: str) -> bool:
        """Змінити назву події (rename-core); без листів учасникам; 404 / 410 — `False`."""
        response = self._call(
            "PATCH",
            f"{EVENTS_URL}/{event_id}",
            params={"sendUpdates": "none"},
            json={"summary": title},
            allow=GONE,
        )
        done = response.status_code not in GONE
        if done:
            self.changes.append(("patch_event", event_id, {}))
            self.event_changes.append(("patch_event", event_id, {"title": title}))
        return done

    def move_event(self, event_id: str, start: datetime, end: datetime) -> bool:
        """Перенести подію; без листів учасникам; 404 / 410 — `False`."""
        body = {"start": {"dateTime": _rfc3339(start)}, "end": {"dateTime": _rfc3339(end)}}
        response = self._call(
            "PATCH", f"{EVENTS_URL}/{event_id}", params={"sendUpdates": "none"}, json=body, allow=GONE
        )
        moved = response.status_code not in GONE
        if moved:
            self.changes.append(("move_event", event_id, {}))
            times = {"start": start.isoformat(), "end": end.isoformat()}
            self.event_changes.append(("move_event", event_id, times))
        return moved

    def delete_event(self, event_id: str) -> bool:
        """Видалити подію; без листів учасникам; 404 / 410 — `False`."""
        url = f"{EVENTS_URL}/{event_id}"
        response = self._call("DELETE", url, params={"sendUpdates": "none"}, allow=GONE)
        deleted = response.status_code not in GONE
        if deleted:
            self.changes.append(("delete_event", event_id, {}))
            self.event_changes.append(("delete_event", event_id, {}))
        return deleted

    def _call(self, method: str, url: str, *, allow: tuple[int, ...] = (), **kwargs: Any) -> Any:
        if self._now() >= self._deadline:
            raise DeadlinePassed(f"{method} {url}")
        response = self._session.request(method, url, timeout=self._call_timeout_s, **kwargs)
        if response.status_code not in allow:
            response.raise_for_status()
        return response


def _rfc3339(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat()


def _is_busy(item: dict[str, Any]) -> bool:
    timed = "dateTime" in item.get("start", {})
    return timed and item.get("transparency") != "transparent" and item.get("status") != "cancelled"


def _event(item: dict[str, Any]) -> Event:
    title = str(item.get("summary") or UNTITLED)
    start, end = _moment(item.get("start", {})), _moment(item.get("end", {}))
    return Event(
        str(item["id"]),
        start,
        end,
        title,
        bool(item.get("recurringEventId")),
        item.get("status") == "cancelled",
    )


def _agenda_item(item: dict[str, Any], zone: str | None) -> AgendaItem:
    """Подія з часом — початок у UTC і день у зоні календаря; на весь день — її дата, без часу."""
    title = str(item.get("summary") or UNTITLED)
    when = item.get("start", {})
    item_id = str(item.get("id") or "")
    if "dateTime" not in when:
        return AgendaItem(title, None, date.fromisoformat(when["date"]), True, item_id)
    local = datetime.fromisoformat(when["dateTime"])
    if zone:
        local = local.astimezone(ZoneInfo(zone))
    end = item.get("end", {})
    finish = datetime.fromisoformat(end["dateTime"]).astimezone(UTC) if "dateTime" in end else None
    return AgendaItem(title, local.astimezone(UTC), local.date(), False, item_id, finish)


def _moment(when: dict[str, Any]) -> datetime:
    """Час події; скасована подія може прийти без часу — тоді найдавніший момент."""
    if "dateTime" not in when:
        return datetime.min.replace(tzinfo=UTC)
    return datetime.fromisoformat(when["dateTime"]).astimezone(UTC)


def _due(value: object) -> date | None:
    """Дата задачі з `due` Tasks API (RFC 3339, значуща лише дата — перші 10 символів); інакше `None`."""
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None
