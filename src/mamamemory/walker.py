"""Тестовий режим для user-walker-а (walker-mode).

Власник 2026-11-18: «Найди спосіб, щоб він працював без входу». Лише на сервісі `mamamemory-walker` з
`WALKER_TOKEN`: вхід без Google для тестового акаунта `walker` і емулятор REST Google Calendar і Tasks
у пам'яті під справжнім `GoogleWork`. Робочий сервіс без токена цього не має.

Не робить: справжнього Google; скидання стану між прогонами.
"""

import copy
import threading
import uuid
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import requests

from mamamemory.integrations.google_work import EVENTS_URL, TASKS_URL, TIMEZONE_URL

WALKER_ACCOUNT = "walker"
WALKER_EMAIL = "walker@mamamemory.invalid"


class Answer:
    """Відповідь емулятора з тим, що читає `GoogleWork`: `status_code`, `json()`, `raise_for_status()`."""

    def __init__(self, status_code: int, body: dict[str, Any] | None = None) -> None:
        self.status_code, self._body = status_code, body or {}

    def json(self) -> dict[str, Any]:
        return copy.deepcopy(self._body)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} from the walker's Google emulator")


class MemoryGoogle:
    """Емулятор запитів, які робить `GoogleWork`, у пам'яті; зміни — під одним замком."""

    def __init__(self, now: datetime, zone: str = "Europe/Berlin") -> None:
        self.zone, self.day = zone, now.astimezone(ZoneInfo(zone)).date()
        self._events: dict[str, dict[str, Any]] = {}
        self._tasks: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> Any:
        with self._lock:
            return self._answer(method.upper(), url, params or {}, json or {})

    def _answer(self, method: str, url: str, params: dict[str, Any], body: dict[str, Any]) -> Answer:
        if url == TIMEZONE_URL and method == "GET":
            return Answer(200, {"value": self.zone})
        if url == EVENTS_URL:
            return (
                self._events_list(params)
                if method == "GET"
                else self._event_new(body)
                if method == "POST"
                else NONE
            )
        if url.startswith(EVENTS_URL + "/"):
            return self._one(self._events, url[len(EVENTS_URL) + 1 :], method, body)
        if url == TASKS_URL:
            return (
                self._tasks_list(params)
                if method == "GET"
                else self._task_new(body)
                if method == "POST"
                else NONE
            )
        if url.startswith(TASKS_URL + "/"):
            return self._one(self._tasks, url[len(TASKS_URL) + 1 :], method, body)
        return NONE

    def _events_list(self, params: dict[str, Any]) -> Answer:
        if params.get("pageToken"):
            return Answer(200, {"items": [], "timeZone": self.zone})
        low, high = _moment(params.get("timeMin")), _moment(params.get("timeMax"))
        items = [
            e
            for e in self._events.values()
            if (high is None or _start(e) < high) and (low is None or _end(e) > low)
        ]
        return Answer(200, {"items": sorted(items, key=_start), "timeZone": self.zone})

    def _event_new(self, body: dict[str, Any]) -> Answer:
        event_id = str(body.get("id") or uuid.uuid4().hex)
        if event_id in self._events:
            return Answer(409, {"error": {"code": 409}})
        self._events[event_id] = copy.deepcopy(body) | {"id": event_id, "status": "confirmed"}
        return Answer(200, self._events[event_id])

    def _tasks_list(self, params: dict[str, Any]) -> Answer:
        if params.get("pageToken"):
            return Answer(200, {"items": []})
        shown = [
            t
            for t in self._tasks.values()
            if str(params.get("showCompleted", "true")) != "false" or t.get("status") != "completed"
        ]
        return Answer(200, {"items": shown})

    def _task_new(self, body: dict[str, Any]) -> Answer:
        task_id = uuid.uuid4().hex
        self._tasks[task_id] = copy.deepcopy(body) | {"id": task_id, "status": "needsAction"}
        return Answer(200, self._tasks[task_id])

    @staticmethod
    def _one(items: dict[str, dict[str, Any]], item_id: str, method: str, body: dict[str, Any]) -> Answer:
        if item_id not in items:
            return NONE
        if method == "GET":
            return Answer(200, items[item_id])
        if method == "PATCH":
            items[item_id] = items[item_id] | copy.deepcopy(body)
            return Answer(200, items[item_id])
        if method == "DELETE":
            del items[item_id]
            return Answer(204)
        return NONE


NONE = Answer(404, {"error": {"code": 404}})


def seeded(now: datetime, zone: str = "Europe/Berlin") -> MemoryGoogle:
    """Емулятор: «Лікар» сьогодні 23:00, «Перукар» завтра 15:00; «Купити ліки», «Подзвонити нотаріусу»."""
    memory = MemoryGoogle(now, zone)
    tz = ZoneInfo(zone)
    today = memory.day
    # «Лікар» о 23:00 — попереду для будь-якого денного прогону (walker-seed); півгодини — до опівночі.
    seeds = [("Лікар", today, 23, 30), ("Перукар", today + timedelta(days=1), 15, 60)]
    for title, day, hour, minutes in seeds:
        start = datetime.combine(day, time(hour), tzinfo=tz)
        memory.request(
            "POST",
            EVENTS_URL,
            json={
                "summary": title,
                "start": {"dateTime": start.isoformat()},
                "end": {"dateTime": (start + timedelta(minutes=minutes)).isoformat()},
            },
        )
    for title in ("Купити ліки", "Подзвонити нотаріусу"):
        memory.request("POST", TASKS_URL, json={"title": title})
    return memory


def _moment(value: Any) -> datetime | None:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")) if value else None


def _start(event: dict[str, Any]) -> datetime:
    return _moment(event.get("start", {}).get("dateTime")) or datetime.min.replace(tzinfo=UTC)


def _end(event: dict[str, Any]) -> datetime:
    return _moment(event.get("end", {}).get("dateTime")) or _start(event)
