"""Час у поясі людини: «зараз», таблиця «день тижня — дата» на 8 днів, ISO UTC ↔ місцевий час.

Джерело: docs/architecture.md — «Спільні домовленості» («Час»), 2.1 «Основа»; docs/essence.md — урок 10 (модель
погано рахує дні тижня → таблиця на 8 днів у поясі календаря) і урок 29 (`datetime.now(UTC)` після півночі за
Берліном дає не той «завтра» → усе рахувати в поясі календаря людини). Основа таблиці — `_task_prompt` і
`WEEKDAYS` у `src/mamamemory/planning/__init__.py` гілки `backup/before-rewrite-2026-12-17`.

У базу — рядки ISO 8601 UTC (`utc_now`, `to_utc`); людині й моделі — місцевий час `YYYY-MM-DDTHH:MM` (`to_local`).
"""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

WEEKDAYS = ("понеділок", "вівторок", "середа", "четвер", "пʼятниця", "субота", "неділя")
DAYS_AHEAD = 8
DEFAULT_ZONE = "Europe/Berlin"
"""Пояс, поки розмова не знає поясу календаря людини (`talks/{talk}.zone`): «пояс за замовчуванням
`Europe/Berlin` [арх.]» (architecture, «Налаштування»); картка 13."""


def now(zone: str) -> datetime:
    """«Зараз» у поясі людини (назва IANA, наприклад `Europe/Berlin`)."""
    return datetime.now(ZoneInfo(zone))


def days(zone: str) -> list[tuple[str, date]]:
    """8 днів від сьогодні в поясі людини: (назва дня тижня, дата)."""
    today = now(zone).date()
    dates = [today + timedelta(days=n) for n in range(DAYS_AHEAD)]
    return [(WEEKDAYS[day.weekday()], day) for day in dates]


def to_local(iso_utc: str, zone: str) -> str:
    """ISO 8601 (без поясу — UTC) → місцевий час людини `YYYY-MM-DDTHH:MM`."""
    moment = datetime.fromisoformat(iso_utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(ZoneInfo(zone)).strftime("%Y-%m-%dT%H:%M")


def to_utc(local: str, zone: str) -> str:
    """Місцевий час людини (ISO 8601; без поясу — у її поясі) → рядок ISO 8601 UTC."""
    moment = datetime.fromisoformat(local)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo(zone))
    return moment.astimezone(UTC).isoformat()


def utc_now() -> str:
    """«Зараз» рядком ISO 8601 UTC — у такій формі час іде в базу."""
    return datetime.now(UTC).isoformat()
