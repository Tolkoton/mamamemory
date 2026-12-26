"""Найпростіший запис у календар `primary` і список задач `@default` від імені людини: по одній функції на запит
Google — створити, змінити, видалити подію; створити, змінити, виконати, видалити задачу.

Джерело: docs/architecture.md — 2.5 «Календар і задачі — `plans`» (химери Google: `sendUpdates=none`, поле
`reminders` не чіпати, `PATCH` замінює масиви цілком — тому масивів не шлемо, власний id події з `a–v0–9`,
404 і 410 = «вже немає», `due` — лише дата), 2.6 (у продукті цей модуль імпортує лише `gate/apply.py`; контракт у
`.importlinter`), «Спільні домовленості» («Запис у Google»: запис наосліп не повторюється — ні на 5xx, ні на
таймаут; «Напрям залежностей»; «Збій для мами»: 401 — `SignInAgain("")`); docs/essence.md — §4.8, урок 20,
урок 22, E-44; картка 24. Списки задач (картка 36а): 2.5 («Списки задач за назвою»: створює список
`POST users/@me/lists {title}` одним запитом без повтору; `delete_list` — `DELETE users/@me/lists/{id}` одним
запитом без повтору, його кличуть Згода (картка 36е, «Видалити список» 2.6), проби й прибирання Пульта),
3.2 (функції задач приймають і посилання `<id списку>.<id задачі>`; голий id — `@default`). Перенести задачу в інший
список (картка 36ж): 2.5 (`move_task` — `POST …/tasks/{id}/move` з `destinationTasklist`, один запит без повтору),
3.2 (рядок `task_move`), 9.2 П20.

Усі запити — через `signin.oauth.google_session(account)`. Кожна функція повертає JSON відповіді Google (`DELETE`
без тіла — `{}`); 404 і 410 — `GONE`; інша відповідь, мережа чи таймаут — `GoogleFailed` з кодом (без тіла
відповіді). Нічого не пише в базу.
"""

import enum
import hashlib
import urllib.parse
from datetime import date, datetime
from typing import Any

import requests

from mamamemory.base import config, errors
from mamamemory.plans.read import EVENTS, LISTS, list_tasks, task_url
from mamamemory.signin import oauth
from mamamemory.store.account import Account

NO_UPDATES = {"sendUpdates": "none"}
"""Кожен запит Calendar — без листів учасникам (2.5, химери Google)."""


class Gone(enum.Enum):
    GONE = "вже немає"


GONE = Gone.GONE
"""Google відповів 404 чи 410: запису вже немає (урок 22)."""

Answer = dict[str, Any] | Gone


def event_id(seed: str) -> str:
    """Власний id події: перші 32 знаки sha256 від `seed` (знаки `0–9a–f` лежать у дозволених `a–v0–9`)."""
    return hashlib.sha256(seed.encode()).hexdigest()[:32]


def create_event(account: Account, event_id: str, title: str, start: datetime, end: datetime, zone: str) -> Answer:
    """`POST calendars/primary/events` з тілом лише `id`, `summary`, `start`/`end` (`dateTime`, `timeZone`)."""
    body = {"id": event_id, "summary": title, "start": _when(start, zone), "end": _when(end, zone)}
    return _send(account, "POST", EVENTS, body, NO_UPDATES, "create_event")


def update_event(
    account: Account,
    event_id: str,
    title: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    zone: str | None = None,
) -> Answer:
    """`PATCH` лише названих полів події (назва, початок, кінець), без масивів."""
    body: dict[str, Any] = {}
    if title is not None:
        body["summary"] = title
    if start is not None:
        body["start"] = _when(start, zone)
    if end is not None:
        body["end"] = _when(end, zone)
    if not body:
        raise ValueError("update_event: нічого не названо")
    return _send(account, "PATCH", _event_url(event_id), body, NO_UPDATES, "update_event")


def delete_event(account: Account, event_id: str) -> Answer:
    """`DELETE` події (для серії — цілої серії, для входження — лише його)."""
    return _send(account, "DELETE", _event_url(event_id), None, NO_UPDATES, "delete_event")


def create_task(account: Account, title: str, due: date | None, list_id: str | None = None) -> Answer:
    """`POST lists/@default/tasks` (чи `lists/{list_id}/tasks`) з назвою і, якщо є, терміном-датою; у відповіді —
    голий id задачі, посилання складає той, хто кличе (`read.ref`)."""
    body: dict[str, Any] = {"title": title}
    if due is not None:
        body["due"] = _due(due)
    return _send(account, "POST", list_tasks(list_id), body, {}, "create_task")


def create_list(account: Account, title: str) -> Answer:
    """`POST users/@me/lists {title}` — новий список задач, один запит без повтору (2.5)."""
    return _send(account, "POST", LISTS, {"title": title}, {}, "create_list")


def delete_list(account: Account, list_id: str) -> Answer:
    """`DELETE users/@me/lists/{id}` — один запит без повтору; Google видаляє список разом з усіма його задачами.
    Кличуть Згода після «Так» на «Видалити список «…»?» (`gate/apply.py`, картка 36е; 2.6) і проби й прибирання
    Пульта (`ops`) (2.5)."""
    return _send(account, "DELETE", f"{LISTS}/{urllib.parse.quote(list_id, safe='')}", None, {}, "delete_list")


def update_task(account: Account, task_id: str, title: str | None = None, due: date | None = None) -> Answer:
    """`PATCH` лише названих полів задачі (назва, термін-дата)."""
    body: dict[str, Any] = {}
    if title is not None:
        body["title"] = title
    if due is not None:
        body["due"] = _due(due)
    if not body:
        raise ValueError("update_task: нічого не названо")
    return _send(account, "PATCH", _task_url(task_id), body, {}, "update_task")


def complete_task(account: Account, task_id: str) -> Answer:
    """`PATCH status=completed`."""
    return _send(account, "PATCH", _task_url(task_id), {"status": "completed"}, {}, "complete_task")


def delete_task(account: Account, task_id: str) -> Answer:
    """`DELETE` задачі."""
    return _send(account, "DELETE", _task_url(task_id), None, {}, "delete_task")


def move_task(account: Account, task_ref: str, list_id: str) -> Answer:
    """`POST lists/{звідки}/tasks/{id}/move?destinationTasklist={куди}` — перенести задачу (за голим id `@default`
    чи посиланням) у список `list_id`, один запит без повтору (2.5 «Списки задач за назвою», картка 36ж; документація
    Google Tasks `tasks.move`). Що Google відповідає — той самий id, підзадачі, повтор, список, якого вже немає, — П20
    (9.2, `docs/facts.md`)."""
    params = {"destinationTasklist": list_id}
    return _send(account, "POST", f"{_task_url(task_ref)}/move", None, params, "move_task")


def _when(moment: datetime, zone: str | None) -> dict[str, str]:
    when = {"dateTime": moment.isoformat()}
    if zone is not None:
        when["timeZone"] = zone
    return when


def _due(day: date) -> str:
    """`due` тримає лише дату (2.5, химери Google)."""
    return f"{day.isoformat()}T00:00:00.000Z"


def _event_url(event_id: str) -> str:
    return f"{EVENTS}/{urllib.parse.quote(event_id, safe='')}"


def _task_url(task_id: str) -> str:
    """Задача за голим id (`@default`) чи посиланням `<id списку>.<id задачі>` (3.2)."""
    return task_url(task_id)


def _send(
    account: Account, method: str, url: str, body: dict[str, Any] | None, params: dict[str, str], what: str
) -> Answer:
    """Один запит запису, без жодного повтору (урок 20): 2xx — JSON (без тіла — `{}`); 404 і 410 — `GONE`;
    401 — `SignInAgain("")`; інше, мережа чи таймаут — `GoogleFailed` з кодом."""
    session = oauth.google_session(account)
    try:
        response = session.request(method, url, params=params, json=body, timeout=config.load().call_timeout_s)
    except requests.RequestException as error:
        raise errors.GoogleFailed(f"{what}: {type(error).__name__}") from error
    status = response.status_code
    if status in (404, 410):
        return GONE
    if status == 401:
        raise errors.SignInAgain("")
    if not 200 <= status < 300:
        raise errors.GoogleFailed(f"{what}: HTTP {status}")
    if not response.content:
        return {}
    try:
        answer = response.json()
    except ValueError as error:
        raise errors.GoogleFailed(f"{what}: HTTP {status}, відповідь не JSON") from error
    if not isinstance(answer, dict):
        raise errors.GoogleFailed(f"{what}: HTTP {status}, відповідь не об'єкт")
    return answer
